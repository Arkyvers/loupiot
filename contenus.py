"""Ce que JARVIS peut montrer : vidéos YouTube, images libres d'Openverse, étapes, comparatifs, minuteur."""
import json
import re
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import memoire
from Workspace.assistant_local import nombre, normaliser

IMAGES = Path(tempfile.gettempdir()) / "Loupiot-images"
SITES = {"api.openverse.org", "i.ytimg.com"}  # les seuls d'où une image est téléchargée


def telecharger(url, limite=6_000_000, **entetes):
    requete = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (assistant local)", **entetes})
    with urllib.request.urlopen(requete, timeout=12) as reponse:
        return reponse.read(limite)


def _image(url, nom):
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in SITES:
        raise ValueError("Site d'image non prévu")
    IMAGES.mkdir(exist_ok=True)
    for vieille in IMAGES.iterdir():  # rien ne s'accumule : une journée suffit
        if vieille.stat().st_mtime < time.time() - 86400:
            vieille.unlink(missing_ok=True)
    fichier = IMAGES / nom
    fichier.write_bytes(telecharger(url))
    return str(fichier)


def _videos(objet):
    if isinstance(objet, dict):
        if "videoRenderer" in objet:
            yield objet["videoRenderer"]
        for valeur in objet.values():
            yield from _videos(valeur)
    elif isinstance(objet, list):
        for valeur in objet:
            yield from _videos(valeur)


def video(recherche):
    # shortcut: lit la page de résultats de YouTube, à remplacer par leur service officiel (clé gratuite) si elle change
    page = telecharger("https://www.youtube.com/results?" + urlencode({"search_query": recherche, "hl": "fr", "gl": "FR"}), Cookie="SOCS=CAI").decode("utf-8", "replace")
    donnees = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    for v in _videos(json.loads(donnees[1]) if donnees else {}):
        duree = v.get("lengthText", {}).get("simpleText")
        if duree and re.fullmatch(r"[\w-]{11}", v.get("videoId", "")):  # sans durée, c'est un direct
            return {"forme": "video", "titre": v["title"]["runs"][0]["text"], "id": v["videoId"], "duree": duree,
                    "chaine": v.get("ownerText", {}).get("runs", [{}])[0].get("text", ""), "vignette": _image(f"https://i.ytimg.com/vi/{v['videoId']}/hqdefault.jpg", v["videoId"] + ".jpg")}
    return None


def images(recherche, titre):
    """Des images libres de droits, avec leur auteur."""
    trouvees = json.loads(telecharger("https://api.openverse.org/v1/images/?" + urlencode({"q": recherche, "page_size": 6, "mature": "false"})))["results"]

    def prendre(image):
        try:
            return _image(image["thumbnail"], re.sub(r"[^\w-]", "", image["id"]) + ".jpg"), image
        except (OSError, ValueError, KeyError):
            return None
    with ThreadPoolExecutor(6) as fils:
        prises = [p for p in fils.map(prendre, trouvees) if p][:3]
    if not prises:
        return None
    premiere = prises[0][1]
    source = premiere.get("foreign_landing_url") or ""
    return {"forme": "images", "titre": titre, "images": [p[0] for p in prises], "source": source if source.startswith("https://") else "https://openverse.org",
            "credit": "Via Openverse. " + " ; ".join(f"{(i.get('creator') or 'auteur inconnu')[:30]}, {i.get('license', '').upper()} {i.get('license_version') or ''}".strip() for _, i in prises)}


def preparer(action):
    """Le contenu d'une carte, ou une phrase qui dit pourquoi il n'y en a pas. Les valeurs viennent d'un modèle : tout est borné."""
    forme, titre = action.get("forme"), " ".join(str(action.get("texte") or "").split())[:80]
    elements = [e for e in action.get("elements") or [] if isinstance(e, (str, dict))][:24 if forme == "texte" else 8] if isinstance(action.get("elements"), list) else []
    if forme in ("video", "images"):
        if memoire.reglage("prive") == "oui":
            return "En mode privé, je ne vais pas chercher ça sur Internet."
        try:
            carte = titre and (video(titre) if forme == "video" else images(str(action.get("recherche") or titre)[:80], titre))
        except (OSError, ValueError, KeyError, IndexError) as e:
            print("Contenu :", type(e).__name__, e)
            carte = None
        return carte or "Je n'ai rien trouvé à te montrer là-dessus."
    if forme == "etapes" and (etapes := [e.strip()[:140] for e in elements if isinstance(e, str) and e.strip()]):
        return {"forme": "etapes", "titre": titre, "etapes": etapes}
    if forme == "comparatif":
        colonnes = [{"nom": str(e.get("nom", ""))[:30], "points": [str(p)[:60] for p in e.get("points", [])[:5]], "choix": e.get("choix") is True}
                    for e in elements if isinstance(e, dict) and isinstance(e.get("points", []), list)][:3]
        if len(colonnes) > 1:
            return {"forme": "comparatif", "titre": titre, "colonnes": colonnes}
    if forme == "minuteur" and isinstance(action.get("secondes"), int) and 0 < action["secondes"] <= 86400:
        return {"forme": "minuteur", "titre": titre or "Minuteur", "secondes": action["secondes"]}
    if forme == "texte" and (texte := "\n".join(e for e in elements if isinstance(e, str))[:1600]):
        return {"forme": "texte", "titre": titre, "texte": texte, "copier": True}
    return "Je n'ai pas réussi à préparer cet affichage."


def minuteur(ordre):
    """« Minuteur 10 minutes », compris sans Internet."""
    m = re.fullmatch(r"(?:jarvis\W+)?(?:tu peux |peux tu )?(?:(?:me )?(?:me[ts]s?|mettre|lancer?|demarrer?|fais|faire)(?: moi)? )?(?:(?:un |le )?(?:minuteur|timer|chrono(?:metre)?|compte a rebours|compte)(?: (?:de|pour))? )?(\w+) (secondes?|sec|minutes?|min|heures?)(?: (?:de|au) (?:minuteur|timer|chrono))?(?: s'il (?:te|vous) plait| stp)?",
                     normaliser(ordre).replace("-", " ").strip(" .!?"))
    if m and not re.search(r"minuteur|timer|chrono|\bcompte\b", normaliser(ordre)):
        return None
    secondes = m and nombre(m[1]) * {"s": 1, "m": 60, "h": 3600}[m[2][0]]
    return {"type": "montrer", "forme": "minuteur", "secondes": secondes} if secondes else None
