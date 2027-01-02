"""La petite musique de Loupiot : elle naît de sa voix. Chaque accent de la phrase allume une note de ses bruits (ré, mi, fa dièse, la, si), à la hauteur où monte ou descend la voix.
Donc chaque phrase a sa mélodie à elle : une question finit en l'air, une bonne nouvelle grimpe, un bonsoir redescend. Elle passe derrière, s'efface quand la voix parle, et se tait dans les moments graves.
Tout est calculé à la cadence de sa voix, en moins d'un dixième du temps qu'il faut pour la dire."""
from functools import lru_cache

import numpy as np

import bruits

R, PAS = 24000, 240  # sa voix, et cent mesures par seconde
TOUR = 2 * np.pi
GAMME = np.sort(np.outer((.25, .5, 1, 2, 4), (bruits.RE5, bruits.MI5, bruits.FA5, bruits.LA5, bruits.SI5)).ravel())
GAMME = GAMME[GAMME < 1500]  # plus haut, même doucement, ça pique
# fin : la note d'arrivée. ecart : le temps entre deux notes. pente : de combien de notes la mélodie monte ou descend. notes, chant, fond : leur force sous la voix, en décibels.
HUMEURS = {
    "calme": dict(fin="ré", saut=-1, ecart=.34, longueur=1.0, pente=0, notes=-21, chant=-32, fond=-30, accord=(.25, .375, .5)),
    "sourire": dict(fin="ré", saut=-1, ecart=.30, longueur=1.0, pente=1, notes=-18, chant=-26, fond=-27, accord=(.25, .375, .5)),
    "joie": dict(fin="la", saut=1, ecart=.21, longueur=.75, pente=5, notes=-15, chant=-20, fond=-24, accord=(.25, .375, .63)),
    "taquin": dict(fin="mi", saut=1, ecart=.30, longueur=.9, pente=3, notes=-18, chant=-25, fond=-28, accord=(.21, .28, .42)),
    "souci": dict(fin="ré", saut=-1, ecart=.34, longueur=1.0, pente=0, notes=-25, chant=-34, fond=-28, accord=(.25, .375, .5)),
    "tendre": dict(fin="ré", saut=-1, ecart=.46, longueur=1.5, pente=-4, notes=-19, chant=-24, fond=-25, accord=(.21, .25, .315)),
}  # « serieux » n'y est pas : silence
# En mode rebelle, les mêmes phrases donnent les mêmes accents, mais sur d'autres instruments : des cordes de synthé graves, un coup sourd, et tout rentre sur un si, dans le noir.
SOMBRES = {
    "calme": dict(fin="si", notes=-19, fond=-25), "sourire": dict(fin="ré", notes=-18, fond=-25), "joie": dict(fin="fa", notes=-17, fond=-24, pente=4),
    "taquin": dict(fin="fa", notes=-18, fond=-25), "souci": dict(fin="si", notes=-22, fond=-25), "tendre": dict(fin="si", notes=-20, fond=-24),
}
ACCORD_SOMBRE = (bruits.SI4 / 4, bruits.FA5 / 4, bruits.LA4 / 2, bruits.RE4)  # si mineur : si, fa dièse, la, ré
ARRIVEES = {"ré": bruits.RE5, "mi": bruits.MI5, "la": bruits.LA5, "si": bruits.SI5, "fa": bruits.FA5}
CODA = {"joie": ((.13, 1, .7), (.26, 3, .6)), "taquin": ((.17, 2, .6),), "tendre": ((.42, -3, .6),)}  # après la dernière note : (retard, écart en notes, force)
RECUL = 4.0  # ce que la musique perd encore, en décibels, pendant que la voix parle


