"""Les ordres de tous les jours, reconnus dans le code. Un petit modèle annonce parfois une action sans la lancer ; ici, comprendre et faire vont ensemble.
Rend un avis de la même forme que le jugement, ou None quand la phrase demande de la réflexion."""
import re
import time
import unicodedata

import cerveau
import dates
import machine
import video
from Workspace.assistant_local import normaliser

POLI = re.compile(r"(?:(?:est[ -]ce que )?(?:tu peux|peux[ -]tu|tu pourrais|pourrais[ -]tu|tu veux bien|je veux que tu|je voudrais que tu|j'aimerais que tu|il faut que tu|pouvez[ -]vous|pourriez[ -]vous|voulez[ -]vous|veuillez)|s'il (?:te|vous) plait|vas[ -]y|allez|ok|bon|alors|euh|dis donc),? (?=\w)")
FIN = re.compile(r",? (?:s'il (?:te|vous) plait|stp|merci|pour moi|maintenant|tout de suite)$")
PC = r"(?:l'ordinateur|l'ordi|le pc|mon pc|mon ordinateur|mon ordi|cet ordinateur|la machine|windows)"
RAPPEL = re.compile(r"(?:me )?rappell?er?(?:[ -](?:le[ -])?moi)?\b(?! toi)")
REVEIL = re.compile(r"(?:me )?reveill(?:e|er)(?:[ -]moi)?\b|(?:mets|mettre|programme|programmer|regle|regler|cree|creer|ajoute)(?:[ -]moi)? (?:un |une |le |l'|mon )?(?:reveil|alarme)\b")
RDV = re.compile(r"(?:j'ai|on a|note|ajoute|mets|prends note d'|note que j'ai)(?: un| mon| le)? ?(?:rendez[ -]vous|rdv)\b")
NOM = r"(?!(?:moi|toi|lui|elle|eux|nous|vous|quel|quelle|que|qui)\b)[a-z][\w.-]*(?: (?!que\b|qu'|pour\b|sur\b|de\b|je\b|j')[a-z0-9][\w.-]*)?"
MESSAGES = [re.compile(motif) for motif in (
    rf"(?:ecris|ecrire|envoie|envoyer)(?: (?:un|le|ce))?(?: (?:petit )?(?:message|mot|msg))?(?: (?:sur|par) discord)? a (?P<qui>{NOM})(?: (?:sur|par) discord)?(?: pour (?:lui )?dire)?(?: ?[:,] ?| (?=que |qu'))(?P<quoi>.+)",
    rf"(?:dis|dire|reponds|repondre) a (?P<qui>{NOM})(?: (?:sur|par) discord)?(?: ?[:,] ?| (?=que |qu'))(?P<quoi>.+)", rf"(?:previens|prevenir) (?P<qui>{NOM}) (?P<quoi>(?:que |qu').+)")]
MESSAGE_VIDE = re.compile(rf"(?:ecris|ecrire|envoie|envoyer)(?: (?:un|le))?(?: (?:petit )?(?:message|mot))?(?: (?:sur|par) discord)? a (?P<qui>{NOM})(?: (?:sur|par) discord)?")
OUVRIR = re.compile(r"(?:ouvre|ouvrir|lance|lancer|demarre|demarrer|va sur|aller sur|affiche)(?:[ -]moi)? (?:(?:le site|la page)(?: officiel| officielle)?(?: des?| du| d'| de l[a'])? ?|l'application |l'appli |le logiciel |le jeu |le |la |les |l'|mon |ma |mes )?(?P<quoi>.{2,60})")
CHERCHER = re.compile(r"(?:(?:fais|faire|lance|lancer) une recherche|cherche|chercher|recherche|rechercher|trouve|trouver)(?:[ -]moi)?(?: sur (?P<ou1>internet|le web|le net|" + "|".join(machine.MOTEURS) + r"))? (?:sur )?(?P<quoi>.+?)(?: sur (?P<ou2>internet|le web|le net|"
                      + "|".join(machine.MOTEURS) + r"))?")
