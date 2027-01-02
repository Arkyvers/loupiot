"""Les fenêtres de Windows, sans cerveau ni curseur : changer d'écran, prendre une moitié, agrandir, réduire, remettre, fermer. Chaque geste est vérifié avant d'être annoncé."""
import ctypes
import difflib
import os
import math
import re
import threading
import time
from ctypes import wintypes

import psutil
import win32api
import win32con
import win32gui
import win32process

import tournures
from Workspace.assistant_local import normaliser

_derniere = None  # (fenêtre, sa place d'avant, quand) : « non, l'autre », « remets-le comme avant »
SUITE = 60  # secondes pendant lesquelles « le » parle encore d'elle

NAVIGATEURS = "msedge", "chrome", "firefox", "brave", "opera", "vivaldi"
ALIAS = {"navigateur": NAVIGATEURS, "internet": NAVIGATEURS, "edge": ("msedge",), "microsoft edge": ("msedge",), "google": ("chrome",), "google chrome": ("chrome",), "explorateur": ("explorer",), "explorateur de fichiers": ("explorer",), "dossier": ("explorer",), "dossiers": ("explorer",),
         "fichiers": ("explorer",), "bloc notes": ("notepad",), "terminal": ("windowsterminal", "powershell", "cmd"), "word": ("winword",), "vs code": ("code",), "visual studio code": ("code",), "steam": ("steam", "steamwebhelper"), "star citizen": ("starcitizen", "rsi launcher"), "teams": ("ms-teams", "teams")}

_VERBE = r"(?:(?:re)?(?:me[ts]s?|mettre)|(?:deplace|bouge|passe|bascule|glisse|pousse|ramene|transfere|balance|colle|decale|envoie)[rsz]?|envoyer)(?: moi)?"
_OUVRE = r"(?:ouvre|ouvrir|(?:lance|demarre|affiche)[rz]?)(?: moi)?"
_LIEU = (r"(?:(?:l'|le |mon |ton |un )?(?:(?P<rang>autre|deuxieme|second|2 ?e(?:me)?|2nd|troisieme|3 ?e(?:me)?|premier|1 ?er|principal|secondaire) (?:ecran|moniteur)s?|(?:ecran|moniteur) (?:numero |n )?(?P<n>\d|un|deux|trois|principal|secondaire)"
         r"|(?:ecran|moniteur) (?:de |d'|du |a )(?:la )?(?P<cote>gauche|droite|a cote|cote|haut|bas|milieu))|l'(?P<seul>autre)(?: cote)?)")
