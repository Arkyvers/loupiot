from datetime import datetime
import os, re, glob, time, json, difflib, urllib.request, subprocess, pyautogui, pyperclip
import cerveau, coffre, langue, led, machine, memoire, profil, son, tele, telephone, video
from Workspace.assistant_local import normaliser

ICI = os.path.dirname(os.path.abspath(__file__))
AMIS_FILE = os.path.join(ICI, "amis_discord.txt")
# Une question sans mot d'action ni nom d'ami va droit à la réponse, sans passer par le tri de l'IA.
QUESTION = re.compile(r"(?:jarvis\W+)?(?:pourquoi|comment|combien|quand|qui|que|quoi|quel\w*|où|qu'|c'est|est-ce|explique\w*|"
                      r"raconte|parle|conseille|dis[- ]moi|donne[- ]moi|aide[- ]moi)", re.I)
MOTS_ACTION = re.compile(r"\b(?:discord|messages?|envoi\w*|envoy\w*|dis(?![- ]moi)|dire|r[ée]pon\w*|[ée]cri\w*|ouvr\w*|"
                         r"lanc\w*|d[ée]marr\w*|joue\w*|volume|son|fort|bas|monte|baisse|coupe|muet)\b", re.I)

def demander_ollama(prompt, timeout, **champs):
    return cerveau.demander_ollama("generate", {"model": cerveau.modele_local(), "prompt": prompt, "stream": False, "think": False, **champs}, timeout).get("response", "")

def charger_amis():
    if not os.path.exists(AMIS_FILE):
        return []
    with open(AMIS_FILE, "r", encoding="utf-8", errors="ignore") as f:
        return [ligne.strip() for ligne in f if ligne.strip()]

def lire_ecran_discord(premier_plan):
    from rapidocr_onnxruntime import RapidOCR
    if not premier_plan("discord"):
        return []
    time.sleep(0.7)
    import numpy as np
    result, _ = RapidOCR()(np.array(pyautogui.screenshot()))  # jamais écrite sur le disque
    if not result:
        return []
    return [ligne[1].strip() for ligne in result if len(ligne[1].strip()) >= 2]

def scanner_amis_discord(premier_plan):
    textes_bruts = [t for t in lire_ecran_discord(premier_plan) if len(t) <= 25]
    if not textes_bruts:
        return "Ouvre d'abord Discord sur l'onglet Amis, Untel."

    prompt = (
        "/no_think Voici des textes lus par OCR sur Discord. "
        "Retourne uniquement les pseudonymes d'amis en JSON valide : {\"amis\": [\"...\"]}. "
        f"Liste : {json.dumps(textes_bruts[:120], ensure_ascii=False)}"
    )
    try:
        nouveaux = json.loads(demander_ollama(prompt, 60, format="json",
                                              options={"num_ctx": 4096, "num_predict": 256})).get("amis", [])
    except Exception as e:
        print("Amis Discord :", type(e).__name__)
        return "Je n'ai pas réussi à lire la liste."

    anciens = set(a.lower() for a in charger_amis())
    ajoutes = []
    for pseudo in nouveaux:
        p = str(pseudo).strip()
        if len(p) >= 2 and p.lower() not in anciens:
            anciens.add(p.lower())
            ajoutes.append(p)

    if ajoutes:
        with open(AMIS_FILE, "a", encoding="utf-8") as f:
            for p in ajoutes:
                f.write(p + "\n")
        return f"J'ai ajoute {len(ajoutes)} amis : {', '.join(ajoutes)}."
    return f"Aucun nouveau pseudo. Amis connus : {', '.join(charger_amis())}."

def ouvrir_discord(contact, premier_plan):
    """Met Discord devant et ouvre la conversation. Faux si une autre fenêtre est restée devant : rien n'est tapé."""
    if not premier_plan("discord"):
        return False
    time.sleep(0.4)
    if contact:
        pyautogui.hotkey("ctrl", "k")
        time.sleep(0.4)
        pyperclip.copy(contact)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.6)
        pyautogui.press("enter")
        time.sleep(0.5)
    return True

