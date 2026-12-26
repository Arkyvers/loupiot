"""Le lien entre JARVIS et cartes.py, le programme qui dessine les petites fenêtres."""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

COMMANDE = [sys.executable, "-u", str(Path(__file__).resolve().parent / "cartes.py")]


class Affichage:
    def __init__(self, geste):
        self.geste, self.programme, self.video, self.verrou = geste, None, None, threading.Lock()
        self.montree = 0, {}, 0.0  # (numéro, dernière carte, quand) : le téléphone la montre aussi
        self.lieu = lambda: None  # le coin de l'écran où sont ses yeux : ce qu'il montre s'ouvre là
        self.discret = lambda: False  # demandé au téléphone, tout se fait sans bruit dans une pièce peut-être vide

    def preparer(self):
        """Lance le programme s'il ne tourne pas : il attend ensuite, prêt à ouvrir une carte aussitôt."""
        if not self.programme or self.programme.poll() is not None:
            self.programme = subprocess.Popen(COMMANDE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
            threading.Thread(target=self._ecouter, args=(self.programme,), daemon=True).start()

    def _ecouter(self, programme):
        for ligne in programme.stdout:
            try:
                self.geste(json.loads(ligne))
            except Exception as e:
                print("Carte :", type(e).__name__, e)
        self.geste({"geste": "fermee"})

    def envoyer(self, **message):
        if self.discret():
            message["muette"] = True
        if lieu := self.lieu():
            message["lieu"] = lieu
        with self.verrou:
            for essai in range(2):
                self.preparer()
                try:
                    self.programme.stdin.write(json.dumps(message) + "\n")
                    self.programme.stdin.flush()
                    return
                except OSError:  # il vient de s'arrêter : un second essai avec un programme neuf
                    self.programme = None

    def montrer(self, carte):
        self.montree = self.montree[0] + 1, carte, time.monotonic()
        if carte["forme"] == "video":
            self.video = carte["id"]
        self.envoyer(carte=carte)
