"""Les yeux de JARVIS : une petite île noire en haut de l'écran. Elle laisse passer les clics et s'efface sous la souris."""
import ctypes
import math
import random
import re
import textwrap
import threading
import time
from ctypes import wintypes

import numpy as np
import psutil
import win32api
import win32con
import win32gui
import win32print
import win32process
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LARGEUR, HAUTEUR = 620, 72  # à 100 % ; tout suit ensuite le zoom choisi dans Windows
ZOOM = max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96)
FIN = 2 if ZOOM >= 1.5 and (2 * ZOOM).is_integer() else 4  # le dessin est fait trop grand puis réduit, pour des bords lisses ; un écran fin en demande moins
TRAIT = round(FIN * ZOOM)  # points dessinés par point logique
TAILLE = LARGEUR * TRAIT // FIN, HAUTEUR * TRAIT // FIN  # la fenêtre, en vrais points d'écran
SOMMEIL = 300
LETTRES = 52  # par ligne de texte affichée
AMBIANCES = (("musique", r"spotify|deezer"), ("film", r"netflix|youtube|twitch|disney|crunchyroll|prime video|vlc"),
             ("concentre", r"code\.exe|visual studio|powershell|terminal|claude|blender|unreal"), ("curieux", r"discord|whatsapp|messenger"))

_verrou = threading.Lock()
_carte = False  # une carte est ouverte sous les yeux
_base, _parole, _accord, _bref = "reveil", None, None, None  # _parole : (texte, début, niveaux de la voix) ; _bref : (humeur, fin)
_dernier = time.monotonic()


def _noter(**valeurs):
    global _dernier
    with _verrou:
        globals().update(valeurs)
        _dernier = time.monotonic()


def statut(texte):
    """Traduit l'état affiché dans la fenêtre de JARVIS."""
    _noter(_base=next((h for mot, h in (("Micro coupé", "muet"), ("panne", "triste"), ("indisponible", "triste"), ("réfléchis", "reflechit"), ("Travail", "travaille"), ("réveille", "reveil")) if mot in texte), "calme"))


def parle(texte, niveaux=()):
    """`niveaux` : force de la voix de 0 à 1, toutes les 50 ms."""
    _noter(_parole=(texte, time.monotonic(), niveaux) if texte else None)


def niveau(t):
    parole = _parole
    if not parole:
        return 0.0
    rang = int((t - parole[1]) / .05)
    if len(parole[2]):
        return float(parole[2][rang]) if rang < len(parole[2]) else 0.0
    return .5 + .4 * math.sin(t * 9)


def carte(ouverte):
    _noter(_carte=ouverte)


def demande(texte):
    _noter(_accord=texte or None)


def reagir(humeur, duree=1.6, eveil=True):
    global _bref
    bref = (humeur, time.monotonic() + duree)
    if eveil:
        _noter(_bref=bref)
    else:
        _bref = bref  # une manie ne l'empêche pas de s'endormir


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
    if parole:
        return "parle", page(parole[0], maintenant - parole[1])
    if bref and maintenant < bref[1]:
        return bref[0], ""
    if base in ("reflechit", "travaille"):
        return base, ""
    if _carte:
        return "montre", ""
    if plein_ecran:
        return None, ""
    if base != "calme":
        return base, ""
    autour = ambiance(programme)
    if autour == "calme" and maintenant - dernier > SOMMEIL:
        autour = "dort"
    elif autour == "calme" and time.localtime().tm_hour < 6:
        autour = "fatigue"
    return autour, ""


def visage(humeur, t):
    """Ce que font les yeux. joie : 1 sourit, -1 triste ; x None : ils suivent la souris ; clin : l'œil droit se ferme."""
    f = dict(o=1.0, joie=0.0, x=None, y=0.0, saut=0.0, clin=0.0, large=1.0, joues=0.0, coeur=0.0)
    s = math.sin
    f |= {
        "entend": dict(o=1.3, large=1.12),
        "reflechit": dict(x=7 * s(t * 2.2), y=-4 + s(t * 4.4), o=.95),
        "travaille": dict(o=.55, x=8 * s(t * 4.5), large=1.1),
        "attend": dict(o=1.22, saut=-3 * abs(s(t * 3.2)), joie=-.12),
        "content": dict(joie=1, x=0, saut=-4 * abs(s(t * 7)), joues=1, large=1.15),
        "amour": dict(x=0, saut=-2 * abs(s(t * 5)), joues=1, coeur=1, large=1.25 + .12 * s(t * 9)),
        "alerte": dict(o=1.3, x=5 * s(t * 26), large=1.1),
        "tourni": dict(x=6 * math.cos(t * 9), y=5 * s(t * 9), o=.8),
        "musique": dict(joie=.9, x=6 * s(t * 3), saut=-3 * abs(s(t * 6)), joues=.6),
        "film": dict(o=1.2, y=3, large=1.1),
        "concentre": dict(o=.62, x=7 * s(t * 1.2), y=1.5, large=1.08),
        "montre": dict(o=1.05, y=5, large=1.08),
        "curieux": dict(o=1.12, y=-2, large=1.06),
        "triste": dict(o=.85, joie=-1, x=0, y=3),
        "fatigue": dict(o=.42 + .12 * s(t * .8), y=2, joie=-.25),
        "dort": dict(o=.1, x=0, y=3 + s(t * 1.5), large=1.15),
        "reveil": dict(o=.1, x=0, y=3, large=1.15),
        "muet": dict(o=.7),
        "clin": dict(clin=1, joie=.35, x=2),
        "baille": dict(o=.25, joie=.5, x=0, y=-2, large=1.2),
        "coup d'oeil": dict(x=9 if t % 3 < 1.5 else -9, o=1.1),
    }.get(humeur, {})
    return f


