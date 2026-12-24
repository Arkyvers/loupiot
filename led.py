"""Les lumières de la maison. Ici les Govee, par le service en ligne de Govee ; Philips Hue, WiZ et l'enceinte de la maison sont dans maison.py. Les clés sont gardées par Windows, jamais dans un fichier."""
import json
import re
import urllib.request
import uuid

import pywintypes
import win32cred

import coffre
import maison
import memoire
from Workspace.assistant_local import normaliser

COFFRE = "Loupiot/govee"
API = "https://openapi.api.govee.com/router/api/v1/"
COULEURS = {"rouge": 0xFF0000, "vert": 0x00FF00, "bleu": 0x0000FF, "blanc": 0xFFFFFF, "jaune": 0xFFD000, "orange": 0xFF6000,
            "violet": 0x8000FF, "rose": 0xFF40A0, "turquoise": 0x00FFC0, "cyan": 0x00FFFF}
ALLUMAGE = ("devices.capabilities.on_off", "powerSwitch")
INTENSITE = ("devices.capabilities.range", "brightness")
COULEUR = ("devices.capabilities.color_setting", "colorRgb")
# « dreamViewToggle » suivrait l'image, mais Govee répond par une erreur 500 sur le H605B : on rappelle un instantané fait dans l'application.
FILM = ("devices.capabilities.dynamic_scene", "snapshot")
LEDS = r"(?:les |mes |la |ma )?(?:leds?|lumieres?|lampes?|ampoules?)"