RANGS = {"autre": "autre", "a cote": "autre", "cote": "autre", "deuxieme": 2, "second": 2, "2nd": 2, "secondaire": 2, "deux": 2, "troisieme": 3, "trois": 3, "premier": 1, "principal": 1, "un": 1}
# (geste, motif, faut-il que la fenêtre existe déjà) : un écran est nommé, ou c'est une fenêtre qu'on voit ; sinon la phrase parle d'autre chose
GESTES = [(geste, re.compile(motif), existe) for geste, motif, existe in (
    ("bureau", r"(?:(?:montre|affiche)[rz]?|va sur|retourne sur)(?: moi)? (?:le |mon )?bureau|(?:reduis|reduire|minimise[rz]?|cache[rz]?) (?:tout|(?:toutes )?(?:les|mes) fenetres)", False),
    ("tout remettre", r"(?:remets?|remettre|reaffiche[rz]?|restaure[rz]?) (?:tout|(?:toutes )?(?:les|mes) fenetres)", False),
    ("annuler", r"(?:remets?|remettre|replace[rz]?)(?: (?:le|la|ca))? (?:comme avant|ou (?:il|elle|c')? ?etait|a sa place)", False),
    ("ecran", rf"(?P<verbe>{_VERBE}|{_OUVRE}) (?P<qui>.+?) (?:sur|vers|dans|a) {_LIEU}", False),
    ("ecran", r"change[rz]? (?:(?P<qui>.+?) )?d'(?:ecran|moniteur)", False),
    ("ecran", rf"{_VERBE} (?P<qui>.+?) (?:sur|vers) (?:le |l')?(?P<rang>deuxieme|second|2 ?e(?:me)?|troisieme|3 ?e(?:me)?|premier|1 ?er)", True),
    ("moities", rf"{_VERBE} (?P<qui>.+?) a (?P<cote>gauche|droite) et (?P<qui2>.+?) a (?:gauche|droite)", True),
    ("moities", rf"{_VERBE} (?P<qui>.+?) (?:et|a cote de) (?P<qui2>.+?)(?: cote a cote)?", True),
    ("moitie", rf"{_VERBE} (?P<qui>.+?) (?:a |sur |dans )?(?:la )?moitie (?:de )?(?P<cote>gauche|droite)(?: de l'ecran)?", True),
    ("moitie", rf"{_VERBE} (?P<qui>.+?) (?:a|sur la) (?P<cote>gauche|droite) de l'ecran", True),
    ("cote", rf"{_VERBE} (?P<qui>.+?) (?:a|sur la|du cote) (?P<cote>gauche|droite)", True),
    ("grande", rf"(?:agrandi[srt]?|agrandir|maximise[rz]?) (?P<qui>.+)", True), ("grande", rf"{_VERBE} (?:(?P<qui>.+?) )?en (?:plein ecran|grand)", True),
    ("normale", rf"{_VERBE} (?P<qui>.+?) en (?:petit|fenetre|taille normale)", True), ("normale", r"restaure[rz]? (?P<qui>.+)", True),
    ("reduite", r"(?:minimise[rz]?|reduis|reduire|reduit) (?P<qui>.+)", True), ("fermer", r"(?:ferme|quitte)[rz]? (?P<qui>.+)", True))]
ENCORE = re.compile(rf"(?:non |mais )*(?:{_VERBE} (?:le|la|ca) )?(?:plutot )?(?:sur )?{_LIEU}")
DEVANT = ""  # « cette fenêtre » : celle qu'il regarde. None, « le », « ça » : celle dont on parle, sinon celle qu'il regarde
PRONOM = re.compile(r"le|la|ca|cela")
CELLE_CI = re.compile(r"(?:cette|la|ma) (?:fenetre|page|appli(?:cation)?)|l'appli(?:cation)?|ce (?:programme|logiciel)")
ARTICLES = re.compile(r"^(?:(?:la |les |ma )?fenetres? (?:de |du |d')?|(?:l'|une )?(?:appli(?:cation)?) (?:de |d')?|le (?:logiciel|programme|jeu) |(?:le|la|les|mon|ma|mes|un|une|du|de) |l'|d')+")
AILLEURS = re.compile(r"\b(?:son|volume|musique|chanson|lumieres?|leds?|lampes?|tele|tv|luminosite|voix|micro|reveil|alarme|minuteur|rappels?|cartes?|toi|ta fenetre|capture|image)\b")


# --- Ce que Windows montre

def ecrans():
    """Les écrans branchés, le principal d'abord puis du plus proche au plus loin : (sa place, sa place sans la barre des tâches)."""
    trouves = [win32api.GetMonitorInfo(m) for m, *_ in win32api.EnumDisplayMonitors()]
    milieu = lambda i: ((i["Monitor"][0] + i["Monitor"][2]) / 2, (i["Monitor"][1] + i["Monitor"][3]) / 2)
    x, y = next((milieu(i) for i in trouves if i["Flags"] & 1), (0, 0))
    trouves.sort(key=lambda i: (not i["Flags"] & 1, abs(milieu(i)[0] - x) + abs(milieu(i)[1] - y)))
    return [(i["Monitor"], i["Work"]) for i in trouves]


def _numeros():
    """{place d'un écran: son numéro dans les Paramètres de Windows}"""
    trouves = [win32api.GetMonitorInfo(m) for m, *_ in win32api.EnumDisplayMonitors()]
    return {i["Monitor"]: int(n[0]) for i in trouves if (n := re.search(r"\d+$", i["Device"]))}


