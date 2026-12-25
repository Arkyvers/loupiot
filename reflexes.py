"""Les réflexes : « quand je dis X, tu fais Y ». Appris d'une correction, retrouvés à l'oreille, sans faire réfléchir aucun modèle.
Un réflexe remplace seulement la phrase : l'ordre passe ensuite par le chemin habituel, avec ses demandes d'accord."""
import difflib
import json
import re

import memoire
import oreille
from Workspace.assistant_local import normaliser

PLACE = 1000  # shortcut: au-delà on refuse, retirer les moins utiles quand quelqu'un l'atteint
VERBES = r"(?:mets|allume|éteins|eteins|ouvre|lance|coupe|baisse|monte|ferme|joue|cherche|montre|regarde|lis|filme|prends|active|règle|regle|passe|range|dis|demande|utilise)\b"
MONTRE = re.compile(rf"^(?:(?:non|attention|retiens(?: bien)?(?: que)?|souviens[- ]toi que|apprends(?: que)?|la prochaine fois|à partir de maintenant|maintenant)\s*[,:]?\s+)*"
                    rf"quand je (?:te )?dis\s+[«\"“]?\s*(?P<dit>.+?)\s*[»\"”]?\s*[,:]?\s+(?:(?:ça veut dire|c'est pour dire|fais)\s*[,:]?\s+(?=\S)|tu (?:dois )?(?P<tu>)|(?={VERBES}))(?P<ordre>.+)$", re.I | re.S)
JAMAIS = set("oui non ok stop arrete attends silence annule d'accord vas-y continue merci".split()) | {"tais toi", "vas y"}
APPRIS = re.compile(r"(?:qu'(?:as|est ce que) (?:tu|t') ?(?:as )?appris|qu'as tu appris|qu'est ce que tu as appris|tes (?:lecons|reflexes)|mes (?:lecons|reflexes))")
OUBLIE = re.compile(r"(?:oublie|efface|supprime) (?:(?:cette|la|ta) (?:derniere )?(?:lecon|reflexe)|(?:ce|le|ton) (?:dernier )?reflexe)(?: (?:sur |de )?(?P<quoi>.+))?")


def _tous():
    """(numéro, phrase, ordre), du plus ancien au plus récent."""
    return [(l[0], *json.loads(l[2])) for l in memoire.actifs("réflexe")]


def _nu(texte):
    return oreille.POLITESSE.sub("", texte.strip(oreille.PONCTUATION)).strip(oreille.PONCTUATION + "«»\"“”")


def _imperatif(ordre):
    """« tu m'allumes la télé » devient « allume la télé »."""
    ordre = re.sub(r"^(?:me |m'|m’)", "", ordre.strip(), flags=re.I)
    return re.sub(r"^(\w+e)s\b", r"\1", ordre)


def apprendre(texte):
    """La phrase à dire si on vient de lui montrer un réflexe, sinon None."""
    montre = MONTRE.match(texte.strip())
    if not montre:
        return None
    dit, ordre = _nu(montre["dit"]), montre["ordre"].strip(oreille.PONCTUATION + "«»\"“”")
    ordre = _imperatif(ordre) if montre["tu"] is not None else ordre
    son = oreille.cle(dit)
    if memoire.SECRET.search(texte):
        return "Je ne garde ni code, ni mot de passe, ni numéro de carte ou de compte."
    if len(son) < 3 or normaliser(dit).replace("-", " ") in JAMAIS or son in oreille.CLES:
        return f"« {dit} » a déjà un sens pour moi. Choisis une autre phrase."
    if not ordre or len(texte) > 300 or MONTRE.match(ordre):
        return "Je n'ai pas compris ce que je dois faire. Dis par exemple : quand je dis ambiance, tu mets les lumières en bleu."
    anciens = _tous()
    if len(anciens) >= PLACE:
        return "Mon carnet de leçons est plein. Fais-m'en oublier une d'abord."
    for numero, phrase, _ in anciens:
        if oreille.cle(phrase) == son:
            memoire.effacer(numero)  # la nouvelle leçon corrige l'ancienne
    memoire.executer("INSERT INTO carnet(genre,texte) VALUES (?,?)", "réflexe", json.dumps([dit, ordre], ensure_ascii=False))
    return f"Compris. Quand tu dis « {dit} », je fais : {ordre}."


def trouver(ordre):
    """L'ordre appris pour cette phrase, sinon None. Une négation ou un nombre ne sont jamais devinés."""
    nu = _nu(ordre)
    entendu = oreille.cle(nu)
    connus = {oreille.cle(phrase): voulu for _, phrase, voulu in _tous()} if entendu else {}
    if entendu in connus:
        return connus[entendu]
    if len(entendu) < 7 or oreille.SENS.search(nu) or entendu in oreille.CLES:
        return None
    proches = sorted(((difflib.SequenceMatcher(None, entendu, k).ratio(), k) for k in difflib.get_close_matches(entendu, connus, 2, .9)), reverse=True)
    return connus[proches[0][1]] if proches and (len(proches) == 1 or proches[0][0] - proches[1][0] >= .04) else None


def commander(texte):
    """Montrer, relire ou oublier une leçon. None si la phrase parle d'autre chose."""
    if appris := apprendre(texte):
        return appris
    mot = normaliser(texte).replace("-", " ").strip(" .!?")
    if APPRIS.fullmatch(mot):
        tous = _tous()
        return (f"J'ai appris {len(tous)} chose{'s' * (len(tous) > 1)}. " + " ".join(f"« {dit} » : {ordre}." for _, dit, ordre in tous[-6:])) if tous else "Rien encore. Dis par exemple : quand je dis ambiance, tu mets les lumières en bleu."
    if oublie := OUBLIE.fullmatch(mot):
        tous = [l for l in _tous() if not oublie["quoi"] or oreille.cle(l[1]) == oreille.cle(oublie["quoi"])]
        if not tous:
            return "Je n'ai pas cette leçon."
        memoire.effacer(max(tous)[0])
        return f"J'ai oublié la leçon « {max(tous)[1]} »."
    return None
