"""Google Agenda en lecture seule, par son adresse secrète iCal. L'adresse est gardée par Windows, jamais dans un fichier."""
import re
import urllib.request
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import pywintypes
import win32cred
from dateutil import tz
from dateutil.rrule import rrulestr

import memoire

COFFRE = "Loupiot/agenda"
PARIS = tz.gettz("Europe/Paris")


def garder(adresse):
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": COFFRE, "UserName": "agenda", "CredentialBlob": adresse,
                         "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE})


def adresse():
    try:
        return win32cred.CredRead(COFFRE, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"].decode("utf-16-le")
    except pywintypes.error:
        return None


def telecharger(url):
    if memoire.reglage("prive") == "oui":
        raise OSError("mode privé")
    with urllib.request.urlopen(url, timeout=15) as reponse:
        return reponse.read(10_000_000).decode("utf-8", "replace")


def _moment(valeur, parametres):
    """Date avec fuseau, ou sans fuseau pour une journée entière."""
    if len(valeur) == 8:
        return datetime.strptime(valeur, "%Y%m%d")
    fuseau = tz.UTC if valeur.endswith("Z") else tz.gettz(parametres.get("TZID", "")) or PARIS
    return datetime.strptime(valeur.rstrip("Z"), "%Y%m%dT%H%M%S").replace(tzinfo=fuseau)


def lire_ics(texte, debut, fin):
    """[(date ISO, titre)] entre deux dates locales, répétitions comprises."""
    evenements = []
    for bloc in re.findall(r"BEGIN:VEVENT\n(.*?)\nEND:VEVENT", re.sub(r"\n[ \t]", "", texte.replace("\r\n", "\n")), re.S):
        champs = {"EXDATE": []}
        for ligne in bloc.split("\n"):
            nom, _, valeur = ligne.partition(":")
            nom, *parametres = nom.split(";")
            parametres = dict(p.split("=", 1) for p in parametres if "=" in p)
            try:
                if nom in ("DTSTART", "RECURRENCE-ID"):
                    champs[nom] = _moment(valeur, parametres)
                elif nom == "EXDATE":
                    champs[nom] += [_moment(v, parametres) for v in valeur.split(",")]
                elif nom in ("UID", "SUMMARY", "RRULE", "STATUS"):
                    champs[nom] = valeur
            except ValueError:
                continue
        if "DTSTART" in champs and champs.get("STATUS") != "CANCELLED":
            evenements.append(champs)
    deplaces = {(e.get("UID"), e["RECURRENCE-ID"]) for e in evenements if "RECURRENCE-ID" in e}
    trouves = []
    for e in evenements:
        depart = e["DTSTART"]
        borne = lambda d: d.replace(tzinfo=PARIS) if depart.tzinfo else d
        moments = [depart]
        if "RRULE" in e:
            try:
                moments = rrulestr(e["RRULE"], dtstart=depart).between(borne(debut), borne(fin), inc=True)
            except ValueError:
                pass
        for m in moments:
            if borne(debut) <= m <= borne(fin) and m not in e["EXDATE"] and ("RECURRENCE-ID" in e or (e.get("UID"), m) not in deplaces):
                iso = m.astimezone(PARIS).strftime("%Y-%m-%dT%H:%M") if m.tzinfo else m.date().isoformat()
                trouves.append((iso, re.sub(r"\\(.)", lambda c: " " if c[1] in "nN" else c[1], e.get("SUMMARY", "Sans titre")).strip()))
    return sorted(set(trouves))


def synchroniser(maintenant):
    """Remplace les rendez-vous venus de Google. En cas de panne, les derniers connus restent. Rend leur nombre, ou None."""
    url = adresse()
    if not url:
        return None
    try:
        trouves = lire_ics(telecharger(url), maintenant, maintenant + timedelta(days=30))
    except (OSError, ValueError) as e:
        print("Agenda :", type(e).__name__)
        return None
    memoire.remplacer("google", trouves)
    return len(trouves)


def brancher(url, maintenant):
    """Vérifie l'adresse donnée par Untel, la confie à Windows et lit l'agenda."""
    url = (url or "").strip()
    parties = urlsplit(url)
    if parties.scheme != "https" or parties.hostname != "calendar.google.com" or not parties.path.startswith("/calendar/ical/"):
        return "Ce n'est pas une adresse secrète Google Agenda. Elle commence par https://calendar.google.com/calendar/ical/"
    try:
        lire_ics(telecharger(url), maintenant, maintenant + timedelta(days=30))
    except (OSError, ValueError):
        return "Je n'arrive pas à lire cet agenda. Vérifie l'adresse. Je n'ai rien gardé."
    garder(url)
    return f"Agenda branché : {synchroniser(maintenant)} rendez-vous dans les trente prochains jours."
