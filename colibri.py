"""Colibrì : un cerveau de 35 milliards de paramètres sur une carte de 8 Go. Les morceaux les plus utiles vont sur la carte, les autres en mémoire.
Il attend en secours, hors jeu : pour agir dans les fenêtres quand NVIDIA ne répond pas ou n'a pas le droit de voir, et pour parler si Qwen est en panne.
Il parle le langage d'OpenAI, sur ce PC seulement ; ici, on le fait passer pour Ollama, que le reste du programme connaît.
Moteur : JustVugg/colibri 2.4.0 (Apache 2.0). Modèle : Qwen4-35B-A3B (Apache 2.0), réduit par ISTA-DASLab."""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

import memoire

DOSSIER, NOM, PORT = Path(r"C:\Colibri"), "colibri", 8017
ADRESSE = f"http://127.0.0.1:{PORT}/v1/"
# Mesuré le 25/12/2026 sur une RTX 3070 et 32 Go. Avec 6 Go de réserve au lieu de 12, une image d'écran se lit en 24 s au lieu de 3.
REGLAGES = ["--ram", "8", "--vram", "6.5", "--ctx", "8192", "--gpu", "0", "--port", str(PORT), "--model-id", NOM]
RESERVE = {"COLI_CUDA_CHAIN_POOL_GB": "12"}
CARTE_LIBRE, MEMOIRE_LIBRE = 5500, 19e9  # Mo sur la carte et octets de mémoire, sans quoi il ferait ramer tout le PC. Sans jeu, il reste 5 800 à 6 200 Mo sur 8 Go une fois Qwen parti
RELAIS, OUBLI, PENURIE = 600, 3600, 1.5e9  # il se retire après dix minutes sans servir (une heure s'il a pris la place de Qwen), ou quand Windows manque de mémoire
_moteur, _verrou = None, threading.Lock()
_marche = None  # None tant qu'on ne sait pas : un moteur lancé avant un plantage peut tourner encore
_echec, _servi = -1e9, 0.0


def disponible():
    """Vrai s'il est installé chez Untel et qu'il ne l'a pas refusé."""
    return memoire.perso() and memoire.reglage("colibri") != "non" and (DOSSIER / "qwen4.colibri" / "config.json").exists()


def choisi():
    """Vrai s'il a pris la place de Qwen : « utilise Colibrì »."""
    return memoire.reglage("colibri") == "oui" and disponible()


def _repond():
    try:
        urllib.request.urlopen(ADRESSE + "models", timeout=1).close()
        return True
    except OSError:
        return False


def pret():
    """Vrai s'il tourne : il a alors la carte, et c'est lui qui répond à tout."""
    global _marche, _servi
    if not disponible():
        return False
    if _marche is None:
        _marche, _servi = _repond(), time.monotonic()
    return _marche


def en_route():
    """Vrai pendant qu'il démarre : charger Qwen à ce moment-là les ferait ramer tous les deux."""
    return _verrou.locked()


def possible(rendus=0):
    """Vrai s'il tourne, ou s'il a la place de démarrer une fois rendus les Mo que Qwen occupe sur la carte."""
    return pret() or disponible() and time.monotonic() - _echec >= 300 and _place(rendus)


def _coli(*mots, **options):
    python = str(Path(sys.executable).with_name("python.exe"))
    return [python, "-s", "-E", "coli", *mots], dict(cwd=DOSSIER / "moteur", env=os.environ | RESERVE | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}, creationflags=subprocess.CREATE_NO_WINDOW, **options)


def carte_libre():
    """Les Mo libres sur la carte graphique ; 0 si on ne peut pas le savoir."""
    try:
        return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return 0


def _place(rendus=0):
    """Vrai si la carte et la mémoire sont assez libres. Un jeu réduit garde la carte : sans cela, on chargerait 16 Go par-dessus."""
    libre = carte_libre()
    return bool(libre) and libre + rendus >= CARTE_LIBRE and psutil.virtual_memory().available >= MEMOIRE_LIBRE


