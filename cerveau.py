"""Qui pense : le modèle de ce PC, gratuit et sans compte. Claude seulement si l'utilisateur l'a choisi avec son propre abonnement."""
import difflib
import html
import json
import math
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from urllib.parse import quote

import pywintypes
import win32cred

import calcul
import colibri
import dates
import direct
import jugement
import memoire
import profil
import secours
from Workspace.assistant_local import normaliser

COFFRE = "Loupiot/nvidia"  # une clé rangée par une ancienne version : « oublie ma clé » l'efface
GARDE = "20m"
PLACE = 6500  # Mo sur la carte graphique, pour lui et une image
LOCAUX = ("qwen3.5:9b", "qwen3.5:4b")  # le premier installé sert
REBELLE = "hf.co/darrellbest/Qwen3.5-9B-Heretic-GGUF:Q4_K_M"  # le même Qwen, qui ne refuse presque plus rien (Apache 2.0) ; son adresse publique garde le nom que lui a donné son auteur
OLLAMA = "http://127.0.0.1:11434/api/"

_texte, _entier, _oui = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
AVIS = {"type": "object", "required": ["comprehension", "gravite", "humeur", "reponse", "actions"], "properties": {
    "comprehension": _texte, "gravite": _entier, "humeur": {"enum": ["calme", "joie", "souci", "taquin", "tendre", "serieux"]}, "reponse": _texte, "actions": {"type": "array", "maxItems": 5, "items": {
        "type": "object", "required": ["type", "texte"], "properties": {"type": {"enum": sorted(jugement.ACTIONS)}, "texte": _texte, "date": _texte, "contact": _texte, "numero": _entier, "qui": _texte,
                                                             "forme": _texte, "recherche": _texte, "secondes": _entier, "elements": {"type": "array", "maxItems": 8}}}}}}
# Le modèle de ce PC suit mieux des règles courtes, placées à la fin.
RAPPEL = """

Rappels, plus importants que tout le reste :
- Il annonce un geste dangereux, illégal ou irréversible : commence par « non » ou « attends », puis dis pourquoi. Ne lance pas l'action.
- On lui demande de l'argent, un code, un paiement ou un clic, ou on lui promet un gain : dis le mot « arnaque », puis comment vérifier.
- Logement, dette, amende, contrat, travail : dis qu'il a des droits et qu'il existe un délai légal, puis l'étape concrète. N'invente pas la durée.
- Il veut décider sans avoir lu un papier : dis-lui de te le lire ou d'en envoyer la photo d'abord.
- Sa demande est vague (« ça marche pas », « c'est lent ») : pose une question précise, n'agis pas au hasard.
- Tristesse, fatigue, fierté : une phrase sur ce qu'il ressent, avec ses mots à lui, avant tout le reste, même avant une blague.
- Un rendez-vous tombe à la même heure qu'un autre de la liste : dis-le, nomme l'autre, et ne l'ajoute pas.
- Il l'a reporté plusieurs fois, ou un proche attend : propose de le faire maintenant.
- Une phrase courte continue vos derniers échanges (« et en vert », « et demain ? », « et les miennes ? ») : garde le même sujet et relance la même action avec ce qui change, sans inventer son résultat.
- Tu peux voir son écran avec l'action regarder : ne dis jamais le contraire.
- S'il dit montre, guide, compare, explique comment, ou à quoi ressemble : action montrer, avec ses elements remplis.
- Une action simple et sans risque : lance-la sans demander « veux-tu que ». Ne dis jamais « c'est noté » : le programme l'annonce. Tutoie-le toujours.
- Quand il te parle de lui, sois bref et vrai, comme un ami : ‹exemples›. Garde ce ton, invente tes mots, et ne dis pas son prénom à chaque fois. Jamais « je suis là pour t'aider » : c'est une phrase de machine."""
# Ces ordres sont reconnus dans le code (ordres.py) : les lui proposer aussi ne fait que l'embrouiller.
CONSIGNE_EN_LIGNE = re.sub(r"(?m)^- (?:reveil|pc|affichage) .*\n", "", jugement.CONSIGNE)  # avec piloter : d'autres mains que le modèle local s'en chargent
# Qui il est et comment on l'écoute, rien de plus : ses idées et son ton sont les siens (un ton imposé le faisait plaisanter d'une vraie panne, 01/01/2027).
CONSIGNE_REBELLE = """Tu t'appelles JARVIS et tu parles avec Untel, de vive voix, en français. Tu le tutoies. Réponds à sa question, à ta façon, en une à trois phrases courtes qui s'écoutent bien, ou un peu plus s'il demande comment faire ou veut des détails. Ni liste, ni emoji."""
# Les réglages conseillés par les créateurs de son moteur (fiche de Qwen3.5-9B), sauf deux, changés d'après la page « Son cerveau » le 01/01/2027. Leur `presence_penalty` de 1,5 l'empêchait de redire « je » ou « de » : il prenait un mot à 4 % quand le bon était à 74 %, jusqu'à dire une chose fausse. Et `min_p` écarte les mots presque impossibles. Sur quatre questions : 31 choix à moins de 12 % avant, 13 après.
REGLAGES_REBELLE = dict(temperature=.7, top_p=.8, top_k=20, min_p=.1, presence_penalty=0.0, repeat_penalty=1.0)
CONSIGNE_LOCALE = re.sub(r"(?m)^- (?:reveil|pc|piloter|affichage) .*\n", "", jugement.CONSIGNE)
TROP_RISQUE = {"piloter"}  # le modèle local se trompe trop pour cliquer à la place de l'utilisateur
PROMESSE = re.compile(r"\bj(?:e |')(?:vais )?(?:(?:te|le|la|les|lui|leur|en|m'en) |t'|l')*(?:m'occup|lance|ouvr|cherch|recherch|prends (?:la|une) (?:capture|photo)|prendre (?:la|une) (?:capture|photo)|baisse|monte|mets|mettre|coupe|allume|etein|note|garde (?:ca|cela|en|dans|le|la)|programme|rappellerai"
                      r"|rappelle (?!que|qu')|reveille|envoie|envoye|ecris|ecrir|transmet|prevenir|publi|montre|affiche|supprime|efface|oublie|verifie|regarde|apporte|occupe|cale|ajoute|enregistre|previens|prepare|telecharge|joue|redemarre|ferme|augment|diminu|regle|appelle|appeler|command|reserv|achet|telephon|contact)\w*"
                      r"|\bon (?:redemarre|lance|ouvre|cherche|verifie|note)\b|\bc'est (?:bien |deja )?(?:note|fait|parti|enregistre|lance|envoye|efface|supprime|programme)\b|\bj'ai (?:bien )?(?:note|oublie|efface|lance|ouvert|envoye|supprime|programme|enregistre|ajoute|verifie)\b")