ECRAN = re.compile(r"(?:regarde|regarder|lis|lire|analyse|decris|observe)\b.*\b(?:ecran|cette fenetre)\b.*|(?:qu'est[ -]ce (?:que tu vois|qu'il y a|qui est ecrit)|tu vois quoi|que vois[ -]tu|c'est quoi).*\b(?:a|sur|de) (?:mon |l'|cet )ecran\b.*|(?:c'est quoi|explique[ -]moi|que veut dire) cette erreur.*"
                   r"|(?:(?:decris|dis|raconte)(?:[ -]moi)? (?:un peu )?ce que tu vois|qu'est[ -]ce que tu vois|tu vois quoi|que vois[ -]tu)(?: (?:la|ici|maintenant))?|(?:est[ -]ce que )?(?:tu (?:vois|peux voir|arrives a voir)|vois[ -]tu|peux[ -]tu voir) (?:mon |l'|cet )ecran\b.*")
NOUVELLES = re.compile(r"(?:donne[ -]moi |dis[ -]moi |lis[ -]moi |quelles sont |raconte[ -]moi |je veux )?(?:les |l'|des )?(?:dernieres )?(?:nouvelles|actualites?|actus?|infos)(?: du jour| du moment| de la journee| d'aujourd'hui)?(?: (?:sur |de la |du |de |des |en |dans |a propos de )(?P<theme>.+))?")
MONTRER = [(forme, re.compile(motif)) for forme, motif in (
    ("images", r"(?:a quoi ressemble(?:nt)?|(?:montre|montrer)(?:[ -]moi)? (?:des images|une image|des photos|une photo|l'image|la photo) (?:de |d'|du |des )?)\s*(?P<quoi>.+)"),
    ("video", r"(?:montre|montrer|mets|mettre|lance|trouve|cherche)(?:[ -]moi)? (?:une |la |des )?videos? (?:de |d'|du |des |sur |pour |qui (?:explique|montre) )?(?P<quoi>.+)"),
    ("etapes", r"(?:guide[ -]moi|(?:explique|montre|dis)[ -]moi comment|apprends[ -]moi a|aide[ -]moi a(?! (?:ecrire|rediger))|quelles sont les etapes|comment (?:est[ -]ce qu'?e? ?)?(?:faire|on fait|je fais|on peut|je peux|je dois)) (?P<quoi>.+)"),
    ("comparatif", r"(?:compare|comparer)(?:[ -]moi)? (?P<quoi>.+ (?:et|avec|ou|a) .+)|(?:quelle est la difference entre|vaut[ -]il mieux|c'est quoi le mieux entre|je prends quoi entre) .+ (?:et|ou) .+"),
    ("texte", r"(?:ecris|ecrire|redige|rediger|prepare|preparer|fais|faire|aide[ -]moi a (?:ecrire|rediger))(?:[ -]moi)? (?:un |une |le |la |mon |ma )?(?:petit |petite |court |courte )?(?:modele de |brouillon de |exemple de )?"
              r"(?:lettre|mail|e[ -]?mail|courrier|message|texte|poeme|liste|discours|annonce|cv|sms|mot|histoire|attestation)\b(?! a [a-z]+ (?:que|pour lui dire)).*"))]
ALIMENTATION = [(quoi, re.compile(motif)) for quoi, motif in (
    ("eteindre", rf"(?:eteins|eteindre|arrete|arreter|coupe) {PC}\b.*"), ("redemarrer", rf"redemarrer? {PC}\b.*"), ("veille", rf"(?:mets|mettre) {PC} en veille"),
    ("verrouiller", rf"verrouiller? (?:{PC}|la session|l'ecran|ma session)"), ("annuler", r"annule (?:l'arret|l'extinction|le redemarrage)(?: de l'ordinateur| du pc)?"))]
