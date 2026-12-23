"""Accord d'Untel avant une action sensible. Sans réponse, c'est non."""
import queue
import re
import threading
import unicodedata
from contextlib import closing

OUI = {"oui", "ok", "d'accord", "vas-y", "confirme", "autorise"}
NON = {"non", "annule", "stop", "refuse", "arrete", "tais-toi"}


def est_oui(texte):
    return _mot(texte) in OUI


def _mot(texte):
    sans_accent = "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z' -]", "", sans_accent.replace("’", "'")).strip(" -'")


class Accord:
    def __init__(self, montrer, cacher, dire, delai=60):
        self.montrer, self.cacher, self.dire, self.delai = montrer, cacher, dire, delai
        self._demande = None  # (file de réponse propre à la demande, accord vocal permis)
        self._tour = threading.Lock()  # une seule question à la fois, même si deux travaux en posent une

    @property
    def en_attente(self):
        return self._demande is not None

    def demander(self, question, detail="", vocal=False):
        """Vrai ou faux selon la réponse, None si personne ne répond."""
        with self._tour:
            return self._demander(question, detail, vocal)

    def _demander(self, question, detail, vocal):
        reponse = queue.Queue()
        self._demande = (reponse, vocal)
        try:
            self.montrer(question, detail, vocal)
            # Ne jamais prononcer « Jarvis oui » : sur haut-parleurs, le micro l'entendrait et donnerait l'accord.
            self.dire(question.rstrip(" .") + ". J'attends ta réponse.")
            return reponse.get(timeout=self.delai)
        except queue.Empty:
            return None
        finally:
            self._demande = None
            self.cacher()

    def repondre(self, texte, source):
        """Vrai si ce message a répondu à une demande en attente. Du code ne s'autorise que devant le PC."""
        demande, mot = self._demande, _mot(texte)
        if not demande:
            return False
        reponse, vocal = demande
        if mot in NON:
            reponse.put(False)
        elif mot in OUI and (source == "Texte" or (source in ("Micro", "Téléphone") and vocal)):
            reponse.put(True)
        else:
            return False
        return True


def executer_code(interpreter, demande, accord):
    """Fait travailler Open Interpreter ; chaque bloc de code attend un accord."""
    interpreter.auto_run = False  # sinon il exécute sans jamais envoyer de demande de confirmation
    texte = ""
    with closing(interpreter.chat(demande, display=False, stream=True)) as flux:
        for bloc in flux:
            if bloc.get("type") == "confirmation":
                code = bloc["content"]
                if not accord(f"Je veux exécuter ce code {code['format']}.", code["content"]):
                    return "D'accord, je n'exécute rien."  # fermer le flux empêche l'exécution
            elif bloc.get("role") == "assistant" and bloc.get("type") == "message":
                texte = "" if bloc.get("start") else texte + bloc.get("content", "")
    return texte.strip()
