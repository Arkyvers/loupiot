"""L'humeur de Loupiot : elle suit ce qu'on lui dit et le fil de l'échange, puis se pose phrase par phrase dans sa réponse.
Les règles viennent de docs/voix/CHARTE.md. Sans intelligence artificielle : aucun délai, et ça marche aussi pendant un jeu. Le modèle peut proposer une humeur, ces règles tranchent."""
import re
import threading
import time

import jugement
from reflexes import normaliser

HUMEURS = ("calme", "sourire", "joie", "taquin", "souci", "tendre", "serieux")
DUREE = 150  # secondes pendant lesquelles une émotion colore encore la suite
PAROLE = 90  # au-delà, ce qu'il dit ne répond plus à cette demande

# Le premier motif trouvé l'emporte : le grave d'abord, la fête à la fin.
SIGNES = [(nom, re.compile(motif)) for nom, motif in (
    ("serieux", r"\b(?:huissier|tribunal|justice|avocat|police|gendarme|amende|impots?|dettes?|loyer|expulsion|licenci\w+|hopital|urgences|medecin|malaise|accident|arnaque|pirat\w+|decede\w*|enterrement|cancer|mal (?:a|au|dans) (?:la |le )?(?:poitrine|coeur|ventre|tete)|code .{0,20}sms)\b"),
    ("tendre", r"\b(?:bonne nuit|je vais (?:dormir|me coucher)|fatigue\w*|creve\w*|epuise\w*|triste|deprim\w+|j'ai le moral|me sens (?:seul\w*|mal|nul\w*)|j'ai peur|angoiss\w+|dure journee|sale journee|(?:ai |j'ai )?(?:rate|loupe) (?:mon|ma|l')|n'ai pas (?:eu|reussi)|j'ai pas (?:eu|reussi)|(?:tu|vous) (?:me|m') ?manqu\w+)\b"),
    ("souci", r"\b(?:j'ai (?:oublie|perdu|casse|efface)|en retard|probleme|galere|mince|zut|merde|punaise|ca (?:marche|fonctionne) (?:pas|plus)|(?:marche|fonctionne|repond) (?:pas|plus)|bug\w*|plant\w+|rame|panne|pas content\w*|enerv\w+|marre|stress\w*)\b"),
    ("taquin", r"\b(?:mdr+|lol|ptdr|(?:ha){2,}h?|(?:hi){2,}|blague|(?:t'es|tu es) (?:\w+ )?(?:le |la )?(?:meilleure?|genial\w*|bete|drole|mignon\w*|nul\w*|fou|folle|marrante?)|je (?:t'aime|t'adore)|bien joue|tu m'aimes)\b"),
    ("joie", r"\b(?:j'ai (?:enfin |bien |ete )?(?:eu|reussi|gagne|fini|valide|decroche|obtenu|pris)|on a (?:enfin )?(?:gagne|reussi|fini)|content\w*|heureu\w+|fiere?|trop bien|super nouvelle|bonne nouvelle|genial|incroyable|youpi|yes|victoire|mon anniversaire|ca (?:marche|fonctionne) (?:enfin|nickel|super))\b"),
)]
NIE = re.compile(r"\b(?:pas|plus|jamais) (?:\w+ )?(?:fatigue|creve|epuise|triste|peur|malade|en retard|de probleme|grave)")
UTILE = re.compile(r"\d|\b(?:heures?|degres?|minutes?|demain|rendez vous|message|mail|adresse|fichier|rappel)\b")
VIVE = re.compile(r"\b(?:bravo|super|genial|felicitations|chouette|oh|ah|youpi|enfin|content\w*|fier|fiere|savais|serieux|trop|bien joue|merveill\w+)\b")
FIN = re.compile(r"(?<=[.!?…])(?<!\bM\.)(?<!\bMme\.)(?<!\bDr\.)\s+")

_verrou = threading.Lock()
_humeur, _quand, _suite, _demande = "calme", 0.0, 0, None


def oublier():
    global _humeur, _quand, _suite, _demande
    with _verrou:
        _humeur, _quand, _suite, _demande = "calme", 0.0, 0, None


def _lue(demande):
    """Ce que sa phrase porte d'elle-même : c'est lui qui donne le ton."""
    dit = normaliser(demande)
    if jugement.secours(demande):
        return "serieux"
    dit = NIE.sub(" ", dit)
    return next((nom for nom, motif in SIGNES if motif.search(dit)), None)


def sentir(demande, avis=None, maintenant=None, essai=False):
    """L'humeur de la réponse à cette demande. `avis` : ce que le modèle a compris, s'il a répondu. `essai` : pour prévoir, sans rien retenir."""
    global _humeur, _quand, _suite, _demande
    maintenant = time.monotonic() if maintenant is None else maintenant
    lue, avis = _lue(demande), avis or {}
    proposee = avis.get("humeur") if avis.get("humeur") in HUMEURS else None
    with _verrou:
        avant, recente = _humeur, _quand and maintenant - _quand < DUREE
        if lue == "serieux" or (avis.get("gravite") or 0) >= 2:
            nouvelle = "serieux"
        elif lue:
            nouvelle = lue
        elif proposee == "taquin" and recente and avant in ("taquin", "tendre", "souci", "serieux"):
            nouvelle = {"taquin": "sourire", "tendre": "tendre"}.get(avant, "calme")  # jamais deux blagues de suite, jamais de la peine à la blague
        elif proposee == "joie" and recente and avant in ("joie", "sourire"):
            nouvelle = "sourire"  # il est passé à autre chose : la fête s'éteint doucement
        elif proposee and proposee != "calme":
            nouvelle = proposee
        elif recente and _suite < 1 and avant in ("joie", "taquin", "tendre"):
            nouvelle = "tendre" if avant == "tendre" else "sourire"  # l'émotion dure un peu, le temps d'une réponse
        else:
            nouvelle = "calme"
        if essai:
            return nouvelle
        _demande, _suite = demande, 0 if lue or proposee and proposee != "calme" else _suite + 1
        if nouvelle != "calme" or not recente:
            _humeur, _quand = nouvelle, maintenant
        return nouvelle


def suivre(demande):
    """Pour les ordres exacts, qui n'ont pas d'avis : l'humeur suit aussi, une seule fois par demande."""
    if demande != _demande:
        sentir(demande)


def actuelle(maintenant=None):
    """L'humeur de l'échange en cours, ou « calme » s'il est terminé."""
    maintenant = time.monotonic() if maintenant is None else maintenant
    with _verrou:
        return _humeur if _quand and maintenant - _quand < PAROLE else "calme"


def placer(texte, humeur=None):
    """Chaque phrase avec son humeur. L'émotion va à la phrase qui la porte ; l'utile reste posé, facile à suivre."""
    humeur, phrases = humeur or actuelle(), [p for p in FIN.split(texte.strip()) if p] or [texte]
    sortie = []
    for rang, phrase in enumerate(phrases):
        dit = normaliser(phrase)
        utile, courte = UTILE.search(dit), len(dit.split()) <= 5
        if humeur == "joie":
            ici = "joie" if not utile and (courte or "!" in phrase or VIVE.search(dit)) else "sourire"
        elif humeur == "souci":
            ici = "souci" if rang == 0 and courte and not utile else "calme"
        elif humeur == "taquin":
            ici = "taquin" if not utile and rang >= len(phrases) - 2 else "calme"
        else:
            ici = humeur
        sortie.append((phrase, ici))
    return sortie
