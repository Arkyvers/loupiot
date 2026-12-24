"""La télé, commandée sur le réseau de la maison. Ici les LG (webOS) ; Samsung et l'enceinte de la maison sont dans maison.py. Les clés sont gardées par Windows, jamais dans un fichier."""
import json
import re
import socket
import ssl
import time
from contextlib import closing

import pywintypes
import websocket
import win32cred

import coffre
import maison
import memoire
from maison import ETEINTE, mes_reseaux
from Workspace.assistant_local import normaliser

COFFRE = "Loupiot/tele"
SERVICE = "urn:lge-com:service:webos-second-screen:1"
DROITS = ["LAUNCH", "CONTROL_AUDIO", "CONTROL_POWER", "CONTROL_INPUT_TV", "CONTROL_INPUT_MEDIA_PLAYBACK", "READ_INSTALLED_APPS", "READ_INPUT_DEVICE_LIST"]
SIMPLES = {  # ordre : (adresse, données, phrase)
    "eteindre": ("system/turnOff", {}, "J'éteins la télé."),
    "plus fort": ("audio/volumeUp", {}, "Je monte le son de la télé."),
    "moins fort": ("audio/volumeDown", {}, "Je baisse le son de la télé."),
    "muet": ("audio/setMute", {"mute": True}, "Son de la télé coupé."),
    "son": ("audio/setMute", {"mute": False}, "Son de la télé remis."),
    "pause": ("media.controls/pause", {}, "Télé en pause."),
    "lecture": ("media.controls/play", {}, "La télé reprend."),
}
A_L_ENCEINTE = {"allumer": "allume la télé", "eteindre": "éteins la télé", "plus fort": "monte le son de la télé", "moins fort": "baisse le son de la télé", "muet": "coupe le son de la télé",
                "son": "remets le son de la télé", "pause": "mets la télé en pause", "lecture": "relance la lecture sur la télé"}
PHRASES = (  # phrase exacte : ordre ; {0} reprend ce qui est entre parenthèses
    (r"allume la tele", "allumer"), (r"(?:eteins|coupe) la tele", "eteindre"), (r"(?:monte|augmente) (?:le son de )?la tele", "plus fort"),
    (r"(?:baisse|diminue) (?:le son de )?la tele", "moins fort"), (r"coupe le son de la tele", "muet"), (r"remets le son de la tele", "son"),
    (r"(?:mets la tele en pause|pause la tele)", "pause"), (r"relance la lecture sur la tele", "lecture"), (r"mets (?:le son de )?la tele a (\d+)", "volume {0}"),
    (r"(?:mets|passe) la tele sur (.+)", "{0}"), (r"(?:mets|lance|ouvre|passe) (.+) sur la tele", "{0}"))


