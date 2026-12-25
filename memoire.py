"""Mémoire durable de JARVIS : souvenirs, démarches, rendez-vous, rappels et échanges. Tout reste sur ce PC."""
import re
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from Workspace import assistant_local as local

PARTAGE = (Path(__file__).resolve().parent / "VERSION_PARTAGEE").exists()  # version donnée à d'autres : ni Google, ni Microsoft, ni Claude, leurs conditions l'interdisent ou ne le permettent pas clairement
GENRES = ("souvenir", "démarche", "rendez-vous", "rappel", "réveil", "tâche")
BANALS = set("the avec pour dans mais plus tout tous toute cette ces cet sur sans sous leur mon ton son mes tes ses les des une que qui quoi est sont suis fait faire dois doit avoir etre bien avant apres deja encore ai as il elle nous vous pas ne".split())
CE_QUI_PART = ("Ce qui part : ce que tu me dis, le son chez Google, mes phrases chez Microsoft et le texte chez Claude, y compris dans les huit secondes après ma réponse. "
               "Avec l'heure, l'application ouverte, nos derniers échanges, tes démarches, tes rendez-vous et ce que je retiens de toi. "
               "Ce qui reste ici : ton écran, tes fichiers, les messages que je lis pour toi et ce que tu dis sans m'appeler. Pour tout garder ici, dis « mode privé ».")
CE_QUI_PART_SANS_CLAUDE = ("Ce qui part : le son de ce que tu me dis, chez Google, et les phrases que je prononce, chez Microsoft. "
                           "Je réfléchis sur ce PC, sauf pendant un jeu si tu as branché le secours en ligne : ma mémoire, tes fichiers et ton écran y restent. Si tu refuses, tout reste ici, et je t'entends un peu moins bien.")
CE_QUI_PART_NEMOTRON = ("Ce qui part : le son chez Google, mes phrases chez Microsoft, et chez NVIDIA ce que tu me demandes, avec ton prénom et nos trois derniers échanges en ligne. "
                        "Ma mémoire, ton agenda, tes mails et ton écran restent ici. Pour tout garder ici, dis « mode privé ».")
SUR_CE_PC = ", sur ce PC"  # suffixe d'un échange qui ne doit jamais partir chez Claude
MONTRER = "JARVIS-Untel-montrer"  # signal « montre ta fenêtre », envoyé par lanceur.pyw
TEMOIN = "JARVIS-Untel"  # objet Windows qui existe tant que JARVIS tourne
SECRET = re.compile(r"mot de passe|cryptogramme|\biban\b|\bcode\b.{0,40}\d{4}|(?:\d[ .-]?){13,}", re.I)


def executer(requete, *valeurs):
    with closing(local.ouvrir()) as db, db:
        return db.execute(requete, valeurs).fetchall()


def perso():
    """Les cerveaux personnels d'Untel (NVIDIA) : dans sa version, et dans une version partagée seulement s'il y a mis ce réglage lui-même."""
    return not PARTAGE or reglage("perso") == "oui"


def ce_qui_part(avec_claude=None):
    if avec_claude is None and perso() and reglage("nemotron") == "oui":
        dit = CE_QUI_PART_NEMOTRON
    else:
        dit = CE_QUI_PART if (reglage("claude") == "oui" if avec_claude is None else avec_claude) else CE_QUI_PART_SANS_CLAUDE
    return dit if PARTAGE else dit + " Une exception : quand tu me demandes du code, ta demande et ce que le code affiche partent chez NVIDIA, donc parfois le contenu d'un fichier."


def quand(echeance, maintenant):
    """« 2026-12-24T09:00 » devient « demain à 9 h »."""
    moment = datetime.fromisoformat(echeance)
    ecart = (moment.date() - maintenant.date()).days
    jour = {0: "aujourd'hui", 1: "demain"}.get(ecart)
    if not jour:
        jour = local.date_locale(moment).replace(" 1 ", " 1er ")
        jour = jour if abs(ecart) > 300 else jour.rsplit(" ", 1)[0]
    if len(echeance) > 10:
        jour += f" à {moment.hour} h" + (f" {moment.minute:02}" if moment.minute else "")
    return f"en retard depuis {jour}" if ecart < 0 else jour


