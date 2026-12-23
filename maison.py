"""Les autres marques de la maison : télés Samsung, lumières Philips Hue et WiZ, commandées sur la box sans passer par Internet, et tout le reste
par l'enceinte Alexa ou Google de l'utilisateur, à qui l'on parle. Les accès sont gardés par Windows, jamais dans un fichier.
Fait d'après les bibliothèques libres samsungtvws, aiohue et pywizlight, sans avoir ces appareils : l'écran des comptes le dit."""
import base64
import colorsys
import hashlib
import hmac
import json
import re
import socket
import ssl
import struct
import subprocess
import time
import urllib.error
import urllib.request
from contextlib import closing
from urllib.parse import quote, urljoin, urlsplit

import websocket

import coffre
import memoire
from Workspace.assistant_local import normaliser

ETEINTE = "La télé ne répond pas. Elle est sans doute éteinte."
REFUSEE = "La télé n'a pas donné son accord. Réessaie, et accepte sur son écran avec la télécommande."
SON = "urn:schemas-upnp-org:service:RenderingControl:1"
WIZ = 38899
ENCEINTES = {"alexa": "Alexa", "google": "OK Google"}
TOUCHES = {"plus fort": ("KEY_VOLUP", "Je monte le son de la télé."), "moins fort": ("KEY_VOLDOWN", "Je baisse le son de la télé."),
           "pause": ("KEY_PAUSE", "Télé en pause."), "lecture": ("KEY_PLAY", "La télé reprend."), "eteindre": ("KEY_POWER", "J'éteins la télé.")}
APPLIS = {  # numéros chez Samsung, du plus récent au plus ancien
    "netflix": ("3201907018807", "11101200001"), "youtube": ("111299001912",), "primevideo": ("3201910019365", "3201512006785"), "disney": ("3202204027038", "3202009021709", "3201901017640"),
    "spotify": ("3201606009684",), "appletv": ("3201807016597",), "plex": ("3201512006963",), "canal": ("3201606009910",), "molotov": ("3201611011210",), "arte": ("3202011022316",),
    "francetv": ("3202103023232",), "twitch": ("3202203026841",)}
# Ces appareils fabriquent eux-mêmes leur certificat : aucune autorité ne peut le confirmer. La liaison reste chiffrée.
CHIFFRE = ssl.create_default_context()
CHIFFRE.check_hostname, CHIFFRE.verify_mode = False, ssl.CERT_NONE


def mes_reseaux():
    """Les adresses de ce PC sur un réseau de maison, quel que soit le fournisseur d'accès."""
    return [a for a in socket.gethostbyname_ex(socket.gethostname())[2] if a.startswith(("192.168.", "10.")) or re.match(r"172\.(?:1[6-9]|2\d|3[01])\.", a)]


def demander_au_reseau(message, cible, delai=1.2):
    """Pose une question à toute la box, deux fois car un message peut se perdre. Donne (adresse, réponse) dès que quelqu'un répond."""
    vues = set()
    for moi in mes_reseaux():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.settimeout(.2)
            s.bind((moi, 0))
            for _ in range(2):
                fin = time.monotonic() + delai / 2
                try:
                    s.sendto(message, cible)
                except OSError:  # le câble vient d'être débranché
                    break
                while time.monotonic() < fin + 5:
                    try:
                        reponse, (ip, _) = s.recvfrom(9000)
                    except OSError:  # le silence n'est une fin qu'une fois le délai passé
                        if time.monotonic() > fin:
                            break
                        continue
                    if ip not in vues:
                        vues.add(ip)
                        yield ip, reponse


def par_enceinte(phrase):
    """Ce qu'il faut dire tout haut à l'enceinte de la maison, ou None s'il n'y en a pas. Elle seule sait si l'ordre a marché."""
    nom = next((mot for compte, mot in ENCEINTES.items() if coffre.lire(compte)), None)
    return nom and (f"{nom}, {phrase}." if phrase else "Je n'ai pas compris ce que tu veux.")


def mac_de(ip):
    table = subprocess.run(["arp", "-a", ip], capture_output=True, text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW).stdout
    trouve = re.search(r"(?:[0-9a-f]{2}-){5}[0-9a-f]{2}", table, re.I)
    return trouve and trouve[0]


