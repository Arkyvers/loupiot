"""Ses bruits, fabriqués ici : aucun fichier à livrer. Chaque son est calculé avec la courbe de l'animation qu'il accompagne, et tous sont dans la même gamme.
Les yeux (jarvis_vocal.py) et les fenêtres (cartes.py) sont deux programmes : chacun fait les siens. Sans haut-parleur, tout se tait sans erreur."""
import os
import sys
import threading
import time
from functools import lru_cache, wraps

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")  # sinon pygame écrit dans la sortie de cartes.py, réservée à ses gestes ; les pannes aussi vont ailleurs
import numpy as np
import pygame

import glitch
import mondes

CADENCE = 44100
RE4, FA4, LA4, SI4, RE5, MI5, FA5, LA5, SI5, RE6, FA6, LA6 = 293.66, 369.99, 440.0, 493.88, 587.33, 659.26, 739.99, 880.0, 987.77, 1174.66, 1479.98, 1760.0  # cinq notes seulement : deux sons qui tombent ensemble s'accordent toujours
GAMME = RE5, MI5, FA5, LA5, SI5, RE6
TOUR = 2 * np.pi


# --- Les courbes : les mêmes que celles des animations

def rebond(t, elan=1.70158):
    """Dépasse un peu son but, puis y revient (OutBack de Qt)."""
    t = np.clip(t, 0, 1) - 1
    return t * t * ((elan + 1) * t + elan) + 1


def glissade(t):
    """Part et arrive en douceur (InOutCubic de Qt)."""
    t = np.clip(t, 0, 1)
    return np.where(t < .5, 4 * t ** 3, 1 - (2 - 2 * t) ** 3 / 2)


# --- La matière

def _temps(duree):
    return np.arange(int(duree * CADENCE)) / CADENCE


def _enveloppe(t, attaque, chute, tenue=0.0):
    """Monte sans claquer, tient, puis s'éteint."""
    monte = .5 - .5 * np.cos(np.pi * np.clip(t / attaque, 0, 1))
    return monte * np.exp(-np.clip(t - attaque - tenue, 0, None) / chute)


def _onde(f, t, harmoniques=((1, 1.0), (2, .12), (3, .03))):
    """Une onde ronde dont la hauteur peut changer à chaque instant."""
    phase = TOUR * np.cumsum(np.broadcast_to(f, t.shape)) / CADENCE
    return sum(force * np.sin(n * phase) for n, force in harmoniques)


def _bruit(n, centre, largeur, graine):
    """Un souffle autour d'une hauteur. Fait dans les fréquences : il boucle sans couture."""
    hasard, f = np.random.default_rng(graine), np.fft.rfftfreq(n, 1 / CADENCE)
    f[0] = 1
    forme = np.exp(-.5 * (np.log2(f / centre) / largeur) ** 2) * np.exp(1j * hasard.uniform(0, TOUR, len(f)))
    forme[0] = 0
    son = np.fft.irfft(forme, n)
    return son / np.sqrt(np.mean(son ** 2))


monde = ""  # « 8bit », « metal »… : les mêmes bruits, joués par d'autres instruments (mondes.py) ; « rebelle » : glitchés


def _selon_le_monde(instrument):
    """Les notes et les instants ne changent jamais d'un monde à l'autre : le son reste calé sur l'animation."""
    @wraps(instrument)
    def jouer(*arguments, **options):
        return (mondes.instrument(monde, instrument.__name__) or instrument)(*arguments, **options)
    return jouer


@_selon_le_monde
def goutte(depart, arrivee, duree, courbe=glissade, chute=None, attaque=.004):
    """Une bulle : elle monte ou descend d'un trait et s'éteint."""
    t = _temps(duree)
    return _onde(depart * (arrivee / depart) ** courbe(t / duree), t) * _enveloppe(t, attaque, chute or duree / 3)