def _cachee(h):
    """Windows garde des fenêtres « visibles » que personne ne voit : applications endormies, autre bureau virtuel."""
    oui = wintypes.DWORD()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(oui), 4)
    return bool(oui.value)


def ouvertes():
    """(fenêtre, programme, titre), de la plus proche de l'utilisateur à la plus lointaine. Jamais celles de l'assistant."""
    siens, vues = {os.getpid(), *(p.pid for p in psutil.Process().children(recursive=True))}, []

    def voir(h, _):
        try:
            if not win32gui.IsWindowVisible(h) or win32gui.GetWindow(h, win32con.GW_OWNER) or win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
                return
            titre, numero = win32gui.GetWindowText(h).strip(), win32process.GetWindowThreadProcessId(h)[1]
            if titre and numero not in siens and win32gui.GetClassName(h) not in ("Progman", "WorkerW", "Shell_TrayWnd") and not _cachee(h):
                vues.append((h, psutil.Process(numero).name().lower().removesuffix(".exe"), titre))
        except (win32gui.error, psutil.Error):
            pass  # elle vient de se fermer
    win32gui.EnumWindows(voir, None)
    return vues


def _serre(texte):
    return re.sub(r"[^a-z0-9]", "", normaliser(texte))


def _note(nom, programme, titre):
    """4 : c'est ce programme. 3 : son titre le dit. 2 : ça y ressemble. 0 : rien à voir."""
    nom = normaliser(nom)
    n, p = _serre(nom), _serre(programme)
    if not n:
        return 0
    if programme in ALIAS.get(nom, ()) or n == p:
        return 4
    if re.search(rf"\b{re.escape(nom)}\b", normaliser(titre)) or len(n) >= 4 and (n in p or n in _serre(titre)):
        return 3
    return 2 * (max(difflib.SequenceMatcher(None, n, _serre(m)).ratio() for m in (p, *re.split(r" [-–—|] ", titre))) >= .8)


def trouver(nom, sur=2):
    """La fenêtre qui porte ce nom, la plus proche de l'utilisateur à égalité. None : celle dont on parle, sinon celle qu'il regarde. DEVANT : celle qu'il regarde."""
    vues = ouvertes()
    if not nom:
        if nom is None and _derniere and time.monotonic() - _derniere[2] < SUITE and any(h == _derniere[0] for h, *_ in vues):
            return _derniere[0]
        active = win32gui.GetForegroundWindow()
        return next((h for h, *_ in vues if h == active), vues[0][0] if vues else None)
    notes = [(_note(nom, programme, titre), -k, h) for k, (h, programme, titre) in enumerate(vues)]
    note, _, h = max(notes, default=(0, 0, None))
    return h if note >= sur else None


# --- Ce qu'il demande

def _nom(qui):
    """« la fenêtre de Discord » : « discord ». « le », « ça » : None. « cette fenêtre » : DEVANT."""
    qui = re.sub(r"\b(?:discorde|discount|disco|dis ?corde?s?)\b", "discord", (qui or "cette fenetre").strip())  # ce que l'écoute en écrit
    return None if PRONOM.fullmatch(qui) else DEVANT if CELLE_CI.fullmatch(qui) else ARTICLES.sub("", qui).strip()


def _comme_il_l_a_dit(nom, ordre):
    """« youtube » redevient « YouTube » : ses majuscules et ses accents à lui."""
    plat = "".join(normaliser(c)[:1] or c for c in ordre.replace("-", " "))
    place = plat.find(nom) if nom else -1
    return ordre[place:place + len(nom)] if place >= 0 else nom


def _lieu(m):
    m = {"n": None, "seul": None, **m.groupdict()}
    rang = m["rang"] or m["n"] or m["seul"]
    if rang:
        return RANGS.get(rang) or int(re.match(r"\d", rang)[0])
    return RANGS.get(m["cote"], m["cote"])