def lire_reponse_discord(contact, premier_plan):
    if contact:
        ouvrir_discord(trouver_meilleur_ami(contact), premier_plan)

    textes = lire_ecran_discord(premier_plan)
    if not textes:
        return "Je ne vois pas Discord a l'ecran, Untel."

    bas_ecran = textes[-45:]
    prompt = (
        "/no_think Voici les textes lus en bas de la conversation Discord ouverte d'Untel. "
        "Resume en 1 ou 2 phrases courtes ce que l'interlocuteur vient de repondre en dernier (ignore les menus et boutons). "
        f"Textes : {json.dumps(bas_ecran, ensure_ascii=False)}"
    )
    try:
        return langue.Dit(demander_ollama(prompt, 30).strip() or "Je n'ai pas pu lire la reponse, Untel.")  # « d'accord », répondu par un ami, est une nouvelle
    except Exception:
        return "Delai depasse pour lire la reponse Discord, Untel."

def trouver_meilleur_ami(nom_entendu):
    n = nom_entendu.lower().strip()
    amis = charger_amis()
    entendu = memoire.reglage(f"surnom:{normaliser(n)}")  # « sasuke kiwi » pour un pseudo, appris une fois
    if entendu:
        return entendu
    for ami in amis:
        if n == ami.lower() or n in ami.lower() or ami.lower() in n:
            return ami
    correspondances = difflib.get_close_matches(n, [a.lower() for a in amis], n=1, cutoff=0.4)
    if correspondances:
        for ami in amis:
            if ami.lower() == correspondances[0]:
                return ami
    return nom_entendu.strip()

def analyser_intention(ordre):
    amis_str = ", ".join(charger_amis())
    prompt = (
        "/no_think Analyse cet ordre vocal d'Untel et reponds UNIQUEMENT en JSON valide sans texte autour. "
        f"Liste des vrais amis Discord d'Untel (corrige la phonetique) : [{amis_str}]. "
        "Actions possibles : "
        "1) {'action':'discord_lire','contact':'...'} (si demande de regarder/lire si quelqu'un a repondu sur Discord; contact vide '' si conversation deja ouverte) "
        "2) {'action':'discord_envoyer','contact':'...','message':'...'} (si demande d'envoyer ou repondre un message a un contact) "
        "3) {'action':'discord_suite','message':'...'} (si demande de repondre/dire dans la discussion deja ouverte sans nommer de contact) "
        "4) {'action':'ouvrir','cible':'...'} (si demande d'ouvrir/lancer un jeu Steam, logiciel ou application) "
        "5) {'action':'volume','sens':'haut|bas|muet'} "
        "6) {'action':'autre'} "
        f"Ordre : \"{ordre}\""
    )
    try:
        return json.loads(demander_ollama(prompt, 90, format="json"))
    except Exception:
        return {"action": "autre"}

def lire_bas_discord(hauteur):
    """Textes lus dans le bas de la fenêtre active ; hauteur est la part de fenêtre à lire."""
    import numpy as np, pygetwindow
    from PIL import ImageGrab
    from rapidocr_onnxruntime import RapidOCR
    f = pygetwindow.getActiveWindow()
    image = ImageGrab.grab((f.left, f.bottom - int(f.height * hauteur), f.right, f.bottom), all_screens=True)
    return [ligne[1] for ligne in RapidOCR()(np.array(image))[0] or []]

def conversation_ouverte():
    """« @Léo » ou « #salon », d'après le titre de Discord s'il est devant. None ailleurs."""
    # shortcut: les groupes n'ont ni @ ni #, ils sont refusés ; à ouvrir le jour où Untel veut écrire à un groupe
    import pygetwindow
    active = pygetwindow.getActiveWindow()
    titre = re.fullmatch(r"(?:\(\d+\) )?([@#].+?)(?: \| .+)? - Discord", active.title.strip() if active else "")
    return titre[1] if titre else None

def lettres(texte):
    return re.sub(r"[^a-z0-9]", "", normaliser(texte))

def destinataire(textes):
    """Le nom écrit dans le champ de message vide de Discord, « Envoyer un message à @Léo », sinon None."""
    for texte in reversed(textes):
        champ = re.match(r"\W*(?:envoyer\s*un\s*message|message)\s*(?:([àa]|dans|to|in)(?=[\s@#]))?\s*([@#]?.+)", texte.strip(), re.I)
        if champ and len(lettres(champ[2])) >= 2:
            nom = champ[2].strip(" @")
            return "#" + nom.lstrip("#") if (champ[1] or "").lower() in ("dans", "in") else nom
    return None

