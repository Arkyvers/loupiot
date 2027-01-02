"""Ce que JARVIS dit de lui-même : rappels, rendez-vous, briefing, échéances, bilan et alertes.
Il se tait la nuit, en plein écran, et sur les sujets refusés trois fois de suite. Un rappel demandé par Untel passe toujours."""
import re
from datetime import datetime, timedelta
from statistics import median

import jeux
import memoire
import psutil
import win32api

REFUS_MAX = 3
AUBE = 5 * 60  # la journée d'Untel commence à 5 h : finir à 1 h du matin compte pour la veille
SUJETS = {"briefing": "le briefing du matin", "bilan": "le bilan du soir", "alerte": "les alertes du PC"}


def carte_prise():
    """Vrai si un jeu a besoin de la carte graphique : il lui rend la place et répond en ligne. Pour un film en plein écran, il se tait mais garde son cerveau."""
    return presence()[1] and not jeux.film()


def presence():
    """(Untel est devant le PC, il joue ou une application occupe tout l'écran). Un jeu compte aussi en fenêtré ou réduit : il garde la carte graphique."""
    inactif = (win32api.GetTickCount() - win32api.GetLastInputInfo()) / 1000
    return inactif < 120, jeux.plein_ecran() or bool(jeux.en_cours())


def _minutes(maintenant):
    decale = maintenant - timedelta(minutes=AUBE)
    return decale.date().isoformat(), decale.hour * 60 + decale.minute


def noter_presence(maintenant):
    jour, minute = _minutes(maintenant)
    memoire.executer("INSERT INTO presence VALUES (?,?,?) ON CONFLICT(jour) DO UPDATE SET fin=max(fin,excluded.fin), debut=min(debut,excluded.debut)",
                     jour, minute, minute)


def _habitude(colonne):
    jours = memoire.executer(f"SELECT {colonne} FROM presence ORDER BY jour DESC LIMIT 14")
    return int(median(j[0] for j in jours)) if len(jours) >= 5 else None


def fin_habituelle():
    return _habitude("fin")


def routine():
    """Heures habituelles de début et de fin, ou None avant cinq jours d'observation."""
    debut, fin = _habitude("debut"), fin_habituelle()
    if debut is None:
        return None
    dire = lambda m: f"{(m + AUBE) // 60 % 24} h" + (f" {(m + AUBE) % 60:02}" if (m + AUBE) % 60 else "")
    return dire(debut), dire(fin)


def refuser(genre):
    """Compte un refus. Au troisième de suite, JARVIS arrête et le dit."""
    if genre not in SUJETS:
        return "D'accord."
    refus = int(memoire.reglage(f"refus:{genre}") or 0) + 1
    memoire.regler(f"refus:{genre}", str(refus))
    memoire.regler(f"propose:{genre}", "refusé")
    return "D'accord, plus tard." if refus < REFUS_MAX else f"Compris, j'arrête {SUJETS[genre]}. Dis « reprends {SUJETS[genre]} » si tu changes d'avis."


def proposer(genre):
    """À appeler juste avant de parler : si la fois d'avant n'a pas été refusée, le compte repart de zéro."""
    if memoire.reglage(f"propose:{genre}") == "écouté":
        memoire.regler(f"refus:{genre}", "0")
    memoire.regler(f"propose:{genre}", "écouté")


def reprendre(ordre):
    """« Reprends le briefing » : la phrase à dire, ou None si ce n'est pas cet ordre."""
    genre = next((g for g, nom in SUJETS.items() if ordre in (f"reprends {memoire.local.normaliser(nom)}", f"reprends {memoire.local.normaliser(nom).split(' d')[0]}")), None)
    if not genre:
        return None
    memoire.regler(f"refus:{genre}", "0")
    return f"D'accord, je reprends {SUJETS[genre]}."


def reveil_proche(maintenant):
    """Vrai si un réveil ou un rappel tombe dans les douze heures : le PC ne doit pas s'endormir."""
    limite = (maintenant + timedelta(hours=12)).isoformat()
    return any(l[3] <= limite for l in memoire.actifs("rappel", "réveil"))