def lisse(v, n):
    n |= 1
    if len(v) < 2:
        return v
    h = np.hanning(n + 2)[1:-1]
    return np.convolve(np.pad(v, n // 2, "edge"), h / h.sum(), "valid")[:len(v)]


def mesurer(voix):
    """Cent fois par seconde : la hauteur (log2), sa netteté de 0 à 1, et la force. Entre plusieurs hauteurs possibles, celle qui prolonge la précédente."""
    N, bas, haut = 1200, R // 600, R // 65
    fenetre = np.hanning(N)
    propre = np.fft.irfft(np.abs(np.fft.rfft(fenetre, 2 * N)) ** 2)[:haut + 1]
    images = np.lib.stride_tricks.sliding_window_view(np.pad(voix, (N // 2, N)), N)[:len(voix):PAS] * fenetre
    force = np.sqrt((images ** 2).mean(1))
    a = np.fft.irfft(np.abs(np.fft.rfft(images, 2 * N)) ** 2)[:, :haut + 1]
    a = a / (a[:, :1] + 1e-12) / (propre / propre[0])
    zone = a[:, bas:haut]
    sommet = (zone > a[:, bas - 1:haut - 1]) & (zone >= a[:, bas + 1:haut + 1])
    rangs = np.argsort(-np.where(sommet, zone, -1), axis=1)[:, :5]
    nettete = np.take_along_axis(np.where(sommet, zone, 0), rangs, 1)
    hauteur = np.log2(R / (rangs + bas))
    note = nettete + .03 * (hauteur - np.log2(65))
    cout, retour = -note[0], np.zeros((len(note), 5), int)
    for k in range(1, len(note)):
        m = cout[:, None] + 4 * np.minimum(np.abs(hauteur[k - 1][:, None] - hauteur[k]), .5)
        retour[k] = m.argmin(0)
        cout = m[retour[k], np.arange(5)] - note[k]
    chemin = [int(cout.argmin())]
    for k in range(len(note) - 1, 0, -1):
        chemin.append(int(retour[k][chemin[-1]]))
    ici = np.arange(len(note)), np.array(chemin[::-1])
    return hauteur[ici], np.clip(nettete[ici], 0, 1), force


def accents(hauteur, nettete, force, ecart):
    """Les syllabes qui portent la phrase, pas trop serrées : (seconde, fréquence, force)."""
    e, voisee = lisse(force, 9), (nettete > .55) & (force > force.max() * .06)
    fort, pris = np.percentile(e, 95) or 1, []
    sommets = [k for k in range(3, len(e) - 3) if e[k] == e[max(0, k - 6):k + 7].max() and e[k] > .22 * fort and voisee[k - 3:k + 4].any()]
    for k in sorted(sommets, key=lambda k: -e[k]):
        if all(abs(k - autre) >= ecart * 100 for autre in pris):
            pris.append(k)
    return [(k / 100, 2 ** np.median(hauteur[max(0, k - 4):k + 5][voisee[max(0, k - 4):k + 5]]), e[k] / fort) for k in sorted(pris)]


def partition(accents_, duree, humeur, derniere=True, sombre=False):
    """Les notes de cette phrase : (seconde, rang dans la gamme, force). Seule la dernière phrase conclut."""
    h = HUMEURS[humeur] | (SOMBRES[humeur] if sombre else {})
    if not accents_:
        return []
    centre, notes = np.median([f for _, f, _ in accents_]), []
    for i, (t, f, force) in enumerate(accents_):
        d = int(np.abs(np.log2(GAMME / (centre * (1.5 if sombre else 3) * (f / centre) ** 1.15))).argmin()) + round(h["pente"] * (i / max(1, len(accents_) - 1) - .5))
        if notes:
            avant = notes[-1][1]
            if d == avant and i % 2:
                d += 1 if f >= accents_[i - 1][1] else -1  # deux fois la même note : la seconde fait un pas
            d = int(np.clip(d, avant - 3, avant + 3))
        notes.append([t + .015, d, .55 + .45 * min(1, force)])
    if derniere:
        octaves = np.abs((np.log2(GAMME / ARRIVEES[h["fin"]]) + .5) % 1 - .5) < .01
        arrivee = min(np.flatnonzero(octaves), key=lambda k: abs(k - notes[-1][1] - h["saut"]))
        notes[-1][2] *= .8
        t = max(notes[-1][0] + .19, duree - .10)
        notes += [[t, arrivee, .95], *([t + retard, arrivee + pas, force] for retard, pas, force in CODA.get(humeur, ()))]
    return [(t, int(np.clip(d, 0, len(GAMME) - 1)), force) for t, d, force in notes]


@lru_cache(128)
def lame(rang, longueur):
    """Une lame de boîte à musique dans du feutre : l'attaque est ronde, l'aigu s'éteint vite, le grave reste."""
    f = GAMME[rang]
    t = np.arange(int((.5 + 1.5 * longueur) * R)) / R
    chute = .42 * longueur * (880 / f) ** .4
    y = sum(p * np.sin(TOUR * f * q * t + d) * np.exp(-t / (chute * k)) for q, p, k, d in ((1, 1, 1, 0), (2, .20, .5, .4), (3.01, .05, .22, 1.1), (.5, .16, .8, .2)))
    return y * (.5 - .5 * np.cos(np.pi * np.clip(t / .020, 0, 1))) * np.clip((t[-1] - t) / .08, 0, 1) * (880 / f) ** .25


@lru_cache(64)
def corde(rang, longueur):
    """Une corde de synthé, grave et ronde : son éclat se referme en un quart de seconde, puis il ne reste que le corps. Deux copies à peine désaccordées, une par oreille."""
    f, t = GAMME[rang], np.arange(int((.7 + 1.6 * longueur) * R)) / R
    y = sum(np.sin(TOUR * f * q * t[:, None] * 2 ** (np.array((-5, 5)) / 1200) + q * q * .7) / q * np.exp(-t * (1.5 / longueur + .0075 * f * (q - 1)))[:, None] for q in range(1, max(2, int(2600 / f)) + 1))
    return y * (np.sin(np.pi / 2 * np.clip(t / .014, 0, 1)) * np.clip((t[-1] - t) / .1, 0, 1))[:, None] * min(1.4, (330 / f) ** .3)


@lru_cache(1)
def sourd():
    """Le coup sourd qui ouvre et ferme une phrase : un cœur de machine, très bas, sans claquement."""
    t = np.arange(int(.6 * R)) / R
    return np.sin(TOUR * np.cumsum(bruits.SI4 / 8 * (1 + .9 * np.exp(-t / .03))) / R) * np.exp(-t / .16) * np.sin(np.pi / 2 * np.clip(t / .008, 0, 1)) * np.clip((.6 - t) / .1, 0, 1)


def _fredon(notes, force, n):
    """Il fredonne sa phrase : une seule ligne liée, qui glisse d'une note à l'autre, et dont le souffle suit celui de la voix."""
    if len(notes) < 2:
        return np.zeros(n)
    m = n // PAS + 2
    t, debut = np.arange(m) / 100, np.array([x[0] for x in notes])
    g = np.array([GAMME[x[1]] for x in notes])
    g = np.where(g > 800, g / 2, g)
    k = np.clip(np.searchsorted(debut, t, "right") - 1, 0, len(notes) - 1)
    f = np.exp(lisse(np.log(g[k]), 9)) * 2 ** (9 / 1200 * np.sin(TOUR * 4.8 * t) * np.clip((t - debut[k] - .15) / .25, 0, 1))
    souffle, z = np.zeros(m), 0.0
    e = np.clip(lisse(force, 11) / (np.percentile(force, 90) or 1), 0, 1.1)
    for i in range(m):
        z = souffle[i] = max(e[i] if i < len(e) else 0, z * np.exp(-.01 / .26))
    fin = np.arange(n) / PAS
    phase = TOUR * np.cumsum(np.interp(fin, np.arange(m), f)) / R
    return (np.sin(phase) + .22 * np.sin(2 * phase + .3) + .05 * np.sin(3 * phase)) * np.interp(fin, np.arange(m), lisse(souffle, 11)) * np.clip((n - np.arange(n)) / (.3 * R), 0, 1)


def _nappe(humeur, voix, n, sombre=False):
    """Un accord très bas, qui se lève avec la phrase et s'éteint après elle : la lumière de la pièce. Sombre, c'est un si mineur de vieux synthé, dont l'éclat respire."""
    t, d, st = np.arange(n) / R, voix / R, np.zeros((n, 2))
    for j, f in enumerate(ACCORD_SOMBRE if sombre else [bruits.RE6 * part for part in HUMEURS[humeur]["accord"]]):
        lent = np.arange(0, n + PAS, PAS) / R
        for cote, ecart in ((0, -7), (1, 7)) if sombre else ((0, -3), (1, 3)):
            onde = np.sin(TOUR * f * 2 ** (ecart / 1200) * t + j) + .18 * np.sin(TOUR * 2 * f * 2 ** (-ecart / 1200) * t)
            if sombre:
                eclat = np.interp(t, lent, .55 + .45 * np.sin(TOUR * .31 * lent + j + cote))
                onde = onde + sum(np.sin(TOUR * q * f * 2 ** (ecart * (-1) ** q / 1200) * t + q) / q ** 1.4 * eclat ** (q - 2) for q in range(3, 6))
            st[:, cote] += onde / (1 + .5 * j) * np.interp(t, lent, 1 + .12 * np.sin(TOUR * (.23 + .07 * j) * lent + cote * 2 + j))
    return st * (np.clip(t / .7, 0, 1) ** 1.5 * np.where(t < d, 1, np.exp(-np.maximum(0, t - d) / .6)))[:, None]


@lru_cache(4)
def _piece(taille):
    """La petite pièce de ses bruits, et un voile sur l'aigu, prêts à multiplier."""
    echo = np.fft.rfft(bruits._echo(.5, R), taille, 0)
    k = np.log2(np.maximum(np.fft.rfftfreq(taille, 1 / R), 10))
    voile = 10 ** (np.interp(k, np.log2([20, 90, 160, 2400, 4500, 8000, 12000]), [-40, -6, 0, 0, -9, -26, -45]) / 20)[:, None]
    return echo, voile


def _niveau(x):
    m = x.mean(1)
    blocs = m[:len(m) // 2400 * 2400].reshape(-1, 2400)
    return np.sqrt(np.sort((blocs ** 2).mean(1))[-max(1, len(blocs) // 4):].mean() + 1e-15) if len(blocs) else 1.0


def derriere(voix, humeur="calme", derniere=True, sombre=False):
    """La musique de cette phrase, en stéréo, plus longue que la voix : ses notes finissent de sonner après elle. None s'il vaut mieux se taire."""
    h = HUMEURS.get(humeur)
    if not h or len(voix) < R // 5:
        return None
    h = h | (SOMBRES[humeur] if sombre else {})
    hauteur, nettete, force = mesurer(voix)
    if not force.max():
        return None
    notes = partition(accents(hauteur, nettete, force, h["ecart"] * (1.5 if sombre else 1)), len(voix) / R, humeur, derniere, sombre)
    n = len(voix) + int(2.4 * R)
    parle = lisse(voix ** 2, 961)
    v = np.sqrt((voix[parle > .0144 * parle.max()] ** 2).mean())
    jeu = np.zeros((n, 2))
    for i, (t, d, f) in enumerate(notes):
        a, son = int(t * R), corde(d, h["longueur"]) * f if sombre else lame(d, h["longueur"])[:, None] * f
        son, angle = son[:max(0, n - a)], (.55 * np.sin(i * 2.4) + 1) * np.pi / 4
        jeu[a:a + len(son)] += son * (np.cos(angle), np.sin(angle))
        if sombre and i in (0, len(notes) - 1):
            jeu[a:a + len(sourd())] += 1.1 * sourd()[:max(0, n - a), None]
    chant = 0 * jeu if sombre else np.repeat(_fredon(notes, force, n)[:, None], 2, 1)  # sombre, ce sont les doublures de sa voix qui chantent
    sec = sum(x * (v / _niveau(x) * 10 ** (db / 20)) for x, db in ((jeu, h["notes"]), (chant, h["chant"])) if x.any()) + 0 * jeu
    taille = 1 << (n + R // 2).bit_length()
    echo, voile = _piece(taille)
    F, fond = np.fft.rfft(sec, taille, 0), _nappe(humeur, len(voix), n, sombre)
    loin = np.fft.irfft(F * echo * voile, taille, 0)[:n]
    loin *= .6 * np.abs(sec).max() / (np.abs(loin).max() or 1)
    tout = np.fft.irfft((F + np.fft.rfft(fond * (v / _niveau(fond) * 10 ** (h["fond"] / 20)), taille, 0)) * voile, taille, 0)[:n] + loin
    e = np.zeros(n // PAS + 2)
    e[:len(force)] = np.clip(lisse(force, 9) / (np.percentile(force, 85) or 1), 0, 1)[:len(e)]
    tout *= np.interp(np.arange(n) / PAS, np.arange(len(e)), 10 ** (-RECUL * lisse(e, 15) / 20))[:, None]
    tout[-R // 4:] *= np.linspace(1, 0, R // 4)[:, None] ** 2
    return tout