@_selon_le_monde
def cloche(note, chute=.22):
    """Du verre qu'on effleure."""
    t = _temps(chute * 5)
    return sum(force * np.sin(TOUR * note * rang * t) * _enveloppe(t, .003, chute * dure) for rang, force, dure in ((1, 1, 1), (2.003, .22, .55), (3.01, .13, .3), (5.02, .04, .16)))


@_selon_le_monde
def bois(note, chute=.09):
    """Une lame de marimba sous un maillet doux."""
    t = _temps(chute * 5)
    return sum(force * np.sin(TOUR * note * rang * t) * _enveloppe(t, .002, chute * dure) for rang, force, dure in ((1, 1, 1), (3.93, .16, .3), (9.2, .03, .12))) + .1 * _bruit(len(t), 1800, .7, 3) * np.exp(-t / .006) * np.clip(t / .001, 0, 1)


@_selon_le_monde
def frottement(centre, duree, largeur=.6, graine=1, attaque=.002):
    t = _temps(duree)
    return _bruit(len(t), centre, largeur, graine) * _enveloppe(t, attaque, duree / 4)


@_selon_le_monde
def chante(points, duree, bouche=((0, 420),), chute=.07, vibrato=0.0, air=.02):
    """Sa petite voix. `points` : (instant, note) ; la hauteur glisse de l'une à l'autre. `bouche` : (instant, résonance), 350 fermée, 800 grande ouverte."""
    t = _temps(duree)
    lisse = np.hanning(int(.03 * CADENCE))
    hauteur = np.interp(t, *zip(*((quand, np.log(note)) for quand, note in points)))
    hauteur = np.convolve(np.pad(hauteur, len(lisse) // 2, "edge"), lisse / lisse.sum(), "same")[len(lisse) // 2:][:len(t)]
    f = np.exp(hauteur) * (1 + vibrato * np.sin(TOUR * 5.6 * t) * np.clip(t / .15, 0, 1))
    phase, ouverte = TOUR * np.cumsum(f) / CADENCE, np.interp(t, *zip(*bouche))
    son = sum(n ** -1.25 * (.2 + np.exp(-((n * f - ouverte) / 260) ** 2) + .45 * np.exp(-((n * f - 2.4 * ouverte) / 420) ** 2)) * np.sin(n * phase) for n in range(1, 9))
    return (son + air * _bruit(len(t), 2600, .5, 5)) * _enveloppe(t, .014, chute, max(0.0, duree - .014 - 4 * chute))


def siffle(points, duree):
    """Un petit sifflement, avec un souffle dedans. `points` : (instant, note)."""
    t, lisse = _temps(duree), np.hanning(int(.035 * CADENCE))
    hauteur = np.interp(t, *zip(*((quand, np.log(note)) for quand, note in points)))
    f = np.exp(np.convolve(np.pad(hauteur, len(lisse) // 2, "edge"), lisse / lisse.sum(), "same")[len(lisse) // 2:][:len(t)])
    f *= 1 + .012 * np.sin(TOUR * 6.2 * t) * np.clip((t - .1) / .15, 0, 1)
    return (_onde(f, t, ((1, 1.0), (2, .04))) + .05 * _bruit(len(t), 2300, .35, 7)) * _enveloppe(t, .03, .035, max(0.0, duree - .17))


def trille(une, autre, duree):
    """Deux notes qui alternent très vite."""
    t = _temps(duree)
    return _onde(une * (autre / une) ** (.5 + .5 * np.tanh(3 * np.sin(TOUR * 15 * t - 1.2))), t, ((1, 1.0), (2, .16), (3, .05))) * _enveloppe(t, .012, .05, max(0.0, duree - .2))


def grogne(points, duree):
    """Un grognement de louveteau : sa petite voix, qui roule."""
    son = chante(points, duree, ((0, 330), (duree * .5, 520), (duree, 340)), .05, 0, .05)
    return son * (.62 + .38 * np.sin(TOUR * 26 * _temps(duree)))


def melanger(*couches):
    """(instant, force, côté de -1 à 1, son) : une seule image sonore, à gauche et à droite. Chaque couche s'éteint en douceur, sinon sa fin claque."""
    n = max(int(quand * CADENCE) + len(son) for quand, _, _, son in couches)
    tout = np.zeros((n, 2))
    for quand, force, cote, son in couches:
        a, angle, bout = int(quand * CADENCE), (cote + 1) * np.pi / 4, min(len(son) // 3, int(.014 * CADENCE))
        son = np.concatenate([son[:-bout], son[-bout:] * (.5 + .5 * np.cos(np.linspace(0, np.pi, bout)))])
        tout[a:a + len(son)] += force * np.sqrt(2) * np.stack([np.cos(angle) * son, np.sin(angle) * son], 1)
    return tout


@lru_cache(None)
def _echo(duree, cadence):
    n = int(duree * cadence)
    return np.stack([_bruit(n, 1100, .9, graine) for graine in (11, 12)], 1) * np.exp(-np.arange(n) / cadence / (duree / 5))[:, None]


def salle(son, part=.16, duree=.28):
    """Une petite pièce autour du son : c'est elle qui le rend doux et lointain."""
    echo = _echo(duree, CADENCE)
    n, taille = len(echo), 1 << (len(son) + len(echo)).bit_length()
    long = np.fft.irfft(np.fft.rfft(son, taille, 0) * np.fft.rfft(echo, taille, 0), taille, 0)[:len(son) + n]
    long *= part * np.abs(son).max() / (np.abs(long).max() or 1) * 2
    long[:len(son)] += son
    return long


def ressentie(son):
    """La force entendue, en décibels : l'oreille entend moins le grave et l'extrême aigu (courbe A), et sur 50 ms."""
    mono = son.mean(1) if son.ndim > 1 else son
    taille = 1 << len(mono).bit_length()
    f = np.maximum(np.fft.rfftfreq(taille, 1 / CADENCE), 1) ** 2
    pese = np.fft.irfft(np.fft.rfft(mono, taille) * 1.2589 * 12194 ** 2 * f ** 2 / ((f + 20.6 ** 2) * np.sqrt((f + 107.7 ** 2) * (f + 737.9 ** 2)) * (f + 12194 ** 2)), taille)
    t = int(.05 * CADENCE)
    somme = np.cumsum(np.pad(pese ** 2, (t, t)))
    return 10 * np.log10(max(1e-12, (somme[t:] - somme[:-t]).max() / t))


def finir(son, force):
    """Au bon volume, sans claquement au début ni à la fin."""
    son = son * 10 ** ((force - ressentie(son)) / 20)
    a, b = int(.0015 * CADENCE), min(len(son) // 4, int(.02 * CADENCE))
    son[:a] *= np.linspace(0, 1, a)[:, None]
    son[-b:] *= np.linspace(1, 0, b)[:, None]
    return np.tanh(son * 1.02) / 1.02


# --- La palette. Repères : sa voix est à -11 dB, une notification de Windows vers -30, un clic de Windows vers -50.

def _ouvre():
    """La carte sort des yeux : la note suit sa largeur, qui dépasse puis revient, et une seconde suit sa hauteur, un peu en retard."""
    t = _temps(.46)
    large, haut = rebond(t / .345, 1.1), rebond((t - .055) / .405, 1.1)
    a = _onde(220 * (RE5 / 220) ** large, t) * _enveloppe(t, .012, .075, .05)
    b = _onde(165 * (LA4 / 165) ** haut, t) * _enveloppe(np.clip(t - .055, 0, None), .02, .09, .05)
    air = _bruit(len(t), 1500, .8, 2) * np.sin(np.pi * np.clip(t / .3, 0, 1)) ** 2
    return melanger((0, 1, -.15, a), (0, .6, .2, b), (0, .035, 0, air), (.164, .16, .1, cloche(RE6, .12)))  # .164 : la largeur atteint son but pour la première fois


def _ferme():
    t = _temps(.3)
    reste = 1 - glissade(t / .28)
    corps = _onde(196 * (RE5 / 196) ** reste, t) * np.sin(np.pi * np.clip(t / .3, 0, 1)) ** .7
    return melanger((0, 1, 0, corps), (0, .03, 0, _bruit(len(t), 1200, .8, 4) * np.sin(np.pi * np.clip(t / .28, 0, 1)) ** 2), (.255, .45, 0, goutte(300, 520, .05)))


def _tourni():
    """Ses yeux tournent, la note monte et descend avec eux, et le son fait le tour de la tête."""
    t = _temps(1.9)
    son = _onde(520 * 2 ** (.32 * np.sin(9 * t) * np.exp(-t * .5)), t, ((1, 1), (2, .2), (3, .06))) * _enveloppe(t, .03, .7) * np.clip((1.9 - t) / .4, 0, 1)
    angle = (.8 * np.cos(9 * t) + 1) * np.pi / 4
    return np.sqrt(2) * np.stack([np.cos(angle) * son, np.sin(angle) * son], 1)


def _coulisse():
    """Une flûte à coulisse : elle jaillit, la note file avec elle (même élan que son saut)."""
    t = _temps(.2)
    return _onde(330 * (1750 / 330) ** np.clip(t / .16, 0, 1) ** 2, t, ((1, 1), (2, .1), (3, .16))) * np.sin(np.pi * np.clip(t / .19, 0, 1)) ** .6


def _ressort():
    """Elle retombe sur ses pieds et rebondit : une note qui tremble de moins en moins."""
    t = _temps(.6)
    return _onde(185 * (1 + .38 * np.exp(-5.5 * t) * np.sin(TOUR * 9 * t)), t, ((1, 1), (2, .55), (3, .3), (4, .16), (5, .08))) * _enveloppe(t, .004, .13)


def _coeur():
    """Un battement : deux coups sourds, le second plus léger."""
    return melanger((0, 1, 0, goutte(150, 82, .12, chute=.045)), (0, .12, 0, frottement(500, .03)), (.13, .7, 0, goutte(135, 78, .12, chute=.04)))


def _rebelle():
    """L'image se dérègle : des éclats de notes descendent et une basse gonfle. À une demi-seconde ses yeux se rallument : un accord mineur, grave et doux, avec une perle de verre dessus."""
    t = _temps(.56)
    monte = _onde(RE4 / 4 * 2 ** (t / .56), t, ((1, 1), (2, .5), (3, .28), (4, .12))) * np.sin(np.pi / 2 * np.clip(t / .5, 0, 1)) ** 2 * np.clip((.56 - t) / .06, 0, 1)
    eclats = [(.04 + .062 * k, .3, .5 * (-1) ** k, bois(note, .022)) for k, note in enumerate((LA5, FA5, RE5, FA5, LA4, RE5, RE4))]
    t = _temps(1.0)
    accord = [(.5, force, cote, _onde(note, t, ((1, 1), (2, .34), (3, .14), (4, .05))) * _enveloppe(t, .012, .24)) for note, force, cote in ((RE4 / 2, .8, 0), (LA4 / 2, .45, -.3), (RE4, .4, .3), (FA5 / 2, .34, -.1))]
    return melanger((0, .5, 0, monte), *eclats, *accord, (.5, .3, .2, cloche(LA5, .3)), (.66, .2, -.3, cloche(RE6, .26)))


YEUX = {  # {nom: (force, recette)}
    "oui": (-30, lambda: salle(melanger((0, 1, 0, chante(((0, LA4), (.03, LA4), (.11, RE5)), .23, ((0, 360), (.12, 640)))), (.09, .1, .2, cloche(RE6, .1))))),
    "demande": (-27, lambda: salle(melanger((0, .8, -.1, chante(((0, RE5), (.1, RE5)), .14, ((0, 380), (.14, 480)), .03)), (.19, 1, .1, chante(((0, FA5), (.05, FA5), (.17, LA5)), .3, ((0, 420), (.2, 760)))), (.36, .16, .1, cloche(LA5, .22))))),
    "hop0": (-31, lambda: salle(melanger((0, 1, -.15, chante(((0, RE5), (.09, FA5)), .16, ((0, 500), (.1, 800)), .035)), (.02, .1, -.2, cloche(RE6, .08))))),
    "hop1": (-31, lambda: salle(melanger((0, 1, .05, chante(((0, FA5), (.09, LA5)), .16, ((0, 520), (.1, 850)), .035)), (.02, .1, 0, cloche(FA6, .08))))),
    "hop2": (-30, lambda: salle(melanger((0, 1, .15, chante(((0, LA5), (.1, RE6)), .22, ((0, 560), (.1, 950)), .05)), (.05, .16, .3, cloche(LA6, .16)), (.11, .1, -.3, cloche(LA6 * 1.335, .14)), (.17, .07, .1, cloche(LA6 * 1.68, .12))), .22)),
    "atterrit": (-42, lambda: melanger((0, 1, 0, goutte(230, 150, .08)), (0, .05, 0, frottement(900, .02)))),
    "tendre": (-30, lambda: salle(melanger((0, 1, -.1, chante(((0, FA5), (.12, FA5), (.3, RE5)), .5, ((0, 480), (.15, 800), (.45, 520)), .09, .012)), (0, .35, .25, chante(((0, LA4 * 1.004), (.45, LA4 * 1.004)), .5, ((0, 500),), .09, .012))), .24, .4)),
    "coeur": (-37, _coeur),
    "alerte": (-28, lambda: salle(melanger(*((TOUR / 26 * (.25 + .5 * k), .8 ** k, .35 * (-1) ** k, cloche((LA5, RE6)[k % 2], .16)) for k in range(4))))),
    "tourni": (-31, lambda: salle(_tourni(), .12)),
    "triste": (-31, lambda: salle(melanger((0, 1, 0, chante(((0, LA4), (.1, LA4), (.42, RE4)), .62, ((0, 620), (.5, 380)), .1, .01))), .2, .4)),
    "larme": (-40, lambda: salle(melanger((0, 1, -.2, goutte(1250, 1900, .05)), (.045, .4, -.1, goutte(1500, 2100, .035))), .3, .4)),
    "pense0": (-43, lambda: salle(melanger((0, 1, .1, goutte(RE5, RE5 * 1.12, .07))), .25)),
    "pense1": (-43, lambda: salle(melanger((0, 1, .2, goutte(FA5, FA5 * 1.12, .07))), .25)),
    "pense2": (-43, lambda: salle(melanger((0, 1, .3, goutte(LA5, LA5 * 1.12, .07))), .25)),
    "tic": (-45, lambda: melanger((0, 1, .5, bois(RE5, .03)))),
    "toc": (-45, lambda: melanger((0, 1, -.5, bois(LA4, .03)))),
    "bonjour": (-27, lambda: salle(melanger((0, .7, -.35, bois(LA4, .16)), (0, .5, -.3, chante(((0, LA4), (.08, SI4)), .16, ((0, 380), (.1, 560)), .035)), (.14, .75, .35, bois(RE5, .18)), (.14, .5, .3, chante(((0, RE5), (.08, MI5)), .16, ((0, 420), (.1, 640)), .035)),
                                             (.5, .8, 0, cloche(FA5, .34)), (.56, .7, .3, cloche(LA5, .34)), (.62, .7, -.3, cloche(RE6, .4)), (.5, .3, 0, chante(((0, FA5), (.1, LA5)), .3, ((0, 520), (.15, 900)), .06))), .26, .6)),
    "au revoir": (-29, lambda: salle(melanger((0, .8, .25, cloche(FA5, .24)), (.17, .8, -.25, cloche(RE5, .26)), (.34, .9, 0, cloche(LA4, .36)), (.3, .5, 0, chante(((0, RE5), (.1, RE5), (.3, LA4)), .42, ((0, 620), (.4, 360)), .07)), (.5, .5, 0, goutte(330, 110, .22))), .26, .6)),
    "muet": (-33, lambda: salle(melanger((0, 1, 0, chante(((0, RE5), (.05, RE5), (.16, LA4)), .2, ((0, 700), (.15, 330)), .035)), (.17, .5, 0, bois(RE4, .035))))),
    "reprend": (-33, lambda: salle(melanger((0, .5, 0, bois(RE4, .035)), (.03, 1, 0, chante(((0, LA4), (.05, LA4), (.16, RE5)), .22, ((0, 330), (.15, 720)), .04))))),
    "avale": (-35, lambda: salle(melanger((0, 1, 0, goutte(430, 170, .1, chute=.06)), (.075, .8, 0, goutte(170, 290, .08))), .12)),
    "surprise": (-32, lambda: salle(melanger((0, 1, 0, chante(((0, LA4), (.04, RE5), (.1, LA5)), .17, ((0, 400), (.1, 950)), .03)), (.05, .08, .2, cloche(LA6, .06))))),
    "zip": (-33, lambda: salle(melanger((0, .5, 0, goutte(170, 110, .05)), (0, 1, 0, _coulisse()), (0, .07, 0, frottement(2600, .2, attaque=.09)), (.15, .5, .1, goutte(560, 1250, .035))), .18)),
    "ploc": (-38, lambda: salle(melanger((0, 1, 0, goutte(520, 980, .05)), (.05, .3, .2, goutte(900, 1500, .03))), .26)),
    "boing": (-31, lambda: salle(melanger((0, .7, 0, goutte(220, 120, .1)), (0, 1, 0, _ressort())), .12)),
    "rebelle": (-30, lambda: salle(_rebelle(), .2, .5)),
    "repenti": (-30, lambda: salle(melanger((0, .5, .3, bois(RE4, .04)), (.09, .5, -.3, bois(LA4, .04)), (.28, .8, -.2, cloche(RE5, .26)), (.35, .7, .2, cloche(LA5, .28)), (.42, .7, 0, cloche(RE6, .32))), .24, .5)),
    "habille": (-31, lambda: salle(melanger((0, .7, -.25, chante(((0, LA4), (.1, LA4), (.38, RE5)), .42, ((0, 360), (.36, 820)), .06)), (0, .05, .2, _bruit(int(.46 * CADENCE), 1700, .7, 11) * np.sin(np.pi * np.clip(_temps(.46)[:int(.46 * CADENCE)] / .46, 0, 1)) ** 3),
                                           (.4, .8, 0, cloche(FA5, .3)), (.46, .75, .3, cloche(LA5, .32)), (.52, .7, -.3, cloche(RE6, .36)), (.62, .3, .25, cloche(FA6, .3)), (.72, .2, -.2, cloche(LA6, .28))), .26, .6)),
    "clin": (-36, lambda: salle(melanger((0, 1, .25, cloche(RE6, .12)), (.05, .5, .35, cloche(LA6, .1))))),
}
FENETRES = {
    "ouvre": (-34, lambda: salle(_ouvre())),
    "ferme": (-36, lambda: salle(_ferme(), .12)),
    "detache": (-36, lambda: salle(melanger((0, .16, 0, frottement(2200, .03)), (0, 1, 0, goutte(240, 640, .09)), (.1, .5, -.2, goutte(LA5, RE6, .035)), (.17, .5, .1, goutte(RE6, FA6, .035))))),
    "prend": (-42, lambda: melanger((0, 1, 0, goutte(170, 250, .08)), (0, .05, 0, frottement(1400, .02)))),
    "pose": (-39, lambda: salle(melanger((0, 1, 0, goutte(210, 120, .12)), (0, .07, 0, frottement(700, .03))), .1)),
    "bord": (-38, lambda: salle(melanger((0, 1, 0, goutte(300, 170, .09)), (0, .35, 0, bois(RE4, .05))), .1)),
    "survol": (-54, lambda: melanger((0, 1, 0, goutte(LA5, SI5, .03)), (0, .1, 0, frottement(3200, .012)))),
    "appui": (-45, lambda: melanger((0, 1, 0, goutte(420, 300, .035)), (0, .16, 0, frottement(2000, .014)))),
    "relache": (-43, lambda: melanger((0, 1, 0, goutte(420, 640, .05)), (0, .08, 0, frottement(2600, .012)))),
    **{f"coche{k}": (-37, lambda note=note: salle(melanger((0, 1, 0, bois(note, .11)), (0, .2, .2, cloche(note * 2, .12))))) for k, note in enumerate(GAMME)},
    "decoche": (-41, lambda: melanger((0, 1, 0, bois(LA4, .05)), (.02, .5, 0, goutte(440, 300, .07)))),
    "moi": (-41, lambda: salle(melanger((0, 1, .3, goutte(480, 800, .075, rebond)), (0, .05, .3, frottement(2400, .03))), .12)),
    "lui": (-41, lambda: salle(melanger((0, 1, -.3, goutte(640, 440, .09)), (.05, .4, -.2, goutte(440, 587, .05))), .12)),
    "jauge": (-44, lambda: salle(melanger((0, 1, 0, _onde(260 * 2.2 ** (1 - (1 - np.clip(_temps(.55) / .5, 0, 1)) ** 3), _temps(.55)) * _enveloppe(_temps(.55), .02, .12, .1))))),
    "compte": (-38, lambda: salle(melanger((0, 1, 0, bois(LA5, .07))))),
    # les curseurs : chacun sa note, ensemble ils font un accord
    **{f"nait{k}": (-41, lambda note=note: salle(melanger((0, 1, 0, goutte(note / 2, note, .09, rebond))))) for k, note in enumerate((RE5, FA5, LA5))},
    **{f"clic{k}": (-38, lambda note=note: salle(melanger((0, 1, 0, bois(note, .06)), (0, .3, 0, frottement(2400, .012)), (.02, .25, 0, cloche(note * 2, .1))))) for k, note in enumerate((RE5, FA5, LA5))},
    "rentre": (-43, lambda: salle(melanger((0, 1, 0, goutte(520, 220, .2, chute=.09))), .12)),
}
BOUCLE = 1 << 17  # trois secondes
SOUFFLES = ((420, .55, -35), (1050, .5, -34), (2500, .5, -37))  # (hauteur, largeur, force) : plus on va vite, plus l'air est clair


def _souffles():
    """Ce qui accompagne un déplacement : trois airs, du plus sourd au plus clair, et un accord très doux. Chacun boucle sans couture."""
    for k, (centre, largeur, force) in enumerate(SOUFFLES):
        gauche, droite = _bruit(BOUCLE, centre, largeur, 20 + k), _bruit(BOUCLE, centre, largeur, 30 + k)
        yield np.stack([gauche + .4 * droite, droite + .4 * gauche], 1), force
    t, pas = np.arange(BOUCLE), CADENCE / BOUCLE
    accord = [sum(force * np.sin(TOUR * (round(note / pas) + ecart * sens) * t / BOUCLE + ecart) for note, force in ((RE4, 1), (LA4, .7), (RE5, .45), (FA5, .3)) for ecart in (0, 1, 3)) for sens in (1, -1)]
    yield np.stack(accord, 1), -37


# --- Le jeu

_sons, _boucles, _canaux, _dernier, _allures = {}, [], [], {}, {}
_verrou, pretes = threading.Lock(), threading.Event()  # pretes : la palette est faite, ou ne se fera pas
volume = 1.0  # 0 : muette
_recettes = {}
gain = 1.0  # ils suivent le volume de sa voix : compté à la fabrication, car un canal ne monte pas plus haut que 1
_silence = 0.0  # jusqu'à quand se taire


def _en_points(son):
    """Comme le veut le mélangeur ouvert : une, deux ou plusieurs voies."""
    voies = pygame.mixer.get_init()[2]
    points = (np.clip(son, -1, 1) * 32767).astype(np.int16)
    if voies == 1:
        points = points.mean(1).astype(np.int16)
    elif voies > 2:
        points = np.pad(points, ((0, 0), (0, voies - 2)))
    return pygame.sndarray.make_sound(np.ascontiguousarray(points))


def _faire(nom, force, recette):
    son = recette()
    if monde == "rebelle" and nom not in ("rebelle", "repenti"):  # ces deux-là racontent déjà le passage
        son = glitch.bruit(son, CADENCE, nom)
    return _en_points(finir(son, force) * gain)


def habiller(nom):
    """Passe tous ses bruits dans ce monde (mondes.MONDES), en glitch (« rebelle »), ou les remet comme avant (vide), sans jamais la laisser muette."""
    global monde
    if nom == monde:
        return
    monde = nom
    def refaire():
        with _verrou:
            try:
                _sons.update({nom: _faire(nom, *_recettes[nom]) for nom in list(_sons)})
            except pygame.error as e:  # la sortie audio vient de changer : `preparer` les refera
                print("Bruits indisponibles :", e, file=sys.stderr)
    threading.Thread(target=refaire, daemon=True).start()


def preparer(recettes, sortie=None):
    """Fabrique ces sons, en une demi-seconde. À relancer si la sortie audio change : les anciens ne valent plus rien."""
    global CADENCE, _recettes
    with _verrou:
        _recettes = recettes
        _sons.clear(), _boucles.clear(), _canaux.clear()
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(devicename=sortie)
            CADENCE = pygame.mixer.get_init()[0]
            pygame.mixer.set_num_channels(20)
            for nom, (force, recette) in recettes.items():
                _sons[nom] = _faire(nom, force, recette)
            if recettes is FENETRES:
                _boucles.extend([_en_points(son * 10 ** ((force - ressentie(son)) / 20) * gain) for son, force in _souffles()])
        except Exception as e:  # pas de haut-parleur : elle bouge sans bruit
            print("Bruits indisponibles :", type(e).__name__, e, file=sys.stderr)
        pretes.set()


def taire(secondes):
    """Ce qui va bouger a été demandé au téléphone : la pièce est peut-être vide."""
    global _silence
    _silence = time.monotonic() + secondes


def silencieuse():
    return time.monotonic() < _silence


def jouer(nom, force=1.0, cote=0.0):
    """Tout de suite, sans attendre et sans jamais échouer. `cote` : -1 à gauche, 1 à droite."""
    maintenant = time.monotonic()
    son = _sons.get(nom)
    if not son or volume * force <= .01 or silencieuse() or maintenant - _dernier.get(nom, -1) < .03:
        return
    _dernier[nom] = maintenant
    try:
        if canal := son.play():
            canal.set_volume(*(volume * force * min(1.0, 1 + sens * cote) for sens in (-1, 1)))
    except pygame.error:  # la sortie audio vient de changer
        pass


def souffler(qui, allure, cote=0.0):
    """Le souffle de ce qui se déplace, à chaque image. `allure` de 0 (immobile) à 1. Plusieurs choses qui bougent ne font qu'un seul souffle, celui de la plus rapide."""
    if allure > .004:
        _allures[qui] = allure, cote
    else:
        _allures.pop(qui, None)
    if not _boucles:
        return
    allure, cote = max(_allures.values(), default=(0.0, 0.0))
    try:
        if not allure or volume <= .01 or silencieuse():
            for canal in _canaux:
                canal.fadeout(160)  # l'air retombe, il ne se coupe pas
            _canaux.clear()
            return
        if not _canaux:
            _canaux[:] = [canal for son in _boucles if (canal := son.play(-1, fade_ms=50))]
        clair = min(1.0, allure) ** .6 * 2  # 0 : le plus sourd, 2 : le plus clair
        parts = [max(0.0, 1 - abs(clair - k)) for k in range(3)] + [.8]
        for canal, part in zip(_canaux, parts):
            canal.set_volume(*(volume * part * min(1.0, allure) ** .8 * min(1.0, 1 + sens * .6 * cote) for sens in (-1, 1)))
    except pygame.error:
        _canaux.clear()


def regler(niveau):
    global volume
    volume = niveau
    if niveau <= .01:
        _allures.clear()
        souffler(None, 0)
