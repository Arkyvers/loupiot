"""Son cerveau, vu de l'intérieur : 2 048 de ses vrais neurones, leurs vrais liens, et ce que chaque mot y réveille, en direct.

Ce qui est vrai, lu dans le fichier de son cerveau : les neurones (64 pour chacun de ses 32 étages, sur 393 216), les liens (ce que l'un écrit et que l'autre écoute), ce qu'un mot lu réveille, ce qui pousse vers les mots qu'il envisage, et ceux que le programme Rebelle a changés.
Ce qui est dessiné : leur place. Un neurone artificiel n'en a pas ; on leur a donné la forme d'un cerveau. Et l'effet de la phrase entière manque : Ollama ne le dit pas, on montre celui de chaque mot."""
import base64
import io
import json
import math
import mmap
import os
import re
import struct
import sys
import threading
import time
import urllib.request

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")  # le reste du processeur est pour sa voix
import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen
from PyQt6.QtWidgets import QWidget

DONNEES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "neurones.txt")  # fait par Workspace/neurones, une fois pour toutes ; en texte, car les mises à jour n'acceptent rien d'autre
REBELLE, NORMAL = "hf.co/darrellbest/Qwen3.5-9B-Heretic-GGUF:Q4_K_M", "qwen3.5:9b"  # le même cerveau, retravaillé ou non
NOMS = {REBELLE: "Rebelle", NORMAL: "Cerveau normal"}
ETAGES, PAR_ETAGE = 32, 64


def ou(modele):
    """Où Ollama range ce cerveau."""
    requete = urllib.request.Request("http://127.0.0.1:11434/api/show", json.dumps({"model": modele}).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=5) as reponse:
        return re.search(r"^FROM (.+)$", json.load(reponse)["modelfile"], re.M)[1].strip().strip('"')


def _octets():
    """Comment le fichier écrit chaque octet d'un mot (table de GPT-2)."""
    visibles = [*range(33, 127), *range(161, 173), *range(174, 256)]
    autres = [b for b in range(256) if b not in visibles]
    return {**{b: chr(b) for b in visibles}, **{b: chr(256 + k) for k, b in enumerate(autres)}}


OCTETS = _octets()


def clair(blocs, sorte):
    """Les nombres d'un tableau compressé : Q4_K (12) ou Q6_K (14), par blocs de 256."""
    b = blocs.reshape(-1, {12: 144, 14: 210}[sorte])
    n = len(b)
    if sorte == 12:
        d, m = (b[:, k:k + 2].copy().view(np.float16).astype(np.float32) for k in (0, 2))
        s = b[:, 4:16].reshape(n, 3, 4)
        echelle = np.concatenate([s[:, 0] & 63, (s[:, 2] & 15) | ((s[:, 0] >> 2) & 48)], 1) * d
        bas = np.concatenate([s[:, 1] & 63, (s[:, 2] >> 4) | ((s[:, 1] >> 2) & 48)], 1) * m
        q = b[:, 16:].reshape(n, 4, 1, 32)
        q = np.concatenate([q & 15, q >> 4], 2).reshape(n, 8, 32)
        return (q * echelle[:, :, None] - bas[:, :, None]).astype(np.float32).reshape(n, 256)
    d = b[:, 208:210].copy().view(np.float16).astype(np.float32) * b[:, 192:208].view(np.int8)
    l = b[:, :128].reshape(n, 2, 1, 64)
    l = np.concatenate([l & 15, l >> 4], 2).reshape(n, 8, 32)
    h = b[:, 128:192].reshape(n, 2, 1, 32)
    h = np.concatenate([(h >> k) & 3 for k in (0, 2, 4, 6)], 2).reshape(n, 8, 32)
    return (((l | (h << 4)).astype(np.int8) - 32).reshape(n, 16, 16) * d[:, :, None]).astype(np.float32).reshape(n, 256)


