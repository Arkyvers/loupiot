"""Ses curseurs sur des demandes simples : « clique sur Fichier », « coche le lait, le café et le riz », « descends », « écris bonjour ici », « ouvre le deuxième résultat ».
Aucun cerveau et rien qui sorte du PC : la phrase est comprise ici, l'élément est cherché par son nom dans la fenêtre, et le geste part aussitôt. S'il hésite, il montre des numéros.

`comprendre` ne fait que lire la phrase. Les gestes eux-mêmes passent par controle.Controle.toucher, avec ses interdits et ses demandes d'accord."""
import difflib
import re

import oreille
import tournures
from Workspace.assistant_local import normaliser

RANGS = {"premier": 1, "premiere": 1, "1er": 1, "1re": 1, "1ere": 1, "deuxieme": 2, "second": 2, "seconde": 2, "2e": 2, "2eme": 2, "troisieme": 3, "3e": 3, "3eme": 3, "quatrieme": 4, "4e": 4, "cinquieme": 5, "5e": 5,
         "sixieme": 6, "6e": 6, "septieme": 7, "huitieme": 8, "neuvieme": 9, "dixieme": 10, "dernier": -1, "derniere": -1}
GENRES = {"bouton": ("bouton",), "lien": ("lien",), "onglet": ("onglet",), "case": ("case",), "menu": ("menu",), "option": ("option",), "choix": ("option", "case"), "champ": ("champ",),
          "resultat": ("lien",), "video": ("lien",), "article": ("lien",), "titre": ("lien",), "proposition": ("lien", "élément"), "ligne": ("élément", "ligne"), "element": ("élément", "bouton", "lien")}
_GENRE = "|".join(sorted((g + "s?" for g in GENRES), key=len, reverse=True))
_LE = r"(?:le |la |les |l'|un |une |ce |cet |cette |ton |mon |ma )?"
CLIQUE = re.compile(rf"(?:re)?(?:clique[rz]?|cliquer|appuie[rz]?|appuyer)(?: (?:sur|dans))? (?P<quoi>(?!(?:sur |dans )?(?:pause|play|lecture|stop)\b).+)")
COCHE = re.compile(r"(?P<non>de)?coche[rz]? (?P<quoi>.+)")
CHOISIS = re.compile(rf"(?:ouvre|ouvrir|choisis|choisir|selectionne[rz]?|va (?:sur|dans)|active|montre)(?: moi)? (?P<quoi>{_LE}(?:(?P<rang>{'|'.join(RANGS)}) (?P<genre>{_GENRE})|(?:{_GENRE}) (?!de (?:ma|ton|la) ).+))")
ORDINAL = re.compile(rf"{_LE}(?P<rang>{'|'.join(RANGS)}) (?P<genre>{_GENRE})(?: (?:de la (?:page|liste)|de la recherche|en haut|affiche))?")
NOMME = re.compile(rf"{_LE}(?:(?P<genre>{_GENRE}) )?(?P<nom>.+)")
PAS_ICI = re.compile(r"\b(?:tache|demarche|rappel|rendez vous)s?\b")  # « coche la tâche 3 » parle de son carnet
NUMEROS = re.compile(r"(?:(?:montre|affiche|mets)(?: moi)? )?(?:les |des |tes )?numeros|(?:montre|affiche)(?: moi)? (?:ou (?:cliquer|je peux cliquer|tu peux cliquer)|ce (?:que tu peux|qu'on peut) cliquer)")
NUMERO = re.compile(r"(?:(?:clique|appuie)(?: sur)? |choisis |prends )?(?:le |la )?(?:numero |bouton )?(?P<n>\d{1,2})")
_ICI = r"(?:ici|la dedans|(?:dans|sur) (?:cette|la|ce|le) (?:page|site|fenetre|appli(?:cation)?|logiciel))"
CHERCHE = re.compile(rf"(?:cherche|recherche|trouve)(?: moi)? (?P<texte>.+?) {_ICI}|(?:{_ICI},? )(?:cherche|recherche|trouve)(?: moi)? (?P<texte2>.+)")
ECRIS = re.compile(r"(?:[ée]cri[st]?|[ée]crire|tape[rz]?|saisi[srt]?|marque[rz]?|dicte[rz]?)[ -]?(?:moi )?(?:(?P<ici>ici|[àa] cet endroit|l[àa])\s*[:,]?\s+(?P<texte>.+)|(?P<texte2>.+?)\s+(?P<ici2>ici|[àa] cet endroit)|(?P<texte3>.+?)\s+dans\s+(?P<champ>(?:le |la |l['’])?.+?))"
                   r"(?P<valide>\s*(?:,|et|puis)\s+(?:valide|fais entrée|appuie sur entrée|cherche|lance la recherche|entre))?", re.I | re.S)
