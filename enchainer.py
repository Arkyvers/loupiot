"""Plusieurs demandes dans une phrase : « ouvre Spotify, mets du rap, baisse le son à 20 et rappelle-moi dans une heure de manger ».
La phrase se coupe seulement là où le morceau suivant commence par un ordre. Un message, une note ou un rappel garde tout ce qui le suit : « écris à Léa que j'arrive et que je prends du pain » reste entier.
Chaque morceau passe ensuite par le chemin habituel, avec ses demandes d'accord (jarvis_vocal.suivante)."""
import re

from machine import MOTEURS
from Workspace.assistant_local import normaliser

# Les ordres qu'il sait suivre, à l'impératif : « ouvre », « tu ouvres », « ouvrir »
ORDRES = (r"ouvr(?:e|es|ir)|lanc(?:e|es|er)|demarr(?:e|es|er)|ferm(?:e|es|er)|met(?:s|tre)?|coup(?:e|es|er)|baiss(?:e|es|er)|mont(?:e|es|er)|augment(?:e|es|er)|diminu(?:e|es|er)|allum(?:e|es|er)|etein(?:s|t|dre)|(?:etends?|etan[ts]|etangs?)(?= (?:la|les|le|ma|mes) )|mais(?= (?:(?:du|de la|des) \w+\s*(?:$|,|et\b|puis\b)|(?:le|la|les) \S+(?: \S+)?(?: \S+)? (?:a \d|a fond|en (?!\w+ (?:est|a)\b)\w+|sur ))(?!.*\breste))|cherch(?:e|es|er)|"
          r"montr(?:e|es|er)|affich(?:e|es|er)|cliqu(?:e|es|er)|coch(?:e|es|er)|decoch(?:e|es|er)|descend(?:s|re)?|remont(?:e|es|er)|rang(?:e|es|er)|agrandi(?:s|r)|redui(?:s|re)|jou(?:e|es|er)|activ(?:e|es|er)|desactiv(?:e|es|er)|"
          r"regl(?:e|es|er)|pass(?:e|es|er)|rappel(?:le|les|er)|reveil(?:le|les|ler)|lis|lire|verrouill(?:e|es|er)|liber(?:e|es|er)|chang(?:e|es|er)|branch(?:e|es|er)|arret(?:e|es|er)|annul(?:e|es|er)|film(?:e|es|er)|gard(?:e|es|er)|"
          r"tap(?:e|es|er)|trouv(?:e|es|er)|compar(?:e|es|er)|renseign(?:e|es|er)|fais|faire|va|vas|ajout(?:e|es|er)|not(?:e|es|er)|pren(?:ds|dre)|prepar(?:e|es|er)|deplac(?:e|es|er)|habill(?:e|es|er)|utilis(?:e|es|er)|suis|suivre|nettoi(?:e|es)|nettoyer|ecri(?:s|re)|envoi(?:e|es)|envoyer|dis|dire|demand(?:e|es|er)|repond(?:s|re)?")
_TU = r"(?:(?:et |puis |apres |ensuite |enfin |aussi )*(?:tu (?:me |m'|te |t'|le |la |les |lui )?|il faut (?:me |le |la |les )?|je (?:veux|voudrais) que tu (?:me |m')?|(?:est ce que )?tu (?:peux|pourrais) (?:me |m'|aussi )?|peux tu |n'oublie pas de (?:me )?|s'il te plait )?)"
COMMENCE = re.compile(rf"{_TU}(?:{ORDRES})\b(?! (?:que|qu'|si|ce que)\b)")
# Ceux-là gardent la fin de la phrase pour eux : ce qui suit est leur texte
GARDE_TOUT = re.compile(rf"{_TU}(?:ecri|envoi|envoy|dis\b|dire\b|demand|repond|not(?:e|es|er)\b|ajout|rappel|retien|souviens|prends? (?:une |en )?note|dict)")
MESSAGE = re.compile(rf"{_TU}(?:ecri|envoi|envoy|dis\b|dire\b|demand|repond|dict)")
# « Cherche un resto et dis-moi s'il est ouvert » : raconter ce qu'il a trouvé fait partie de la recherche
CHERCHE, RACONTE = re.compile(rf"{_TU}(?:cherch|trouv|renseign|compar|regard|fais (?:moi )?(?:une |des )?recherche)"), re.compile(rf"{_TU}(?:dis|dire|previens|explique|raconte|resume|donne)\b")
FORT = re.compile(r"(?:,\s*)?(?:\bet\s+)?\b(?:puis|ensuite|apr[eè]s (?:ça|ca|cela|quoi)|enfin)\b[\s,]*|\s*[.;!]\s+", re.I)
# « … et éteins la lumière » s'entend « éteins » d'un seul souffle : l'oreille écrit « étans la lumière », sans « et »
FAIBLE = re.compile(r"\s*,\s*(?:et\s+)?|\s+et\s+(?:aussi\s+)?|\s+(?=(?:[ée]tei(?:ns|nt)|[ée]tan[ts]|[ée]tends?|[ée]tangs?) (?:la|les|le|ma|mes) (?:lumi|led|lampe|t[ée]l[ée]))", re.I)
PRONOM = re.compile(r"^(?P<verbe>\S+?)-(?P<p>le|la|les|lui)\b(?P<reste>.*)$|^(?P<verbe2>\S+?)\s+(?P<p2>ça|ca)\b(?P<reste2>.*)$", re.I)
OBJET = re.compile(r"^(?:\S+\s+)??(?:ouvre|lance|d[ée]marre|mets|affiche|montre|prends)(?:[ -]moi)?\s+(?P<quoi>.+?)(?:\s+(?:[àa] (?:gauche|droite|fond)|en (?:grand|petit|plein [ée]cran)|sur .+|dans .+))?$", re.I)


