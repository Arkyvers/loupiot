"""Le son du mode rebelle. Sa vraie voix reste pure, devant, au milieu : une syllabe bégaie parfois, aucun mot n'est coupé. Autour d'elle, le Halo : tout ce qui est cyberdark vient de là, jamais de la voix elle-même.
Ses petits bruits, eux, sautent sur place."""
import random

import numpy as np

actif = lambda: False  # jarvis_vocal y met la question « le mode rebelle répond-il en ce moment ? »


def _casse(son, pas):
    """Le son en petites marches, comme sur une vieille console, puis poncé : le grésillement fatigue l'oreille."""
    tenu = son[np.arange(len(son)) // pas * pas]
    marge = np.pad(tenu, ((2, 2),) + ((0, 0),) * (son.ndim - 1), "edge")
    return sum(marge[k:k + len(son)] * poids for k, poids in enumerate((.1, .22, .36, .22, .1)))


class Voix:
    """Une idée de sa voix, glitchée pendant que le moteur la fabrique. `attente` : secondes avant le premier bégaiement possible."""
    ECART, BOUT, PAS = 1.3, .052, .005  # secondes : entre deux bégaiements au moins, ce qui se répète, la finesse de l'écoute
    BLANC = 13  # pas de silence avant un mot : plus court, c'est un t ou un p au milieu, et « trois » devenait « trois-ois »

    def __init__(self, cadence, attente=0.0, graine=None):
        self.cadence, self.hasard, self.prochain = cadence, random.Random(graine), attente
        self.retenu, self.sec = np.zeros(0), np.zeros(int(.08 * cadence))  # pas encore donné ; les derniers échantillons, pour entendre le silence d'avant
        self.fort, self.donne, self.sortie, self.eclats = .02, 0, [], []  # eclats : où elle bégaie, pour que ses yeux sautent avec elle

    def _depart_de_mot(self, son):
        """Le premier échantillon d'un mot qui part après un petit silence, ou None."""
        n, tout = int(self.PAS * self.cadence), np.concatenate([self.sec, son])
        forces = np.sqrt((tout[:len(tout) // n * n].reshape(-1, n) ** 2).mean(1))
        self.fort = max(self.fort, forces.max(initial=0))
        for k in range(self.BLANC, len(forces)):
            ou = k * n - len(self.sec)
            if ou >= 0 and (self.donne + ou) / self.cadence >= self.prochain and forces[k] > .16 * self.fort and forces[k - self.BLANC:k - 1].mean() < .3 * forces[k]:
                return ou
        return None

    def passer(self, bout, fin=False):
        """Ce bout, avec ses accidents. Un mot qui commence tout à la fin attend d'avoir assez de matière pour bégayer : un vingtième de seconde."""
        son, n, morceaux = np.concatenate([self.retenu, bout]), int(self.BOUT * self.cadence), []
        while (ou := self._depart_de_mot(son)) is not None:
            if len(son) < ou + n:
                break
            fois = self.hasard.choice((1, 2, 2, 3))
            syllabe = son[ou:ou + n] * np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / (.004 * self.cadence))
            begaie = [(.65 * syllabe + .35 * _casse(syllabe, 5)) * force for force in (.62, .76, .9)[3 - fois:]]
            self.eclats.append(self.donne + ou)
            morceaux += [son[:ou], *begaie, son[ou:ou + n]]
            self.donne += ou + n * (fois + 1)
            self.prochain = self.donne / self.cadence + self.ECART + self.hasard.uniform(0, 1.2)
            self.sec, son = np.concatenate([self.sec, son[:ou + n]])[-len(self.sec):], son[ou + n:]
        garde = len(son) if fin or ou is None else ou
        morceaux.append(son[:garde])
        self.donne += garde
        self.sec, self.retenu = np.concatenate([self.sec, son[:garde]])[-len(self.sec):], son[garde:]
        rendu = np.concatenate(morceaux)
        self.sortie.append(rendu)
        return rendu


NOTES = np.sort((np.log2(440) + np.array((-7, -5, -3, 0, 2)) / 12 + np.arange(-4, 3)[:, None]).ravel())  # ré, mi, fa dièse, la, si, en log2 : les cinq notes de ses bruits
# Une couche : (elle suit quoi, de combien de notes au-dessus, décibels sous la voix, côté de -1 à 1, désaccord en centièmes de demi-ton, grave et aigu qu'elle garde).
# « chant » suit la phrase, posée sur les cinq notes ; « bourdon » tient son accord quoi qu'elle dise ; « ombre » suit sa vraie hauteur, une octave plus bas.
RECETTES = {
    "neon": dict(couches=(("chant", 0, -15, -.85, -8, 170, 5200), ("chant", 0, -15, .85, 8, 170, 5200), ("chant", 3, -17, -.45, 3, 200, 4200), ("chant", 5, -20, .5, -3, 250, 4200)),
                 souffle=-25, traine=.085, reflet=.3, echos=((.19, -.8, -13), (.38, .8, -17), (.57, -.6, -22))),
    "abysse": dict(couches=(("ombre", 0, -8, 0, 0, 45, 800), ("chant", -5, -14, -.6, -9, 60, 1500), ("chant", -5, -14, .6, 9, 60, 1500), ("chant", 0, -21, 0, 0, 170, 3200)),
                   souffle=-30, traine=.14, reflet=.2, echos=((.27, .5, -14), (.41, -.7, -15.5), (.63, .8, -18), (.89, -.5, -21), (1.18, .4, -25))),
    "spectre": dict(couches=(("chant", 5, -20, -.7, 6, 300, 6000), ("chant", 8, -23, .7, -6, 300, 6000)),
                    souffle=-13, traine=.11, reflet=.25, echos=((.16, -.9, -12), (.32, .9, -14), (.48, -.9, -17), (.64, .9, -20), (.96, 0, -24))),
    "machine": dict(couches=(("bourdon", 0, -14, -.7, -5, 110, 4800), ("bourdon", 3, -14, .7, 5, 110, 4800), ("bourdon", 5, -17, .2, 0, 150, 4800), ("bourdon", 6, -18, -.25, 0, 150, 4800)),
                    souffle=-24, traine=.05, reflet=.35, echos=((.125, .7, -15), (.25, -.7, -19), (.375, .7, -23))),
}


class Halo:
    """Ce qui brille autour de sa voix, en stéréo, et la suit d'un trentième de seconde : des doublures qui chantent sa phrase, une ombre, un souffle, un reflet métallique, des échos qui rebondissent d'un côté à l'autre et ne s'entendent que quand elle se tait."""
    N, PAS, CENTRES = 1024, 240, np.geomspace(110, 10500, 34)  # à 24 kHz : ce que l'oreille regarde à la fois, et son pas d'un centième de seconde ; les bandes où elle mesure le timbre
    PLAFOND = 10 ** (-7.5 / 20)  # avec une voix d'enfant, l'ombre passait devant : quelle que soit la voix, il reste derrière elle

    def __init__(self, cadence, humeur="calme", nom=None):
        self.r = RECETTES.get(nom, RECETTES["neon"])
        self.cadence, self.retrait = cadence, {"serieux": -5, "tendre": -2}.get(humeur, 0)  # grave, elle reste claire ; tendre, elle se fait plus discrète
        hasard, f = np.random.default_rng(7), np.fft.rfftfreq(2 * self.N, 1 / cadence)
        bords = np.r_[60, self.CENTRES, cadence / 2]
        tri = np.clip(np.minimum((f - bords[:-2, None]) / np.diff(bords)[:-1, None], (bords[2:, None] - f) / np.diff(bords)[1:, None]), 0, None)
        self.fenetre = np.hanning(self.N + 1)[:-1]
        self.filtre = (tri / (tri.sum(1, keepdims=True) * f[1]) * 4 / (2 * self.N * (self.fenetre ** 2).sum())).T  # d'une image du son à sa force par hertz
        propre = np.fft.irfft(np.abs(np.fft.rfft(self.fenetre, 2 * self.N)) ** 2)
        self.lags = np.arange(cadence // 600, cadence // 65)  # de la voix la plus grave au cri d'un enfant
        self.propre = (propre / propre[0])[self.lags]
        self.brut, self.queue = np.zeros(self.N), np.zeros((self.PAS, 2))  # ce qui attend d'être écouté ; ce qui attend d'être donné
        self.timbre, self.voise, self.hauteur, self.note = np.zeros(len(self.CENTRES)), 0.0, np.log2(130), int(np.abs(NOTES - np.log2(123.47)).argmin())
        self.fort, self.presence, self.fait, self.debut, self.tenue, self.energies, self.retenue = .02, 0.0, 0, [], 99, [1e-9, 1e-9], 1.0  # tenue : depuis combien de pas elle chante la même note
        self.couches = [dict(suit=suit, pas=pas, force=10 ** ((force + self.retrait) / 20), cote=(np.cos((cote + 1) * np.pi / 4), np.sin((cote + 1) * np.pi / 4)), ecart=ecart / 1200, bas=bas, haut=haut,
                             phases=np.exp(2j * np.pi * hasard.random(90)).astype(np.complex64), f=None, amp=None, tour=0.0, vibre=hasard.random() * 6.28) for suit, pas, force, cote, ecart, bas, haut in self.r["couches"]]
        self.bruit, self.grain, self.hasard = np.zeros((2 * self.PAS, 2)), np.sin(np.pi * (np.arange(2 * self.PAS) + .5) / (2 * self.PAS)), hasard
        fg = np.fft.rfftfreq(2 * self.PAS, 1 / cadence)
        self.air = (np.interp(np.log(np.maximum(fg, 1)), np.log((1300, 2400, 7000, 10500)), (0, 1, .7, 0)), np.clip(np.searchsorted(self.CENTRES, fg) - 1, 0, len(self.CENTRES) - 2), fg)
        loin = max(quand for quand, _, _ in self.r["echos"])
        self.traine_max = int((loin + .22) * cadence)
        self.futur = np.zeros((0, 2))  # les échos déjà posés, à partir de maintenant
        t = np.arange(-20, 21) / cadence
        self.voile = (3000 * np.sinc(3000 * t) - 640 * np.sinc(640 * t)) * 2 / cadence * np.hanning(43)[1:-1]  # un écho vient de loin : ni grave, ni sifflante
        self.avant, self.pres = np.zeros(len(t) - 1), np.zeros(int(.02 * cadence))

    # --- Ce qu'elle entend

    def _ecouter(self, images):
        """Cent fois par seconde : le timbre (sa force à chaque hauteur), la note qu'elle dit et si c'en est une."""
        P = np.abs(np.fft.rfft(images * self.fenetre, 2 * self.N)) ** 2
        timbres = np.sqrt(P @ self.filtre)
        a = np.fft.irfft(P)
        nettete = a[:, self.lags] / (a[:, :1] + 1e-9) / self.propre
        for k in range(len(images)):
            force = np.sqrt((images[k, -2 * self.PAS:] ** 2).mean())
            self.fort = max(self.fort * .9995, force)
            self.presence += .5 * (min(1, force / (.35 * self.fort)) - self.presence)
            hauteurs = np.log2(self.cadence / self.lags)
            choix = nettete[k] + .05 * hauteurs - .35 * np.minimum(np.abs(hauteurs - self.hauteur), 1) * (self.voise > .3)
            i = int(choix.argmax())
            net = float(np.clip((nettete[k, i] - .5) / .25, 0, 1)) * (force > .03 * self.fort)
            if net > .4:
                self.hauteur = hauteurs[i] if self.voise < .2 else self.hauteur + .5 * (hauteurs[i] - self.hauteur)
                proche = int(np.abs(NOTES - self.hauteur).argmin())
                if self.tenue >= .12 * self.cadence / self.PAS and abs(NOTES[self.note] - self.hauteur) - abs(NOTES[proche] - self.hauteur) > .03:  # chaque note est tenue : elle chante, elle ne tremble pas
                    self.note, self.tenue = proche, 0
            self.tenue += 1
            self.voise += (.6 if net > self.voise else .25) * (net - self.voise)
            self.timbre = np.maximum(timbres[k], self.timbre * np.exp(-self.PAS / self.cadence / self.r["traine"]))  # chaque syllabe s'éteint doucement : les doublures fondent l'une dans l'autre
            yield self.timbre, self.voise, self.hauteur, self.note, self.presence

    # --- Ce qu'elle chante

    def _chanter(self, c, entendu):
        """Une couche, note après note, sans couture d'un bout à l'autre : on ajoute ses harmoniques du plus haut au plus bas."""
        m, PAS = len(entendu), self.PAS
        but = {"chant": lambda h, n: NOTES[np.clip(n + c["pas"], 0, len(NOTES) - 1)], "ombre": lambda h, n: h - 1, "bourdon": lambda h, n: NOTES[self.si + c["pas"]]}[c["suit"]]
        f = c["f"] if c["f"] is not None else but(*entendu[0][2:4])
        suite, amplis = [f], []
        for timbre, voise, hauteur, note, _ in entendu:
            f = f + (1 - np.exp(-PAS / self.cadence / .024)) * (but(hauteur, note) - f)
            suite.append(f)
        lent = (self.fait + np.arange(m + 1) * PAS) / self.cadence
        hz = 2 ** (np.array(suite) + c["ecart"] + .0042 * np.sin(2 * np.pi * 4.7 * lent + c["vibre"]) * (c["suit"] != "ombre"))
        rangs = np.arange(1, min(90, int(c["haut"] * 1.35 / hz.min())) + 1)
        for k, (timbre, voise, *_) in enumerate(entendu):
            g = rangs * hz[k + 1]
            garde = 1 / np.sqrt((1 + (c["bas"] / g) ** 4) * (1 + (g / c["haut"]) ** 6))
            amplis.append(np.interp(np.log(g), np.log(self.CENTRES), timbre) * np.sqrt(hz[k + 1]) * garde * voise * c["force"])
        avant = np.zeros(len(rangs)) if c["amp"] is None else np.resize(np.r_[c["amp"], np.zeros(90)], len(rangs))
        amplis = np.array([avant, *amplis], np.float32)
        phase = c["tour"] + 2 * np.pi / self.cadence * np.cumsum(np.interp(np.arange(1, m * PAS + 1) / PAS, np.arange(m + 1), hz))
        z, y, r = np.exp(1j * phase).astype(np.complex64), np.zeros(m * PAS, np.complex64), (np.arange(1, PAS + 1) / PAS).astype(np.float32)
        for n in range(len(rangs) - 1, -1, -1):
            y += c["phases"][n] * (amplis[:-1, n, None] + np.diff(amplis[:, n])[:, None] * r).ravel()
            y *= z
        c["f"], c["amp"], c["tour"] = f, amplis[-1], phase[-1] % (2 * np.pi)
        return y.real.astype(float)

    def _souffler(self, entendu):
        """Son double chuchoté : du souffle qui a la forme de ses mots, différent à gauche et à droite."""
        n, (garde, i, fg), sortie = self.PAS, self.air, []
        part = np.clip((fg - self.CENTRES[i]) / (self.CENTRES[i + 1] - self.CENTRES[i]), 0, 1)
        for timbre, *_ in entendu:
            forme = (timbre[i] * (1 - part) + timbre[i + 1] * part) * garde * np.sqrt(self.cadence * 2 * n / 4)
            x = np.fft.irfft(forme[:, None] * (self.hasard.normal(size=(len(fg), 2)) + 1j * self.hasard.normal(size=(len(fg), 2))) / np.sqrt(2), 2 * n, 0) * self.grain[:, None] ** 2 * 1.15
            self.bruit += x
            sortie.append(self.bruit[:n].copy())
            self.bruit = np.concatenate([self.bruit[n:], np.zeros((n, 2))])
        return np.concatenate(sortie) * 10 ** ((self.r["souffle"] + self.retrait) / 20)

    si = int(np.abs(NOTES - np.log2(123.47)).argmin())  # si, la note d'arrivée de tout ce qui est sombre

    def passer(self, son, fin=False):
        """Ce qui brille autour de ce bout. Même longueur ; à la fin de l'idée, plus long : ses échos finissent après elle."""
        attendu = len(son) + (self.traine_max if fin else 0)
        self.brut = np.concatenate([self.brut, son, np.zeros(self.traine_max if fin else 0)])
        m = (len(self.brut) - self.N) // self.PAS
        if m:
            vues = np.lib.stride_tricks.sliding_window_view(self.brut, self.N)[self.PAS::self.PAS][:m]
            entendu, n = [(t.copy(), v, h, k, p) for t, v, h, k, p in self._ecouter(vues)], m * self.PAS
            tout = self._souffler(entendu)
            for c in self.couches:
                tout += self._chanter(c, entendu)[:, None] * c["cote"]
            voix = self.brut[self.N:self.N + n]  # ce qu'elle vient de dire
            tout += self._refleter(voix)
            tout *= self._retenir(voix, tout)[:, None]
            self._renvoyer(tout.mean(1) + .5 * voix)
            calme = np.interp(np.arange(n) / self.PAS, np.arange(m + 1) - .5, [1 - .8 * p for *_, p in [entendu[0], *entendu]])
            tout += self.futur[:n] * calme[:, None]
            self.futur = self.futur[n:]
            self.brut, self.fait = self.brut[n:], self.fait + n
            self.queue = np.concatenate([self.queue, tout])
        rendu, self.queue = self.queue[:attendu], self.queue[attendu:]
        if self.debut is not None:
            self.debut.append(rendu)
        return rendu

    def monter(self):
        """Une fois par idée, dès qu'on a de quoi : ses premiers instants joués à l'envers, une montée qui l'aspire jusqu'à son premier mot. None le reste du temps."""
        n = int(.38 * self.cadence)
        if self.debut is None or sum(map(len, self.debut)) < n:
            return None
        son, self.debut = np.concatenate(self.debut)[:n][::-1], None
        return son * (np.linspace(0, 1, n) ** 2.2 * np.clip((n - np.arange(n)) / (.012 * self.cadence), 0, 1))[:, None] * 1.3

    def _retenir(self, voix, tout):
        """Ce qu'il faut baisser pour qu'il reste derrière elle, d'après la dernière seconde, sans à-coup."""
        suite = [self.retenue]
        for sa_force, la_mienne in zip((voix.reshape(-1, self.PAS) ** 2).mean(1), (tout.reshape(-1, 2 * self.PAS) ** 2).mean(1)):
            self.energies = [e + .02 * (n - e) for e, n in zip(self.energies, (sa_force, la_mienne))]
            suite.append(min(1.0, self.PLAFOND * (self.energies[0] / self.energies[1]) ** .5))
        self.retenue = suite[-1]
        return np.interp(np.arange(1, len(voix) + 1) / self.PAS, np.arange(len(suite)), suite)

    def _refleter(self, voix):
        """Deux copies si proches qu'elles se fondent dans la voix en un timbre un peu métallique, qui bouge lentement : l'une à gauche, l'autre à droite."""
        tout, debut = np.concatenate([self.pres, voix]), len(self.pres)
        quand, places = (self.fait + np.arange(len(voix))) / self.cadence, np.arange(len(voix)) + debut
        retard = (.0047 + .0014 * np.sin(2 * np.pi * .27 * quand)) * self.cadence
        copie = lambda fois: np.interp(places - fois * retard, np.arange(len(tout)), tout)
        self.pres = tout[-debut:]
        return self.r["reflet"] * 10 ** (self.retrait / 20) * np.stack([copie(1), -.75 * copie(2.3)], 1)

    def _renvoyer(self, son):
        """Pose les échos de ce bout plus loin, chacun de son côté."""
        doux = np.convolve(np.concatenate([self.avant, son]), self.voile, "valid")
        self.avant = np.concatenate([self.avant, son])[-len(self.avant):]
        self.futur = np.concatenate([self.futur, np.zeros((max(0, len(son) + self.traine_max - len(self.futur)), 2))])  # une idée peut arriver entière, aussi longue soit-elle
        for quand, cote, force in self.r["echos"]:
            a = int(quand * self.cadence)
            self.futur[a:a + len(doux)] += doux[:, None] * (10 ** ((force + self.retrait) / 20) * np.array((np.cos((cote + 1) * np.pi / 4), np.sin((cote + 1) * np.pi / 4))))


def bruit(son, cadence, graine=0):
    """Un de ses petits bruits, en stéréo, qui saute sur place. Même durée et même attaque : il tombe toujours pile sur son geste."""
    hasard, rendu, pas = random.Random(graine), .7 * son + .42 * _casse(son, 7), int(.03 * cadence)
    force, saute = np.ones(len(son)), rendu.copy()
    for a in range(int(.045 * cadence), len(son) - pas, pas):
        sort = hasard.random()
        if sort < .3:
            force[a:a + pas] = .18
        elif sort < .55:
            saute[a:a + pas] = saute[a - pas:a]  # le même instant, deux fois
    n = int(.004 * cadence) | 1
    force = np.convolve(np.pad(force, n // 2, "edge"), np.hanning(n + 2)[1:-1] / np.hanning(n + 2).sum(), "valid")
    ecart = int(.008 * cadence)
    saute[:, 1] = .55 * saute[:, 1] + .6 * np.pad(saute[:, 1], (ecart, 0))[:len(son)]  # la droite se dédouble, comme ses couleurs
    return saute * force[:, None]
