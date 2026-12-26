"""La voix de JARVIS : une voix vivante si l'utilisateur en a choisi une (timbre.py) ; sinon Henri, en ligne, ou Tom, sur ce PC, en mode privé ou sans Internet."""
import asyncio
import io
import math
import sys
import threading
import wave
from functools import lru_cache
from pathlib import Path

import humeur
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
    import numpy as np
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


def au_volume(son):
    """Un son prêt à jouer, au volume choisi."""
    if (pour_cent := volume()) == 100:
        return son
    import numpy as np
    import pygame
    points = pygame.sndarray.array(son).astype(np.float32) / 32768
    return pygame.sndarray.make_sound((amplifier(points, pour_cent) * 32767).astype(np.int16).copy(order="C"))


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
    import numpy as np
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
    import numpy as np
    sortie = io.BytesIO()
    with wave.open(sortie, "wb") as fichier:
        fichier.setparams((1 if son.ndim == 1 else 2, 2, cadence, 0, "NONE", ""))
        fichier.writeframes((np.clip(son, -1, 1) * 32767).astype("<i2").tobytes())
    return sortie.getvalue()


def en_morceaux(phrases, prive=False, suite=None):
    """Ce qu'il faut jouer, une idée après l'autre, dès qu'elle est prête : (son, secondes de voix, forces, humeur). Les anciennes voix font un seul morceau, sans mesure.
    `suite()` attend et rend les idées que le cerveau écrit encore."""
    texte = " ".join(phrase for phrase, _ in phrases)
    if choisie := timbre.choisie():
        idees = timbre.regrouper(phrases)

        def la_suite():
            nonlocal suite
            demander, suite = suite, None
            nouvelles = demander()
            idees.extend(nouvelles)
            return nouvelles
        try:
            for son, *mesures in timbre.morceaux(phrases, choisie, suite and la_suite):
                yield io.BytesIO(en_wav(son)), *mesures
                del idees[:1]
            return
        except Exception as e:  # l'ancienne voix finit la réponse : mieux vaut changer de timbre que se taire
            print("Voix vivante indisponible :", type(e).__name__, e)
            texte = " ".join(idee for idee, _ in idees + (suite() if suite else []))
            if not texte:
                return
    yield generer(texte, prive), None, None, phrases[0][1]


def generer(texte, prive=False, pour="", tons=None):
    """Fabrique le son de ce texte et rend son fichier. `pour` : un autre fichier, quand le PC parle peut-être en même temps. `tons` : une liste où noter (seconde, humeur) à chaque changement."""
    en_ligne, locale = (f.with_stem(f"{pour}_voix") if pour else f for f in (EN_LIGNE, LOCALE))
    if choisie := timbre.choisie():
        try:
            import numpy as np
            sons, quand = [], 0.0
            for son, secondes, _, ton in timbre.morceaux(humeur.placer(texte), choisie):
                sons.append(son.mean(1))  # sans stéréo : deux fois plus léger pour le téléphone
                if tons is not None:
                    tons.append((round(quand, 2), ton))
                quand += secondes
            locale.write_bytes(en_wav(np.concatenate(sons)))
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