TAPE = re.compile(r"tape[rz]?\s+(?P<texte>.+?)(?P<valide>\s*(?:,|et|puis)\s+(?:valide|fais entrée|appuie sur entrée))?", re.I | re.S)
PAS_UN_CHAMP = re.compile(r"\b(?:message|mail|lettre|poeme|texte|histoire|note|liste|carnet|agenda|tete|ordre|minutes?|heures?|jours?|style|langue)\b|\ba \w+ que\b")
_FIN = r"(?: (?:encore|un peu|un peu plus|plus|la page|la|dans la page|sur la page|stp|s'il te plait))*"
DEFILE = ((re.compile(rf"(?:descends?|descendre|defile[rz]?(?: vers le bas)?|scrolle?[rz]?(?: vers le bas)?|va plus bas|baisse la page){_FIN}"), "bas"),
          (re.compile(rf"(?:remonte[rz]?|scrolle?[rz]? vers le haut|defile[rz]? vers le haut|va plus haut|monte la page){_FIN}"), "haut"),
          (re.compile(r"(?:(?:descends|va|aller|defile) )?(?:tout )?en bas(?: de la page)?|(?:va |aller )?a la fin de la page"), "fin"),
          (re.compile(r"(?:(?:remonte|va|aller) )?tout en haut(?: de la page)?|remonte en haut(?: de la page)?|(?:va |reviens )?(?:au debut|en haut) de la page"), "debut"))
NAVIGUE = (  # dans un navigateur seulement : (ce qu'il dit, les touches, ce qu'on lui répond)
    (r"(?:reviens|retourne|va)(?: a la page| en arriere| d'avant| precedente)+|page (?:precedente|d'avant)|retour (?:en )?arriere|precedent", ("alt", "left"), "Page d'avant."),
    (r"(?:recharge|actualise|rafraichis)(?: (?:la|cette) page)?", ("f5",), "Je recharge."), (r"(?:ouvre (?:moi )?)?(?:un )?nouvel onglet|ouvre un autre onglet", ("ctrl", "t"), "Nouvel onglet."),
    (r"(?:(?:passe a|va sur|change pour) )?(?:l')?onglet (?:suivant|d'apres|a droite)|change d'onglet", ("ctrl", "tab"), "Onglet suivant."), (r"(?:(?:reviens a|va sur) )?(?:l')?onglet (?:precedent|d'avant|a gauche)", ("ctrl", "shift", "tab"), "Onglet d'avant."),
    (r"(?:rouvre|remets|restaure)(?: moi)? (?:l'onglet|le dernier onglet|l'onglet ferme|cet onglet)(?: ferme)?", ("ctrl", "shift", "t"), "Je l'ai rouvert."), (r"ferme (?:cet onglet|l'onglet)(?: la)?", ("ctrl", "w"), "Onglet fermé."),
    (r"(?:zoome|agrandis la page|grossis(?: la page)?|ecris plus gros)", ("ctrl", "+"), "Plus grand."), (r"(?:dezoome|reduis la page|rapetisse(?: la page)?)", ("ctrl", "-"), "Plus petit."), (r"(?:zoom normal|remets le zoom(?: normal)?|taille normale)", ("ctrl", "0"), "Taille normale."))
# {ce qu'il dit : les mots que portent ces boutons}, le plus souvent dans une vidéo
CONNUS = ((r"(?:passe|saute|ignore|zappe|enleve|vire)(?: moi)? (?:la |les |cette |l')?(?:pubs?|publicites?|annonces?)", r"ignorer(?: (?:les annonces|l'annonce|la pub))?|passer (?:les annonces|l'annonce|la pub)|skip(?: ads?)?", "la pub"),
          (r"(?:mets|active|enleve|coupe|desactive)(?: moi)? (?:les |des )?sous ?titres?", r"(?:sous-titres|subtitles|captions).*", "les sous-titres"),
          (r"(?:mets |passe )?(?:a )?(?:la )?video suivante|passe a la suivante", r"(?:vidéo )?suivante?(?: \(.*\))?|next(?: \(.*\))?", "la suivante"),
          (r"(?:like|aime)(?: (?:la|cette) video)?|mets un (?:like|j'aime|pouce)(?: (?:a|sur) (?:la|cette) video)?", r"(?:cliquez sur )?[«\"]?j.aime.*|like this video.*", "J'aime"),
          (r"(?:mets |passe )?(?:la video )?en plein ecran|mets la video en grand", r"plein écran.*|full ?screen.*", "Plein écran"), (r"(?:quitte|sors du|enleve le|arrete le) (?:mode )?plein ecran", r"quitter le (?:mode )?plein écran.*|exit full ?screen.*", "le plein écran"),
          (r"(?:refuse|refuser) (?:les |tous les )?cookies?", r"(?:tout |tous )?refuser(?: (?:tout|les cookies|et fermer))?|continuer sans accepter|reject all", "Refuser"))
