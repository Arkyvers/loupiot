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
import win32gui
import win32process

import memoire
import son
from Workspace.GamingGuard.monitor import GO, mesurer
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
           "le bon coin": "https://www.leboncoin.fr/recherche?text={}", "qwant": "https://www.qwant.com/?q={}", "duckduckgo": "https://duckduckgo.com/?q={}",
           "steam": "https://store.steampowered.com/search/?term={}", "twitch": "https://www.twitch.tv/search?term={}", "netflix": "https://www.netflix.com/search?q={}", "allocine": "https://www.allocine.fr/rechercher/?q={}",
           "marmiton": "https://www.marmiton.org/recettes/recherche.aspx?aqt={}", "reddit": "https://www.reddit.com/search/?q={}", "github": "https://github.com/search?q={}", "tiktok": "https://www.tiktok.com/search?q={}",
           "pinterest": "https://www.pinterest.fr/search/pins/?q={}", "cdiscount": "https://www.cdiscount.com/search/10/{}.html", "ebay": "https://www.ebay.fr/sch/i.html?_nkw={}"}
BIEN_ECRIT = {"youtube": "YouTube", "wikipedia": "Wikipédia", "allocine": "AlloCiné", "github": "GitHub", "tiktok": "TikTok", "ebay": "eBay", "duckduckgo": "DuckDuckGo", "leboncoin": "Leboncoin", "le bon coin": "Leboncoin"}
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
    return f"Voilà ce que je trouve sur {BIEN_ECRIT.get(nom, nom.title()) if nom in MOTEURS else 'Internet'} pour « {quoi} »."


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


def _spotify():
    """La fenêtre de Spotify, même cachée près de l'heure, et son titre : celui de la chanson quand elle joue. (None, "") s'il n'est pas ouvert."""
    trouvees = [(None, "")]

    def voir(fenetre, _):
        titre = win32gui.GetWindowText(fenetre)
        if titre and win32gui.GetClassName(fenetre).startswith("Chrome_WidgetWin"):
            try:
                if psutil.Process(win32process.GetWindowThreadProcessId(fenetre)[1]).name().lower() == LECTEURS["Spotify"]:
                    trouvees.append((fenetre, titre))
            except psutil.Error:
                pass
    win32gui.EnumWindows(voir, None)
    return max(trouvees, key=lambda f: (" - " in f[1], bool(f[0])))


def _ordonner(fenetre, ordre):
    """Un ordre précis pour Spotify seul (WM_APPCOMMAND). La touche du clavier, elle, bascule : sans musique, « pause » en lance une, et elle peut viser une vidéo du navigateur."""
    try:
        win32gui.SendMessageTimeout(fenetre, 0x319, fenetre, ordre << 16, 2, 2000)
    except win32gui.error:
        pass  # il est figé : son titre ne changera pas, et la réponse le dira


def _lancer_spotify(attendre):
    """Le titre de sa fenêtre dit si la musique a vraiment commencé."""
    for _ in range(20):
        fenetre, titre = _spotify()
        if fenetre:
            break
        attendre(.5)
    else:
        return "Je n'arrive pas à ouvrir Spotify."
    if " - " in titre:
        return f"Ça joue déjà : {titre}."
    for _ in range(2):
        _ordonner(fenetre, 46)
        for _ in range(12):
            attendre(.25)
            if " - " in (titre := _spotify()[1]):
                return f"C'est lancé : {titre}."
    return "Spotify est ouvert, mais rien ne joue. Donne-moi un titre ou un artiste."


def commander_musique(quoi, attendre=time.sleep):
    """« pause », « lecture », « suivante » ou « precedente ». Rend ce qui s'est vraiment passé : depuis un téléphone, on ne peut pas aller voir."""
    fenetre, titre = _spotify()
    if quoi == "lecture" and fenetre:
        return _lancer_spotify(attendre)
    if " - " in titre:
        _ordonner(fenetre, {"pause": 47, "suivante": 11, "precedente": 12}[quoi])
        for _ in range(12):
            attendre(.25)
            if (nouveau := _spotify()[1]) != titre and (quoi == "pause") != (" - " in nouveau):
                return "C'est en pause." if quoi == "pause" else f"C'est parti : {nouveau}."
        return "Spotify n'a pas réagi."
    if quoi == "pause" and not son.joue():
        return "Rien ne joue en ce moment."
    pyautogui.press({"suivante": "nexttrack", "precedente": "prevtrack"}.get(quoi, "playpause"))
    if quoi != "pause":
        return {"lecture": "J'ai relancé la lecture.", "suivante": "Je passe au suivant.", "precedente": "Je reviens au précédent."}[quoi]
    attendre(1)
    return "C'est en pause." if not son.joue() else "J'ai appuyé sur pause, mais j'entends encore du son sur le PC."


def etat():
    """L'état du PC : [(nom, part de 0 à 100, détail)], et les programmes les plus gourmands."""
    m, noms = mesurer(), {}
    for octets, nom, _ in m["top"]:
        noms[nom.removesuffix(".exe")] = noms.get(nom.removesuffix(".exe"), 0) + octets
    return ([("Processeur", m["cpu"], ""), ("Mémoire", m["ram"].percent, f"{m['ram'].used / GO:.0f} sur {m['ram'].total / GO:.0f} Go")]
            + [(f"Disque {lettre[:1]}", d.percent, f"{d.free / GO:.0f} Go libres") for lettre, d in m["disks"].items() if d],
            "Les plus gourmands en mémoire : " + ", ".join(f"{n} {o / GO:.1f} Go".replace(".", ",") for n, o in noms.items()))


def etat_dit():
    """Le même, en une phrase."""
    (_, processeur, _), (_, memoire_vive, _), *disques = etat()[0]
    return f"Processeur à {processeur:.0f} %, mémoire à {memoire_vive:.0f} %." + (" Il reste " + ", ".join(f"{detail.removesuffix(' libres')} sur {nom[-1]}" for nom, _, detail in disques) + "." if disques else "")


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
    if nom == "Spotify":
        return _lancer_spotify(attendre)
    pyautogui.press("playpause")
    return f"{nom} est lancé. S'il reste muet, choisis un titre."