CAPTURE = re.compile(r"(?:prends|prendre|fais|faire)(?:[ -]moi)? (?:une |la )?(?:capture|photo)(?: d'| de l'| de mon )?ecran|capture (?:l'|mon )?ecran|(?:fais |prends )?(?:un )?screen(?:shot)?")
MUSIQUE = re.compile(r"(?:mets|mettre|lance|lancer|joue|jouer)(?:[ -]moi)? (?:de la |un peu de |la )?musique")
LUMIERE = re.compile(r"(?P<sens>baisse|diminue|reduis|monte|augmente)r? (?:un peu )?la luminosite.*|(?:mets|regle) la luminosite a (?P<n>\d{1,3}).*")
VOLUME = re.compile(r"(?:mets|regle|monte|baisse) le (?:son|volume)(?: du pc| de l'ordinateur)? a (?P<n>\d{1,3})(?: ?%| pour ?cent)?|volume a? ?(?P<n2>\d{1,3})(?: ?%| pour ?cent)?")
TOUT_OUBLIER = re.compile(r"(?:oublie|efface|supprime) (?:tout(?: ce que tu sais)?(?: (?:sur|de) moi)?|ta memoire|toute ta memoire|toutes mes (?:donnees|informations))|repars de zero|remets[ -]toi a zero")
OUBLIER = re.compile(r"(?:oublie|efface|supprime)(?: tout)?(?: ce que (?:tu sais|je t'ai dit|tu as retenu)(?: (?:sur|de|a propos de|concernant))?| le souvenir (?:sur|de)| que| de) (?P<quoi>.{3,80})|oublie qu'(?P<quoi2>.{3,80})")
FINI = re.compile(r"(?:c'est (?:bon|fait|regle|fini|termine|ok) pour|j'ai (?:bien )?(?:fini|termine|regle|fait|envoye|paye|renvoye|appele|poste|rendu|achete|recupere|rempli|sorti)|(?:termine|valide|coche|raye)) .+")
VERIFIER = re.compile(r"^(?:verifie|quel|combien|est[ -]ce que|puis[ -]je|peut[ -]on|ai[ -]je droit|a partir de quand|jusqu'a quand|j'ai (?:combien|droit)|comment (?!vas|ca|tu))|\b(?:combien de (?:temps|jours|mois)|quel(?:le)?s? (?:delai|preavis|age|montant))")
INSULTE = re.compile(r"\b(?:ordure|connard|connasse|salope?|salaud|pute|encule|batard|creve|deteste|hais|merde|va te faire)\b")
ANNULER = re.compile(r"(?:annule|supprime|enleve|oublie|arrete)(?: (?:le|mon|la|mes|les|tous mes))?(?: (?P<dernier>dernier))? (?P<genre>rappels?|reveils?|alarmes?|minuteurs?)(?: (?:de |d'|pour )?(?P<quoi>.+))?")
CONCENTRATION = re.compile(r"(?:active le |lance le |passe en )?mode concentration|pomodoro|(?:lance|fais) un pomodoro")
_attente = None  # (jusqu'à quand, action à compléter, ce qui manque) : la question que l'assistant vient de poser


def question_posee():
    """Vrai s'il attend la réponse à « Quand ? » ou « Qu'est-ce que je lui écris ? »."""
    return bool(_attente) and time.monotonic() < _attente[0]


def _avis(*actions, reponse=None):
    return {"comprehension": "", "gravite": 0, "reponse": reponse or "", "actions": list(actions)}


def _demander(question, action, manque):
    global _attente
    _attente = time.monotonic() + 90, action, manque
    return _avis(reponse=question)


def _sujet(texte):
    """« d'appeler la CAF » devient « Appeler la CAF », « que je dois payer » devient « Payer »."""
    texte = re.sub(r"^(?:(?:de|à|pour|que|:|,|il faut|il faudra)\s+|d['’]|qu['’])+", "", texte.strip(" ,.:"), flags=re.I)
    texte = re.sub(r"^(?:je dois|il faut que je|faut que je)\s+", "", texte, flags=re.I)
    texte = re.sub(r"^j['’]ai\b", "tu as", texte, flags=re.I)
    return texte[:1].upper() + texte[1:]