def deja_pris(texte, moment, maintenant):
    """Le rendez-vous qui tombe à moins d'une heure de celui-ci, ou None."""
    return next((t for _, _, t, e in rendez_vous(maintenant) if len(e) > 10 and t.lower() != str(texte).lower() and abs((datetime.fromisoformat(e) - moment).total_seconds()) < 3600), None)


def enregistrer(genre, texte, date=None, maintenant=None):
    """Enregistre et renvoie la phrase à dire. Les valeurs viennent d'un modèle : tout est vérifié ici."""
    maintenant = maintenant or datetime.now()
    texte = " ".join(str(texte or "").split()).rstrip(" .")
    if genre not in GENRES or not 0 < len(texte) <= 500:
        return "Je n'ai pas pu enregistrer ça."
    if SECRET.search(texte):
        return "Je ne garde ni code, ni mot de passe, ni numéro de carte ou de compte."
    echeance = None
    if genre in ("démarche", "rendez-vous", "rappel", "réveil"):
        try:
            moment = datetime.fromisoformat(date).replace(tzinfo=None) if date else None
        except (TypeError, ValueError):
            return f"Je n'ai pas compris la date pour : {texte}."
        if moment and moment < maintenant - timedelta(days=180):  # un modèle oublie souvent que janvier est l'an prochain
            moment += timedelta(days=366 if (moment + timedelta(days=366)).day == moment.day else 365)
        if genre == "rappel" and moment and len(date) <= 10:  # un jour sans heure : dix heures, et la phrase le dit
            date, moment = f"{date}T10:00", moment.replace(hour=10)
        if genre != "démarche" and (not moment or len(date) <= 10 or moment < maintenant):
            return f"Il me faut une date et une heure à venir pour : {texte}."
        if moment:
            echeance = moment.isoformat(timespec="seconds" if moment.second else "minutes") if len(date) > 10 else moment.date().isoformat()
    if genre == "réveil":
        executer("DELETE FROM carnet WHERE genre='réveil' AND fini=0 AND echeance=?", echeance)
        executer("INSERT INTO carnet(genre,texte,echeance) VALUES (?,?,?)", genre, texte, echeance)
        return f"Je te réveille {quand(echeance, maintenant)}. Laisse le PC allumé, je l'empêche de s'endormir."
    pris = deja_pris(texte, moment, maintenant) if genre == "rendez-vous" else None
    gene = f" Attention, tu as déjà {pris} à ce moment-là." if pris else ""
    connu = executer("SELECT id FROM carnet WHERE genre=? AND lower(texte)=lower(?) AND fini=0", genre, texte)
    if connu:
        executer("UPDATE carnet SET echeance=? WHERE id=?", echeance, connu[0][0])
    else:
        executer("INSERT INTO carnet(genre,texte,echeance) VALUES (?,?,?)", genre, texte, echeance)
    debut = "Je retiens" if genre == "souvenir" else "C'est noté"
    return f"{debut} : {texte}{', ' + quand(echeance, maintenant) if echeance else ''}.{gene}"


def actifs(*genres):
    """(numéro, genre, texte, échéance), les échéances les plus proches d'abord."""
    return executer(f"SELECT id,genre,texte,echeance FROM carnet WHERE fini=0 AND genre IN ({','.join('?' * len(genres))}) "
                     "ORDER BY echeance IS NULL, echeance, id", *genres)


def remplacer(genre, lignes):
    """Remplace d'un coup tout un genre venu d'ailleurs, comme Google Agenda."""
    with closing(local.ouvrir()) as db, db:
        db.execute("DELETE FROM carnet WHERE genre=?", (genre,))
        db.executemany("INSERT INTO carnet(genre,texte,echeance) VALUES (?,?,?)", [(genre, texte, date) for date, texte in lignes])


def rendez_vous(maintenant):
    """Les rendez-vous à venir, notés ici ou lus dans Google Agenda. Une journée entière compte jusqu'au soir."""
    return [l for l in actifs("rendez-vous", "google") if l[3] >= maintenant.isoformat()[:len(l[3])]]


def lire(numero):
    ligne = executer("SELECT texte FROM carnet WHERE id=?", numero)
    return ligne[0][0] if ligne else None


def terminer(numero, maintenant=None):
    ligne = executer("SELECT texte FROM carnet WHERE id=? AND fini=0", numero)
    if not ligne:
        return "Je n'ai aucun élément actif avec ce numéro."
    executer("UPDATE carnet SET fini=1, fini_le=? WHERE id=?", (maintenant or datetime.now()).date().isoformat(), numero)
    return f"Terminé : {ligne[0][0]}."


