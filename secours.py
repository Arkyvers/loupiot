"""Le secours en ligne : quand un jeu prend toute la carte graphique, le modèle de ce PC ne répond plus. Facultatif, avec le compte Cloudflare gratuit de l'utilisateur.
N'y partent que sa demande, son prénom et leurs derniers échanges en ligne. Jamais sa mémoire, son agenda, ses mails ni son écran."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import deque

import coffre
import colibri
import initiative
import memoire
import profil

ADRESSE = "https://api.cloudflare.com/client/v4/accounts/{}/ai/run/{}"
MISTRAL, LLAMA = "@cf/mistralai/mistral-small-3.1-24b-instruct", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"  # Llama pour agir dans les fenêtres : Mistral s'y fait piéger
PAGE = "https://dash.cloudflare.com/?to=/:account/ai/workers-ai"
COMPTE, JETON = re.compile(r"[0-9a-f]{32}"), re.compile(r"[\w-]{20,200}", re.A)
NVIDIA, NEMOTRON = "https://integrate.api.nvidia.com/v1/chat/completions", "nvidia/nemotron-3.5-lightning-30b-a3b"
# Un rôle, un cerveau : on n'en change qu'après examen (Bancs/). MAINS pilote les curseurs, CODE écrit du code, NEMOTRON parle.
MAINS = CODE = "qwen/qwen4-35b-a3b"  # curseurs 4/4, code 8/10 contre 5/10 pour Nemotron
echanges = deque(maxlen=3)  # (demande, réponse) : seulement ce qui est déjà passé par ici
_sature = 0  # jusqu'à quand le modèle de ce PC est tenu pour bloqué
SILENCE = 8  # secondes sans un mot : NVIDIA est saturé. Mesuré le 25/12/2026 : 37 s avant le premier mot au lieu de 0,3 ; une fois parti, jamais plus de 2 s de silence
_nvidia_sature = 0  # jusqu'à quand on ne l'attend plus pour les gestes
_mot_a_mot = True  # Cloudflare envoie sa réponse au fil de l'eau : premiers mots à 1,3 s au lieu de 1,7 (un essai, le 28/12/2026). Sa documentation dit que ce n'est pas prévu avec un format imposé : s'il refuse un jour, faux jusqu'au prochain démarrage


class Abandon(RuntimeError):
    """L'utilisateur a repris la parole : cette réponse ne sert plus, et le modèle de ce PC n'a pas à prendre la suite."""


def cle_nvidia():
    """La clé d'Untel, ou None en mode privé et dans la version partagée."""
    return None if not memoire.perso() or memoire.reglage("prive") == "oui" else os.environ.get("NVIDIA_API_KEY")


def nemotron():
    """Le choix personnel d'Untel, avec sa clé NVIDIA : Nemotron pense d'abord, le modèle de ce PC prend la suite. Jamais dans la version partagée."""
    return memoire.reglage("nemotron") == "oui" and bool(cle_nvidia())


def pret():
    return nemotron() or memoire.reglage("prive") != "oui" and bool(coffre.lire("secours"))


