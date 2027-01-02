"""Ses tenues : les mêmes yeux, les mêmes gestes, d'autres lumières. Une tenue ne change jamais ce qu'il fait ni ce qu'il dit.

« douce » garde son allure et teinte ses lueurs ; « néon » l'entoure d'un tube allumé ; « vivante » change toute seule, avec l'heure ou la saison.
Une demande d'accord et une alerte gardent toujours leur couleur : elles préviennent. C'est pourquoi aucune tenue n'est ambre ni corail (Workspace/test_tenues.py)."""
import colorsys
import math
import re
import time
from collections import namedtuple
from functools import lru_cache

Tenue = namedtuple("Tenue", "nom genre detail froid milieu chaud yeux fond poussiere tube sons", defaults=(False, ""))  # froid : il écoute, il parle ; chaud : le reste ; fond : ses boutons ; poussiere : ce qui s'envole autour de lui ; tube : un néon fait le tour ; sons : le monde de ses bruits (mondes.py)
GRIS, BLANC = "#1f1f23", (255, 255, 255)
REBELLE = Tenue("Cyberdark", "néon", "celle du mode rebelle", (70, 245, 255), (140, 80, 255), (255, 42, 130), BLANC, GRIS, "pixel", True)
TENUES = {
    "minuit": Tenue("Minuit", "douce", "la sienne : une couleur par humeur", None, None, None, BLANC, GRIS, "etoile"),
    "lagon": Tenue("Lagon", "douce", "l'eau claire et le grand fond", (92, 226, 255), (84, 168, 255), (72, 120, 255), (200, 241, 255), "#15232e", "bulle"),
    "sousbois": Tenue("Sous-bois", "douce", "la mousse, et un peu de soleil", (126, 236, 150), (160, 232, 120), (188, 232, 92), (221, 255, 219), "#18241b", "feuille"),
    "cannelle": Tenue("Cannelle", "douce", "un thé au coin du feu", (255, 212, 182), (240, 178, 158), (222, 148, 152), (255, 236, 220), "#271e1b", "braise"),
    "cerisier": Tenue("Cerisier", "douce", "des pétales, et du rose jusqu'au bout", (255, 190, 222), (255, 150, 205), (255, 112, 184), (255, 226, 239), "#291b23", "petale"),
    "aurore": Tenue("Aurore", "douce", "un ciel du Nord, vert puis violet", (116, 255, 205), (120, 190, 255), (178, 126, 255), (214, 255, 242), "#1a1c2e", "etoile"),
    "couchant": Tenue("Couchant", "néon", "le ciel rose, juste avant la nuit", (255, 150, 205), (200, 110, 255), (120, 90, 255), BLANC, GRIS, "etoile", True),
    "laser": Tenue("Laser", "néon", "vert acide et violet de concert", (176, 255, 72), (150, 170, 190), (164, 82, 255), BLANC, GRIS, "trait", True),
    "glacier": Tenue("Glacier", "néon", "la glace vive, et le bleu dessous", (196, 242, 255), (140, 190, 255), (88, 138, 255), BLANC, GRIS, "flocon", True),
    "cameleon": Tenue("Caméléon", "vivante", "il change avec l'heure", None, None, None, BLANC, GRIS, "etoile"),
    "saisons": Tenue("Saisons", "vivante", "il change avec le temps de l'année", None, None, None, BLANC, GRIS, "etoile"),
    # les mondes : une tenue et ses bruits
    "arcade": Tenue("Arcade", "monde", "une borne de jeu des années 80, en 8 bits", (110, 255, 120), (90, 235, 210), (90, 170, 255), BLANC, GRIS, "pixel", True, "8bit"),
    "console": Tenue("Console", "monde", "un jeu de plateforme, ses pièces et ses sauts", (104, 206, 255), (150, 236, 120), (150, 236, 120), (236, 250, 255), "#17232c", "coeur", False, "jeu"),
    "cinema": Tenue("Cinéma", "monde", "le velours rouge, les violons et le pop-corn", (238, 232, 218), (214, 140, 150), (190, 44, 84), (255, 250, 238), "#26181c", "popcorn", False, "film"),
    "cosmos": Tenue("Cosmos", "monde", "un vieux film de soucoupes volantes", (150, 255, 184), (140, 190, 240), (146, 108, 255), (226, 255, 234), "#181d2c", "planete", False, "scifi"),
    "futur": Tenue("Futur", "monde", "du verre, de l'air et des hologrammes", (206, 230, 255), (150, 214, 255), (118, 250, 236), BLANC, GRIS, "hexagone", True, "futur"),
    "metal": Tenue("Métal", "monde", "l'acier, la foudre et les grosses guitares", (206, 220, 242), (128, 150, 196), (84, 108, 190), BLANC, GRIS, "eclair", True, "metal"),
    "demon": Tenue("Démon", "monde", "deux petites cornes et un mauvais coup en tête", (214, 24, 62), (150, 20, 112), (112, 34, 190), (255, 224, 216), "#22141c", "flamme", True, "demon"),
}
GENRES = {"douce": "Douces", "néon": "Néon", "vivante": "Vivantes", "monde": "Mondes"}
DEPART = "minuit"