def finis_le(jour):
    """Ce qu'Untel a réglé ce jour-là, rappels non compris."""
    return [ligne[0] for ligne in executer("SELECT texte FROM carnet WHERE fini_le=? AND genre IN ('démarche','tâche')", jour.isoformat())]


def _mots(texte):
    """Les débuts des mots qui comptent : « assurance » et « assurances » se valent."""
    return {mot[:5] for mot in re.findall(r"[a-z0-9]{3,}", local.normaliser(texte).replace("œ", "oe").replace("æ", "ae")) if mot not in BANALS}


def meme_sujet(un, autre):
    return bool(_mots(un) & _mots(autre))


def designer(phrase, *genres, numero=None):
    """La ligne dont parle cette phrase. Un numéro donné par un modèle ne vaut que si un mot au moins concorde. None si rien ne correspond."""
    mots, lignes = _mots(phrase), actifs(*genres)
    communs = {l[0]: len(mots & _mots(l[2])) for l in lignes}
    if numero in communs and communs[numero]:
        return next(l for l in lignes if l[0] == numero)
    meilleur = max(lignes, key=lambda l: communs[l[0]], default=None)
    return meilleur if meilleur and communs[meilleur[0]] else None


def tout_effacer():
    """Repart de zéro. Les noms et les choix de confidentialité restent."""
    with closing(local.ouvrir()) as db, db:
        for table in ("carnet", "echanges", "ordres", "presence"):
            db.execute(f"DELETE FROM {table}")
        db.execute("DELETE FROM reglages WHERE cle NOT IN ('nom_utilisateur','nom_assistant','prive','claude','micro','maj_refusee','perso','colibri')")
    with closing(local.ouvrir()) as db:
        db.execute("VACUUM")  # sans cela, les phrases effacées restent lisibles dans le fichier


def effacer(numero):
    executer("DELETE FROM carnet WHERE id=?", numero)


def noter_echange(qui, texte, moment=None):
    moment = moment or datetime.now()
    executer("INSERT INTO echanges(moment,qui,texte) VALUES (?,?,?)", moment.isoformat(timespec="seconds"), qui, texte)
    executer("DELETE FROM echanges WHERE moment<?", (moment - timedelta(days=30)).isoformat())


def derniers_echanges(maintenant, nombre=8, heures=12, tout=False):
    """Les échanges récents. Ceux qui doivent rester sur ce PC sont masqués, sauf pour le modèle local (tout=True)."""
    lignes = executer("SELECT qui,texte FROM echanges WHERE moment>=? ORDER BY id DESC LIMIT ?",
                       (maintenant - timedelta(hours=heures)).isoformat(), nombre)
    return [(qui.removesuffix(SUR_CE_PC), "[gardé sur le PC]" if qui.endswith(SUR_CE_PC) and not tout else texte) for qui, texte in lignes[::-1]]


def echanges_sur_place(maintenant, nombre=8):
    """Ce que le modèle de ce PC a le droit de relire : tout, car rien n'en sort. Un long mail lu est coupé pour garder de la place."""
    return [(qui, texte[:300]) for qui, texte in derniers_echanges(maintenant, nombre, tout=True)]


def echanges_depuis(numero, nombre=40):
    """Les échanges plus récents que ce numéro, pour l'affichage sur le téléphone."""
    lignes = executer("SELECT id,moment,qui,texte FROM echanges WHERE id>? ORDER BY id DESC LIMIT ?", numero, nombre)
    return [dict(id=i, moment=moment, qui=qui.removesuffix(SUR_CE_PC), texte=texte) for i, moment, qui, texte in lignes[::-1]]


def deposer(texte, genre="ordre", maintenant=None):
    """Un ordre venu du téléphone attend ici que JARVIS le prenne."""
    executer("INSERT INTO ordres(moment,genre,texte) VALUES (?,?,?)", (maintenant or datetime.now()).isoformat(), genre, texte)


def relever(maintenant=None):
    """Prend les ordres déposés depuis moins d'une minute. Les plus vieux sont jetés : JARVIS était éteint."""
    limite = ((maintenant or datetime.now()) - timedelta(minutes=1)).isoformat()
    lignes = executer("DELETE FROM ordres RETURNING moment,genre,texte")
    return [ligne[1:] for ligne in lignes if ligne[0] >= limite]