def comprendre(ordre):
    """(geste, quelle fenêtre, où) si la phrase parle d'une fenêtre, sinon None."""
    _, nu = tournures.nettoyer(ordre)
    nu = re.sub(r"\b(?:2|deux) ?z(?:iemes?)?\b", "2e", nu)  # « le deuxième », écrit « le 2 Z »
    if AILLEURS.search(nu) and not re.search(r"\b(?:ecran|moniteur)\b", nu) or AILLEURS.search(nu) and re.search(r"\bcapture\b", nu):
        return None
    for geste, motif, existe in GESTES:
        if not (m := motif.fullmatch(nu)):
            continue
        cases = m.groupdict()
        if geste in ("bureau", "tout remettre"):
            return geste, None, None
        if geste == "annuler":
            return (geste, None, None) if _derniere and time.monotonic() - _derniere[2] < SUITE else None
        qui = _nom(cases.get("qui"))
        if geste == "ecran":
            return "ecran", _comme_il_l_a_dit(qui, ordre), _lieu(m) if "rang" in cases else "autre"
        if geste == "fermer" and qui is None:  # « ferme ça » : sa carte à elle
            return None
        noms = [qui, _nom(cases["qui2"])] if "qui2" in cases else [qui]
        if existe and any(nom and not trouver(nom, 3) for nom in noms):
            continue
        if geste == "moities":
            return geste, noms if cases.get("cote") != "droite" else noms[::-1], None
        return geste, _comme_il_l_a_dit(qui, ordre), cases.get("cote")
    if _derniere and time.monotonic() - _derniere[2] < SUITE and (m := ENCORE.fullmatch(nu)):
        return "ecran", None, _lieu(m)
    return None


# --- Ce qu'elle fait

curseurs = None  # jarvis_vocal y met ses curseurs : une fonction qui reçoit [(x, y, clic)]. Sans elle, les fenêtres se déplacent toutes seules
NOSIZE, SANS_ATTENDRE = win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE, 0x4000  # SWP_ASYNCWINDOWPOS : une application lente ne fait pas saccader les autres


