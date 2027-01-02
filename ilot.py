"""Les yeux de JARVIS : une petite île noire en haut de l'écran. Elle laisse passer les clics et s'efface sous la souris."""
import ctypes
import gc
import math
import random
import re
import sys
import textwrap
import threading
import time
from ctypes import wintypes

import psutil
import win32api
import win32con
import win32gui
import win32print
import win32process
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import bruits
import jeux
import tenues

LARGEUR, HAUTEUR = 620, 72  # à 100 % ; tout suit ensuite le zoom choisi dans Windows
ZOOM = max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96)
FIN = 2 if ZOOM >= 1.5 and (2 * ZOOM).is_integer() else 4  # le dessin est fait trop grand puis réduit, pour des bords lisses ; un écran fin en demande moins
TRAIT = round(FIN * ZOOM)  # points dessinés par point logique
TAILLE = LARGEUR * TRAIT // FIN, HAUTEUR * TRAIT // FIN  # la fenêtre, en vrais points d'écran
SOMMEIL = 300
LOIN = -32000, -32000  # hors de vue, où que soient les écrans
LETTRES = 52  # par ligne de texte affichée
CHANT = "♪"  # à la place d'une phrase : il parle loupiot (langue.py), ses yeux dansent et des notes s'envolent
AMBIANCES = (("musique", r"spotify|deezer"), ("film", r"netflix|youtube|twitch|disney|crunchyroll|prime video|vlc"),
             ("concentre", r"code\.exe|visual studio|powershell|terminal|claude|blender|unreal"), ("curieux", r"discord|whatsapp|messenger"))

_verrou = threading.Lock()
_carte = False  # une carte est ouverte sous les yeux
_base, _parole, _accord, _bref = "reveil", None, None, None  # _parole : (texte, début, niveaux de la voix) ; _bref : (humeur, fin, fait-elle du bruit)
_saluee = False
_silence = False  # ce qui se passe vient du téléphone : personne n'est peut-être devant le PC
_ton = "calme"  # l'humeur de la phrase qu'elle dit
suivre_souris = True  # faux : elle reste sur l'écran principal
_lieu = 0, 0  # le coin de l'écran où elle est, ou vers lequel elle va : ses cartes s'y ouvrent
rebelle = lambda: False  # jarvis_vocal y met la question « le mode rebelle répond-il en ce moment ? »
_eclat = -9.0  # quand sa voix a bégayé pour la dernière fois
tenue = lambda: tenues.DEPART  # jarvis_vocal y met le choix de l'utilisateur
_habit = tenues.de(tenues.DEPART)  # ce qu'il porte en ce moment ; le mode rebelle garde le sien
_sombre = False  # une tenue néon : mêmes gestes, autres couleurs
_rebelle = False  # celle du mode rebelle : elle seule a le regard insolent, les mots qui se décodent, les manies et les bruits glitchés
_essayages = 0  # combien de fois il s'est changé : choisir vite plusieurs tenues rejoue la scène à chaque fois
danse = lambda: None  # jarvis_vocal y met ce que joue le PC : cinq forces de 0 à 1, des graves aux aigus, ou None (danse.py)
discret = lambda: False  # jarvis_vocal y met la question « ce fil travaille-t-il pour le téléphone ? »
_dernier = time.monotonic()


def _noter(**valeurs):
    global _dernier
    with _verrou:
        globals().update(valeurs)
        _dernier = time.monotonic()


def lieu():
    return _lieu


def statut(texte):
    """Traduit l'état affiché dans la fenêtre de JARVIS."""
    avant, humeur = _base, next((h for mot, h in (("Micro coupé", "muet"), ("panne", "triste"), ("indisponible", "triste"), ("réfléchis", "reflechit"), ("Travail", "travaille"), ("réveille", "reveil")) if mot in texte), "calme")
    if humeur == "reveil" and _saluee:
        humeur = "fatigue"  # elle a déjà dit bonjour, mais son oreille n'est pas prête
    _noter(_silence=discret(), _base=humeur)
    if humeur == "calme" and avant in ("muet", "fatigue"):
        reagir("reprend", 1)  # elle entend de nouveau


def saluer():
    """Elle ouvre les yeux, juste avant sa première phrase : pendant qu'elle parle, on ne le verrait pas."""
    global _saluee
    _saluee = True
    if _base == "reveil":
        _noter(_base="fatigue")
    reagir("bonjour", 1.5)


def parle(texte, niveaux=()):
    """`niveaux` : force de la voix de 0 à 1, toutes les 50 ms ; la liste peut s'allonger pendant qu'elle parle."""
    if texte == CHANT and not (_bref and _bref[0] in ("amour", "content", "clin") and time.monotonic() < _bref[1]):  # ses cœurs reviennent juste après
        reagir("chante", max(1.1, len(niveaux) * .05), bruit=False)  # un petit bruit dure à peine : ses notes finissent de s'envoler
    _noter(_parole=(texte, time.monotonic(), niveaux) if texte else None, **{"_ton": "calme"} if texte else {})


def completer(texte):
    """La suite de sa phrase est connue : ses yeux l'écrivent, et sa voix continue."""
    if parole := _parole:
        _noter(_parole=(texte, *parole[1:]))


def ton(humeur):
    """Son visage pendant cette phrase : elle sourit d'une bonne nouvelle, elle plisse les yeux quand elle taquine."""
    _noter(_ton=humeur)


def niveau(t):
    parole = _parole
    if not parole:
        return 0.0
    rang = int((t - parole[1]) / .05)
    if len(parole[2]):
        return float(parole[2][rang]) if rang < len(parole[2]) else 0.0
    return .5 + .4 * math.sin(t * 9)


def carte(ouverte, avalee=False, bruit=True):
    """`avalee` : la carte revient dans les yeux, au lieu de partir ailleurs."""
    _noter(_carte=ouverte)
    if avalee:
        reagir("avale", .6, bruit=bruit)


def demande(texte):
    _noter(_silence=discret(), _accord=texte or None)


def reagir(humeur, duree=1.6, eveil=True, bruit=True):
    global _bref
    bref = (humeur, time.monotonic() + duree, bruit and eveil and not discret())
    if eveil:
        _noter(_bref=bref)
    else:
        _bref = bref  # une manie ne l'empêche pas de s'endormir


def eclat():
    """Sa voix bégaie : son image saute en même temps."""
    global _eclat
    _eclat = time.monotonic()


def passage(sombre):
    """Elle change de tenue, puis rend la main : sa phrase, dite trop tôt, cacherait la scène."""
    nom = "rebelle" if sombre else "repenti"
    reagir(nom, PASSAGES[nom])
    time.sleep(PASSAGES[nom] - .1)


def habiller():
    """Il met sa nouvelle tenue : il tourne sur lui-même, et elle est là quand il rouvre les yeux. Rend la main quand on la voit."""
    global _essayages
    _essayages += 1
    reagir("habille", 1.9)
    time.sleep(.9)


def bruyante(humeur, programme=""):
    """Elle ne fait jamais de bruit toute seule : ni pour ses manies, ni pour une demande venue du téléphone. Un film commence : elle sort sur la pointe des pieds."""
    bref = _bref
    if humeur in SCENES and ambiance(programme) == "film":
        return False
    return bref[2] if bref and bref[0] == humeur else not _silence


def ambiance(programme):
    return next((nom for nom, motif in AMBIANCES if re.search(motif, programme, re.I)), "calme")


def page(texte, ecoule):
    """Le morceau de phrase à montrer, au rythme de la voix."""
    morceaux = textwrap.wrap(texte, LETTRES) or [""]
    for morceau in morceaux:
        ecoule -= len(morceau) / 15
        if ecoule < 0:
            return morceau
    return morceaux[-1]


def choisir(maintenant, programme, plein_ecran):
    """(humeur, texte). None : l'île se cache, pour ne pas gêner un jeu ou un film en plein écran."""
    with _verrou:
        base, parole, accord, bref, dernier = _base, _parole, _accord, _bref, _dernier
    if accord:
        return "attend", accord if len(accord) <= LETTRES else accord[:LETTRES - 1] + "…"
    if parole and parole[0] != CHANT:
        return "parle", page(parole[0], maintenant - parole[1])
    if parole and not plein_ecran:
        return "chante", ""
    if bref and maintenant < bref[1] and not (plein_ecran and bref[0] == "chante"):  # un petit bruit s'entend : inutile de surgir devant un jeu
        return bref[0], ""
    if base in ("reflechit", "travaille"):
        return base, ""
    if _carte:
        return "montre", ""
    if plein_ecran:
        return None, ""
    if base != "calme":
        return base, ""
    if danse() is not None:
        return "danse", ""
    autour = ambiance(programme)
    if autour == "calme" and maintenant - dernier > SOMMEIL:
        autour = "dort"
    elif autour == "calme" and time.localtime().tm_hour < 6:
        autour = "fatigue"
    return autour, ""


def pic(e, sommet, demi):
    """Une bosse douce : 0, puis 1 au sommet, puis 0."""
    ecart = abs(e - sommet) / demi
    return math.cos(ecart * math.pi / 2) ** 2 if ecart < 1 else 0.0


def marche(e, debut, duree):
    """Passe en douceur de 0 à 1."""
    p = max(0.0, min(1.0, (e - debut) / duree))
    return p * p * (3 - 2 * p)


def elan(e, debut, duree):
    """De 0 à 1, de plus en plus vite : ce qui jaillit ou qui tombe."""
    return max(0.0, min(1.0, (e - debut) / duree)) ** 2


def bondit(e, debut, duree):
    """De 0 à 1 en dépassant un peu."""
    p = max(0.0, min(1.0, (e - debut) / duree)) - 1
    return p * p * (2.7 * p + 1.7) + 1


SAUT, COUP, SECOUSSE, RAPPEL = math.pi / 7, .9, .95, 9.0  # secondes : un saut de joie, entre deux battements de cœur, entre deux alertes, avant de redemander
BATTEMENTS = (.45, .45 + COUP, .45 + 2 * COUP)
CHUTE = 1.1  # quand la larme touche le bas
AVANCE = .02  # un son sort 38 ms après l'ordre (mesuré), une image 15 à 20 : il part un peu plus tôt pour arriver avec elle