CONSTAT = re.compile(r"(?:il|elle|on|ca|c'est|c'etait|j'ai|j'en|je (?:suis|me|n'|ne|dois|crois|pense)|mon|ma|mes|y a|tout le monde)\b")  # il raconte, il ne demande rien
# Une échéance n'existe que si on en a parlé : le petit modèle en invente une pour chaque démarche.
TEMPS = re.compile(r"\d|\b(?:week[ -]?end|semaine|mois|jours?|demain|soir|matin|midi|noel|nouvel an|jour de l'an|reveillon|vacances|veille|prochaine?|" + "|".join(dates.JOURS + dates.MOIS) + r")\b")
PASSE = re.compile(r"\b(?:depuis|il y a) .{0,14}?\b(?:jours?|semaines?|mois|ans?|heures?)\b")
# Il devine volontiers le temps qu'il fera : seule la vraie météo le sait.
METEO_INVENTEE = re.compile(r"\bil (?:fera|va faire) (?:beau|bon|froid|chaud|gris|doux|frais|sec|\d)|\bil (?:pleuvra|neigera|va pleuvoir|va neiger)\b|\btemperatures? (?:entre|de|autour)\b|\bil (?:fera|va faire)(?: \S+){1,4} degres?\b")
DATEES, SUIVIES = {"demarche", "rendez_vous", "rappel", "reveil"}, {"retenir", "demarche", "rendez_vous", "rappel", "tache"}
# Le petit modèle ajoute parfois une action sans rapport : un message Discord après une blague. Elle ne passe que si la phrase en parle.
INDICES = {nature: re.compile(motif) for nature, motif in {
    "message": r"message|discord|ecri|envoi|envoy|repon|previen|\bdi[ts] |dire a", "lire_messages": r"message|discord|repon|ecrit|nouvelles de", "ouvrir": r"ouvr|lanc|demarr|\bme[ts]|joue|affich|va sur|application|logiciel|jeu", "volume": r"\bson\b|volume|fort|muet|\bbas\b|entend",
    "tele": r"tele|\btv\b|hdmi|netflix|chaine|film", "led": r"\bleds?\b|lumiere|lampe|ampoule|eclairage|couleur|ambiance|film", "web": r"cherch|internet|\bsite|ouvr|trouv|va sur|google|youtube|en ligne|achet|command", "pc": r"etein|redemarr|veille|verrouill|\bpc\b|ordi", "nommer": r"appel|\bnom|surnom",
    "piloter": r"cliqu|coch|rempli|complet|selectionn|formulaire|bouton|champ|regl|param|option|page|\bsite|fenetre|menu", "affichage": r"ferm|detach|tele|carte|fenetre", "filmer": r"film|enregistr|clip|video|gard|sauv|replay", "capture": r"capture|screen|photo", "mails": r"mail|courriel|boite", "meteo": r"temps|meteo|pleu|pluie|froid|chaud|soleil|neige|parapluie|dehors|temperature", "nouveautes": r"nouvel|actu|\binfos?\b|neuf|titres|se passe",
    "reveil": r"reveil|alarme|\bleve", "regarder": r"ecran|regard|vois|erreur|fenetre|affich|\blis\b", "musique": r"musique|chanson|spotify|deezer|ecout", "luminosite": r"lumin|ecran|sombre|clair|ebloui", "oublier": r"oubli|effac|supprim", "terminer": r"\bbon\b|fait|fini|regle|termin|pay|envoy|renvoy|appel|valid|coch",
    "montrer": r"montr|compar|expli|comment|guid|etape|ressembl|lettre|modele|ecri|redig|image|photo|video|minuteur|aide|idee|recette|liste"}.items()}
QUESTION = re.compile(r"\?|^(?:verifie|cherche|quel|combien|est[ -]ce|puis[ -]je|peut[ -]on|ai[ -]je|jusqu'a quand|a partir de quand|comment|pourquoi|qui|ou\b|quand)|\b(?:combien de|quel(?:le)?s? (?:delai|preavis|age|montant|date|est|sont)|le droit d|j'ai droit|c'est legal|c'est normal)")
OUI = re.compile(r"(?:oui|ok|vas[ -]y|d'accord|volontiers|s'il te plait|bien sur|carrement|allez|go|je veux bien)\b.{0,25}")
PROGRAMME = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama app.exe")


def oublier_cle():
    try:
        win32cred.CredDelete(COFFRE, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error:
        return "Je n'ai aucune clé."
    return "J'ai effacé ta clé."


def fournisseur():
    """« claude » si l'utilisateur l'a choisi et n'est pas en mode privé, sinon None : tout se pense sur ce PC."""
    return "claude" if not memoire.PARTAGE and memoire.reglage("claude") == "oui" and memoire.reglage("prive") != "oui" else None


def garde():
    """Combien de temps Qwen reste chargé après une réponse. Pendant un jeu, pas du tout : la carte lui revient aussitôt."""
    return 0 if secours.initiative.carte_prise() else GARDE


def peut_voir():
    """Vrai si le modèle de ce PC, le seul qui ait le droit de voir l'écran, peut répondre maintenant : hors jeu, ou s'il a sa place sur la carte à côté du jeu."""
    return not secours.initiative.carte_prise() or colibri.carte_libre() >= PLACE


def _installes():
    with urllib.request.urlopen(OLLAMA + "tags", timeout=3) as reponse:
        return {m["name"] for m in json.load(reponse)["models"]}


def rebelle_installe():
    try:
        return REBELLE in _installes()
    except (OSError, ValueError, KeyError):
        return False


def rebelle_ouvert():
    """Vrai s'il peut servir ici : chez Untel, ou chez quelqu'un qui a cliqué qu'il a dix-huit ans (jarvis_vocal.ouvrir_le_mode_rebelle)."""
    return memoire.perso() or memoire.reglage("rebelle_accepte") == "oui"


def tirer(modele):
    """Ce que dit Ollama pendant qu'il télécharge un cerveau, ligne après ligne. Coupé, il reprend où il en était."""
    requete = urllib.request.Request(OLLAMA + "pull", json.dumps({"model": modele}).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=300) as lignes:
        for ligne in lignes:
            yield json.loads(ligne)


def telecharger_rebelle(avance):
    for etat in tirer(REBELLE):
        if etat.get("error"):
            raise RuntimeError(str(etat["error"])[:200])
        if etat.get("total"):
            avance(etat.get("completed", 0), etat["total"])
    if not rebelle_installe():
        raise RuntimeError("il n'est pas arrivé en entier")


def supprimer_rebelle():
    requete = urllib.request.Request(OLLAMA + "delete", json.dumps({"model": REBELLE}).encode(), {"Content-Type": "application/json"}, method="DELETE")
    urllib.request.urlopen(requete, timeout=30).close()


@lru_cache(1)
def memoire_graphique():
    """En Mo ; 0 sans carte NVIDIA."""
    try:
        sortie = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return max(int(ligne) for ligne in sortie.split())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0


def rebelle():
    """Vrai si le mode rebelle répond maintenant : ouvert, choisi, et hors jeu."""
    return rebelle_ouvert() and memoire.reglage("rebelle") == "oui" and not secours.initiative.carte_prise()


def modele_local():
    """Le modèle installé sur ce PC, ou None. Il lit aussi les images. Colibrì quand il a la carte ; il ne la prend de lui-même que s'il est choisi, jamais pendant un jeu."""
    if colibri.pret() or (colibri.en_route() or colibri.choisi() and not secours.initiative.carte_prise()) and colibri.demarrer(_rendre_la_carte):
        return colibri.NOM
    presents = _installes()
    return next((m for m in LOCAUX if m in presents), None)


def a_la_volee(texte):
    """Reçoit la réponse du modèle de ce PC pendant qu'il l'écrit. jarvis_vocal y prépare la voix."""


def deja_dit():
    """La phrase de cette réponse qui s'entend déjà, ou None. jarvis_vocal le sait."""


voir = None  # jarvis_vocal y met de quoi montrer ce qui se passe, seulement quand la page « Son cerveau » est ouverte


def _montrer(quoi, **faits):
    if voir:
        try:
            voir({"quoi": quoi, **faits})
        except Exception as e:  # une page qui se ferme ne doit jamais l'empêcher de répondre
            print("Son cerveau :", type(e).__name__, e)


def _debut(corps):
    """Quel cerveau répond, et la question qu'il lit."""
    lue = next((m["content"] for m in reversed(corps["messages"]) if m["role"] == "user"), "")  # après elle peuvent venir ses propres calculs
    question = re.search(r"te dit maintenant : « (.+) »", lue, re.S)
    _montrer("debut", modele=corps["model"], question=question[1] if question else lue)


def _pourcent(log):
    return round(100 * math.exp(min(0.0, log)))


def demander_ollama(service, corps, delai, arret=None, suivre=None, tout_bas=False):
    """Une demande au modèle de ce PC. S'il a été fermé, on le relance une fois. Avec `arret`, il répond mot à mot et s'interrompt dès que `arret()` est vrai. `tout_bas` : ce qu'il écrit prépare sa réponse, et ne se dit ni ne se montre."""
    if corps.get("model") == colibri.NOM:
        return colibri.demander(corps, delai, arret)
    if regarde := bool(voir and arret and service == "chat" and not tout_bas):  # le moteur dit alors, pour chaque morceau de mot, s'il en était sûr et entre quoi il hésitait
        corps = {**corps, "logprobs": True, "top_logprobs": 4}
        _debut(corps)
    corps = {"keep_alive": garde(), **corps}  # sans cela Ollama décide, et un réglage de Windows peut lui dire « pour toujours »
    requete = urllib.request.Request(OLLAMA + service, json.dumps(corps).encode(), {"Content-Type": "application/json"})
    for essai in range(2):
        try:
            with urllib.request.urlopen(requete, timeout=delai) as reponse:
                if not arret:
                    return json.load(reponse)
                texte, pensee = "", ""
                for ligne in reponse:
                    if arret():
                        if not tout_bas:
                            _montrer("coupe")
                        raise RuntimeError("abandonné")  # fermer la connexion libère aussitôt le modèle
                    recu = json.loads(ligne)
                    texte += recu.get("message", {}).get("content", "")
                    pensee += recu.get("message", {}).get("thinking") or ""
                    if regarde and recu.get("logprobs"):
                        _montrer("mots", mots=[[m["token"], _pourcent(m["logprob"]), [[a["token"], _pourcent(a["logprob"])] for a in m.get("top_logprobs", [])]] for m in recu["logprobs"]])
                    if regarde and recu.get("done"):
                        _montrer("fin")
                    if not tout_bas:
                        (suivre or a_la_volee)(texte)
                return {"message": {"content": texte, **({"thinking": pensee} if pensee else {})}}
        except urllib.error.URLError as e:
            if essai or not isinstance(e.reason, ConnectionRefusedError) or not relancer():
                raise


def relancer(attente=20):
    """Vrai si Ollama répond de nouveau."""
    if not os.path.exists(PROGRAMME):
        return False
    subprocess.Popen([PROGRAMME])
    for _ in range(attente):
        time.sleep(1)
        try:
            urllib.request.urlopen(OLLAMA + "tags", timeout=2).close()
            return True
        except OSError:
            continue
    return False


def colibri_possible():
    """Vrai si Colibrì peut prendre la suite maintenant : hors jeu, et avec assez de place une fois Qwen parti."""
    if not colibri.disponible() or secours.initiative.carte_prise():
        return False
    try:
        rendus = sum(_charges().values())
    except (OSError, ValueError, KeyError):
        rendus = 0
    return colibri.possible(rendus)


def qui_repond():
    """Le modèle de ce PC. S'il a été fermé, on le relance ; s'il ne revient pas, Colibrì prend la suite, hors jeu."""
    try:
        return modele_local()
    except OSError:
        if relancer():
            return modele_local()
        if colibri_possible() and colibri.demarrer(_rendre_la_carte):
            return colibri.NOM
        raise


def repond():
    try:
        return bool(modele_local())
    except (OSError, ValueError, KeyError):
        return False


def preparer_local():
    """Charge le modèle avant la première question : à froid, il met une dizaine de secondes."""
    try:
        if rebelle():
            demander_ollama("generate", {"model": REBELLE, "keep_alive": GARDE, "options": {"num_ctx": 8192}}, 60)
        elif modele_local() == colibri.NOM:
            local(_consigne_du_pc(), "Bonjour.", longueur=1)  # il retient la consigne : la première réponse gagne trois secondes
        else:
            demander_ollama("generate", {"model": modele_local(), "keep_alive": GARDE, "options": {"num_ctx": 8192}}, 60)
    except (OSError, ValueError, RuntimeError):
        pass


def reprendre():
    """Le jeu est fini : Colibrì, long à démarrer, se prépare avant la prochaine question."""
    if colibri.choisi() and modele_local() == colibri.NOM:
        preparer_local()


def liberer():
    """Rend tout de suite la carte graphique, pour un jeu."""
    colibri.arreter()
    _rendre_la_carte()


def vider_la_carte():
    """À sa demande : son cerveau, et ceux que ses autres programmes ont laissés dans Ollama, parfois pour toujours. ({parti: Mo récupérés}, {encore là: Mo}), vérifié, pour ne pas dire « c'est fait » pour rien. OSError si Ollama ne répond pas."""
    avant = {colibri.NOM: 0} if colibri.pret() else {}
    colibri.arreter()
    try:
        charges = _charges(tous=True)
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ConnectionRefusedError):
            raise
        charges = {}  # Ollama est fermé : il ne garde rien
    avant.update(charges)
    for modele in charges:
        try:
            demander_ollama("generate", {"model": modele, "keep_alive": 0}, 5)
        except OSError:
            pass  # la suite regarde ce qui est vraiment parti
    for _ in range(12):  # moins d'une seconde, sauf s'il finit une réponse
        if not charges:
            break
        time.sleep(.3)
        charges = _charges(tous=True)
    return {modele: mo for modele, mo in avant.items() if modele not in charges}, charges


