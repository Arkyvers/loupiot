"""Les mises à jour de la version partagée : signées par son auteur, installées après accord, annulées si la nouvelle version plante.
Déroulé : chercher, telecharger, puis le lanceur appelle appliquer ; au bout d'une minute de marche, confirmer ; sinon annuler."""
import hashlib
import io
import json
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path

import memoire

ICI = Path(__file__).resolve().parent
CODE_SORTIE = 75  # JARVIS s'arrête avec ce code pour laisser le lanceur remplacer ses fichiers
RELANCE = 76  # « redémarre-toi » : un lanceur d'avant cette version le prend pour une panne et la relance aussi, cinq secondes plus tard
FICHIER = re.compile(r"(?:Workspace/(?:GamingGuard/)?)?[\w-]+\.(?:pyw?|txt)|VERSION_PARTAGEE")  # jamais Python, la mémoire ni un autre dossier
RESERVES = {"amis_discord.txt", "vision_live.txt"}  # à l'utilisateur
SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")  # en-tête normalisé d'une signature RSA de type PKCS#1 v1.5
TAILLE_MAX = 20_000_000


def installee():
    """La version, l'adresse des mises à jour, la clé publique de l'auteur et le socle (Python et ses composants)."""
    return json.loads((ICI / "VERSION_PARTAGEE").read_text(encoding="utf-8"))


def signature_valide(message, signature, cle):
    module = int(cle, 16)
    longueur = (module.bit_length() + 7) // 8
    fin = b"\0" + SHA256 + hashlib.sha256(message).digest()
    attendu = b"\0\1" + b"\xff" * (longueur - 2 - len(fin)) + fin
    return len(signature) == longueur and pow(int.from_bytes(signature), 65537, module).to_bytes(longueur) == attendu


def _lire(url, limite):
    if not url.startswith("https://"):
        raise ValueError("adresse non chiffrée")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "JARVIS"}), timeout=20) as reponse:
        contenu = reponse.read(limite + 1)
    if len(contenu) > limite:
        raise ValueError("fichier trop gros")
    return contenu


def chercher():
    """L'annonce signée d'une version plus récente, ou None. Aucune information n'est envoyée."""
    if not memoire.PARTAGE or memoire.reglage("prive") == "oui":
        return None
    moi = installee()
    if not moi["adresse"]:
        return None
    annonce = _lire(moi["adresse"] + "version.json", 100_000)
    if not signature_valide(annonce, _lire(moi["adresse"] + "version.sig", 2000), moi["cle"]):
        raise ValueError("signature refusée")
    annonce = json.loads(annonce)
    if annonce["version"] <= moi["version"]:
        return None
    return {**annonce, "complete": annonce["socle"] != moi["socle"]}  # complète : l'installateur entier est nécessaire


def telecharger(annonce):
    """Range les nouveaux fichiers à côté des anciens, après avoir tout vérifié."""
    contenu = _lire(installee()["adresse"] + f"maj-{int(annonce['version'])}.zip", TAILLE_MAX)
    if hashlib.sha256(contenu).hexdigest() != annonce["sha256"]:
        raise ValueError("paquet différent de l'annonce")
    pret = ICI / "MiseAJour" / "pret"
    shutil.rmtree(pret, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        if sum(i.file_size for i in archive.infolist()) > TAILLE_MAX or not all(FICHIER.fullmatch(n) and n not in RESERVES for n in archive.namelist()):
            raise ValueError("fichier inattendu dans le paquet")
        fichiers = {n: archive.read(n) for n in archive.namelist()}
    for nom, donnees in fichiers.items():
        if nom.endswith((".py", ".pyw")):
            compile(donnees, nom, "exec")
        (pret / nom).parent.mkdir(parents=True, exist_ok=True)
        (pret / nom).write_bytes(donnees)


def _suivi():
    return ICI / "MiseAJour" / "en_cours.json"


def appliquer():
    pret, avant = ICI / "MiseAJour" / "pret", ICI / "MiseAJour" / "avant"
    if not (pret / "VERSION_PARTAGEE").exists():
        return  # rien n'attend
    noms = [f.relative_to(pret).as_posix() for f in pret.rglob("*") if f.is_file()]
    shutil.rmtree(avant, ignore_errors=True)
    for nom in noms:
        if (ICI / nom).exists():
            (avant / nom).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ICI / nom, avant / nom)
    version = json.loads((pret / "VERSION_PARTAGEE").read_text(encoding="utf-8"))["version"]
    _suivi().write_text(json.dumps({"version": version, "nouveaux": [n for n in noms if not (avant / n).exists()]}), encoding="utf-8")
    try:
        for nom in noms:
            (ICI / nom).parent.mkdir(parents=True, exist_ok=True)
            (pret / nom).replace(ICI / nom)
    except OSError:
        annuler()


def annuler():
    """Remet l'ancienne version, et ne repropose plus celle qui a échoué. Faux s'il n'y a rien à annuler."""
    if not _suivi().exists():
        return False
    suivi, avant = json.loads(_suivi().read_text(encoding="utf-8")), ICI / "MiseAJour" / "avant"
    for f in [f for f in avant.rglob("*") if f.is_file()]:
        shutil.copy2(f, ICI / f.relative_to(avant))
    for nom in suivi["nouveaux"]:
        (ICI / nom).unlink(missing_ok=True)
    memoire.regler("maj_refusee", str(suivi["version"]))
    shutil.rmtree(ICI / "MiseAJour", ignore_errors=True)
    return True


def confirmer():
    """La nouvelle version tourne : l'ancienne ne sert plus. Vrai la première fois."""
    fini = _suivi().exists()
    shutil.rmtree(ICI / "MiseAJour", ignore_errors=True)
    return fini