def cle():
    try:
        return win32cred.CredRead(COFFRE, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"].decode("utf-16-le")
    except pywintypes.error:
        return None


def garder(valeur):
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": COFFRE, "UserName": "tele", "CredentialBlob": valeur,
                         "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE})


def chercher(delai=2):
    """L'adresse de la télé, qui peut changer d'un jour à l'autre. None si elle est éteinte."""
    question = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: {SERVICE}\r\n\r\n'.encode()
    for moi in mes_reseaux():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((moi, 0))
            s.settimeout(delai)
            s.sendto(question, ("239.255.255.250", 1900))
            try:
                while True:
                    reponse, (ip, _) = s.recvfrom(4096)
                    if SERVICE.encode() in reponse:
                        return ip
            except OSError:
                pass
    return None


def _attendre(lien, numero, voulus):
    while True:
        recu = json.loads(lien.recv())
        if recu.get("id") == numero:
            if recu["type"] == "error":
                raise RuntimeError(recu.get("error"))
            if recu["type"] in voulus:
                return recu.get("payload", {})


def connecter(ip, connue, delai=5):
    """(lien ouvert, clé). Sans clé connue, la télé demande son accord à l'écran."""
    # Le certificat de la télé est fabriqué par elle-même : aucune autorité ne peut le confirmer.
    lien = websocket.create_connection(f"wss://{ip}:3001", timeout=delai, sslopt={"cert_reqs": ssl.CERT_NONE, "check_hostname": False}, suppress_origin=True)
    try:
        lien.send(json.dumps({"id": "accord", "type": "register", "payload": {
            "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "permissions": DROITS}, **({"client-key": connue} if connue else {})}}))
        return lien, _attendre(lien, "accord", ("registered",))["client-key"]
    except BaseException:
        lien.close()
        raise


def demander(lien, adresse, donnees=None):
    lien.send(json.dumps({"id": adresse, "type": "request", "uri": f"ssap://{adresse}", "payload": donnees or {}}))
    reponse = _attendre(lien, adresse, ("response",))
    if reponse.get("returnValue") is False:
        raise RuntimeError(reponse.get("errorText"))
    return reponse


def brancher():
    ip = chercher()
    if not ip:
        return "Je ne trouve pas de télé LG. Allume-la et vérifie qu'elle est sur la même box que ce PC. Si elle est d'une autre marque, dis « branche ma télé »."
    try:
        lien, recue = connecter(ip, None, 60)
    except (OSError, RuntimeError, websocket.WebSocketException) as e:
        print("Télé :", type(e).__name__, e)
        return maison.REFUSEE
    lien.close()
    garder(recue)
    if mac := maison.mac_de(ip):
        memoire.regler("tele_mac", mac)
    return "La télé est branchée."


def allumer():
    if chercher():
        return "La télé est déjà allumée."
    mac = memoire.reglage("tele_mac")
    if not mac:
        return "Je ne connais pas encore cette télé. Allume-la et dis « branche la télé »."
    maison.reveiller(mac)
    for _ in range(5):
        if chercher():
            return "La télé s'allume."
        time.sleep(1)
    return "La télé ne s'est pas allumée. Vérifie que l'allumage par le réseau est activé dans ses réglages."


def _ouvrir(lien, voulu):
    """Une application ou une source, par le nom que la télé affiche."""
    lettres = lambda t: re.sub(r"[^a-z0-9]", "", normaliser(t))
    choix = [(p["title"], "system.launcher/launch", {"id": p["id"]}) for p in demander(lien, "com.webos.applicationManager/listLaunchPoints")["launchPoints"]]
    prises = demander(lien, "tv/getExternalInputList")["devices"]
    # La télé renomme ses prises selon l'appareil reconnu (« PC ») : le numéro, lui, ne bouge pas.
    choix += [(nom, "tv/switchInput", {"inputId": s["id"]}) for s in prises for nom in (s["id"].replace("_", " "), s["label"])]
    cherche = lettres(voulu)
    trouve = next((c for c in choix if lettres(c[0]) == cherche), None) or next((c for c in choix if len(cherche) >= 4 and cherche in lettres(c[0])), None)
    if not trouve:
        return f"Je ne trouve pas {voulu} sur la télé."
    demander(lien, trouve[1], trouve[2])
    vide = any(s["id"] == trouve[2].get("inputId") and s.get("connected") is False for s in prises)
    return f"{trouve[0]} s'ouvre sur la télé" + (", mais rien n'y est branché." if vide else ".")


def _a_l_enceinte(ordre):
    """La phrase pour Alexa ou Google. Un titre inattendu n'est jamais dit tout haut : ce serait un ordre à la place de l'utilisateur."""
    if volume := re.fullmatch(r"volume (\d{1,3})", normaliser(ordre)):
        return f"mets le son de la télé à {volume[1]}"
    return A_L_ENCEINTE.get(normaliser(ordre)) or (f"mets {ordre[0].upper()}{ordre[1:]} sur la télé" if re.fullmatch(r"[\w+' -]{2,30}", ordre) else None)


def executer(ordre):
    """Fait ce qui est demandé et rend la phrase vraie à dire."""
    ordre = " ".join(str(ordre or "").split())
    mot = normaliser(ordre)
    if not mot:
        return None
    connue = cle()
    if not connue:  # shortcut: une seule télé, la LG d'abord ; à revoir si quelqu'un en branche deux
        if coffre.lire("samsung"):
            return maison.samsung(ordre)
        return maison.par_enceinte(_a_l_enceinte(ordre)) or "La télé n'est pas encore branchée. Dis « branche la télé »."
    if mot == "allumer":
        return allumer()
    ip = chercher()
    if not ip:
        return ETEINTE
    try:
        with closing(connecter(ip, connue)[0]) as lien:
            volume = re.fullmatch(r"volume (\d{1,3})", mot)
            if volume:
                niveau = min(int(volume[1]), 100)
                demander(lien, "audio/setVolume", {"volume": niveau})
                return f"Télé à {niveau}."
            if mot in SIMPLES:
                adresse, donnees, phrase = SIMPLES[mot]
                demander(lien, adresse, donnees)
                return phrase
            return _ouvrir(lien, ordre)
    except (OSError, RuntimeError, KeyError, websocket.WebSocketException) as e:
        print("Télé :", type(e).__name__, e)
        return "La télé a refusé cet ordre."


def video(identifiant):
    """Une vidéo précise de YouTube, sur la télé."""
    if not re.fullmatch(r"[\w-]{11}", str(identifiant)):
        return None
    ip = cle() and chercher()
    if not ip:
        return ETEINTE
    try:
        with closing(connecter(ip, cle())[0]) as lien:
            demander(lien, "system.launcher/launch", {"id": "youtube.leanback.v4", "params": {"contentTarget": f"https://www.youtube.com/tv?v={identifiant}"}})
        return "La vidéo s'ouvre sur la télé."
    except (OSError, RuntimeError, KeyError, websocket.WebSocketException) as e:
        print("Télé :", type(e).__name__, e)
        return "La télé a refusé la vidéo."


def commander(ordre):
    """Les phrases exactes sur la télé, comprises sans Internet. None : ce n'en est pas une."""
    cmd = re.sub(r"\b(?:la|ma) (?:television|tele|tv)\b", "la tele", " ".join(re.sub(r"^jarvis\W+", "", normaliser(ordre)).strip(" .!?").split()))
    if cmd == "branche la tele":
        return brancher()
    for motif, voulu in PHRASES:
        trouve = re.fullmatch(motif, cmd)
        if trouve:
            return executer(voulu.format(*trouve.groups()))
    return None