def _envoyer(compte, jeton, consigne, texte, forme, longueur, delai, modele=MISTRAL, suivre=None, arret=None):
    """`suivre` reçoit la réponse pendant qu'elle s'écrit, et `arret()` l'interrompt. Si Cloudflare n'en veut pas, elle vient d'un bloc."""
    global _mot_a_mot
    corps = {"messages": [{"role": "system", "content": profil.personnaliser(consigne)}, {"role": "user", "content": profil.personnaliser(texte)}],
             "max_tokens": longueur, "temperature": .2, **({"guided_json": forme} if forme else {})}
    requete = lambda plus={}: urllib.request.Request(ADRESSE.format(compte, modele), json.dumps({**corps, **plus}).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {jeton}"})
    if suivre and _mot_a_mot:
        try:
            ecrit = ""
            with urllib.request.urlopen(requete({"stream": True}), timeout=delai) as recu:
                for mot in colibri.mots(recu):
                    if arret and arret():
                        raise Abandon("abandonné")
                    if mot:
                        ecrit += mot
                        suivre(ecrit)
            if ecrit:
                return ecrit
        except urllib.error.HTTPError as e:
            if e.code not in (400, 405, 415, 422, 501):
                raise  # un compte refusé ou épuisé : redemander autrement n'y changerait rien
        _mot_a_mot = False
        print("Cloudflare : pas de mot à mot, la réponse viendra d'un bloc.")
    with urllib.request.urlopen(requete(), timeout=delai) as recu:
        reponse = json.load(recu)["result"]["response"]
    return reponse if isinstance(reponse, str) else json.dumps(reponse, ensure_ascii=False)


def _envoyer_nvidia(consigne, texte, forme, longueur, delai, reflechir=False, modele=NEMOTRON, flux=False):
    """`flux` : mot à mot. `delai` est alors le plus long silence permis, réflexion comprise."""
    corps = {"model": modele, "stream": flux, "messages": [{"role": "system", "content": profil.personnaliser(consigne)}, {"role": "user", "content": profil.personnaliser(texte)}],
             "max_tokens": longueur, "temperature": .2, "chat_template_kwargs": {"enable_thinking": reflechir},
             **({"response_format": {"type": "json_schema", "json_schema": {"name": "avis", "schema": forme}}} if forme else {})}
    requete = urllib.request.Request(NVIDIA, json.dumps(corps).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {os.environ['NVIDIA_API_KEY']}"})
    with urllib.request.urlopen(requete, timeout=delai) as recu:
        reponse = "".join(colibri.mots(recu)) if flux else json.load(recu)["choices"][0]["message"]["content"]
    if not reponse:
        raise ValueError("réponse vide")
    return reponse


def question_difficile(question):
    """« Demande à Nemotron… » : il prend le temps de réfléchir. Seule la question part."""
    if not cle_nvidia():
        return "En mode privé ou sans clé NVIDIA, je ne peux pas demander à Nemotron."
    if memoire.SECRET.search(question):
        return "Il y a un code ou un numéro privé dans ta phrase, je ne l'envoie pas à Nemotron."
    try:
        return _envoyer_nvidia("Réponds en français, juste et clair, en six phrases au plus, faites pour être entendues : ni liste, ni titre. Dis-le si tu n'es pas sûr.", question, None, 6000, 90, True).strip()
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("Nemotron :", getattr(e, "code", type(e).__name__))
        return "Nemotron ne répond pas. Réessaie dans un moment."


def _nvidia_libre():
    return bool(cle_nvidia()) and time.monotonic() >= _nvidia_sature


def chez_qui(intime=False, relais=False):
    """Qui verra le texte de la fenêtre, pour le dire avant d'agir. `intime` : jamais NVIDIA, son service d'essai interdit les données personnelles.
    `relais` : Colibrì attend sur ce PC ; Cloudflare, lui, reste pour les jeux."""
    if not memoire.perso() or memoire.reglage("prive") == "oui":
        return None
    return " et ".join(nom for nom, la in (("NVIDIA", not intime and (_nvidia_libre() if relais else cle_nvidia())), ("Cloudflare", not relais and coffre.lire("secours"))) if la) or None


def agir(consigne, texte, intime=False, relais=False):
    """Les prochains gestes dans une fenêtre, pour controle.py : NVIDIA, puis Cloudflare sauf si Colibrì prend le relais. RuntimeError si personne ne répond."""
    global _nvidia_sature
    cloudflare = not relais and coffre.lire("secours")
    try:
        if not intime and (_nvidia_libre() or cle_nvidia() and not (relais or cloudflare)):  # d'abord : aussi juste que les autres en vrai, et le plus rapide
            try:
                return _envoyer_nvidia(consigne, texte, None, 4000, SILENCE if relais or cloudflare else 45, True, MAINS, flux=True)  # sans réfléchir, il rate la Calculatrice à chaque fois
            except (OSError, ValueError, KeyError, TypeError) as e:
                print("NVIDIA :", getattr(e, "code", type(e).__name__))
                _nvidia_sature = time.monotonic() + 600
                if not cloudflare:
                    raise
        if not cloudflare:
            raise OSError("personne d'autre en ligne")
        return _envoyer(*json.loads(cloudflare), consigne, texte, None, 1200, 20, LLAMA)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"Mains en ligne indisponibles ({getattr(e, 'code', type(e).__name__)})") from None


def demander(consigne, texte, forme=None, longueur=700, delai=20, suivre=None, arret=None):
    try:
        if nemotron():
            return _envoyer_nvidia(consigne, texte, forme, longueur, min(delai, 12))
        return _envoyer(*json.loads(coffre.lire("secours")), consigne, texte, forme, longueur, delai, suivre=suivre, arret=arret)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"Secours en ligne indisponible ({getattr(e, 'code', type(e).__name__)})") from None


def ou_pc(sur_pc, en_ligne):
    """Le modèle de ce PC, et le secours s'il ne répond pas. Pendant un jeu, le secours d'abord : charger le modèle ferait ramer le jeu pour rien."""
    global _sature
    if not en_ligne or not pret():
        return sur_pc()
    d_abord = nemotron() or initiative.carte_prise() or time.monotonic() < _sature
    if d_abord:
        try:
            return en_ligne()
        except Abandon:
            raise
        except (RuntimeError, ValueError) as e:
            print("Secours :", e if isinstance(e, RuntimeError) else type(e).__name__)
    try:
        return sur_pc()
    except RuntimeError:
        if d_abord:
            raise
        _sature = time.monotonic() + 600
        return en_ligne()


def brancher(compte, jeton):
    """Une vraie question d'essai, puis les accès vont au coffre."""
    compte, jeton = (compte or "").strip().lower(), (jeton or "").strip()
    if not COMPTE.fullmatch(compte) or not JETON.fullmatch(jeton):
        return "Ça ne ressemble pas à un identifiant de compte et à un jeton Cloudflare. Reprends-les avec le bouton « Copier » de leur page."
    try:
        _envoyer(compte, jeton, "Réponds en français.", "Dis bonjour.", {"type": "object", "required": ["reponse"], "properties": {"reponse": {"type": "string"}}}, 60, 20)
    except urllib.error.HTTPError as e:
        print("Secours :", e.code)
        return {429: "Cloudflare répond que la part gratuite du jour est finie. Réessaie demain."}.get(e.code, "Cloudflare refuse ces accès. Vérifie que le jeton vient bien de la page Workers AI.")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("Secours :", type(e).__name__)
        return "Je n'arrive pas à joindre Cloudflare. Réessaie dans un moment."
    coffre.garder("secours", json.dumps([compte, jeton]))
    return "C'est fait, le secours m'a répondu. Pendant tes jeux, je réfléchirai en ligne."
