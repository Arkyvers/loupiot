"""L'oreille de JARVIS : elle écoute sur ce PC et ne retient que ce qui s'adresse à lui."""
import difflib
import os
import re
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
import faster_whisper.transcribe as whisper

import profil
from Workspace.assistant_local import normaliser

NOM = re.compile(r"\b[jg]['’]?\s?h?[ae]r?v[iy](?:s+e?|ce|x|t|e)?\b", re.I)
AVANT_LE_NOM = re.compile(r"(?:(?:dis[- ]moi|dis|s['’]il te pla[iî]t|hey|hé|eh|ok|oui|non|bon|alors|et|euh|allez|écoute|attends|salut|bonjour|bonsoir|coucou|merci|allô)\W*)*", re.I)
INVENTIONS = re.compile(r"sous-titr|amara\.org|cette vidéo|abonnez-vous", re.I)  # ce que Whisper écrit quand il n'entend que du bruit
LIVRE = Path(__file__).resolve().parent / "Modeles" / "whisper-small"  # fourni avec la version partagée
PONCTUATION = " ,.!?:;-"


def trouver_nom(texte):
    """Où son nom est prononcé : (début, fin), ou None. Un nom choisi est comparé à l'oreille : « Nauva » vaut « Nova »."""
    nom = profil.assistant()
    if nom == "Jarvis":
        trouve = NOM.search(texte)
        return trouve and trouve.span()
    son = lambda t: re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z]", "", normaliser(t)).replace("ph", "f").replace("au", "o").replace("eau", "o").replace("y", "i").replace("qu", "k").replace("c", "k"))
    mots, combien, voulu = list(re.finditer(r"[^\W\d_]+", texte)), len(nom.split()), son(nom)
    for k in range(len(mots) - combien + 1):
        entendu = son(" ".join(m[0] for m in mots[k:k + combien]))
        if entendu == voulu or len(voulu) >= 5 and difflib.SequenceMatcher(None, entendu, voulu).ratio() >= .8:
            return mots[k].start(), mots[k + combien - 1].end()
    return None

_completer = whisper.pad_or_trim


def _fenetre_courte(son, longueur=3000, **options):
    """Whisper complète chaque phrase à 30 s. Dix secondes suffisent, trois fois plus vite."""
    return _completer(son, min(longueur, max(1000, son.shape[-1] + 200)), **options)


whisper.pad_or_trim = _fenetre_courte


class Oreille:
    def __init__(self):
        self.modele = whisper.WhisperModel(str(LIVRE) if LIVRE.exists() else "small", device="cpu", compute_type="int8", cpu_threads=5)

    def entendre(self, son):
        """Le texte d'un son (float32, 16 kHz), vide si personne ne parle."""
        segments, _ = self.modele.transcribe(son, language="fr", beam_size=5, temperature=0, condition_on_previous_text=False,
                                             without_timestamps=True, max_new_tokens=80, hotwords=profil.assistant())
        texte = " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.35)
        return "" if INVENTIONS.search(texte) else texte


def appel(texte):
    """(JARVIS est appelé, la phrase sans son nom). None quand son nom est au milieu : « J'ai montré Jarvis à Léo » parle de lui, pas à lui."""
    nom = trouver_nom(texte)
    if not nom:
        return False, texte
    avant, apres = texte[:nom[0]].strip(PONCTUATION), texte[nom[1]:].strip(PONCTUATION)
    if not apres:
        return not re.search(r"\b(?:à|de|avec|pour|par|sur)$", avant, re.I), avant
    return (True, apres) if AVANT_LE_NOM.fullmatch(avant) else (None, texte)


def retirer_nom(texte):
    nom = trouver_nom(texte)
    return " ".join((texte[:nom[0]] + " " + texte[nom[1]:]).split()) if nom else texte


def sans_nom(texte):
    """La phrase d'un traducteur plus précis, quand on sait déjà que JARVIS est appelé : « Guy Gervi tu peux » devient « tu peux »."""
    nom = trouver_nom(texte)
    if not nom:
        return texte
    avant, apres = texte[:nom[0]].strip(PONCTUATION), texte[nom[1]:].strip(PONCTUATION)
    return (apres if nom[0] <= 12 else texte) if apres else avant


def est_echo(entendu, dit):
    """Le micro a-t-il surtout repris ce que JARVIS vient de dire ?"""
    a, b = (set(re.findall(r"[a-z0-9]{2,}", normaliser(t))) for t in (entendu, dit))
    return len(a) >= 3 and len(a & b) / len(a) >= 0.6