def reveiller(mac):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for moi in mes_reseaux():
            s.sendto(b"\xff" * 6 + bytes.fromhex(re.sub("[:-]", "", mac)) * 16, (moi.rsplit(".", 1)[0] + ".255", 9))


# --- Télé Samsung (Tizen, depuis 2016)

def chercher_samsung():
    """(adresse, fiche de la télé, réponse de son réglage du son), ou None si elle est éteinte."""
    question = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: {SON}\r\n\r\n'.encode()
    for ip, reponse in demander_au_reseau(question, ("239.255.255.250", 1900), 2.4):
        try:
            with urllib.request.urlopen(f"http://{ip}:8001/api/v2/", timeout=2) as recu:  # seules les Samsung répondent ici
                return ip, json.load(recu)["device"], reponse.decode("latin1")
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def _allumee(trouvee):
    return bool(trouvee) and trouvee[1].get("PowerState", "on") == "on"


def _samsung(ip, fiche, delai=5):
    """(lien ouvert, jeton). Sans jeton connu, la télé demande son accord à l'écran."""
    chiffre, jeton = fiche.get("TokenAuthSupport") == "true", coffre.lire("samsung")  # les modèles de 2016 n'ont ni l'un ni l'autre
    adresse = f"{'wss' if chiffre else 'ws'}://{ip}:{8002 if chiffre else 8001}/api/v2/channels/samsung.remote.control?name={quote(base64.b64encode(b'Assistant du PC').decode())}"
    lien = websocket.create_connection(adresse + (f"&token={quote(jeton)}" if chiffre and jeton else ""), timeout=delai, sslopt={"cert_reqs": ssl.CERT_NONE, "check_hostname": False})
    try:
        while (recu := json.loads(lien.recv())).get("event") != "ms.channel.connect":
            if recu.get("event") in ("ms.channel.unauthorized", "ms.channel.timeOut", "ms.error"):
                raise RuntimeError(recu["event"])
        return lien, str((recu.get("data") or {}).get("token") or "")
    except BaseException:
        lien.close()
        raise


def brancher_samsung():
    trouvee = chercher_samsung()
    if not trouvee:
        return "Je ne trouve pas de télé Samsung. Allume-la et vérifie qu'elle est sur la même box que ce PC."
    ip, fiche, _ = trouvee
    coffre.effacer("samsung")
    try:
        lien, jeton = _samsung(ip, fiche, 60)
    except (OSError, RuntimeError, ValueError, websocket.WebSocketException) as e:
        print("Télé :", type(e).__name__, e)
        return REFUSEE
    lien.close()
    coffre.garder("samsung", jeton or "sans jeton")
    if mac := fiche.get("wifiMac") or mac_de(ip):
        memoire.regler("samsung_mac", mac)
    return "Ta télé Samsung est branchée."


