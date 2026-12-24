"""Le secours en ligne : quand un jeu prend toute la carte graphique, le modèle de ce PC ne répond plus. Facultatif, avec le compte Cloudflare gratuit de l'utilisateur.
N'y partent que sa demande, son prénom et leurs derniers échanges en ligne. Jamais sa mémoire, son agenda, ses mails ni son écran."""
import json
import re
import time
import urllib.error
import urllib.request
from collections import deque

import coffre
import initiative
import memoire
import profil

ADRESSE = "https://api.cloudflare.com/client/v4/accounts/{}/ai/run/@cf/mistralai/mistral-small-3.1-24b-instruct"
PAGE = "https://dash.cloudflare.com/?to=/:account/ai/workers-ai"
COMPTE, JETON = re.compile(r"[0-9a-f]{32}"), re.compile(r"[\w-]{20,200}", re.A)
echanges = deque(maxlen=3)  # (demande, réponse) : seulement ce qui est déjà passé par ici
_sature = 0  # jusqu'à quand le modèle de ce PC est tenu pour bloqué


def pret():
    return memoire.reglage("prive") != "oui" and bool(coffre.lire("secours"))


def _envoyer(compte, jeton, consigne, texte, forme, longueur, delai):
    corps = {"messages": [{"role": "system", "content": profil.personnaliser(consigne)}, {"role": "user", "content": profil.personnaliser(texte)}],
             "max_tokens": longueur, "temperature": .2, **({"guided_json": forme} if forme else {})}
    requete = urllib.request.Request(ADRESSE.format(compte), json.dumps(corps).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {jeton}"})
    with urllib.request.urlopen(requete, timeout=delai) as recu:
        reponse = json.load(recu)["result"]["response"]
    return reponse if isinstance(reponse, str) else json.dumps(reponse, ensure_ascii=False)


def demander(consigne, texte, forme=None, longueur=700, delai=20):
    try:
        return _envoyer(*json.loads(coffre.lire("secours")), consigne, texte, forme, longueur, delai)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"Secours en ligne indisponible ({getattr(e, 'code', type(e).__name__)})") from None


def ou_pc(sur_pc, en_ligne):
    """Le modèle de ce PC, et le secours s'il ne répond pas. Pendant un jeu, le secours d'abord : charger le modèle ferait ramer le jeu pour rien."""
    global _sature
    if not en_ligne or not pret():
        return sur_pc()
    d_abord = initiative.presence()[1] or time.monotonic() < _sature
    if d_abord:
        try:
            return en_ligne()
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
