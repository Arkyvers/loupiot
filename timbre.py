"""Les voix vivantes de Loupiot : le moteur Pocket TTS de Kyutai (code MIT, modèle CC BY 4.0), caché sur ce PC et joignable de ce PC seulement.
Une voix est un dossier de Moteur/voix : sa fiche, et un fichier par humeur. Changer d'humeur, c'est changer de fichier : rien à relancer, aucune attente.
Le moteur donne le son à mesure qu'il le fait : elle commence à parler un dixième de seconde après, pas une fois la phrase finie."""
import contextlib
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import uuid
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import bruits
import glitch
import melodie
import memoire
import mise_a_jour
import nombres

MOTEUR = Path(__file__).resolve().parent / "Moteur"
PAQUET = MOTEUR.with_name("paquet_voix.txt")  # {"nom", "taille", "sha256"} : les voix de cette version, pour ceux qui viennent d'une version sans elles
DANS_PAQUET = re.compile(r"pocket-tts\.exe|LICENCE-[\w-]+\.txt|modele/[\w-]+\.(?:safetensors|json|yaml)|voix/[\w-]+/(?:fiche\.json|\w+\.safetensors)")
CADENCE, BLOC = melodie.R, melodie.R // 20  # vingt forces par seconde pour ses yeux
FORCES = {"calme": -20.5, "sourire": -20.0, "joie": -18.5, "taquin": -19.5, "souci": -19.5, "tendre": -23.0, "serieux": -19.0}  # volume perçu ; une seule valeur par phrase, sinon la voix se déforme
PAUSES = {"calme": .28, "sourire": .26, "joie": .18, "taquin": .30, "souci": .38, "tendre": .45, "serieux": .34}  # le silence après la phrase
# Écrits comme ils s'entendent : la meilleure graphie de chacun, trouvée en le lui faisant dire (Bancs/prononciation.py).
SONS = {"Loupiot": "Loupio", "LEDs?": "L E D", "Steam": "Stim", "Helldivers": "Hell Divers", "ChatGPT": "Chat GPT", "GitHub": "Guit-heub", "Wi-Fi": "Wifi", "Minecraft": "Maïnecrafte", "TikTok": "Tic Toc",
        "zéro heure": "minuit", "minuit et demie?": "minuit trente", "midi et demie?": "douze heures trente", "J'éteins": "Je vais éteindre", "Lumières éteintes": "Les lumières sont éteintes"}  # « et demi » après midi ou minuit sort en charabia, avec les quatre voix

VIRGULE = .1  # le silence en plus, entre deux groupes de mots d'une même phrase
DEBIT = 25.5  # lettres par seconde, longs silences à part. Mesuré le 28/12/2026 sur 72 groupes de mots, l'homme dans toutes ses humeurs, les autres dans la plupart : la pause attendue tombe entre 0,88 et 1,21 fois sa place
DEPART = .25  # secondes de voix d'avance avant de commencer, au moins

COURANTES = "Oui ?", "Oui, dis-moi ?", "Une petite seconde.", "C'est fait."  # toujours une de prête, et jamais deux fois la même prise. « Un instant. » seul sort en charabia

_atelier, _avance, _verrou_avance = ThreadPoolExecutor(1, thread_name_prefix="voix"), {}, threading.Lock()  # _avance : {(texte, voix, humeur): prises déjà commandées}
_reserve, _libre = ThreadPoolExecutor(1, thread_name_prefix="reserve"), threading.Event()  # les mots courants se préparent quand elle se tait : le moteur ne fait qu'une phrase à la fois
_libre.set()
_orchestre = ThreadPoolExecutor(1, thread_name_prefix="musique")  # la musique se calcule pendant que le moteur dit la suite
_usuelles, _allure = {}, 2.0  # la force habituelle de chaque (voix, humeur) ; les secondes de voix que le moteur fait en une seconde
_verrou = threading.Lock()
_programme = _guichet = _lien = None
_lues, _verrou_voix = set(), threading.Lock()  # les voix que le moteur a déjà en mémoire
_port = 0


def presentes():
    """{identifiant: fiche} des voix installées, dans l'ordre voulu. Vide si le moteur manque."""
    fiches = {}
    if (MOTEUR / "pocket-tts.exe").exists() and (MOTEUR / "modele" / "model.safetensors").exists():
        for f in (MOTEUR / "voix").glob("*/fiche.json"):
            try:
                fiche = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(fiche, dict) and isinstance(fiche.get("nom"), str) and (f.parent / "calme.safetensors").exists():
                fiches[f.parent.name] = fiche
    return dict(sorted(fiches.items(), key=lambda v: (v[1].get("ordre", 99), v[0])))


