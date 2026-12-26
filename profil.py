"""Les noms choisis par l'utilisateur. Le code écrit « Jarvis » et « Untel » ; ce module les remplace au moment de parler ou de demander à Claude."""
import re

import memoire
import personnages


def assistant():
    return memoire.reglage("nom_assistant") or "Jarvis"


def utilisateur():
    return memoire.reglage("nom_utilisateur") or ""


def feminin():
    """La voix choisie est-elle celle d'une fille ou d'une femme ? L'ancienne voix l'est."""
    import timbre  # ici : il amène tout le son avec lui, inutile à ceux qui ne veulent qu'un nom
    return timbre.presentes().get(timbre.choisie(), {"genre": "f"}).get("genre") == "f"


def incarner(texte):
    """La voix choisie décide de son caractère, de ses mots et de l'accord : « je suis prêt » ou « je suis prête »."""
    import timbre
    voix, elle = timbre.choisie(), feminin()
    texte = texte.replace("‹personnage›", f"{personnages.caractere(voix)} Parle de toi au {'féminin' if elle else 'masculin'}.".strip())
    return texte.replace("‹exemples›", personnages.exemples(voix)).replace("‹e›", "e" if elle else "")


# Le petit cerveau oublie l'accord une fois sur quinze, et « je suis fier » dit par une voix de fille s'entend tout de suite.
QUALITES = {"prêt": "prête", "content": "contente", "fier": "fière", "heureux": "heureuse", "curieux": "curieuse", "jaloux": "jalouse", "certain": "certaine", "impatient": "impatiente", "patient": "patiente", "discret": "discrète", "inquiet": "inquiète",
            "surpris": "surprise", "attentif": "attentive", "vif": "vive", "loyal": "loyale", "ravi": "ravie", "désolé": "désolée", "enchanté": "enchantée", "sûr": "sûre", "seul": "seule", "perdu": "perdue", "ton assistant": "ton assistante", "un assistant": "une assistante"}
_AVANT = r"(?: (?:bien|très|trop|si|tellement|super|vraiment|toujours|aussi|déjà|surtout|juste|tout|toute|là|plus|plutôt|encore|assez|un peu))*"
_NOMS = r"(?!(?:moitié|bébé|été)\b)"
_LUI = r"\b(?:tu|te|toi|il|elle|on|vous|nous|que)\b|\b(?:t|qu|l)['’]"
MOI = re.compile(rf"((?:\bje (?:suis|serai|serais|reste|resterai|me sens)|\bj['’](?:étais|ai été)|\b(?:je|j['’])(?:(?!{_LUI})[^.!?])*?\bêtre){_AVANT} )({'|'.join(sorted({*QUALITES, *QUALITES.values()}, key=len, reverse=True))}|{_NOMS}\w+ée?)\b", re.I)
# « Prête ! », « Contente de te voir. » : une phrase sans « je » qui parle quand même de lui. « Prêt ? » parle de l'autre.
SEUL = re.compile(r"((?:^|(?<=[.!?…] )))((?:prêt|content|ravi|désolé|enchanté)e?|fier|fière|heureu(?:x|se)|impatiente?)(?= ?[.!…]|$|(?: (?:de|pour|que|comme)\b| (?:d|qu)['’]|,)[^.!?…]*(?:[.!…]|$))", re.I)


ELISION = re.compile(r"(?<!-)\b([tsn])e (?=[aeiouyéèêàâîôû])")  # « te aider », que le petit cerveau écrit parfois. En minuscules seulement : « Te Amo » est un titre

def accorder(texte):
    """Ce qu'il dit de lui, au genre de sa voix. Ce qui parle de l'utilisateur ou d'un autre ne change pas."""
    elle, contraires = feminin(), {f: m for m, f in QUALITES.items()}

    def reprendre(m):
        mot = m[2].lower()
        juste = (QUALITES if elle else contraires).get(mot) or (mot + "e" if elle and mot.endswith("é") else mot[:-1] if not elle and mot.endswith("ée") else mot)
        return m[1] + (juste[0].upper() + juste[1:] if m[2][0].isupper() else juste)
    morceaux = re.split(r"(«[^»]*»|\"[^\"]*\")", texte)  # entre guillemets, ce sont les mots d'un autre
    return "".join(m if rang % 2 else ELISION.sub(r"\1'", SEUL.sub(reprendre, MOI.sub(reprendre, m))) for rang, m in enumerate(morceaux))


def personnaliser(texte):
    if "‹" in texte:
        texte = incarner(texte)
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
        return personnaliser(f"Enchanté‹e›, {nom}.")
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