def _permis(genre):
    return int(memoire.reglage(f"refus:{genre}") or 0) < REFUS_MAX


def _une_fois(cle, valeur):
    """Vrai la première fois seulement pour cette valeur."""
    if memoire.reglage(cle) == valeur:
        return False
    memoire.regler(cle, valeur)
    return True


def _disques():
    """Les vrais disques de ce PC : ni clé USB, ni lecteur de CD, ni lecteur vide."""
    trouves = {}
    for d in psutil.disk_partitions():
        if "fixed" in d.opts and "cdrom" not in d.opts:
            try:
                trouves[d.device[:2]] = psutil.disk_usage(d.mountpoint)
            except OSError:
                continue  # disque verrouillé ou retiré
    return trouves


def tranquille(ordre, maintenant):
    """« Ne me dérange pas pendant deux heures », « jusqu'à 18 h ». Rend la phrase à dire, ou None. Les rappels demandés passent quand même."""
    cmd = memoire.local.normaliser(ordre).replace("-", " ").strip(" .!?")
    if re.fullmatch(r"(?:c'est bon )?tu peux (?:me deranger|parler|me parler)|fin du silence", cmd):
        memoire.regler("tranquille", "")
        return "D'accord, je reprends."
    m = re.fullmatch(r"(?:ne me derange (?:pas|plus)|laisse moi tranquille)(?: pendant (\w+) (minutes?|heures?)| jusqu'a (\d{1,2}) ?h(?:eures?)?(?: ?(\d\d))?)?", cmd)
    if not m:
        return None
    if m[3]:
        if int(m[3]) > 23 or int(m[4] or 0) > 59:
            return "Je n'ai pas compris l'heure."
        fin = maintenant.replace(hour=int(m[3]), minute=int(m[4] or 0), second=0, microsecond=0)
        fin += timedelta(days=fin <= maintenant)
    else:
        nombre = {"un": 1, "une": 1}.get(m[1]) or memoire.local.nombre(m[1]) if m[1] else 1
        if not nombre:
            return "Je n'ai pas compris la durée."
        fin = maintenant + (timedelta(minutes=nombre) if m[2] and m[2].startswith("minute") else timedelta(hours=nombre))
    memoire.regler("tranquille", fin.isoformat(timespec="minutes"))
    return f"Compris, silence jusqu'à {memoire.quand(fin.isoformat(timespec='minutes'), maintenant).removeprefix('aujourd' + chr(39) + 'hui à ')}. Seuls tes rappels et tes rendez-vous passeront."


def alertes(disques=None, memoire_vive=None):
    disques = disques if disques is not None else _disques()
    memoire_vive = memoire_vive if memoire_vive is not None else psutil.virtual_memory().percent
    trouvees = [("disque", f"Le disque {nom[0]} est presque plein : il reste {d.free // 2**30} gigaoctets.") for nom, d in disques.items() if d.free < 10 * 2**30]
    if memoire_vive >= 95:
        trouvees.append(("mémoire", f"La mémoire du PC est pleine à {memoire_vive:.0f} pour cent."))
    return trouvees


def journee(maintenant):
    """Les faits du jour, sans mise en forme : ils servent aussi quand Claude est absent."""
    jour = maintenant.date().isoformat()
    aujourdhui = [f"{memoire.quand(e, maintenant)}, {t}" for _, _, t, e in memoire.rendez_vous(maintenant) if e[:10] == jour]
    limite = (maintenant + timedelta(days=7)).date().isoformat()
    proches = [f"{t}, {memoire.quand(e, maintenant)}" for _, _, t, e in memoire.actifs("démarche") if e and e[:10] <= limite]
    reste = len(memoire.actifs("démarche", "tâche")) - len(proches)
    return " ".join([f"Bonjour Untel. {memoire.local.date_locale(maintenant).rsplit(' ', 1)[0].capitalize()}.",
                     "Rendez-vous : " + " ; ".join(aujourdhui) + "." if aujourdhui else "Aucun rendez-vous aujourd'hui.",
                     "Échéances proches : " + " ; ".join(proches) + "." if proches else "",
                     f"{reste} autre{'s' * (reste > 1)} chose{'s' * (reste > 1)} à traiter." if reste else ""]).strip()