# Les temps forts de chaque humeur : (seconde, bruit, force, côté, élan donné au corps). Le même tableau lance le son et le mouvement : ils ne peuvent pas se décaler.
TEMPS = {
    "entend": ((0, "oui", 1, 0, {"h": 70, "l": -90}),),
    "reflechit": tuple((.314 + .18 * k + math.tau / 5 * n, f"pense{k}", .65 ** n, 0, {}) for n in range(4) for k in range(3)),  # quand chaque point est en haut
    "travaille": tuple(((k + .5) * math.pi / 4.5, ("tic", "toc")[k % 2], .82 ** k, 0, {}) for k in range(8)),  # quand le regard arrive au bout
    "attend": ((0, "demande", 1, 0, {}), (RAPPEL, "demande", .6, 0, {})),
    "content": (*((k * SAUT, f"hop{k}", 1, 0, {"h": 40}) for k in range(3)), *(((k + 1) * SAUT, "atterrit", 1, 0, {"h": -120, "l": 210}) for k in range(3))),
    "amour": ((0, "tendre", 1, 0, {}), *((b, "coeur", .8 ** k, 0, {}) for k, b in enumerate(BATTEMENTS))),
    "alerte": ((0, "alerte", 1, 0, {"h": 60}), (SECOUSSE, "alerte", .5, 0, {"h": 40})),
    "tourni": ((0, "tourni", 1, 0, {}),),
    "triste": ((.05, "triste", 1, 0, {"h": -40}), (CHUTE, "larme", 1, 0, {})),
    "bonjour": ((0, "bonjour", 1, 0, {"h": 110}), (.14, None, 0, 0, {"h": 60}), (.78, None, 0, 0, {"h": -120, "l": 210})),
    "au revoir": ((0, "au revoir", 1, 0, {}),),
    "muet": ((0, "muet", 1, 0, {}),),
    "reprend": ((0, "reprend", 1, 0, {"h": 80, "l": -90}),),
    "avale": ((.24, "avale", 1, 0, {"h": 150, "l": 260}),),
    "clin": ((.08, "clin", 1, 0, {}),),
    "file": ((0, "surprise", 1, 0, {"h": 60}), (.6, "zip", 1, 0, {}), (1.04, "clin", 1, 0, {}), (1.34, "ploc", 1, 0, {})),
    "file vite": ((.08, "zip", .6, 0, {}),),
    "revient": ((1, "boing", 1, 0, {"h": -190, "l": 330}), (1.3, None, 0, 0, {"h": -80, "l": 120})),
    "eternue": ((.72, None, 0, 0, {"h": -160, "l": 320}),),
    "rebelle": ((0, "rebelle", 1, 0, {"h": 60}), (.5, None, 0, 0, {"h": 190, "l": 330}), (.82, None, 0, 0, {"h": -90, "l": 150})),
    "repenti": ((0, "repenti", 1, 0, {}), (.3, None, 0, 0, {"h": 120, "l": 160})),
    "habille": ((0, "habille", 1, 0, {}), (.4, None, 0, 0, {"h": -90, "l": 260}), (.72, None, 0, 0, {"h": -60, "l": 90})),
}
ANNEAUX = {"entend": ((0, .6),), "reprend": ((.05, .6),), "alerte": ((0, .5), (SECOUSSE, .5)), "bonjour": ((.6, .8),), "avale": ((.28, .4),), "rebelle": ((.5, .7),), "repenti": ((.3, .6),), "habille": ((.42, .7),), "amour": tuple((b, .6) for b in BATTEMENTS)}  # (début, durée) d'une onde de lumière
POUFS = {"file": (.64, .5), "file vite": (.12, .4)}  # (début, durée) du petit nuage qu'elle laisse en partant
SCENES = {"file": 1.5, "file vite": .55, "revient": 1.7}  # secondes
PASSAGES = {"rebelle": 1.5, "repenti": 1.0}  # secondes
MUE = {"rebelle": .5, "repenti": .3, "habille": .4}  # l'instant où il change de tenue, les yeux fermés
CALMES = {"calme", "musique", "danse", "film", "concentre", "curieux", "dort", "fatigue"}  # rien de pressé à montrer