def meme_nom(contact, affiche):
    """Un nom court doit être identique : « Val » n'est ni « Valentin », ni le salon #valorant."""
    if affiche.startswith("#"):
        return False
    a, b = (lettres(nom).replace("0", "o") for nom in (contact, affiche))
    return bool(a) and (a == b or min(len(a), len(b)) >= 6 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85)

def envoyer_discord_ui(contact, msg, premier_plan, accord=None):
    contact, rien = trouver_meilleur_ami(contact) if contact else None, "D'accord, je n'envoie rien."
    if not msg or not accord or (contact and not accord(f"J'envoie à {contact} sur Discord : {msg}", vocal=True)):
        return rien
    devant = ouvrir_discord(contact, premier_plan)
    discord = os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe")
    if not devant and contact and os.path.exists(discord):
        subprocess.Popen([discord, "--processStart", "Discord.exe"])
        time.sleep(4)
        devant = ouvrir_discord(contact, premier_plan)
    if not devant:
        return "Discord n'est pas passé devant, je n'ai rien envoyé."
    # La recherche de Discord peut ouvrir une autre conversation : seul le titre de sa fenêtre fait foi.
    ouvert = conversation_ouverte()
    for _ in range(10):
        if not contact or ouvert and meme_nom(contact, ouvert):
            break
        time.sleep(0.3)  # Discord met un instant à changer de conversation
        ouvert = conversation_ouverte()
    if not ouvert:
        return "Discord n'a ouvert aucune conversation. Je n'ai rien envoyé."
    nom = ouvert.lstrip("@")
    question = None if contact and meme_nom(contact, ouvert) else f"La conversation ouverte est {nom}. J'y envoie : {msg}"
    if not destinataire(lire_bas_discord(0.3)):
        question = f"Il y a peut-être déjà un brouillon chez {nom}. J'écris à la suite et j'envoie : {msg}"
    if question:
        if not accord(question, vocal=True):
            return rien
        if not premier_plan("discord") or conversation_ouverte() != ouvert:
            return "La conversation a changé entre-temps. Je n'ai rien envoyé."

    pyperclip.copy(msg)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.press("enter")
    time.sleep(1)
    if lettres(msg)[:25] in lettres("".join(lire_bas_discord(0.5))):
        return f"Message envoyé à {nom}."
    return "J'ai validé l'envoi, mais je ne vois pas ton message à l'écran. Vérifie sur Discord."

def lister_jeux_steam():
    dossiers_steam = [
        r"C:\Program Files (x86)\Steam\steamapps",
        r"D:\SteamLibrary\steamapps",
        r"D:\Steam\steamapps"
    ]
    vdf = r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"
    if os.path.exists(vdf):
        try:
            with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                for p in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                    chemin = os.path.join(p.replace("\\\\", "\\"), "steamapps")
                    if chemin not in dossiers_steam:
                        dossiers_steam.append(chemin)
        except Exception:
            pass

    jeux = {}
    for d in dossiers_steam:
        for acf in glob.glob(os.path.join(d, "appmanifest_*.acf")):
            try:
                with open(acf, "r", encoding="utf-8", errors="ignore") as f:
                    contenu = f.read()
                m_id = re.search(r'"appid"\s+"(\d+)"', contenu)
                m_nom = re.search(r'"name"\s+"([^"]+)"', contenu)
                if m_id and m_nom:
                    jeux[m_nom.group(1)] = m_id.group(1)
            except Exception:
                pass
    return jeux

def lancer_jeu_steam(cible):
    c = normaliser(cible).replace("sur steam", "").strip()
    if len(c) < 3:
        return None
    jeux = lister_jeux_steam()
    if not jeux:
        return None

    for nom, appid in jeux.items():
        if c in normaliser(nom) or normaliser(nom) in c:
            os.startfile(f"steam://rungameid/{appid}")
            return f"Je lance {nom} via Steam, Untel."

    noms_min = {normaliser(nom): (nom, appid) for nom, appid in jeux.items()}
    proches = difflib.get_close_matches(c, list(noms_min.keys()), n=1, cutoff=0.45)
    if proches:
        nom, appid = noms_min[proches[0]]
        os.startfile(f"steam://rungameid/{appid}")
        return f"Je lance {nom} via Steam, Untel."
    return None

