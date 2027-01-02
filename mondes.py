"""Les instruments de chaque monde : jeu, film, science-fiction, futur, 8 bits, métal, démon. Les bruits restent les mêmes (bruits.YEUX, bruits.FENETRES) : mêmes notes, mêmes instants que l'animation, mais joués par d'autres instruments.
Tout est calculé ici, rien n'est copié d'un jeu ou d'un film. Untel n'aime ni le saturé ni l'agressif : les aigus sont adoucis, et bruits.finir ramène chaque son à la même force."""
import numpy as np

import bruits as b  # lui aussi nous importe : on ne s'en sert qu'en jouant

MONDES = "8bit", "jeu", "film", "scifi", "futur", "metal", "demon"
TOUR = 2 * np.pi


def _doux(son, coupe, pente=2):
    """Enlève les aigus au-dessus de `coupe`, sans bord net."""
    f = np.fft.rfftfreq(len(son), 1 / b.CADENCE)
    return np.fft.irfft(np.fft.rfft(son) / np.sqrt(1 + (f / coupe) ** (2 * pente)), len(son))


def _phase(f, t):
    return TOUR * np.cumsum(np.broadcast_to(f, t.shape)) / b.CADENCE


def _carre(f, t, large=.5, rangs=9):
    """Une onde de vieille puce sonore, sans les aigus qui grésillent. `large` : la part du temps où elle est haute."""
    p = _phase(f, t)
    return sum(np.sin(n * np.pi * large) / n * np.cos(n * p - n * np.pi * large) for n in range(1, rangs + 1)) * 1.1


def _scie(f, t, rangs=12):
    p = _phase(f, t)
    return sum(np.sin(n * p) / n for n in range(1, rangs + 1)) * .7


def _paliers(enveloppe, n=10):
    return np.round(enveloppe * n) / n


def _demi_tons(f):
    return 440 * 2 ** (np.round(12 * np.log2(f / 440)) / 12)