def cle():
    try:
        return win32cred.CredRead(COFFRE, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"].decode("utf-16-le")
    except pywintypes.error:
        return None


def garder(valeur):
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": COFFRE, "UserName": "govee", "CredentialBlob": valeur,
                         "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE})


def appeler(chemin, valeur_cle, corps=None):
    requete = urllib.request.Request(API + chemin, json.dumps(corps).encode() if corps else None,
                                     {"Govee-API-Key": valeur_cle, "Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=8) as reponse:
        recu = json.load(reponse)
    if recu.get("code") != 200:
        raise ValueError(recu.get("message") or recu.get("msg"))
    return recu


def _leds(valeur_cle):
    """Les appareils Govee qui savent changer de couleur."""
    return [a for a in appeler("user/devices", valeur_cle)["data"] if any(c["instance"] == "colorRgb" for c in a.get("capabilities", []))]


def brancher(valeur):
    valeur = (valeur or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", valeur):
        return "Ce n'est pas une clé Govee. Elle compte 36 caractères, avec des tirets."
    try:
        trouvees = _leds(valeur)
    except (OSError, ValueError, KeyError) as e:
        print("LED :", type(e).__name__)
        return "Govee n'accepte pas cette clé, ou ne répond pas."
    if not trouvees:
        return "La clé est bonne, mais Govee ne montre aucune lumière que je peux commander. Ajoute-la d'abord dans Govee Home."
    garder(valeur)
    return "Lumières branchées : " + ", ".join(f"{a['deviceName']} ({a['sku']})" for a in trouvees) + "."


def _comprendre(mot):
    """Ce que chaque marque doit faire, et la phrase à dire si ça marche. Rien si le réglage est inconnu."""
    intensite = re.fullmatch(r"intensite (\d{1,3})", mot)
    couleur = COULEURS.get(mot.removesuffix("e") if mot in ("verte", "bleue") else {"blanche": "blanc", "violette": "violet"}.get(mot, mot))
    if couleur is None and re.fullmatch(r"#[0-9a-f]{6}", mot):
        couleur = int(mot[1:], 16)
    if mot in ("allumer", "eteindre"):
        return {"allume": mot == "allumer"}, "Lumières allumées." if mot == "allumer" else "Lumières éteintes."
    if mot == "film":
        return {"film": True}, "Lumières en mode film."
    if intensite:
        niveau = max(1, min(int(intensite[1]), 100))
        return {"intensite": niveau}, f"Lumières à {niveau} pour cent."
    return ({"couleur": couleur}, "Couleur des lumières changée.") if couleur is not None else (None, None)


def _govee(reglage):
    """Toutes les lumières Govee. Rend ce qui a empêché l'ordre, ou None."""
    if memoire.reglage("prive") == "oui":
        return "Les Govee passent par Internet, et tu es en mode privé."
    valeur_cle = cle()
    capacite, valeur = ((ALLUMAGE, int(reglage["allume"])) if "allume" in reglage else (INTENSITE, reglage["intensite"]) if "intensite" in reglage else
                        (COULEUR, reglage["couleur"]) if "couleur" in reglage else (FILM, None))
    for lumiere in _leds(valeur_cle):
        if capacite == FILM:
            options = [o for c in lumiere["capabilities"] if c["instance"] == "snapshot" for o in c["parameters"]["options"]]
            valeur = next((o["value"] for o in options if normaliser(o["name"]) == "film"), None)
            if valeur is None:
                return "Il me manque un instantané nommé « Film ». Crée-le dans Govee Home quand les lumières suivent l'image."
        appeler("device/control", valeur_cle, {"requestId": str(uuid.uuid4()), "payload": {
            "sku": lumiere["sku"], "device": lumiere["device"], "capability": {"type": capacite[0], "instance": capacite[1], "value": valeur}}})


def _a_l_enceinte(reglage, mot):
    """La phrase pour Alexa ou Google, ou None si elles ne savent pas le faire."""
    if "allume" in reglage:
        return "allume la lumière" if reglage["allume"] else "éteins la lumière"
    return f"mets la lumière à {reglage['intensite']} pour cent" if "intensite" in reglage else f"mets la lumière en {mot}" if mot.isalpha() and "couleur" in reglage else None


def executer(ordre):
    """Règle toutes les marques branchées et rend la phrase vraie à dire."""
    mot = normaliser(" ".join(str(ordre or "").split()))
    reglage, phrase = _comprendre(mot)
    if not reglage:
        return "Je ne connais pas ce réglage pour les lumières."
    marques = {nom: regler for nom, branchee, regler in (("Govee", cle(), _govee), ("Philips Hue", coffre.lire("hue"), maison.hue), ("WiZ", coffre.lire("wiz"), maison.wiz)) if branchee}
    if not marques:
        return maison.par_enceinte(_a_l_enceinte(reglage, mot)) or "Tes lumières ne sont pas encore branchées. Dis « branche mes lumières »."
    if "film" in reglage:
        if "Govee" not in marques:
            return "Le mode film n'existe qu'avec les lumières Govee."
        marques = {"Govee": _govee}
    soucis = []
    for nom, regler in marques.items():
        try:
            souci = regler(reglage)
        except (OSError, ValueError, KeyError, TypeError) as e:
            print("Lumières :", nom, type(e).__name__, e)
            souci = f"{nom} n'a pas accepté cet ordre."
        if souci:
            soucis.append(souci)
    return " ".join([phrase] * (len(soucis) < len(marques)) + soucis)


def commander(ordre):
    """Les phrases exactes sur les LED. None : ce n'en est pas une."""
    cmd = " ".join(re.sub(r"^jarvis\W+", "", normaliser(ordre)).strip(" .!?").split())
    for motif, voulu in ((rf"allume {LEDS}", "allumer"), (rf"(?:eteins|coupe) {LEDS}", "eteindre"),
                         (rf"(?:mets|regle) {LEDS} a (\d+)(?: ?%| pour ?cent)?", "intensite {0}"), (rf"(?:(?:mets )?{LEDS} en )?mode (?:film|cinema)|(?:mets |lance |fais )?(?:une |l')?ambiance (?:de )?(?:film|cinema)", "film"), (rf"mets {LEDS} en (\w+)", "{0}")):
        trouve = re.fullmatch(motif, cmd)
        if trouve:
            return executer(voulu.format(*trouve.groups()))
    return None