def _rond(rayon, x=0.0, y=0.0):
    return [(x + rayon * math.cos(k * math.tau / 20), y + rayon * math.sin(k * math.tau / 20)) for k in range(20)]


def _arc(large, pointe):
    return [(large * math.sin(k * math.tau / 24) * pointe(k * math.tau / 24), -math.cos(k * math.tau / 24)) for k in range(24)]


# Ce qui s'envole autour de lui, en formes simples d'un rayon de 1 : (points, épaisseur du trait ou 0 si c'est plein, ton : 1 sa couleur, moins de 1 plus sombre, 2 blanc)
GRAINS = {
    "etoile": (([(0, -1.1), (.28, -.28), (1.1, 0), (.28, .28), (0, 1.1), (-.28, .28), (-1.1, 0), (-.28, -.28)], 0, 1),),
    "petale": (([(0, -.62), *_arc(.66, lambda a: 1 - .3 * math.cos(a))[1:]], 0, 1),),  # une goutte, avec un cran au bout
    "feuille": ((_arc(.52, lambda a: abs(math.sin(a)) ** .3), 0, 1), ([(0, -.7), (0, 1.25)], .16, .6)),
    "bulle": ((_rond(.87), .26, 1), (_rond(.2, -.35, -.4), 0, 2)),
    "braise": ((_rond(.62), 0, 1), (_rond(.3), 0, 2)),
    "flocon": tuple(([(-math.cos(a), -math.sin(a)), (math.cos(a), math.sin(a))], .26, 1) for a in (0, math.pi / 3, 2 * math.pi / 3)),
    "pixel": (([(-.6, -.6), (.6, -.6), (.6, .6), (-.6, .6)], 0, 1),),
    "trait": (([(-1.5, 0), (1.5, 0)], .5, 1),),
    "coeur": (([(-.9, -.7), (-.3, -.7), (-.3, -.4), (.3, -.4), (.3, -.7), (.9, -.7), (.9, 0), (.6, 0), (.6, .4), (.3, .4), (.3, .8), (-.3, .8), (-.3, .4), (-.6, .4), (-.6, 0), (-.9, 0)], 0, 1),),  # en gros pixels
    "popcorn": ((_rond(.52, -.35, -.2), 0, 2), (_rond(.5, .38, -.28), 0, 2), (_rond(.56, .02, .32), 0, 1), (_rond(.2, 0, 0), 0, .8)),
    "planete": ((_rond(.6), 0, 1), ([(1.25 * math.cos(k * math.tau / 24), .34 * math.sin(k * math.tau / 24)) for k in range(24)], .15, 2)),
    "hexagone": (([(.95 * math.cos(k * math.tau / 6), .95 * math.sin(k * math.tau / 6)) for k in range(6)], .2, 1),),
    "eclair": (([(.25, -1.2), (-.6, .15), (-.05, .15), (-.3, 1.2), (.62, -.25), (.06, -.25)], 0, 1),),
    "flamme": (([(0, -1.25), (.35, -.5), (.72, .05), (.62, .62), (.25, .95), (-.25, .95), (-.62, .62), (-.66, .1), (-.3, -.25), (-.18, -.7)], 0, 1), ([(.02, -.25), (.3, .3), (.2, .72), (-.2, .72), (-.3, .35)], 0, 2)),
}
DROITS = {"pixel", "coeur", "popcorn", "flamme", "eclair"}  # ceux-là ne tournent pas sur eux-mêmes