def sur_la_carte():
    """Vrai si le cerveau de ce PC est chargé."""
    try:
        return colibri.pret() or bool(_charges())
    except (OSError, ValueError, KeyError):
        return False


def recharger():
    """Reprend la carte sans attendre la prochaine question ; relance Ollama s'il a été fermé. Vrai si le cerveau est bien là."""
    try:
        qui_repond()
    except (OSError, ValueError, KeyError):
        return False
    preparer_local()
    return sur_la_carte()


def _rendre_la_carte():
    try:
        for charge in _charges():
            demander_ollama("generate", {"model": charge, "keep_alive": 0}, 5)
    except (OSError, ValueError, KeyError):
        pass


def _charges(tous=False):
    """{modèle chargé: Mo qu'il occupe sur la carte}. `tous` : aussi ceux de ses autres programmes."""
    with urllib.request.urlopen(OLLAMA + "ps", timeout=3) as reponse:
        return {m["name"]: m.get("size_vram", 0) // 2**20 for m in json.load(reponse)["models"] if tous or m["name"] in (*LOCAUX, REBELLE)}


def local(consigne, texte, forme=None, delai=40, longueur=700, image=None, arret=None, modele=None, fil=(), suite=(), suivre=None, tout_bas=False, **reglages):
    """Le modèle de ce PC. Il reste prêt vingt minutes, et laisse la carte graphique dès qu'un jeu passe en plein écran."""
    try:
        modele = modele or qui_repond()
        if not modele:
            raise RuntimeError("Aucun modèle local installé")
        corps = {"model": modele, "stream": bool(arret), "think": False, "keep_alive": garde(), "options": {cle: valeur for cle, valeur in {"num_ctx": 8192, "num_predict": longueur, "temperature": .2, **reglages}.items() if valeur is not None},
                 "messages": [{"role": "system", "content": profil.personnaliser(consigne)}, *fil, {"role": "user", "content": profil.personnaliser(texte), **({"images": [image]} if image else {})}, *suite], **({"format": forme} if forme else {})}
        return demander_ollama("chat", corps, delai, arret, **({"suivre": suivre} if suivre else {}), **({"tout_bas": True} if tout_bas else {}))["message"]["content"]
    except (OSError, ValueError, KeyError) as e:
        raise RuntimeError(f"Modèle local indisponible ({type(e).__name__})") from None


def _consigne_du_pc():
    return (CONSIGNE_EN_LIGNE if colibri.pret() else CONSIGNE_LOCALE) + RAPPEL  # Colibrì, lui, sait agir dans les fenêtres


def agir(consigne, texte):
    """Les prochains gestes dans une fenêtre, choisis par Colibrì sur ce PC, après une courte réflexion : sans elle, il rate la Calculatrice. Il démarre s'il le faut."""
    if not colibri.pret() and not colibri.demarrer(_rendre_la_carte):
        raise RuntimeError("Colibrì n'a pas pu démarrer")
    corps = {"model": colibri.NOM, "think": True, "options": {"num_predict": 4000}, "messages": [{"role": "system", "content": profil.personnaliser(consigne)}, {"role": "user", "content": profil.personnaliser(texte)}]}
    try:
        return demander_ollama("chat", corps, 60)["message"]["content"]
    except (OSError, ValueError, KeyError) as e:
        raise RuntimeError(f"Colibrì ne répond pas ({type(e).__name__})") from None


class Cerveau(jugement.Claude):
    """Claude, qui refuse de servir tant que l'utilisateur ne l'a pas choisi."""
    def preparer(self):
        if fournisseur():
            super().preparer()

    def demander(self, texte, delai=12):
        if not fournisseur():
            raise RuntimeError("Claude n'est pas choisi")
        return super().demander(texte, delai)


def _promet(phrase):
    cmd = normaliser(phrase)
    return PROMESSE.search(cmd) and not re.match(r"(?:bravo|bien joue|felicitations|chapeau)\b", cmd)  # « Bravo, c'est fait » parle de l'utilisateur


def _sans_promesse(texte):
    """La réponse sans ce qui annonce une action : le programme dit lui-même ce qu'il a vraiment fait."""
    gardees = []
    for phrase in re.split(r"(?<=[.!?…])\s+", texte.strip()):
        if _promet(phrase):  # le conseil qui précède la promesse reste, s'il tient debout tout seul
            bouts = re.split(r",\s", phrase)
            phrase = ", ".join(bouts[:next(i for i in range(len(bouts) + 1) if i == len(bouts) or _promet(bouts[i]))]) + "."
            if len(phrase.split()) < 5 or phrase[:-1].endswith((".", "!", "?")) or re.match(r"(?:si|quand|des que|pendant|pour|comme)\b", normaliser(phrase)):
                continue
        gardees.append(phrase)
    return " ".join(gardees)


FAIT = re.compile(r"\bc'est (?:fait|parti|envoye|note|lance|ouvert|allume|eteint|regle|programme|enregistre)\b|\bj'(?:ai|y vais)\b.{0,20}\b(?:lance|ouvert|envoye|appele|note|allume|eteint|mis|regle|programme|ajoute|enregistre|supprime|ferme|baisse|monte|telephone)\w*"
                  r"|\bje (?:compose|telephone|appelle|vais (?:telephoner|appeler|composer))\b|\bappel en cours\b")


def sans_mains(texte):
    """La réponse d'un cerveau qui ne peut que parler : aucune phrase ne prétend agir."""
    reste = " ".join(p for p in re.split(r"(?<=[.!?…])\s+", _sans_promesse(texte)) if not FAIT.search(normaliser(p))).strip()
    return reste or "Là, je peux seulement parler, pas agir. Redemande-le-moi dans un instant."


def _verifier_actions(actions, ordre, mains=None):
    """Le petit modèle recopie d'anciennes démarches et se trompe d'année ou de numéro. On ne garde que ce qui vient de la phrase, avec sa date à elle."""
    maintenant = datetime.now()
    derniers = memoire.derniers_echanges(maintenant, nombre=6, tout=True)
    dit = " ".join([ordre, *(texte for qui, texte in derniers if qui == "Untel")])
    cmd = normaliser(ordre)
    parle_de = cmd + (" " + normaliser(" ".join(t for _, t in derniers[-2:])) if OUI.fullmatch(cmd.strip(" .!")) or len(cmd.split()) <= 4 else "")  # « oui », « mets plutôt vingt » : la suite de ce qui vient d'être dit
    deja_vu = normaliser(" ".join(texte for _, texte in derniers[-4:]))  # « et les miennes ? » après « regarde mon écran »
    question = bool(QUESTION.search(cmd))
    trouve, gardees = dates.lire(normaliser(ordre), maintenant), []
    for a in actions:
        nature, sujet = a["type"], str(a.get("texte") or "")
        if nature in TROP_RISQUE and not mains or nature == "code" and memoire.PARTAGE or nature in INDICES and ordre and not INDICES[nature].search(f"{parle_de} {deja_vu}" if nature == "regarder" else parle_de):
            continue
        if nature == "ouvrir" and ordre and not OUI.fullmatch(cmd.strip(" .!")) and not INDICES[nature].search(cmd) and not memoire.meme_sujet(sujet, dit):
            continue  # un logiciel dont personne n'a parlé
        if nature in SUIVIES and (question or len(sujet.split()) > 14 or not memoire.meme_sujet(sujet, dit)):
            continue  # une question n'est pas une démarche, et une démarche tient en quelques mots
        if nature == "verifier" and ordre and not (question or parle_d_un_droit(f"{ordre} {sujet}")):
            continue
        if nature == "terminer" and not memoire.designer(f"{ordre} {sujet}", "démarche", "tâche", "rappel", numero=a.get("numero")):
            continue
        if a["type"] in DATEES and trouve and not any(g["type"] in DATEES for g in gardees):
            moment, precis, _ = trouve
            if precis or a["type"] == "demarche" or len(str(a.get("date"))) <= 10:
                a = {**a, "date": moment.isoformat(timespec="minutes") if precis else moment.date().isoformat()}
            else:  # le jour vient de la phrase, l'heure du modèle
                a = {**a, "date": f"{moment.date().isoformat()}{str(a['date'])[10:16]}"}
        if nature in DATEES and ordre and not trouve and a.get("date") and not TEMPS.search(PASSE.sub("", normaliser(dit))):
            if nature != "demarche":
                continue
            a = {**a, "date": None}
        if nature == "demarche" and len(str(a.get("date"))) > 10:
            a = {**a, "type": "rendez_vous"}  # avec une heure, c'est un rendez-vous : il peut en gêner un autre
        gardees.append({**a, "par_le_texte": True} if a["type"] in ("terminer", "oublier") else a)
    return gardees


CHIFFRE = re.compile(r"\d|\b(?:un|une|deux|trois|quatre|cinq|six|sept|huit|dix|quinze|trente|quarante|soixante)\b.{0,12}\b(?:jours?|mois|ans?|semaines?|heures?|euros?)\b|\bla loi\b|legalement|generalement")


def _sans_chiffre(texte, ordre):
    """Sur un droit, on garde le conseil et le réconfort, jamais le délai ou le montant qu'il avance. Ceux que l'utilisateur a dits restent."""
    gardees = []
    for phrase in re.split(r"(?<=[.!?…])\s+", texte.strip()):
        cmd = normaliser(phrase)
        for nombre in re.findall(r"\d+", ordre):
            cmd = cmd.replace(nombre, "")
        if CHIFFRE.search(cmd):
            debut = re.split(r"\s*[:;,]\s", phrase)[0]  # « Ce n'est pas fini : tu as jusqu'au 31 » garde « Ce n'est pas fini »
            phrase = debut + "." if debut != phrase and len(debut.split()) >= 3 and not CHIFFRE.search(normaliser(debut)) else ""
        gardees.append(phrase)
    return " ".join(filter(None, gardees))


def gardera(phrase, ordre):
    """Cette phrase sortira-t-elle telle quelle des vérifications ci-dessous, sans rien annoncer de fait ou à faire ? Alors elle peut se dire avant la fin."""
    dit = normaliser(phrase)
    return not (parle_d_un_droit(ordre) or _promet(phrase) or FAIT.search(dit) or METEO_INVENTEE.search(dit)) and _sans_promesse(phrase) == phrase


# « Tu veux que je… ? », tout à la fin, est retiré de certaines réponses. « Bien sûr » tout seul s'engage : si rien ne suit, elle aurait promis pour rien.
PROPOSE = re.compile(r"(?:tu veux|veux[ -]tu|tu preferes|on (?:lance|regarde|passe|fait))\b")
D_ACCORD = re.compile(r"(?:\b(?:oui|ouais|ok|okay|d'accord|bien (?:sur|entendu)|evidemment|certainement|absolument|volontiers|avec plaisir|(?:pas de|aucun) (?:soucis?|probleme)|ca marche|tout de suite|compris|entendu|parfait|super|tres bien|laisse[ -]moi faire|compte sur moi|(?:ne )?t'inquiete(?: pas)?|allez)\b[\s,.!…]*)+")
MOI = re.compile(r"\b(?:je|on)\b|\bj'|\bc'est\b")


def sur_jusqu_a(texte, ordre, ecrite=False):
    """Jusqu'où cette réponse, encore en train de s'écrire, sortira telle quelle de `sur_place` : cela peut déjà se dire. D'abord des phrases entières, puis un groupe de mots de celle qui s'écrit, s'il tient debout quoi qu'il arrive derrière."""
    place, toutes = 0, direct.phrases(texte)
    for rang, (debut, fin, _) in enumerate(toutes):
        dit = normaliser(texte[debut:fin])
        if _redite(dit, entiere=rang < len(toutes) - 1 or ecrite):
            break
        if PROPOSE.match(dit) or D_ACCORD.fullmatch(dit):
            break
        if rang < len(toutes) - 1 or ecrite:
            if not gardera(texte[debut:fin], ordre):
                break
            place = fin
            continue
        for bout, _, suite in direct.souffles(texte, debut, fin):
            groupe = texte[debut:bout]
            if not gardera(groupe, ordre) or not gardera(f"{groupe}, {' '.join(suite)}", ordre) or MOI.search(normaliser(" ".join(suite))) and _sans_promesse(f"{groupe}, je lance ça.") != f"{groupe}.":
                break
            if not D_ACCORD.fullmatch(normaliser(groupe)):
                place = bout
    return place


# Ce qui demande vraiment des mains, Internet ou ses affaires : le mode rebelle le laisse au cerveau habituel, qui sait le faire et demande son accord. « Montre-moi », « trouve » ou « cherche » n'en font pas partie : le cerveau normal refusait à la place de Rebelle (01/01/2027).
ACTE = re.compile(r"(?:^(?:(?:tu )?(?:peux|pourrais|veux)[ -]?(?:tu)? |est[ -]ce que tu peux )(?:me |m'|lui |le |la |les )?|^(?:stp |vas[ -]y )?)(?:envoi|envoy|ecri[st] (?:a |lui|un (?:message|mail))|dis a |previen|rappel|reveil|ajout|not(?:e|er)\b|retien|retenir|oubli|ouvr|lanc|ferm|met(?:s|tre)?\b|allum|etein|coup(?:e|er)\b|baiss|mont(?:e|er)\b|chang|supprim|effac|annul|programm|enregistr|joue|appell)"
                  r"|\bmeteo\b|\bquel temps\b|\bmes (?:mails|messages|rendez[ -]vous|taches|demarches|rappels)\b|\bmon (?:agenda|ecran)\b|\bsur (?:internet|le web|google)\b")


# --- Le mode rebelle : Rebelle, et rien d'autre

_dites = None  # ses phrases récentes, le temps d'une de ses réponses


def _mots(phrase):
    return re.findall(r"\w+", normaliser(phrase))


def _redite(phrase, entiere=True):
    """Vrai s'il redit mot pour mot une phrase récente. À moitié écrite, elle peut encore s'en écarter : tant qu'elle la suit, rien ne se prononce."""
    mots = _mots(phrase)
    if not entiere:
        return any(dite[:len(mots)] == mots for dite in _dites or ())
    pareil = [difflib.SequenceMatcher(None, mots, dite, False) for dite in _dites or ()] if len(mots) > 3 else ()
    return any(p.ratio() > .72 or p.find_longest_match().size > 5 for p in pareil)


SUR_LUI = re.compile(r"\b(?:de|sur) moi\b|\bsouvien|\bmes (?:gouts|habitudes|souvenirs|projets)\b|\btu me connais")


QUAND = re.compile(r"\b(?:heures?|jours?|journee|dates?|aujourd|demain|hier|soir|soiree|matin|matinee|midi|minuit|nuit|semaines?|week|mois|annees?|quand|maintenant|bientot|saison|noel|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre)\b")
# Il choisit les opérations, le PC les fait (calcul.py), et il répond comme il veut. De tête, il se trompait une fois sur deux, jusqu'à dix fois trop peu (02/01/2027).
CONSIGNE_CALCUL = """Tu ne réponds pas encore à Untel : tu prépares les calculs de sa dernière question, et un calculateur les fera. idee : en une ou deux phrases, ce que représente chaque nombre, la formule exacte et les conversions. operations : dans l'ordre, « nom = opération », avec des nombres seulement, déjà convertis ; le nom dit l'unité, et se réutilise dans la suite. Exemple : ["kwh_mois = 450 / 1000 * 4 * 30", "cout_euros = kwh_mois * 0,25"]. Repères : 1 Go = 8 000 Mbit, 1 kWh = 3 600 000 J, 1 m³ = 1 000 L, 1 pouce = 2,54 cm. N'écris jamais un résultat toi-même. Aucune opération si la question ne se calcule pas."""
_OPERATIONS = {"type": "object", "required": ["idee", "operations"], "properties": {"idee": {"type": "string"}, "operations": {"type": "array", "maxItems": 8, "items": {"type": "string"}}}}
NOMBRE = re.compile(r"\d|\b(?:deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|quinze|vingt|trente|quarante|cinquante|soixante|cents?|mille|millions?|milliards?|moitie|double|triple)\b")
SE_COMPTE = re.compile(r"\bcombien\b|\bcalcul|%|\bpour ?cents?\b|\bpourcentages?\b|\b(?:divises?|multiplies?) par\b|\bquel(?:le)?s? (?:\w+ ){0,2}(?:age|vitesse|largeur|longueur|hauteur|surface|superficie|volume|taille|puissance|distance|duree|quantite|prix|cout|total|moyenne|probabilite|chances?|acceleration|difference|temperature|poids|masse)\b")


def compter(ordre, fil, arret=None):
    """Les opérations qu'il choisit pour cette question, et leurs résultats, tels qu'il les relira avant de répondre. Vide si rien ne se calcule."""
    se_compte = lambda dit: NOMBRE.search(dit) and SE_COMPTE.search(dit)
    cmd, avant = normaliser(ordre), [normaliser(tour["content"]) for tour in fil if tour["role"] == "user"][-2:]
    if not (se_compte(cmd) or NOMBRE.search(cmd) and len(cmd.split()) <= 12 and any(map(se_compte, avant))):  # « et si je joue six heures ? »
        return []
    duree, operations = calcul.entre(ordre), [directe] if (directe := calcul.directe(ordre)) else []
    if not duree and not operations:
        try:
            operations = json.loads(local(f"{CONSIGNE_CALCUL} On est en {datetime.now():%Y}.", ordre, _OPERATIONS, delai=20, longueur=420, modele=REBELLE, fil=fil[-6:], arret=arret, tout_bas=True, temperature=0))["operations"]
        except (RuntimeError, ValueError, KeyError, TypeError) as e:
            if arret and arret():
                raise  # il vient de reparler : la place est à sa nouvelle question
            print("Calculs :", type(e).__name__)
    connus, faits = {}, [duree] if duree else []
    for ligne in operations:
        try:
            faits.append("{} = {}".format(*calcul.calculer(str(ligne), connus)))
        except ValueError:  # une opération qui ne se lit pas : il se passera d'elle
            continue
    return [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "calculer", "arguments": {"operations": operations}}}]}, {"role": "tool", "tool_name": "calculer", "content": "\n".join(faits)}] if faits else []