def lancer_application_store(cible):
    """Les applications du Microsoft Store, comme Spotify, n'ont ni raccourci ni .exe visible."""
    trouve = machine.installe(cible)
    if not trouve:
        return None
    os.startfile("shell:AppsFolder\\" + trouve[1])
    return f"J'ouvre {trouve[0]}, Untel."

DOSSIERS_JEUX = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), *(f"{lettre}:\\{nom}" for lettre in "CDEFG" for nom in ("", "Games", "Jeux", "Program Files"))]

def lanceur_voisin(cible):
    """Un jeu sans raccourci à son nom : « Star Citizen » s'ouvre par RSI Launcher, rangé juste à côté de son dossier. None s'il n'y en a pas."""
    serre = lambda t: re.sub(r"[^a-z0-9]", "", normaliser(t))
    if len(voulu := serre(cible)) < 4:
        return None
    for racine in dict.fromkeys(DOSSIERS_JEUX):
        for jeu in glob.glob(os.path.join(racine, "*", "*", "")):
            if serre(os.path.basename(jeu[:-1])) == voulu:
                for exe in glob.glob(os.path.join(os.path.dirname(jeu[:-1]), "*[Ll]auncher*", "*[Ll]auncher*.exe")):
                    if not re.search(r"unins|crash|helper|setup", os.path.basename(exe), re.I):
                        os.startfile(exe)
                        return f"J'ouvre {os.path.splitext(os.path.basename(exe))[0]} : c'est lui qui lance {cible}."
    return None

def lancer_cible(cible):
    c = normaliser(cible).replace("discorde", "discord").strip()  # « Opéra » s'écrit « Opera » sur le PC
    if len(c) < 2:
        return None

    rep_steam = lancer_jeu_steam(c)
    if rep_steam:
        return rep_steam

    if "discord" in c:
        discord = os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe")
        if os.path.exists(discord):
            subprocess.Popen([discord, "--processStart", "Discord.exe"])
            return "Je lance Discord, Untel."

    bureau = os.path.expandvars(r"%USERPROFILE%\Desktop\*")
    for f in glob.glob(bureau):
        if c in normaliser(os.path.basename(f)) and f.lower().endswith((".lnk", ".url", ".exe")):
            os.startfile(f)
            return f"Je lance {os.path.splitext(os.path.basename(f))[0]}, Untel."

    dossiers = [
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\**\*.lnk"),
        r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\**\*.lnk"
    ]
    for pat in dossiers:
        for lnk in glob.glob(pat, recursive=True):
            if c in normaliser(os.path.basename(lnk)):
                os.startfile(lnk)
                return f"J'ouvre {os.path.splitext(os.path.basename(lnk))[0]}, Untel."

    rep_store = lancer_application_store(c)
    if rep_store:
        return rep_store

    if voisin := lanceur_voisin(cible.strip()):
        return voisin

    for pat in [r"D:\*\*.exe", r"D:\*\*\*.exe", r"D:\Epic Games\*\*\*.exe"]:
        for exe in glob.glob(pat):
            nom = normaliser(os.path.basename(exe))
            if c in nom and "unins" not in nom and "crash" not in nom:
                os.startfile(exe)
                return f"Je lance {os.path.splitext(os.path.basename(exe))[0]}, Untel."
    return None

VOLUME = {"muet": ("volumemute", 1, "Son coupé ou remis."), "haut": ("volumeup", 5, "J'ai monté le son."), "bas": ("volumedown", 5, "J'ai baissé le son.")}
ORDRES_VOLUME = {"haut": r"(?:monte|augmente)(?: un peu)? le (?:son|volume)|plus fort", "bas": r"(?:baisse|diminue)(?: un peu)? le (?:son|volume)|moins fort|plus bas",
                 "muet": r"(?:coupe|remets) le (?:son|volume)"}

def regler_volume(sens):
    if str(sens).isdigit():
        try:
            return f"Son à {son.volume(int(sens))} pour cent."
        except (OSError, son.COMError):
            return "Je n'arrive pas à régler le son de ce PC."
    if sens not in VOLUME:
        return None
    touche, fois, phrase = VOLUME[sens]
    pyautogui.press(touche, presses=fois)
    return phrase

