"""Les dates et les heures dites en français, comprises sans modèle : « demain à sept heures et demie », « dans un quart d'heure », « avant le 8 janvier »."""
import re
from datetime import datetime, timedelta

JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
MOIS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()
UNITES = {m: n for n, m in enumerate("zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split())} | {"une": 1}
DIZAINES = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
N = (r"(?:\d{1,4}|(?:" + "|".join(DIZAINES) + r")(?:[ -](?:et[ -])?(?:une?|deux|trois|quatre|cinq|six|sept|huit|neuf)\b)?|dix[ -](?:sept|huit|neuf)\b|(?:" + "|".join(sorted(UNITES, key=len, reverse=True)) + r")\b)")
FRACTION = r"et demie?|et quart|moins le quart"
HEURE = re.compile(rf"\b(?:a|vers|des|pour|avant|jusqu'a)? ?\b(?:(?P<h>{N}) ?(?:h(?=\d|\b)|heures?\b|:(?=\d\d))(?: ?(?P<m>{FRACTION}|moins {N}|{N}))?|(?P<nom>midi|minuit)(?: (?P<m2>{FRACTION}|moins {N}|{N}))?)(?: du (?P<p>matin|soir)| de l'apres[ -]midi)?")
RELATIF = re.compile(rf"\bdans (?:(?P<demi>une demi[ -]heure)|(?P<quart>(?:un|trois) quarts? d'heure)|(?P<n>{N}) ?(?P<u>secondes?|minutes?|min|heures?|h|jours?|semaines?|mois|ans?)\b(?: (?P<et>et demie?|et quart)| ?(?P<m>{N})(?: ?min(?:utes?)?\b)?(?! ?(?:h|heures?)\b))?)")
MOMENTS = {"matin": (9, 0), "midi": (12, 0), "apres midi": (15, 0), "soir": (19, 0), "nuit": (22, 0)}
JOUR = re.compile(rf"\b(?:(?:pour|des|avant|d'ici|jusqu'a|a partir d[eu']|le|ce|cet|cette|vers) ?)*(?:(?P<apres>apres[ -]demain)|(?P<demain>demain)|(?P<auj>aujourd'hui)|(?P<semaine>la semaine prochaine)|(?P<jour>{'|'.join(JOURS)})(?: prochain)?\b"
                  rf"|(?P<d>\d{{1,2}}(?:er)?|premier|{N}) (?P<mois>{'|'.join(MOIS)})\b(?: (?P<an>20\d\d))?|(?P<d2>\d{{1,2}})/(?P<m2>\d{{1,2}})(?:/(?P<an2>20\d\d))?)(?: (?:dans l')?(?P<moment>matin|midi|apres[ -]midi|soir)\b)?"
                  rf"|\b(?:ce|cet|cette) (?P<seul>matin|midi|apres[ -]midi|soir|nuit)\b")
QUANTIEME = re.compile(r"\b(?:avant |d'ici |pour |jusqu'au? )?le (\d{1,2})(?:er)?\b(?! ?(?:h\b|heures?|" + "|".join(MOIS) + r"|/|\d))")


def valeur(mot):
    """« vingt-deux » vaut 22."""
    if mot.isdigit():
        return int(mot)
    morceaux = [m for m in re.split(r"[ -]", mot) if m != "et"]
    return sum(DIZAINES.get(m, UNITES.get(m, 0)) for m in morceaux)


def _minutes(mot):
    if not mot:
        return 0
    fixes = {"et demi": 30, "et demie": 30, "et quart": 15, "moins le quart": -15}
    return fixes[mot] if mot in fixes else -valeur(mot[6:]) if mot.startswith("moins ") else valeur(mot)


def _suivant(maintenant, jour, mois, an=None):
    """Le prochain jour qui porte cette date : fin décembre, « le 8 janvier » est l'an prochain."""
    try:
        if an:
            return datetime(an, mois, jour)
        trouve = datetime(maintenant.year, mois, jour)
        return trouve if trouve.date() >= maintenant.date() else datetime(maintenant.year + 1, mois, jour)
    except ValueError:
        return None


def lire(cmd, maintenant):
    """(moment, heure précisée, passages reconnus) pour une phrase déjà sans accents, ou None. Les passages sont des couples (début, fin)."""
    r = RELATIF.search(cmd)
    if r:
        if r["demi"]:
            delai, precis = timedelta(minutes=30), True
        elif r["quart"]:
            delai, precis = timedelta(minutes=45 if r["quart"].startswith("trois") else 15), True
        else:
            n, u = valeur(r["n"]), r["u"][:2]
            plus = {"et demi": .5, "et demie": .5, "et quart": .25}.get(r["et"], 0)
            if u in ("jo", "se", "mo", "an") and not r["u"].startswith("seconde"):
                jours = {"jo": 1, "se": 7, "mo": 30, "an": 365}[u] * (n + plus)
                delai, precis = timedelta(days=round(jours)), False
            else:
                unite = 1 if r["u"].startswith("s") else 60 if r["u"].startswith("m") else 3600
                delai, precis = timedelta(seconds=(n + plus) * unite + (valeur(r["m"]) * (60 if unite == 3600 else 1) if r["m"] else 0)), True
        if not delai:
            return None
        passages = [r.span()]
        moment = maintenant + delai
        if not precis:
            h = _heure(cmd, r.span())
            if h:
                moment, precis = moment.replace(hour=h[0], minute=h[1], second=0, microsecond=0), True
                passages.append(h[2])
        return moment.replace(microsecond=0), precis, passages
    j, passages, jour = JOUR.search(cmd), [], None
    quantieme = None if j else QUANTIEME.search(cmd)
    minuit = maintenant.replace(hour=0, minute=0, second=0, microsecond=0)
    moment = None
    if j:
        passages.append(j.span())
        moment = j["moment"] or j["seul"]
        if j["apres"]:
            jour = minuit + timedelta(days=2)
        elif j["demain"]:
            jour = minuit + timedelta(days=1)
        elif j["auj"] or j["seul"]:
            jour = minuit
        elif j["semaine"]:
            jour = minuit + timedelta(days=7 - maintenant.weekday())
        elif j["jour"]:
            jour = minuit + timedelta(days=(JOURS.index(j["jour"]) - maintenant.weekday()) % 7 or 7)
        elif j["mois"]:
            d = 1 if j["d"] == "premier" else valeur(re.sub("er$", "", j["d"]))
            jour = _suivant(maintenant, d, MOIS.index(j["mois"]) + 1, int(j["an"]) if j["an"] else None)
        else:
            jour = _suivant(maintenant, int(j["d2"]), int(j["m2"]), int(j["an2"]) if j["an2"] else None) if 1 <= int(j["m2"]) <= 12 else None
        if not jour:
            return None
    elif quantieme:
        passages.append(quantieme.span())
        d, mois, an = int(quantieme[1]), maintenant.month, maintenant.year
        if d < maintenant.day:
            mois, an = (1, an + 1) if mois == 12 else (mois + 1, an)
        jour = _suivant(maintenant, d, mois, an)
        if not jour:
            return None
    h = _heure(cmd, passages[0] if passages else None)
    if h:
        passages.append(h[2])
        heure, minute = h[:2]
        if moment in ("soir", "apres midi", "apres-midi", "nuit") and 1 <= heure <= 11:
            heure += 12
        if jour is None:
            jour = minuit
            if jour.replace(hour=heure, minute=minute) <= maintenant:
                jour += timedelta(days=1)  # l'heure est passée : c'est pour demain
        elif jour == minuit and j and j["jour"] is None and jour.replace(hour=heure, minute=minute) <= maintenant and heure < 12 and jour.replace(hour=heure + 12, minute=minute) > maintenant:
            heure += 12  # « ce soir à 8 h »
        return jour.replace(hour=heure, minute=minute), True, passages
    if jour is None:
        return None
    if moment:
        heure, minute = MOMENTS[moment.replace("-", " ")]
        return jour.replace(hour=heure, minute=minute), True, passages
    return jour, False, passages


def _heure(cmd, sauf):
    """(heure, minute, passage) de la première heure dite hors du passage déjà lu."""
    for h in HEURE.finditer(cmd):
        if sauf and h.start() < sauf[1] and h.end() > sauf[0]:
            continue
        if h["nom"]:
            total = (12 if h["nom"] == "midi" else 24) * 60 + _minutes(h["m2"])
        else:
            total = valeur(h["h"]) * 60 + _minutes(h["m"])
            if (h["p"] == "soir" or "de l'apres" in h[0]) and total < 720:
                total += 720
        if 0 <= total <= 1440:
            return total % 1440 // 60, total % 60, h.span()
    return None


def sans(texte, passages):
    """Le texte sans les passages de date, pour n'en garder que le sujet."""
    for debut, fin in sorted(passages, reverse=True):
        texte = texte[:debut] + " " + texte[fin:]
    return " ".join(texte.split())