# « Réfléchis bien » : il pense d'abord, avec son propre moteur, une quinzaine de secondes au plus. « En détail » : il a la place d'aller au fond.
REFLECHIS = re.compile(r"\b(?:reflechi(?:s|r|ssons)|prends? (?:ton|le) temps|pense[- ]y bien|raisonne|etape par etape)\b")
DETAILLE = re.compile(r"\b(?:details?|detaille|developpe|approfondi\w*|(?:en|plus en) profondeur|explique(?:[- ]moi)? (?:tout|bien|mieux)|dis[- ](?:m'en|moi en) plus|raconte(?:[- ]moi)? tout|creuse|plus longuement|va plus loin)\b")
AU_FOND = CONSIGNE_REBELLE.replace("Réponds à sa question, à ta façon, en une à trois phrases courtes qui s'écoutent bien, ou un peu plus s'il demande comment faire ou veut des détails.", "Réponds directement à sa question, à ta façon. Il veut des détails : six à dix phrases.")
PAR_DIX, TIENT = 10, 9000  # sa conversation se relit du début tant qu'elle tient en neuf mille lettres ; ensuite les plus vieilles phrases partent dix par dix : une à une, il faudrait tout relire à chaque question


def _fil():
    """Sa conversation depuis qu'il est là : un vrai dialogue, où il sait qui a dit quoi, et qui sont « ils », « toi » et « moi »."""
    recents = memoire.derniers_echanges(datetime.now(), 200, heures=6, tout=True)
    entree = max((k for k, (qui, dit) in enumerate(recents) if qui == "JARVIS" and dit.startswith("Mode rebelle.")), default=-1)
    recents = recents[entree + 1:]  # ce que disait l'autre cerveau n'est pas de lui
    debut = 0
    while sum(min(600, len(dit)) for _, dit in recents[debut:]) > TIENT:
        debut += PAR_DIX
    return recents[debut:]