class Fichier:
    """Le fichier de son cerveau, lu sur place : la table des matières, puis seulement les lignes demandées."""
    NOMBRES = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}

    def __init__(self, chemin):
        with open(chemin, "rb") as f:
            self.m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        if self.m[:4] != b"GGUF":
            raise ValueError("ce fichier n'est pas un cerveau")
        self.p = 8
        tenseurs, cles = self._nombre("Q"), self._nombre("Q")
        self.notes = {self._chaine().decode(): self._valeur(self._nombre("I")) for _ in range(cles)}
        self.tenseurs = {}
        for _ in range(tenseurs):
            nom = self._chaine().decode()
            taille = [self._nombre("Q") for _ in range(self._nombre("I"))]
            self.tenseurs[nom] = (taille, self._nombre("I"), self._nombre("Q"))
        pas = self.notes.get("general.alignment", 32)
        self.debut = (self.p + pas - 1) // pas * pas

    def _nombre(self, code):
        v, = struct.unpack_from("<" + code, self.m, self.p)
        self.p += struct.calcsize("<" + code)
        return v

    def _chaine(self):
        n = self._nombre("Q")
        self.p += n
        return self.m[self.p - n:self.p]

    def _valeur(self, sorte):
        if sorte == 8:
            return self._chaine()
        if sorte != 9:
            return self._nombre(self.NOMBRES[sorte])
        dedans, n = self._nombre("I"), self._nombre("Q")
        if dedans != 8:
            self.p += n * struct.calcsize("<" + self.NOMBRES[dedans])
            return None  # des tableaux de nombres dont on n'a pas besoin
        return [self._chaine() for _ in range(n)]

    def lignes(self, nom, rangs=None):
        (large, *_), sorte, ecart = self.tenseurs[nom]
        if sorte == 0:
            return np.frombuffer(self.m, np.float32, large, self.debut + ecart).copy()
        pas = large // 256 * {12: 144, 14: 210}[sorte]
        return clair(np.concatenate([np.frombuffer(self.m, np.uint8, pas, self.debut + ecart + int(r) * pas) for r in rangs]), sorte).reshape(len(rangs), large)


class Reseau:
    """Ses neurones, leurs liens, et ce qu'un mot y réveille."""

    def __init__(self):
        with open(DONNEES, "rb") as f, np.load(io.BytesIO(base64.b64decode(f.read()))) as d:
            self.d = {k: d[k] for k in d.files}
        self.pos, self.normale, self.mots = self.d["pos"], self.d["normale"], self.d["mots"]
        self.etage = np.repeat(np.arange(ETAGES), PAR_ETAGE)
        self.de, self.vers = self.d["liens"].T.astype(np.intp)
        self.poids = np.clip(self.d["force"] / np.quantile(self.d["force"], .9), .3, 1).astype(np.float32)
        self.touche, self.tete, self.modele = self.d["touche"], None, None

    def brancher(self, modele):
        """Ouvre le cerveau qui répond, et garde ce que chaque neurone écoute et ce vers quoi il pousse."""
        f = Fichier(ou(modele))
        rangs = self.d["rang"].reshape(ETAGES, PAR_ETAGE)
        ecoute = [np.concatenate([f.lignes(f"blk.{c}.ffn_{q}.weight", rangs[c]) * f.lignes(f"blk.{c}.post_attention_norm.weight") for c in range(ETAGES)]) for q in ("gate", "up")]
        pousse = self.d["pousse"].astype(np.float32)
        if modele == NORMAL:
            pousse[self.touche] = self.d["pousse_normal"]
        pousse /= np.linalg.norm(pousse, axis=1, keepdims=True)
        rang = {mot: k for k, mot in enumerate(f.notes.pop("tokenizer.ggml.tokens"))}
        self.tete, self.modele = (f, rang, *ecoute, pousse, f.lignes("output_norm.weight")), modele

    def rang(self, morceau):
        return self.tete[1].get("".join(OCTETS[o] for o in morceau.encode()).encode())

    def decouper(self, phrase):
        """Les morceaux d'une question, comme il les lit, à peu près : le plus long qui existe, puis la suite."""
        for mot in phrase.split():
            reste = " " + mot
            while reste:
                k = next((k for k in range(len(reste), 0, -1) if self.rang(reste[:k]) is not None), 1)
                yield reste[:k]
                reste = reste[k:]

    def reveil(self, lot):
        """Pour chaque neurone, de 0 à 1 : dans les premiers étages, ce que le mot lu réveille ; dans les derniers, ce qui pousse vers les mots qu'il envisage, chacun selon sa chance."""
        f, _, porte, monte, pousse, sortie = self.tete
        part, vu = self.etage / (ETAGES - 1), np.zeros(len(self.pos), np.float32)
        lus = [r for lu, _ in lot if lu and (r := self.rang(lu)) is not None]
        if lus:
            x = f.lignes("token_embd.weight", lus)
            x /= np.sqrt((x ** 2).mean(1, keepdims=True) + 1e-6)
            g = porte @ x.T
            z = (np.abs(monte @ x.T * g / (1 + np.exp(-np.clip(g, -30, 30)))) - self.d["entre"][0][:, None]) / self.d["entre"][1][:, None]
            vu = z.max(1) * np.sqrt(1 - part)
        for _, choix in lot:
            c = [(r, chance) for mot, chance in choix if chance and (r := self.rang(mot)) is not None]
            if c:
                but = ((f.lignes("output.weight", [r for r, _ in c]) * sortie - self.d["centre"]) * np.array([[chance] for _, chance in c], np.float32)).sum(0)
                vu = np.maximum(vu, (pousse @ (but / (np.linalg.norm(but) + 1e-9)) - self.d["sort"][0]) / self.d["sort"][1] * np.sqrt(part))
        return np.clip((vu - 1.3) / 3, 0, 1).astype(np.float32)

    def onde(self, e):
        """Ce réveil, avec ce qui passe dans chaque lien, et ceux qui le reçoivent au bout."""
        passe = (e[self.de] * self.poids) ** .7
        recu = np.zeros_like(e)
        np.maximum.at(recu, self.vers, passe * .5)
        return np.maximum(e, recu), passe.astype(np.float32)

    def depuis(self, k):
        """Ce qu'un neurone réveille à son tour, de lien en lien."""
        e = np.zeros(len(self.pos), np.float32)
        e[k] = 1
        for c in range(self.etage[k], ETAGES - 1):
            la = self.etage[self.de] == c
            np.maximum.at(e, self.vers[la], e[self.de[la]] * (.62 + .36 * self.poids[la]))
        return np.where(e > .04, e, 0)