def visage(humeur, e):
    """(la pose, que les yeux rejoignent comme un ressort ; le geste, qui s'y ajoute sans retard et tombe donc pile sur le son). `e` : secondes depuis le début de l'humeur.
    joie : 1 sourit, -1 triste ; x None : ils suivent la souris ; clin : l'œil droit se ferme ; bx, by : toute l'île bouge ; l, h : elle grossit."""
    f, s = dict(o=1.0, joie=0.0, x=None, y=0.0, clin=0.0, large=1.0, joues=0.0, coeur=0.0), math.sin
    if humeur == "entend":
        return f | dict(o=1.3, large=1.12), dict(y=-3 * pic(e, .13, .13))
    if humeur == "reflechit":
        return f | dict(x=7 * s(e * 2.2), y=-4 + s(e * 4.4), o=.95), {}
    if humeur == "travaille":
        return f | dict(o=.55, x=0, large=1.1), dict(x=8 * s(e * 4.5))
    if humeur == "attend":  # deux petits sauts, un par syllabe de sa question, puis elle patiente
        q = e - RAPPEL if e > RAPPEL else e
        return f | dict(o=1.22, joie=-.12), dict(by=-3 * pic(q, .08, .1) - 5 * pic(q, .36, .2), y=-2 * pic(q, .4, .2) - 2.5 * abs(s((q - 1) * 3.2)) * marche(q, 1, .5))
    if humeur == "content":
        hop = abs(s(e * 7)) * (1 if e < 3 * SAUT else .25)
        return f | dict(joie=1, x=0, joues=1, large=1.15), dict(by=-5 * hop, y=-1.6 * abs(s(max(0, e - .05) * 7)) * (1 if e < 3 * SAUT else .25))  # les yeux suivent le corps avec un rien de retard
    if humeur == "amour":
        coup = sum(pic(e, b + .04, .09) + .65 * pic(e, b + .17, .09) for b in BATTEMENTS)  # deux coups par battement, comme le son
        return f | dict(x=0, joues=1, coeur=1, large=1.22), dict(large=.2 * coup, h=2.5 * coup, l=6 * coup, by=-1.5 * marche(e, 0, .5))
    if humeur == "alerte":
        q = e % SECOUSSE
        tremble = s(q * 26) * math.exp(-3.4 * q) * .7 ** min(4, e // SECOUSSE)
        return f | dict(o=1.3, large=1.1), dict(x=6.5 * tremble, bx=3 * tremble)
    if humeur == "tourni":
        fort = math.exp(-e * .6)
        return f | dict(o=.8, x=0), dict(x=7 * math.cos(e * 9) * fort, y=-5 * s(e * 9) * fort, bx=2.5 * math.cos(e * 9 - .6) * fort)
    if humeur == "musique":
        return f | dict(joie=.9, x=0, joues=.6), dict(x=6 * s(e * 3), y=-3 * abs(s(e * 6)), bx=2 * s(e * 3 - .5))
    if humeur == "danse":  # le reste suit le vrai son, dans Dessin._danser
        return f | dict(joie=.8, x=0, joues=.55), {}
    if humeur == "triste":
        return f | dict(o=.85, joie=-1, x=0, y=3), dict(h=-3 * pic(e, .5, .5), by=1.5 * pic(e, .5, .5))
    if humeur == "dort":
        return f | dict(o=.1, x=0, y=3, large=1.15), dict(y=s(e * 1.5))
    if humeur == "muet":  # non de la tête
        return f | dict(o=.7), dict(x=5 * s(e * 20) * math.exp(-5 * e), bx=2.5 * s(e * 20 - .5) * math.exp(-5 * e))
    if humeur == "reprend":  # le micro est rallumé : elle rouvre grand les yeux et fait oui
        return f | dict(o=1.3, x=0, large=1.1), dict(y=3 * pic(e, .32, .12) + 2 * pic(e, .58, .12), by=1.5 * pic(e, .32, .12) + pic(e, .58, .12))
    if humeur == "clin":
        return f | dict(clin=float(.05 < e < .75), joie=.35, x=2), dict(by=-2.5 * pic(e, .2, .18), bx=2 * pic(e, .3, .3))
    if humeur == "baille":
        long = pic(e, .75, .65)
        return f | dict(o=1.0 if e < .2 else .12, joie=.5, x=0, y=-2, large=1.2), dict(h=9 * long, l=-12 * long, x=2 * s(e * 34) * pic(e, 1.35, .15))
    if humeur == "s'étire":
        long = pic(e, .7, .65)
        return f | dict(o=.12 if .15 < e < 1.15 else 1.1, joie=.4, x=0), dict(l=52 * long, h=-8 * long, x=1.5 * s(e * 40) * pic(e, .7, .3))
    if humeur == "eternue":  # il inspire, puis tout part d'un coup
        return f | dict(o=1.25 if e < .4 else .45 if e < .68 else .05 if e < .95 else 1.1, x=0, joues=float(e > .7), y=-4 * marche(e, 0, .6) * (e < .7)), dict(h=6 * marche(e, .1, .55) * (e < .72), y=7 * pic(e, .78, .1), bx=5 * s((e - .72) * 38) * math.exp(-7 * max(0, e - .72)) * (e > .72))
    if humeur == "chantonne":
        doux = pic(e, 1.2, 1.2)
        return f | dict(joie=.85, x=0, joues=.5), dict(x=5 * s(e * 5.2) * doux, bx=4 * s(e * 5.2 - .6) * doux, y=-2 * abs(s(e * 5.2)) * doux)
    if humeur == "bonjour":  # un œil, puis l'autre, puis un sourire
        sourit = .5 < e < 1.2
        return f | dict(o=1.25 if e < .5 else 1.0, x=0, clin=float(e < .14), joie=float(sourit), joues=float(sourit), large=1.12 if sourit else 1.0), dict(by=-6 * pic(e, .64, .15), y=-2 * pic(e, .68, .16))
    if humeur == "rebelle":  # l'image se dérègle, ses yeux s'éteignent, puis se rallument au néon avec un air insolent
        casse = marche(e, .05, .4) * (e < .5)
        return f | (dict(o=1.2 if e < .12 else .06, x=0, large=1.1) if e < .5 else dict(o=1.15, x=0, joie=.25, large=1.16)), dict(bx=3 * s(e * 64) * casse, h=-7 * casse, l=-16 * casse, by=2 * casse - 6 * pic(e, .66, .16), y=-2 * pic(e, .7, .16))
    if humeur == "repenti":  # le contraire, plus court : elle cligne et redevient toute douce
        return f | (dict(o=.06, x=0) if e < .3 else dict(o=1.05, x=0, joie=.6, joues=.7, large=1.08)), dict(bx=2 * s(e * 58) * pic(e, .15, .15), by=-4 * pic(e, .45, .15))
    if humeur == "habille":  # il se regarde, tourne sur lui-même les yeux fermés, et découvre sa tenue
        mince = pic(e, .4, .2)
        return f | (dict(o=1.2, x=0, y=5, large=1.08) if e < .17 else dict(o=.06, x=0) if e < .42 else dict(o=1.1, x=0, joie=.9 * (e < 1.5), joues=1.0, large=1.14)), dict(
            l=-86 * mince, h=5 * mince, by=-6 * pic(e, .6, .17) - 2.5 * pic(e, .94, .14), y=-2 * pic(e, .66, .17))
    if humeur == "poussiere":  # quelque chose passe devant lui : il le suit des yeux, et sourit
        p, suit = marche(e, .1, 2.1), marche(e, 0, .25) * (1 - marche(e, 2.15, .3))
        return f | dict(o=1.12, x=0, large=1.06, joie=.55 * (e > 1.9)), dict(x=(18 * p - 9) * suit, y=(-4 + 7 * p + 1.5 * s(e * 4)) * suit)
    if humeur == "balaye":  # une ligne la relit de haut en bas : son image saute au passage
        return f, dict(bx=1.6 * s(e * 70) * pic(e, .4, .14))
    if humeur == "au revoir":  # elle sourit, ferme les yeux et remonte dans le bord de l'écran
        part = marche(e, .5, .34)
        return f | dict(o=1.0 if e < .3 else .08, joie=.7 if e < .3 else 0, x=0, y=1), dict(by=2.5 * pic(e, .46, .12) - 46 * part, l=-58 * part, h=-12 * part)
    if humeur == "avale":  # elle regarde la carte revenir, puis l'avale
        return f | (dict(o=1.2, x=0, y=5, large=1.1) if e < .22 else dict(o=.1, joie=.6, x=0, y=1, large=1.2) if e < .46 else dict(x=0, joie=.5)), {}
    if humeur == "file":  # « oh, un jeu ! » : un œil à gauche, un œil à droite, elle se tasse et jaillit hors de l'écran. Puis ses yeux dépassent, le temps d'un clin d'œil
        tasse, jet = marche(e, .42, .16), elan(e, .6, .15)
        if e < .8:
            return f | dict(o=1.35 if e < .42 else .3, x=0, large=1.15), dict(x=-8 * pic(e, .19, .11) + 8 * pic(e, .36, .11), by=-4 * pic(e, .07, .08) + 4 * tasse - 72 * jet, l=30 * tasse - 80 * jet, h=-10 * tasse + 22 * jet)
        return f | dict(o=1.05, x=0, y=8, clin=float(1.04 < e < 1.22), joie=.3), dict(by=-68 + 46 * bondit(e, .84, .2) - 46 * elan(e, 1.32, .13))
    if humeur == "file vite":
        tasse, jet = marche(e, 0, .09), elan(e, .08, .15)
        return f | dict(o=.5, x=0), dict(by=3 * tasse - 71 * jet, l=18 * tasse - 62 * jet, h=-7 * tasse + 18 * jet)
    if humeur == "revient":  # ses yeux dépassent du bord et vérifient que la voie est libre, puis elle saute et retombe sur ses pieds
        sourit = e > 1.08
        return f | dict(o=1.15, x=0, y=8 if e < .82 else 0, joie=float(sourit), joues=float(sourit), large=1.1), dict(
            by=(-68 + 46 * bondit(e, .08, .24) - 9 * marche(e, .68, .14)) * (1 - elan(e, .84, .16)) - 8 * pic(e, 1.17, .13), x=-7 * pic(e, .42, .13) + 7 * pic(e, .62, .13), h=10 * pic(e, .94, .08), l=-14 * pic(e, .94, .08))
    return f | {"film": dict(o=1.2, y=3, large=1.1), "concentre": dict(o=.62, x=7 * s(e * 1.2), y=1.5, large=1.08), "montre": dict(o=1.05, y=5, large=1.08), "curieux": dict(o=1.12, y=-2, large=1.06),
                "fatigue": dict(o=.42 + .12 * s(e * .8), y=2, joie=-.25), "reveil": dict(o=.1, x=0, y=3, large=1.15), "coup d'oeil": dict(x=9 if e % 1.5 < .75 else -9, o=1.1)}.get(humeur, {}), {}


# --- La ninja : d'un écran à l'autre, elle se replie dans un nuage et ressort d'un autre, là-bas

PLIEE, NINJA, FUMEE = .12, .46, .5  # secondes : quand elle a disparu d'ici et surgit là-bas ; quand tout est fini là-bas ; ce que dure un nuage
ECLATE = .025  # quand la fumée part, avant qu'elle ait fini de se plier
BOUFFEES = (0, 22, 17), (17, 20, 15.5), (34, 24, 13.5), (51, 20, 11), (66, 24, 8), (79, 19, 5), (9, 36, 10), (27, 37, 9.5), (45, 35, 7), (60, 35, 4.5)  # (écart au milieu, hauteur, rayon), des deux côtés


def pli(e):
    """(largeur, hauteur) de l'île, 1 au repos. Elle se ramasse, se ferme en une fente et disparaît ; là-bas elle se déplie d'un coup, en dépassant un peu."""
    if e < PLIEE:
        return 1 + .14 * pic(e, .04, .04) - 1.14 * elan(e, .05, .07), 1 + .1 * pic(e, .015, .025) - marche(e, .02, .08) * .93
    return bondit(e, PLIEE + .02, .2), bondit(e, PLIEE + .045, .2)


def _masse(p, decale):
    """La fumée en noir et blanc : des bouffées floues que l'on durcit ensuite. Voisines, elles fondent l'une dans l'autre comme des gouttes."""
    loin, z = 1 - (1 - p) ** 3.4, ZOOM
    fumee = Image.new("L", (round(212 * z), TAILLE[1]))
    d, milieu = ImageDraw.Draw(fumee), fumee.width / 2
    for k, (x0, y0, r0) in enumerate(BOUFFEES):
        for sens in (-1, 1):
            reste = 1 - max(0.0, p - .1 - .035 * ((k * 5 + (sens > 0) * 3) % 8)) ** 1.5 / .55  # elles ne s'émiettent pas toutes ensemble
            r = (r0 * (.45 + .62 * loin) * max(0.0, reste) - 2.4 * decale) * z
            if r > 1:
                x, y = milieu + sens * x0 * (.62 + .46 * loin) * z - 1.6 * decale * z, (y0 - 5 * p - 2.2 * decale) * z  # elle monte un peu en se dissipant
                d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return fumee.filter(ImageFilter.GaussianBlur(2.6 * z)).point(lambda a: max(0, min(255, (a - 92) * 5)))


CYAN, VIOLET, MAGENTA = (70, 245, 255), (140, 80, 255), (255, 42, 130)
GLYPHES = "<>/\\|#%&$=+*01"  # ce que montrent ses mots avant d'être décodés
MOTIFS = {"coeur": (" # # ", "#####", "#####", " ### ", "  #  "), "note": ("  ##", "  # ", "  # ", "### ", "### "), "z": ("####", "  # ", " #  ", "####"),
          "point": ("#",), "plus": (" # ", "###", " # "), "etoile": ("  #  ", "     ", "#   #", "     ", "  #  ")}  # en tenue sombre, ses petits décors sont en pixels
DEBORDE = [int(c * .85) for c in range(256)] * 3  # ce qui déborde d'un néon
MANIES_SOMBRES = {"glitche": .32, "court": 1.2, "balaye": .8, "gresille": .7}


def degrade(p):
    """Du magenta au cyan en passant par le violet."""
    a, b, q = (MAGENTA, VIOLET, 2 * p) if p < .5 else (VIOLET, CYAN, 2 * p - 1)
    return tuple(x + (y - x) * q for x, y in zip(a, b))


def eclairage(humeur, e, t):
    """La force de son tube de néon. Il dort avec elle, bat avec son cœur, et grésille parfois."""
    if humeur == "rebelle":  # il s'allume comme un vrai : deux faux départs, puis d'un bout à l'autre
        return float(.5 < e < .54 or .6 < e < .66 or e > .7)
    if humeur == "amour":
        return .6 + .4 * sum(pic(e, b + .04, .1) + .7 * pic(e, b + .17, .1) for b in BATTEMENTS)
    if humeur == "gresille" or humeur == "triste" and e < .9:
        return random.Random(int(t * 24)).choice((.12, .4, .8, 1, 1)) if .04 < e < .62 else .8
    if humeur == "alerte":
        return .55 + .45 * abs(math.sin(e * 9))
    return {"dort": .28, "fatigue": .5, "muet": .4, "triste": .45, "montre": 1.0}.get(humeur, .8)


def courants(humeur, e, t, niveau):
    """Les lumières qui courent sur le tube : (où, force). De 0 à 1 le haut, de gauche à droite ; de 1 à 2 le bas, de droite à gauche."""
    s = math.sin
    if humeur == "reflechit":
        return (e * 1.4 % 2, 1), ((e * 1.4 + 1) % 2, 1)
    if humeur == "travaille":  # elle suit son regard
        p = .5 + .42 * s(e * 4.5)
        return (p, 1), (2 - p, 1)
    if humeur in ("parle", "chante"):  # sa voix part de ses yeux et file vers la droite
        p = t * 1.15 % 1
        return (p, 1.1 * niveau), (2 - p, 1.1 * niveau)
    if humeur in ("entend", "bonjour", "reprend", "avale"):  # ce qu'elle entend entre par les côtés et se rejoint au milieu
        d, f = .5 * (1 - marche(e, 0, .4)), 1 - marche(e, .3, .4)
        return (.5 - d, f), (.5 + d, f), (1.5 - d, f), (1.5 + d, f)
    if humeur in ("content", "musique"):
        return (e * 1.9 % 2, .9), ((e * 1.9 + 1) % 2, .9)
    if humeur == "attend":
        return (.03, .5 + .5 * s(e * 3.2)), (.97, .5 - .5 * s(e * 3.2))
    if humeur == "court":
        return (2 * marche(e, 0, 1.1), pic(e, .55, .56)),
    return ()


def neon(couleur, previent=False):
    """La lueur d'une humeur en tenue cyberdark : le froid et le vert deviennent cyan, le reste magenta. Une demande ou une alerte prévient : sa couleur ne change pas."""
    r, v, _ = couleur
    return couleur if previent else CYAN if v >= r and v > 150 else MAGENTA


def dereglee(humeur, e):
    """Combien l'image se dérègle, de 0 à 1."""
    return {"rebelle": pic(e, .3, .3) + .55 * pic(e, .56, .1), "repenti": .6 * pic(e, .16, .16), "glitche": .45 * pic(e, .16, .16), "balaye": .2 * pic(e, .4, .12)}.get(humeur, 0.0)


def _deregler(image, force, t, z):
    """Des tranches qui glissent, puis le rouge et le bleu qui se séparent. Le hasard change 24 fois par seconde, quel que soit l'écran."""
    hasard, casse, y = random.Random(int(t * 24)), image.copy(), 0
    while y < image.height:
        haut = hasard.randint(3, 11) * z
        if hasard.random() < .3 + .4 * force:
            tranche = image.crop((0, round(y), image.width, round(y + haut)))
            casse.paste((0, 0, 0, 0), (0, round(y), image.width, round(y + haut)))
            casse.paste(tranche, (round(hasard.uniform(-11, 11) * force * z), round(y)))
        y += haut
    ecart = round(3.2 * force * z)
    r, v, b, a = casse.split()
    gauche, droite = (ImageChops.offset(a, sens * ecart, 0) for sens in (-1, 1))
    return Image.merge("RGBA", (ImageChops.offset(r, -ecart, 0), v, ImageChops.offset(b, ecart, 0), ImageChops.lighter(a, ImageChops.lighter(gauche, droite).point(lambda p: p * 6 // 10))))


_nuages = {}  # les images de la fumée, faites d'avance pendant qu'elle se repose : trois millisecondes chacune, trop pour un écran à 120 Hz
COMBIEN = round(FUMEE * 120)


def _nuage(p):
    """La fumée où elle disparaît : elle éclate, s'arrondit, puis se défait. `p` de 0 à 1."""
    k = max(0, min(COMBIEN - 1, int(p * COMBIEN)))
    if k not in _nuages:
        p = (k + .5) / COMBIEN
        fond, masses = 1 - marche(p, .45, .55), [_masse(p, decale) for decale in (0, 1)]
        ombre, lumiere = (MAGENTA, (24, 10, 38) if _rebelle else tenues.meler((10, 10, 16), MAGENTA, .1)) if _sombre else ((196, 206, 228), (250, 252, 255))
        if _habit.froid and not _sombre:
            ombre, lumiere = tenues.meler(ombre, CYAN, .5), tenues.meler(lumiere, CYAN, .14)
        image, clair = (Image.new("RGBA", masses[0].size, (*couleur, 0)) for couleur in (ombre, lumiere))  # l'ombre dessous, la lumière dessus ; en cyberdark, une fumée noire au bord magenta
        for couche, masse in zip((image, clair), masses):
            couche.putalpha(masse.point(lambda a: int(a * .96 * fond)))
        _nuages[k] = Image.alpha_composite(image, clair)
    return _nuages[k]


def _au_milieu(image):
    entiere = Image.new("RGBA", TAILLE)
    entiere.paste(image, ((TAILLE[0] - image.width) // 2, 0))
    return entiere


def _replier(image, large, haute, y):
    """L'île entière, yeux et mots compris, étirée ou tassée autour de son milieu."""
    vide, l, h = Image.new("RGBA", image.size), round(image.width * large), round(image.height * haute)
    if l > 8 and h > 2:
        vide.paste(image.convert("RGBa").resize((l, h), Image.Resampling.BILINEAR).convert("RGBA"), ((image.width - l) // 2, round(y * (1 - haute))))
    return vide


def _fantomes(image, ecart):
    """Elle arrive en deux silhouettes, magenta et cyan, qui se rejoignent pour la former."""
    a, dessous = image.getchannel("A").point(lambda p: p * 5 // 9), Image.new("RGBA", image.size)
    for sens, couleur in ((-1, MAGENTA), (1, CYAN)):
        silhouette = Image.new("RGBA", image.size, (*couleur, 0))
        silhouette.putalpha(ImageChops.offset(a, sens * ecart, 0))
        dessous = Image.alpha_composite(dessous, silhouette)
    return Image.alpha_composite(dessous, image)


def _sur_noir(couleur, force):
    """Une couleur pâlie mais opaque : un vrai transparent laisserait voir l'écran à travers l'île."""
    return (*(int(c * max(0, min(1, force))) for c in couleur), 255)


PREVIENNENT = {"attend", "alerte"}
SANS_CLIGNER = {*SCENES, "dort", "reveil", "content", "amour", "bonjour", "au revoir", "avale", "clin", "baille", "s'étire", "eternue", "chantonne", "chante", *MUE, "poussiere"}  # leurs paupières ont déjà à faire
HALOS = {"entend": (90, 190, 255), "reprend": (90, 190, 255), "reflechit": (150, 130, 255), "travaille": (255, 180, 80), "parle": (90, 190, 255), "chante": (150, 215, 255), "attend": (255, 190, 70), "content": (110, 235, 160),
         "amour": (255, 120, 160), "alerte": (255, 110, 90), "musique": (225, 120, 255), "danse": (225, 120, 255), "triste": (90, 120, 200), "bonjour": (150, 215, 255), "avale": (90, 190, 255), "au revoir": (150, 130, 255), "revient": (110, 235, 160), "rebelle": MAGENTA, "repenti": (150, 215, 255), "habille": (150, 215, 255)}
# Pendant qu'elle parle, selon l'humeur de la phrase (humeur.py) : (ce qui change dans son visage, sa lueur)
TONS = {"sourire": (dict(joie=.5), None), "joie": (dict(joie=.95, joues=1.0, large=1.12), (110, 235, 160)), "taquin": (dict(joie=.45, clin=.45, joues=.5), (255, 190, 70)),
        "souci": (dict(joie=-.45, large=1.05), None), "tendre": (dict(joie=.55, joues=.8), (255, 143, 176)), "serieux": (dict(joie=0.0), None)}
MIMES = TONS | {"surprise": (dict(o=1.4, joie=0.0, large=1.18), None), "boude": (dict(o=.62, joie=-.75, y=2.0), (255, 150, 110)), "innocent": (dict(o=1.05, x=8, y=-4, joues=.5), (255, 190, 70))}  # trois de plus quand il parle loupiot, sur ce PC seulement
LARGEURS = {"entend": 154, "reflechit": 158, "travaille": 140, "musique": 168, "danse": 168, "dort": 140, "amour": 146, "content": 146, "alerte": 140, "baille": 126, "muet": 136, "bonjour": 146, "revient": 140, "chante": 160, "rebelle": 146, "repenti": 140, "habille": 146}
CENTREES = {*MUE, "revient", "entend", "travaille", "baille", "bonjour"}  # rien à montrer à droite des yeux


class Dessin:
    """L'île en mouvement : chaque valeur rejoint sa cible comme un ressort, donc une expression se transforme en une autre."""
    def __init__(self):
        self.v = dict(l=60.0, h=30.0, o=.1, x=0.0, y=0.0, bx=0.0, by=-34.0, texte=0.0, voile=0.0, joie=0.0, clin=0.0, large=1.0, joues=0.0, coeur=0.0, halo=0.0, r=90.0, g=190.0, b=255.0, sombre=0.0, rebelle=0.0)  # by : au départ, elle descend du bord de l'écran
        self.d = dict.fromkeys(self.v, 0.0)
        self.police, self.petite = ImageFont.truetype("seguisb.ttf", 15 * TRAIT), ImageFont.truetype("seguisb.ttf", 11 * TRAIT)
        self.cligne, self.ecrit, self.dernier, self.pochoir = time.monotonic() + 3, "", None, (None, None)
        self.humeur, self.depuis, self.vu, self.geste, self.bruits = None, 0.0, -1.0, {}, []  # bruits : ceux qui tombent sur cette image
        self.forces, self.pas, self.leve = [0.0] * 5, 1, False  # ce que joue le PC ; de quel côté il penche, et si le temps fort est déjà compté
        self.ninja, self.essayages = None, 0  # secondes depuis qu'elle a commencé à disparaître ; les tenues déjà passées
        self.fuite, self.lu = [0.0, 0.0], ("", 0, -9.0)  # où en est la traînée de ses yeux ; les mots qu'elle décode : (texte, lettres déjà sues, depuis quand)

    def vers(self, dt, **cibles):
        for cle, cible in cibles.items():
            vif = cle in ("o", "clin")  # une paupière est plus rapide qu'un corps
            for _ in range(2):  # deux petits pas : le ressort reste stable même si une image a du retard
                self.d[cle] = (self.d[cle] + (cible - self.v[cle]) * (900 if vif else 210) * dt / 2) * math.exp(-(40 if vif else 19) * dt / 2)
                self.v[cle] += self.d[cle] * dt / 2

    def _jouer(self, humeur, t):
        """Avance dans l'humeur en cours. Rend sa pose et son geste ; les temps forts franchis donnent leur élan et leur bruit."""
        if humeur != self.humeur or humeur == "habille" and self.essayages != _essayages:
            self.essayages = _essayages
            if self.humeur in ("dort", "fatigue"):
                self.d["h"] += 130  # tiré du sommeil, il sursaute
            if humeur in TEMPS and humeur != "reflechit":
                self.cligne = max(self.cligne, t + 1.2)  # un clignement au mauvais moment casserait la mimique
            elif humeur not in SANS_CLIGNER and self.humeur not in SANS_CLIGNER:
                self.cligne = t  # on cligne en changeant d'idée
            self.humeur, self.depuis, self.vu = humeur, t, -1.0
            if humeur == "revient":
                self.v["voile"] = 1.0  # elle est encore derrière le bord de l'écran
        e = t - self.depuis
        pose, geste = visage(humeur or "calme", e)
        for cle in {*geste, *self.geste} if self.vu < 0 else ():  # le geste d'avant s'arrête net : le ressort en rattrape le reste
            self.v[cle] += self.geste.get(cle, 0) - geste.get(cle, 0)
        self.bruits = []
        for quand, bruit, force, cote, elan in TEMPS.get(humeur, ()):
            if self.vu < quand <= e:
                for cle, coup in elan.items():
                    self.d[cle] += coup
            if bruit and self.vu < max(0, quand - AVANCE) <= e:
                self.bruits.append((bruit, force, cote))
        self.vu, self.geste = e, geste
        return e, pose

    def _danser(self, f):
        """Il rebondit sur les graves et change de côté à chaque temps fort."""
        lues = danse()
        self.forces = [x * .8 for x in self.forces] if lues is None else [float(x) for x in lues]
        grave = self.forces[0]
        if grave > .6 and not self.leve:
            self.leve, self.pas = True, -self.pas
        elif grave < .35:
            self.leve = False
        self.geste = dict(y=-3.2 * grave, by=-5 * grave, h=4 * grave, l=7 * grave, bx=1.5 * self.pas * grave)
        return f | dict(x=6.5 * self.pas, large=1.04 + .1 * grave)

    def _oeil(self, d, v, cx, cy, s, cote, traine=(0, 0)):
        """Un œil dont le contour se déforme : rond, souriant, triste ou en cœur. En tenue sombre c'est un néon : une traînée là où il vient de passer, un bord de couleur, un cœur presque blanc."""
        w = 5.6 * v["large"] * s
        h = max(1.2, 8 * v["o"] * (1 - .9 * max(0, min(1, v["clin"])) * (cote > 0))) * s
        joie, coeur = max(-1, min(1, v["joie"])), max(0, min(1, v["coeur"]))
        points = []
        for k in range(48):
            a = k * math.tau / 48
            c, n = math.cos(a), math.sin(a)
            x, y = w * math.copysign(abs(c) ** .8, c), h * math.copysign(abs(n) ** .8, n)
            if joie > 0 and y > 0:
                y *= 1 - 1.45 * joie  # la joue remonte la paupière du bas
            if joie < 0:
                y = max(y, -h + (x * cote / w + 1) * .55 * -joie * h)  # la paupière du haut tombe vers l'extérieur
            if v["rebelle"] > .02 and joie >= 0:  # la même paupière, qui tombe vers le nez : un regard insolent
                y = max(y, -h + (1 - x * cote / w) * .3 * min(1, v["rebelle"]) * (1 - joie) * (1 - coeur) * h)
            if coeur > .02:
                hx, hy = 16 * n ** 3 / 16 * 8.2 * s, -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) / 16 * 8.2 * s
                # le cœur part du haut : on décale le contour rond d'un quart de tour pour que les points se correspondent
                rx, ry = w * math.copysign(abs(n) ** .8, n), -h * math.copysign(abs(c) ** .8, c)
                x, y = rx + (hx - rx) * coeur, ry + (hy - ry) * coeur
            points.append((x, y))
        nuit, copies = v["sombre"] > .5, []
        if nuit:
            copies = [(traine[0] * p - .7 * p, traine[1] * p, 1, couleur) for p, couleur in ((1, MAGENTA), (.5, VIOLET))]
        copies.append((0, 0, 1, tuple(int(a + (b - a) * coeur) for a, b in zip(self.encre(v), MAGENTA if nuit else (255, 125, 165)))))
        if nuit:
            copies.append((0, 0, .58, (255, 205, 225) if coeur > .5 else (226, 255, 255)))
        for dx, dy, taille, couleur in copies:
            d.polygon([(cx + dx * s + x * taille, cy + dy * s + y * taille) for x, y in points], fill=(*couleur, 255))

    @staticmethod
    def encre(v, pale=0.0):
        """La couleur de ses yeux et de ses mots : blanc, ou néon."""
        part = max(0, min(1, v["sombre"])) * (1 - pale)
        return tuple(int(y + (c - y) * part) for y, c in zip(_habit.yeux, CYAN))

    def _decoder(self, t):
        """En tenue sombre, ses mots se décodent de gauche à droite, en un tiers de seconde. Ceux qui étaient déjà là ne bougent pas."""
        if self.ecrit != self.lu[0]:
            self.lu = self.ecrit, next((k for k, (a, b) in enumerate(zip(self.lu[0], self.ecrit)) if a != b), min(len(self.lu[0]), len(self.ecrit))), t
        texte, deja, quand = self.lu
        su = deja + int((t - quand) / .32 * (len(texte) - deja) + .5)
        hasard = random.Random(int(t * 24))
        return texte[:su] + "".join(c if c == " " else hasard.choice(GLYPHES) for c in texte[su:su + 7])

    @staticmethod
    def _pixels(d, motif, x, y, cote, couleur, force=1.0):
        """Un petit dessin en carrés de lumière, centré en (x, y)."""
        lignes, encre = MOTIFS[motif], _sur_noir(couleur, force)
        for j, ligne in enumerate(lignes):
            for i, plein in enumerate(ligne):
                if plein != " ":
                    a, b = x + (i - len(ligne) / 2) * cote, y + (j - len(lignes) / 2) * cote
                    d.rectangle((a, b, a + cote * .84, b + cote * .84), fill=encre)

    def _decor_sombre(self, d, humeur, t, droite, cy, s, niveau):
        """Les mêmes petits détails, aux mêmes instants, en pixels de néon. Faux : celui-là ne change pas."""
        if humeur == "reflechit":
            for k in range(3):
                p = max(0, math.sin(t * 5 - k * .9))
                self._pixels(d, "point", droite - (30 - k * 8) * s, cy - 3 * p * s, (3.6 + 2.2 * p) * s, degrade(k / 2), .4 + .6 * p)
        elif humeur in ("musique", "parle"):
            for k in range(5):
                force = niveau * (.62 + .38 * math.sin(t * 17 + k * 1.9)) if humeur == "parle" else .3 + .7 * abs(math.sin(t * (4.1 + k * .7) + k))
                x, h = droite - (37 - k * 5.4) * s, (1.3 + 10 * max(0, force)) * s
                d.rectangle((x, cy - h, x + 2.6 * s, cy + h), fill=_sur_noir(degrade(k / 4), .95))
                d.rectangle((x, cy - h - 2.4 * s, x + 2.6 * s, cy - h - 1.2 * s), fill=_sur_noir((235, 255, 255), min(1, 1.6 * max(0, force))))
        elif humeur == "chante":
            for k in range(2):
                p = (t * 1.25 + .12 + k * .5) % 1
                self._pixels(d, "note", droite - (33 - 14 * k - 2.5 * math.sin(t * 6 + 2 * k)) * s, cy + (11 - 19 * p) * s, 2.1 * s, degrade(k), math.sin(p * math.pi) ** .6)
        elif humeur == "dort":
            for k in range(2):
                p = (t * .45 + k * .5) % 1
                self._pixels(d, "z", droite - (30 - 12 * p) * s, cy + (4 - 16 * p) * s, 1.7 * s, VIOLET, math.sin(p * math.pi))
        elif humeur == "amour":
            for k in range(2):
                p = (t * .55 + k * .5) % 1
                self._pixels(d, "coeur", droite - (28 - 11 * k - 2 * math.sin(t * 4 + k)) * s, cy + (9 - 19 * p) * s, 1.75 * s * math.sin(p * math.pi) ** .4, MAGENTA, math.sin(p * math.pi))
        elif humeur == "content":
            for k, (dx, dy) in enumerate(((-24, -8), (-14, 6), (-32, 8))):
                p = max(0, math.sin(t * 5 + k * 2.1))
                if p > .12:
                    self._pixels(d, "point" if p < .45 else "plus" if p < .85 else "etoile", droite + dx * s, cy + dy * s, 2.2 * s, degrade(k / 2), .5 + .5 * p)
        else:
            return False
        return True

    def _decor(self, d, humeur, t, droite, cy, s, niveau):
        """Les petits détails à droite des yeux."""
        if self.v["sombre"] > .5 and self._decor_sombre(d, humeur, t, droite, cy, s, niveau):
            return
        blanc = lambda a: _sur_noir(self.encre(self.v), a)
        if humeur == "danse":  # cinq barres : les graves à gauche, les aigus à droite
            for k, force in enumerate(self.forces):
                x, h = droite - (39 - k * 5.6) * s, (1.6 + 10 * force) * s
                d.rounded_rectangle((x, cy - h, x + 3 * s, cy + h), 1.5 * s, fill=_sur_noir(degrade(k / 4), .95) if self.v["sombre"] > .5 or _habit.froid else blanc(.9))
            return
        if humeur == "reflechit":
            for k in range(3):
                p = max(0, math.sin(t * 5 - k * .9))
                r = (1.7 + 1.1 * p) * s
                d.ellipse((droite - (30 - k * 8) * s - r, cy - 3 * p * s - r, droite - (30 - k * 8) * s + r, cy - 3 * p * s + r), fill=blanc(.45 + .55 * p))
        elif humeur in ("musique", "parle"):
            for k in range(4):
                force = niveau * (.65 + .35 * math.sin(t * 17 + k * 2.1)) if humeur == "parle" else .35 + .65 * abs(math.sin(t * (4.1 + k * .8) + k))
                x, h = droite - (34 - k * 6) * s, (2 + 9 * max(0, force)) * s
                d.rounded_rectangle((x, cy - h, x + 3 * s, cy + h), 1.5 * s, fill=blanc(.9))
        elif humeur == "chante":  # une croche et deux doubles s'envolent en se balançant
            for k in range(2):
                p = (t * 1.25 + .12 + k * .5) % 1
                self._croche(d, droite - (34 - 14 * k - 2.5 * math.sin(t * 6 + 2 * k)) * s, cy + (13 - 19 * p) * s, s * (.75 + .25 * math.sin(p * math.pi)), k, blanc(math.sin(p * math.pi) ** .6))
        elif humeur == "dort":
            for k in range(2):
                p = (t * .45 + k * .5) % 1
                d.text((droite - (30 - 12 * p) * s, cy + (4 - 16 * p) * s), "z", font=self.petite, fill=blanc(math.sin(p * math.pi)), anchor="mm")
        elif humeur == "amour":  # deux petits cœurs s'envolent
            for k in range(2):
                p = (t * .55 + k * .5) % 1
                r, x, y = 3.4 * s * math.sin(p * math.pi) ** .6, droite - (28 - 11 * k - 2 * math.sin(t * 4 + k)) * s, cy + (9 - 19 * p) * s
                d.polygon([(x + r * math.sin(a) ** 3, y - r / 16 * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))) for a in (n * math.tau / 28 for n in range(28))], fill=_sur_noir((255, 125, 165), math.sin(p * math.pi)))
        elif humeur == "content":
            for k, (dx, dy) in enumerate(((-24, -8), (-16, 6), (-30, 8))):
                r = 4.2 * s * max(0, math.sin(t * 5 + k * 2.1))
                x, y = droite + dx * s, cy + dy * s
                d.polygon([(x, y - r), (x + r * .28, y - r * .28), (x + r, y), (x + r * .28, y + r * .28), (x, y + r), (x - r * .28, y + r * .28), (x - r, y), (x - r * .28, y - r * .28)], fill=blanc(.95))
        elif humeur == "muet":  # un micro barré, immobile : il ne coûte rien et reste visible
            x, rouge = droite - 24 * s, (255, 95, 85, 255)
            d.rounded_rectangle((x - 3 * s, cy - 8 * s, x + 3 * s, cy + 2 * s), 3 * s, fill=blanc(.75))
            d.arc((x - 6 * s, cy - 6 * s, x + 6 * s, cy + 5 * s), 0, 180, fill=blanc(.75), width=round(1.5 * s))
            d.line((x, cy + 5 * s, x, cy + 8 * s), fill=blanc(.75), width=round(1.5 * s))
            d.line((x - 7.5 * s, cy - 7.5 * s, x + 7.5 * s, cy + 7.5 * s), fill=rouge, width=round(2.4 * s))
        elif humeur == "alerte":
            d.rounded_rectangle((droite - 24 * s, cy - 9 * s, droite - 20.6 * s, cy + 2 * s), 1.7 * s, fill=(255, 150, 120, 255))
            d.ellipse((droite - 24.2 * s, cy + 5 * s, droite - 20.4 * s, cy + 8.8 * s), fill=(255, 150, 120, 255))

    @staticmethod
    def _croche(d, x, y, s, double, encre):
        """Une note de musique, posée sur sa tête en (x, y). Dessinée : la police de ses mots ne la connaît pas."""
        haut, trait = y - 9 * s, round(1.3 * s)
        for dx in (0, 6 * s) if double else (0,):
            d.ellipse((x + dx - 2.6 * s, y - 1.9 * s, x + dx + 2.2 * s, y + 1.9 * s), fill=encre)
            d.line((x + dx + 1.6 * s, y - .4 * s, x + dx + 1.6 * s, haut), fill=encre, width=trait)
        if double:
            d.line((x + 1 * s, haut + .8 * s, x + 8.2 * s, haut + .8 * s), fill=encre, width=round(2.4 * s))
        else:
            d.polygon([(x + 1 * s, haut), (x + 2.2 * s, haut), (x + 5.2 * s, haut + 3.6 * s), (x + 4.6 * s, haut + 6 * s), (x + 3.9 * s, haut + 4.2 * s), (x + 1.6 * s, haut + 2.8 * s)], fill=encre)

    @staticmethod
    def _grain(d, genre, x, y, r, tour, couleur):
        """Une poussière de sa tenue, centrée en (x, y)."""
        for points, trait, encre in tenues.grain(genre, x, y, r, tour, couleur) if r >= 1 else ():
            if trait:
                d.line([*points, *points[:2]] if len(points) > 2 else points, fill=(*encre, 255), width=max(1, round(trait)), joint="curve")
            else:
                d.polygon(points, fill=(*encre, 255))

    def _envol(self, d, e, milieu, s):
        """Sa nouvelle tenue fait une gerbe autour de lui : ce qui est lourd retombe en se balançant, ce qui est léger monte, la lumière file droit."""
        genre, teintes = _habit.poussiere, [CYAN, VIOLET, MAGENTA] if _habit.froid else [(150, 215, 255), (255, 255, 255), (190, 170, 255)]
        for k in range(18):
            part = (k * .618) % 1
            p = (e - .42 * ((k * .382) % 1)) / (.8 + .26 * part)
            if not 0 < p < 1:
                continue
            sens, loin = 1 if k % 2 else -1, 1 - (1 - p) ** 2.6
            x, taille = sens * (26 + (22 + 76 * part) * loin), (3.0 + 2.4 * ((k * .755) % 1)) * math.sin(math.pi * min(1, .12 + p * .88)) ** .5
            y, tour = 24 + 26 * math.sin(k * 2.4) * loin, k + 5 * p * sens
            if genre in ("petale", "feuille", "flocon", "popcorn", "coeur"):
                x, y = x + 4 * math.sin(7 * p + k), 8 + 14 * ((k * .29) % 1) + 46 * p ** 1.5
            elif genre in ("bulle", "braise", "flamme", "hexagone"):
                x, y = x + 3 * math.sin(8 * p + k), 66 - 10 * ((k * .29) % 1) - 52 * p * (.45 + .55 * ((k * .755) % 1))
            elif genre == "trait":
                tour = math.atan2(math.sin(k * 2.4) * 26, sens * 76)
            self._grain(d, genre, milieu + x * s, y * s, taille * s, tour, teintes[k % 3])

    def _passant(self, d, e, milieu, s):
        """Une poussière ou deux passent devant ses yeux, de gauche à droite."""
        teintes = [CYAN, MAGENTA] if _habit.froid else [(150, 215, 255), (255, 255, 255)]
        for k in range(2):
            p = (e - .3 * k) / 2.1
            if 0 < p < 1:
                x, y = 196 * marche(p, 0, 1) - 98 + 12 * k, 14 + 9 * k + 24 * p + 4 * math.sin(9 * p + k)
                self._grain(d, _habit.poussiere, milieu + x * s, y * s, (4.6 - 1.2 * k) * s * math.sin(math.pi * p) ** .4, 1 + 4 * p + k, teintes[k])

    def _larme(self, d, x, y, bas, e, s):
        """Elle gonfle au coin de l'œil, tombe, et éclate en touchant le bas."""
        if .45 < e < CHUTE:
            chute, r = max(0, (e - .8) / (CHUTE - .8)) ** 2, 2.3 * s * marche(e, .45, .3)
            y += (bas - y) * chute
            d.ellipse((x - r, y - r, x + r, y + r), fill=_sur_noir((150, 200, 255), .95))
            d.polygon([(x - r * .8, y - r * .45), (x, y - r * (1.7 + chute)), (x + r * .8, y - r * .45)], fill=_sur_noir((150, 200, 255), .95))
        elif CHUTE <= e < CHUTE + .3:
            p = (e - CHUTE) / .3
            for cote in (-1, 1):
                r, gx, gy = 1.2 * s * (1 - p), x + cote * 8 * p * s, bas - 9 * p * (1 - p) * 2 * s
                d.ellipse((gx - r, gy - r, gx + r, gy + r), fill=_sur_noir((150, 200, 255), .95))

    def image(self, humeur, texte, t, dt, souris=0.0, voile=1.0, niveau=0.0, bas=0.0):
        """L'image suivante, ou None si rien n'a bougé : au repos, l'île ne coûte presque rien. `souris` et `bas` : où elle est, à gauche ou à droite, et à quelle hauteur."""
        e, f = self._jouer(humeur, t)
        parle, danse = humeur in ("parle", "chante"), niveau if humeur == "chante" else 0
        if parle:  # les yeux vivent au rythme de la vraie voix, et l'île enfle avec elle
            f |= dict(o=(.95 + .3 * niveau) * (.75 if _ton == "tendre" else 1), y=-3.5 * niveau, joie=.25) | MIMES.get(_ton, ({}, None))[0]
        if humeur == "danse":
            f = self._danser(f)
        if t > self.cligne + .11:
            self.cligne = t + (random.uniform(.16, .2) if random.random() < .18 else random.uniform(2, 5.5))  # parfois deux fois de suite
        if self.cligne < t and humeur not in SANS_CLIGNER:
            f |= dict(o=.06, large=f["large"] + .1)
        if texte:
            self.ecrit = texte
        halo = parle and MIMES.get(_ton, ({}, None))[1] or HALOS.get(humeur)
        sombre = e >= .5 if humeur == "rebelle" else _sombre or e < .3 and self.v["sombre"] > .5 if humeur == "repenti" else _sombre
        if sombre or _habit.froid:
            halo = halo and neon(halo, humeur in PREVIENNENT)
        casse = max(dereglee(humeur, e), .5 * pic(t - _eclat, .07, .11) if parle else 0)
        largeur = min(LARGEUR - 30, 118 + self.police.getlength(self.ecrit) / TRAIT) if texte else LARGEURS.get(humeur, 116)
        gonfle = niveau if parle else 0
        self.vers(dt, l=largeur + 7 * gonfle, h=(44 if texte else 42 if humeur in HALOS else 34) + 3 * gonfle, bx=0, by=-62 if humeur is None else -6 * danse, texte=1 if texte else 0, voile=voile, halo=(.3 + .7 * self.forces[0] if humeur == "danse" else .75 + .25 * math.sin(t * 4)) if halo else .55 if sombre else .32 * bool(_habit.froid), sombre=float(sombre), rebelle=float(sombre and _rebelle),
                  **dict(zip("rgb", halo or (MAGENTA if sombre else CYAN if _habit.froid else [self.v[c] for c in "rgb"]))), **{c: f[c] for c in ("o", "joie", "clin", "large", "joues", "coeur")}, x=f["x"] if f["x"] is not None else 6 * souris, y=f["y"] + (3 * bas if f["x"] is None else 0))
        v, s = {**self.v}, TRAIT
        for cle, plus in self.geste.items():
            v[cle] += plus
        nuit = v["sombre"] > .5
        self.fuite = [f + (v[c] + v["b" + c] - f) * (1 - math.exp(-dt / .075)) for f, c in zip(self.fuite, "xy")]
        traine = [max(-9, min(9, round((f - v[c] - v["b" + c]) * 4) / 4)) if nuit else 0 for f, c in zip(self.fuite, "xy")]  # la lumière de ses yeux reste un instant là où ils étaient
        montre = self._decoder(t) if texte and v["rebelle"] > .5 else self.ecrit
        anime = t if humeur in ("reflechit", "musique", "danse", "parle", "chante", "dort", "content", "amour") or humeur == "triste" and e < CHUTE + .4 or nuit and (humeur in ("alerte", "attend", "court", "balaye", "gresille") or courants(humeur, e, t, 1) and e < .8) else 0
        anneau = next(((e - debut) / duree for debut, duree in ANNEAUX.get(humeur, ()) if debut <= e < debut + duree), 0)
        debut, duree = POUFS.get(humeur, (0, 0))
        pouf = (e - debut) / duree if duree and debut < e < debut + duree else 0
        vol = e - MUE["habille"] if humeur == "habille" else e - .1 if humeur == "poussiere" else -1
        anime = anime or (anneau or pouf or casse or 0 < vol < 2.2) and t
        etat = (_habit, humeur, anime, montre if texte else "", *traine, *(round(v[c] * n) for c, n in (("l", 3), ("h", 3), ("o", 40), ("x", 5), ("y", 5), ("bx", 5), ("by", 5), ("texte", 60), ("voile", 60), ("halo", 40), ("joie", 40), ("clin", 40), ("large", 40), ("joues", 30), ("coeur", 40), ("sombre", 40), ("rebelle", 40))))
        if self.ninja is not None:  # le regard plissé d'une ninja, en partant et juste après être arrivée
            v["o"] *= 1 - .72 * (marche(self.ninja, 0, .04) if self.ninja < PLIEE else 1 - marche(self.ninja, PLIEE + .18, .1))
            etat = etat, self.ninja
        if etat == self.dernier:
            return None
        self.dernier = etat
        l, h = min(LARGEUR - 28, max(30, v["l"])) * s, min(HAUTEUR - 26, max(20, v["h"])) * s
        utile = min(LARGEUR, int(l / s) // 2 * 2 + (236 if 0 < vol < 2.2 else 64 if anneau else 150 if pouf else 44))  # on ne dessine que la partie visible
        im = Image.new("CMYK", (utile * s, HAUTEUR * s))  # quatre couches quelconques : tout est opaque ou vide, Pillow s'épargne ainsi deux conversions géantes par image
        d = ImageDraw.Draw(im)
        gauche, haut = (utile * s - l) / 2 + v["bx"] * s, (7 + v["by"]) * s
        if humeur == "habille" and vol > 0:
            self._envol(d, vol, utile * s / 2, s)  # derrière lui
        if _habit.sons == "demon" and l > 60 * s:  # deux petites cornes, qui frémissent quand il parle
            for sens in (-1, 1):
                x, leve = gauche + l / 2 + sens * (26 + 1.5 * niveau) * s, (6.5 + 1.5 * niveau) * s
                d.polygon([(x - 6 * s, haut + 5 * s), (x + sens * 1.5 * s, haut - .2 * s), (x + sens * 7 * s, haut - leve), (x + sens * 6.5 * s, haut + 1.5 * s), (x + 6 * s, haut + 5 * s)], fill=(*CYAN, 255))
        d.rounded_rectangle((gauche, haut, gauche + l, haut + h), h / 2, fill=(0, 0, 0, 255))
        part = max(0, min(1, v["texte"]))
        decale = 15 * max(0, min(1, (l / s - 118) / 40)) * (humeur in LARGEURS and humeur not in CENTREES)
        cx = (gauche + l / 2 - decale * s) * (1 - part) + (gauche + 36 * s) * part + v["x"] * s
        cy = haut + h / 2 + v["y"] * s
        if v["joues"] > .05:
            for cote in (-1, 1):
                x, y = cx + cote * (23 - 5.5 * v["texte"]) * s, cy + (5.5 + 1.5 * v["texte"]) * s  # ses joues se rapprochent quand elle parle, pour ne pas toucher les mots
                if nuit:  # deux petits traits de néon, comme sur un vieux dessin animé
                    for dx in (-2.2, 1.6):
                        d.line((x + (dx - 1.2) * s, y + 2 * s, x + (dx + 1.2) * s, y - 2 * s), fill=_sur_noir(MAGENTA, v["joues"]), width=round(1.4 * s))
                else:
                    d.ellipse((x - 4 * s, y - 2.3 * s, x + 4 * s, y + 2.3 * s), fill=_sur_noir((255, 120, 140), .7 * v["joues"]))
        for cote in (-1, 1):
            self._oeil(d, v, cx + cote * 12 * s, cy, s, cote, traine)
        if humeur == "poussiere":
            self._passant(d, vol, utile * s / 2, s)  # devant lui
        if humeur == "triste":
            self._larme(d, cx - 16 * s, cy + 5 * s, haut + h - 3 * s, e, s)
        if part > .5:
            if self.pochoir[0] != montre:  # les lettres ne sont dessinées qu'une fois par phrase
                lettres = Image.new("L", (int(self.police.getlength(montre)) + 8, 30 * s))
                ImageDraw.Draw(lettres).text((2, 15 * s), montre, font=self.police, fill=255, anchor="lm")
                self.pochoir = montre, lettres
            ou, lettres = round(gauche + 68 * s) - 2, self.pochoir[1]
            if (place := round(gauche + l - 12 * s) - ou) < lettres.width:  # l'île s'ouvre encore : la fin des mots attend derrière son bord, au lieu d'en sortir
                lettres = lettres.crop((0, 0, max(1, place), lettres.height))
            im.paste(_sur_noir(self.encre(v, .6), part * 2 - 1), (ou, round(haut + h / 2) - 15 * s), lettres)
        if humeur != "parle" or part > .8:
            self._decor(d, humeur, e, gauche + l, haut + h / 2, s, niveau)
        petit = im.reduce(FIN)
        net, z = Image.frombytes("RGBa", petit.size, petit.tobytes()).convert("RGBA"), s / FIN
        if v["sombre"] > .03:  # la lumière déborde de ses yeux et de ses mots ; un tube de néon fait le tour, magenta à gauche, cyan à droite
            couleurs = net.convert("RGB")
            flou = couleurs.reduce(2).filter(ImageFilter.GaussianBlur(1.3 * z)).point(DEBORDE).resize(net.size, Image.Resampling.BILINEAR)  # deux fois plus petit : flou, cela ne se voit pas, et c'est quatre fois moins de points
            net = Image.merge("RGBA", (*ImageChops.add(couleurs, flou).split(), net.getchannel("A")))
            force, lumieres, bouts = min(1, v["sombre"]) * eclairage(humeur, e, t), courants(humeur, e, t, niveau), []
            if humeur == "balaye" and .1 < e < .7:
                y = round((haut + h * (e - .1) / .6) / FIN)
                ligne = Image.new("RGBA", (net.width, max(1, round(1.4 * z))), (*CYAN, 150))
                net.paste(Image.composite(ligne, net.crop((0, y, net.width, y + ligne.height)), net.crop((0, y, net.width, y + ligne.height)).getchannel("A").point(lambda a: a * 3 // 5)), (0, y))
            large = l / FIN / net.width
            for rang in range(2):
                for k in range(28):
                    p = max(0, min(1, (k / 27 - .5) / large + .5))
                    ou = 2 - p if rang else p
                    vif = min(1, sum(f * math.exp(-(min(abs(ou - q), 2 - abs(ou - q)) / .13) ** 2) for q, f in lumieres))
                    bouts.append(tuple(int(c * (.85 if lumieres else 1) * (1 - vif) + 255 * vif) for c in degrade(marche(p, .12, .76))))
            couleurs = Image.new("RGB", (28, 2))
            couleurs.putdata(bouts)
            neons = couleurs.resize(net.size, Image.Resampling.BILINEAR)
            tube = Image.new("L", (net.width * 2, net.height * 2))
            trait = ImageDraw.Draw(tube)
            trait.rounded_rectangle([2 * c / FIN for c in (gauche, haut, gauche + l, haut + h)], h / FIN, outline=int(245 * max(0, min(1, force))), width=max(2, round(2.6 * z)))
            if humeur == "rebelle" and e < 1.2:  # il se remplit depuis le milieu
                reste = l / FIN * (1 - marche(e, .56, .5))
                trait.rectangle((2 * gauche / FIN - 4, 0, 2 * gauche / FIN + reste, tube.height), fill=0)
                trait.rectangle((2 * (gauche + l) / FIN - reste, 0, tube.width, tube.height), fill=0)
            bord = neons.convert("RGBA")
            bord.putalpha(tube.reduce(2))
            net = Image.alpha_composite(net, bord)
        if v["halo"] > .03:  # une lueur douce autour, de la couleur de l'humeur
            lueur = Image.new("L", net.size)
            ImageDraw.Draw(lueur).rounded_rectangle((gauche / FIN - z, haut / FIN - z, (gauche + l) / FIN + z, (haut + h) / FIN + z), h / FIN / 2 + z, fill=int(230 * min(1, v["halo"])))
            teinte = tuple(int(max(0, min(255, v[c]))) for c in "rgb")
            fond = neons.convert("RGBA") if nuit and humeur not in PREVIENNENT else Image.new("RGBA", net.size, teinte + (0,))  # en tenue sombre, la lueur a les deux couleurs du tube ; une alerte garde la sienne
            if nuit:
                lueur = lueur.point(lambda a: int(a * min(1, .35 + .65 * force)))
            fond.putalpha(lueur.filter(ImageFilter.GaussianBlur(2.2 * z)))
            net = Image.alpha_composite(fond, net)
        if anneau:  # une onde de lumière part de l'île et s'efface
            loin, trace = (2 + 15 * (1 - (1 - anneau) ** 3)) * z, Image.new("L", net.size)
            ImageDraw.Draw(trace).rounded_rectangle((gauche / FIN - loin, haut / FIN - loin, (gauche + l) / FIN + loin, (haut + h) / FIN + loin), h / FIN / 2 + loin, outline=int(190 * (1 - anneau) ** 1.6), width=max(1, round(2.2 * z)))
            onde = Image.new("RGBA", net.size, (*(halo or (255, 255, 255)), 0))
            onde.putalpha(trace.filter(ImageFilter.GaussianBlur(1.3 * z)))
            if nuit:  # deux ondes, l'une derrière l'autre
                pres, seconde = loin * .55, Image.new("L", net.size)
                ImageDraw.Draw(seconde).rounded_rectangle((gauche / FIN - pres, haut / FIN - pres, (gauche + l) / FIN + pres, (haut + h) / FIN + pres), h / FIN / 2 + pres, outline=int(210 * (1 - anneau) ** 1.3), width=max(1, round(1.6 * z)))
                autre = Image.new("RGBA", net.size, (*(MAGENTA if halo == CYAN else CYAN), 0))
                autre.putalpha(seconde.filter(ImageFilter.GaussianBlur(.8 * z)))
                onde = Image.alpha_composite(onde, autre)
            net = Image.alpha_composite(onde, net)
        if pouf:  # un nuage de dessin animé s'étale là où elle a poussé, derrière elle
            loin, nuage = 1 - (1 - pouf) ** 3, Image.new("L", (net.width * 2, net.height * 2))
            for x0, y0, r0 in ((6, 34, 8), (17, 36, 7), (27, 34, 5.5), (36, 37, 4), (13, 27, 5), (24, 28, 3.6)):
                r = r0 * (.55 + .6 * loin) * (1 - pouf ** 2.2) * z * 2
                for sens in (-1, 1):
                    x, y = (net.width / 2 + sens * (x0 * (.7 + .3 * loin) + 17 * loin) * z) * 2, (y0 - 7 * pouf) * z * 2
                    ImageDraw.Draw(nuage).ellipse((x - r, y - r, x + r, y + r), fill=int(235 * (1 - pouf) ** .7))
            blanc = Image.new("RGBA", net.size, (*((70, 24, 74) if _rebelle else tenues.meler((12, 10, 18), MAGENTA, .28) if _sombre else tenues.meler((236, 242, 252), CYAN, .2 * bool(_habit.froid))), 0))
            blanc.putalpha(nuage.reduce(2))
            net = Image.alpha_composite(blanc, net)
        if casse > .02:
            net = _deregler(net, min(1, casse), t, z)
        if v["voile"] < .99:
            net.putalpha(net.getchannel("A").point(lambda a: int(a * max(0, v["voile"]))))
        if self.ninja is not None:
            net = _replier(net, *pli(self.ninja), (haut + h / 2) / FIN)
            if nuit and PLIEE < self.ninja < PLIEE + .24 and (ecart := round(20 * z * (1 - marche(self.ninja, PLIEE, .24)))):
                net = _fantomes(net, ecart)
            if 0 < (p := (self.ninja - PLIEE) / (FUMEE * .68)) < 1:  # le nuage d'où elle surgit, derrière elle
                petite = _nuage(p)
                ensemble = Image.new("RGBA", (max(net.width, petite.width), net.height))  # une phrase à l'écran : elle est plus large que son nuage
                ensemble.paste(petite, ((ensemble.width - petite.width) // 2, 0))
                ensemble.alpha_composite(net, ((ensemble.width - net.width) // 2, 0))
                net = ensemble
        return _au_milieu(net)


MANIES = {"clin": 1.1, "coup d'oeil": 1.5, "baille": 1.6, "content": 3 * SAUT, "s'étire": 1.5, "eternue": 1.5, "chantonne": 2.4, "poussiere": 2.5}  # {ce qu'elle fait quand elle s'ennuie : secondes}


class Manies:
    """Ce qu'il fait tout seul quand il s'ennuie, et sa tête qui tourne si la souris s'agite."""
    def __init__(self, t):
        self.prochaine, self.sens, self.virages, self.x = t + 9, 0, [], 0

    def suivre(self, humeur, t, souris_x):
        ecart, self.x = souris_x - self.x, souris_x
        if abs(ecart) > 25:
            if ecart * self.sens < 0:
                self.virages.append(t)
            self.sens = ecart
        self.virages = [v for v in self.virages if t - v < 1.2]
        if len(self.virages) >= 6:
            self.virages.clear()
            reagir("tourni", 2)
        if humeur == "calme" and t > self.prochaine:
            self.prochaine = t + random.uniform(12, 28)
            reagir(*random.choice([*MANIES.items(), *[*MANIES_SOMBRES.items()] * 2 * _rebelle]), eveil=False)


class Cachette:
    """Devant un jeu ou un film en plein écran, elle file par le haut de l'écran ; elle en redescend quand il se ferme."""
    def __init__(self, t):
        self.cachee, self.plein, self.partie, self.grande, self.scene, self.fin = True, False, t, -1e9, None, 0.0

    def suivre(self, humeur, plein, t):
        """L'humeur à jouer. None seulement une fois qu'elle est vraiment partie."""
        if humeur is None and not self.cachee:  # le grand jeu quand la partie commence ; vite quand elle vient seulement d'y parler, ou entre deux Alt + Tab
            self.scene = "file" if plein and not self.plein and t - self.grande > 30 else "file vite"
            self.cachee, self.partie, self.fin = True, t, t + SCENES[self.scene]
            if self.scene == "file":
                self.grande = t
        elif humeur is not None and self.cachee:
            self.scene = "revient" if t - self.partie > 20 else None
            self.cachee, self.fin = False, t + SCENES["revient"]
        self.plein = plein
        return self.scene if self.scene and t < self.fin and (humeur is None or humeur in CALMES) else humeur


def _ecran_sous(x, y):
    """(son numéro pour Windows, sa place) : l'écran où se trouve ce point, ou le plus proche."""
    ecran = win32api.MonitorFromPoint((x, y), win32con.MONITOR_DEFAULTTONEAREST)
    return int(ecran), win32api.GetMonitorInfo(ecran)["Monitor"]


class Voyage:
    """Elle suit la souris d'un écran à l'autre, vite et sans bruit : elle disparaît en ninja et surgit en haut au milieu du bon écran, quelle que soit leur disposition (choix d'Untel, 26/12/2026)."""
    PATIENCE = .09  # secondes : la souris ne fait peut-être que passer

    def __init__(self, x, y):
        self.numero, self.place = _ecran_sous(x, y) if suivre_souris else _ecran_sous(0, 0)
        self.x, self.y = self.milieu(self.place)
        self.debut, self.dehors, self.ninja = None, None, None  # ninja : secondes depuis qu'elle a commencé à disparaître
        _noter_lieu(self.place)

    @staticmethod
    def milieu(place):
        return place[0] + (place[2] - place[0] - TAILLE[0]) // 2, place[1]

    def attendue(self, t, x, y, relire=False):
        """L'écran où elle devrait être, ou None si c'est le sien ou si la souris vient à peine d'en changer. `relire` : les écrans ont pu être déplacés dans Windows sans que la souris bouge."""
        if self.ninja is not None:
            return None  # un tour à la fois
        if not suivre_souris:
            x, y = 0, 0  # le coin de l'écran principal
        dedans = self.place[0] <= x < self.place[2] and self.place[1] <= y < self.place[3]
        if dedans:
            self.dehors = None
            if not relire:
                return None
        else:
            self.dehors = self.dehors or t
            if t - self.dehors < self.PATIENCE:
                return None
        ecran = _ecran_sous(x, y)
        return ecran if ecran[1] != self.place else None

    def partir(self, t, ecran, saute=False):
        """`saute` : personne ne la voit, elle change de place sans rien montrer."""
        self.numero, self.place, self.dehors = *ecran, None
        self.debut, self.ninja = (None, None) if saute else (t, 0.0)
        if saute:
            self.x, self.y = self.milieu(self.place)
        _noter_lieu(self.place)

    def avancer(self, t):
        if self.ninja is None:
            return
        self.ninja = t - self.debut
        if self.ninja >= PLIEE:
            self.x, self.y = self.milieu(self.place)
        if self.ninja >= NINJA:
            self.ninja = self.debut = None


class _Carte(ctypes.Structure):  # D3DKMT_OPENADAPTERFROMHDC
    _fields_ = [("dc", wintypes.HDC), ("carte", wintypes.UINT), ("bas", wintypes.DWORD), ("haut", wintypes.LONG), ("source", wintypes.UINT)]


class Balayage:
    """Le rythme exact d'un écran : une image à chaque balayage, ni saccade ni image en double. Mesuré le 26/12/2026 : 8,33 ms à 0,2 près à 120 Hz, contre 6 à 19 en attendant Windows."""
    def __init__(self, *numeros):
        self.gdi, self.quoi, self.image_s = ctypes.windll.gdi32, None, 1 / 120
        try:
            noms = [win32api.GetMonitorInfo(n)["Device"] for n in numeros]
            cadences = [win32api.EnumDisplaySettings(nom, win32con.ENUM_CURRENT_SETTINGS).DisplayFrequency for nom in noms]
        except win32api.error:  # un écran vient de s'éteindre
            return
        vite = cadences.index(max(cadences))  # deux écrans différents : le plus rapide des deux
        self.image_s = 1 / max(50, cadences[vite])
        self.gdi.CreateDCW.restype, self.gdi.CreateDCW.argtypes = wintypes.HDC, [wintypes.LPCWSTR] * 3 + [ctypes.c_void_p]
        self.gdi.DeleteDC.argtypes = [wintypes.HDC]
        carte = _Carte(dc=self.gdi.CreateDCW(noms[vite], noms[vite], None, None))
        ouverte = self.gdi.D3DKMTOpenAdapterFromHdc(ctypes.byref(carte)) == 0
        self.gdi.DeleteDC(carte.dc)
        self.quoi = (wintypes.UINT * 3)(carte.carte, 0, carte.source) if ouverte else None

    def attendre(self):
        if not self.quoi or self.gdi.D3DKMTWaitForVerticalBlankEvent(self.quoi):
            time.sleep(self.image_s)  # un écran virtuel n'a pas de balayage

    def fermer(self):
        if self.quoi:
            self.gdi.D3DKMTCloseAdapter((wintypes.UINT * 1)(self.quoi[0]))


def _au_premier_rang(oui):
    """Le temps d'un voyage, rien ne passe devant ce fil : ni le ménage de Python, ni les autres fils, ni les autres programmes."""
    gc.disable() if oui else gc.enable()
    sys.setswitchinterval(.0005 if oui else .005)
    ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), 2 if oui else 0)


def _noter_lieu(place):
    global _lieu
    _lieu = place[0], place[1]


def _changer(sombre):
    """Sa tenue suit celui qui répond vraiment : pendant un jeu, le mode rebelle s'éteint et elle reprend la sienne."""
    global _sombre, _rebelle, _habit, CYAN, VIOLET, MAGENTA
    habit = tenues.REBELLE if sombre else tenues.de(tenue())
    if habit != _habit:
        _habit, _sombre, _rebelle = habit, habit.tube, sombre
        if habit.froid:  # sinon, le tube qui s'éteint garde les siennes jusqu'au bout
            CYAN, VIOLET, MAGENTA = habit[3:6]
        _nuages.clear()  # la fumée aussi change de couleur
        bruits.habiller("rebelle" if sombre else habit.sons)


class _Entete(ctypes.Structure):
    _fields_ = [("taille", wintypes.DWORD), ("l", wintypes.LONG), ("h", wintypes.LONG), ("plans", wintypes.WORD), ("bits", wintypes.WORD),
                ("reste", wintypes.DWORD * 6)]


class _Fenetre:
    """Une fenêtre sans cadre, transparente point par point, toujours devant et insensible aux clics."""
    vivantes = []

    def __init__(self):
        classe = win32gui.WNDCLASS()
        classe.lpszClassName, classe.lpfnWndProc = "JARVIS-ilot", {}
        try:
            win32gui.RegisterClass(classe)
        except win32gui.error:
            pass  # elle renaît après une erreur : Windows la connaît déjà
        style = win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE
        self.x, self.y = LOIN  # jusqu'à sa première image
        self.h = win32gui.CreateWindowEx(style, "JARVIS-ilot", "", win32con.WS_POPUP, self.x, self.y, *TAILLE, 0, 0, 0, None)
        gdi = ctypes.windll.gdi32
        gdi.CreateDIBSection.restype = wintypes.HBITMAP
        gdi.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
        self.ecran = win32gui.GetDC(0)
        self.dc, self.points = win32gui.CreateCompatibleDC(self.ecran), ctypes.c_void_p()
        entete = _Entete(40, TAILLE[0], -TAILLE[1], 1, 32)
        win32gui.SelectObject(self.dc, gdi.CreateDIBSection(self.dc, ctypes.byref(entete), 0, ctypes.byref(self.points), None, 0))
        win32gui.ShowWindow(self.h, win32con.SW_SHOWNOACTIVATE)
        _Fenetre.vivantes.append(self)

    def fermer(self):
        _Fenetre.vivantes.remove(self)
        try:
            win32gui.DestroyWindow(self.h)
        except win32gui.error:
            pass

    def placer(self, x, y):
        """Vrai si elle vient de bouger."""
        bouge, self.x, self.y = (x, y) != (self.x, self.y), x, y
        return bouge

    def montrer(self, image):
        """None : la même image, ailleurs."""
        if image is None:
            win32gui.SetWindowPos(self.h, 0, self.x, self.y, 0, 0, win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
            return
        octets = image.convert("RGBa").tobytes("raw", "BGRa")  # Windows attend des couleurs déjà multipliées par la transparence
        ctypes.memmove(self.points, octets, len(octets))
        win32gui.UpdateLayeredWindow(self.h, self.ecran, (self.x, self.y), TAILLE, self.dc, (0, 0), 0, (win32con.AC_SRC_OVER, 0, 255, win32con.AC_SRC_ALPHA), win32con.ULW_ALPHA)


def _souris():
    try:
        return win32gui.GetCursorPos()
    except win32gui.error:  # écran verrouillé
        return _lieu[0], _lieu[1] + 999


def _devant(ecran):
    """(programme et titre de la fenêtre active, y a-t-il un jeu ou un film en grand sur cet écran). Rien n'est gardé ni envoyé."""
    try:
        f = win32gui.GetForegroundWindow()
        return f"{psutil.Process(win32process.GetWindowThreadProcessId(f)[1]).name()} {win32gui.GetWindowText(f)}", jeux.plein_ecran(sur=ecran)
    except (psutil.Error, win32gui.error, ValueError):
        return "", False


VIFS = {*SCENES, "entend", "content", "amour", "alerte", "montre", "tourni", "attend", "bonjour", "au revoir", "avale", "clin", "eternue", "muet", "reprend", "chante", "habille", "poussiere"}  # brefs : à pleine vitesse. Ce qui dure (musique, réflexion) reste à 60 images


def animer(fin=None):
    """L'île, à lancer dans son propre fil. Une erreur de Windows (écran éteint, session verrouillée) ne la fait pas disparaître jusqu'au redémarrage : elle renaît."""
    while True:
        try:
            return _vivre(fin)
        except Exception as e:
            print("Ses yeux :", type(e).__name__, e)
            _au_premier_rang(False)
            for fenetre in list(_Fenetre.vivantes):
                fenetre.fermer()
            time.sleep(1)


def _vivre(fin):
    fenetre, dessin, manies, cachette, voyage = _Fenetre(), Dessin(), Manies(time.monotonic()), Cachette(time.monotonic()), Voyage(*_souris())
    programme, plein, vu, avant, devant, humeur, balayage = "", False, 0.0, time.monotonic(), 0.0, "calme", None
    relire, debut, fumee, bouffee = False, time.monotonic(), None, None  # la fenêtre du nuage laissé derrière elle, faite au premier besoin ; quand il a éclaté
    image_s = 1 / max(60, min(144, win32print.GetDeviceCaps(fenetre.ecran, 116)))  # la vitesse de l'écran (VREFRESH)
    while not fin or time.monotonic() < fin:
        t = time.monotonic()
        if t - vu > 1:
            voyage.numero, relire = _ecran_sous(voyage.x + TAILLE[0] // 2, voyage.y + 1)[0], True  # Windows change ces numéros quand un écran s'éteint, se rallume ou se déplace
            programme, plein, vu = *_devant(voyage.numero), t
            if not balayage and humeur not in MUE:  # jamais au milieu d'un tour de ninja : quatre millièmes, c'est la moitié d'une image
                _changer(rebelle())
        if humeur in MUE and humeur == dessin.humeur and t - dessin.depuis >= MUE[humeur]:
            _changer(humeur == "rebelle" or humeur == "habille" and rebelle())
        if t - devant > (.03 if _carte else 1):  # les yeux restent au-dessus de la carte qui s'ouvre
            devant = t
            win32gui.SetWindowPos(fenetre.h, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        sx, sy = _souris()
        if not _carte and (ecran := voyage.attendue(t, sx, sy, relire)):  # une carte ouverte sous ses yeux la retient
            programme, occupe = _devant(ecran[0])
            if humeur is not None and occupe:  # un jeu occupe l'autre écran : elle s'efface ici au lieu de lui passer devant
                plein, vu = True, t
            else:  # partie devant un jeu, elle réapparaît là-bas sans rien montrer ici
                if humeur is not None:
                    if not balayage:
                        balayage = Balayage(voyage.numero, ecran[0])
                        _au_premier_rang(True)
                        balayage.attendre()
                    fumee = fumee or _Fenetre()
                    win32gui.SetWindowPos(fumee.h, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
                    fumee.placer(voyage.x, voyage.y)
                    bouffee = time.monotonic() + ECLATE
                t = time.monotonic()
                voyage.partir(t, ecran, saute=humeur is None)
                plein, vu = occupe, t
        relire = False
        voyage.avancer(t)
        dessin.ninja = voyage.ninja
        if bouffee and t >= bouffee:  # la fumée reste sur l'ancien écran pendant qu'elle surgit sur l'autre
            p = (t - bouffee) / FUMEE
            if p < 1:
                fumee.montrer(_au_milieu(_nuage(p)))
            else:  # dissipée : rangée hors de vue
                fumee.placer(*LOIN)
                fumee.montrer(None)
                bouffee = None
        if balayage and voyage.ninja is None and not bouffee:
            _au_premier_rang(False)
            balayage = balayage.fermer()
        humeur, texte = choisir(t, programme, plein)
        manies.suivre(humeur, t, sx)
        humeur = cachette.suivre(humeur, plein, t)
        ecart, sy = (sx - voyage.x - TAILLE[0] / 2) / ZOOM, (sy - voyage.y) / ZOOM
        dessous = 0 <= sy < 56 and abs(ecart) < dessin.v["l"] / 2 + 14
        bouge = fenetre.placer(voyage.x, voyage.y)
        image = dessin.image(humeur, texte, t, min(.05, t - avant), max(-1, min(1, ecart / 700)), 0 if humeur is None else .15 if dessous else 1, niveau(t), max(0, min(1, sy / 900)))
        avant = t
        if dessin.bruits and bruyante(humeur, programme):
            for bruit in dessin.bruits:
                bruits.jouer(*bruit)
        if image or bouge:
            fenetre.montrer(image)
        win32gui.PumpWaitingMessages()
        if balayage:
            balayage.attendre()
            continue
        if len(_nuages) < COMBIEN and t - debut > 5:  # une image de fumée à la fois : personne ne le voit
            _nuage(len(_nuages) / COMBIEN + 1e-6)
        time.sleep(max(.002, (.2 if humeur is None else image_s if texte or humeur in VIFS or max(map(abs, dessin.d.values())) > 1 else 1 / 60) - (time.monotonic() - t)))