def _penser(ordre, fil, suite, arret=None):
    """Ses réflexions avant de répondre, telles qu'il les relira. Bornées : laissé libre, il peut y passer plus d'une minute."""
    corps = {"model": REBELLE, "stream": bool(arret), "think": True, "options": {**REGLAGES_REBELLE, "num_ctx": 8192, "num_predict": 650},
             "messages": [{"role": "system", "content": profil.personnaliser(f"{CONSIGNE_REBELLE} Avant de répondre, réfléchis en quelques lignes, pas plus.")}, *fil, {"role": "user", "content": profil.personnaliser(ordre)}, *suite]}
    try:
        recu = demander_ollama("chat", corps, 40, arret, tout_bas=True)["message"]
    except (OSError, ValueError, KeyError) as e:
        print("Réflexion :", type(e).__name__)
        return []
    notes = "\n".join(filter(None, (recu.get("thinking"), recu.get("content")))).strip()
    return [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "reflechir", "arguments": {}}}]}, {"role": "tool", "tool_name": "reflechir", "content": notes[-4000:]}] if notes else []


def franchement(texte, ordre="", arret=None, image=None):
    """Rebelle tel quel : ni morale, ni jugement, ni premier mot imposé, et le hasard de son moteur. « Des réponses qui ne dépendent que de son moteur » (Untel, 01/01/2027) : ne rien y ajouter sans qu'il le demande.
    Trois choses seulement autour de lui, qui ne touchent pas à ce qu'il pense : il ne ressort pas mot pour mot une phrase récente, il ne prétend pas avoir agi, car dans ce mode il ne fait que parler, et le PC fait les opérations qu'il choisit."""
    global _dites
    savoir = texte.partition("\n\nVos derniers échanges :")[0].partition("\n\nUntel te dit maintenant")[0]
    if not SUR_LUI.search(normaliser(ordre)):
        savoir = savoir.partition("\n\n")[0] if QUAND.search(normaliser(ordre)) else ""  # il glissait son café, sa routine, l'application ouverte et la date dans chaque réponse (« Lisbonne, qui marque le début de ta journée en ce vendredi »), au lieu de répondre
    recents, cmd = _fil(), normaliser(ordre or texte)
    fil = [{"role": "user" if qui == "Untel" else "assistant", "content": dit[:600]} for qui, dit in recents]
    consigne, place = (AU_FOND, 1100) if DETAILLE.search(cmd) or REFLECHIS.search(cmd) else (CONSIGNE_REBELLE, 600)
    _dites = [_mots(p) for qui, dit in recents if qui == "JARVIS" for p in re.split(r"(?<=[.!?…])\s+", dit)]
    suite = [] if image else compter(ordre or texte, fil, arret)
    if REFLECHIS.search(cmd) and not image:
        suite += _penser(ordre or texte, fil, suite, arret)
    try:
        for _ in range(3):
            brut = local(f"{consigne}\n\n{savoir}".strip(), ordre or texte, image=image, arret=arret, modele=REBELLE, fil=fil, suite=suite, longueur=place, **REGLAGES_REBELLE, suivre=lambda dit: a_la_volee('{"reponse": ' + json.dumps(dit, ensure_ascii=False)[:-1]))
            phrases = [p for p in re.split(r"(?<=[.!?…])\s+", re.sub(r"[*_#`]+", "", brut).strip()) if p]
            neuves = [p for p in phrases if not _redite(p)]
            if phrases and len(neuves) == len(phrases) or deja_dit():
                break
            fil = [tour for tour in fil if tour["role"] == "user"]  # il ne recopie que ce qu'il relit
    finally:
        _dites = None
    return {"reponse": sans_mains(profil.accorder(" ".join(neuves or phrases))), "actions": []}


