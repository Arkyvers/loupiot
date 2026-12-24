"""Filmer ses jeux. NVIDIA App garde les dernières minutes et dit si c'est vraiment fait ; sans elle, la Game Bar de Windows."""
import json
import os
import re
import time
import urllib.request
import winreg
from pathlib import Path

import pyautogui

NVIDIA = "http://127.0.0.1:13508/mcp"  # l'accès que NVIDIA App ouvre sur ce PC seulement
FILME = r"(?:enregistr|film|captur)(?:e[rsz]?|ons)?"
GARDE = r"(?:enregistr|gard|sauvegard|sauv|captur|film|conserv|clipp?)(?:e[rsz]?)?"
JEU = r"(?:(?:ma|la|cette|notre) (?:partie|game|session)|(?:mon|le|ce) (?:jeu|gameplay|match)|(?:mon |l'|cet )ecran)"
RECENT = re.compile(r"\bce (?:qui|qu'il|que je|qu'on)(?: \w+)?(?: \S+)? (?:viens?t? |pass|fai)|\bce qu(?:i|'il|e je|'on) viens?t?\b|\b(?:ce|le) (?:moment|passage)\b(?! pour)|\b(?:cette |l'|la derniere |ma derniere )action\b|\b(?:dernier|ce) (?:kill|combat|but)\b"
                    r"|\bdernieres? (?:\w+ )?(?:minutes?|secondes?)|\b(?:le |la |ce )?(?:replay|relecture)\b")
FAIT_CLIP = re.compile(r"(?:.*\b)?(?:clipp?e?[ -](?:moi )?(?:ca|le)|(?:fais|faire|prends|garde)(?:[ -]moi)? (?:un |le )clip(?: (?:de|avec) (?:ca|ce .+|l'action|mon jeu|ma partie))?)|(?:.*\bvu ca\W+)?enregistre(?:[ -](?:ca|le))?")
DEBUT = re.compile(rf"(?:(?:vas[ -]y|allez|bon|hey|ok|super)[ ,]+)*(?:{FILME}(?:[ -](?:moi|nous))?(?: (?:une |la )?video de)? {JEU}(?: en video)?|filme(?:[ -]moi)?(?: ca)?|(?:commence|mets[ -]toi|demarre|continue)r? a (?:filmer|enregistrer)(?: {JEU})?|(?:lance|demarre|commence)r? (?:l'|un |une )(?:enregistrement|video de {JEU})(?: video)?(?: de {JEU})?)")
FIN = re.compile(rf"(?:.* )?(?:arrete|arreter|stop|stoppe|coupe|couper|termine|terminer|finis)[ ,]+(?:de |d'|l'|la |cet )?(?:filmer|enregistrer|enregistrement|video de {JEU})(?: {JEU})?")
JAMAIS = re.compile(r"\b(?:ne|pas|jamais|comment|pourquoi|combien|quand|notes?|memoire|rappel|rendez|numero|contact|mails?|hier|demain|j'ai|c'est quoi)\b|\bn'")


def comprendre(cmd):
    """« garder » les dernières minutes, « debut » ou « fin » d'un enregistrement. None : on ne parle pas de filmer."""
    if JAMAIS.search(cmd):
        return None
    if FIN.fullmatch(cmd):
        return "fin"
    if FAIT_CLIP.fullmatch(cmd) or re.search(rf"\b{GARDE}\b", cmd) and RECENT.search(cmd):
        return "garder"
    return "debut" if DEBUT.fullmatch(cmd) else None


def _appeler(outil, **options):
    corps = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": f"nvapp_overlay_{outil}", "arguments": options}}
    requete = urllib.request.Request(NVIDIA, json.dumps(corps).encode(), {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    with urllib.request.urlopen(requete, timeout=8) as recu:
        return json.load(recu)["result"].get("structuredContent") or {}


def dossier():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\NVIDIA Corporation\Global\ShadowPlay\NVSPCAPS") as cle:
            return Path(winreg.QueryValueEx(cle, "DefaultPathW")[0].decode("utf-16-le").strip("\0"))
    except (OSError, UnicodeDecodeError, AttributeError):
        return Path.home() / "Videos"


def game_bar():
    """Vrai si la Game Bar est installée et a le droit d'enregistrer."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\GameDVR") as cle:
            permis = winreg.QueryValueEx(cle, "AppCaptureEnabled")[0]
    except OSError:
        permis = 1
    return bool(permis) and os.path.isdir(os.path.expandvars(r"%LOCALAPPDATA%\Packages\Microsoft.XboxGamingOverlay_8wekyb3d8bbwe"))


def _attendre(condition, secondes=8):
    for _ in range(secondes * 2):
        if condition():
            return True
        time.sleep(.5)
    return False


def _regler(action, voulu, temoin):
    _appeler("capture", action=action, enable=voulu)
    return _attendre(lambda: _appeler("get_status").get(temoin) == voulu)


def _videos():
    return {(str(f), f.stat().st_mtime) for f in dossier().rglob("*.mp4")}


def commander(quoi, accord):
    """N'annonce que ce que NVIDIA confirme."""
    try:
        etat = _appeler("get_status")
        micro = " Ton micro est enregistré aussi." if etat.get("micMode") == "on" else ""
        if quoi == "garder":
            if not etat.get("instantReplayEnabled"):
                if not accord("Ce moment est perdu, la relecture instantanée de NVIDIA est éteinte. Je l'allume pour les prochains ?", "Elle filme tes jeux en continu et ne garde que les dernières minutes, sur ce PC." + micro, vocal=True):
                    return "D'accord, je ne filme rien."
                return "C'est allumé. La prochaine fois, dis « garde ce moment »." + micro if _regler("toggle_instant_replay", True, "instantReplayEnabled") else "NVIDIA n'a pas voulu l'allumer. Essaie avec Alt et Z, pendant le jeu."
            avant = _videos()
            _appeler("capture", action="save_instant_replay")
            return "C'est gardé. La vidéo est dans ton dossier Vidéos, NVIDIA." if _attendre(lambda: _videos() - avant) else "NVIDIA n'a rien enregistré. Il faut être dans un jeu depuis un petit moment."
        filme = etat.get("recordingActive")
        if quoi == "debut":
            if filme:
                return "Je filme déjà."
            return "Je filme. Dis « arrête de filmer » à la fin." + micro if _regler("toggle_recording", True, "recordingActive") else "NVIDIA ne démarre pas l'enregistrement. Il faut être dans un jeu."
        if not filme:
            return "Je ne filmais pas."
        return "C'est arrêté. La vidéo est dans ton dossier Vidéos, NVIDIA." if _regler("toggle_recording", False, "recordingActive") else "NVIDIA filme encore. Arrête-le avec Alt et F9."
    except (OSError, ValueError, KeyError, AttributeError) as e:
        print("Vidéo :", type(e).__name__)
    if not game_bar():
        return "Pour filmer tes jeux, il me faut NVIDIA App, ou la Game Bar de Windows avec les captures autorisées."
    pyautogui.hotkey("win", "alt", "g" if quoi == "garder" else "r")
    return "J'ai demandé à la Game Bar de Windows. Regarde si elle le confirme en haut de l'écran."
