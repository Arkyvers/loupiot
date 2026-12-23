"""Collecte les nouveautés scientifiques, techniques et GitHub depuis des flux publics."""
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

SOURCES = [
    ("astronomie", "NASA", "https://www.nasa.gov/feed/"),
    ("astronomie", "ESA", "https://www.esa.int/rssfeed/Our_Activities/Space_Science"),
    ("astronomie", "Ciel & Espace", "https://www.cieletespace.fr/rss.xml"),
    ("astronomie", "Phys.org astronomie", "https://phys.org/rss-feed/space-news/astronomy/"),
    ("quantique", "Phys.org quantique", "https://phys.org/rss-feed/physics-news/quantum-physics/"),
    ("quantique", "Nature quantique", "https://www.nature.com/subjects/quantum-physics.rss"),
    ("science", "Quanta Magazine", "https://www.quantamagazine.org/feed/"),
    ("science", "CNRS Le Journal", "https://lejournal.cnrs.fr/rss"),
    ("science", "Futura", "https://www.futura-sciences.com/rss/actualites.xml"),
    ("informatique", "Hugging Face", "https://huggingface.co/blog/feed.xml"),
    ("informatique", "GitHub Blog", "https://github.blog/feed/"),
    ("technologie", "MIT Technology Review", "https://www.technologyreview.com/feed/"),
    ("technologie", "Numerama", "https://www.numerama.com/feed/"),
]
# Pour la version sans cerveau en ligne : des titres lus mot pour mot, donc en français seulement.
FRANCAIS = [
    ("france", "RFI", "https://www.rfi.fr/fr/france/rss"), ("france", "France 24", "https://www.france24.com/fr/france/rss"), ("monde", "RFI", "https://www.rfi.fr/fr/monde/rss"), ("monde", "Euronews", "https://fr.euronews.com/rss"),
    ("sport", "RFI Sports", "https://www.rfi.fr/fr/sports/rss"), ("culture", "RFI Culture", "https://www.rfi.fr/fr/culture/rss"), ("astronomie", "Ciel & Espace", "https://www.cieletespace.fr/rss.xml"),
    ("science", "Futura", "https://www.futura-sciences.com/rss/actualites.xml"), ("science", "CNRS Le Journal", "https://lejournal.cnrs.fr/rss"), ("science", "Sciences et Avenir", "https://www.sciencesetavenir.fr/rss.xml"),
    ("technologie", "Numerama", "https://www.numerama.com/feed/"), ("informatique", "Next", "https://next.ink/feed/"),
]
SUJETS = (("france", r"france|francais|politique|gouvernement"), ("monde", r"monde|international|etranger|guerre|europe"), ("sport", r"sport|foot|rugby|tennis|match"), ("culture", r"culture|cinema|film|musique|livre"),
          ("astronomie", r"espace|astronomie|etoile|fusee|planete"), ("science", r"scien|sante|nature|climat|recherche"), ("technologie", r"tech|numerique|internet|\bia\b|jeux"), ("informatique", r"informatique|ordinateur|logiciel|securite|github"))
GITHUB = "https://api.github.com/search/repositories?q=created:%3E{}&sort=stars&order=desc&per_page=10"


def _texte(brut):
    """Sans balises ni entités. Le HTML des flux est souvent encodé deux fois."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", html.unescape(brut or ""))).split())


def _date(brut):
    try:
        date = parsedate_to_datetime(brut) if "," in brut else datetime.fromisoformat(brut)
    except (TypeError, ValueError):
        return None
    return (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def lire_flux(xml, theme, source):
    if b"<!ENTITY" in xml:  # des entités imbriquées peuvent saturer la mémoire
        return []
    try:
        racine = ET.fromstring(xml)
    except ET.ParseError:
        return []
    articles = []
    for bloc in racine.iter():
        if bloc.tag.rsplit("}")[-1] not in ("item", "entry"):
            continue
        champs = {}
        for enfant in bloc:
            nom = enfant.tag.rsplit("}")[-1]
            if nom == "link" and enfant.get("rel", "alternate") != "alternate":
                continue
            champs.setdefault(nom, (enfant.get("href") if nom == "link" else None) or "".join(enfant.itertext()).strip())
        titre, lien = _texte(champs.get("title")), champs.get("link", "")
        if titre and lien.startswith(("http://", "https://")):
            resume = _texte(champs.get("description") or champs.get("summary"))
            resume = resume if len(resume) <= 500 else resume[:501].rsplit(" ", 1)[0]
            date = next((champs[c] for c in ("pubDate", "date", "published", "updated") if champs.get(c)), None)
            articles.append(dict(theme=theme, source=source, titre=titre, resume=resume, lien=lien, date=_date(date)))
    return articles


def lire_github(donnees):
    return [dict(theme="github", source="GitHub", titre=d["full_name"], lien=d["html_url"], date=_date(d["created_at"]),
                 resume=f"{_texte(d['description'])[:400] or 'Sans description'} ({d['language'] or 'langage non précisé'}, {d['stargazers_count']} étoiles)")
            for d in donnees["items"]]


def telecharger(url, delai=12, limite=2_000_000):
    requete = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; lecteur RSS)"})
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        return reponse.read(limite)


def collecter(jours=3, maintenant=None, telecharger=telecharger, en_francais=False, theme=""):
    """(articles récents, noms des sources en panne). `theme`, sans accent, choisit les sources qui en parlent."""
    voulus = {nom for nom, motif in SUJETS if re.search(motif, theme)}
    sources = FRANCAIS if en_francais else [*SOURCES, *(f for f in FRANCAIS[:6] if f[0] in voulus)]
    if voulus and en_francais:
        sources = [s for s in sources if s[0] in voulus]
    maintenant = maintenant or datetime.now(timezone.utc)
    limite, tres_vieux = maintenant - timedelta(days=jours), datetime.min.replace(tzinfo=timezone.utc)

    def lire(source):
        theme, nom, url = source
        try:
            contenu = telecharger(url)
            if theme == "github":
                return nom, lire_github(json.loads(contenu))
            recents = [a for a in lire_flux(contenu, theme, nom) if not a["date"] or a["date"] >= limite]
            return nom, sorted(recents, key=lambda a: a["date"] or tres_vieux, reverse=True)[:6]
        except Exception:
            return nom, None

    depots = ("github", "GitHub", GITHUB.format((maintenant - timedelta(days=14)).date()))
    with ThreadPoolExecutor(8) as fils:
        resultats = list(fils.map(lire, sources if en_francais else [*sources, depots]))
    uniques = {}
    for _, articles in resultats:
        for article in articles or []:
            uniques.setdefault(article["lien"], article)
    return (sorted(uniques.values(), key=lambda a: a["date"] or tres_vieux, reverse=True), [nom for nom, articles in resultats if articles is None])


ANNONCES = re.compile(r"^(?:journal|le journal|revue de presse|edito|podcast|video|direct|en direct|replay|l'invite|promo|bon plan|soldes|a decouvrir|newsletter)\b", re.I)


def varier(articles, combien):
    """Un article par thème d'abord, puis un second tour, sans les émissions ni les publicités."""
    from Workspace.assistant_local import normaliser
    propres = [a for a in articles if not ANNONCES.match(normaliser(a["titre"])) and len(a["titre"]) > 25]
    par_theme = {theme: [] for theme, *_ in FRANCAIS}  # la France et le monde d'abord
    for a in propres:
        par_theme.setdefault(a["theme"], []).append(a)
    return [liste[rang] for rang in range(combien) for liste in par_theme.values() if rang < len(liste)][:combien]
