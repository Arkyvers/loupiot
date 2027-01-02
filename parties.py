"""Le carnet de jeu : « note que je dois finir la quête du dragon » pendant une partie, et il le rappelle au lancement suivant de ce jeu. « Où j'en étais ? » le relit, « j'ai fini la quête » l'efface.
Les notes vivent dans son carnet, sur ce PC (genre « jeu ») : « oublie tout » les efface aussi."""
import difflib
import json
import re

import memoire
import tournures
from Workspace.assistant_local import normaliser

GENRE, PLACE = "jeu", 30  # notes gardées par jeu : au-delà, la plus vieille s'en va
_DANS = r"(?:(?:pour|dans|sur) (?P<jeu>.+?),? )?"
NOTE = re.compile(r"(?:(?:pour|dans|sur)\s+(?P<jeu>.+?)\s*,\s*)?(?:prends? (?:en )?note|notes?|n'oublie pas|rappelle-moi la prochaine fois(?: que je (?:joue|lance)(?: (?:à|a) (?P<jeu2>.+?))?)?)\s*(?:,|:)?\s*(?P<debut>que|qu'|de|d')\s*(?P<quoi>.+)", re.I | re.S)
LIRE = re.compile(rf"(?:{_DANS})?(?:ou (?:est ce que )?(?:j'en etais|on en etait|j'en suis|en etais je)|j'en (?:etais|suis) ou|(?:mon |le )?carnet de jeu|mes notes de jeu|je devais faire quoi|qu'est ce que je devais faire)(?: (?:dans|sur|a|pour) (?P<jeu2>.+))?")
DE_JEU = re.compile(r"(?:je (?:dois|devais|veux|voulais|suis|cherche)|j'(?:etais|en suis|ai (?:laisse|cache|range))|il (?:me |nous )?(?:faut|faudra|reste|manque)|faut|on (?:doit|en est|etait))")  # « note que ma sœur arrive à 8 h » n'est pas une quête
FINI = re.compile(r"(?:c'est (?:fait|fini|bon) (?:pour |avec )|j'ai (?:fini|termine|fait|trouve|battu|tue|reussi) |oublie (?:la note sur |la note de )?)(?P<quoi>.+)")
VIDE = re.compile(r"(?:vide|efface|oublie) (?:tout )?(?:le |mon )?carnet(?: de jeu)?(?: (?:de|d'|pour) (?P<jeu>.+))?")


def nom(programme, titre=""):
    """« ArcheAge » plutôt que « archeage.exe » : le titre de sa fenêtre quand il ressemble au programme."""
    court = re.sub(r"(?:[-_ ]?(?:win64|win32|x64|shipping|client|game|dx1[12]|launcher))+$", "", re.sub(r"\.exe$", "", programme or "", flags=re.I), flags=re.I) or programme
    titre = re.split(r" [-–|] |\s{2,}", titre or "")[0].strip()
    if titre and len(titre) < 40 and difflib.SequenceMatcher(None, normaliser(titre).replace(" ", ""), normaliser(court)).ratio() > .5:
        return titre
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", court).replace("_", " ").strip().capitalize() if court.islower() else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", court).replace("_", " ")


def toutes(jeu=None):
    """[(numéro, jeu, note)], de la plus ancienne à la plus récente."""
    lues = [(l[0], *json.loads(l[2])) for l in memoire.actifs(GENRE)]
    return [l for l in lues if jeu is None or _meme(l[1], jeu)]


def _meme(a, b):
    a, b = (re.sub(r"[^a-z0-9]", "", normaliser(x)) for x in (a, b))
    return a == b or min(len(a), len(b)) > 3 and (a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() > .82)


def _effacer(numeros):
    for n in numeros:
        memoire.executer("DELETE FROM carnet WHERE id=? AND genre=?", n, GENRE)


def noter(jeu, quoi):
    siennes = toutes(jeu)
    jeu = siennes[0][1] if siennes else jeu
    _effacer([n for n, _, dit in siennes if normaliser(dit) == normaliser(quoi)] + [n for n, *_ in siennes[:max(0, len(siennes) - PLACE + 1)]])
    memoire.executer("INSERT INTO carnet(genre,texte) VALUES (?,?)", GENRE, json.dumps([jeu, quoi], ensure_ascii=False))
    return f"C'est noté pour {jeu}. Je te le rappelle à ta prochaine partie."