def soiree(maintenant):
    demain = (maintenant + timedelta(days=1)).date().isoformat()
    finis = memoire.finis_le(maintenant.date())
    prevus = [f"{t}, {memoire.quand(e, maintenant)}" for _, _, t, e in memoire.rendez_vous(maintenant) if e[:10] == demain]
    suite = memoire.actifs("démarche", "tâche")[:1]
    return " ".join(filter(None, [
        f"Bilan du soir. Tu as réglé {len(finis)} chose{'s' * (len(finis) > 1)} aujourd'hui : {' ; '.join(finis)}." if finis else "Bilan du soir.",
        "Demain : " + " ; ".join(prevus) + "." if prevus else "Rien de prévu demain.",
        f"La prochaine chose à régler : {suite[0][2]}." if suite else ""]))


def a_dire(maintenant, present, occupe):
    """Ce qu'il faut dire maintenant : liste de (genre, texte). Chaque chose n'est rendue qu'une fois."""
    paroles, instant = [], maintenant.isoformat(timespec="seconds")
    for numero, genre, texte, echeance in memoire.actifs("rappel", "réveil"):
        if echeance <= instant and genre == "réveil":
            memoire.terminer(numero, maintenant)
            heure = memoire.quand(echeance, maintenant).removeprefix("aujourd'hui ")
            rate = maintenant - datetime.fromisoformat(echeance) > timedelta(minutes=20)
            paroles.append(("rappel", f"Ton réveil prévu {heure} n'a pas sonné : le PC dormait ou j'étais éteint‹e›.") if rate else ("réveil", heure))
        elif echeance <= instant:
            retard = maintenant - datetime.fromisoformat(echeance) > timedelta(minutes=5)
            nouveau = _une_fois(f"annonce:{numero}", "oui")
            if present:
                memoire.terminer(numero, maintenant)
            if present or nouveau:
                heure = memoire.quand(echeance, maintenant).removeprefix("aujourd'hui ")
                paroles.append(("rappel", f"Rappel, prévu {heure} : {texte}." if retard else f"Rappel : {texte}."))
    for _, _, texte, echeance in memoire.rendez_vous(maintenant):
        attente = (datetime.fromisoformat(echeance) - maintenant).total_seconds() / 60
        if len(echeance) > 10 and 0 <= attente <= 60 and _une_fois(f"annonce:{echeance}:{texte}", "oui"):
            paroles.append(("rendez-vous", f"Rendez-vous dans {attente:.0f} minutes : {texte}."))

    if not present or occupe or instant < (memoire.reglage("tranquille") or "") or not 8 <= maintenant.hour < 23:
        return paroles
    jour = maintenant.date().isoformat()
    if maintenant.hour < 18 and _permis("briefing"):
        if _une_fois("briefing", jour):
            paroles.append(("briefing", journee(maintenant)))
    else:
        demain = (maintenant + timedelta(days=1)).date().isoformat()
        urgentes = [f"{t}, {memoire.quand(e, maintenant)}" for _, _, t, e in memoire.actifs("démarche") if e and e[:10] <= demain]
        if urgentes and memoire.reglage("briefing") != jour and _une_fois("échéance", jour):
            paroles.append(("échéance", "Échéance : " + " ; ".join(urgentes) + "."))
    fin = fin_habituelle()
    heure_bilan = max(19 * 60, min((fin if fin is not None else 22 * 60 + 15 - AUBE) + AUBE - 45, 22 * 60 + 30))
    if maintenant.hour * 60 + maintenant.minute >= heure_bilan and _permis("bilan") and _une_fois("bilan", jour):
        paroles.append(("bilan", soiree(maintenant)))
    if _permis("alerte"):
        paroles += [("alerte", texte) for cle, texte in alertes() if _une_fois(f"alerte:{cle}", jour)]
    return paroles
