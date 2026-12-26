"""Chacun parle à sa façon. Les demandes courantes sont ramenées à la phrase que le reste du programme connaît : « tu peux me mettre la télé un peu moins fort ? » devient « baisse le son de la télé ».
Une négation, un récit, une heure ou deux demandes à la fois ne sont jamais devinés : la phrase reste telle quelle, pour le cerveau."""
import re

from Workspace.assistant_local import normaliser

DEBUT = re.compile(r"(?:(?:salut |bonjour |est ce que |s'il (?:te|vous) plait |dis moi |dis |bon |c'est bon |donc |alors |(?:il )?faut |(?:il )?faudrait |j'y vois rien |j'entends rien |on entend rien |j'aime pas cette (?:chanson|musique) |euh |ok |allez |vas y |hey |he )|(?:(?:pouvez vous|vous pouvez|pourriez vous|vous pourriez|voulez vous|vous voulez bien|veuillez|tu (?:peux|veux|pourrais) pas|tu peux|peux tu|tu pourrais|pourrais tu|tu veux bien|tu voudrais bien|je veux que tu|je voudrais que tu|j'aimerais que tu|il faut que tu|il faudrait que tu)(?: me | nous | te | m'| )))+")
FIN = re.compile(r"(?: (?:s'il (?:te|vous) plait|stp|svp|merci|maintenant|tout de suite|vite|pour moi|steuplait|du coup|(?:elle|il|c')(?: est|est) (?:vraiment |beaucoup |bien )?trop \w+))+$")
# Depuis le téléphone, on précise où : « ouvre Discord sur mon PC ». Seulement après un ordre : « installe Blender sur mon PC » garde tous ses mots.
SUR_LE_PC = re.compile(r"^(\W*(?:(?:est[ -]ce que )?(?:tu (?:peux|pourrais)|(?:peux|pourrais)[ -]tu|vas[ -]y|allez),? )?(?:me |m')?(?:me[ts]s?|mettre|ouvr\w+|lanc\w+|d[ée]marr\w+|jou\w+|[ée]cout\w+|pass\w+|coup\w+|mont\w+|baiss\w+|augment\w+|diminu\w+|arr[êe]t\w+|ferm\w+|repren\w+|remet\w*)\b"
                       r"(?!\W*(?:toi|te)\b).*?\S),? (?:sur|depuis) (?:(?:mon|le|ton) |l['’])(?:pc|ordi(?:nateur)?)(?=\W*$|,? s['’]il (?:te|vous) pla[iî]t\W*$)", re.I)