# « Mets les lumières en rouge, Discord à gauche et le son à 30 » : un seul verbe pour trois choses. Il ne se partage que si chaque morceau est bien une de ces choses-là.
_LAMPES = r"(?:les |la |mes |ma |l')?(?:lumieres?|leds?|lampes?|ampoules?)"
PARTAGE = ((r"mets|met|regle|passe", rf"{_LAMPES}(?: .+)? (?:en|a) .+|(?:le )?(?:son|volume) (?:a|au) .+|la (?:tele|musique) (?:a|en) .+|(?:la fenetre )?\S+(?: \S+){{0,2}} (?:a (?:gauche|droite)|sur (?:l'autre|le) .+|en (?:grand|petit))"),
           (r"allume|eteins|rallume", rf"{_LAMPES}(?: (?:du|de la|de l'|des) \S+)?|(?:la |ma )?(?:tele|television)"), (r"ouvre|lance|demarre|ferme|agrandis|reduis", r"(?:le |la |les |l')?[\w.+]+(?: [\w.+]+){0,2}"))


def _nue(texte):
    return re.sub(r"^(?:et|puis|ensuite|apres|alors|bon|ok|allez|euh|donc|aussi)[ ,]+", "", normaliser(texte).replace("-", " ").strip(" .!?,"))


def _commence(texte):
    return bool(COMMENCE.match(_nue(texte)))


def _couper(texte, motif):
    """Aux endroits où la suite commence par un ordre, et seulement là."""
    morceaux, debut = [], 0
    for m in motif.finditer(texte):
        suite = _nue(texte[m.end():])
        if m.start() > debut and COMMENCE.match(suite) and not (RACONTE.match(suite) and CHERCHE.match(_nue(texte[debut:]))):
            morceaux.append(texte[debut:m.start()])
            debut = m.end()
    return [*morceaux, texte[debut:]]


OUVRE_SITE = re.compile(rf"(?:ouvre|lance|va (?:sur|dans)|mets toi sur)(?: moi)? (?:le site (?:de |d')?)?(?P<site>{'|'.join(sorted(MOTEURS, key=len, reverse=True))})")
CHERCHE_LA = re.compile(r"(?:re)?(?:cherche[rz]?|tape[rz]?|[ée]cris|trouve[rz]?)(?:[ -](?:moi|y|dedans))? (?P<quoi>(?!.* sur (?:internet|cette|la page|le web|google)\b).+)", re.I)


def _relier(morceaux):
    """« Ouvre Discord et mets-le à droite » : « le » est Discord. « Ouvre YouTube et cherche des recettes » : il cherche sur YouTube, en une fois."""
    objet, relies = None, []
    for m in morceaux:
        if relies and (site := OUVRE_SITE.fullmatch(_nue(relies[-1]))) and (c := CHERCHE_LA.fullmatch(m)):
            relies[-1] = f"cherche {c['quoi']} sur {site['site']}"
            continue
        if objet and (p := PRONOM.match(m)):
            m = f"{p['verbe'] or p['verbe2']} {objet}{p['reste'] or p['reste2'] or ''}"
        elif trouve := OBJET.match(m):
            objet = trouve["quoi"]
        relies.append(m)
    return relies


def _partager(morceau, entier):
    """« Éteins la lumière et la télé » : deux ordres. `entier(dit)` : vrai si la phrase entière a déjà un sens (« Discord à droite et YouTube à gauche » se fait d'un seul geste)."""
    m = re.match(r"\s*(\S+)\s+(.+)", morceau, re.S)
    if not m or entier(morceau):
        return [morceau]
    parts = [p for p in re.split(r"\s*,\s*(?:et\s+)?|\s+et\s+", m[2].strip(" .!?")) if p]
    for verbes, chose in PARTAGE:
        if len(parts) > 1 and re.fullmatch(verbes, _nue(m[1])) and all(re.fullmatch(chose, _nue(p)) for p in parts):
            return [f"{m[1]} {p}" for p in parts]
    return [morceau]


def couper(ordre, entier=lambda dit: False):
    """Les demandes de cette phrase, dans l'ordre où il les a dites. Une seule demande : [ordre], sans y toucher."""
    brut = ordre.strip()
    if len(brut) > 400 or not _commence(brut):  # une question ou une histoire n'est pas une suite d'ordres
        return [ordre]
    faits = []
    for bloc in _couper(brut, FORT) if not MESSAGE.match(_nue(brut)) else [brut]:
        reste = bloc
        while reste:
            if GARDE_TOUT.match(_nue(reste)):
                faits.append(reste)
                break
            premiers = _couper(reste, FAIBLE)
            faits.append(premiers[0])
            reste = reste[reste.index(premiers[1], len(premiers[0])):] if len(premiers) > 1 else ""
    faits = [p for f in faits if f.strip(" ,.;") for p in ([f.strip(" ,.;")] if GARDE_TOUT.match(_nue(f)) else _partager(f.strip(" ,.;"), entier))]
    return _relier([re.sub(r"^(?:(?:et|puis|ensuite|enfin|aussi)\s+)+", "", f, flags=re.I) for f in faits]) if len(faits) > 1 else [ordre]


def resumer(dites):
    """Une seule réponse pour toute la phrase : chaque chose une fois, et « C'est fait » ne se répète pas."""
    vues, gardees = set(), []
    for dit in dites:
        for phrase in re.split(r"(?<=[.!?…])\s+", dit.strip()):
            if phrase and normaliser(phrase) not in vues:
                vues.add(normaliser(phrase))
                gardees.append(phrase)
    utiles = [p for p in gardees if normaliser(p).strip(" .!") not in ("c'est fait", "voila", "d'accord", "ok")]
    return " ".join(utiles) if utiles else "Tout est fait." if gardees else ""