def grain(genre, x, y, rayon, tour, couleur):
    """Une poussière posée en (x, y) et tournée : des formes prêtes à dessiner, (points, épaisseur ou 0, couleur). Les yeux et les fenêtres la tracent chacun à leur façon."""
    c, n = (1, 0) if genre in DROITS else (math.cos(tour), math.sin(tour))
    for points, trait, ton in GRAINS[genre]:
        yield [(x + (u * c - w * n) * rayon, y + (u * n + w * c) * rayon) for u, w in points], trait * rayon, BLANC if ton > 1 else tuple(int(v * ton) for v in couleur)


_CIEL = (0, "aurore"), (6, "cerisier"), (9, "lagon"), (16, "sousbois"), (19, "cannelle"), (22, "aurore"), (24, "aurore")  # à telle heure, telle lumière ; il glisse vers la suivante pendant la dernière heure
_ANNEE = "glacier", "cerisier", "lagon", "cannelle"  # hiver, printemps, été, automne


def _rvb(hexa):
    return tuple(int(hexa[k:k + 2], 16) for k in (1, 3, 5))


def _hexa(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x))) for x in c)


def meler(a, b, part):
    """Entre deux couleurs, écrites « #1f1f23 » ou (31, 31, 35)."""
    if isinstance(a, str):
        return _hexa(meler(_rvb(a), _rvb(b), part))
    return tuple(round(x + (y - x) * part) for x, y in zip(a, b))


def de(cle, quand=None):
    """La tenue de ce nom, ou la sienne. `quand` : une date (time.struct_time), pour les vivantes ; elles avancent par quarts d'heure, sans qu'on les voie changer."""
    if cle not in ("cameleon", "saisons"):
        return TENUES.get(cle, TENUES[DEPART])
    quand = quand or time.localtime()
    return _vivante(cle, quand.tm_mon, quand.tm_mday, quand.tm_hour + quand.tm_min // 15 / 4)


@lru_cache(8)
def _vivante(cle, mois, jour, heure):
    if cle == "saisons":
        return TENUES[_ANNEE[(mois - (jour < 21)) % 12 // 3]]._replace(nom=TENUES[cle].nom, detail=TENUES[cle].detail)
    (_, a), (h1, b) = next((x, y) for x, y in zip(_CIEL, _CIEL[1:]) if x[0] <= heure <= y[0])
    a, b, part = TENUES[a], TENUES[b], max(0.0, heure - (h1 - 1))
    return Tenue(TENUES[cle].nom, "douce", TENUES[cle].detail, *(meler(x, y, part) for x, y in zip(a[3:8], b[3:8])), (b if part > .5 else a).poussiere)


@lru_cache(4096)
def couleur(hexa, tenue):
    """Une couleur de ses fenêtres, dans cette tenue : les gris se teintent, les bleus et les verts deviennent son froid, les violets et les roses son chaud. Le noir et le blanc restent, le rouge et l'ambre aussi : ils préviennent."""
    if not tenue.froid:
        return hexa
    c = _rvb(hexa)
    teinte, clair, vif = colorsys.rgb_to_hls(*(x / 255 for x in c))
    if clair < .03 or clair > .97:
        return hexa
    if vif < .16:
        part = min(1.5, clair / .13) if clair < .5 else .5  # un texte gris se teinte à peine
        return _hexa(x + (y - z) * part for x, y, z in zip(c, _rvb(tenue.fond), _rvb(GRIS)))
    if not 75 <= teinte * 360 <= 345:
        return hexa
    t, l, s = colorsys.rgb_to_hls(*(x / 255 for x in (tenue.froid if teinte * 360 < 235 else tenue.chaud)))
    return _hexa(x * 255 for x in colorsys.hls_to_rgb(t, l if clair >= .5 else clair, s * vif))


def habiller(style, tenue):
    """Toute une feuille de style, dans cette tenue."""
    return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: couleur(m[0].lower(), tenue), style)
