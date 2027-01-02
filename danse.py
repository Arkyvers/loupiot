"""Il danse sur la musique : ses yeux et sa lueur suivent ce que joue vraiment le PC (son.Sortie l'écoute déjà, pour ne pas confondre un ami sur Discord avec l'utilisateur). Rien n'est gardé ni envoyé.
De la musique, c'est un son qui dure et qui a un battement régulier ; quelqu'un qui parle dans une vidéo n'en a pas."""
import time

import numpy as np

CADENCE, PAS = 16000, 320  # le son de Sortie ; vingt millisecondes
BANDES = (40, 170), (170, 500), (500, 1400), (1400, 3200), (3200, 6500)
ASSEZ, LACHE = .34, .2  # la force du battement pour se mettre à danser, et pour s'arrêter


def battement(force):
    """De 0 à 1 : à quel point ces forces (une toutes les 20 ms) reviennent à intervalle régulier, entre 55 et 190 coups par minute."""
    coups = np.diff(np.log(np.asarray(force) + 1e-4)).clip(0)
    coups = np.convolve(coups, [.25, .5, .25], "same")
    coups -= coups.mean()
    plein = float(coups @ coups)
    if len(coups) < 200 or plein < 1e-6:
        return 0.0
    retards = np.array([float(coups[k:] @ coups[:-k]) / plein * len(coups) / (len(coups) - k) for k in range(8, 110)])
    return max(0.0, float(retards[8:].max() - np.median(np.abs(retards))))


class Danse:
    """`morceaux` : les (moment, son) de son.Sortie. `actualiser` s'appelle une fois par seconde, `lire` à chaque image."""
    def __init__(self, morceaux):
        self.morceaux, self.danse, self.haut, self.lisse, self.vu = morceaux, False, np.full(len(BANDES), 1e-3), np.zeros(len(BANDES)), 0.0
        fenetre, f = np.hanning(1024), np.fft.rfftfreq(1024, 1 / CADENCE)
        self.fenetre, self.bandes = fenetre.astype(np.float32), [(f >= a) & (f < b) for a, b in BANDES]

    def _dernier(self, duree, maintenant):
        """Le son des dernières secondes, silences compris."""
        son = np.zeros(int(duree * CADENCE), np.float32)
        for moment, bout in list(self.morceaux)[-int(duree * 120) - 20:]:
            a = int((moment - (maintenant - duree)) * CADENCE)
            g, d = max(0, a), min(len(son), a + len(bout))
            if g < d:
                son[g:d] += bout[g - a:d - a]
        return son

    def actualiser(self, silence=False, maintenant=None):
        """Faut-il danser ? `silence` : il parle, un appel est en cours ou l'utilisateur n'en veut pas."""
        if silence:
            self.danse = False
            return False
        son = self._dernier(7, maintenant or time.monotonic())
        force = np.sqrt((son[:len(son) // PAS * PAS].reshape(-1, PAS) ** 2).mean(1))
        present = float((force > .004).mean())
        self.danse = present > .8 and battement(force) > (LACHE if self.danse else ASSEZ)
        return self.danse

    def lire(self, maintenant=None):
        """Cinq forces de 0 à 1, des graves aux aigus, ou None s'il n'y a rien sur quoi danser."""
        if not self.danse:
            return None
        t = maintenant or time.monotonic()
        son = self._dernier(.064, t)
        spectre = np.abs(np.fft.rfft(son[-1024:] * self.fenetre, 1024))
        forces = np.array([spectre[b].mean() for b in self.bandes])
        self.haut = np.maximum(self.haut * .997, forces.clip(1e-3))  # chaque morceau a sa force : on se cale sur le sien
        vif = (forces / self.haut) ** 1.4
        self.lisse = np.where(vif > self.lisse, self.lisse + (vif - self.lisse) * .6, self.lisse + (vif - self.lisse) * .18)  # monte d'un coup, redescend en douceur
        return self.lisse
