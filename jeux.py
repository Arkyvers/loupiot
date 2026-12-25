"""Repérer un jeu, même en fenêtré ou réduit, à la mémoire graphique que Windows lui compte. Rien n'est lu dans le jeu, donc rien qu'un anti-triche puisse reprocher."""
import re
import threading

import psutil
import pywintypes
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
