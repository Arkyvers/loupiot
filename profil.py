"""Les noms choisis par l'utilisateur. Le code écrit « Jarvis » et « Untel » ; ce module les remplace au moment de parler ou de demander à Claude."""
import re

import memoire


def assistant():
    return memoire.reglage("nom_assistant") or "Jarvis"


def utilisateur():
    return memoire.reglage("nom_utilisateur") or ""


def personnaliser(texte):
    qui, lui = utilisateur(), assistant()
    texte = re.sub(r"\bUntel\b", lambda _: qui, texte) if qui else re.sub(r",? ?\bUntel\b", "", texte)
    return texte if lui == "Jarvis" else re.sub(r"\b(?:JARVIS|Jarvis)\b", lambda _: lui, texte)


def _propre(nom):
    return " ".join(str(nom or "").split()).strip(" .!?,\"'«»")


def refuser(qui, nom):
    """Pourquoi ce nom ne va pas, ou None."""
    nom = _propre(nom)
    if not re.fullmatch(r"[^\W\d_]+(?:[ '-][^\W\d_]+)?", nom) or not 2 <= len(nom) <= 20:
        return "Il me faut un vrai nom : un ou deux mots, sans chiffre."
    if qui == "assistant" and len(nom) < 4:
        return f"« {nom} » est trop court : je croirais qu'on m'appelle sans arrêt. Choisis au moins quatre lettres."
    return None


def nommer(qui, nom):
    """Change un nom et rend la phrase à dire."""
    if refus := refuser(qui, nom):
        return refus
    nom = _propre(nom)
    nom = nom[0].upper() + nom[1:]
    if qui == "utilisateur":
        memoire.regler("nom_utilisateur", nom)
        return f"Enchanté, {nom}."
    memoire.regler("nom_assistant", nom)
    return f"D'accord, je m'appelle {nom}. Dis « {nom} » pour me parler."


def commander(ordre):
    """« Appelle-toi Nova », « je m'appelle Léa ». None : ce n'en est pas une."""
    for qui, motif in (("assistant", r"(?:appelle[- ]toi|tu t['’]appelles|(?:change|remplace) ton nom (?:en|par)|ton (?:nouveau )?nom (?:est|c['’]est)) (.+)"),
                       ("utilisateur", r"(?:je m['’]appelle|appelle[- ]moi|mon (?:nom|prénom) (?:est|c['’]est)) (.+)")):
        trouve = re.fullmatch(motif, ordre.strip(" .!?"), re.I)
        if trouve and len(trouve[1].split()) <= 2:
            return nommer(qui, trouve[1])
    return None