# Le même bouton, d'un programme à l'autre et d'une langue à l'autre
SYNONYMES = {"rechercher": "recherche search chercher", "recherche": "rechercher search chercher", "envoyer": "send", "fermer": "close", "suivant": "next suivante continuer", "precedent": "previous back precedente", "parametres": "settings reglages options", "reglages": "settings parametres options",
             "accepter": "accept tout-accepter autoriser", "annuler": "cancel", "connexion": "login sign-in se-connecter s-identifier", "se connecter": "login sign-in connexion", "enregistrer": "save sauvegarder", "ajouter": "add", "modifier": "edit", "partager": "share", "telecharger": "download", "accueil": "home",
             "fichier": "file", "edition": "edit", "affichage": "view", "aide": "help", "lecture": "play lire", "valider": "ok confirmer submit", "profil": "account compte profile", "compte": "account profil"}


def _nue(texte):
    return normaliser(texte).replace("-", " ").strip(" .!?,")


def _morceaux(quoi):
    """« le lait, le café et le riz » : chaque nom, dans l'ordre. « Fichier puis sur Enregistrer » aussi."""
    return [m for m in re.split(r" ?, (?:et |puis )?(?:sur )?| et (?:puis )?(?:sur )?| puis (?:sur )?| ensuite (?:sur )?", quoi) if m]


def _vise(quoi, genre=None):
    if (m := ORDINAL.fullmatch(quoi)):
        return dict(quoi="cliquer", rang=RANGS[m["rang"]], genre=m["genre"].rstrip("s"), nom="")
    m = NOMME.fullmatch(quoi)
    return dict(quoi="cliquer", rang=0, genre=genre or (m["genre"] or "").rstrip("s"), nom=m["nom"])


def comprendre(ordre, numeros=False):
    """Les gestes que demande cette phrase, ou None si elle parle d'autre chose. `numeros` : des numéros sont affichés, « le 12 » en choisit un."""
    brut = ordre.strip(" .!?")
    for nu in dict.fromkeys((_nue(ordre), *(t.strip(" .!?,") for t in tournures.nettoyer(ordre)))):
        if numeros and (m := NUMERO.fullmatch(nu)):
            return [dict(quoi="numero", n=int(m["n"]))]
        if NUMEROS.fullmatch(nu):
            return [dict(quoi="numeros")]
        for motif, sens in DEFILE[::-1]:  # « tout en bas » avant « descends »
            if motif.fullmatch(nu):
                return [dict(quoi="defiler", sens=sens)]
        for motif, touches, dit in NAVIGUE:
            if re.fullmatch(motif, nu):
                return [dict(quoi="touches", touches=touches, dit=dit)]
        for motif, bouton, dit in CONNUS:
            if re.fullmatch(motif, nu):
                return [dict(quoi="cliquer", rang=0, genre="", nom=dit, motif=bouton)]
        if PAS_ICI.search(nu):
            return None
        if m := COCHE.fullmatch(nu):
            return [dict(quoi="cliquer", rang=0, genre="case", nom=NOMME.fullmatch(n)["nom"], tout=m["quoi"], coche=not m["non"]) for n in _morceaux(re.sub(r"^(?:les )?cases? ", "", m["quoi"]))]
        if m := CLIQUE.fullmatch(nu):
            return [{**_vise(n), "tout": m["quoi"]} for n in _morceaux(m["quoi"])]
        if m := CHOISIS.fullmatch(nu):
            return [{**_vise(m["quoi"]), "tout": m["quoi"]}]
        if m := CHERCHE.fullmatch(nu):
            texte = m["texte"] or m["texte2"]
            return [dict(quoi="chercher", texte=_original(texte, brut))]
    if (m := ECRIS.fullmatch(brut)) and not (m["champ"] and PAS_UN_CHAMP.search(_nue(m["champ"] + " " + m["texte3"]))):
        champ = re.sub(r"^(?:le |la |l['’]|les )?(?:champ |case |zone )?(?:de |du )?", "", m["champ"] or "", flags=re.I)
        return [dict(quoi="ecrire", texte=(m["texte"] or m["texte2"] or m["texte3"]).strip(" «»\""), champ=_nue(champ), valider=bool(m["valide"]))]
    if (m := TAPE.fullmatch(brut)) and not re.search(r"\bsur \w+$|\bdans\b", _nue(m["texte"])) and not PAS_UN_CHAMP.search(_nue(m["texte"])):
        return [dict(quoi="ecrire", texte=m["texte"].strip(" «»\""), champ="", valider=bool(m["valide"]))]
    return None


