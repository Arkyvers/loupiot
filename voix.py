"""La voix de JARVIS : une voix vivante si l'utilisateur en a choisi une (timbre.py) ; sinon Henri, en ligne, ou Tom, sur ce PC, en mode privé ou sans Internet."""
import asyncio
import io
import math
import sys
import threading
import time
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

import direct
import memoire
import timbre

if not memoire.PARTAGE:
    import edge_tts

ICI = Path(__file__).resolve().parent
EN_LIGNE, LOCALE = ICI / "jarvis_voix.mp3", ICI / "jarvis_voix.wav"
_une_a_la_fois = threading.Lock()  # le PC et le téléphone parlent parfois ensemble, et espeak, qui découpe les mots, ne supporte pas deux phrases à la fois


def volume():
    """Son volume à lui, de 20 à 200 pour cent."""
    try:
        return max(20, min(200, int(memoire.reglage("volume_voix") or 100)))
    except ValueError:
        return 100


def facteur(pour_cent):
    """200 s'entend deux fois plus fort que 100, et 50 deux fois moins : dix décibels à chaque fois."""
    return 10 ** (math.log2(pour_cent / 100) / 2)


def amplifier(son, pour_cent):
    """Ce son (de -1 à 1) à ce volume. Les pics qui dépasseraient sont baissés un instant, avec ce qui les entoure : écrêtés, ils grésilleraient."""
    son, bloc, autour, plafond = son * facteur(pour_cent), 220, 6, .97  # des pas de 5 ms, et 30 ms de chaque côté : plus long qu'une vibration de la voix, plus court qu'une syllabe
    crete = np.abs(son).reshape(len(son), -1).max(1)
    if crete.max(initial=0) <= plafond:
        return son
    pics = np.pad(crete, (0, -len(crete) % bloc)).reshape(-1, bloc).max(1)
    permis = np.lib.stride_tricks.sliding_window_view(np.pad(plafond / np.maximum(pics, plafond), 2 * autour, mode="edge"), 2 * autour + 1).min(1)
    cloche = np.hanning(2 * autour + 3)[1:-1]
    retenue = np.convolve(permis, cloche / cloche.sum(), "valid")
    suivi = np.interp(np.arange(len(son)), (np.arange(len(pics)) + .5) * bloc, retenue)
    return np.clip(son * (suivi if son.ndim == 1 else suivi[:, None]), -plafond, plafond)


@lru_cache(8)
def _passage(de, vers):
    """(haut, bas, voisins, poids) d'une cadence à l'autre : chaque échantillon de sortie est la somme pesée de ses voisins d'entrée, sans rien laisser passer que l'une des deux ne puisse porter."""
    haut, bas = vers // math.gcd(de, vers), de // math.gcd(de, vers)
    coupe, voisins = .92 * min(1, vers / de), math.ceil(24 * max(1, de / vers))
    t = np.arange(1 - voisins, voisins + 1) - np.arange(haut)[:, None] / haut
    poids = np.sinc(coupe * t) * np.i0(8 * np.sqrt(np.clip(1 - (t / voisins) ** 2, 0, 1)))
    return haut, bas, voisins, (poids / poids.sum(1, keepdims=True)).astype(np.float32)


