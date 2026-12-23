"""Copie quotidienne de la mémoire et du programme sur l'autre disque. Les quatorze dernières sont gardées."""
import re
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from Workspace import assistant_local

SOURCE = Path(__file__).resolve().parent
CIBLE = Path.home() / "Loupiot-Sauvegardes"  # disque C, alors que JARVIS vit sur D
FICHIERS = ("*.py", "*.bat", "Workspace/*.py", "Workspace/*.txt", "Workspace/GamingGuard/*.py", "Voix/caractere.txt", "Donnees/courriers/*.jpg")


def copies(cible=CIBLE):
    """Nos copies seulement, de la plus ancienne à la plus récente : un autre fichier rangé là n'est jamais touché."""
    return sorted(f for f in cible.iterdir() if re.fullmatch(r"jarvis-\d{4}-\d\d-\d\d\.zip", f.name)) if cible.is_dir() else []


def sauvegarder(maintenant, source=SOURCE, cible=CIBLE):
    cible.mkdir(parents=True, exist_ok=True)
    fichier = cible / f"jarvis-{maintenant:%Y-%m-%d}.zip"
    provisoire = fichier.with_suffix(".partiel")
    with tempfile.TemporaryDirectory() as dossier, zipfile.ZipFile(provisoire, "w", zipfile.ZIP_DEFLATED) as archive:
        copie = Path(dossier) / "base.sqlite3"
        with closing(assistant_local.ouvrir()) as base, closing(sqlite3.connect(copie)) as double:
            base.backup(double)  # copie cohérente, même pendant une écriture
        archive.write(copie, assistant_local.DB.name)
        for motif in FICHIERS:
            for chemin in source.glob(motif):
                archive.write(chemin, chemin.relative_to(source))
    provisoire.replace(fichier)
    for ancienne in copies(cible)[:-14]:
        ancienne.unlink()
    return fichier
