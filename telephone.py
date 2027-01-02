"""L'application du téléphone (dossier Telephone) : ses yeux, la conversation et les cartes. Elle n'est ouverte que sur Tailscale, un réseau privé chiffré,
et seulement aux appareils du même compte : l'identité vient du réseau, il n'y a aucun code à retenir ni à voler. Rien que la bibliothèque de Python, donc rien à installer."""
import hashlib
import html
import io
import json
import os
import re
import select
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import cv2
import mss
import numpy as np
import win32api
import win32con
from PIL import Image, ImageDraw, ImageOps

import cerveau
import coffre
import logo
import machine
import memoire
import notifier
import profil
import tenues
import voix

PORT = 5050
TAILSCALE = r"C:\Program Files\Tailscale\tailscale.exe"
ICI = Path(__file__).resolve().parent
PAGES = ("index.html", "app.css", "app.js", "micro.js", "sw.js")
COURRIERS = ICI / "Donnees" / "courriers"
MOI = None  # (adresse Tailscale de ce PC, numéro du compte)
SUR = None  # (nom de ce PC, son certificat) : sans adresse chiffrée, un téléphone refuse son micro à la page
FICHIERS = {"/app.css": "text/css; charset=utf-8", "/app.js": "text/javascript; charset=utf-8", "/micro.js": "text/javascript; charset=utf-8"}
REGLES = "default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
# Ce que le téléphone sait montrer. Jamais une saisie de mot de passe, ni un chemin de fichier.
CARTES = {"texte": ("texte", "copier"), "etapes": ("etapes",), "comparatif": ("colonnes",), "liens": ("liens",), "fiche": ("verifie", "extraits", "lien"), "images": ("credit",), "video": ("id", "chaine", "duree"), "minuteur": ("secondes",), "jauges": ()}
IDEES = ("Quoi de neuf ?", "Mon agenda", "Allume les LED", "Pause musique", "Comment va mon PC ?")
PHRASE, BATTEMENT = 30, 8  # secondes : la plus longue phrase, et entre deux signes de vie
_places, _parole = threading.BoundedSemaphore(6), threading.Lock()  # six téléphones ouverts à la fois ; une seule voix fabriquée à la fois
_vu = 0.0  # la dernière fois qu'un téléphone s'est relié
_ouverts = set()  # les liaisons des téléphones dont l'application est à l'écran : elle se coupe d'elle-même dès qu'il la quitte
_prise = _lecture = 0.0, 0.0  # quand il a commencé et fini de parler au téléphone ; quand sa voix à elle en sort


VARIABLES = {"--lui": "#161619", "--moi": "#1c3040", "--bouton": "#1f1f23", "--appui": "#38383f", "--doux": "#a8a8b0", "--bleu": "#5abeff", "--vert": "#6eeba0", "--violet": "#be82ff"}  # celles d'app.css


def tenue():
    """Le thème choisi sur le PC, pour que le téléphone porte le même."""
    t = tenues.REBELLE if cerveau.rebelle() else tenues.de(memoire.reglage("tenue"))
    return {"variables": {nom: tenues.couleur(c, t) for nom, c in VARIABLES.items()}, "yeux": t.froid if t.tube and t.froid else t.yeux, "froid": t.froid, "chaud": t.chaud}


def prevenir(texte):
    """Une notification sur le téléphone abonné, si son application n'est pas déjà ouverte. Jamais en mode privé : plus rien ne part, même un signal vide."""
    return not _ouverts and memoire.reglage("prive") != "oui" and notifier.abonne() and notifier.prevenir(profil.personnaliser(texte))


def essayer():
    """Il vient de dire oui : dès qu'il quitte l'application, un premier avis lui montre que ça marche."""
    fin = time.monotonic() + 120
    while time.monotonic() < fin and notifier.abonne():
        if not _ouverts:
            return notifier.prevenir("Ça marche. C'est comme ça que je te préviendrai.")
        time.sleep(.5)
    return False