def _emmener(cibles):
    """[(fenêtre, sa place : x, y, largeur, hauteur)]. Un curseur attrape chaque fenêtre par son titre et l'emmène, toutes en même temps ; à l'arrivée, elle prend sa taille."""
    if curseurs and len(cibles) <= 3:
        departs = [win32gui.GetWindowRect(h) for h, _ in cibles]
        prises = [((g + d) // 2, t + 14) for g, t, d, _ in departs]
        poses = [(int(x + l / 2), int(y + 14)) for _, (x, y, l, _) in cibles]
        try:
            curseurs([(x, y, True) for x, y in prises])
            time.sleep(.34)
            curseurs([(x, y, False) for x, y in poses])
            debut, courbes = time.perf_counter(), []
            for (x0, y0), (x1, y1) in zip(prises, poses):  # le même chemin et la même allure que ses curseurs (cartes.Curseur.aller)
                loin = math.hypot(x1 - x0, y1 - y0)
                courbes.append(((x0, y0), ((x0 + x1) / 2 - (y1 - y0) * .16, (y0 + y1) / 2 + (x1 - x0) * .16), (x1, y1), int(min(300, 130 + loin * .2)) / 1000))
            while (e := time.perf_counter() - debut) < .3:
                for (h, _), (g, t, _, _), (a, b, c, duree) in zip(cibles, departs, courbes):
                    p = min(1.0, e / duree)
                    p = 4 * p ** 3 if p < .5 else 1 - (2 - 2 * p) ** 3 / 2
                    x, y = (a[k] * (1 - p) ** 2 + b[k] * 2 * p * (1 - p) + c[k] * p * p for k in (0, 1))
                    win32gui.SetWindowPos(h, win32con.HWND_TOP, int(g + x - a[0]), int(t + y - a[1]), 0, 0, NOSIZE | SANS_ATTENDRE)
                time.sleep(.011)
        except win32gui.error as e:
            print("Curseurs :", e.args[0])
        finally:
            curseurs([])
    for h, (x, y, l, H) in cibles:
        _poser(h, x, y, l, H)


def _sur(h, places):
    """L'écran où se trouve l'essentiel de cette fenêtre."""
    if win32gui.GetWindowPlacement(h)[1] == win32con.SW_SHOWMINIMIZED:
        g, t, d, b = win32gui.GetWindowPlacement(h)[4]
    else:
        g, t, d, b = win32gui.GetWindowRect(h)
    commun = lambda z: max(0, min(d, z[2]) - max(g, z[0])) * max(0, min(b, z[3]) - max(t, z[1]))
    return max(range(len(places)), key=lambda k: commun(places[k][0]))


def _dire_ecran(k, places):
    xs, ys = [(z[0] + z[2]) / 2 for z, _ in places], [(z[1] + z[3]) / 2 for z, _ in places]
    if max(xs) - min(xs) >= max(ys) - min(ys):
        return "l'écran " + ("de gauche" if xs[k] == min(xs) else "de droite" if xs[k] == max(xs) else "du milieu")
    return "l'écran " + ("du haut" if ys[k] == min(ys) else "du bas" if ys[k] == max(ys) else "du milieu")


def _viser(ou, ici, places):
    """Le numéro de l'écran voulu, ou None s'il n'existe pas."""
    if ou == "autre":
        return (ici + 1) % len(places)
    if isinstance(ou, int):
        numeros = _numeros() if len(places) > 2 else {}  # à trois, ce sont les numéros que montre Windows ; à deux, « le deuxième » est simplement l'autre
        return next((k for k, (z, _) in enumerate(places) if numeros.get(z) == ou), ou - 1 if 1 <= ou <= len(places) and ou not in numeros.values() else None)
    axe = lambda k: sum(places[k][0][(0 if ou in ("gauche", "droite", "milieu") else 1)::2])
    rangs = sorted(range(len(places)), key=axe)
    return rangs[len(rangs) // 2] if ou == "milieu" else rangs[0 if ou in ("gauche", "haut") else -1]


def _bords(h):
    """Les bords invisibles que Windows laisse autour d'une fenêtre : gauche, haut, droite, bas."""
    vus, r = wintypes.RECT(), win32gui.GetWindowRect(h)
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 9, ctypes.byref(vus), 16):
        return 0, 0, 0, 0
    bords = vus.left - r[0], vus.top - r[1], r[2] - vus.right, r[3] - vus.bottom
    return bords if all(0 <= v <= 12 for v in bords) else (7, 0, 7, 7)  # sur un écran d'un autre zoom, Windows répond dans une autre mesure


def _poser(h, x, y, l, H):
    """Deux fois : en changeant d'écran, un programme peut se redessiner à une autre échelle."""
    for _ in range(2):
        win32gui.SetWindowPos(h, win32con.HWND_TOP, int(x), int(y), int(l), int(H), win32con.SWP_NOACTIVATE)


def _normale(h):
    """Ni agrandie ni réduite. Rend vrai si elle était agrandie."""
    drapeaux, montre = win32gui.GetWindowPlacement(h)[:2]
    if montre != win32con.SW_SHOWNORMAL:
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
        if montre == win32con.SW_SHOWMINIMIZED and win32gui.GetWindowPlacement(h)[1] == win32con.SW_SHOWMAXIMIZED:
            win32gui.ShowWindow(h, win32con.SW_RESTORE)  # réduite, elle était agrandie avant
            return True
    return montre == win32con.SW_SHOWMAXIMIZED


def _deplacer(h, vers, places):
    """Sur cet écran, à la même place et de la même taille si elle y tient. Agrandie, elle le reste."""
    ici, agrandie = _sur(h, places), None
    agrandie = _normale(h)
    g, t, d, b = win32gui.GetWindowRect(h)
    (x0, y0, x1, y1), (X0, Y0, X1, Y1) = places[ici][1], places[vers][1]
    l, H = min(d - g, X1 - X0), min(b - t, Y1 - Y0)
    part = lambda place, libre: max(0.0, min(1.0, place / libre)) if libre > 0 else 0.0
    if (x1 - x0, y1 - y0) == (X1 - X0, Y1 - Y0):
        x, y = X0 + max(0, min(g - x0, X1 - X0 - l)), Y0 + max(0, min(t - y0, Y1 - Y0 - H))
    else:
        x, y = X0 + part(g - x0, x1 - x0 - (d - g)) * (X1 - X0 - l), Y0 + part(t - y0, y1 - y0 - (b - t)) * (Y1 - Y0 - H)
    _emmener([(h, (x, y, l, H))])
    if agrandie:
        win32gui.ShowWindow(h, win32con.SW_MAXIMIZE)


def _moitie(h, cote, zone):
    """Sa place pour occuper cette moitié d'écran. Elle sort d'abord du plein écran."""
    _normale(h)
    x0, y0, x1, y1 = zone
    large, (mg, mh, md, mb) = (x1 - x0) // 2, _bords(h)
    return (x0 if cote == "gauche" else x1 - large) - mg, y0 - mh, large + mg + md, y1 - y0 + mh + mb


def _tout(reduire):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    bureau = win32com.client.Dispatch("Shell.Application")
    bureau.MinimizeAll() if reduire else bureau.UndoMinimizeALL()


def _fermer_l_onglet(h, nom):
    """« Ferme YouTube » : cette page, jamais tout le navigateur. Le raccourci ne part que si elle est vraiment devant."""
    import controle
    import pyautogui
    try:
        controle._devant(h)
    except RuntimeError:
        return f"Je n'arrive pas à passer sur {nom}. Je n'ai rien fermé."
    pyautogui.hotkey("ctrl", "w")
    return "J'ai fermé l'onglet."


def _retenir(h):
    global _derniere
    _derniere = h, win32gui.GetWindowPlacement(h), time.monotonic()


def _suivre(programme, avant, vers, secondes=12):
    """Beaucoup de programmes montrent une petite fenêtre avant la vraie : la vraie va aussi sur le bon écran."""
    fin = time.monotonic() + secondes
    while time.monotonic() < fin:
        time.sleep(.4)
        places = ecrans()
        for h, p, _ in ouvertes():
            if p == programme and h not in avant:
                avant.add(h)
                if vers < len(places) and _sur(h, places) != vers:
                    try:
                        _deplacer(h, vers, places)
                    except win32gui.error:
                        return


def _attendre(nom, avant, secondes=20):
    """La fenêtre qui vient de s'ouvrir : celle qui porte ce nom, sinon la première nouvelle."""
    fin = time.monotonic() + secondes
    while time.monotonic() < fin:
        if h := trouver(nom, 3) or next((h for h, *_ in ouvertes() if h not in avant), None):
            return h
        time.sleep(.3)
    return None


def faire(geste, qui, ou, ouvrir=None):
    """Fait le geste, vérifie, et rend la phrase vraie à dire. `ouvrir(nom)` lance un programme et rend ce qu'il faut en dire."""
    places, dit = ecrans(), (qui if isinstance(qui, str) else "")
    nom = dit[:1].upper() + dit[1:] if dit else "la fenêtre"
    try:
        if geste in ("bureau", "tout remettre"):
            _tout(geste == "bureau")
            return "Voilà ton bureau." if geste == "bureau" else "Tes fenêtres sont revenues."
        if geste == "moities":
            paire = [trouver(n, 3) for n in qui]
            if None in paire or paire[0] == paire[1]:
                return "Je ne vois pas ces deux fenêtres ouvertes."
            zone = places[_sur(paire[1], places)][1]
            _emmener([(h, _moitie(h, cote, zone)) for h, cote in zip(paire, ("gauche", "droite"))])
            return "Voilà, côte à côte."
        h, neuve = trouver(qui), False
        if not h and geste == "ecran" and ouvrir and qui:
            vers, avant = _viser(ou, 0, places), {h for h, *_ in ouvertes()}
            if vers is None or len(places) < 2:
                return _manque(places)
            reponse = ouvrir(qui)
            if not reponse or reponse.startswith("Je ne trouve"):
                return reponse or f"Je ne vois pas {nom} ouvert."
            if not (h := _attendre(qui, avant)):
                return f"{nom} tarde à s'ouvrir. Redemande-moi quand sa fenêtre est là."
            neuve, programme = True, next((p for f, p, _ in ouvertes() if f == h), "")
            threading.Thread(target=_suivre, args=(programme, avant | {h}, vers), daemon=True).start()
        if not h:
            return f"Je ne vois pas {nom} ouvert." if qui else "Je ne vois aucune fenêtre ouverte."
        if geste == "annuler":
            avant = _derniere[1]
            _normale(h)
            x0, y0, x1, y1 = avant[4]
            _poser(h, x0, y0, x1 - x0, y1 - y0)
            if avant[1] != win32con.SW_SHOWNORMAL:
                win32gui.ShowWindow(h, win32con.SW_MAXIMIZE if avant[1] == win32con.SW_SHOWMAXIMIZED else win32con.SW_MINIMIZE)
            return "Je l'ai remis comme avant."
        ici = _sur(h, places)
        if geste == "cote":  # « à gauche » : l'écran d'à côté s'il y en a un, sinon la moitié. « La moitié gauche » : toujours la moitié
            geste = "ecran" if any((z[0] < places[ici][0][0]) if ou == "gauche" else (z[2] > places[ici][0][2]) for z, _ in places) else "moitie"
        if geste == "ecran":
            if len(places) < 2 or (vers := _viser(ou, ici, places)) is None:
                return _manque(places)
            nom_ = nom[:1].upper() + nom[1:]
            if vers == ici and not neuve and win32gui.GetWindowPlacement(h)[1] != win32con.SW_SHOWMINIMIZED:
                return f"{nom_} est déjà sur {_dire_ecran(ici, places)}."
            _retenir(h)
            _deplacer(h, vers, places)
            return f"C'est fait. {nom_} est sur {_dire_ecran(vers, places)}." if _sur(h, places) == vers else f"Je n'ai pas réussi à déplacer {nom}."
        _retenir(h)
        if geste == "moitie":
            _emmener([(h, _moitie(h, ou, places[ici][1]))])
            return "C'est fait."
        if geste == "fermer":
            programme = next((p for f, p, _ in ouvertes() if f == h), "")
            if qui and programme in NAVIGATEURS and _note(qui, programme, "") < 4:
                return _fermer_l_onglet(h, nom)
            memes = [f for f, p, t in ouvertes() if p == programme and p != "explorer" and _note(qui, p, t) == 4] if qui else []
            for f in memes or [h]:
                win32gui.PostMessage(f, win32con.WM_CLOSE, 0, 0)
            for _ in range(10):
                if not any(f in (memes or [h]) for f, *_ in ouvertes()):
                    return "C'est fermé."
                time.sleep(.2)
            return f"J'ai demandé à {nom} de se fermer. S'il te pose une question, réponds-lui."
        win32gui.ShowWindow(h, {"grande": win32con.SW_MAXIMIZE, "reduite": win32con.SW_MINIMIZE, "normale": win32con.SW_RESTORE}[geste])
        return "C'est fait."
    except win32gui.error as e:
        print("Fenêtre :", geste, e.args[0])
        return f"Windows me l'interdit : {nom} tourne sans doute en administrateur." if e.args[0] == 5 else f"Je n'ai pas réussi avec {nom}."


def _manque(places):
    combien = {2: "deux", 3: "trois", 4: "quatre"}.get(len(places), str(len(places)))
    return "Je ne vois qu'un seul écran branché." if len(places) < 2 else f"Je ne vois que {combien} écrans branchés."