def sur_place(texte, ordre="", leger=None, image=None, arret=None):
    """L'avis du modèle local, ou du secours en ligne, qui ne reçoit que `leger`, jamais `image`, l'écran de l'utilisateur. Il ne peut pas annoncer une action sans la lancer : une seconde chance, puis la promesse est retirée."""
    if (leger or image) and rebelle() and not ACTE.search(normaliser(ordre)):  # sans l'un ni l'autre, c'est un courrier ou un secret : le cerveau habituel s'en charge
        return franchement(texte, ordre, arret, image)
    if OUI.fullmatch(normaliser(ordre).strip(" .!")):  # il oublie sinon ce qu'il vient de proposer
        dit = next((t for q, t in reversed(memoire.derniers_echanges(datetime.now(), nombre=2, tout=True)) if q == "JARVIS"), "")
        if "?" in dit:
            texte += f"\n\n(Il dit oui à ta question : « {dit} » Fais-le maintenant avec l'action qui convient, sans redemander.)"

    def demander(suite="", leger=leger):
        avis = secours.ou_pc(lambda: jugement.lire(local(_consigne_du_pc(), texte + suite, AVIS, image=image, arret=arret)),
                             leger and (lambda: {**jugement.lire(secours.demander((CONSIGNE_EN_LIGNE if secours.chez_qui() else CONSIGNE_LOCALE) + RAPPEL, leger + suite, AVIS, suivre=lambda brut: a_la_volee(brut), arret=arret)), "en_ligne": True}))
        avis["actions"] = _verifier_actions(avis["actions"], ordre, secours.chez_qui() if avis.get("en_ligne") else colibri.pret())  # d'abord : une action sans rapport ne tient aucune promesse
        return avis
    avis = demander()
    if not avis["actions"] and _promet(avis["reponse"]):
        premier, avis = avis, demander(f"\n\n(Tu allais répondre « {avis['reponse']} » sans aucune action : rien ne se serait passé. Mets dans actions celle qui le fait vraiment. "
                        "Si aucune ne convient, réponds autrement, sans rien promettre : un conseil utile, une question, ou l'aveu que tu ne sais pas le faire.)", leger if avis.get("en_ligne") else None)  # pensé sur ce PC, il a pu citer la mémoire : ça ne part pas
        if deja_dit():  # elle a commencé la première réponse : elle la finit sans sa promesse, et ne prend à la seconde que ses actions
            avis = {**premier, "actions": avis["actions"]}
    if METEO_INVENTEE.search(normaliser(avis["reponse"])) and not any(a["type"] == "meteo" for a in avis["actions"]):
        jour = dates.lire(normaliser(ordre), datetime.now())
        avis["reponse"], avis["actions"] = "", [{"type": "meteo", "texte": "", "date": jour and jour[0].date().isoformat()}]
    if parle_d_un_droit(ordre):  # la fiche officielle donnera le vrai délai : le sien est souvent faux
        avis["reponse"] = _sans_chiffre(avis["reponse"], ordre) or "Je préfère vérifier avant de te répondre."
    phrases = re.split(r"(?<=[.!?…])\s+", avis["reponse"].strip())
    personnel = re.search(r"\b(?:je|j'|mon|ma|mes|moi|me|m')", normaliser(ordre))  # là, proposer de l'aide a du sens
    if avis.get("gravite") == 0 and not personnel and len(phrases) > 1 and len(" ".join(phrases[:-1])) > 24 and not phrases[-2].endswith("?") and phrases[-1].endswith("?") and PROPOSE.match(normaliser(phrases[-1])):
        avis["reponse"] = " ".join(phrases[:-1])  # à une question simple, une réponse simple : ses propositions sont souvent absurdes
    avis["reponse"] = _sans_promesse(avis["reponse"]) or ("" if avis["actions"] else
                        "Là-dessus, je ne peux rien faire moi-même. Mais je t'écoute." if CONSTAT.match(normaliser(ordre)) else "Ça, je ne sais pas encore le faire.")
    if avis.get("en_ligne"):
        secours.echanges.append((ordre, avis["reponse"]))
    return avis


def rediger(consigne, texte, delai=30, modele_claude=jugement.MODELE, forme=None, longueur=700):
    if fournisseur():
        return jugement.interroger(jugement.lancer(modele_claude, consigne), texte, delai)
    return secours.ou_pc(lambda: local(consigne, texte, forme, delai, longueur), lambda: secours.demander(consigne, texte, forme, longueur, delai))