def _sur_noir(couleur, force):
    """Une couleur pâlie mais opaque : un vrai transparent laisserait voir l'écran à travers l'île."""
    return (*(int(c * max(0, min(1, force))) for c in couleur), 255)


HALOS = {"entend": (90, 190, 255), "reflechit": (150, 130, 255), "travaille": (255, 180, 80), "parle": (90, 190, 255), "attend": (255, 190, 70), "content": (110, 235, 160),
         "amour": (255, 120, 160), "alerte": (255, 110, 90), "musique": (225, 120, 255), "triste": (90, 120, 200)}
LARGEURS = {"entend": 154, "reflechit": 158, "travaille": 140, "musique": 168, "dort": 140, "amour": 146, "content": 146, "alerte": 140, "baille": 126, "muet": 136}


class Dessin:
    """L'île en mouvement : chaque valeur rejoint sa cible comme un ressort, donc une expression se transforme en une autre."""
    def __init__(self):
        self.v = dict(l=60.0, h=30.0, o=.1, x=0.0, y=0.0, texte=0.0, voile=0.0, joie=0.0, saut=0.0, clin=0.0, large=1.0, joues=0.0, coeur=0.0, halo=0.0, r=90.0, g=190.0, b=255.0)
        self.d = dict.fromkeys(self.v, 0.0)
        self.police, self.petite = ImageFont.truetype("seguisb.ttf", 15 * TRAIT), ImageFont.truetype("seguisb.ttf", 11 * TRAIT)
        self.cligne, self.ecrit, self.dernier, self.pochoir = time.monotonic() + 3, "", None, (None, None)

    def vers(self, dt, **cibles):
        for cle, cible in cibles.items():
            vif = cle in ("o", "clin")  # une paupière est plus rapide qu'un corps
            for _ in range(2):  # deux petits pas : le ressort reste stable même si une image a du retard
                self.d[cle] = (self.d[cle] + (cible - self.v[cle]) * (900 if vif else 210) * dt / 2) * math.exp(-(40 if vif else 19) * dt / 2)
                self.v[cle] += self.d[cle] * dt / 2

    def _oeil(self, d, cx, cy, s, cote):
        """Un œil dont le contour se déforme : rond, souriant, triste ou en cœur."""
        v, w = self.v, 5.6 * self.v["large"] * s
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
            if coeur:
                hx, hy = 16 * n ** 3 / 16 * 8.2 * s, -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) / 16 * 8.2 * s
                # le cœur part du haut : on décale le contour rond d'un quart de tour pour que les points se correspondent
                rx, ry = w * math.copysign(abs(n) ** .8, n), -h * math.copysign(abs(c) ** .8, c)
                x, y = rx + (hx - rx) * coeur, ry + (hy - ry) * coeur
            points.append((cx + x, cy + y))
        d.polygon(points, fill=(255, int(255 - 130 * coeur), int(255 - 90 * coeur), 255))

    def _decor(self, d, humeur, t, droite, cy, s, niveau):
        """Les petits détails à droite des yeux."""
        blanc = lambda a: _sur_noir((255, 255, 255), a)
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
        elif humeur == "dort":
            for k in range(2):
                p = (t * .45 + k * .5) % 1
                d.text((droite - (30 - 12 * p) * s, cy + (4 - 16 * p) * s), "z", font=self.petite, fill=blanc(math.sin(p * math.pi)), anchor="mm")
        elif humeur in ("content", "amour"):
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

    def image(self, humeur, texte, t, dt, souris=0.0, voile=1.0, niveau=0.0):
        """L'image suivante, ou None si rien n'a bougé : au repos, l'île ne coûte presque rien."""
        f = visage(humeur or "calme", t)
        if humeur == "parle":  # les yeux vivent au rythme de la vraie voix
            f |= dict(o=.95 + .3 * niveau, saut=-3.5 * niveau, joie=.25)
        if t > self.cligne + .11:
            self.cligne = t + (random.uniform(.16, .2) if random.random() < .18 else random.uniform(2, 5.5))  # parfois deux fois de suite
        if self.cligne < t and humeur not in ("dort", "reveil", "content", "amour"):
            f["o"] = .06
        if texte:
            self.ecrit = texte
        halo = HALOS.get(humeur)
        largeur = min(LARGEUR - 30, 118 + self.police.getlength(self.ecrit) / TRAIT) if texte else LARGEURS.get(humeur, 116)
        self.vers(dt, l=largeur, h=44 if texte else 42 if humeur in HALOS else 34, texte=1 if texte else 0, voile=voile, halo=(.75 + .25 * math.sin(t * 4)) if halo else 0,
                  **dict(zip("rgb", halo or [self.v[c] for c in "rgb"])), **{c: f[c] for c in ("o", "y", "joie", "saut", "clin", "large", "joues", "coeur")}, x=f["x"] if f["x"] is not None else 6 * souris)
        v, s = self.v, TRAIT
        anime = t if humeur in ("reflechit", "musique", "parle", "dort", "content", "amour") else 0
        etat = (humeur, anime, self.ecrit if texte else "", *(round(v[c] * n) for c, n in (("l", 3), ("h", 3), ("o", 40), ("x", 5), ("y", 5), ("saut", 5), ("texte", 60), ("voile", 60), ("halo", 40), ("joie", 40), ("clin", 40), ("large", 40), ("joues", 30), ("coeur", 40))))
        if etat == self.dernier:
            return None
        self.dernier = etat
        l, h = min(LARGEUR - 28, max(30, v["l"])) * s, min(HAUTEUR - 26, max(20, v["h"])) * s
        utile = min(LARGEUR, int(l / s) // 2 * 2 + 30)  # on ne dessine que la partie visible
        im = Image.new("CMYK", (utile * s, HAUTEUR * s))  # quatre couches quelconques : tout est opaque ou vide, Pillow s'épargne ainsi deux conversions géantes par image
        d = ImageDraw.Draw(im)
        gauche, haut = (utile * s - l) / 2, 7 * s
        d.rounded_rectangle((gauche, haut, gauche + l, haut + h), h / 2, fill=(0, 0, 0, 255))
        part = max(0, min(1, v["texte"]))
        decale = 15 * max(0, min(1, (l / s - 118) / 40)) * (humeur in LARGEURS and humeur not in ("entend", "travaille", "baille"))
        cx = (utile * s / 2 - decale * s) * (1 - part) + (gauche + 36 * s) * part + v["x"] * s
        cy = haut + h / 2 + (v["y"] + v["saut"]) * s
        if v["joues"] > .05:
            for cote in (-1, 1):
                x, y = cx + cote * 23 * s, cy + 5.5 * s
                d.ellipse((x - 4 * s, y - 2.3 * s, x + 4 * s, y + 2.3 * s), fill=_sur_noir((255, 120, 140), .7 * v["joues"]))
        for cote in (-1, 1):
            self._oeil(d, cx + cote * 12 * s, cy, s, cote)
        if part > .5:
            if self.pochoir[0] != self.ecrit:  # les lettres ne sont dessinées qu'une fois par phrase
                lettres = Image.new("L", (int(self.police.getlength(self.ecrit)) + 8, 30 * s))
                ImageDraw.Draw(lettres).text((2, 15 * s), self.ecrit, font=self.police, fill=255, anchor="lm")
                self.pochoir = self.ecrit, lettres
            im.paste(_sur_noir((255, 255, 255), part * 2 - 1), (round(gauche + 68 * s) - 2, round(haut + h / 2) - 15 * s), self.pochoir[1])
        if humeur != "parle" or part > .8:
            self._decor(d, humeur, t, gauche + l, haut + h / 2, s, niveau)
        petit = im.reduce(FIN)
        net, z = Image.frombytes("RGBa", petit.size, petit.tobytes()).convert("RGBA"), s / FIN
        if v["halo"] > .03:  # une lueur douce autour, de la couleur de l'humeur
            lueur = Image.new("L", net.size)
            ImageDraw.Draw(lueur).rounded_rectangle((gauche / FIN - z, haut / FIN - z, (gauche + l) / FIN + z, (haut + h) / FIN + z), h / FIN / 2 + z, fill=int(230 * min(1, v["halo"])))
            fond = Image.new("RGBA", net.size, tuple(int(max(0, min(255, v[c]))) for c in "rgb") + (0,))
            fond.putalpha(lueur.filter(ImageFilter.GaussianBlur(2.2 * z)))
            net = Image.alpha_composite(fond, net)
        if v["voile"] < .99:
            net.putalpha(net.getchannel("A").point(lambda a: int(a * max(0, v["voile"]))))
        entiere = Image.new("RGBA", TAILLE)
        entiere.paste(net, ((TAILLE[0] - net.width) // 2, 0))
        return entiere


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
            reagir(random.choice(("clin", "coup d'oeil", "baille", "content")), 1.5, eveil=False)


class _Entete(ctypes.Structure):
    _fields_ = [("taille", wintypes.DWORD), ("l", wintypes.LONG), ("h", wintypes.LONG), ("plans", wintypes.WORD), ("bits", wintypes.WORD),
                ("reste", wintypes.DWORD * 6)]


class _Fenetre:
    """Une fenêtre sans cadre, transparente point par point, toujours devant et insensible aux clics."""
    def __init__(self):
        classe = win32gui.WNDCLASS()
        classe.lpszClassName, classe.lpfnWndProc = "JARVIS-ilot", {}
        win32gui.RegisterClass(classe)
        style = win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE
        self.x = (win32api.GetSystemMetrics(0) - TAILLE[0]) // 2
        self.h = win32gui.CreateWindowEx(style, "JARVIS-ilot", "", win32con.WS_POPUP, self.x, 0, *TAILLE, 0, 0, 0, None)
        gdi = ctypes.windll.gdi32
        gdi.CreateDIBSection.restype = wintypes.HBITMAP
        gdi.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
        self.ecran = win32gui.GetDC(0)
        self.dc, self.points = win32gui.CreateCompatibleDC(self.ecran), ctypes.c_void_p()
        entete = _Entete(40, TAILLE[0], -TAILLE[1], 1, 32)
        win32gui.SelectObject(self.dc, gdi.CreateDIBSection(self.dc, ctypes.byref(entete), 0, ctypes.byref(self.points), None, 0))
        win32gui.ShowWindow(self.h, win32con.SW_SHOWNOACTIVATE)

    def montrer(self, image):
        p = np.asarray(image).astype(np.uint16)
        p[..., :3] = p[..., :3] * p[..., 3:] // 255  # Windows attend des couleurs déjà multipliées par la transparence
        octets = p[..., [2, 1, 0, 3]].astype(np.uint8).tobytes()
        ctypes.memmove(self.points, octets, len(octets))
        win32gui.UpdateLayeredWindow(self.h, self.ecran, (self.x, 0), TAILLE, self.dc, (0, 0), 0, (win32con.AC_SRC_OVER, 0, 255, win32con.AC_SRC_ALPHA), win32con.ULW_ALPHA)


def _devant():
    """(programme et titre de la fenêtre active, plein écran). Rien n'est gardé ni envoyé."""
    try:
        f = win32gui.GetForegroundWindow()
        etat = ctypes.c_int()
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(etat))
        return f"{psutil.Process(win32process.GetWindowThreadProcessId(f)[1]).name()} {win32gui.GetWindowText(f)}", etat.value in (2, 3, 4)
    except (psutil.Error, win32gui.error, ValueError):
        return "", False


VIFS = {"entend", "content", "amour", "alerte", "montre", "tourni"}  # brefs : à pleine vitesse. Ce qui dure (musique, réflexion) reste à 60 images


def animer(fin=None):
    """Boucle de l'île, à lancer dans son propre fil."""
    fenetre, dessin, manies = _Fenetre(), Dessin(), Manies(time.monotonic())
    programme, plein, vu, avant, devant = "", False, 0.0, time.monotonic(), 0.0
    image_s = 1 / max(60, min(144, win32print.GetDeviceCaps(fenetre.ecran, 116)))  # la vitesse de l'écran (VREFRESH)
    while not fin or time.monotonic() < fin:
        t = time.monotonic()
        if t - vu > 1:
            programme, plein, vu = *_devant(), t
        if t - devant > (.03 if _carte else 1):  # les yeux restent au-dessus de la carte qui s'ouvre
            devant = t
            win32gui.SetWindowPos(fenetre.h, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        humeur, texte = choisir(t, programme, plein)
        try:
            sx, sy = win32gui.GetCursorPos()
        except win32gui.error:  # écran verrouillé
            sx, sy = 0, 999
        manies.suivre(humeur, t, sx)
        ecart, sy = (sx - fenetre.x - TAILLE[0] / 2) / ZOOM, sy / ZOOM
        dessous = sy < 56 and abs(ecart) < dessin.v["l"] / 2 + 14
        image = dessin.image(humeur, texte, t, min(.05, t - avant), max(-1, min(1, ecart / 700)), 0 if humeur is None else .15 if dessous else 1, niveau(t))
        avant = t
        if image:
            fenetre.montrer(image)
        win32gui.PumpWaitingMessages()
        time.sleep(max(.002, (.2 if humeur is None else image_s if texte or humeur in VIFS or max(map(abs, dessin.d.values())) > 1 else 1 / 60) - (time.monotonic() - t)))