class Scene:
    """L'image, calculée point par point : des fibres et des neurones de lumière, qui s'ajoutent et débordent comme un néon."""
    FOYER, LUMIERE = 3.6, 2.4

    def __init__(self, r, large, haut):
        self.r, self.L, self.H, self.unite = r, large, haut, haut * .525
        a, b = r.pos[r.de], r.pos[r.vers]
        self.loin = np.linalg.norm(b - a, axis=1)
        n = r.normale[r.de] + r.normale[r.vers]
        self.pli = ((a + b) / 2 + n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-6) * self.loin[:, None] * .36).astype(np.float32)  # une fibre monte au-dessus du pli
        traverse = a[:, 2] * b[:, 2] < 0
        self.pli[traverse] = (((a + b) / 2)[traverse] * (1, .8, .2)).astype(np.float32)  # d'un côté à l'autre, elle passe par le milieu
        self.fibres = [self._filer(pas) for pas in (2.0, 1.25)]  # de loin, et de près
        self.fondu = np.clip((r.pos[:, 1] + .84) / .22, 0, 1).astype(np.float32)  # le bas du tronc se perd dans le noir
        self.halo = self._debord(haut), np.ascontiguousarray(self._debord(large).T)
        self.x = self.y = self.face = np.zeros(len(r.pos), np.float32)
        self.lumieres, self.deborde, self.melange = np.zeros((2, haut, large), np.float32), np.zeros((haut, large), np.float32), np.zeros((2, haut, large), np.intp)
        self.places, self.forces = np.zeros(900000, np.intp), np.zeros(900000)  # gardés d'une image à l'autre : les redemander à chaque fois coûte plus cher que le calcul

    def _filer(self, pas):
        """Chaque fibre en petits points : son lien, sa courbe, et l'étage où passe chacun."""
        r, nombre = self.r, np.clip(np.ceil(self.loin * self.unite * 1.15 / pas), 5, 160).astype(int)
        lien = np.repeat(np.arange(len(nombre)), nombre)
        t = ((np.arange(len(lien)) - np.repeat(np.cumsum(nombre) - nombre, nombre) + .5) / nombre[lien]).astype(np.float32)
        ou_ = (r.etage[r.de[lien]] + t * (r.etage[r.vers[lien]] - r.etage[r.de[lien]])).astype(np.float32)
        return lien, (1 - t) ** 2, 2 * t * (1 - t), t ** 2, ou_, pas / 2

    @staticmethod
    def _debord(n):
        """Une lumière réduite au quart, floutée puis agrandie, en une seule multiplication."""
        loin = np.arange(n)[:, None] - (np.arange(n // 4)[None] * 4 + 1.5)
        flou = sum(part * np.exp(-(loin / s) ** 2 / 2) / s for s, part in ((3.2, .6), (12, .4)))
        flou = flou * 4 / math.sqrt(2 * math.pi)
        return np.ascontiguousarray(np.where(flou > 1e-5, flou, 0), np.float32)  # presque nul, un nombre ralentit le processeur dix fois

    def palette(self, sombre):
        """La couleur de chaque mélange des deux lumières. Très fort, tout devient blanc."""
        v = (np.arange(256, dtype=np.float32) / 255 * self.LUMIERE) ** 2
        froide, vive = np.array(((60, 240, 255), (255, 36, 130)) if sombre else ((105, 150, 255), (205, 140, 255)), np.float32) / 255
        c = 1 - np.exp(-1.9 * (v[:, None, None] * froide + v[None, :, None] * vive))
        blanc = np.clip((v[:, None] + v[None] - .9) * .34, 0, 1)[:, :, None]
        c = np.round((c + (1 - c) * blanc) * 255).astype(np.uint32)
        return (0xFF000000 | c[:, :, 0] << 16 | c[:, :, 1] << 8 | c[:, :, 2]).astype(np.uint32).ravel()

    def _taches(self, qui, grain, rayon, force):
        """Des points ronds, posés entre les pixels : ils glissent sans trembler."""
        pas = np.arange(-rayon, rayon + 1)
        i, j = (np.round(v[qui]).astype(np.intp)[:, None] + pas for v in (self.x, self.y))
        g = -.5 / grain[:, None] ** 2
        ex, ey = np.exp((i - self.x[qui][:, None]) ** 2 * g) * ((i >= 0) & (i < self.L)), np.exp((j - self.y[qui][:, None]) ** 2 * g) * ((j >= 0) & (j < self.H))
        places = (np.clip(j, 0, self.H - 1)[:, :, None] * self.L + np.clip(i, 0, self.L - 1)[:, None, :]).ravel()
        return places, ((ey * force[:, None])[:, :, None] * ex[:, None, :]).ravel()

    def peindre(self, lacet, tangage, zoom, t, vagues, sombre, pousse=99.0, vise=None, attention=0.0):
        r, cl, sl, ct, st = self.r, math.cos(lacet), math.sin(lacet), math.cos(tangage), math.sin(tangage)
        tour = np.array([[cl, 0, sl], [sl * st, ct, -cl * st], [-sl * ct, st, cl * ct]], np.float32).T

        def ecran(p):
            v = p @ tour
            k = self.FOYER / (self.FOYER - v[:, 2]) * self.unite * zoom
            return self.L / 2 + k * v[:, 0], self.H * .44 - k * v[:, 1]
        self.x, self.y = ecran(r.pos)
        mx, my = ecran(self.pli)
        self.face = np.clip(.5 + .5 * (r.normale @ tour[:, 2]), 0, 1)
        ne = np.clip(pousse - r.etage, 0, 1) * self.fondu  # à l'ouverture, il pousse étage par étage
        fond = (.05 + .95 * self.face ** 2) * ne
        eveil = np.exp(-np.maximum(pousse - r.etage, 0) / 3) * ne * .7
        for nee, depart, vitesse, e, _ in vagues:
            u = t - nee - (r.etage - depart) / vitesse
            eveil = eveil + np.where(u > 0, e * np.exp(-np.maximum(u, 0) / .24) * np.minimum(1, np.maximum(u, 0) / .03), 0)
        eveil = (1 - np.exp(-1.4 * eveil)).astype(np.float32)
        vif = (r.touche if sombre else np.zeros(len(r.pos))).astype(np.float32)
        # les fibres : celles de derrière ne se voient pas, on ne les calcule pas
        cote = (fond[r.de] + fond[r.vers]) / 2
        calme = .30 * cote * (.35 + .65 * r.poids) * (1 - .65 * attention)
        if vise is not None:
            calme = calme + np.where((r.de == vise) | (r.vers == vise), 1.1 * attention, 0)
        lien, a, b, c, etage, maille = self.fibres[zoom > 1.25]
        signal = np.zeros(len(r.de), np.float32)
        for nee, depart, vitesse, _, f in vagues:
            front = depart + (t - nee) * vitesse
            signal = np.maximum(signal, f * ((r.etage[r.de] < front + .3) & (r.etage[r.vers] > front - 2.2)))
        vus = (calme > .065) | (signal * (.25 + cote) > .04)  # les liens faibles n'apparaissent que quand un signal y passe
        ici = np.flatnonzero(vus[lien])
        lien = lien[ici]
        force, passe = calme[lien], np.zeros(len(lien), np.float32)
        if signal.any():
            s, chaud = etage[ici], signal[lien] > 0
            s, tire = s[chaud], lien[chaud]
            somme = np.zeros(len(s), np.float32)
            for nee, depart, vitesse, _, f in vagues:
                g = depart + (t - nee) * vitesse - s
                pres = np.flatnonzero((g > -.3) & (g < 2.2))
                g = g[pres]
                somme[pres] += f[tire[pres]] * np.exp(np.where(g > 0, -g / .7, -(g / .12) ** 2))
            passe[chaud] = somme * (.20 + .80 * cote[tire]) * 7
        de, vers, a, b, c = r.de[lien], r.vers[lien], a[ici], b[ici], c[ici]
        x, y = a * self.x[de] + b * mx[lien] + c * self.x[vers], a * self.y[de] + b * my[lien] + c * self.y[vers]
        dedans = (x >= 0) & (x < self.L - 1) & (y >= 0) & (y < self.H - 1)
        if sombre:  # chaque fibre a la couleur du neurone qui parle
            rose, force = vif[de] > 0, force + passe
            lots = ((np.flatnonzero(dedans & ~rose), force), (np.flatnonzero(dedans & rose), force))
        else:  # le calme d'une couleur, le signal d'une autre
            lots = ((np.flatnonzero(dedans), force), (np.flatnonzero(dedans & (passe > .02)), passe))
        semis = []  # pour chacune des deux couleurs : où, et combien
        for ceux, f in lots:
            px, py, f = x[ceux], y[ceux], f[ceux] * maille
            i, j = px.astype(np.intp), py.astype(np.intp)
            fx, fy, o = px - i, py - j, j * self.L + i
            haut, bas = f * (1 - fy), f * fy
            semis.append([([o, o + 1, o + self.L, o + self.L + 1], [haut * (1 - fx), haut * fx, bas * (1 - fx), bas * fx])])
        # les neurones
        corps = .95 * fond * (1 - .5 * attention)
        feu = 3.2 * eveil * (.22 + .78 * fond)
        if vise is not None:
            feu[vise] += 3 * attention
        for k in (0, 1):
            tous = np.flatnonzero((corps > .03) & (vif == k))
            allumes = np.flatnonzero((feu > .12) & ((vif if sombre else 1) == k))
            for tache in (self._taches(tous, np.full(len(tous), .95 * zoom ** .5, np.float32), 3 if zoom > 1.25 else 2, corps[tous]), self._taches(allumes, (1.15 + .5 * eveil[allumes]) * zoom ** .5, 4, feu[allumes])):
                semis[k].append(([tache[0]], [tache[1]]))
            lumiere, places, forces = self.lumieres[k], [p for ps, _ in semis[k] for p in ps], [f for _, fs in semis[k] for f in fs]
            n = sum(map(len, places))
            if n > len(self.places):
                self.places, self.forces = np.zeros(2 * n, np.intp), np.zeros(2 * n)
            lumiere[:] = np.bincount(np.concatenate(places, out=self.places[:n]), np.concatenate(forces, out=self.forces[:n]), self.L * self.H).reshape(self.H, self.L)
            petit = lumiere[0::4] + lumiere[1::4] + lumiere[2::4] + lumiere[3::4]
            petit = (petit[:, 0::4] + petit[:, 1::4] + petit[:, 2::4] + petit[:, 3::4]) * np.float32(.9 / 16)
            lumiere += np.matmul(self.halo[0] @ petit, self.halo[1], out=self.deborde)
            np.sqrt(lumiere, out=lumiere)
            lumiere *= 255 / self.LUMIERE
            np.copyto(self.melange[k], np.minimum(lumiere, 255, out=lumiere), casting="unsafe")
        self.melange[0] <<= 8
        self.melange[0] |= self.melange[1]
        return self.melange[0]


class Cerveau(QWidget):
    """La page. On le fait tourner, on s'en approche, on touche un neurone et il parle aux autres ; et quand il réfléchit, chaque mot le traverse pour de vrai."""
    LARGE, HAUT = 608, 408
    VITESSE = 34.0  # étages par seconde : un mot traverse en une seconde

    def __init__(self, sombre, actualiser, bruit, anime=True):
        super().__init__()
        self.setFixedSize(self.LARGE, self.HAUT)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)  # il couvre tout : la carte n'a pas à se repeindre dessous à chaque image
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("Son cerveau, en direct")
        self.sombre, self.actualiser, self.bruit, self.anime = sombre, actualiser, bruit, anime
        self.reseau = Reseau()
        self.e = min(1.25, self.devicePixelRatioF())
        self.scene = Scene(self.reseau, int(self.LARGE * self.e) // 4 * 4, int(self.HAUT * self.e) // 4 * 4)
        self.palettes = {s: self.scene.palette(s) for s in (False, True)}
        self.tampon = np.full((self.scene.H, self.scene.L), 0xFF000000, np.uint32)
        self.nom, self.etat, self.attendu, self.question, self.precedent = "", "au repos", None, None, None
        self.file, self.vagues, self.derniere = [], [], 0.0  # file : les mots arrivés ; vagues : (partie quand, de quel étage, à quelle vitesse, réveil, passage)
        self.lacet, self.tangage, self.elan, self.phase, self.calme = .5, .14, [0.0, 0.0], 0.0, 1.0
        self.zoom = self.but = 1.0
        self.souris = self.tire = self.vise = None
        self.bouge, self.attention, self.montre, self.aide = False, 0.0, None, 1.0
        self.nee, self.avant, self.touche_a, self.eveille = None, time.monotonic(), False, time.monotonic()
        self.horloge = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer, timeout=self._battre)  # chaque image demande la suivante : pas de pas sauté quand l'une est longue

    def showEvent(self, _):
        if self.nee is None:
            self.nee = time.monotonic() + .35
            QTimer.singleShot(900, lambda: self._ouvrir(REBELLE if self.sombre() else NORMAL))  # après l'ouverture de la carte, pour qu'elle reste fluide
        self._reveiller()

    def _reveiller(self):
        self.eveille = time.monotonic()
        if not self.horloge.isActive():
            self.horloge.start(0)

    def hideEvent(self, _):
        self.horloge.stop()

    def _ouvrir(self, modele):
        if self.attendu != modele:
            self.attendu = modele
            threading.Thread(target=self._brancher, args=(modele,), daemon=True).start()

    def _brancher(self, modele):
        try:
            self.reseau.brancher(modele)
        except Exception as e:  # Ollama fermé, cerveau effacé : la page reste, et elle le dit
            self.attendu, self.etat = None, "je n'arrive pas à ouvrir ce cerveau"
            print("Son cerveau :", type(e).__name__, e, file=sys.stderr)

    def recevoir(self, m):
        """Ce que fait son cerveau en ce moment même, tel que le moteur le dit."""
        self._reveiller()
        if m["quoi"] == "debut":
            self.nom, self.file, self.precedent = NOMS.get(m["modele"], m["modele"]), [], None
            if m["modele"] in NOMS:
                self.etat, self.question = "il lit", m["question"]
                self._ouvrir(m["modele"])
            else:
                self.etat, self.attendu = "répond, mais ce cerveau-là, je ne sais pas l'ouvrir", None
        elif m["quoi"] == "mots" and self.attendu:
            self.etat = "il écrit"
            for mot, _, choix in m["mots"]:
                self.file.append((self.precedent, choix))
                self.precedent = mot
        elif m["quoi"] == "coupe":
            self.file, self.question, self.etat = [], None, "au repos"
        elif m["quoi"] == "fin":
            self.etat = "il a fini"

    def exciter(self, k):
        """On touche un neurone : il parle à ceux qui l'écoutent, et ainsi de suite."""
        e = self.reseau.depuis(k)
        self.vagues.append((time.monotonic(), float(self.reseau.etage[k]), 12.0, e, self.reseau.onde(e)[1]))
        self.bruit("appui")

    def _battre(self):
        t = time.monotonic()
        dt, self.avant = min(.05, t - self.avant), t
        if self.attendu and self.reseau.modele == self.attendu:
            if self.question:
                self.file = [(mot, []) for mot in self.reseau.decouper(self.question)][-20:] + self.file
                self.question = None
            if self.file and t - self.derniere > .10:  # plusieurs mots d'un coup s'il écrit plus vite que ça
                n = 1 + len(self.file) // 6
                lot, self.file, self.derniere = self.file[:n], self.file[n:], t
                self.vagues.append((t, 0.0, self.VITESSE, *self.reseau.onde(self.reseau.reveil(lot))))
        self.vagues = [v for v in self.vagues if t - v[0] < (ETAGES + 1 - v[1]) / v[2] + .9]
        if self.etat == "il a fini" and not self.file and not self.vagues:
            self.etat = "au repos"
        if self.tire is None:
            self.lacet += self.elan[0] * dt
            self.tangage = max(-1.2, min(1.2, self.tangage + self.elan[1] * dt))
            self.elan = [v * .03 ** dt for v in self.elan]
        dort = t - self.eveille > 40  # personne n'y touche et il ne pense à rien : plus rien ne tourne
        self.calme += ((1.0 if self.souris is None and self.anime and not dort else 0.0) - self.calme) * min(1, dt * 3)  # il s'arrête aussi sous la souris, pour qu'on puisse viser
        self.phase += dt * .30 * self.calme
        self.zoom += (self.but - self.zoom) * min(1, dt * 9)
        self.aide += ((0.0 if self.touche_a else 1.0) - self.aide) * min(1, dt * 2)
        self._viser()
        self.attention += ((1.0 if self.vise is not None else 0.0) - self.attention) * min(1, dt * 11)
        if self.vise is not None:
            self.montre = self.vise
        ne = (t - self.nee) * 30 if self.nee else 99.0
        melange = self.scene.peindre(self.lacet + .42 * math.sin(self.phase), self.tangage, self.zoom, t, self.vagues, self.sombre(), min(99.0, max(0.0, ne)), self.montre if self.attention > .02 else None, self.attention)
        np.take(self.palettes[self.sombre()], melange, out=self.tampon, mode="clip")
        vivant = self.vagues or self.file or self.tire is not None or ne < 60 or abs(self.but - self.zoom) > .002 or abs(self.elan[0]) + abs(self.elan[1]) > .02 or .02 < self.attention < .98
        self.update()
        self.actualiser()
        if vivant or not dort or self.calme > .01:
            self.horloge.start(max(1, round((16 if vivant or self.souris is not None else 33) - 1000 * (time.monotonic() - t))))

    def _viser(self):
        """Le neurone sous la souris, parmi ceux de devant."""
        self.vise = None
        if self.souris is not None and not self.bouge:
            loin = np.hypot(self.scene.x / self.e - self.souris.x(), self.scene.y / self.e - self.souris.y()) + 99 * (self.scene.face < .55)
            k = int(loin.argmin())
            if loin[k] < 13:
                self.vise = k
        self.setCursor(Qt.CursorShape.ClosedHandCursor if self.bouge else Qt.CursorShape.PointingHandCursor if self.vise is not None else Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.tire, self.bouge, self.elan, self.instant = e.position(), False, [0.0, 0.0], time.monotonic()
        e.accept()  # la carte se déplace par le haut ; ici, on tient le cerveau

    def mouseMoveEvent(self, e):
        self.souris = e.position()
        self._reveiller()
        if self.tire is not None:
            d = e.position() - self.tire
            if self.bouge or d.manhattanLength() > 4:
                t = time.monotonic()
                tourne, penche = d.x() * .0075 / self.zoom, d.y() * .006 / self.zoom
                self.lacet, self.tangage = self.lacet + tourne, max(-1.2, min(1.2, self.tangage + penche))
                self.elan = [.6 * v + .4 * n / max(.008, t - self.instant) for v, n in zip(self.elan, (tourne, penche))]
                self.tire, self.bouge, self.instant, self.touche_a = e.position(), True, t, True
        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.tire is not None:
            if not self.bouge and self.vise is not None:
                self.touche_a = True
                self.exciter(self.vise)
            elif time.monotonic() - self.instant > .08:
                self.elan = [0.0, 0.0]  # il était tenu immobile : il ne repart pas
            self.tire, self.bouge = None, False
        e.accept()

    def wheelEvent(self, e):
        self._reveiller()
        self.but, self.touche_a = max(.8, min(2.0, self.but * 1.0013 ** e.angleDelta().y())), True
        e.accept()

    def leaveEvent(self, _):
        self.souris = None

    def etiquette(self, k):
        """Ce qu'on sait de ce neurone, lu dans son fichier."""
        r = self.reseau
        lignes = [f"Étage {r.etage[k] + 1} sur {ETAGES}"]
        if r.mots[k]:
            lignes.append(("réagit à : " if r.etage[k] < 16 else "pousse vers : ") + str(r.mots[k]))
        if self.sombre() and r.touche[k]:
            lignes.append(f"changé de {min(100, round(100 * float(r.d['ecart'][k])))} % par Rebelle")
        return lignes

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(self.rect()), QImage(self.tampon.data, self.scene.L, self.scene.H, self.scene.L * 4, QImage.Format.Format_RGB32))
        sombre, gris = self.sombre(), QColor(150, 150, 160)
        vif, rose = QColor("#46f5ff" if sombre else "#a9c0ff"), QColor("#ff2a82")
        police = QFont(self.font())
        police.setPixelSize(12)
        p.setFont(police)
        m, bas = QFontMetricsF(police), self.HAUT - 18
        actif = self.etat in ("il lit", "il écrit")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(vif if actif else gris)
        bat = .5 + .5 * math.sin(time.monotonic() * 7) if actif else 0.0
        p.drawEllipse(QPointF(6, bas + 8), 3.2 + bat, 3.2 + bat)
        p.setPen(gris)
        p.drawText(QRectF(17, bas, self.LARGE - 20, 16), Qt.AlignmentFlag.AlignVCenter, " · ".join(filter(None, (self.nom, self.etat))))
        if sombre:
            mot = "changé par Rebelle"
            x = self.LARGE - m.horizontalAdvance(mot) - 4
            p.drawText(QRectF(x, bas, 200, 16), Qt.AlignmentFlag.AlignVCenter, mot)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rose)
            p.drawEllipse(QPointF(x - 10, bas + 8), 3.2, 3.2)
        if self.aide > .02 and len(self.etat) < 12:
            gris.setAlphaF(self.aide)
            p.setPen(gris)
            p.drawText(QRectF(0, bas, self.LARGE, 16), Qt.AlignmentFlag.AlignCenter, "Fais-le tourner, et touche un neurone")
        if self.montre is not None and self.attention > .02:
            k = self.montre
            x, y, lignes = self.scene.x[k] / self.e, self.scene.y[k] / self.e, self.etiquette(k)
            large, haut = max(map(m.horizontalAdvance, lignes)) + 22, 17 * len(lignes) + 12
            gauche = x + 16 if x + 20 + large < self.LARGE else x - 16 - large
            boite = QRectF(max(2, min(self.LARGE - large - 2, gauche)), max(2, min(self.HAUT - haut - 24, y - haut / 2)), large, haut)
            p.setOpacity(self.attention)
            p.setPen(QPen(rose if sombre and self.reseau.touche[k] else vif, 1.2))
            p.setBrush(QColor(0, 0, 0, 225))
            p.drawRoundedRect(boite, 11, 11)
            for rang, ligne in enumerate(lignes):
                p.setPen(QColor("white") if rang == 0 else QColor(205, 205, 212))
                p.drawText(QRectF(boite.x() + 11, boite.y() + 6 + 17 * rang, large, 17), Qt.AlignmentFlag.AlignVCenter, ligne)
        p.end()
