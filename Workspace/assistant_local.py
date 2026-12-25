"""Compétences locales. Le module reste chargé entre deux rechargements de skills.py."""
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.request
from contextlib import closing
from datetime import datetime
from pathlib import Path

import psutil
import pyautogui

ROOT = Path(__file__).resolve().parent
DB = ROOT / "organisation.sqlite3"
NUMBERS = dict(zip("un deux trois quatre cinq six sept huit neuf dix onze douze".split(), range(1, 13)))
NUMBERS.update(une=1, quinze=15, vingt=20, trente=30, quarante=40, cinquante=50, soixante=60)


def normaliser(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if not unicodedata.combining(c)).replace("’", "'")


def nombre(value):
    return int(value) if re.fullmatch(r"[0-9]{1,9}", value) else NUMBERS.get(value, 0)


def ouvrir():
    """La base locale unique : notes et tâches ici, souvenirs et démarches dans memoire.py."""
    db = sqlite3.connect(DB, timeout=5)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS carnet (id INTEGER PRIMARY KEY, genre TEXT, texte TEXT, fini INTEGER DEFAULT 0, echeance TEXT, fini_le TEXT);
        CREATE TABLE IF NOT EXISTS echanges (id INTEGER PRIMARY KEY, moment TEXT, qui TEXT, texte TEXT);
        CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT);
        CREATE TABLE IF NOT EXISTS ordres (id INTEGER PRIMARY KEY, moment TEXT, genre TEXT, texte TEXT);
        CREATE TABLE IF NOT EXISTS presence (jour TEXT PRIMARY KEY, debut INTEGER, fin INTEGER);""")
    for colonne in {"echeance", "fini_le"} - {ligne[1] for ligne in db.execute("PRAGMA table_info(carnet)")}:
        db.execute(f"ALTER TABLE carnet ADD COLUMN {colonne} TEXT")
    return db


def carnet(kind, action, value=""):
    with closing(ouvrir()) as db, db:
        if action == "ajouter":
            if not value or len(value) > 500:
                return "Indique un texte de 1 à 500 caractères."
            row = db.execute("INSERT INTO carnet(genre,texte) VALUES (?,?)", (kind, value))
            return f"{kind.capitalize()} numéro {row.lastrowid} enregistrée."
        if action == "terminer":
            row = db.execute("UPDATE carnet SET fini=1, fini_le=date('now','localtime') WHERE genre='tâche' AND id=? AND fini=0",
                             (nombre(value),))
            return "Tâche terminée." if row.rowcount else "Aucune tâche active avec ce numéro."
        rows = db.execute("SELECT id,texte FROM carnet WHERE genre=? AND fini=0 ORDER BY id DESC",
                          (kind,)).fetchall()
        if action == "chercher":
            rows = [(i, s) for i, s in rows if value in normaliser(s)]
        if not rows:
            return f"Aucune {kind} trouvée."
        nom = kind if len(rows) == 1 else kind + "s"
        return f"{'Une' if len(rows) == 1 else len(rows)} {nom}. " + ". ".join(f"Numéro {i}, {s}" for i, s in rows[:5]) + "."


def duree(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return " ".join(f"{n} {unit}" for n, unit in [(h,"h"), (m,"min"), (s,"s")] if n) or "0 s"


def gpu():
    path = Path(os.environ["SystemRoot"]) / "System32" / "nvidia-smi.exe"
    output = subprocess.check_output(
        [str(path), "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
         "--format=csv,noheader,nounits"], timeout=4, creationflags=subprocess.CREATE_NO_WINDOW,
        text=True, stderr=subprocess.DEVNULL)
    lines = []
    for line in output.splitlines():
        name, temp, usage, used, total = line.split(", ")
        lines.append(f"{name}, {temp} degrés, charge {usage} %, mémoire vidéo {used} sur {total} Mo.")
    return " ".join(lines) or "Aucune carte détectée."


def modeles():
    with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=2) as response:
        names = [m["name"] for m in json.load(response)["models"]]
    return "Modèles chargés : " + ", ".join(names) if names else "Ollama en ligne, aucun modèle chargé."


def date_locale(now):
    jours = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
    mois = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
    return f"{jours[now.weekday()]} {now.day} {mois[now.month-1]} {now.year}"


def traiter(text, jeux):
    text = re.sub(r"^jarvis[\s,:]+", "", text.strip(), flags=re.I)
    cmd = " ".join(normaliser(text).strip(" .!?").split())
    for prefix, kind in [(r"(?:prends? une note|note que|note)", "note"),
                         (r"ajoute (?:une |la )?t[âa]che", "tâche")]:
        match = re.fullmatch(prefix + r"(?:\s*[:,]\s*|\s+)(.+)", text, re.I | re.S)
        if match:
            return carnet(kind, "ajouter", match[1].strip())
    if cmd in ("prends une note", "ajoute une tache"):
        return "Dicte le contenu à la suite de la commande, par exemple ajoute une tâche acheter du café."
    if cmd in ("mes notes", "lis mes notes", "mes taches", "liste mes taches", "lis mes taches"):
        return carnet("note" if cmd.endswith("notes") else "tâche", "liste")
    match = re.fullmatch(r"cherche dans mes (notes|taches) (.+)", cmd)
    if match:
        return carnet("note" if match[1] == "notes" else "tâche", "chercher", match[2])
    match = re.fullmatch(r"(?:termine|valide) (?:la )?tache (?:numero )?(\w+)", cmd)
    if match:
        return carnet("tâche", "terminer", match[1])
    now = datetime.now()
    if cmd in ("quelle heure est-il", "quelle heure est il", "donne moi l'heure", "donne-moi l'heure", "l'heure", "il est quelle heure", "quelle heure il est"):
        return now.strftime("Il est %H h %M.")
    if cmd in ("quel jour sommes-nous", "quel jour sommes nous", "date du jour", "quelle est la date", "quel jour on est", "on est quel jour", "quel jour est-on", "on est le combien"):
        return f"On est {date_locale(now)}."
    if cmd in ("bilan du jour", "briefing du jour"):
        return f"Bonjour Untel, {date_locale(now)}, {now:%H h %M}. Tes tâches. " + carnet("tâche", "liste")
    if cmd in ("etat du gpu", "temperature gpu", "temperature du gpu", "etat de la carte graphique"):
        return gpu()
    if cmd in ("etat ollama", "etat d'ollama", "modeles charges"):
        try:
            return modeles()
        except OSError:
            return "Ollama ne répond pas sur le port local 11434."
    if cmd in ("depuis quand le pc est allume", "temps de fonctionnement"):
        return "PC allumé depuis " + duree(time.time()-psutil.boot_time())
    if cmd in ("top processus", "qui consomme ma ram"):
        from .GamingGuard.monitor import processus
        return ", ".join(f"{name} {rss/2**20:.0f} Mo" for rss,name,_ in processus()[:5]) or "Aucune mesure."
    medias = {"pause musique": "pause", "reprends la musique": "lecture", "musique suivante": "suivante", "musique precedente": "precedente"}
    if cmd in medias:
        import machine  # ici, car machine.py se sert déjà de ce fichier
        return machine.commander_musique(medias[cmd])
    if cmd in ("choisis un jeu", "propose un jeu", "mes jeux steam"):
        titres = sorted(name for name, appid in jeux().items()
                        if str(appid) not in {"431960", "228980", "250820"}
                        and not name.lower().startswith("steam linux runtime"))
        if not titres:
            return "Aucun jeu Steam détecté."
        if cmd == "mes jeux steam":
            return f"{len(titres)} titres détectés. " + ", ".join(titres[:10])
        return "Je propose " + random.choice(titres)
    if cmd == "pile ou face":
        return random.choice(["Pile", "Face"])
    if cmd in ("lance un de", "lance le de"):
        return f"Résultat : {random.randint(1, 6)}."
    match = re.fullmatch(r"nombre (?:au hasard|aleatoire) entre (\d{1,8}) et (\d{1,8})", cmd)
    if match:
        return str(random.randint(*sorted([int(match[1]), int(match[2])])))
    return None


def executer(text, jeux):
    try:
        return traiter(text, jeux)
    except (OSError, sqlite3.Error, subprocess.SubprocessError, ValueError, KeyError,
            pyautogui.FailSafeException):
        return "Cette fonction locale est indisponible pour le moment."
