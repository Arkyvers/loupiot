"""Les voix vivantes de Loupiot : le moteur Pocket TTS de Kyutai (code MIT, modèle CC BY 4.0), caché sur ce PC et joignable de ce PC seulement.
Une voix est un dossier de Moteur/voix : sa fiche, et un fichier par humeur. Changer d'humeur, c'est changer de fichier : rien à relancer, aucune attente."""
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

COURANTES = "Oui ?", "Oui, dis-moi ?", "Une petite seconde.", "C'est fait."  # toujours une de prête, et jamais deux fois la même prise. « Un instant. » seul sort en charabia

_atelier, _avance, _verrou_avance = ThreadPoolExecutor(1, thread_name_prefix="voix"), {}, threading.Lock()  # _avance : {(texte, voix, humeur): sons déjà commandés}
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


def avancer(texte, humeur):
    """Fabrique cette phrase avant qu'elle soit demandée. Si elle ne sert finalement pas, elle est oubliée."""
    if not (voix := choisie()):
        return
    with _verrou_avance:
        _avance.setdefault((texte, voix, humeur), deque()).append(_atelier.submit(_fabriquer, texte, voix, humeur))
        for vieille in [cle for cle in _avance if cle[0] not in COURANTES][:-4]:
            del _avance[vieille]


def dire(texte, voix, humeur="calme"):
    """Le son de ce texte, de -1 à 1 : déjà prêt s'il a été demandé d'avance."""
    with _verrou_avance:
        prets = _avance.get((texte, voix, humeur))
        pret = prets.popleft() if prets else None
    if texte in COURANTES and humeur == "calme":
        avancer(texte, humeur)  # la prochaine fois
    if pret:
        try:
            return pret.result(8)
        except Exception as e:
            print("Voix préparée d'avance :", type(e).__name__)
    return _fabriquer(texte, voix, humeur)


def _fabriquer(texte, voix, humeur, delai=None):
    """Une phrase, par le moteur. Une erreur s'il ne répond pas à temps."""
    port, fichier = _pret(), _fichier(voix, humeur)
    if (port, fichier) in _lues:
        return _demander(texte, voix, fichier, port, delai)
    with _verrou_voix:  # deux demandes qui lui font lire la même voix pour la première fois se gênent : l'une échoue
        son = _demander(texte, voix, fichier, port, delai)
        _lues.add((port, fichier))
        return son


def _demander(texte, voix, fichier, port, delai):
    limite, a_dire = uuid.uuid4().hex, prononcer(texte)
    adresse = f"http://127.0.0.1:{_guichet.server_port}/{voix}/{fichier.name}"
    corps = "".join(f'--{limite}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n' for nom, valeur in (("text", a_dire), ("voice_url", adresse))) + f"--{limite}--\r\n"
    fin, brut = time.monotonic() + (delai or 5 + len(a_dire) / 15), b""
    demande = urllib.request.Request(f"http://127.0.0.1:{port}/tts", corps.encode(), {"Content-Type": f"multipart/form-data; boundary={limite}"})
    with urllib.request.urlopen(demande, timeout=6) as reponse:
        while bloc := reponse.read(1 << 14):
            brut += bloc
            if time.monotonic() > fin:
                raise TimeoutError("la voix prend trop de temps")
    debut = brut.find(b"data") + 8
    son = np.frombuffer(brut[debut:debut + (len(brut) - debut) // 2 * 2], "<i2") / 32768
    if debut < 8 or len(son) < CADENCE // 10 or not np.abs(son).max() > .01:
        raise RuntimeError("la voix est vide")
    return son


def prechauffer():
    """Au démarrage : le moteur lancé et chacune de ses humeurs déjà lue, pour que sa première phrase n'attende pas."""
    voix = choisie()
    try:
        for f in (MOTEUR / "voix" / voix).glob("*.safetensors") if voix else ():
            melodie.derriere(_fabriquer("Oui, je suis là.", voix, f.stem), "calme")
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


def regrouper(phrases):
    """Deux phrases de même humeur se disent d'un seul élan quand la première est très courte : c'est plus naturel. Pas davantage : une longue phrase se ferait attendre."""
    idees = []
    for phrase, humeur in phrases:
        if idees and idees[-1][1] == humeur and len(idees[-1][0]) < 25 and len(idees[-1][0]) + len(phrase) < 60:
            idees[-1] = f"{idees[-1][0]} {phrase}", humeur
        else:
            idees.append((phrase, humeur))
    return idees


def morceaux(phrases, voix, suite=None):
    """Une idée après l'autre, dès qu'elle est prête : (son stéréo, secondes de voix, forces, humeur). Les notes d'une idée finissent de sonner sous la suivante.
    `suite()` rend les idées qui manquent : elle n'est appelée qu'une fois le début fabriqué, car le cerveau les écrit peut-être encore."""
    idees, reste, rang = regrouper(phrases), np.zeros((0, 2)), 0
    while rang < len(idees):
        phrase, humeur = idees[rang]
        rang += 1
        son, derniere = poser(dire(phrase, voix, humeur), humeur), rang == len(idees) and not suite
        duree = -(-(len(son) + (0 if derniere else int(PAUSES[humeur] * CADENCE))) // BLOC) * BLOC
        musique = melodie.derriere(son, humeur, derniere) if bruits.volume > .01 else None
        tout = np.zeros((max(duree, len(reste), 0 if musique is None else len(musique)), 2))
        for piste in (son[:, None], reste, musique):
            if piste is not None:
                tout[:len(piste)] += piste
        forces = np.zeros(duree // BLOC)
        blocs = np.abs(son[:len(son) // BLOC * BLOC]).reshape(-1, BLOC).mean(1)
        forces[:len(blocs)] = np.clip(blocs / (np.percentile(blocs, 95) or 1), 0, 1) if len(blocs) else 0
        yield (tout if derniere else tout[:duree]), duree / CADENCE, forces, humeur
        reste = tout[duree:]
        if rang == len(idees) and suite:
            idees, suite = idees + suite(), None
            if rang == len(idees) and len(reste):
                yield reste, len(reste) / CADENCE, np.zeros(0), humeur  # finalement, rien de plus à dire : ses notes finissent de sonner