def demarrer(rendre_la_carte=lambda: None, attente=60):
    """Vrai quand il est prêt, en une vingtaine de secondes. Un échec n'est pas retenté avant cinq minutes : l'autre modèle prend la suite."""
    global _moteur, _marche, _echec, _servi
    with _verrou:
        if not disponible() or not pret() and time.monotonic() - _echec < 300:
            return False
        if _marche:
            return True
        rendre_la_carte()
        fin = time.monotonic() + 4  # la carte met un instant à se vider
        while not (libre := _place()) and time.monotonic() < fin:
            time.sleep(.5)
        if libre:
            with open(DOSSIER / "journal.log", "w", encoding="utf-8") as journal:
                commande, options = _coli("serve", "--model", str(DOSSIER / "qwen4.colibri"), *REGLAGES, stdin=subprocess.DEVNULL, stdout=journal, stderr=subprocess.STDOUT)
                _moteur = subprocess.Popen(commande, **options)
            fin = time.monotonic() + attente
            while time.monotonic() < fin and _moteur.poll() is None:
                if _repond():
                    _marche, _servi = True, time.monotonic()
                    return True
                time.sleep(.5)
            arreter(force=True)
        _echec = time.monotonic()
        return False


def arreter(force=False):
    """Rend la carte graphique et la mémoire : pour un jeu, quand on change de cerveau, et en quittant."""
    global _marche
    demarre = _moteur and _moteur.poll() is None  # il charge peut-être encore, sans répondre
    if not force and not demarre and (_marche is False or _marche is None and not _repond()):
        return
    _marche = False
    commande, options = _coli("stop", "--port", str(PORT), capture_output=True, timeout=30)
    try:
        subprocess.run(commande, **options)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if _moteur and _moteur.poll() is None:  # il n'a pas obéi : on ferme seulement ce qu'on a lancé
        for p in [*psutil.Process(_moteur.pid).children(recursive=True), _moteur]:
            try:
                p.kill()
            except psutil.Error:
                pass


def veiller():
    """Se retire quand il ne sert plus. Vrai s'il dépannait : Qwen peut reprendre sa place."""
    if _marche and (time.monotonic() - _servi > (OUBLI if choisi() else RELAIS) or psutil.virtual_memory().available < PENURIE):
        arreter()
        return not choisi()
    return False


def mots(reponse):
    """Les morceaux d'une réponse en flux, à mesure qu'ils arrivent ; vides pendant la réflexion. Aussi pour NVIDIA, qui parle le même langage."""
    for ligne in reponse:
        ligne = ligne.decode("utf-8", "replace").strip()
        if ligne.startswith("data:") and not ligne.endswith("[DONE]"):
            yield "".join((c.get("delta") or {}).get("content") or "" for c in json.loads(ligne[5:]).get("choices", []))


def _traduire(corps):
    """La demande écrite pour Ollama, dans la forme d'OpenAI. Son moteur refuse une forme imposée : si la consigne ne la décrit pas, on l'ajoute."""
    messages = [dict(m) for m in corps.get("messages") or [{"role": "user", "content": corps.get("prompt", "")}]]
    forme, dit = corps.get("format"), " ".join(m["content"] for m in messages)
    if isinstance(forme, dict) and not all(f'"{cle}"' in dit for cle in forme.get("required", [])):
        messages[-1]["content"] += "\n\nRéponds uniquement avec un objet JSON valide qui suit ce schéma, sans rien autour : " + json.dumps(forme, ensure_ascii=False)
    messages = [{"role": m["role"], "content": [*({"type": "image_url", "image_url": {"url": "data:image/png;base64," + i}} for i in m["images"]), {"type": "text", "text": m["content"]}] if m.get("images") else m["content"]} for m in messages]
    options, pense = corps.get("options", {}), bool(corps.get("think"))
    return {"model": NOM, "messages": messages, "max_tokens": options.get("num_predict", 700), "temperature": options.get("temperature", .2), "stream": True, "enable_thinking": pense, **({"reasoning_effort": "low"} if pense else {})}


def demander(corps, delai, arret=None):
    """La même réponse que celle d'Ollama. S'interrompt dès que `arret()` est vrai : fermer la connexion libère le moteur."""
    global _marche, _servi
    _servi, texte = time.monotonic(), ""
    if not corps.get("messages") and not corps.get("prompt"):
        return {}  # « charge le modèle » : il est déjà prêt
    requete = urllib.request.Request(ADRESSE + "chat/completions", json.dumps(_traduire(corps)).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=delai) as reponse:
            for mot in mots(reponse):
                if arret and arret():
                    raise RuntimeError("abandonné")
                texte += mot
    except urllib.error.URLError as e:
        if isinstance(e.reason, ConnectionRefusedError):
            _marche = False  # il s'est arrêté tout seul : la prochaine demande le relancera
        raise
    if corps.get("format") and (objet := re.search(r"\{.*\}", texte, re.S)):
        texte = objet[0]  # il l'entoure parfois de ```json
    return {"message": {"content": texte}, "response": texte}