def choisie():
    """La voix retenue par l'utilisateur, sinon celle marquée « defaut ». None : l'ancienne voix."""
    voulue, voix = memoire.reglage("timbre"), presentes()
    if voulue is None:
        return next((nom for nom, fiche in voix.items() if fiche.get("defaut")), None)
    return voulue if voulue in voix else None


def a_telecharger():
    """Le paquet de voix que cette version attend, s'il n'est pas encore sur ce PC."""
    if not memoire.PARTAGE or (MOTEUR / "modele" / "model.safetensors").exists():
        return None
    try:
        paquet = json.loads(PAQUET.read_text(encoding="utf-8"))
        return paquet if re.fullmatch(r"[\w-]+", paquet["nom"]) and len(paquet["sha256"]) == 64 and paquet["taille"] > 0 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def telecharger(avance=lambda part: None):
    """Les voix, vérifiées puis rangées d'un seul coup : une coupure ne laisse rien derrière elle. Leur empreinte vient de cette version, qui est signée."""
    paquet, neuf = a_telecharger(), MOTEUR.with_name("Moteur.neuf")
    adresse = mise_a_jour.installee()["adresse"].replace("latest/download/", f"download/{paquet['nom']}/") + f"{paquet['nom']}.zip"
    if not adresse.startswith("https://"):
        raise ValueError("adresse non chiffrée")
    shutil.rmtree(neuf, ignore_errors=True)
    neuf.mkdir()
    try:
        archive_, empreinte, recu = neuf / "paquet.zip", hashlib.sha256(), 0
        with urllib.request.urlopen(urllib.request.Request(adresse, headers={"User-Agent": "JARVIS"}), timeout=30) as source, open(archive_, "wb") as cible:
            while bloc := source.read(1 << 20):
                recu += len(bloc)
                if recu > paquet["taille"]:
                    raise ValueError("paquet trop gros")
                empreinte.update(bloc)
                cible.write(bloc)
                avance(recu / paquet["taille"])
        if empreinte.hexdigest() != paquet["sha256"]:
            raise ValueError("paquet différent de celui annoncé")
        with zipfile.ZipFile(archive_) as archive:
            if sum(i.file_size for i in archive.infolist()) > 4 * paquet["taille"] or not all(DANS_PAQUET.fullmatch(n) for n in archive.namelist()):
                raise ValueError("fichier inattendu dans le paquet")
            archive.extractall(neuf)
        archive_.unlink()
        shutil.rmtree(MOTEUR, ignore_errors=True)
        neuf.replace(MOTEUR)
    finally:
        shutil.rmtree(neuf, ignore_errors=True)


def _fichier(voix, humeur):
    """Le jeu de cette humeur, ou sa voix de tous les jours si elle n'a pas été enregistrée ainsi."""
    dossier = MOTEUR / "voix" / voix
    return next(f for f in (dossier / f"{humeur}.safetensors", dossier / "calme.safetensors") if f.exists())


class _Guichet(http.server.BaseHTTPRequestHandler):
    """Remet au moteur le fichier de la voix demandée, et rien d'autre."""
    def do_GET(self):
        demande = re.fullmatch(r"/([\w-]+)/(\w+)\.safetensors", self.path)
        if not demande or demande[1] not in presentes() or not (f := MOTEUR / "voix" / demande[1] / f"{demande[2]}.safetensors").exists():
            return self.send_error(404)
        contenu = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(contenu)))
        self.end_headers()
        self.wfile.write(contenu)

    def log_message(self, *_):
        pass