def _original(nu, brut):
    """Le même passage, avec ses accents et ses majuscules : « pate a crepes » redevient « pâte à crêpes »."""
    mots, voulu = re.findall(r"[^\s,.!?]+", brut), nu.split()
    plats = [_nue(m) for m in mots]
    for k in range(len(mots)):
        pris, j = [], k
        while j < len(mots) and len(" ".join(plats[k:j + 1]).split()) <= len(voulu):
            if " ".join(plats[k:j + 1]).split() == voulu:
                return " ".join(mots[k:j + 1])
            j += 1
    return nu


# --- Trouver ce qu'il nomme, dans les éléments lus par controle._lire

ACTIFS = {"bouton", "lien", "onglet", "case", "champ", "menu", "option", "élément", "liste", "branche", "ligne", "secret"}


def _proche(voulu, nom):
    """De 0 à 1 : ce nom est-il celui qu'il a dit ? « envoyer » vaut « Envoyer le message », « lagont » vaut « Lagon »."""
    nom = _nue(nom)
    if not nom:
        return 0.0
    if nom == voulu:
        return 1.0
    mots, siens = voulu.split(), nom.split()
    if all(m in siens for m in mots):
        return .96 - .22 * min(1.0, (len(siens) - len(mots)) / 12) - .03 * (siens[:len(mots)] != mots)
    if len(voulu) < 3:
        return 0.0
    return .92 * max(difflib.SequenceMatcher(None, oreille.cle(voulu), oreille.cle(" ".join(siens[:k]))).ratio() for k in {len(mots), len(siens)})


def _notes(d, elements):
    """(note, élément), du meilleur au moins bon."""
    genres, noms = GENRES.get(d["genre"], ()), [d["nom"]] + [s.replace("-", " ") for s in SYNONYMES.get(d["nom"], "").split()]
    notes = []
    for e in elements:
        if motif := d.get("motif"):
            note = float(e["type"] in ACTIFS and bool(re.fullmatch(motif, e["nom"].lower().strip())))
        else:
            note = max(_proche(n, e["nom"]) - .02 * bool(k) for k, n in enumerate(noms))
            note -= .3 * (e["type"] not in ACTIFS) + .25 * bool(genres and e["type"] not in genres)
        notes.append((note, e))
    return sorted(notes, key=lambda t: -t[0])


def _en_ordre(d, elements):
    """Ce que compte « le deuxième résultat » : de haut en bas, sans les liens du menu ni les doublons."""
    haut, vus, gardes = min((e["cadre"][1] for e in elements), default=0), set(), []
    for e in sorted(elements, key=lambda e: (e["cadre"][1] // 12, e["cadre"][0])):
        nom = _nue(e["nom"])
        if e["type"] not in GENRES[d["genre"]] or nom in vus or d["genre"] in ("resultat", "video", "article", "titre") and (len(nom) < 14 or e["cadre"][1] < haut + 150):
            continue
        vus.add(nom)
        gardes.append(e)
    return gardes


def choisir(d, elements):
    """(l'élément, ou None ; ceux entre lesquels on hésite)."""
    if d["rang"]:
        liste = _en_ordre(d, elements)
        k = d["rang"] - 1 if d["rang"] > 0 else -1
        return (liste[k], []) if liste and (k < 0 or k < len(liste)) else (None, liste)
    notes = [(n, e) for n, e in _notes(d, elements) if n >= .74]
    if not notes:
        return None, []
    meilleurs = [e for n, e in notes if n > notes[0][0] - .035]
    a_part = []
    for e in meilleurs:  # un bouton et son texte, au même endroit, ne font qu'un
        x, y = (e["cadre"][0] + e["cadre"][2]) // 2, (e["cadre"][1] + e["cadre"][3]) // 2
        if not any(g <= x <= dr and h <= y <= b for g, h, dr, b in (a["cadre"] for a in a_part)):
            a_part.append(e)
    return (notes[0][1], []) if len(a_part) == 1 else (None, a_part)