def convertir(son, de, vers, a=0, b=None):
    """Ce son à une autre cadence, de l'échantillon a à l'échantillon b. Morceau par morceau ou d'un coup, le résultat est le même : aucune couture."""
    b = math.ceil(len(son) * vers / de) if b is None else b
    if de == vers:
        return np.asarray(son[a:b], np.float32)
    haut, bas, voisins, poids = _passage(de, vers)
    large = np.pad(np.asarray(son, np.float32), ((voisins, voisins),) + ((0, 0),) * (son.ndim - 1))
    voisinages, sortie = np.lib.stride_tricks.sliding_window_view(large, 2 * voisins, 0), []
    for debut in range(a, b, 1 << 14):
        ou = np.arange(debut, min(b, debut + (1 << 14))) * bas
        sortie.append(np.einsum("n...k,nk->n...", voisinages[ou // haut + 1], poids[ou % haut]))
    return np.concatenate(sortie) if sortie else np.zeros((0, *son.shape[1:]), np.float32)


class Bande:
    """Ce qu'elle dit, posé pendant que le haut-parleur le lit : la suite arrive sans couture, et la musique entre quand elle est prête. Tout s'y compte en échantillons de la sortie, depuis le début.
    Windows lit directement cette mémoire, sans rien demander au programme : un PC occupé, même en plein jeu, ne la fait pas hacher. Sans canal, rien ne se joue : c'est le fichier du téléphone."""
    LONGUEUR, MARGE, AVANCE = 20, .03, .6  # secondes : de chaque son de pygame ; ce que le haut-parleur a peut-être déjà pris ; en dessous, elle va manquer de mots
    AUTOUR = 14 * 220  # échantillons : ce que `amplifier` regarde de chaque côté d'un pic
    sonne = 0.0  # jusqu'à quand sonnent les dernières notes

    def __init__(self, canal=None, coupee=lambda: False):
        self.canal, self.coupee, self.cadence, self.voies = canal, coupee, timbre.CADENCE, 2
        self.mix, self.sons, self.memoires, self.forces, self.tons = np.zeros((0, 2), np.float32), [], [], [], []
        self.eclats = []  # où sa voix bégaie, en mode rebelle
        self.place = self.fin = self.bout = self.joues = 0  # où commence l'idée en cours, où finissent les mots, où finit tout ; les sons confiés au canal
        self.depart = self.arret = self.erreur = None
        self.finie = False
        self.libre, self._verrou = time.monotonic(), threading.Lock()
        if canal:
            import pygame
            self.pygame, (self.cadence, _, self.voies) = pygame, pygame.mixer.get_init()
            if self.libre < Bande.sonne:  # les dernières notes de sa phrase d'avant
                canal.fadeout(120)
                self.libre += .12
            self._allonger(1)  # tout de suite, pendant que le moteur cherche ses premiers mots

    # --- Ce qui s'y pose

    def idee(self, humeur, pause=0.0):
        """Une nouvelle idée, après ce silence."""
        self.humeur = humeur
        self.place = self.fin + int(pause * self.cadence) * (self.fin > 0)
        self._brut, self._pose, self._halo, self._pose_halo = np.zeros(0, np.float32), 0, np.zeros((0, 2), np.float32), 0

    def _suite(self, brut, pose, finie):
        """Jusqu'où cette piste peut partir, et ce morceau à la cadence de la sortie. Le dernier millième attend ses voisins."""
        jusqu_a = math.ceil(len(brut) * self.cadence / timbre.CADENCE) if finie else max(pose, int((len(brut) - 25) * self.cadence / timbre.CADENCE))
        return jusqu_a, convertir(brut, timbre.CADENCE, self.cadence, pose, jusqu_a) if jusqu_a > pose else None

    def voix(self, son, finie=False, halo=None):
        """La suite de cette idée, à la cadence du moteur. `halo` : ce qui brille autour d'elle, en stéréo ; il peut finir après elle, et ne compte pas dans ses mots."""
        self._brut = np.concatenate([self._brut, son])
        jusqu_a, y = self._suite(self._brut, self._pose, finie)
        if y is not None:
            with self._verrou:
                self.place += max(0, self._trop_tard() - self.place - self._pose)  # le moteur a hésité : mieux vaut un petit blanc qu'un mot perdu
                self._poser_voix(y, .91 * 10 ** (timbre.FORCES[self.humeur] / 20), self.place + self._pose, not self._pose)
            self._pose = jusqu_a
        if halo is not None:
            self._halo = np.concatenate([self._halo, halo])
            jusqu_a, y = self._suite(self._halo, self._pose_halo, finie)
            if y is not None:
                with self._verrou:
                    self._meler(self.place + self._pose_halo, y)
                self._pose_halo = jusqu_a

    def _poser_voix(self, y, plein, ou, neuve):
        """`plein` : la force d'une syllabe franche, pour que ses yeux vivent avec sa voix."""
        if neuve:
            self.tons.append((ou / self.cadence, self.humeur))
        pas = self.cadence // 20
        rangs = np.arange(ou, ou + len(y)) // pas
        self.forces += [0.0] * (int(rangs[-1]) + 1 - len(self.forces))
        for rang, force in enumerate(np.bincount(rangs - rangs[0], np.abs(y) if y.ndim == 1 else np.abs(y).mean(1)) / pas / plein, int(rangs[0])):
            self.forces[rang] = min(1.0, self.forces[rang] + float(force))
        self._meler(ou, np.repeat(y[:, None], 2, 1) if y.ndim == 1 else y)
        self.fin = ou + len(y)

    def musique(self, son, place):
        """La petite musique de l'idée posée là. Ce qui est déjà lu est passé ; le reste entre en douceur."""
        y = convertir(son, timbre.CADENCE, self.cadence)
        with self._verrou:
            if (passe := self._trop_tard() - place) > 0:
                y, place = y[passe:], place + passe
                n = min(len(y), self.cadence // 4)
                y[:n] *= (np.linspace(0, 1, n, dtype=np.float32) ** 2)[:, None]
            if len(y):
                self._meler(place, y)

    def son(self, son, cadence, humeur, mots=None):
        """Un son déjà fait, en stéréo : une ancienne voix, un petit bruit. `mots` : les secondes où elle parle, si ses notes durent plus longtemps."""
        self.idee(humeur)
        y = convertir(son, cadence, self.cadence)
        pas = self.cadence // 20
        blocs = np.abs(y[:len(y) // pas * pas]).mean(1).reshape(-1, pas).mean(1)
        with self._verrou:
            self._poser_voix(y, np.percentile(blocs, 95) or 1 if len(blocs) else 1, max(self.place, self._trop_tard()), True)
            self.fin = min(self.fin, self.place + int(mots * self.cadence)) if mots else self.fin

    def fichier(self, chemin, humeur):
        """Un son écrit par une ancienne voix."""
        points = self.pygame.sndarray.array(self.pygame.mixer.Sound(chemin)).astype(np.float32) / 32768
        self.son(np.repeat(points[:, None], 2, 1) if points.ndim == 1 else points[:, :2], self.cadence, humeur)

    def _allonger(self, bout):
        n = self.LONGUEUR * self.cadence
        while len(self.mix) < bout:
            self.mix = np.concatenate([self.mix, np.zeros((n, 2), np.float32)])
            if self.canal:
                son = self.pygame.mixer.Sound(buffer=bytes(2 * n * self.voies))
                self.memoires.append(self.pygame.sndarray.samples(son))
                self.sons.append(son)

    def _meler(self, ou, y):
        bout, n = ou + len(y), self.LONGUEUR * self.cadence
        self._allonger(bout)
        self.mix[ou:bout] += y
        self.bout = max(self.bout, bout)
        if not self.canal:
            return
        if self.depart:
            Bande.sonne = self.depart + self.bout / self.cadence
        a, b = max(ou - self.AUTOUR, self._trop_tard()), min(bout + self.AUTOUR, len(self.mix))  # un pic baisse aussi ce qui l'entoure
        debut = max(0, a - self.AUTOUR) // 220 * 220
        points = (amplifier(self.mix[debut:b + self.AUTOUR], volume())[a - debut:b - debut] * 32767).astype(np.int16)
        points = points.mean(1).astype(np.int16) if self.voies == 1 else np.pad(points, ((0, 0), (0, self.voies - 2)))
        for rang in range(a // n, (b - 1) // n + 1):
            de, vers = max(a, rang * n), min(b, (rang + 1) * n)
            self.memoires[rang][de - rang * n:vers - rang * n] = points[de - a:vers - a]

    # --- Ce qui se joue

    def lancer(self):
        self.canal.play(self.sons[0])
        self.depart, self.joues = time.monotonic(), 1
        Bande.sonne = self.depart + self.bout / self.cadence

    def lecture(self):
        """Où en est le haut-parleur."""
        return int(((self.arret or time.monotonic()) - self.depart) * self.cadence) if self.depart else 0

    def _trop_tard(self):
        return self.lecture() + int(self.MARGE * self.cadence) if self.depart else 0

    def suspendre(self, oui):
        """Elle se tait au milieu d'un mot, puis reprend au même endroit."""
        if oui:
            self.canal.pause()
            self.arret = time.monotonic()
        else:
            self.canal.unpause()
            self.depart, self.arret = self.depart + time.monotonic() - self.arret, None
            Bande.sonne = self.depart + self.bout / self.cadence

    def suivre(self):
        """Confie au canal le son suivant : il n'en garde qu'un d'avance."""
        if self.joues < len(self.sons) and self.canal.get_queue() is None:
            self.canal.queue(self.sons[self.joues])
            self.joues += 1

    def prete(self):
        """Vrai si elle peut commencer : timbre.raconter ne pose ses premiers mots que quand elle a de quoi ne pas s'arrêter en route."""
        return self.fin > 0 and time.monotonic() >= self.libre

    def presse(self):
        """Vrai si elle n'a pas commencé, ou si elle va manquer de mots : ce qui est prêt se donne tout de suite."""
        return bool(self.canal) and (not self.depart or self.fin - self.lecture() < self.AVANCE * self.cadence)

    def a_sec(self):
        """Vrai si le haut-parleur a tout lu."""
        return bool(self.depart) and self.lecture() >= self.fin

    def lasse(self):
        """Vrai si l'on n'attend plus la suite : une action ou un accord la retient, `parler` la dira."""
        return self.coupee() or bool(self.depart) and self.lecture() > self.fin + self.cadence

    def muette(self):
        """Vrai si elle a dit tous ses mots. Ses dernières notes peuvent encore sonner."""
        return not self.fin or bool(self.depart) and self.lecture() >= self.fin


async def _henri(texte, fichier):
    await asyncio.wait_for(edge_tts.Communicate(texte, "fr-FR-HenriNeural", rate="+8%", pitch="-2Hz").save(str(fichier)), 8)


@lru_cache(1)
def _locale():
    sys.path.append(str(ICI / "Workspace" / "Studio" / "Lib"))
    import onnxruntime
    from piper_tts import PiperVoice
    chemin = ICI / "Workspace" / "Studio" / "Voix" / ("fr_FR-siwis-medium.onnx" if memoire.PARTAGE else "fr_FR-tom-medium.onnx")  # la licence de Tom ne permet pas de le distribuer
    voix, options = PiperVoice.load(chemin), onnxruntime.SessionOptions()
    options.enable_cpu_mem_arena = False  # sinon il garde pour toujours la mémoire de sa plus longue phrase, jusqu'à plus d'un gigaoctet
    voix.session = onnxruntime.InferenceSession(str(chemin), options, providers=["CPUExecutionProvider"])
    return voix


def carillon():
    """Trois notes douces pour le réveil, fabriquées ici : aucun son à livrer."""
    import pygame
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    cadence, _, canaux = pygame.mixer.get_init()
    t, onde = np.arange(int(cadence * 2.6)) / cadence, 0
    for rang, note in enumerate((523.25, 659.25, 783.99)):
        d = np.clip(t - rang * .3, 0, None)
        onde = onde + (t >= rang * .3) * np.exp(-2.8 * d) * (np.sin(2 * np.pi * note * d) + .3 * np.sin(4 * np.pi * note * d))
    points = (onde / np.abs(onde).max() * .7 * 32767).astype(np.int16)
    return pygame.sndarray.make_sound(points if canaux == 1 else np.repeat(points[:, None], canaux, axis=1).copy(order="C"))


def en_wav(son, cadence=timbre.CADENCE):
    """Ce son, dans un fichier prêt à jouer."""
    sortie = io.BytesIO()
    with wave.open(sortie, "wb") as fichier:
        fichier.setparams((1 if son.ndim == 1 else 2, 2, cadence, 0, "NONE", ""))
        fichier.writeframes((np.clip(son, -1, 1) * 32767).astype("<i2").tobytes())
    return sortie.getvalue()


def raconter(bande, reponse, prive=False):
    """Pose cette réponse sur la bande, à mesure qu'elle s'écrit. Les anciennes voix la disent d'un bloc, une fois écrite."""
    if choisie := timbre.choisie():
        try:
            return timbre.raconter(bande, reponse, choisie)
        except Exception as e:  # l'ancienne voix finit la réponse : mieux vaut changer de timbre que se taire
            print("Voix vivante indisponible :", type(e).__name__, e)
    texte, ton = "", None
    while idee := reponse.prendre(lambda: False, bande.coupee):
        texte, ton = f"{texte} {idee.texte}".strip(), ton or idee.ton
    if texte:
        bande.fichier(generer(texte, prive, vivante=False), ton)


def generer(texte, prive=False, pour="", tons=None, vivante=True):
    """Fabrique le son de ce texte et rend son fichier. `pour` : un autre fichier, quand le PC parle peut-être en même temps. `tons` : une liste où noter (seconde, humeur) à chaque changement."""
    en_ligne, locale = (f.with_stem(f"{pour}_voix") if pour else f for f in (EN_LIGNE, LOCALE))
    if vivante and (choisie := timbre.choisie()):
        try:
            bande = Bande()
            timbre.raconter(bande, direct.Reponse(texte), choisie)
            if tons is not None:
                tons.extend((round(quand, 2), ton) for quand, ton in bande.tons)
            locale.write_bytes(en_wav(bande.mix[:bande.bout].mean(1)))  # sans stéréo : deux fois plus léger pour le téléphone
            return str(locale)
        except Exception as e:
            print("Voix vivante indisponible :", type(e).__name__, e)
    if not prive and not memoire.PARTAGE:
        try:
            asyncio.run(_henri(texte, en_ligne))
            return str(en_ligne)
        except Exception as e:
            print("Voix en ligne indisponible :", type(e).__name__)
    with _une_a_la_fois, wave.open(str(locale), "wb") as fichier:
        _locale().synthesize_wav(texte, fichier)
    return str(locale)