def tailscale(*arguments):
    r = subprocess.run([TAILSCALE, *arguments], capture_output=True, text=True, encoding="utf-8", timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(r.stdout) if r.returncode == 0 else {}


@lru_cache(maxsize=32)
def proprietaire(ip, minute):
    """Le compte Tailscale de cet appareil, vérifié à nouveau chaque minute. None : inconnu, ou machine sans propriétaire."""
    appareil = tailscale("whois", "--json", ip).get("Node", {})
    return None if appareil.get("Tags") else appareil.get("User")


def moi():
    try:
        etat = tailscale("status", "--json")
        return etat["Self"]["TailscaleIPs"][0], etat["Self"]["UserID"]
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
        return None


def branche():
    """Vrai si l'utilisateur a branché son téléphone. Chez les autres, rien n'est ouvert tant qu'ils ne l'ont pas demandé."""
    return (coffre.lire("telephone") or ("oui" if memoire.perso() else "non")) == "oui"


def etape():
    """Où en est le branchement, avec le compte Tailscale de l'utilisateur : « installer », « connecter », « telephone », « allumer », « chiffrer » ou « viser »."""
    if not os.path.exists(TAILSCALE):
        return "installer"
    try:
        etat = tailscale("status", "--json")
    except (OSError, ValueError, subprocess.SubprocessError):
        etat = {}
    if etat.get("BackendState") != "Running":
        return "connecter"
    siens = [p for p in (etat.get("Peer") or {}).values() if p.get("OS") in ("iOS", "android") and p.get("UserID") == etat["Self"]["UserID"]]
    if not any(p.get("Online") for p in siens):
        return "allumer" if siens else "telephone"
    return "viser" if SUR or etat.get("CertDomains") else "chiffrer"


def nom_du_pc():
    try:
        return tailscale("status", "--json")["Self"]["DNSName"].split(".")[0]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return "celui de Windows"


def relie_depuis(moment):
    """Un téléphone s'est-il relié depuis ce moment ?"""
    return _vu > moment


def securiser():
    """Demande à Tailscale le certificat de ce PC. Seulement si l'utilisateur a activé HTTPS chez Tailscale : le nom du PC devient alors public.
    Rend ce nom ; None si HTTPS n'est pas activé ; faux si Tailscale n'a pas pu."""
    global SUR
    try:
        nom = next(iter(tailscale("status", "--json").get("CertDomains") or ()), None)
        if not nom:
            SUR = None
            return None
        with tempfile.TemporaryDirectory() as dossier:  # la clé n'y reste que le temps de la lire
            certificat, cle = Path(dossier) / "certificat", Path(dossier) / "cle"
            subprocess.run([TAILSCALE, "cert", "--min-validity", "240h", "--cert-file", str(certificat), "--key-file", str(cle), nom], capture_output=True, timeout=120, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexte.load_cert_chain(certificat, cle)
        SUR = nom, contexte
    except (OSError, ValueError, subprocess.SubprocessError) as e:  # l'ancien certificat, s'il y en a un, sert encore
        print("Certificat du téléphone :", type(e).__name__)
    return SUR[0] if SUR else False


def renouveler():
    """À chaque démarrage, puis toutes les six heures : un certificat ne vaut que 90 jours. Jamais avant que l'utilisateur ait vu, dans le guide, que le nom de son PC devient public."""
    if memoire.perso() or memoire.reglage("telephone_sur") == "oui":
        securiser()


def adresse():
    """L'adresse à ouvrir sur le téléphone, ou None sans Tailscale."""
    ici = MOI or moi()
    return ici and (f"https://{SUR[0]}:{PORT}/" if SUR else f"http://{ici[0]}:{PORT}/")


def au_telephone(debut, fin):
    """Ce que le micro du PC a entendu entre ces deux moments, l'a-t-il dit à son téléphone ? Elle l'entendrait deux fois."""
    commence, termine = _prise
    return commence and debut < (termine or commence + PHRASE + 5) + .5 and fin > commence - .5


def lit_au_telephone(debut, fin):
    """Sa propre voix sortait-elle du téléphone entre ces deux moments ? Posé à côté du PC, il la ferait se répondre à elle-même."""
    return debut < _lecture[1] and fin > _lecture[0]


def _page(nom):
    """Un fichier de l'application. Dans la version partagée, ils voyagent ensemble dans un .txt : les versions 1 à 3 refusent une mise à jour qui contient du .html, du .css ou du .js."""
    ensemble = ICI / "telephone_pages.txt"
    return json.loads(ensemble.read_text(encoding="utf-8"))[nom].encode() if ensemble.exists() else (ICI / "Telephone" / nom).read_bytes()


def version():
    """Change avec l'application : le téléphone, qui garde la page pour s'ouvrir même PC éteint, sait qu'il doit la relire."""
    return hashlib.sha256(profil.assistant().encode() + b"".join(map(_page, PAGES))).hexdigest()[:12]


def carre(lien=None):
    """L'adresse de l'application, ou ce lien, en carré à viser avec l'appareil photo du téléphone. Rend le fichier, ou None sans Tailscale."""
    if not (ici := lien or adresse()):
        return None
    points = Image.fromarray(cv2.QRCodeEncoder.create().encode(ici)).resize((620, 620), Image.NEAREST)
    image = Image.new("RGB", (1464, 738), "#131316")  # trois fois le cadre de la carte (488 sur 246) : rien n'est rogné
    ImageDraw.Draw(image).rounded_rectangle((372, 9, 1092, 729), 54, fill="white")
    image.paste(points, (422, 59))
    fichier = Path(tempfile.gettempdir()) / f"assistant-telephone-{'lien' if lien else 'moi'}.png"
    image.save(fichier)
    return str(fichier)


@lru_cache(maxsize=4)
def icone(cote):
    """Son logo, sur noir : iOS arrondit les coins lui-même."""
    image, dessin = Image.new("RGB", (cote, cote), "black"), logo.dessiner(round(cote * .82))
    image.paste(dessin, ((cote - dessin.width) // 2,) * 2, dessin)
    tampon = io.BytesIO()
    image.save(tampon, "PNG")
    return tampon.getvalue()


def idees():
    """Ce qu'il demande le plus souvent, puis de quoi commencer."""
    lignes = memoire.executer("SELECT texte FROM echanges WHERE qui LIKE 'Untel%' AND texte LIKE '% %' AND length(texte) <= 30 GROUP BY lower(texte) HAVING COUNT(*) >= 3 ORDER BY COUNT(*) DESC LIMIT 4")
    choix = {l[0].strip(" .").lower(): l[0][:1].upper() + l[0][1:] for l in lignes} | {i.strip(" ?").lower(): i for i in IDEES}
    return list(choix.values())[:7]


def a_venir():
    """Ce qui l'attend, le plus proche d'abord : rendez-vous, rappels, réveils et démarches datées."""
    maintenant = datetime.now()
    lignes = sorted((e, g, t) for _, g, t, e in [*memoire.rendez_vous(maintenant), *memoire.actifs("rappel", "réveil", "démarche")] if e)
    return [{"genre": genre, "quoi": texte, "quand": memoire.quand(echeance, maintenant)} for echeance, genre, texte in lignes[:3]]


def carte_du_telephone(numero, carte, age):
    """Les champs utiles d'une carte, sans un seul chemin de ce PC. None si le téléphone ne la montre pas."""
    forme = carte.get("forme")
    if forme not in CARTES:
        return None
    return {**{c: carte[c] for c in ("forme", "titre", *CARTES[forme]) if c in carte}, "combien": len(carte.get("images", ())), "numero": numero, "age": round(age)}


def ecran(n, largeur):
    """Une image de cet écran du PC."""
    with mss.mss() as capture:
        brut = capture.grab(capture.monitors[n if 0 < n < len(capture.monitors) else 1])
    image = Image.frombytes("RGB", brut.size, brut.bgra, "raw", "BGRX")
    image.thumbnail((max(400, min(2560, largeur)),) * 2)
    tampon = io.BytesIO()
    image.save(tampon, "JPEG", quality=62)
    return tampon.getvalue()


def cliquer(x, y):
    win32api.SetCursorPos((x, y))
    for appui in (win32con.MOUSEEVENTF_LEFTDOWN, win32con.MOUSEEVENTF_LEFTUP):
        win32api.mouse_event(appui, 0, 0)


def parole(numero):
    """Sa voix pour une de ses réponses déjà notées, et rien d'autre. Avec elle, ses humeurs : (seconde, humeur) à chaque changement."""
    global _lecture
    ligne = memoire.executer("SELECT texte FROM echanges WHERE id=? AND qui LIKE 'JARVIS%'", numero)
    texte = re.sub(r"https?://\S+", "", profil.personnaliser(ligne[0][0])).strip()[:1500] if ligne else ""
    if not texte:
        return None, None, None
    tons = []
    with _parole:
        fichier = Path(voix.generer(texte, memoire.reglage("prive") == "oui", "telephone", tons))
        son, mp3 = fichier.read_bytes(), fichier.suffix == ".mp3"
    par_seconde, maintenant = 0 if mp3 else int.from_bytes(son[28:32], "little"), time.monotonic()  # l'en-tête d'un WAV dit combien d'octets font une seconde
    _lecture = _lecture[0] if maintenant < _lecture[1] else maintenant, maintenant + (len(son) / par_seconde if par_seconde else len(texte) / 12) + 2  # deux secondes pour arriver et commencer
    return son, "audio/mpeg" if mp3 else "audio/wav", tons


class Refus(Exception):
    """Le code à rendre."""


class Serveur(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, False

    def server_bind(self):  # sous Windows, sans cela, un autre programme pourrait s'asseoir sur la même porte
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def finish_request(self, ligne, client):
        """La même porte parle les deux langues : chiffrée si le premier octet le demande."""
        try:
            ligne.settimeout(Porte.timeout)
            if ligne.recv(1, socket.MSG_PEEK) != b"\x16":
                super().finish_request(ligne, client)
            elif SUR:
                with SUR[1].wrap_socket(ligne, server_side=True) as chiffree:
                    super().finish_request(chiffree, client)
        except OSError:
            pass  # le téléphone est parti


class Porte(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "assistant", "", 60

    def log_message(self, *_):
        pass

    def permis(self):
        try:
            chez_moi = branche() and proprietaire(self.client_address[0], int(time.time() // 60)) == MOI[1]
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            return False
        autre_site = self.headers.get("Host") not in {f"{nom}:{PORT}" for nom in (MOI[0], SUR and SUR[0]) if nom} or self.headers.get("Sec-Fetch-Site") == "cross-site" and urlsplit(self.path).path != "/"
        # Un autre site ouvert sur le téléphone ne peut pas ajouter cet en-tête : il ne peut donc rien commander.
        return chez_moi and not autre_site and (self.command != "POST" or self.headers.get("X-Jarvis") == "1")

    def entetes(self, code, genre, taille=None, garder=False, plus=None):
        self.send_response(code)
        for nom, valeur in (plus or {}).items():
            self.send_header(nom, valeur)
        for nom, valeur in (("Content-Type", genre), ("Cache-Control", "private, max-age=2592000" if garder else "no-store"), ("Referrer-Policy", "no-referrer"), ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", REGLES)):
            self.send_header(nom, valeur)
        if taille is None:
            self.close_connection = True
            self.send_header("Connection", "close")
        else:
            self.send_header("Content-Length", str(taille))
        self.end_headers()

    def rendre(self, corps=b"{}", genre="application/json", code=200, garder=False, plus=None):
        """`garder` : seulement l'application elle-même, qui ne contient rien de personnel. Ni messages, ni écran, ni voix."""
        self.entetes(code, genre, len(corps), garder, plus)
        self.wfile.write(corps)

    def servir(self, routes):
        chemin = urlsplit(self.path)
        try:
            if not self.permis():
                raise Refus(403)
            if chemin.path not in routes:
                raise Refus(404)
            routes[chemin.path]({cle: valeurs[0] for cle, valeurs in parse_qs(chemin.query).items()})
        except Refus as refus:
            self.close_connection = True  # ce qui reste d'un envoi refusé ne doit pas passer pour la demande suivante
            self.rendre(code=refus.args[0])
        except (OSError, ValueError) as e:  # le téléphone s'est endormi ou a changé de réseau
            self.close_connection = True
            if not isinstance(e, ConnectionError):
                print("Téléphone :", type(e).__name__, e)

    def do_GET(self):
        self.servir({"/": self.page, **dict.fromkeys(FICHIERS, self.fichier), "/manifest.json": self.manifeste, "/icone-180.png": self.dessin, "/icone-512.png": self.dessin,
                     "/sw.js": self.ouvrier, "/avis": lambda _: self.rendre(json.dumps({"texte": notifier.dernier()}).encode()), "/cle": lambda _: self.rendre(json.dumps({"cle": notifier.publique()}).encode()),
                     "/fil": self.fil, "/ecran.jpg": self.ecran, "/parole": self.parole, "/image": self.image, "/pc": self.pc})

    def do_POST(self):
        self.servir({"/ordre": self.ordre, "/courrier": self.courrier, "/clic": self.clic, "/parle": self.parle, "/voix": self.ecouter, "/abonner": self.abonner})

    def recu(self, limite):
        taille = self.headers.get("Content-Length", "")
        if not taille.isdecimal() or not 0 < int(taille) <= limite:
            raise Refus(400)
        return self.rfile.read(int(taille))

    def objet(self):
        try:
            objet = json.loads(self.recu(8192))
        except ValueError:
            raise Refus(400) from None
        if not isinstance(objet, dict):
            raise Refus(400)
        return objet

    # --- ce qu'il lit
    def page(self, _):
        self.rendre(_page("index.html").decode().replace("{{nom}}", html.escape(profil.assistant())).replace("{{version}}", version()).encode(), "text/html; charset=utf-8", garder=True)

    def fichier(self, _):
        nom = urlsplit(self.path).path
        self.rendre(_page(nom[1:]), FICHIERS[nom], garder=True)

    def manifeste(self, _):
        nom = profil.assistant()
        self.rendre(json.dumps({"name": nom, "short_name": nom, "lang": "fr", "display": "standalone", "orientation": "any", "start_url": "/", "background_color": "#0a0a0c", "theme_color": "#0a0a0c",
                                "icons": [{"src": f"/icone-{c}.png?v={version()}", "sizes": f"{c}x{c}", "type": "image/png"} for c in (180, 512)]}).encode(), "application/manifest+json", garder=True)

    def ouvrier(self, _):
        """Ce qui se réveille sur le téléphone quand une notification arrive."""
        self.rendre(_page("sw.js").decode().replace("{{nom}}", json.dumps(profil.assistant())[1:-1]).encode(), "text/javascript; charset=utf-8")

    def abonner(self, _):
        abonnement = self.objet().get("abonnement")
        try:
            notifier.abonner(abonnement) if abonnement else notifier.desabonner()
        except (ValueError, AttributeError, TypeError):
            raise Refus(400) from None
        prive = memoire.reglage("prive") == "oui"
        if abonnement and not prive:
            threading.Thread(target=essayer, daemon=True).start()
        self.rendre(json.dumps({"prive": prive}).encode())

    def dessin(self, _):
        self.rendre(icone(512 if "512" in self.path else 180), "image/png", garder=True)

    def parti(self):
        """Vrai s'il vient de quitter l'application. Il n'écrit jamais ici : ce qui arrive est sa fin, ou un message de service du chiffrement, sans importance."""
        if not select.select([self.connection], [], [], 0)[0]:
            return False
        self.connection.settimeout(0)
        try:
            return not self.connection.recv(1)
        except (BlockingIOError, ssl.SSLWantReadError, ssl.SSLWantWriteError):
            return False
        finally:
            self.connection.settimeout(self.timeout)

    def fil(self, demande):
        """Tout ce qui bouge, poussé dès que ça change : messages, humeur, accord, cartes."""
        global _vu
        depuis, vue = _entier(demande, "depuis"), _entier(demande, "carte", None)
        if not _places.acquire(blocking=False):
            raise Refus(503)
        try:
            self.entetes(200, "text/event-stream; charset=utf-8")
            _vu = time.monotonic()
            _ouverts.add(id(self))
            pousser = lambda nom, objet: self.wfile.write(f"event: {nom}\ndata: {json.dumps(objet, ensure_ascii=False)}\n\n".encode())
            derniere = self.server.carte()[0]
            vue = derniere if vue is None else vue
            with mss.mss() as capture:
                ecrans = len(capture.monitors) - 1
            pousser("debut", {"version": version(), "nom": profil.assistant(), "toi": profil.utilisateur(), "idees": idees(), "ecrans": ecrans, "carte": derniere, "sure": adresse() if SUR else None})
            tour, avant, vif, attendu, battement = 0, None, None, None, time.monotonic()
            while True:
                if self.parti():
                    raise ConnectionAbortedError
                if tour % 3 == 0:
                    nouveaux = memoire.echanges_depuis(depuis)
                    if nouveaux or not tour:
                        depuis = nouveaux[-1]["id"] if nouveaux else depuis
                        pousser("echanges", [{"id": e["id"], "moment": e["moment"], "qui": "moi" if e["qui"] == "Untel" else "lui", "texte": profil.personnaliser(e["texte"])} for e in nouveaux])
                if tour % 25 == 0 and not branche():
                    raise ConnectionAbortedError  # il vient de le débrancher
                if tour % 25 == 0 and (prevu := a_venir()) != attendu:
                    attendu = prevu
                    pousser("avenir", prevu)
                if (humeur := self.server.etat()) != vif or tour % 3 == 0:
                    vif, accord, en_ligne = humeur, memoire.reglage("accord"), cerveau.fournisseur() is not None
                if tour % 9 == 0:
                    porte, abonne = tenue(), notifier.abonne()
                etat = {**vif, "tenue": porte, "abonne": abonne, "en_ligne": en_ligne, "accord": json.loads(accord) if accord else None}
                if etat != avant:
                    pousser("etat", etat)
                    avant = etat
                numero, carte, moment = self.server.carte()
                if numero != vue:
                    vue = numero
                    if (age := time.monotonic() - moment) < 120 and (utile := carte_du_telephone(numero, carte, age)):
                        pousser("carte", utile)
                if time.monotonic() - battement > BATTEMENT:  # sans un mot, ni l'un ni l'autre ne saurait que le lien est coupé
                    pousser("la", 0)
                    battement = time.monotonic()
                tour += 1
                time.sleep(.12)
        finally:
            _ouverts.discard(id(self))
            _places.release()

    def ecran(self, demande):
        self.rendre(ecran(_entier(demande, "n", 1), _entier(demande, "l", 1200)), "image/jpeg")

    def parole(self, demande):
        son, genre, tons = parole(_entier(demande, "id"))
        if not son:
            raise Refus(404)
        self.rendre(son, genre, plus={"X-Tons": json.dumps(tons)})

    def image(self, demande):
        """Une image de la carte montrée en ce moment : son chemin vient de la carte, jamais du téléphone."""
        numero, carte, _ = self.server.carte()
        fichiers = carte.get("images") or [carte["vignette"]] if carte.get("forme") in ("images", "video") else []
        n = _entier(demande, "n")
        if numero != _entier(demande, "carte") or not 0 <= n < len(fichiers):
            raise Refus(404)
        self.rendre(Path(fichiers[n]).read_bytes(), "image/jpeg")

    def pc(self, _):
        """L'état du PC, relu tant que sa carte est ouverte sur le téléphone."""
        jauges, gourmands = machine.etat()
        self.rendre(json.dumps({"jauges": jauges, "gourmands": gourmands}).encode())

    # --- ce qu'il demande
    def ordre(self, _):
        corps = self.objet()
        texte = corps.get("texte")
        if not isinstance(texte, str) or not 0 < len(texte.strip()) <= 1000:
            raise Refus(400)
        if "accord" in corps and json.loads(memoire.reglage("accord") or "{}").get("question") != corps["accord"]:
            raise Refus(409)  # la question a changé entre-temps : ce oui ne vaut pas pour une autre
        memoire.deposer(texte.strip())
        self.rendre()

    def parle(self, _):
        """Il ouvre ou referme le micro de son téléphone : pendant ce temps, celui du PC ne compte pas."""
        global _prise
        _prise = (time.monotonic(), 0.0) if self.objet().get("oui") is True else (_prise[0], time.monotonic())
        if not _prise[1]:
            self.server.entendre(None)
        self.rendre()

    def ecouter(self, _):
        """Sa phrase, en son brut (16 bits, 16 kHz, une voie) : comprise sur ce PC, jamais gardée."""
        global _prise
        brut = self.recu(PHRASE * 32000)
        _prise = time.monotonic() - len(brut) / 32000 - 2 if _prise[1] else _prise[0], time.monotonic()
        if len(brut) % 2:
            raise Refus(400)
        texte = self.server.entendre(np.frombuffer(brut, np.int16).astype(np.float32) / 32768)
        if texte is None:
            raise Refus(503)  # son oreille n'est pas encore prête
        self.rendre(json.dumps({"texte": texte}).encode())

    def courrier(self, _):
        try:
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(self.recu(20 * 2**20)), formats=("JPEG", "PNG"))).convert("RGB")
        except Refus:
            raise
        except Exception:
            raise Refus(400) from None
        image.thumbnail((3000, 3000))
        COURRIERS.mkdir(parents=True, exist_ok=True)
        fichier = COURRIERS / f"{datetime.now():%Y-%m-%d_%Hh%M%S}.jpg"
        image.save(fichier, quality=90)
        memoire.deposer(str(fichier), "courrier")
        self.rendre()

    def clic(self, _):
        corps = self.objet()
        if memoire.reglage("accord"):
            raise Refus(409)  # sinon un clic à distance pourrait autoriser du code à la place d'Untel
        x, y, n = corps.get("rx"), corps.get("ry"), corps.get("n", 1)
        with mss.mss() as capture:
            ecrans = capture.monitors
        if not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in (x, y)) or not isinstance(n, int) or not 0 < n < len(ecrans):
            raise Refus(400)
        e = ecrans[n]
        cliquer(e["left"] + int(x * (e["width"] - 1)), e["top"] + int(y * (e["height"] - 1)))
        self.rendre()


def _entier(demande, cle, sinon=0):
    try:
        return int(demande[cle])
    except (KeyError, ValueError):
        return sinon


def joignable():
    try:
        socket.create_connection((MOI[0], PORT), 2).close()
        return True
    except OSError:
        return False


def servir(etat, carte, entendre):
    """Tient l'application ouverte tant que l'assistant tourne. `etat()` : son humeur et ses réglages ; `carte()` : (numéro, dernière carte montrée, quand) ;
    `entendre(son)` : prend une phrase dite au téléphone et rend ce qu'elle a compris, None si l'oreille n'est pas prête ; `entendre(None)` : il commence à parler."""
    global MOI
    while True:
        while not (MOI := moi()):  # Tailscale n'est pas encore installé, ou pas connecté
            time.sleep(5)
        try:
            with Serveur((MOI[0], PORT), Porte) as serveur:
                serveur.etat, serveur.carte, serveur.entendre = etat, carte, entendre
                threading.Thread(target=serveur.serve_forever, daemon=True).start()
                renouveler()
                time.sleep(30)
                tours = 0
                while joignable():  # après une veille ou un changement de réseau, la porte peut être morte sans le dire : on la rouvre
                    tours += 1
                    if tours % 720 == 0:
                        renouveler()
                    time.sleep(30)
                serveur.shutdown()
        except OSError as e:  # Tailscale vient de se couper, ou un autre programme tient déjà la porte
            print("Téléphone :", type(e).__name__, e)
            time.sleep(20)