def reglage(cle):
    ligne = executer("SELECT valeur FROM reglages WHERE cle=?", cle)
    return ligne[0][0] if ligne else None


def regler(cle, valeur):
    executer("INSERT OR REPLACE INTO reglages(cle,valeur) VALUES (?,?)", cle, valeur)


def moment(maintenant):
    return f"{local.date_locale(maintenant)}, {maintenant:%H h %M}"


def contexte(maintenant):
    """Ce que JARVIS sait du moment et d'Untel, prêt pour jugement.situation."""
    def decrire(ligne, avec_genre):
        numero, genre, texte, echeance = ligne
        return ", ".join(filter(None, [f"n° {numero}", genre if avec_genre else "", echeance and quand(echeance, maintenant)])) + f" : {texte}"
    return {"moment": moment(maintenant),
            "agenda": [decrire(l, False) for l in rendez_vous(maintenant)[:10]],
            "demarches": [decrire(l, True) for l in actifs("démarche", "rappel", "réveil", "tâche")[:25]],
            # shortcut: les 60 derniers souvenirs, passer à une recherche par sens au-delà
            "souvenirs": [decrire(l, False) for l in actifs("souvenir")[-60:]],
            "echanges": derniers_echanges(maintenant)}


def commander(ordre, maintenant=None):
    """Les ordres exacts sur la mémoire et les modes, compris même sans Internet."""
    maintenant = maintenant or datetime.now()
    texte = re.sub(r"^jarvis\W+", "", ordre.strip(), flags=re.I)
    cmd = " ".join(local.normaliser(texte).replace("-", " ").strip(" .!?").split())
    fait = re.fullmatch(r"(?:souviens[- ]toi|retiens|rappelle[- ]toi)\s*(?:bien )?(?:que |qu['’]|de |d['’]|[:,])\s*(.+)", texte, re.I | re.S)
    if fait:
        return enregistrer("souvenir", fait[1], None, maintenant)
    if cmd in ("que sais tu de moi", "que sais tu sur moi", "qu'est ce que tu sais de moi", "qu'est ce que tu sais sur moi", "ta memoire"):
        connus = contexte(maintenant)["souvenirs"]
        return ("Je retiens une chose. " if len(connus) == 1 else f"Je retiens {len(connus)} choses. ") + ". ".join(connus) if connus else "Je ne retiens encore rien sur toi."
    if cmd in ("mes demarches", "mes echeances", "mes rendez vous", "mon agenda", "mon planning"):
        connu = contexte(maintenant)
        lignes = connu["agenda"] + connu["demarches"]
        return ". ".join(lignes) if lignes else "Je n'ai aucun rendez-vous ni aucune démarche en note."
    if cmd in ("mes rappels", "mes reveils", "mes alarmes", "mes minuteurs", "quels sont mes rappels", "qu'est ce que tu dois me rappeler"):
        prevus = [f"{l[2]}, {quand(l[3], maintenant)}" for l in actifs("rappel", "réveil")]
        return ". ".join(prevus) + "." if prevus else "Aucun rappel ni réveil prévu."
    fini = re.fullmatch(r"(?:termine|valide) (?:la |le )?(?:demarche|rappel|rendez vous) (?:numero )?(\d+)", cmd)
    if fini:
        return terminer(fini[1])
    modes = {"mode calme": ("humour", "non", "Mode calme. Je range l'humour."), "mode normal": ("humour", "oui", "Mode normal. L'humour revient, tu l'auras voulu."),
             "mode prive": ("prive", "oui", "Mode privé. Plus rien ne part sur Internet : images, vidéos et recherches s'arrêtent aussi." if PARTAGE else "Mode privé. Ni Claude, ni Google, ni voix en ligne : tout reste sur ce PC, et je comprends moins bien."),
             "mode connecte": ("prive", "non", "Mode connecté. " + ("Je peux chercher sur Internet. Ta voix reste sur ce PC. Tes phrases aussi, sauf pendant un jeu si tu as branché le secours en ligne." if PARTAGE else ce_qui_part()))}
    if cmd in modes:
        cle, valeur, phrase = modes[cmd]
        regler(cle, valeur)
        return phrase
    return None
