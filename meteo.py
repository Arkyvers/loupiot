"""La météo, gratuite et sans compte, par Open-Meteo.com (CC BY 4.0, lieux GeoNames). Seule la position approchée de la ville est envoyée."""
import json
import re
import time
import urllib.request
from datetime import date, timedelta
from urllib.parse import urlencode

import memoire
from Workspace.assistant_local import normaliser

SOURCE = "Météo : Open-Meteo.com, lieux : GeoNames"
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
CIEL = ((0, "grand soleil"), (2, "quelques nuages"), (3, "ciel couvert"), (48, "brouillard"), (57, "bruine"), (67, "pluie"), (77, "neige"), (82, "averses"), (86, "averses de neige"), (99, "orages"))
DEMANDE = re.compile(r"\bmeteo\b|\b(?:quel temps|quel temps il|combien il) (?:fait|fera|va)|\bil (?:fait|fera|va faire) (?:quel temps|combien (?:dehors|demain))|\b(?:il |est ce qu'il )?(?:pleut|neige)\b(?! dans)|\bquoi comme temps\b|\bquel temps on a\b|\bil va faire (?:froid|chaud|beau)|\bva t[ -]il faire (?:beau|froid|chaud)|\b(?:va|fait)[ -](?:t[ -]il |il )?(?:pleuvoir|neiger|beau|froid|chaud)\b|\bil (?:va|fait) (?:pleuvoir|neiger|beau|froid|chaud)\b|\b(?:un|mon) parapluie\b")
SUITE = re.compile(r"(?:et|sinon) (?:pour )?(?=(?:apres demain|demain|ce week ?end|" + "|".join(JOURS) + r")\b|(?:a|sur) (?!(?:midi|minuit|quel|quoi|la|le|ton|ta|mon|ma|toi|moi|part)\b)[a-z])")
VILLE = re.compile(r"(?:(?:j['’]habite|je vis) (?:à|a)|ma ville(?: est| c['’]est)(?: à)?) ([^\W\d_][\w' -]{1,40})", re.I)
_recu = {}  # (latitude, longitude) : (moment, prévisions)


def _lire(service, **choix):
    if memoire.reglage("prive") == "oui":
        raise PermissionError
    requete = urllib.request.Request(f"https://{service}?{urlencode(choix)}", headers={"User-Agent": "assistant-local"})
    with urllib.request.urlopen(requete, timeout=10) as reponse:
        return json.loads(reponse.read(300_000))


def trouver(ville):
    """(nom, latitude, longitude) ou None. Deux décimales suffisent : environ un kilomètre."""
    lieux = _lire("geocoding-api.open-meteo.com/v1/search", name=ville, count=1, language="fr").get("results")
    return lieux and (lieux[0]["name"], round(lieux[0]["latitude"], 2), round(lieux[0]["longitude"], 2))


def _previsions(latitude, longitude):
    moment, connu = _recu.get((latitude, longitude), (-1e9, None))
    if time.monotonic() - moment > 1800:
        connu = _lire("api.open-meteo.com/v1/forecast", latitude=latitude, longitude=longitude, timezone="auto", forecast_days=8, current="temperature_2m,weather_code",
                      daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max")
        _recu[latitude, longitude] = time.monotonic(), connu
    return connu


def _ciel(code):
    return next(nom for limite, nom in CIEL if code <= limite)


def quel_jour(cmd, aujourdhui):
    """Le nombre de jours d'ici là : « demain », « samedi », « ce week-end »."""
    if "apres demain" in cmd:
        return 2
    if "demain" in cmd:
        return 1
    nom = "samedi" if re.search(r"week ?end", cmd) else next((j for j in JOURS if j in cmd), None)
    return (JOURS.index(nom) - aujourdhui.weekday()) % 7 if nom else 0


def decrire(lieu, dans, aujourdhui):
    nom, latitude, longitude = lieu
    tout = _previsions(latitude, longitude)
    j = {cle: valeurs[dans] for cle, valeurs in tout["daily"].items()}
    quand = ("aujourd'hui", "demain", "après-demain")[dans] if dans < 3 else JOURS[(aujourdhui + timedelta(days=dans)).weekday()]
    pluie, vent = j["precipitation_probability_max"] or 0, j["wind_speed_10m_max"] or 0
    return " ".join(filter(None, [
        f"À {nom}, il fait {round(tout['current']['temperature_2m'])} degrés, {_ciel(tout['current']['weather_code'])}." if not dans else "",
        f"{quand.capitalize()}{'' if not dans else f' à {nom}'} : {_ciel(j['weather_code'])}, de {round(j['temperature_2m_min'])} à {round(j['temperature_2m_max'])} degrés.",
        f"Prends un parapluie : {pluie} pour cent de risque de pluie." if pluie >= 50 else "",
        f"Du vent jusqu'à {round(vent)} kilomètres heure." if vent >= 50 else ""]))


def dire(ville="", dans=0, aujourdhui=None):
    """La phrase à dire. Sans ville, celle de l'utilisateur."""
    try:
        lieu = trouver(ville) if ville else json.loads(memoire.reglage("ville") or "null")
        if not lieu:
            return f"Je ne trouve pas {ville}." if ville else "Je ne sais pas où tu habites. Dis « ma ville est Nantes », avec la tienne."
        return decrire(lieu, max(0, min(7, dans)), aujourdhui or date.today())
    except PermissionError:
        return "En mode privé, je ne vais pas chercher la météo sur Internet."
    except (OSError, ValueError, KeyError, IndexError, TypeError, StopIteration) as e:
        print("Météo :", type(e).__name__)
        return "Je n'arrive pas à avoir la météo."


def commander(ordre, aujourdhui=None, avant=""):
    """« Quel temps fera-t-il demain à Lyon ? », « ma ville est Nantes », « et après-demain ? » quand `avant`, sa dernière phrase, parlait du temps. None : ce n'est pas une demande de météo."""
    if "degrés" in avant and len(ordre.split()) < 6 and (suite := SUITE.match(normaliser(ordre).replace("-", " "))):
        ordre = "quel temps fera-t-il " + ordre[suite.end():]
    aujourdhui, phrase = aujourdhui or date.today(), ordre.strip(" .!?")
    if chez := VILLE.fullmatch(phrase):
        try:
            lieu = trouver(chez[1])
        except (OSError, ValueError, KeyError):
            return "Je n'arrive pas à vérifier cette ville. Réessaie avec Internet."
        if not lieu:
            return f"Je ne trouve pas {chez[1]}."
        memoire.regler("ville", json.dumps(lieu))
        return f"D'accord, la météo sera celle de {lieu[0]}."
    cmd = normaliser(ordre).replace("-", " ")
    if len(cmd) > 90 or not DEMANDE.search(cmd):
        return None
    sans_jour = re.sub(r"\b(?:après[- ]demain|demain|aujourd['’]hui|ce (?:soir|matin|week[- ]?end)|(?:" + "|".join(JOURS) + r")(?: prochain)?)\b", "", phrase, flags=re.I).strip()
    ville = re.search(r"\b(?:à|a|sur|pour) ([^\W\d_][\w' -]{1,40})$", sans_jour, re.I)
    return dire(ville[1] if ville and not re.match(r"(?:la|le|mon|ma|il)\b", ville[1], re.I) else "", quel_jour(cmd, aujourdhui), aujourdhui)


def briefing():
    """Une phrase pour le matin, ou rien : la météo ne doit jamais empêcher le briefing."""
    if not memoire.reglage("ville") or memoire.reglage("prive") == "oui":
        return ""
    phrase = dire()
    return "" if phrase.startswith("Je n'arrive pas") else phrase