def tout_oublier(accord):
    if not accord("J'efface pour de bon tout ce que je sais de toi : souvenirs, rendez-vous, conversations, comptes branchés, photos de courriers et sauvegardes ?"):
        return "D'accord, je garde tout."
    import sauvegarde
    memoire.tout_effacer()
    for compte in coffre.COMPTES:
        coffre.effacer(compte)
    cerveau.secours.echanges.clear()
    for fichier in [*sauvegarde.copies(), *telephone.COURRIERS.glob("*.jpg")]:
        fichier.unlink(missing_ok=True)
    return "C'est effacé. Je repars de zéro."

def annuler_rappel(genre, texte):
    if genre == "minuteur":
        return "Minuteur arrêté."
    genres = ("réveil",) if genre in ("reveil", "alarme") else ("rappel",)
    prevus = memoire.actifs(*genres)
    voulu = memoire.designer(texte, *genres) if texte else max(prevus, key=lambda l: l[0], default=None)
    if not voulu:
        return "Je n'ai rien de prévu à ce sujet." if prevus else f"Aucun {genres[0]} n'est prévu."
    memoire.effacer(voulu[0])
    return f"Annulé : {voulu[2]}, {memoire.quand(voulu[3], datetime.now())}."

def agir(action, premier_plan, accord):
    """Exécute une action voulue par un modèle et renvoie la phrase vraie à dire. Tout est vérifié ici."""
    nature, texte, numero = action.get("type"), action.get("texte"), action.get("numero")
    genres = {"retenir": "souvenir", "demarche": "démarche", "rendez_vous": "rendez-vous", "rappel": "rappel", "tache": "tâche"}
    if nature == "rendez_vous" and accord:
        try:
            pris = memoire.deja_pris(texte, datetime.fromisoformat(str(action.get("date"))), datetime.now())
        except ValueError:
            pris = None
        if pris and not accord(f"Tu as déjà {pris} à ce moment-là. J'ajoute quand même {texte} ?", vocal=True):
            return "D'accord, je ne l'ajoute pas."
    if nature in genres:
        return memoire.enregistrer(genres[nature], texte, action.get("date"))
    if nature == "reveil":
        return memoire.enregistrer("réveil", texte or "Réveil", action.get("date"))
    if nature == "annuler_rappel":
        return annuler_rappel(action.get("genre"), texte)
    if nature == "web":
        return machine.web(texte, action.get("site"))
    if nature == "pc":
        return machine.alimentation(texte, accord, action.get("delai") or 0)
    if nature == "filmer":
        return video.commander(texte if texte in ("garder", "debut", "fin") else "garder", accord)
    if nature == "capture":
        return machine.capture()
    if nature == "musique":
        return machine.musique()
    if nature == "luminosite":
        return machine.luminosite(texte)
    if nature == "tout_effacer":
        return tout_oublier(accord)
    if nature == "terminer":
        if action.get("par_le_texte"):  # le petit modèle se trompe de numéro : les mots de l'utilisateur font foi
            trouve = memoire.designer(action.get("demande") or texte, "démarche", "tâche", "rappel", numero=numero)
            if not trouve:
                return "Je ne vois pas de quoi tu parles dans ce que je suis. Dis « mes démarches » pour la liste."
            numero = trouve[0]
        return memoire.terminer(numero)
    if nature == "oublier":
        if action.get("par_le_texte"):
            trouve = memoire.designer(texte, "souvenir", numero=numero)
            numero = trouve and trouve[0]
        connu = memoire.lire(numero)
        if not connu:
            return "Je ne retiens rien là-dessus."
        if not accord(f"J'efface pour de bon : {connu}", vocal=True):
            return "D'accord, je le garde."
        memoire.effacer(numero)
        return "C'est effacé."
    if nature == "message":
        return envoyer_discord_ui(action.get("contact"), texte, premier_plan, accord)
    if nature == "lire_messages":
        return lire_reponse_discord(action.get("contact") or "", premier_plan)
    if nature == "ouvrir" and texte:
        texte = re.sub(r"^(?:(?:une?|le|la|les|mon|ma|mes) |l')", "", str(texte), flags=re.I)
        return lancer_cible(str(texte)) or (machine.web(str(texte)) if machine.adresse(str(texte)) else f"Je ne trouve pas {texte} sur ce PC. Dis « cherche {texte} sur Internet » si c'est un site.")
    if nature == "volume":
        return regler_volume(texte)
    if nature == "tele":
        return tele.executer(texte)
    if nature == "nommer":
        return profil.nommer("utilisateur" if action.get("qui") == "utilisateur" else "assistant", texte)
    if nature == "led":
        return led.executer(texte)
    return None