def _parole(texte):
    """« que j'arrive » devient « J'arrive » : ce que l'autre doit lire."""
    texte = re.sub(r"^(?:que\s+|qu['’])", "", texte.strip(" «»\"")).strip()
    return texte[:1].upper() + texte[1:]


def _completer(texte, cmd, maintenant):
    """La réponse à « Quand ? » ou « Qu'est-ce que je lui écris ? »."""
    global _attente
    if not _attente or time.monotonic() > _attente[0]:
        _attente = None
        return None
    (_, action, manque), _attente = _attente, None
    if re.fullmatch(r"(?:non|annule|laisse(?: tomber)?|rien|oublie|stop)(?: merci)?", cmd):
        return _avis(reponse="D'accord, on laisse.")
    if manque == "texte":
        return _avis({**action, "texte": _parole(texte)})
    if manque == "contenu":
        return _avis({**action, "texte": f"{action['texte']} : {texte}"})
    trouve = dates.lire(cmd, maintenant) or re.fullmatch(r"\d{1,2}", cmd) and dates.lire(f"a {cmd} h", maintenant)
    return _avis({**action, "date": _iso(trouve[0])}) if trouve and trouve[1] and len(cmd.split()) <= 9 else None


def _iso(moment):
    return moment.isoformat(timespec="seconds" if moment.second else "minutes")


def _dater(texte, cmd, debut, maintenant, action, question):
    """Range la date dans l'action et garde le reste comme sujet. Sans heure, on la demande."""
    trouve = dates.lire(cmd[debut:], maintenant)
    if "texte" not in action:
        reste = dates.sans(texte[debut:], trouve[2]) if trouve else texte[debut:]
        action["texte"] = _sujet(reste) or "C'est l'heure"
    if not trouve or not trouve[1]:
        return _demander(question, action, "date")
    return _avis({**action, "date": _iso(trouve[0])})