def _glisse(points, t, souple=.03):
    """La hauteur, qui passe d'une note à l'autre comme dans bruits.chante."""
    lisse = np.hanning(max(3, int(souple * b.CADENCE)))
    h = np.interp(t, *zip(*((quand, np.log(note)) for quand, note in points)))
    return np.exp(np.convolve(np.pad(h, len(lisse) // 2, "edge"), lisse / lisse.sum(), "same")[len(lisse) // 2:][:len(t)])


def _tenue(t, attaque, chute, duree):
    return b._enveloppe(t, attaque, chute, max(0.0, duree - attaque - 4 * chute))


# --- 8 bits : trois voix, des hauteurs qui avancent par marches

def _8bit_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    f = note * np.array([1, 1.5, 2])[np.minimum(2, (t / .034).astype(int))]
    return _carre(f, t, .25) * _paliers(b._enveloppe(t, .002, chute * .8))


def _8bit_bois(note, chute=.09):
    t = b._temps(chute * 5)
    return _carre(np.where(t < .014, note * 2, note), t, .5, 5) * _paliers(b._enveloppe(t, .002, chute * .7))


def _8bit_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    t = b._temps(duree)
    return _carre(_demi_tons(depart * (arrivee / depart) ** (courbe or b.glissade)(t / duree)), t, .25, 7) * _paliers(b._enveloppe(t, attaque, chute or duree / 3))


def _8bit_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    t = b._temps(duree)
    f = _demi_tons(_glisse(points, t))
    return _carre(f * (1 + .012 * np.sign(np.sin(TOUR * 7 * t)) * (t > .12)), t, .25) * _paliers(_tenue(t, .006, chute, duree))


def _8bit_frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = b._temps(duree)
    pas = max(2, int(b.CADENCE / min(9000, 3 * centre)))
    return _doux(np.repeat(np.random.default_rng(graine).uniform(-1, 1, len(t) // pas + 1), pas)[:len(t)], 5200) * _paliers(b._enveloppe(t, attaque, duree / 4))


# --- Jeu : une console de salon, des pièces et des sauts

def _fm(f, t, rapport, force):
    return np.sin(_phase(f, t) + force * np.sin(_phase(np.asarray(f) * rapport, t)))


def _jeu_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    f = np.where(t < .055, note, note * 4 / 3)  # la pièce : une note, puis sa quarte
    return _fm(f, t, 2, .9 * np.exp(-t / .09)) * b._enveloppe(np.where(t < .055, t, t - .055), .002, chute)


def _jeu_bois(note, chute=.09):
    t = b._temps(chute * 5)
    return _fm(note, t, 1, 1.5 * np.exp(-t / .03)) * b._enveloppe(t, .002, chute) + .25 * _fm(note / 2, t, 1, .8) * b._enveloppe(t, .003, chute * .6)


def _jeu_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    t = b._temps(duree)
    f = depart * (arrivee / depart) ** ((t / duree) ** .7)  # le saut : il part vite
    return _fm(f, t, 1, .7) * b._enveloppe(t, attaque, chute or duree / 2.6)


def _jeu_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    t = b._temps(duree)
    f = _glisse(points, t, .02) * (1 + .007 * np.sin(TOUR * 6 * t) * np.clip((t - .08) / .1, 0, 1))
    return (_fm(f, t, 2, .75) + .3 * _fm(f * 2, t, 1, .4)) * _tenue(t, .01, chute, duree)


# --- Film : un vieux projecteur, des cordes et un célesta

def _film_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    return sum(force * np.sin(TOUR * note * rang * t) * b._enveloppe(t, .004, chute * dure) for rang, force, dure in ((1, 1, 1.15), (4, .2, .35), (10, .03, .08))) * (1 + .1 * np.sin(TOUR * 4.5 * t))


def _film_bois(note, chute=.09):
    """Le clap : deux planches, et un peu de la note."""
    t = b._temps(chute * 5)
    return .55 * b._bruit(len(t), 1500, .55, 9) * b._enveloppe(t, .0015, .016) + .8 * np.sin(TOUR * note * t) * b._enveloppe(t, .002, chute * .55) + .2 * np.sin(TOUR * note * 2.7 * t) * b._enveloppe(t, .002, chute * .2)


def _film_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    """Une corde pincée, qui glisse."""
    t, c = b._temps(duree), chute or duree / 2.8
    p = _phase(depart * (arrivee / depart) ** b.glissade(t / duree), t)
    return sum(np.sin(n * p) / n ** 1.3 * b._enveloppe(t, attaque, c / n ** .6) for n in range(1, 8))


def _film_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    """Un petit orchestre : trois archets pas tout à fait ensemble."""
    t = b._temps(duree)
    f = _glisse(points, t, .05) * (1 + .009 * np.sin(TOUR * 5.3 * t) * np.clip(t / .2, 0, 1))
    return _doux(sum(_scie(f * ecart, t, 8) for ecart in (.996, 1, 1.0045)) / 2.4, 2300) * _tenue(t, .035, chute, duree)


def _film_frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = b._temps(duree)
    return b._bruit(len(t), centre * .8, largeur, graine) * (.45 + .55 * (np.sin(TOUR * 24 * t) > 0)) * b._enveloppe(t, .006, duree / 3)


# --- Science-fiction : un thérémine et une console de vaisseau des années 50

def _scifi_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    f = note * (1 + .018 * np.sin(TOUR * 6.4 * t) * np.clip(t / .1, 0, 1))
    return (.75 * np.sin(_phase(f, t)) + .4 * np.sin(TOUR * note * t) * np.sin(TOUR * note * .41 * t)) * b._enveloppe(t, .004, chute * 1.1)


def _scifi_bois(note, chute=.09):
    t = b._temps(chute * 5)
    return np.sin(TOUR * note * t + .8 * np.sin(TOUR * 31 * t)) * b._enveloppe(t, .003, .02, chute * .9)


def _scifi_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    t = b._temps(duree)
    f = arrivee + (max(depart, arrivee) * 2.2 - arrivee) * np.exp(-t / (duree * .22))
    return (np.sin(_phase(f, t)) + .18 * np.sin(2 * _phase(f, t))) * b._enveloppe(t, attaque, chute or duree / 2.6)


def _scifi_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    t = b._temps(duree)
    f = _glisse(points, t, .07) * (1 + .022 * np.sin(TOUR * 6.3 * t) * np.clip(t / .12, 0, 1))
    p = _phase(f, t)
    return (np.sin(p) + .16 * np.sin(2 * p) + .05 * np.sin(3 * p)) * _tenue(t, .03, chute, duree)


def _scifi_frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = b._temps(duree)
    return b._bruit(len(t), centre, .25, graine) * (1 + .6 * np.sin(TOUR * 13 * t)) * b._enveloppe(t, .01, duree / 3)


# --- Futur : du verre et de l'air

def _futur_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    return sum(force * np.sin(TOUR * note * rang * t + k) * b._enveloppe(t, .012, chute * dure) for k, (rang, force, dure) in enumerate(((1, 1, 1.3), (1.5, .35, 1.1), (2.76, .16, .5), (5.4, .05, .2)))) * (1 + .22 * np.sin(TOUR * 9 * t) * np.exp(-t / .3))


def _futur_bois(note, chute=.09):
    t = b._temps(chute * 5)
    return sum(force * np.sin(TOUR * note * rang * t) * b._enveloppe(t, .002, chute * dure) for rang, force, dure in ((1, 1, .7), (2.76, .3, .35), (5.4, .08, .12)))


def _futur_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    t = b._temps(duree)
    p = _phase(depart * (arrivee / depart) ** (courbe or b.glissade)(t / duree), t)
    return (np.sin(p) + .35 * np.sin(1.5 * p) + .12 * np.sin(3 * p)) * b._enveloppe(t, .008, chute or duree / 2.6)


def _futur_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    t = b._temps(duree)
    p = _phase(_glisse(points, t, .045), t)
    return (np.sin(p) + .45 * np.sin(1.5 * p + .6) + .3 * np.sin(2 * p + 1.3) + .1 * np.sin(3 * p) + .05 * b._bruit(len(t), 2400, .5, 5)) * (1 + .12 * np.sin(TOUR * 7 * t)) * _tenue(t, .03, chute, duree)


def _futur_frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = b._temps(duree)
    return b._bruit(len(t), centre * 1.15, .45, graine) * np.sin(np.pi * np.clip(t / duree, 0, 1)) ** 2


# --- Métal : des accords de puissance, étouffés à la main. Ronds, jamais criards

def _guitare(f, t, gain, coupe, rapports=(.5, .75, 1)):
    return _doux(np.tanh(gain * sum(_scie(np.asarray(f) * r, t, 9) for r in rapports) / len(rapports)), coupe, 3)


def _metal_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    return _guitare(note / 2, t, 1.9, 1900) * b._enveloppe(t, .003, chute * 1.05)


def _metal_bois(note, chute=.09):
    t = b._temps(chute * 5)
    return _guitare(note / 2, t, 2.1, 900) * b._enveloppe(t, .002, chute * .5) + .12 * b._bruit(len(t), 1400, .5, 3) * b._enveloppe(t, .001, .01)


def _metal_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    t = b._temps(duree)
    return _guitare(depart * (arrivee / depart) ** b.glissade(t / duree), t, 1.6, 1700, (.5, .75)) * b._enveloppe(t, attaque, chute or duree / 2.6)


def _metal_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    t = b._temps(duree)
    f = _glisse(points, t, .035) * (1 + .01 * np.sin(TOUR * 5.6 * t) * np.clip((t - .08) / .12, 0, 1))
    return _guitare(f, t, 1.5, 2100, (.5, 1)) * _tenue(t, .012, chute, duree)


def _metal_frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = b._temps(duree)
    return b._bruit(len(t), 3600, .4, graine) * b._enveloppe(t, attaque, duree / 3.2)


# --- Démon : une octave plus bas, un souffle et une voix qui roule. Plus malicieux que méchant

def _roule(t, force=.4):
    return 1 - force + force * np.sin(TOUR * 25 * t)


def _demon_cloche(note, chute=.22):
    t = b._temps(chute * 5)
    return sum(force * np.sin(TOUR * note * rang * t) * b._enveloppe(t, .018, chute * dure) for rang, force, dure in ((.5, 1, 1.35), (.595, .32, 1.1), (1, .4, .9), (1.49, .2, .6), (2.02, .1, .4)))


def _demon_bois(note, chute=.09):
    t = b._temps(chute * 5)
    return np.sin(_phase(note / 2 * (1 + .5 * np.exp(-t / .012)), t)) * b._enveloppe(t, .003, chute * .9) + .25 * np.sin(TOUR * note * 1.19 * t) * b._enveloppe(t, .003, chute * .4)


def _demon_goutte(depart, arrivee, duree, courbe=None, chute=None, attaque=.004):
    t = b._temps(duree)
    p = _phase(depart * (arrivee / depart) ** b.glissade(t / duree) / 2, t)
    return sum(np.sin(n * p) / n for n in range(1, 6)) * _roule(t) * b._enveloppe(t, .006, chute or duree / 2.4)


def _demon_chante(points, duree, bouche=None, chute=.07, vibrato=0.0, air=.02):
    t = b._temps(duree)
    f = _glisse(points, t, .05) / 2
    p = _phase(f, t)
    voix = sum(n ** -1.1 * (.25 + np.exp(-((n * f - 420) / 240) ** 2) + .4 * np.exp(-((n * f - 980) / 300) ** 2)) * (np.sin(n * p) + .3 * np.sin(1.06 * n * p)) for n in range(1, 10))
    return (voix * _roule(t, .32) + .06 * b._bruit(len(t), 700, .6, 5)) * _tenue(t, .022, chute, duree)


def _demon_frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = b._temps(duree)
    return b._bruit(len(t), max(260, centre * .3), .6, graine) * b._enveloppe(t, .015, duree / 2.8)


def instrument(monde, nom):
    """L'instrument de ce monde qui remplace celui-ci, ou None : il garde alors le sien."""
    return globals().get(f"_{monde}_{nom}") if monde in MONDES else None