def trier(ordre, premier_plan, accord=None):
    """Sans Claude, le modèle local reconnaît les ordres simples."""
    o = ordre.lower()
    if QUESTION.match(o) and not MOTS_ACTION.search(o) and not any(re.search(rf"\b{re.escape(a.lower())}\b", o) for a in charger_amis()):
        return None
    data = analyser_intention(ordre)
    act = data.get("action")
    if act == "discord_lire":
        return agir({"type": "lire_messages", "contact": data.get("contact")}, premier_plan, accord)
    if act in ("discord_envoyer", "discord_suite") and data.get("message") and (act == "discord_suite" or data.get("contact")):
        return agir({"type": "message", "contact": data.get("contact") if act == "discord_envoyer" else None, "texte": data["message"]}, premier_plan, accord)
    if act == "ouvrir" and data.get("cible"):
        return lancer_cible(data["cible"])
    if act == "volume":
        return regler_volume(data.get("sens"))
    return None

def executer_skill(ordre, premier_plan, accord=None):
    """Les ordres exacts, immédiats et sans intelligence artificielle. Tout le reste revient au jugement."""
    # Un sujet de fiction reste du texte, même s'il contient un ordre.
    atelier = re.sub(r"^jarvis[\s,:]+", "", ordre.strip(), flags=re.I).rstrip(" .!?")
    if re.match(r"^(?:projet\b|(?:ouvre )?mes projets$|studio (?:pause|reprends?)$)", atelier, re.I):
        try:
            from Workspace import projets
            suivi = projets.executer(atelier)
            if suivi:
                return suivi
        except Exception as exc:
            print("Suivi indisponible :", type(exc).__name__)
            return "Le suivi de projets est indisponible."
    if re.match(r"^studio\b", atelier, re.I) or atelier.lower() in (
            "ouvre le studio", "ouvre studio", "ouvre le studio de création", "ouvre le studio de creation"):
        try:
            if atelier.lower() in ("studio cinéma", "studio cinema", "studio film"):
                os.startfile(os.path.join(os.path.dirname(__file__), "Workspace", "Studio", "Cinema", "Pilote.html"))
                return "Voici le pilote cinéma de Morck."
            from Workspace import morck_manager
            suivi = morck_manager.executer(re.sub(r"^studio[\s,:-]*", "", atelier, flags=re.I))
            if suivi:
                return suivi
            from Workspace import studio
            if not hasattr(studio, "sujet_suite"):
                # JARVIS peut avoir importé la précédente version avant cette mise à jour.
                import importlib
                importlib.reload(studio)
            return studio.executer(atelier) or "Dis studio aide pour les commandes."
        except Exception as exc:
            print("Studio indisponible :", type(exc).__name__)
            return "Le studio est indisponible. Aucun ordre supplémentaire exécuté."

    if re.fullmatch(r"envoie (?:un |le )?message(?: à| a)?[ .!?]*", ordre.strip(), re.I):
        return "À qui et quel message ? Redis la commande complète avec le nom et le texte."
    maison = tele.commander(ordre) or led.commander(ordre) or profil.commander(ordre)
    if maison:
        return maison
    from Workspace import assistant_local
    resultat = assistant_local.executer(ordre, lister_jeux_steam)
    if resultat is not None:
        return resultat

    from Workspace.GamingGuard.extension_jarvis import executer
    reponse = executer(ordre, accord)
    if reponse is not None:
        return reponse

    o = ordre.lower().replace("discorde", "discord")
    if ".txt" in o or ".py" in o:
        return None

    if ("scan" in o or "inspecte" in o) and ("amis" in o or "discord" in o):
        return scanner_amis_discord(premier_plan)

    commande = re.sub(r"^jarvis\W+", "", o).strip(" .!?")
    for sens, motif in ORDRES_VOLUME.items():
        if re.fullmatch(motif, commande):
            return regler_volume(sens)
    return memoire.commander(ordre)
