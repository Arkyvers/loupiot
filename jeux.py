"""Repérer un jeu, même en fenêtré ou réduit, à la mémoire graphique que Windows lui compte. Rien n'est lu dans le jeu, donc rien qu'un anti-triche puisse reprocher."""
import ctypes
import re
import threading

import psutil
import pywintypes
import win32api
import win32con
import win32gui
import win32pdh

CONNU, INCONNU = 500, 1500  # Mo réservés sur la carte : un jeu de magasin compte dès le premier, tout autre programme absent de la liste dès le second
MAGASINS = re.compile(r"\\(?:steamapps\\common|epic games|gog games|gog galaxy\\games|riot games|ubisoft game launcher\\games|ea games|origin games|xboxgames|rockstar games)\\", re.I)
# Ils peuvent prendre beaucoup de carte sans être des jeux.
AUTRES = re.compile(r"dwm|explorer|chrome|msedge\w*|firefox|brave|opera\w*|vivaldi|zen|vlc|mpv|mpc-\w+|potplayer\w*|plex.*|video\.ui|microsoft\.media\.player|spotify|discord\w*|(?:ms-)?teams|zoom|"
                    r"wallpaper\d*|lively\w*|nvidia.*|losslessscaling|vr(?:server|compositor|monitor)|obs\d*|streamlabs.*|xsplit.*|blender\w*|resolve|adobe.*|afterfx|photoshop|illustrator|lightroom|capcut|cinema 4d|maya|3dsmax|"
                    r"houdini\w*|zbrush|krita|gimp.*|unrealeditor.*|ue4editor.*|unity|godot.*|substance.*|sketchup|fusion360|sldworks|acad|topaz.*|vmware.*|virtualbox.*|vmmem\w*|vmwp|parsec\w*|"
                    r"ollama.*|llama-server|qwen38|lm studio|python\w*|comfyui.*|koboldcpp.*", re.I)
_lecteur, _verrou = None, threading.Lock()


def _carte():
    """{numéro du programme: Mo réservés sur la carte}, même quand il est réduit. Vide si ce Windows ne sait pas le dire."""
    global _lecteur
    with _verrou:
        try:
            if _lecteur is None:
                _lecteur = ()
                demande = win32pdh.OpenQuery()
                _lecteur = demande, win32pdh.AddEnglishCounter(demande, r"\GPU Process Memory(*)\Total Committed")
            if not _lecteur:
                return {}
            win32pdh.CollectQueryData(_lecteur[0])
            lus = win32pdh.GetFormattedCounterArray(_lecteur[1], win32pdh.PDH_FMT_LARGE)
        except pywintypes.error:
            return {}
    pris = {}
    for nom, octets in lus.items():  # « pid_1234_luid_… », une ligne par carte
        if m := re.match(r"pid_(\d+)_", nom):
            pris[int(m[1])] = pris.get(int(m[1]), 0) + octets
    return {numero: octets // 2**20 for numero, octets in pris.items()}


def _programme(fenetre):
    numero = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(fenetre, ctypes.byref(numero))
    return numero.value


CALQUE = 0x20 | 0x80 | 0x08000000  # que la souris traverse, fenêtre d'outil, jamais active : ni un jeu, ni un film
AGRANDIE = 0xC00000 | 0x1000000  # un bord, et agrandie : sur un écran sans barre des tâches, elle le couvre pourtant en entier


def _fenetre(f):
    """(son programme, est-elle sur l'écran principal, le couvre-t-elle en plein écran), ou None si ce n'est pas une vraie fenêtre qu'on voit."""
    u, cachee = ctypes.windll.user32, ctypes.c_int()
    try:
        if not u.IsWindowVisible(f) or u.IsIconic(f) or win32gui.GetWindowLong(f, win32con.GWL_EXSTYLE) & CALQUE or not (ecran := u.MonitorFromWindow(f, 0)):
            return None
        ctypes.windll.dwmapi.DwmGetWindowAttribute(f, 14, ctypes.byref(cachee), 4)  # 14 : cachée par Windows, comme une application suspendue
        if cachee.value:
            return None
        infos, place = win32api.GetMonitorInfo(ecran), win32gui.GetWindowRect(f)
        bords = infos["Monitor"]
        couvre = place[0] <= bords[0] and place[1] <= bords[1] and place[2] >= bords[2] and place[3] >= bords[3]
        return _programme(f), bool(infos["Flags"] & 1), couvre and win32gui.GetWindowLong(f, win32con.GWL_STYLE) & AGRANDIE != AGRANDIE
    except pywintypes.error:  # elle vient de se fermer
        return None


def _connu(numero):
    """Vrai pour un navigateur, un lecteur de films ou un autre programme de la liste : en grand, ce n'est pas un jeu."""
    try:
        return bool(AUTRES.fullmatch(re.sub(r"\.exe$", "", psutil.Process(numero).name(), flags=re.I)))
    except psutil.Error:
        return False


def film():
    """Vrai si ce qui remplit l'écran est un film ou une page, et qu'aucun jeu ne tourne. Il faut se taire, mais la carte graphique reste libre : le 02/01/2027, une vidéo en grand lui faisait rendre la carte après chaque réponse, et six secondes pour la reprendre."""
    return not en_cours() and not plein_ecran(films=False)


def plein_ecran(principal=False, sur=None, films=True):
    """Vrai si un jeu, un film ou une présentation occupe l'écran principal, même quand on est passé sur l'autre pour écrire à quelqu'un ; ou, sauf `principal`, l'écran où l'on est. `sur` : un écran précis, par son numéro pour Windows. Sans `films` : seulement ce qui peut être un jeu.
    Windows a sa propre réponse, mais elle compte le calque invisible que NVIDIA pose sur tout l'écran : il suffisait de baisser ses fenêtres pour « jouer »."""
    u = ctypes.windll.user32
    bureau, f = _programme(u.GetShellWindow()), u.GetTopWindow(0)
    en_grand = lambda vue: bool(vue and vue[2] and vue[0] != bureau and (films or not _connu(vue[0])))
    for _ in range(3000):  # de haut en bas, la première vraie fenêtre de l'écran principal décide
        if not f:
            break
        if (vue := _fenetre(f)) and (vue[1] if sur is None else u.MonitorFromWindow(f, 0) == sur):
            if en_grand(vue):
                return True
            break
        f = u.GetWindow(f, 2)
    return not principal and sur is None and en_grand(_fenetre(u.GetForegroundWindow()))


def en_cours():
    """Le nom du jeu qui a besoin de la carte graphique, ou None."""
    for numero, mo in _carte().items():
        if mo < CONNU:
            continue
        try:
            programme = psutil.Process(numero)
            nom = programme.name()
            if not AUTRES.fullmatch(re.sub(r"\.exe$", "", nom, flags=re.I)) and (mo >= INCONNU or MAGASINS.search(programme.exe())):
                return nom
        except psutil.Error:
            continue  # il vient de se fermer, ou son anti-triche cache son dossier : sa taille le trahira
    return None
