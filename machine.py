"""Ce que l'assistant sait faire sur ce PC sans aucun compte : sites, recherches, capture, lumière, alimentation, musique.
Chaque fonction rend la phrase vraie à dire."""
import ctypes
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import psutil
import pyautogui

import memoire
from Workspace.assistant_local import duree, normaliser

SITES = {  # le nom dit, sans espace ni accent
    "youtube": "https://www.youtube.com/", "google": "https://www.google.com/", "gmail": "https://mail.google.com/", "googlemaps": "https://www.google.com/maps", "maps": "https://www.google.com/maps",
    "googleagenda": "https://calendar.google.com/", "googledrive": "https://drive.google.com/", "drive": "https://drive.google.com/", "googletraduction": "https://translate.google.fr/", "netflix": "https://www.netflix.com/",
    "disneyplus": "https://www.disneyplus.com/", "disney": "https://www.disneyplus.com/", "primevideo": "https://www.primevideo.com/", "canalplus": "https://www.canalplus.com/", "arte": "https://www.arte.tv/fr/",
    "francetv": "https://www.france.tv/", "twitch": "https://www.twitch.tv/", "spotify": "https://open.spotify.com/", "deezer": "https://www.deezer.com/", "wikipedia": "https://fr.wikipedia.org/",
    "facebook": "https://www.facebook.com/", "messenger": "https://www.messenger.com/", "instagram": "https://www.instagram.com/", "tiktok": "https://www.tiktok.com/", "twitter": "https://x.com/", "x": "https://x.com/",
    "whatsapp": "https://web.whatsapp.com/", "whatsappweb": "https://web.whatsapp.com/", "linkedin": "https://www.linkedin.com/", "pinterest": "https://www.pinterest.fr/", "reddit": "https://www.reddit.com/",
    "discord": "https://discord.com/app", "outlook": "https://outlook.live.com/", "leboncoin": "https://www.leboncoin.fr/", "amazon": "https://www.amazon.fr/", "vinted": "https://www.vinted.fr/", "ebay": "https://www.ebay.fr/",
    "doctolib": "https://www.doctolib.fr/", "ameli": "https://www.ameli.fr/", "assurancemaladie": "https://www.ameli.fr/", "caf": "https://www.caf.fr/", "impots": "https://www.impots.gouv.fr/", "servicepublic": "https://www.service-public.gouv.fr/",
    "francetravail": "https://www.francetravail.fr/", "poleemploi": "https://www.francetravail.fr/", "ants": "https://ants.gouv.fr/", "sncf": "https://www.sncf-connect.com/", "sncfconnect": "https://www.sncf-connect.com/",
    "laposte": "https://www.laposte.fr/", "github": "https://github.com/", "chatgpt": "https://chatgpt.com/", "claude": "https://claude.ai/", "meteofrance": "https://meteofrance.com/"}
MOTEURS = {"google": "https://www.google.com/search?q={}", "google images": "https://www.google.com/search?udm=2&q={}", "youtube": "https://www.youtube.com/results?search_query={}", "wikipedia": "https://fr.wikipedia.org/w/index.php?search={}",
           "google maps": "https://www.google.com/maps/search/{}", "maps": "https://www.google.com/maps/search/{}", "amazon": "https://www.amazon.fr/s?k={}", "leboncoin": "https://www.leboncoin.fr/recherche?text={}",
           "le bon coin": "https://www.leboncoin.fr/recherche?text={}", "qwant": "https://www.qwant.com/?q={}", "duckduckgo": "https://duckduckgo.com/?q={}"}
DOMAINE = re.compile(r"(?:[a-z0-9-]+\.)+(?:fr|com|org|net|io|eu|tv|be|ch|ca|co|app|dev|info)")
LECTEURS = {"Spotify": "spotify.exe", "Deezer": "deezer.exe", "Apple Music": "applemusic.exe", "Amazon Music": "amazon music.exe"}
_applications = (-1e9, [])


def lettres(texte):
    return re.sub(r"[^a-z0-9]", "", normaliser(texte))


def adresse(quoi):
    """L'adresse d'un site connu ou d'un nom de domaine dicté, sinon None. Toujours en connexion chiffrée."""
    nom = re.sub(r"\s*\bpoint\b\s*", ".", normaliser(quoi)).strip(" ./").removeprefix("https://").removeprefix("http://")
    return "https://" + nom.replace(" ", "") if DOMAINE.fullmatch(nom.replace(" ", "")) else SITES.get(lettres(nom).replace("+", "plus"))