def _lier(programme):
    """S'il se ferme ou plante, Windows ferme aussi le moteur : jamais de programme oublié derrière lui."""
    global _lien
    import win32job
    _lien = win32job.CreateJobObject(None, "")
    regles = win32job.QueryInformationJobObject(_lien, win32job.JobObjectExtendedLimitInformation)
    regles["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(_lien, win32job.JobObjectExtendedLimitInformation, regles)
    win32job.AssignProcessToJobObject(_lien, int(programme._handle))


def _pret(delai=15):
    """Lance le moteur s'il dort, et rend son port."""
    global _programme, _guichet, _port
    with _verrou:
        if _programme and _programme.poll() is None:
            return _port
        voix, cache = choisie() or next(iter(presentes())), MOTEUR / "cache"
        shutil.rmtree(cache, ignore_errors=True)  # il y recopie les voix à chaque lancement
        cache.mkdir()
        reglages = MOTEUR / "modele" / "local.yaml"
        reglages.write_text((MOTEUR / "modele" / "modele.yaml").read_text(encoding="utf-8").replace("{ici}", (MOTEUR / "modele").as_posix()), encoding="utf-8")
        if not _guichet:
            _guichet = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Guichet)
            threading.Thread(target=_guichet.serve_forever, daemon=True).start()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            _port = s.getsockname()[1]
        _programme = subprocess.Popen(
            [str(MOTEUR / "pocket-tts.exe"), "serve", "--host", "127.0.0.1", "--port", str(_port), "--config", str(reglages), "--default-voice", str(_fichier(voix, "calme")), "--quantize"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "HF_HUB_OFFLINE": "1", "USERPROFILE": str(cache), "HOME": str(cache), "XDG_CACHE_HOME": str(cache)})
        _lier(_programme)
        fin = time.monotonic() + delai
        while time.monotonic() < fin and _programme.poll() is None:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{_port}/", timeout=1).close()
                return _port
            except OSError:
                time.sleep(.05)
        _programme.kill()
        raise RuntimeError("le moteur de voix ne démarre pas")


def arreter():
    with _verrou:
        if _programme and _programme.poll() is None:
            _programme.kill()


def prononcer(texte):
    """Les nombres en lettres, et les mots qu'il lit mal écrits comme ils s'entendent."""
    texte = nombres.dire(texte)
    for mot, son in SONS.items():
        texte = re.sub(rf"\b{mot}\b", son, texte)
    return " ".join(texte.split())


class Prise:
    """Une phrase commandée d'avance. Ses bouts arrivent ici, et peuvent se dire avant que le moteur ait fini."""
    def __init__(self):
        self.bouts, self.close, self.erreur, self.inutile, self.nouveau = [], False, None, False, threading.Condition()

    def garder(self, fabriquer):
        """Un mot courant, pour plus tard : il s'efface dès qu'elle parle, et recommence après. Il n'est bon qu'entier."""
        while not (self.close or self.inutile):
            _libre.wait()
            bouts = []
            for bout in fabriquer():
                bouts.append(bout)
                if self.inutile or not _libre.is_set():
                    break
            else:
                self.remplir(bouts)

    def remplir(self, bouts):
        try:
            for bout in bouts:
                with self.nouveau:
                    self.bouts.append(bout)
                    self.nouveau.notify_all()
                if self.inutile:
                    break
        except Exception as e:
            self.erreur = e
        with self.nouveau:
            self.close = True
            self.nouveau.notify_all()

    def __iter__(self):
        rang = 0
        while True:
            with self.nouveau:
                if not self.nouveau.wait_for(lambda: self.close or rang < len(self.bouts), 8):
                    raise TimeoutError("la voix préparée n'arrive pas")
                if rang == len(self.bouts):
                    if self.erreur:
                        raise self.erreur
                    return
            yield self.bouts[rang]
            rang += 1


def avancer(texte, humeur):
    """Fabrique cette phrase avant qu'elle soit demandée. Si elle ne sert finalement pas, elle est oubliée."""
    if not (voix := choisie()):
        return
    with _verrou_avance:
        prise, fabriquer = Prise(), lambda: _fabriquer(texte, voix, humeur)
        _avance.setdefault((texte, voix, humeur), deque()).append(prise)
        _reserve.submit(prise.garder, fabriquer) if texte in COURANTES else _atelier.submit(lambda: prise.remplir(fabriquer()))
        _oublier([cle for cle in _avance if cle[0] not in COURANTES][:-4])


def _oublier(cles):
    for cle in cles:
        for prise in _avance.pop(cle):
            prise.inutile = True  # le moteur s'arrête là