def _regler_le_son(ip, reponse, nom, champ, valeur):
    """Le réglage standard des télés : au nombre près, alors que la touche « muet » ne fait qu'inverser."""
    adresse = re.search(r"(?im)^location: *(\S+)", reponse)[1]
    if urlsplit(adresse).hostname != ip:
        raise ValueError("cette adresse n'est pas celle de la télé")
    with urllib.request.urlopen(adresse, timeout=3) as recu:
        chemin = re.search(r"RenderingControl:1</serviceType>.*?<controlURL>([^<]+)", recu.read().decode("utf-8", "replace"), re.S)[1]
    corps = (f'<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
             f'<u:{nom} xmlns:u="{SON}"><InstanceID>0</InstanceID><Channel>Master</Channel><{champ}>{valeur}</{champ}></u:{nom}></s:Body></s:Envelope>')
    urllib.request.urlopen(urllib.request.Request(urljoin(adresse, chemin), corps.encode(), {"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{SON}#{nom}"'}), timeout=3).close()


def _ouvrir_samsung(ip, voulu):
    cherche = re.sub(r"[^a-z0-9]", "", normaliser(voulu))
    for numero in next((numeros for nom, numeros in APPLIS.items() if nom in cherche), ()):
        try:
            urllib.request.urlopen(urllib.request.Request(f"http://{ip}:8001/api/v2/applications/{numero}", method="POST"), timeout=5).close()
            return f"{voulu[0].upper()}{voulu[1:]} s'ouvre sur la télé."
        except urllib.error.HTTPError:
            continue  # ce numéro est celui d'une autre année
    return f"Je ne sais pas ouvrir {voulu} sur cette télé, ou l'application n'y est pas."


def _allumer_samsung():
    if _allumee(chercher_samsung()):
        return "La télé est déjà allumée."
    mac = memoire.reglage("samsung_mac")
    if mac:
        reveiller(mac)
        for _ in range(4):
            if _allumee(chercher_samsung()):
                return "La télé s'allume."
            time.sleep(1)
    return "La télé ne s'est pas allumée. Vérifie que l'allumage par le réseau est activé dans ses réglages."


def samsung(ordre):
    """Fait ce qui est demandé et rend la phrase vraie à dire."""
    mot = normaliser(ordre)
    if mot == "allumer":
        return _allumer_samsung()
    trouvee = chercher_samsung()
    if not _allumee(trouvee):
        return ETEINTE
    ip, fiche, reponse = trouvee
    volume = re.fullmatch(r"volume (\d{1,3})", mot)
    try:
        if volume:
            niveau = min(int(volume[1]), 100)
            _regler_le_son(ip, reponse, "SetVolume", "DesiredVolume", niveau)
            return f"Télé à {niveau}."
        if mot in ("muet", "son"):
            _regler_le_son(ip, reponse, "SetMute", "DesiredMute", int(mot == "muet"))
            return "Son de la télé coupé." if mot == "muet" else "Son de la télé remis."
        if mot not in TOUCHES:
            return _ouvrir_samsung(ip, ordre)
        touche, phrase = TOUCHES[mot]
        with closing(_samsung(ip, fiche)[0]) as lien:
            lien.send(json.dumps({"method": "ms.remote.control", "params": {"Cmd": "Click", "DataOfCmd": touche, "Option": "false", "TypeOfRemote": "SendRemoteKey"}}))
            time.sleep(.3)  # elle ignore une touche si l'on raccroche aussitôt
        return phrase
    except (OSError, RuntimeError, ValueError, TypeError, websocket.WebSocketException) as e:
        print("Télé :", type(e).__name__, e)
        return "La télé a refusé cet ordre."


# --- Lumières Philips Hue, par leur pont

def _pont():
    question = struct.pack(">6H", 0, 0, 1, 0, 0, 0) + b"\x04_hue\x04_tcp\x05local\0" + struct.pack(">HH", 12, 0x8001)  # « qui offre le service _hue ? »
    return next((ip for ip, reponse in demander_au_reseau(question, ("224.0.0.251", 5353)) if b"_hue" in reponse), None)


def _hue(ip, methode, chemin, corps):
    with urllib.request.urlopen(urllib.request.Request(f"https://{ip}/api{chemin}", json.dumps(corps).encode(), method=methode), timeout=5, context=CHIFFRE) as recu:
        return json.load(recu)


def brancher_hue(attente=60):
    ip = _pont()
    if not ip:
        return "Je ne trouve pas le pont Philips Hue. Vérifie qu'il est allumé et relié à ta box."
    fin = time.monotonic() + attente
    try:
        while time.monotonic() < fin:
            recu = _hue(ip, "POST", "", {"devicetype": "assistant#pc"})[0]
            if "success" in recu:
                coffre.garder("hue", recu["success"]["username"])
                return "Tes lumières Philips Hue sont branchées."
            if recu["error"]["type"] != 101:  # 101 : personne n'a encore appuyé
                break
            time.sleep(1)
        else:
            return "Personne n'a appuyé sur le bouton du pont. Réessaie quand tu es à côté."
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        print("Hue :", type(e).__name__, e)
    return "Le pont Philips Hue ne répond pas comme prévu."


def hue(reglage):
    """Toutes les lumières du pont à la fois. Une exception si le pont refuse ou se tait."""
    corps = {"on": reglage.get("allume", True)}
    if "intensite" in reglage:
        corps["bri"] = round(reglage["intensite"] * 2.54)
    if reglage.get("couleur") == 0xFFFFFF:
        corps["ct"] = 250
    elif "couleur" in reglage:
        teinte, force, _ = colorsys.rgb_to_hsv(*(octet / 255 for octet in reglage["couleur"].to_bytes(3)))
        corps |= {"hue": round(teinte * 65535), "sat": round(force * 254)}
    ip = _pont()
    if not ip or not any("success" in r for r in _hue(ip, "PUT", f"/{coffre.lire('hue')}/groups/0/action", corps)):
        raise OSError("le pont refuse ou ne répond pas")


# --- Lumières WiZ

def signer(methode, reglages, cle, moment=None):
    """Les ampoules récentes n'obéissent qu'aux ordres signés avec la clé de la maison."""
    reglages = {**reglages, "sigTs": int(time.time()) if moment is None else moment}
    marque = hmac.new(bytes.fromhex(cle), json.dumps(reglages, separators=(",", ":")).encode(), hashlib.sha256).digest()
    return {"method": methode, "env": "pro", "params": reglages, "hmac": base64.b64encode(marque).decode()}


def _wiz(ip, methode, reglages, cle):
    message = signer(methode, reglages, cle) if cle else {"method": methode, "params": reglages}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(1)
        for essai in range(2):
            s.sendto(json.dumps(message, separators=(",", ":")).encode(), (ip, WIZ))
            try:
                recu = json.loads(s.recv(4096))
                break
            except TimeoutError:
                if essai:
                    raise
    if "error" in recu:
        raise RuntimeError(recu["error"].get("code"))
    return recu["result"]


def _appareils_wiz():
    """[(adresse, numéro de l'appareil)]"""
    bonjour = b'{"method":"registration","params":{"phoneMac":"AAAAAAAAAAAA","register":false,"phoneIp":"1.2.3.4","id":"1"}}'
    trouves = []
    for ip, reponse in demander_au_reseau(bonjour, ("255.255.255.255", WIZ)):
        try:
            trouves.append((ip, json.loads(reponse)["result"]["mac"]))
        except (ValueError, KeyError, TypeError):
            pass
    return trouves


def brancher_wiz(cle=""):
    """La phrase à dire, ou None si ces ampoules réclament leur clé."""
    cle = cle.strip()
    if cle and not re.fullmatch(r"[0-9a-fA-F]{32}", cle):
        return "Ce n'est pas une clé WiZ. Elle compte 32 caractères : des chiffres, et des lettres de a à f."
    try:
        appareils = [(ip, mac, "SOCKET" in _wiz(ip, "getSystemConfig", {}, cle).get("moduleName", "")) for ip, mac in _appareils_wiz()]
        lumieres = [ip for ip, _, prise in appareils if not prise]
        if not lumieres:
            return "Je ne trouve aucune lumière WiZ. Allume-les, sur la même box que ce PC."
        etat = bool(_wiz(lumieres[0], "getPilot", {}, cle).get("state"))
        _wiz(lumieres[0], "setPilot", {"state": etat}, cle)  # ne change rien, mais montre si elle accepte mes ordres
    except (OSError, RuntimeError, ValueError, KeyError) as e:
        print("WiZ :", type(e).__name__, e)
        if e.args and e.args[0] in (-32602, -32605):
            return "Tes ampoules ont refusé cette clé." if cle else None
        return "Tes ampoules WiZ ne répondent pas comme prévu."
    coffre.garder("wiz", json.dumps({"cle": cle, "prises": [mac for _, mac, prise in appareils if prise]}))
    return f"{len(lumieres)} lumière{'s' * (len(lumieres) > 1)} WiZ branchée{'s' * (len(lumieres) > 1)}."


def wiz(reglage):
    """Toutes les lumières WiZ. Une exception si aucune n'obéit ; une ampoule blanche a le droit de refuser une couleur."""
    acces, ordre, obeies = json.loads(coffre.lire("wiz")), {"state": reglage.get("allume", True)}, 0
    if "intensite" in reglage:
        ordre["dimming"] = max(10, reglage["intensite"])
    if reglage.get("couleur") == 0xFFFFFF:
        ordre["temp"] = 4200
    elif "couleur" in reglage:
        ordre |= dict(zip("rgb", reglage["couleur"].to_bytes(3)))
    for ip, mac in _appareils_wiz():
        if mac not in acces["prises"]:
            try:
                _wiz(ip, "setPilot", ordre, acces["cle"])
                obeies += 1
            except (OSError, RuntimeError, ValueError, KeyError) as e:
                print("WiZ :", type(e).__name__, e)
    if not obeies:
        raise OSError("aucune lumière WiZ n'a obéi")