def comprendre(ordre, maintenant, seul=True):
    """`seul` : aucun cerveau en ligne. On reconnaît alors aussi les demandes que le petit modèle comprend mal."""
    texte = " ".join(unicodedata.normalize("NFC", str(ordre)).replace("’", "'").split()).strip(" .!?…")
    cmd = normaliser(texte)
    if len(cmd) != len(texte) or not cmd:  # les passages reconnus dans l'un doivent valoir dans l'autre
        texte = cmd
    if suite := _completer(texte, cmd, maintenant):
        return suite
    while m := POLI.match(cmd):
        texte, cmd = texte[m.end():], cmd[m.end():]
    while m := FIN.search(cmd):
        texte, cmd = texte[:m.start()], cmd[:m.start()]
    if not cmd or len(cmd) > 400:
        return None

    if m := REVEIL.match(cmd):
        return _dater(texte, cmd, m.end(), maintenant, {"type": "reveil", "texte": "Réveil"}, "À quelle heure ?")
    if (m := RAPPEL.match(cmd)) and re.match(r"rappell?e[ -](?:le[ -])?moi|me rappeler", cmd):
        if not re.match(r"[ -]*(?:ce que|ce qu'|qui|quand|comment|pourquoi|ou\b)", cmd[m.end():]) and (cmd[m.end():].strip()):
            return _dater(texte, cmd, m.end(), maintenant, {"type": "rappel"}, "Quand veux-tu que je te le rappelle ?")
        return None
    for quoi, motif in ALIMENTATION:
        if motif.fullmatch(cmd):
            quand = dates.lire(cmd, maintenant)
            return _avis({"type": "pc", "texte": quoi, "delai": max(0, int((quand[0] - maintenant).total_seconds())) if quand and quand[1] else 0})
    if quoi := video.comprendre(cmd):
        return _avis({"type": "filmer", "texte": quoi})
    if CAPTURE.fullmatch(cmd):
        return _avis({"type": "capture", "texte": ""})
    if m := VOLUME.fullmatch(cmd):
        return _avis({"type": "volume", "texte": m["n"] or m["n2"]})
    if m := LUMIERE.fullmatch(cmd):
        return _avis({"type": "luminosite", "texte": m["n"] or ("plus" if m["sens"] in ("monte", "augmente") else "moins")})
    if MUSIQUE.fullmatch(cmd):
        return _avis({"type": "musique", "texte": ""})
    if TOUT_OUBLIER.fullmatch(cmd):
        return _avis({"type": "tout_effacer", "texte": ""})
    if CONCENTRATION.fullmatch(cmd):
        return _avis({"type": "concentration", "texte": ""})
    if m := ANNULER.fullmatch(cmd):
        return _avis({"type": "annuler_rappel", "texte": m["quoi"] or "", "genre": m["genre"].rstrip("s")})
    if (m := OUVRIR.fullmatch(cmd)) and machine.adresse(m["quoi"]) and not (seul and machine.installe(texte[m.start("quoi"):])):
        return _avis({"type": "web", "texte": m["quoi"], "site": ""})
    if (m := CHERCHER.fullmatch(cmd)) and (m["ou1"] or m["ou2"] or seul and re.match(r"(?:re)?cherch|fai|lance", cmd)) and not re.match(r"(?:dans )?mes (?:notes|taches)|(?:mon|ma|mes) (?:telephone|cles)", m["quoi"]):
        return _avis({"type": "web", "texte": texte[m.start("quoi"):m.end("quoi")], "site": m["ou1"] or m["ou2"] or "internet"})
    if not seul:
        return None  # la suite demande du doigté : un cerveau en ligne la comprend mieux

    if m := RDV.match(cmd):
        trouve = dates.lire(cmd[m.end():], maintenant)
        if trouve:
            return _dater(texte, cmd, m.end(), maintenant, {"type": "rendez_vous", "texte": ("Rendez-vous " + dates.sans(texte[m.end():], trouve[2]).strip(" ,:")).strip()}, "À quelle heure ?")
    for motif in MESSAGES:
        if (m := motif.fullmatch(cmd)) and not INSULTE.search(cmd):  # sous la colère, c'est au jugement de proposer d'attendre
            return _avis({"type": "message", "contact": texte[m.start("qui"):m.end("qui")], "texte": _parole(texte[m.start("quoi"):])})
    if m := MESSAGE_VIDE.fullmatch(cmd):
        return _demander("Qu'est-ce que je lui écris ?", {"type": "message", "contact": texte[m.start("qui"):m.end("qui")]}, "texte")
    if ECRAN.fullmatch(cmd):
        return _avis({"type": "regarder", "texte": texte})
    if m := NOUVELLES.fullmatch(cmd):
        return _avis({"type": "nouveautes", "texte": texte[m.start("theme"):] if m["theme"] else ""})
    if m := OUBLIER.fullmatch(cmd):
        return _avis({"type": "oublier", "texte": m["quoi"] or m["quoi2"], "par_le_texte": True})
    if FINI.fullmatch(cmd):
        return _avis({"type": "terminer", "texte": texte, "par_le_texte": True})
    if re.fullmatch(rf"(?:ecris|redige|prepare)(?:[ -]moi)? (?:un |une )?(?:mail|e[ -]?mail|lettre|courrier) (?:a|pour) (?:{NOM}|mon .+|ma .+)", cmd):
        return _demander("Que veux-tu lui dire ?", {"type": "montrer", "forme": "texte", "texte": texte[:1].upper() + texte[1:]}, "contenu")
    for forme, motif in MONTRER:
        if m := motif.fullmatch(cmd):
            quoi = texte[m.start("quoi"):] if "quoi" in motif.groupindex and m["quoi"] else texte
            return _avis({"type": "montrer", "forme": forme, "texte": quoi[:1].upper() + quoi[1:]})
    if VERIFIER.search(cmd) and cerveau.parle_d_un_droit(cmd):
        return _avis({"type": "verifier", "texte": texte})  # le petit modèle inventerait un délai
    if m := OUVRIR.fullmatch(cmd):
        return _avis({"type": "ouvrir", "texte": texte[m.start("quoi"):]})
    return None
