"""La mémoire des gestes : le chemin qui a réussi dans une fenêtre se refait sans réfléchir. Ce qui change d'une fois à l'autre (« cherche … ») devient une case.
Seuls restent les noms des boutons et la forme de la demande : ni le contenu des cases, ni l'écran."""
import json
import re

import memoire
from Workspace.assistant_local import normaliser

PLACE, CHEMINS = 300, 4  # les plus anciens laissent la leur ; pour une même demande, la page ne propose pas toujours les mêmes boutons


def _plat(texte):
    """Sans accent ni majuscule, et de la même longueur : une place trouvée ici vaut dans l'original."""
    plat = normaliser(texte)
    return plat if len(plat) == len(texte) else texte.lower()


def _titre(case):
    """« Papaoutai de Stromae » : son bouton ne nomme que « Papaoutai »."""
    m = re.fullmatch(r"(.+)(?: de | d['’]| par ).+", case, re.I)
    return m[1] if m else case


def _forme(tache, etapes):
    """(motif de la demande, étapes) où chaque texte écrit qui vient de la demande devient {0}, {1}…"""
    plat, places = _plat(tache), []
    for g in (g for etape in etapes for g in etape if g["geste"] == "ecrire" and len(g["texte"]) > 1):
        trouve = list(re.finditer(rf"(?<!\w){re.escape(_plat(g['texte']))}(?!\w)", plat))
        if len(trouve) == 1 and not any(a < trouve[0].end() and trouve[0].start() < b for a, b in places):
            places.append(trouve[0].span())
    places.sort()
    motif, avant = "", 0
    for a, b in places:
        motif, avant = motif + re.escape(plat[avant:a]) + "(.+?)", b
    cases = [plat[a:b] for a, b in places]

    def vider(texte, nom=True):
        """`nom` : le texte d'un bouton, où la case peut n'être que son titre (marque « t »)."""
        for k, case in enumerate(cases):
            for cherche, marque in ((case, "t" * (nom and _titre(case) == case)), (_titre(case), "t")):
                if (nom or not marque) and re.search(motif_mot := rf"(?<!\w){re.escape(cherche)}(?!\w)", _plat(texte)):
                    texte = re.sub(motif_mot, lambda _: f"\x00{k}{marque}\x00", _plat(texte))
                    break
        return texte
    return motif + re.escape(plat[avant:]), [[{**g, "nom": vider(g["nom"]), "pres": vider(g["pres"]), "texte": vider(g["texte"], False)} for g in etape] for etape in etapes]


def _propre(tache):
    return " ".join(tache.split()).strip(" .!?")


def retenir(programme, tache, etapes):
    """Après une réussite. Une même demande garde ses derniers chemins : le bon dépend de ce que la page montre."""
    etapes = [[g for g in e if g["geste"] != "attendre"] for e in etapes]  # en refaisant, on attend chaque élément, pas une durée
    tache, etapes = _propre(tache), [e for k, e in enumerate(etapes) if e and e != (etapes[k + 1] if k + 1 < len(etapes) else None)]  # refait deux fois : la page n'était pas prête
    if not etapes or len(tache) > 300 or memoire.SECRET.search(tache):
        return
    motif, etapes = _forme(tache, etapes)
    if any(memoire.SECRET.search(g["texte"]) for e in etapes for g in e):
        return
    anciens = memoire.actifs("geste")
    pareils = [(numero, json.loads(texte)[2]) for numero, _, texte, _ in sorted(anciens, reverse=True) if json.loads(texte)[:2] == [programme, motif]]
    connus = [l for l in pareils if l[1] != etapes]
    for numero, _ in [l for l in pareils if l[1] == etapes] + connus[CHEMINS - 1:]:
        memoire.effacer(numero)
    for numero, *_ in sorted(anciens)[:max(0, len(anciens) - PLACE + 1)]:
        memoire.effacer(numero)
    memoire.executer("INSERT INTO carnet(genre,texte) VALUES (?,?)", "geste", json.dumps([programme, motif, etapes], ensure_ascii=False))


def retrouver(programme, tache):
    """(chemins connus pour cette demande, le plus récent d'abord ; cases remplies). ([], []) si elle est nouvelle."""
    tache = _propre(tache)
    plat, chemins, trouvees = _plat(tache), [], []
    for numero, _, texte, _ in sorted(memoire.actifs("geste"), reverse=True):
        ou, motif, etapes = json.loads(texte)
        if ou == programme and (m := re.fullmatch(motif, plat)):
            cases = [tache[a:b] for a, b in (m.span(k + 1) for k in range(m.re.groups))]
            remplir = lambda t: re.sub("\x00(\\d+)(t?)\x00", lambda c: _titre(cases[int(c[1])]) if c[2] else cases[int(c[1])], t)
            chemins.append([[{**g, "nom": remplir(g["nom"]), "pres": remplir(g["pres"]), "sur": "\x00" in g["pres"], "texte": remplir(g["texte"])} for g in e] for e in etapes])
            trouvees = trouvees or cases
    return chemins, trouvees


def _pres(e, elements):
    """Le texte juste avant l'élément : dix boutons « Lecture » se distinguent par ce qu'ils lisent."""
    avant = [x["nom"] for x in elements if x["n"] < e["n"] and x["type"] in ("texte", "lien", "ligne") and x["nom"]]
    return avant[-1][:90] if avant else ""


def decrire(gestes, elements):
    """Les gestes d'une étape, avec de quoi retrouver leurs éléments une autre fois."""
    rendus = []
    for g in gestes:
        e = next((x for x in elements if x["n"] == g["element"]), None)
        pareils = [x["n"] for x in elements if e and (x["type"], x["nom"]) == (e["type"], e["nom"])]
        rendus.append({"geste": g["geste"], "texte": g["texte"], "type": e["type"] if e else "", "nom": e["nom"] if e else "", "pres": _pres(e, elements) if e else "", "rang": pareils.index(e["n"]) if e else 0})
    return rendus


def situer(etape, elements):
    """Les mêmes gestes sur les éléments d'aujourd'hui. None dès qu'un seul manque : on ne clique jamais au hasard."""
    rendus = []
    for g in etape:
        pareils = [x for x in elements if x["type"] == g["type"] and _plat(x["nom"]) == _plat(g["nom"])] if g["type"] else [{"n": None}]
        voisins = [x for x in pareils if g["type"] and _plat(_pres(x, elements)) == _plat(g["pres"])]
        if g.get("sur") and not voisins:
            return None  # à côté de « Stromae » la dernière fois : il faut le trouver à côté du nouveau nom, pas dans les résultats d'avant
        choix = voisins[0] if len(voisins) == 1 else pareils[g["rang"]] if len(pareils) > g["rang"] else None
        if choix is None:
            return None
        rendus.append({"curseur": 1, "geste": g["geste"], "element": choix["n"], "texte": g["texte"]})
    return rendus