def couler(texte, voix, humeur="calme"):
    """La voix brute de ce texte, de -1 à 1, bout par bout dès que le moteur les fait. Ne plus l'écouter arrête le moteur."""
    with _verrou_avance:
        prets = _avance.get((texte, voix, humeur))
        prise = prets.popleft() if prets else None
        if prise and texte in COURANTES and not prise.close:
            prise.inutile, prise = True, None  # elle attend qu'on se taise : autant la refaire tout de suite
        if not prise:
            _oublier([cle for cle in _avance if cle[0] not in COURANTES])  # préparées pour une autre réponse, elles feraient attendre celle-ci
    if texte in COURANTES and humeur == "calme":
        avancer(texte, humeur)  # la prochaine fois
    if prise:
        muette = True
        try:
            for bout in prise:
                muette = False
                yield bout
            return
        except Exception as e:
            if not muette:
                raise
            print("Voix préparée d'avance :", type(e).__name__)
        finally:
            prise.inutile = True
    yield from _fabriquer(texte, voix, humeur)


def dire(texte, voix, humeur="calme"):
    """Le son brut de ce texte, entier."""
    return np.concatenate(list(couler(texte, voix, humeur)))


def _fabriquer(texte, voix, humeur, delai=None):
    """Les bouts d'une phrase, par le moteur. Une erreur s'il ne répond pas à temps."""
    port, fichier = _pret(), _fichier(voix, humeur)
    if (port, fichier) in _lues:
        yield from _demander(texte, voix, fichier, port, delai)
        return
    with _verrou_voix:  # deux demandes qui lui font lire la même voix pour la première fois se gênent : l'une échoue
        yield from _demander(texte, voix, fichier, port, delai)
        _lues.add((port, fichier))