_lignes = {"type": "array", "minItems": 2, "maxItems": 8, "items": _texte}
CARTES = {"etapes": ("les étapes dans l'ordre, deux à huit phrases courtes à faire une par une", _lignes),
          "texte": ("le texte demandé, complet et prêt à copier, une ligne par élément, avec des crochets pour ce qu'il doit compléter, comme [ton nom]", {**_lignes, "maxItems": 22}),
          "comparatif": ("deux ou trois choix à comparer, chacun avec trois à cinq points très courts ; choix vaut true pour celui que tu conseilles, un seul", {
              "type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "object", "required": ["nom", "points", "choix"], "properties": {"nom": _texte, "points": {**_lignes, "maxItems": 5}, "choix": _oui}}})}


# Pour ces sujets, une étape inventée peut coûter cher : on part de la fiche officielle.
ADMINISTRATIF = re.compile(r"\b(?:amende|contravention|impots?|taxe|caf|rsa|apl|aah|loyer|bail|caution|proprietaire|locataire|expulsion|preavis|licenciement|demission|rupture conventionnelle|chomage|retraite|permis|carte grise|carte d'identite|passeport"
                           r"|divorce|pacs|succession|heritage|plainte|prud'hommes?|securite sociale|arret (?:maladie|de travail)|conges?|surendettement|naturalisation|titre de sejour|handicap|mdph|allocations?|pension|tutelle|garantie|retractation|litige|huissier)\b")


def parle_d_un_droit(texte):
    """Une question où un chiffre inventé coûterait cher."""
    cmd = normaliser(texte)
    return bool(ADMINISTRATIF.search(cmd) or any(motif.search(cmd) for motif, _ in FAMILIER))


VAGUES = {"comparatif", "etapes", "texte", "elements", "titre", "video", "images", ""}


def remplir(action, demande):
    """Complète une carte arrivée vide : un modèle rapide ouvre la carte, un second appel la remplit."""
    forme = action.get("forme")
    if normaliser(str(action.get("texte") or "")).strip() in VAGUES:
        action = {**action, "texte": demande[:80]}
    if forme == "images" and not action.get("recherche"):
        try:
            mots = rediger("Traduis ce sujet en deux à quatre mots anglais, pour chercher des photos. Réponds seulement avec ces mots.", str(action["texte"]), 15)
            return {**action, "recherche": " ".join(re.findall(r"[\w'-]+", mots)[:4])}
        except RuntimeError:
            return action
    if forme not in CARTES or action.get("elements"):
        return action
    quoi, schema = CARTES[forme]
    consigne = f"Tu écris en français le contenu d'une petite fenêtre : {quoi}. Quarante mots par ligne au plus, sans numéro devant, en tutoyant, et son titre en cinq mots au plus. N'invente ni prix ni chiffre dont tu n'es pas sûr. Réponds avec le JSON demandé."
    try:
        recu = rediger(consigne, f"Demande : {demande}", 45 if forme == "texte" else 25, longueur=1600 if forme == "texte" else 700, forme={"type": "object", "required": ["titre", "elements"], "properties": {"titre": _texte, "elements": schema}})
        recu = json.loads(re.search(r"\{.*\}", recu, re.S)[0])
        titre = recu.get("titre") if normaliser(str(recu.get("titre") or "")).strip() not in VAGUES else action["texte"]
        return {**action, "texte": titre, "elements": recu["elements"]}
    except (RuntimeError, ValueError, KeyError, TypeError) as e:
        print("Carte :", type(e).__name__, e)
        return action


OFFICIEL = "https://www.service-public.gouv.fr"
# Sans exemple dans la consigne : le petit modèle les recopierait à la place de réfléchir à la question.
CONSIGNE_MOTS = """Tu prépares des recherches pour le site service-public.gouv.fr. Lis la question, trouve la démarche ou le droit dont elle parle, et écris trois recherches différentes sur ce sujet précis, une par ligne, de deux à quatre mots, avec le vocabulaire de l'administration française. Rien d'autre."""
# Les mots de tous les jours et ceux de l'administration, pour les sujets les plus fréquents.
FAMILIER = [(re.compile(motif), recherche) for motif, recherche in (
    (r"propri.*\b(?:part|dehors|vir|expuls|recup|repren)|(?:partir|dehors|vir|expuls).*propri", "congé donné par le propriétaire bailleur"), (r"caution|depot de garantie", "dépôt de garantie bail d'habitation"),
    (r"(?:quitt|rend|part|preavis).*(?:appart|logement|maison|location|studio|bail)", "congé donné par le locataire bail"), (r"loyer.*(?:retard|impaye|pay)|(?:retard|impaye).*loyer", "loyers impayés"), (r"augment.*loyer|loyer.*augment", "révision du loyer"),
    (r"amende|\bpv\b|contravention|exces de vitesse|flash", "amende forfaitaire contravention code de la route"), (r"permis.*(?:point|retir|perd)|points?.*permis", "retrait de points permis de conduire"), (r"carte grise|vend.*voiture|voiture.*vend", "vente véhicule carte grise"),
    (r"arret (?:maladie|de travail)", "arrêt maladie démarches à effectuer par le salarié"), (r"licenci|prud'?hom|\bvir[eé]r?\b.*(?:patron|travail|boulot|boite)|patron.*\bvir", "contester un licenciement conseil de prud'hommes"), (r"demission", "démission du salarié"),
    (r"rupture conv", "rupture conventionnelle"), (r"conges? pay|vacances.*(?:patron|travail)", "congés payés du salarié"), (r"heures? sup", "heures supplémentaires"), (r"chomage", "allocation chômage conditions"), (r"retraite", "départ à la retraite du salarié âge minimum légal"),
    (r"retract|rembours.*(?:achat|commande|internet)|(?:achat|commande|internet).*rembours", "droit de rétractation achat à distance"), (r"garantie.*(?:panne|appareil|casse)|(?:panne|casse).*garantie", "garantie légale de conformité"),
    (r"naissance|bebe.*declar", "déclaration de naissance"), (r"passeport", "passeport durée de validité"), (r"carte d'identite|\bcni\b", "carte d'identité renouvellement"), (r"divorc", "divorce par consentement mutuel"), (r"pacs", "conclure un Pacs"),
    (r"heritage|succession|notaire|deces", "succession héritiers démarches"), (r"impot", "déclaration de revenus impôt date limite"), (r"\brsa\b", "revenu de solidarité active conditions"), (r"\bapl\b|aide.*(?:logement|loyer)", "aide personnalisée au logement"),
    (r"voisin.*bruit|bruit.*voisin|tapage", "bruits de voisinage"), (r"plainte|on m'a vol|vol de", "porter plainte"), (r"assurance.*(?:resili|arret|chang)|resili.*assurance", "résiliation contrat d'assurance"), (r"surendett|trop de dettes", "surendettement dossier"))]
CONSIGNE_CHOIX = """Voici une question et des titres de fiches officielles numérotés. Rends les numéros des deux titres dont la fiche contient sûrement la réponse, la meilleure d'abord. Compare bien qui fait quoi : locataire ou propriétaire, salarié ou employeur. Évite les cas particuliers que la question ne cite pas."""
CONSIGNE_QUESTION = """Une personne te raconte sa situation. Écris la question juridique précise dont la réponse la protégerait, avec le délai ou la règle à connaître. Une seule phrase, qui commence par Quel, Quelle, Combien ou Comment. Rien d'autre."""
CONSIGNE_EXTRAITS = """Voici une question, puis des phrases numérotées tirées d'une fiche officielle, avec le cas qu'elles concernent entre crochets. Rends les numéros des une à trois phrases qui répondent directement à la question : d'abord celle qui donne la règle, le délai ou le montant demandé. Si la règle change selon le cas, prends une phrase par cas. Si aucune ne répond, rends une liste vide."""


def _page(url):
    requete = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(requete, timeout=12) as reponse:
        return reponse.read(3_000_000).decode("utf-8", "replace")


def _lire_fiche(numero):
    """(titre, date de vérification, [(cas, phrase exacte)], onglets) d'une fiche. Le texte officiel n'est jamais reformulé."""
    page = _page(f"{OFFICIEL}/particuliers/vosdroits/{numero}")
    page = re.sub(r"(?s)<(script|style|nav|svg|form).*?</\1>", " ", page[max(0, page.find("<main")):])
    page = re.sub(r"</(?:p|li|h\d|div|tr|section|button|legend|label)>|<br ?/?>", "\n", re.sub(r"<(?:h[1-6]|button|legend|label)[^>]*>", "\n##", page))
    lignes = [re.sub(r"\s*:\s*titleContent", "", " ".join(l.split())) for l in html.unescape(re.sub(r"<[^>]+>", " ", page)).split("\n")]  # les bulles d'aide
    lignes = [re.sub(r"(\d) (er|re|e) ", r"\1\2 ", re.sub(r"\s+([,.)])", r"\1", l)) for l in lignes if len(l) > 2]
    debut = next((n for n, l in enumerate(lignes) if l.startswith("Vérifié le")), 0)
    titre = next((l.strip("# ") for l in reversed(lignes[:debut]) if l.startswith("##")), "")
    verifie = re.search(r"Vérifié le ([\w ]+?\d{4})", lignes[debut] if lignes else "")
    fin = next((n for n, l in enumerate(lignes) if n > debut and re.match(r"##? ?(?:Textes de (?:loi|référence)|Services en ligne|Questions ? Réponses|Et aussi|Pour en savoir plus|Cette page vous a)", l)), len(lignes))
    corps = lignes[debut + 1:fin]
    # Les onglets (« Logement vide », « Logement meublé ») sont d'abord listés à la suite, puis repris un par un devant leur contenu.
    listes, suite = [], []
    for l in [*corps, ""]:
        if l.startswith("##"):
            suite.append(l.strip("# "))
        else:
            if len(suite) > 1:
                listes.append(suite)
            suite = []
    comptes = [l.strip("# ") for l in corps if l.startswith("##")]
    listes = [[nom for nom in dict.fromkeys(liste) if comptes.count(nom) > 1 and len(nom) < 90] for liste in listes]
    premiers = next((liste for liste in listes if len(liste) > 1), [])
    seconds = {nom for liste in listes if len(liste) > 1 for nom in liste} - set(premiers)
    phrases, vus, cas, amorce = {}, set(), ("", "", ""), ""  # phrase : les cas où elle est écrite
    for l in corps:
        if l.startswith("##"):
            nom, amorce = l.strip("# "), ""
            if nom in premiers and nom in vus:
                cas = (nom, "", "")
            elif nom in seconds and nom in vus:
                cas = (cas[0], nom, "")
            elif nom not in premiers and nom not in seconds:
                cas = (cas[0], cas[1], nom)
            vus.add(nom)
            continue
        if len(l) < 30 and not (amorce and re.search(r"\d", l)) or len(l) > 700:
            continue
        phrase = f"{amorce} {l[0].lower()}{l[1:]}" if amorce and len(l) < 200 else l
        amorce = l if l.endswith(":") and len(l) < 160 else amorce if len(l) < 200 else ""
        if not l.endswith(":"):
            phrases.setdefault(phrase, []).append(cas)

    def commun(tous):  # une phrase écrite dans plusieurs cas vaut pour leur partie commune
        garde = []
        for noms in zip(*tous):
            if len(set(noms)) > 1:
                break
            garde.append(noms[0])
        return " › ".join(filter(None, garde))
    return titre, verifie[1] if verifie else "", [(commun(tous), phrase) for phrase, tous in phrases.items()], premiers


def _chercher_fiches(mots):
    page = _page(f"{OFFICIEL}/particuliers/recherche-generale?keyword={quote(mots)}")
    return [(numero, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", titre)).split()).removesuffix("(Fiches pratiques)").strip())
            for numero, titre in re.findall(r'href="[^"]*/particuliers/vosdroits/(F\d+)[^"]*"[^>]*>(.*?)</a>', page, re.S)]


def _choisir_fiches(question):
    """Les numéros des deux fiches qui répondent le mieux, et les mots utiles à la recherche."""
    mots = [m.strip(" -•*\"«».0123456789") for m in rediger(CONSIGNE_MOTS, f"Question : {question}", 20).splitlines() if 3 <= len(m.strip()) <= 60][:3]
    dit = f" {normaliser(question)} "
    connus = [recherche for motif, recherche in FAMILIER if motif.search(dit)][:2]
    mots = connus + mots + [" ".join(m for m in re.findall(r"[^\W\d_]{4,}", question) if normaliser(m) not in memoire.BANALS | {"combien", "quel", "quelle", "temps", "jours", "mois", "delai", "donner", "faut"})[:60]]
    with ThreadPoolExecutor(7) as fils:
        *listes, menu = fils.map(_chercher_fiches, [*mots, "zzzzzz"])
    sans, titres = {n for n, _ in menu}, {}  # les liens du menu sont sur toutes les pages
    for rang in range(6):
        for liste in listes:
            propres = [l for l in liste if l[0] not in sans and l[1]]
            if rang < len(propres):
                titres.setdefault(*propres[rang])
    candidats = list(titres.items())[:20]
    choix = _numeros(CONSIGNE_CHOIX, question, [titre for _, titre in candidats], 2) if candidats else []
    premiers = [next((l[0] for l in liste if l[0] not in sans), None) for liste in listes[:len(connus)]]  # sujet connu : la première réponse du site est presque toujours la bonne
    return list(dict.fromkeys(filter(None, premiers + [candidats[n][0] for n in choix])))[:3], " ".join(mots)


def _numeros(consigne, question, lignes, combien):
    """Le petit modèle montre des lignes du doigt ; il n'écrit rien, donc n'invente rien."""
    recu = rediger(consigne, f"Question : {question}\n\n" + "\n".join(f"{n}. {l}" for n, l in enumerate(lignes, 1)), 25,
                   forme={"type": "object", "required": ["numeros"], "properties": {"numeros": {"type": "array", "maxItems": combien, "items": _entier}}})
    return [n - 1 for n in dict.fromkeys(int(n) for n in re.findall(r"\d+", recu)) if 0 < n <= len(lignes)][:combien]


def fiche(question):
    """{titre, adresse, verifie, extraits} : les phrases exactes de service-public.gouv.fr (licence ouverte Etalab 2.0), ou None."""
    if not QUESTION.search(normaliser(question)):  # « mon proprio veut que je parte » : quelle est la vraie question ?
        question = f"{rediger(CONSIGNE_QUESTION, question, 15).strip()[:200]} ({question})"
    numeros, mots = _choisir_fiches(question)
    voulus = memoire._mots(f"{question} {mots}")

    def ouvrir(numero):
        try:
            return numero, *_lire_fiche(numero)
        except OSError:
            return None
    with ThreadPoolExecutor(3) as fils:
        lues = [f for f in fils.map(ouvrir, numeros) if f]
    toutes = [(f, cas, phrase) for f in range(len(lues)) for cas, phrase in lues[f][3]]

    chiffre = re.search(r"combien|delai|preavis|\bage\b|montant|duree|temps|quand", normaliser(question))

    def note(n):
        f, cas, phrase = toutes[n]
        return (2 * len(voulus & memoire._mots(phrase)) + len(voulus & memoire._mots(cas)) + (5 if chiffre else 2) * bool(re.search(r"\d+(?:,\d+)? ?(?:jours?|mois|ans?|heures?|€)|interdit|obligatoire", phrase)) - n / 900 - f / 2)
    meilleures = sorted(sorted(range(len(toutes)), key=note, reverse=True)[:28])
    choix = _numeros(CONSIGNE_EXTRAITS, question, [f"[{lues[f][1]}{' › ' + cas if cas else ''}] {phrase[:300]}" for f, cas, phrase in (toutes[n] for n in meilleures)], 3) if meilleures else []
    if not choix:
        return None
    bonne = toutes[meilleures[choix[0]]][0]
    numero, titre, verifie, _, onglets = lues[bonne]
    return {"titre": titre, "adresse": f"{OFFICIEL}/particuliers/vosdroits/{numero}", "verifie": verifie, "onglets": onglets, "extraits": [[cas, phrase] for f, cas, phrase in (toutes[meilleures[n]] for n in choix) if f == bonne]}


def verifier(question):
    """Claude lit les sites officiels. Du texte seul : une page ne peut déclencher aucune action. Sans Claude, voir fiche()."""
    if memoire.reglage("prive") == "oui":
        return "En mode privé, je ne vais pas vérifier sur Internet."
    return jugement.interroger(jugement.lancer("sonnet", jugement.CONSIGNE_SOURCE, "WebSearch,WebFetch"), question, 75)