def _a_toi(quoi):
    """« je dois finir ma quête » devient « tu dois finir ta quête »."""
    quoi = quoi.strip(" .!")
    for motif, autre in ((r"\bje\b", "tu"), (r"\bj'(?=ai\b)", "tu "), (r"\bj'", "tu "), (r"\bm'", "t'"), (r"\bme\b", "te"), (r"\bmon\b", "ton"), (r"\bma\b", "ta"), (r"\bmes\b", "tes"), (r"\btu ai\b", "tu as")):
        quoi = re.sub(motif, autre, quoi, flags=re.I)
    return quoi


def rappel(jeu, lancement=False):
    """Ce qu'il dit au lancement, ou quand on demande où on en était. Vide s'il n'y a rien à dire au lancement."""
    siennes = [_a_toi(dit) for _, _, dit in toutes(jeu)][-4:]
    if not siennes:
        return "" if lancement else f"Je n'ai rien noté pour {jeu}." if jeu else "Ton carnet de jeu est vide. Pendant une partie, dis : note que je dois finir cette quête."
    return f"{jeu}. La dernière fois, tu m'as dit : " + " ; ".join(siennes) + "."


def concerne(ordre):
    """Vrai si la phrase peut parler du carnet de jeu : inutile, sinon, d'aller voir quel jeu tourne."""
    dits = (normaliser(ordre).replace("-", " ").strip(" .!?"), *tournures.nettoyer(ordre))
    return bool(NOTE.fullmatch(ordre.strip()) or any(motif.fullmatch(dit) for dit in dits for motif in (LIRE, VIDE, FINI)))


def commander(ordre, en_jeu=None, dernier=None):
    """La phrase à dire si l'ordre parle du carnet de jeu, sinon None. `en_jeu` : le nom du jeu lancé ; `dernier` : celui de la dernière partie."""
    if m := NOTE.fullmatch(ordre.strip()):
        jeu = m["jeu"] or m["jeu2"] or en_jeu
        connu = next((j for _, j, _ in toutes() if jeu and _meme(j, jeu)), None)
        if not jeu or (m["jeu"] or m["jeu2"]) and not connu and not (en_jeu and _meme(en_jeu, jeu)) and not m["jeu2"]:
            return None  # pas de jeu lancé : c'est une note ou un souvenir comme un autre
        if m["debut"].lower() in ("que", "qu'") and not DE_JEU.match(normaliser(m["quoi"])):
            return None
        debut = {"que": "", "qu'": "", "de": "je dois ", "d'": "je dois "}[m["debut"].lower()]
        return noter(connu or (en_jeu if en_jeu and _meme(en_jeu, jeu) else jeu.strip()), debut + m["quoi"].strip(" .!"))
    for dit in dict.fromkeys((normaliser(ordre).replace("-", " ").strip(" .!?"), *tournures.nettoyer(ordre))):
        if m := LIRE.fullmatch(dit):
            jeu = m["jeu"] or m["jeu2"] or en_jeu or dernier or next((j for _, j, _ in toutes()[::-1]), None)
            return rappel(next((j for _, j, _ in toutes() if jeu and _meme(j, jeu)), jeu))
        if (m := VIDE.fullmatch(dit)) and (m["jeu"] or "jeu" in dit):
            jeu = m["jeu"] or en_jeu
            visees = toutes(jeu) if jeu else toutes()
            _effacer([n for n, *_ in visees])
            return f"J'ai vidé ton carnet{' de ' + visees[0][1] if jeu and visees else ' de jeu'}." if visees else "Il n'y avait rien dedans."
        if (en_jeu or dernier) and (m := FINI.fullmatch(dit)):
            mots = {x for x in re.findall(r"\w{4,}", m["quoi"])}
            note = max(toutes(en_jeu or dernier), key=lambda l: len(mots & set(re.findall(r"\w{4,}", normaliser(l[2])))), default=None)
            if note and mots & set(re.findall(r"\w{4,}", normaliser(note[2]))):
                _effacer([note[0]])
                return f"Bravo. J'enlève ça de ton carnet : {_a_toi(note[2])}."
    return None