def applications():
    """(nom, chemin) de tout ce que montre le menu Démarrer, applications du Store comprises. Relu toutes les cinq minutes."""
    global _applications
    if time.monotonic() - _applications[0] > 300:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        _applications = time.monotonic(), [(a.Name, a.Path) for a in win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder").Items()]
    return _applications[1]


def installe(quoi):
    """(nom, chemin) de l'application qui porte exactement ce nom, ou dont c'est le début."""
    voulu = lettres(quoi)
    toutes = applications()
    return next((a for a in toutes if lettres(a[0]) == voulu), None) or next((a for a in toutes if len(voulu) >= 4 and lettres(a[0]).startswith(voulu) and "desinst" not in lettres(a[0]) and "uninst" not in lettres(a[0])), None)


def web(quoi, site=""):
    """Ouvre un site, ou une recherche, dans le navigateur de l'utilisateur."""
    quoi = " ".join(str(quoi or "").split())[:200]
    if not quoi:
        return "Dis-moi quoi chercher."
    if memoire.reglage("prive") == "oui":
        return "En mode privé, je n'ouvre pas Internet. Dis « mode connecté » d'abord."
    page = "" if site else adresse(quoi)
    if page:
        os.startfile(page)
        return f"Voilà {quoi}."
    nom = normaliser(str(site or "internet")).strip()
    os.startfile(MOTEURS.get(nom, MOTEURS["google"]).format(quote_plus(quoi)))
    return f"Voilà ce que je trouve sur {nom.title().replace('Youtube', 'YouTube') if nom in MOTEURS else 'Internet'} pour « {quoi} »."


def capture():
    import mss
    import mss.tools
    from win32com.shell import shell, shellcon

    import vue
    dossier = Path(shell.SHGetKnownFolderPath(shellcon.FOLDERID_Pictures, 0, 0)) / "Captures d'écran"
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"Capture {datetime.now():%Y-%m-%d %H.%M.%S}.png"
    with mss.mss() as prise:
        image = prise.grab(vue.ecran_actif(prise))
        mss.tools.to_png(image.rgb, image.size, output=str(fichier))
    return "C'est pris. Tu la trouveras dans Images, Captures d'écran."


def alimentation(quoi, accord, delai=0):
    """Éteindre, redémarrer et mettre en veille demandent un accord ; verrouiller et annuler, non."""
    if quoi == "verrouiller":
        ctypes.windll.user32.LockWorkStation()
        return "Session verrouillée."
    if quoi == "annuler":
        return "C'est annulé, le PC reste allumé." if _shutdown("/a") == 0 else "Aucun arrêt n'était prévu."
    dans = f" dans {duree(delai)}" if delai >= 60 else ""
    question = {"eteindre": "J'éteins le PC", "redemarrer": "Je redémarre le PC", "veille": "Je mets le PC en veille"}.get(quoi)
    if not question:
        return None
    if not accord(f"{question}{dans} ?" + ("" if quoi == "veille" else " Enregistre d'abord ton travail."), vocal=True):
        return "D'accord, je n'y touche pas."
    if quoi == "veille":
        ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
        return None
    if _shutdown("/s" if quoi == "eteindre" else "/r", "/t", str(max(20, delai))):
        return "Windows a refusé. Un arrêt est peut-être déjà prévu."
    return f"Le PC {'s’éteint' if quoi == 'eteindre' else 'redémarre'} dans {duree(max(20, delai))}. Dis « annule l'extinction » pour l'arrêter."


def _shutdown(*options):
    return subprocess.run(["shutdown", *options], creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True).returncode


def luminosite(voulu):
    """« plus », « moins » ou un pourcentage. Windows ne sait régler que l'écran d'un portable."""
    import pythoncom
    import pywintypes
    import win32com.client
    pythoncom.CoInitialize()
    try:
        service = win32com.client.GetObject(r"winmgmts:\\.\root\wmi")
        actuelle = next(iter(service.ExecQuery("SELECT CurrentBrightness FROM WmiMonitorBrightness"))).CurrentBrightness
        niveau = int(voulu) if str(voulu).isdigit() else actuelle + (20 if voulu == "plus" else -20)
        niveau = max(5, min(100, niveau))  # jamais tout noir
        for ecran in service.ExecQuery("SELECT * FROM WmiMonitorBrightnessMethods"):
            ecran.WmiSetBrightness(1, niveau)
        return f"Luminosité à {niveau} pour cent."
    except (pywintypes.com_error, StopIteration, AttributeError):
        return "Cet écran ne se règle pas depuis Windows. Utilise ses boutons."


def musique(attendre=time.sleep):
    """Relance le lecteur de musique ouvert, ou ouvre celui qui est installé."""
    ouverts = {p.info["name"].lower() for p in psutil.process_iter(["name"]) if p.info["name"]}
    nom = next((n for n, programme in LECTEURS.items() if programme in ouverts), None)
    if not nom:
        trouve = next((a for a in map(installe, LECTEURS) if a), None)
        if not trouve:
            return "Je ne vois ni Spotify, ni Deezer, ni Apple Music sur ce PC. Dis « ouvre Deezer » pour passer par ton navigateur."
        nom = trouve[0]
        os.startfile("shell:AppsFolder\\" + trouve[1])
        attendre(7)
    pyautogui.press("playpause")
    return f"{nom} est lancé. S'il reste muet, choisis un titre."