def _demander(texte, voix, fichier, port, delai):
    global _allure
    limite, a_dire = uuid.uuid4().hex, prononcer(texte)
    adresse = f"http://127.0.0.1:{_guichet.server_port}/{voix}/{fichier.name}"
    corps = "".join(f'--{limite}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n' for nom, valeur in (("text", a_dire), ("voice_url", adresse))) + f"--{limite}--\r\n"
    debut, brut, lu, forte = time.monotonic(), b"", 0, False
    demande = urllib.request.Request(f"http://127.0.0.1:{port}/tts", corps.encode(), {"Content-Type": f"multipart/form-data; boundary={limite}"})
    with urllib.request.urlopen(demande, timeout=6) as reponse:
        while bloc := reponse.read1(1 << 14):
            brut += bloc
            lu = lu or brut.find(b"data") + 8  # 7 : l'en-tête n'est pas fini
            if lu >= 8 and len(brut) >= lu + 2:
                bout = np.frombuffer(brut[lu:lu + (len(brut) - lu) // 2 * 2], "<i2") / 32768
                lu, forte = lu + 2 * len(bout), forte or np.abs(bout).max() > .01
                yield bout
            elif lu < 8:
                lu = 0
            if time.monotonic() - debut > (delai or 5 + len(a_dire) / 15):
                raise TimeoutError("la voix prend trop de temps")
    if not forte or len(brut) < CADENCE // 5:
        raise RuntimeError("la voix est vide")
    _allure += .3 * (len(brut) / 2 / CADENCE / (time.monotonic() - debut) - _allure)


def prechauffer():
    """Au démarrage : le moteur lancé et chacune de ses humeurs déjà lue, pour que sa première phrase n'attende pas."""
    voix = choisie()
    try:
        for f in (MOTEUR / "voix" / voix).glob("*.safetensors") if voix else ():
            pose = Pose(voix, f.stem)
            for bout in _fabriquer("Oui, je suis là.", voix, f.stem):
                pose.recevoir(bout)
            melodie.derriere(pose.finir(), "calme")
        for phrase in COURANTES if voix else ():
            avancer(phrase, "calme")
    except Exception as e:  # l'ancienne voix prendra le relais
        print("Voix vivante indisponible :", type(e).__name__, e)


def _force(son):
    """Le volume perçu des moments où il parle : l'oreille entend moins le grave, plus l'aigu."""
    f = np.fft.rfftfreq(len(son), 1 / CADENCE)
    oreille = (1 + .585 * (f / 1682) ** 2 / (1 + (f / 1682) ** 2)) * (f / 38) ** 2 / (1 + (f / 38) ** 2)
    blocs = np.fft.irfft(np.fft.rfft(son) * oreille, len(son))[:len(son) // 480 * 480].reshape(-1, 480)
    e = (blocs ** 2).mean(1)
    return 10 * np.log10(2 * e[e > e.max() * .01].mean() + 1e-12) - .691


def poser(son, humeur):
    """Le silence en trop retiré, une entrée et une sortie douces, et le volume de cette humeur. Rien d'autre : la voix n'est jamais déformée."""
    e = np.sqrt(melodie.lisse(son ** 2, 289))
    ici = np.flatnonzero(e > e.max() * .006)
    son = son[max(0, ici[0] - CADENCE // 25):ici[-1] + CADENCE // 11].copy()
    n = min(CADENCE // 30, len(son) // 2)
    son[:n] *= np.linspace(0, 1, n) ** 2
    son[-n:] *= np.linspace(1, 0, n) ** 2
    son *= 10 ** ((FORCES[humeur] - _force(son)) / 20)
    return son * min(1, .9 / np.abs(son).max())


class Pose:
    """La voix du moteur, mise en forme pendant qu'elle arrive. Une phrase déjà entière passe par `poser`, au volume exact. En route, le volume se règle sur ce qu'on a déjà entendu, puis glisse vers le bon, sans saut."""
    PAS, BORD = CADENCE // 200, CADENCE // 30

    def __init__(self, voix, humeur):
        self.qui, self.humeur = (voix, "calme" if humeur == "sourire" else humeur), humeur  # les deux ont le même fichier
        self.usuelle = _usuelles.get(self.qui, -19.5)
        self.brut, self.forces, self.sortie, self.parti, self.gain = np.zeros(0), np.zeros(0), [], 0, None

    def recevoir(self, bout):
        self.brut = np.concatenate([self.brut, bout])
        self.forces = np.sqrt((self.brut[:len(self.brut) // self.PAS * self.PAS].reshape(-1, self.PAS) ** 2).mean(1))

    def _mots(self):
        """Où commencent et finissent les mots déjà reçus, ou None s'il n'y a que du blanc."""
        ici = np.flatnonzero(self.forces > .006 * max(self.forces.max(initial=0), 10 ** ((self.usuelle + 6) / 20)))
        return (max(0, ici[0] * self.PAS - CADENCE // 25), (ici[-1] + 1) * self.PAS) if len(ici) else None

    def pause(self, lettres):
        """Où finit un groupe de mots lu avec les suivants : dans le silence de la virgule, là où le débit l'annonce. None tant qu'il n'est pas passé."""
        if not (mots := self._mots()):
            return None
        debut = mots[0] // self.PAS
        bas = self.forces[debut:] < .035 * self.forces.max()
        bords, blanc = np.flatnonzero(np.diff(np.r_[0, bas.astype(int), 0])), 0
        for a, b in zip(bords[::2], bords[1::2]):
            if b - a >= 20:  # un dixième de seconde
                if (.9 if b - a < 30 else .8) * lettres < (a - blanc) * self.PAS / CADENCE * DEBIT < 1.3 * lettres:  # en avance, elle doit être plus franche : ce n'est peut-être qu'une hésitation avant le dernier mot
                    return int(debut + a) * self.PAS
                blanc += b - a
        return None

    def _pret(self):
        """Jusqu'où l'on peut donner : le dernier mot et sa fin, jamais un long silence dont on ne sait pas encore s'il finit la phrase."""
        mots = self._mots()
        return min(mots[1] + CADENCE // 11, len(self.brut) - self.BORD) if mots else 0

    def disponible(self):
        """Les secondes de voix prêtes à être données."""
        return (self._pret() - (self.parti or self._mots()[0])) / CADENCE if self._mots() else 0

    def _donner(self, fin):
        """Du dernier échantillon parti à celui-ci, au volume qui convient d'après tout ce qu'on a entendu."""
        debut, dernier = self._mots()
        self.parti = self.parti or debut
        if fin - self.parti < (1 if self.sortie else 2 * self.BORD):
            return self.brut[:0]
        su, bout = (dernier - debut) / CADENCE, self.brut[self.parti:fin].copy()
        doute = max(0, 1 - su / 2)  # sur ses premiers mots seuls, on se tromperait de 5 décibels ; avec sa force habituelle, d'un seul en moyenne
        voulu = FORCES[self.humeur] - (su * _force(self.brut[debut:dernier]) + doute * self.usuelle) / (su + doute)
        avant = voulu if self.gain is None else self.gain
        self.gain = float(np.clip(voulu, avant - 6 * len(bout) / CADENCE, avant + 6 * len(bout) / CADENCE))
        bout *= 10 ** (np.linspace(avant, self.gain, len(bout)) / 20)
        if not self.sortie:
            bout[:self.BORD] *= np.linspace(0, 1, self.BORD) ** 2
        self.parti = fin
        self.sortie.append(bout)
        return bout

    def prendre(self):
        """Ce qui peut déjà s'entendre."""
        return self._donner(self._pret()) if self._mots() else self.brut[:0]

    def finir(self, fin=None):
        """Le reste de la phrase, ou de ses premiers mots si `fin` dit où s'arrêter."""
        if fin:
            self.brut = self.brut[:fin + CADENCE // 11]
            self.forces = self.forces[:fin // self.PAS]
        if self.sortie:
            bout = self._donner(min(self._mots()[1] + CADENCE // 11, len(self.brut)))
            n = min(self.BORD, len(bout))
            bout[len(bout) - n:] *= np.linspace(1, 0, n) ** 2
        else:
            bout = poser(self.brut, self.humeur)
            self.sortie.append(bout)
        force = _force(self.brut)
        _usuelles[self.qui] = _usuelles.get(self.qui, force) * .7 + force * .3
        return bout


def raconter(bande, reponse, voix):
    """Dit cette réponse sur la bande, une idée après l'autre. La première s'entend pendant que le moteur la fait encore ; les suivantes, en avance, arrivent entières. La musique de chacune entre dès que sa voix est finie."""
    _libre.clear()
    try:
        _raconter(bande, reponse, voix)
    finally:
        _libre.set()


def _raconter(bande, reponse, voix):
    pause, casse, accident, halo = 0.0, glitch.actif(), None, None
    def poser_sur(son, finie=False):
        if not accident:
            return bande.voix(son, finie)
        deja, son = len(accident.eclats), accident.passer(son, finie)
        bande.voix(son, finie, halo.passer(son, finie))
        bande.eclats += [bande.place + int(ou * bande.cadence / CADENCE) for ou in accident.eclats[deja:]]
        if pause and (monte := halo.monter()) is not None:
            bande.musique(monte, bande.place - int(len(monte) * bande.cadence / CADENCE))
    while idee := reponse.prendre(bande.presse, bande.lasse):
        pose, lettres, fin, debut = Pose(voix, idee.ton), len(prononcer(idee.texte)), None, time.monotonic()
        accident, halo = casse and glitch.Voix(CADENCE, .7 if pause else 0.0), casse and glitch.Halo(CADENCE, idee.ton, memoire.reglage("halo"))
        bande.idee(idee.ton, pause)
        try:
            with contextlib.closing(couler(f"{idee.texte}, {idee.apres}" if idee.apres else idee.texte, voix, idee.ton)) as bouts:
                for bout in bouts:
                    if bande.coupee():
                        return
                    pose.recevoir(bout)
                    if idee.apres and (fin := pose.pause(lettres)):
                        break
                    if pose.sortie and not bande.a_sec():
                        poser_sur(pose.prendre())  # en plein élan
                    elif bande.presse():  # elle commence, ou le moteur l'a laissée à sec : assez d'avance pour finir sans s'arrêter, d'après sa vitesse du moment
                        fait = len(pose.brut) / CADENCE
                        vitesse, reste = (fait + .5) / (time.monotonic() - debut + .5 / _allure), lettres / 20 + .5 - fait  # vingt lettres par seconde, avec ses pauses, et le blanc du moteur
                        if pose.disponible() >= max(DEPART, .5 / vitesse, (1.3 / vitesse - 1) * reste):  # en plein jeu, il hésite et sa vitesse change sans cesse : 3 petits blancs sur 34 prises, 11 grands sans ces deux marges
                            poser_sur(pose.prendre())
            poser_sur(pose.finir(fin), True)
        except Exception:
            reponse.rendre()
            raise
        if idee.apres and not fin:
            reponse.aussi(idee)
        if bruits.volume > .01:
            musique = bande, np.concatenate((accident or pose).sortie), idee.ton, reponse.plus_rien(), bande.place, casse
            _orchestre.submit(_accompagner, *musique) if bande.canal else _accompagner(*musique)
        pause = VIRGULE if idee.apres else PAUSES[idee.ton]


def _accompagner(bande, son, humeur, derniere, place, sombre=False):
    try:
        if (musique := melodie.derriere(son, humeur, derniere, sombre)) is not None:
            bande.musique(musique, place)
    except Exception as e:  # sans elle, la voix se suffit
        print("Musique :", type(e).__name__, e)
