"""Démarre JARVIS sans aucune console, le relance s'il plante, et montre sa fenêtre s'il tourne déjà."""
import ctypes
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pywintypes
import win32api
import win32con
import win32event
import winerror

import colibri
import memoire
import mise_a_jour

ICI = Path(__file__).resolve().parent
PYTHON = str(Path(sys.executable).with_name("python.exe"))
OLLAMA = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama app.exe")
MONTRER = "JARVIS-Untel-montrer"  # même nom dans memoire.py


def lancer(script, journal):
    return subprocess.Popen([PYTHON, "-u", str(script)], cwd=ICI / "Workspace", stdin=subprocess.DEVNULL, stdout=journal, stderr=journal,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=subprocess.CREATE_NO_WINDOW)


def surveiller(script, journal, attente=5, stable=600):
    """Vrai quand le programme s'arrête normalement, faux après cinq plantages de suite. S'il a tenu dix minutes, le compte repart de zéro."""
    pannes = 0
    while pannes < 5:
        debut = time.monotonic()
        code = lancer(script, journal).wait()
        if code == 0:
            return True
        if code == mise_a_jour.RELANCE:
            continue
        if code == mise_a_jour.CODE_SORTIE:
            mise_a_jour.appliquer()
            continue
        if mise_a_jour.annuler():
            continue  # la nouvelle version plante : l'ancienne est revenue
        pannes = 1 if time.monotonic() - debut > stable else pannes + 1
        time.sleep(attente)
    return False


def ouvert(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    if memoire.PARTAGE:  # le Python livré ne doit rien prendre à un autre Python de ce PC
        os.environ["PYTHONNOUSERSITE"] = "1"
        for reglage in ("PYTHONHOME", "PYTHONPATH"):
            os.environ.pop(reglage, None)
    unique = win32event.CreateMutex(None, False, "JARVIS-partage")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        try:
            win32event.SetEvent(win32event.OpenEvent(win32con.EVENT_MODIFY_STATE, False, MONTRER))
        except pywintypes.error:
            pass  # il est encore en train de démarrer
        sys.exit()
    if not ouvert(11434) and os.path.exists(OLLAMA):
        subprocess.Popen([OLLAMA])
    mise_a_jour.annuler()  # le PC s'est éteint en pleine mise à jour
    if not memoire.reglage("nom_utilisateur"):
        subprocess.run([sys.executable, str(ICI / "premier_lancement.py")], cwd=ICI)
        if not memoire.reglage("nom_utilisateur"):
            sys.exit()  # accueil fermé avant la fin : il reviendra
    with open(ICI / "journal.log", "w", encoding="utf-8") as journal:
        try:
            fini = surveiller(ICI / "jarvis_vocal.py", journal)
        finally:
            if colibri.disponible():
                colibri.arreter(force=True)  # même s'il est encore en train de démarrer
    if not fini:
        ctypes.windll.user32.MessageBoxW(None, f"L'assistant s'est arrêté cinq fois de suite.\nLe détail est dans {ICI}\\journal.log", "JARVIS", 0x40010)