# Ce qui raconte, demande pourquoi, ou parle de plus tard : agir tout de suite serait une erreur.
LAISSER = re.compile(r"\b(?:ne|arrete[rz]? de|du tout|voisine?s?|chez|pas(?! assez)|jamais|pourquoi|comment|combien|quand|si|que|qui|j'ai|il a|elle a|on a|il est|est (?!(?:\w+ )?(?:trop|assez) (?:fort|faible|bas))|etait|s'est|toute seule|acheter|achete|coute|chambre|cuisine|salon|bureau|couloir|entree|garage|bain|demain|hier|ce soir|dans \w+ (?:minutes?|heures?|secondes?)|rappelle|reveille|previens|ecris|envoie|branche|debranche|connecte|cherche|video|et)\b|\bn'|\b(?:a|vers|jusqu'a) \d{1,2} ?h")
TELE = re.compile(r"\b(?:tele|television|tv|teloche|televiseur)\b")
LUMIERE = re.compile(r"\b(?:leds?|lumieres?|lampes?|ampoules?|eclairages?|neons?)\b")
MAL_ENTENDU = re.compile(r"\b(?:l'aide|laides?|laids?|les aides)\b")  # « LED », écrit comme il sonne : seulement après un verbe de lumière
SON = r"\b(?:son|volume)\b"
MUSIQUE = r"\b(?:musiques?|chansons?|morceaux?|titres?|pistes?)\b"
ALLUME = r"\b(?:r?allum\w*|en (?:marche|route)|demarr\w*)\b"
ETEINS = r"\b(?:etei[nt]\w*|eteign\w*|etends?|coup\w*|ferm\w*|arret\w*|stop\w*)\b"
METS = r"\b(?:me[ts]s?|mett\w+|pass\w*|regl\w*|chang\w*|lanc\w*|balanc\w*|fous|fai[ts]|faire|coll\w*|ouvr\w*|affich\w*|voir|regarder)\b"
PLUS = r"\b(?:mont\w*|augment\w*|hauss\w*|plus (?:de |fort|haut)|pas assez|trop (?:bas|faible))"
MOINS = r"\b(?:baiss\w*|diminu\w*|redui\w*|tamis\w*|moins (?:de |fort|haut)|plus (?:bas|doucement)|doucement|trop fort\w*|trop de|tamise\w*)"
REMETS = r"\b(?:reme[ts]\w*|remett\w*|rallum\w*|repren\w*|relanc\w*|reactiv\w*|continu\w*)\b"
NIVEAU = re.compile(r"\b(?:a|sur|volume) (\d{1,3})\b(?! ?(?:h\b|heures?|minutes?|secondes?))")
DIZAINES = {"dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
AU_MAXIMUM, AU_MINIMUM = r"\b(?:a fond|au max(?:imum)?)\b", r"\b(?:au min(?:imum)?)\b"
# Un ordre commence par son verbe, ou par ce dont il parle : « mon fils allume la télé » n'en est pas un.
ORDRE = re.compile(rf"(?:{ALLUME}|{ETEINS}|{METS}|{PLUS}|{MOINS}|{REMETS}|(?:un peu|encore|beaucoup|c'est trop|je (?:veux|voudrais)|on (?:peut|va)|(?:fais|faire|met|pause|enlev\w*|vir\w*|mut\w*|retir\w*|joue[rz]?|saute[rz]?|reviens|ambiance|mode|(?:il )?y a trop de|(?:c'est|elle est|tu parles|parle) (?:\w+ )?(?:trop|pas assez|plus|moins))\b|(?:rouge|vert|bleu|blanc|jaune|orange|violet|rose|turquoise|cyan)\b)|(?:la |ma |le |les |mes |une |l'|cette )?(?:{TELE.pattern}|{LUMIERE.pattern}|{SON}|{MUSIQUE}))")
COULEURS = {rf"{nom}{fin}": nom for nom, fin in (("rouge", "s?"), ("vert", "(?:es?|s)?"), ("bleu", "(?:es?|s)?"), ("blanc", "(?:hes?|s)?"), ("jaune", "s?"), ("orange", "s?"), ("violet", "(?:tes?|s)?"), ("rose", "s?"), ("turquoise", "s?"), ("cyan", ""))}
SUR_LA_TELE = re.compile(r"^(?:me[ts]s?|allume[rz]?|balance[rz]?|mettre|mettes|lancer?|ouvrir|ouvre|affiche[rz]?|passer?|(?:je veux|je voudrais)(?: regarder| voir)?|(?:on va )?(?:regarder|voir))(?: moi| nous)? (.{2,30}?) (?:sur|a) (?:la|ma|cette) (?:tele|tv|television)$")
TELE_SUR = re.compile(r"^(?:me[ts]s?|mettre|passer?|change[rz]?)(?: moi| nous)? (?:la|ma|cette) (?:tele|tv|television) (?:sur|en) (.{2,30})$")
FIXES = [(re.compile(motif), phrase) for motif, phrase in (
    (r"(?:me[ts]s?|mettre|fais) (?:en |sur )?pause", "pause musique"),
    (r"(?:ouvre|ouvrir|lance|lancer|demarre) (?:moi )?spotify et (?:me[ts]s?|lance|joue)(?: moi)? (?:de la |la |une |ma )?(?:musique|chanson)", "mets de la musique"),
    (r"(?:fais |faire |prends |prendre )?(?:moi )?(?:une |un )?(?:capture|screen|screenshot|copie)(?: (?:d'|de l'|de mon |mon |l')?ecran)?|(?:prends|prendre) (?:moi )?(?:l'|mon )ecran en photo|(?:capture|screen)[er]? (?:l'|mon )ecran", "prends une capture d'écran"),
    (r"(?:(?:on est |nous sommes |c'est )?quel(?:le)? (?:jour|date)(?: (?:sommes nous|on est|est on|est ce|est il|nous sommes))?|(?:quelle est|c'est quoi|donne moi) la date(?: du jour)?|on est le combien)(?: aujourd'hui)?", "quel jour sommes-nous"),
    (r"(?:(?:il est|on est|c'est)(?: a)? quelle heure|quelle heure (?:est il|il est)(?: la)?|(?:dis moi |tu sais |tu as |t'as )?(?:pas )?(?:l'heure (?:qu'il est|il est)|l'heure|quelle heure (?:il est|est il))|il est quelle heure la|l'heure qu'il est|(?:t'as|tu as|donne moi|dis moi|c'est quoi) l'heure|(?:me )?(?:dire|donner) l'heure|l'heure)", "quelle heure est-il"),
    (r"(?:(?:(?:te )?mettre|(?:te )?mettes|met[sz]?(?: toi)?|mise) a jour|(?:fais|faire|installe[rz]?|lancer?|cherche[rz]?|verifie[rz]?)(?: moi)? (?:une |la |les |s'il y a une )?mises? a jour|(?:t'as|tu as|il y a|y a) une (?:nouvelle )?mise a jour)", "mets-toi à jour"),
    (r"(?:(?:montre|affiche|ouvre|li[st]|lire|liste|donne|dis)[rz]?(?: moi)? |c'est quoi |quels sont |j'ai quoi comme |j'ai |va (?:dans|sur) )(?:mes |des )?rappels(?: prevus)?", "mes rappels"),
    (r"(?:(?:montre|affiche|ouvre|lis|donne|dis)[rz]?(?: moi)? |c'est quoi |quels sont |j'ai quoi comme |j'ai (?:des |un )?)(?:mes |mon |des )?(?:agenda|planning|rendez vous|rdv)(?: (?:aujourd'hui|prevus?))?|(?:j'ai quoi|qu'est ce que j'ai|on a quoi)(?: de)? prevu(?: aujourd'hui)?|(?:c'est quoi |montre moi )?mon programme(?: du jour| aujourd'hui)?|(?:qu'est ce que j'ai|j'ai quoi)(?: a faire)? aujourd'hui|(?:qu'est ce qu'il y a|il y a quoi) dans mon (?:agenda|planning)", "mon agenda"),
    (r"(?:(?:montre|affiche|ouvre|gere)[rz]?(?: moi)? |va (?:dans|sur) )(?:mes|les) comptes", "mes comptes"),
    (r"(?:c'est quoi |quelles sont |donne moi |lis moi |dis moi )?(?:les )?(?:infos|nouvelles|actus|actualites)(?: du jour)?|(?:il se passe quoi|qu'est ce qu'il se passe|quoi de neuf)(?: dans le monde)?", "les nouvelles"),
    (r"(?:repete[rz]?|redis|redire)(?: moi)?(?: ca)?|(?:j'ai|je n'ai|j'avais) (?:pas|rien) (?:entendu|compris)(?: ce que tu (?:as|viens de) dire?)?|hein|quoi|comment|pardon", "répète"))]


# Son volume à lui, pas celui du PC : « parle plus fort », « je t'entends à peine », « mets ta voix à 150 »
_LUI, _PEU = r"(?:(?:le (?:son|volume) de )?ta voix|ton (?:son|volume))", r"(?:(?:un peu|un poil|beaucoup|encore|toujours|vraiment|bien) )*"
_FIN = r"(?: un peu| encore)?"
PLUS_FORT = re.compile(rf"(?:tu )?parle[rsz]? {_PEU}(?:le )?plus (?:fort|haut){_FIN}|(?:re)?(?:monte|augmente|hausse)[rsz]? {_PEU}{_LUI}{_FIN}|(?:(?:me[ts]s?|mettre) )?{_LUI} {_PEU}plus (?:fort|haut)e?|plus fort {_LUI}"
                       rf"|tu (?:ne )?parles? {_PEU}(?:trop (?:bas|doucement)|pas (?:assez |tres |bien )?fort)|{_LUI} (?:n')?est {_PEU}(?:trop (?:bas(?:se)?|faible)|pas (?:assez |tres )?forte?)"
                       rf"|(?:(?:je|on) (?:ne )?t'entends?|(?:j'|je n'|on |on n')entends?(?= .*ta voix$)) {_PEU}(?:pas|plus|mal|a peine|presque (?:pas|plus))(?: (?:bien|assez|beaucoup|fort|du tout|tres))*(?: ta voix)?")
MOINS_FORT = re.compile(rf"(?:tu )?parle[rsz]? {_PEU}(?:le )?(?:moins (?:fort|haut)|plus (?:bas|doucement)|tout bas|doucement){_FIN}|(?:re)?(?:baisse|diminue|descend|reduis)[rsz]? {_PEU}{_LUI}{_FIN}|(?:(?:me[ts]s?|mettre) )?{_LUI} {_PEU}(?:moins (?:fort|haut)e?|plus bas)"
                        rf"|moins fort {_LUI}|(?:tu )?(?:parles?|cries?|hurles?) {_PEU}trop fort|arrete de (?:crier|hurler)|{_LUI} est {_PEU}trop (?:fort|haut)e?")
SON_NIVEAU = re.compile(rf"(?:(?:(?:re)?(?:me[ts]s?|mettre)|regle[rz]?|monte[rz]?|baisse[rz]?|passe[rz]?) )?{_LUI} (?:(?:a|sur|au|jusqu'a) )?(?:(?P<n>\d{{1,3}})(?: pour ?cent)?|(?P<fond>fond|max(?:imum)?)|(?P<bas>min(?:imum)?)|(?:la )?(?P<normal>normale?)|comme avant)")
EN_REPONSE = (("+", re.compile(rf"{_PEU}plus(?: (?:fort|haut))?{_FIN}")), ("-", re.compile(rf"(?:c'est )?{_PEU}(?:moins(?: fort| haut)?|plus bas|trop(?: fort)?){_FIN}")), ("=", re.compile(r"encore(?: un peu| plus)?|pas assez|non|(?:toujours|encore) pas|pas (?:vraiment|mieux|trop)")))


def nettoyer(ordre):
    """(la phrase sans majuscules ni ponctuation, la même sans ses politesses)"""
    cmd = " ".join(normaliser(str(ordre)).replace("-", " ").replace("%", " ").split()).strip(" .,!?…")
    cmd = " ".join(re.sub(r"[,;:!?.]", " ", cmd).split())
    cmd = re.sub(r"\bre (?=(?:me[ts]s?|mettre|prends?|prendre|lance[rz]?|joue[rz]?)\b)", "re", cmd)  # l'écoute écrit « re met la musique »
    return cmd, FIN.sub("", DEBUT.sub("", cmd, count=1) if DEBUT.match(cmd) else cmd).strip()


def sa_voix(ordre, en_reponse=False):
    """« + » ou « - » si on lui demande de parler plus ou moins fort, un nombre de 20 à 200, « = » pour « encore ». None : on parle d'autre chose. `en_reponse` : il vient de demander si c'est mieux."""
    cmd, nu = nettoyer(ordre)
    for phrase in {cmd, nu}:
        if PLUS_FORT.fullmatch(phrase):
            return "+"
        if MOINS_FORT.fullmatch(phrase):
            return "-"
        if m := SON_NIVEAU.fullmatch(phrase):
            return max(20, min(200, int(m["n"]))) if m["n"] else 200 if m["fond"] else 20 if m["bas"] else 100
    court = re.sub(r"^(?:(?:non|oui|mais|euh|bof|si) )+", "", cmd)
    return next((sens for sens, motif in EN_REPONSE if motif.fullmatch(court)), None) if en_reponse else None


def _tele(cmd, niveau):
    if m := SUR_LA_TELE.match(cmd) or TELE_SUR.match(cmd):
        quoi = re.sub(r"^(?:le |la |l'|les |du |de la )", "", m[1])
        special = {"pause": "mets la télé en pause", "muet": "coupe le son de la télé", "silencieux": "coupe le son de la télé", "sourdine": "coupe le son de la télé", "lecture": "relance la lecture sur la télé", "marche": "allume la télé", "route": "allume la télé"}
        if quoi in special:
            return special[quoi]
        if not quoi.isdigit() and not re.search(rf"{SON}|{PLUS}|{MOINS}|^(?:le|la|ca|son)$", m[1]):
            return f"mets {quoi} sur la télé"
    if niveau and re.search(rf"{METS}|{SON}|{PLUS}|{MOINS}|^(?:la |ma )?(?:tele|tv)", cmd):
        return f"mets le son de la télé à {niveau}"
    if re.search(r"\b(?:enlev\w*|retir\w*|arret\w*|fini\w*) (?:la )?pause\b|\blecture\b", cmd):
        return "relance la lecture sur la télé"
    if "pause" in cmd:
        return "mets la télé en pause"
    if re.search(SON, cmd) and re.search(REMETS, cmd):
        return "remets le son de la télé"
    if re.search(SON, cmd) and re.search(rf"{ETEINS}|\b(?:enlev|vir|mut|retir)\w*", cmd) or re.search(r"\b(?:muet|sourdine|silencieux)\b", cmd):
        return "coupe le son de la télé"
    if re.search(MOINS, cmd):
        return "baisse le son de la télé"
    if re.search(PLUS, cmd):
        return "monte le son de la télé"
    if re.search(r"\b(?:relanc\w*|repren\w*)\b", cmd):
        return "relance la lecture sur la télé"
    if re.search(ETEINS, cmd):
        return "éteins la télé"
    return "allume la télé" if re.search(ALLUME, cmd) or re.fullmatch(r"(?:me[ts]s?|mettre|mettes)(?: moi)? (?:la|ma) (?:tele|tv|television)", cmd) else None


def _lumieres(cmd, niveau):
    couleur = next((nom for motif, nom in COULEURS.items() if re.search(rf"\b{motif}\b", cmd)), None)
    if couleur:
        return f"mets les LED en {couleur}"
    if re.search(r"\b(?:film|cinema|jeux?|gaming)\b", cmd):
        return "mets les LED en mode film"
    # shortcut: « baisse » vaut 30 % et « monte » 100 %, car on ne lit pas le réglage actuel ; à revoir si les marques le donnent
    voulu = niveau or (100 if re.search(AU_MAXIMUM, cmd) else 50 if re.search(r"\ba (?:la )?moitie\b", cmd) else 5 if re.search(AU_MINIMUM, cmd) else 30 if re.search(MOINS, cmd) else 100 if re.search(PLUS, cmd) else None)
    if voulu:
        return f"mets les LED à {voulu}"
    if re.search(ETEINS, cmd):
        return "éteins les LED"
    return "allume les LED" if re.search(ALLUME, cmd) or re.fullmatch(r"(?:re)?(?:me[ts]s?|mettre|mettes)(?: moi)? (?:la|les|de la|un peu de|mes) \w+|fai(?:s|re) (?:de )?la lumiere", cmd) else None


def _son(cmd, niveau):
    if re.search(r"\bmusique|\bchanson", cmd):
        return None
    voulu = niveau or (100 if re.search(AU_MAXIMUM, cmd) else None)
    if voulu and re.search(SON, cmd):
        return f"mets le son à {voulu}"
    parle_du_son = re.search(SON, cmd)
    if parle_du_son and re.search(REMETS, cmd):
        return "remets le son"
    if parle_du_son and (re.search(rf"{ETEINS}|\b(?:enlev|vir|mut)\w*", cmd) or re.search(r"\b(?:muet|sourdine)\b", cmd)):
        return "coupe le son"
    seul = re.fullmatch(r"(?:me[ts]s? |mettre |c'est |parle |tu parles )?(?:un peu |beaucoup |encore |pas )*(?:trop fort|plus fort|moins fort|plus bas|moins haut|trop bas|assez fort|baisse[rz]?|monte[rz]?|augmente[rz]?|diminue[rz]?)(?: un peu| d'un cran| encore)?", cmd)
    if parle_du_son and len(cmd.split()) <= 9 or seul:
        return "baisse le son" if re.search(MOINS, cmd) else "monte le son" if re.search(PLUS, cmd) else None
    return None


def _musique(cmd):
    if re.fullmatch(r"(?:me[ts]s? |mettre |appuie sur |fais )?(?:sur )?(?:play|lecture)(?: (?:sur )?(?:la |de la |ma )?(?:musique|chanson|playlist|spotify|deezer))?|(?:reme[ts]s?|remettre|reprends?|reprendre|relance[rz]?|rejoue[rz]?) (?:la |le |ma |mon )?(?:musique|chanson|son de spotify|spotify|deezer)", cmd):
        return "reprends la musique"
    parle = re.search(MUSIQUE, cmd)
    if parle and re.search(r"\b(?:precedente?s?|d'avant)\b", cmd):
        return "musique précédente"
    if parle and re.search(r"\b(?:suivante?s?|prochaine?|d'apres)\b|^(?:change[rz]?|passe[rz]?|saute[rz]?)\b", cmd) or re.fullmatch(r"(?:me[ts]s? |passe[rz]? (?:a )?)?la suivante", cmd):
        return "musique suivante"
    if parle and re.match(rf"{REMETS}|(?:enleve[rz]?|arrete[rz]?) la pause", cmd):
        return "reprends la musique"
    if parle and (re.match(rf"{ETEINS}|enlev\w*", cmd) or "pause" in cmd):
        return "pause musique"
    if re.fullmatch(r"(?:me[ts]s?|mettre|mettes|lance[rz]?|balance[rz]?|fous|joue[rz]?|je veux (?:ecouter|entendre)|je voudrais ecouter)(?: moi| nous)? (?:de la |un peu de |la |une |ma )?(?:musique|chanson)(?: (?:sur|avec|dans) (?:spotify|deezer))?|(?:me[ts]s?|mettre)(?:(?: moi| nous) du| un peu de) son", cmd):
        return "mets de la musique"
    return None


def reformuler(ordre):
    """La phrase connue du programme, ou celle de l'utilisateur sans y toucher."""
    ordre = SUR_LE_PC.sub(r"\1", str(ordre))
    cmd, nu = nettoyer(ordre)
    if not nu or len(nu.split()) > 12 or sa_voix(ordre):
        return ordre
    if voulue := _musique(nu) if re.match(r"(?:me[ts]s? |mettre |appuie sur |fais )?(?:sur )?(?:play|lecture)\b|re(?:me[ts]|prend|lance|joue)", nu) else None:
        return voulue
    for motif, phrase in FIXES:
        if motif.fullmatch(nu):
            return phrase
    if m := re.fullmatch(r"(?:(?:ouvr|lanc|demarr|affich|allum|balanc)\w*|va sur|me[ts]s?|mettre) (?:moi )?(?:l'application |l'appli |le logiciel )?(spotify|deezer|steam|discord|netflix|youtube|twitch)", nu):
        return f"ouvre {m[1].capitalize() if m[1] != 'youtube' else 'YouTube'}"
    if re.fullmatch(r"(?:etei\w*|arrete[rz]?|coupe[rz]?)(?: moi)? (?:l'ordinateur|l'ordi|le pc|mon pc|mon ordi|mon ordinateur)", nu):
        return "éteins le PC"
    if m := re.fullmatch(rf"(?:j'|je n'|on |on n')entends? (?:rien|pas|mal|plus)(?: bien)?(?: a)?(?: (?:la|ma) (?P<tele>{TELE.pattern}))?", cmd):
        return "monte le son de la télé" if m["tele"] else "monte le son"
    if LAISSER.search(nu) or not ORDRE.match(nu):
        return ordre
    nu = re.sub(r"\b(a|sur|volume) (dix|quinze|vingt|trente|quarante|cinquante|soixante)$", lambda m: f"{m[1]} {DIZAINES[m[2]]}", nu)
    trouve = NIVEAU.search(nu)
    niveau = int(trouve[1]) if trouve and int(trouve[1]) <= 100 else None
    if TELE.search(nu):
        return ordre if LUMIERE.search(nu) else _tele(nu, niveau) or ordre
    if LUMIERE.search(nu) or MAL_ENTENDU.search(nu) and re.match(rf"{ALLUME}|{ETEINS}", nu):
        # sans verbe, seule une phrase très courte est un ordre : « lumière bleue », pas « j'aime la lumière bleue du matin »
        verbe = re.search(rf"{ALLUME}|{ETEINS}|{METS}|{REMETS}|{PLUS}|{MOINS}|^je (?:veux|voudrais)\b|y a trop", nu) and not ("y a trop" in nu and len(nu.split()) > 6)
        return _lumieres(nu, niveau) or ordre if verbe or len(nu.split()) <= 5 and re.match(rf"(?:les |mes |la |une |\w+ (?:pour|sur) les )?{LUMIERE.pattern}", nu) else ordre
    if re.fullmatch(r"(?:(?:me[ts]s?|mettre|lance|fais|passe en)(?: moi)? )?(?:(?:le |en )?mode|(?:une |l')?ambiance)(?: de)? (?:film|cinema)", nu):
        return "mets les LED en mode film"
    return _musique(nu) or _son(nu, niveau) or ordre
