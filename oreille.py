"""L'oreille de JARVIS : elle écoute sur ce PC et ne retient que ce qui s'adresse à lui."""
import difflib
import memoire
import os
import re
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("CT2_USE_MKL", "0")  # sur un processeur Intel, sa bibliothèque réserve 2,2 Go au lieu de 0,3 sans aller plus vite
import faster_whisper.transcribe as whisper

import profil
from Workspace.assistant_local import normaliser

NOM = re.compile(r"\b[jg]['’]?\s?h?[ae]r?v[iy](?:s+e?|ce|x|t|e)?\b", re.I)
AVANT_LE_NOM = re.compile(r"(?:(?:dis[- ]moi|dis|s['’]il te pla[iî]t|hey|hé|eh|ok|oui|non|bon|alors|et|euh|allez|écoute|attends|salut|bonjour|bonsoir|coucou|merci|allô)\W*)*", re.I)
# Ce que Whisper écrit quand il n'entend que du bruit : « Sous-titrage ST' 501 », « Merci d'avoir regardé cette vidéo ». Mais « mets les sous-titres » et « mets cette vidéo en grand » sont de vrais ordres.
_ORDRE = r"(?:mets?|mais|met|active|d[ée]sactive|enl[èe]ve|coupe|vire|affiche|retire|remets?|montre|agrandis|passe|lance|ferme|arr[êe]te)[rsz]?(?: moi)? (?:les |des |la |de )?"
INVENTIONS = re.compile(r"sous-titr|amara\.org|cette vidéo|abonnez-vous", re.I)
COMMANDE = re.compile(rf"{_ORDRE}(?:sous-titres?\b(?! (?:r[ée]alis|par |fait))|cette vidéo)", re.I)
LIVRE = Path(__file__).resolve().parent / "Modeles" / "whisper-small"  # fourni avec la version partagée
PONCTUATION = " ,.!?:;-"
# « Mets » et « mais », « lis » et « lit » sont le même son : en tête d'une phrase qui lui est adressée, c'est un ordre.
SUITE = r"(?=(?:la|le|les|une?|de la|du|des|en|moi)\b|l['’])"
PAREILS = ((rf"(?:mais|met|m['’]est|main?) {SUITE}(?!.*\b(?:est|sont|était|a|ont|marche|fonctionne)\b)", "mets "), (r"(?:mais|met|m['’]est) (?=\S+(?: \S+)? sur (?:la|ma) (?:télé|tv))", "mets "),
           (r"me[ts]s? (?=(?:tu|je|il|elle|ils|elles|pourquoi|non|oui|si)\b|j['’]|c['’]|t['’])", "mais "), (r"ta vue(?=\W*$| (?:les?|la|mes|mon|ma|ça|ce|cet|cette|une?|qui|comment)\b)", "t'as vu"),
           (r"(?:lits?|lie?) (?=(?:mes|mon|ma|moi|le|la|les)\b|l['’])", "lis "), (rf"(?:éteint|étain) {SUITE}", "éteins "), (rf"prend {SUITE}", "prends "),
           (r"(ouvre|lance) le blocs?[ -]?(?:notes?|nat|net|not)\b", r"\1 le bloc-notes"),
           (r"t[ée]l[ée]\W*$", "t'es là"),  # dit seul, « télé » n'est pas un ordre : c'est « t'es là ? », cinq fois sur six
           (r"(branche|connecte) mat[ée](?:rie|ri|l[ée]e?|lier|let)s?\W*$", r"\1 ma télé"),  # entendu « connecte materie »
           (r"d[ée]marqu(?:e|es|er) (?!toi\b)(?=\S)", "démarre "),  # « démarque Star Citizen » : le même son, à une lettre près
           (rf"(?:étends?|étant|étans|étangs?|et teins?|é teint) {SUITE}", "éteins "), (r"(?:lis )?mes (?:mes|mains?|mâles?|mêmes?|mets)\W*$", "lis mes mails"), (r"(?:l['’]im\w*[ée]\w*ille|lime et m\w+|une? m[ae]\w*ille)\W*$", "lis mes mails"), (r"(?:on|en) registres? ", "enregistre "), (r"[ck]lipsa\W*$", "clippe ça"),
           # Entendus le 02/01/2027 dans les nouveautés dites par ses voix (Bancs/oreille_nouveautes.py)
           (r"nouvel(?:le)?s? (?:anglais|onglets?|onglais|anglet)\W*$", "nouvel onglet"), (r"(?:clic|click|clik|klik)s? (?=\S)", "clique "), (r"(?:danses|dansent|dance|dances|danser|d'anse)\W*$", "danse"),
           (r"mes (?:in|un|en|an)[ -]?t[eè]mes? ", "mets un thème "), (r"m[êeè]l(?:e|er|ez) (?:les |le |des )?sons? ", "mets les sons "), (r"m[eé]l ?(?:tem|teme|thème|otin|atin|etin) ", "mets le thème "), (r"m[ée]tal m[ée]tal\W*$", "mets le thème métal"),
           (rf"fait {SUITE}", "fais "), (r"m[ée]durap\b", "mets du rap"), (r"remotes?\W*$", "remonte"), (r"(?:tige|cage|âge) (pr[ée]c[ée]dente|suivante)\W*$", r"page \1"), (r"(?:face|passe|fasse|place|pas ce) (?:à|a|la|ta) pub\W*$", "passe la pub"),
           (r"((?:re)?(?:mets?|met|mais|passe|prends?|active|essaie)\b.*\b(?:th[eè]me|sons)) (?:du monde|(?:du |de )?d[ée]mo(?:nt)?s?)\W*$", r"\1 démon"), (r"(cherche .+) sur cet(?:te)? (?:tâche|cage|âge)\W*$", r"\1 sur cette page"))


def trouver_nom(texte):
    """Où son nom est prononcé : (début, fin), ou None. Un nom choisi est comparé à l'oreille : « Nauva » vaut « Nova »."""
    nom = profil.assistant()
    if nom == "Jarvis":
        trouve = NOM.search(texte)
        return trouve and trouve.span()
    son = lambda t: re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z]", "", normaliser(t)).replace("ph", "f").replace("au", "o").replace("eau", "o").replace("y", "i").replace("qu", "k").replace("c", "k"))
    mots, combien, voulu = list(re.finditer(r"[^\W\d_]+", texte)), len(nom.split()), son(nom)
    for k in range(len(mots) - combien + 1):
        entendu = son(" ".join(m[0] for m in mots[k:k + combien]))
        if entendu == voulu or len(voulu) >= 5 and difflib.SequenceMatcher(None, entendu, voulu).ratio() >= .8:
            return mots[k].start(), mots[k + combien - 1].end()
    return None

_completer = whisper.pad_or_trim


def _fenetre_courte(son, longueur=3000, **options):
    """Whisper complète chaque phrase à 30 s. Dix secondes suffisent, trois fois plus vite."""
    return _completer(son, min(longueur, max(1000, son.shape[-1] + 200)), **options)


whisper.pad_or_trim = _fenetre_courte


# Soufflés avant chaque écoute, avec son nom : il est alors reconnu 32 fois sur 32 dans le bruit, au lieu de 25. Mais devant une voix lointaine ou peu claire, Whisper récite ses exemples comme si on les avait dits.
# C'étaient de vrais ordres (« mets les LED en mode film ») : elle les exécutait, chez Untel comme chez Desto. Ceux-ci, personne ne les dirait jamais : récités, ils se reconnaissent et se jettent (8 faux appels sur 32 voix lointaines avant, 0 après).
# Trois phrases qui commencent par « Nova » la faisaient entendre partout : « On va à gauche » devenait « Nova, goche », une fois sur six (26/12/2026, en pleine partie). Trois « On va » entre elles la ramènent à une fois sur trente, sans perdre son nom (cinq mélanges comparés sur les mêmes sons ; Bancs/on_va.py).
EXEMPLES = "{nom}, la girafe regarde la télé", "On va peindre la lune", "{nom}, les LED dansent sur mes mails", "Bon, on va avaler un nuage", "{nom}, le renard range Spotify", "On va au pays des chaussettes"


def recite(phrase):
    """Cette phrase est-elle l'un de ses exemples, entier ou commencé ?"""
    nu = lambda t: re.sub(r"^(?:bon )?on va ", "", re.sub(r"[^a-z ]", "", normaliser(t)).strip())  # « on va » se dit tout le temps : c'est la suite qui est absurde
    dit = nu(re.sub(rf"^\W*{re.escape(profil.assistant())}\b", "", phrase, flags=re.I))
    return len(dit) >= 6 and any(e.startswith(dit) or difflib.SequenceMatcher(None, dit, e).ratio() >= .66 for e in (nu(e.replace("{nom}", "")) for e in EXEMPLES))


class Oreille:
    def __init__(self):
        self.modele = whisper.WhisperModel(str(LIVRE) if LIVRE.exists() else "small", device="cpu", compute_type="int8", cpu_threads=5)

    def entendre(self, son, jetons=80):
        """Le texte d'un son (float32, 16 kHz), vide si personne ne parle. `jetons` : de quoi écrire une quinzaine de secondes de parole."""
        exemples = ". ".join(EXEMPLES).replace("{nom}", profil.assistant()) + "."
        segments, _ = self.modele.transcribe(son, language="fr", beam_size=5, temperature=0, condition_on_previous_text=False,
                                             without_timestamps=True, max_new_tokens=jetons, initial_prompt=exemples)
        texte = " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.35)
        texte = " ".join(phrase for phrase in re.split(r"(?<=[.!?]) +", texte) if not recite(phrase))
        return "" if INVENTIONS.search(texte) and not COMMANDE.search(texte) else texte


def corriger(ordre):
    for motif, juste in PAREILS:
        ordre = re.sub("^" + motif, juste, ordre, flags=re.I)
    return ordre


# Ce qu'on lui dit le plus souvent. Un ordre mal écrit mais qui sonne pareil devient l'un d'eux : « thela » vaut « t'es là ». Rien ici n'efface, n'envoie ni n'éteint le PC.
CONNUS = """t'es là|tu m'entends|allume les LED|allume LED|éteins les LED|éteins LED|allume la lumière|éteins la lumière|allume les lumières|éteins les lumières|mets les LED en mode film|mets les LED en bleu|mets les LED en rouge|mets les LED en vert|mets les LED en blanc
allume la télé|éteins la télé|mets Netflix sur la télé|monte le son de la télé|baisse le son de la télé|coupe le son de la télé|monte le son|baisse le son|coupe le son|remets le son|mets de la musique|pause musique|musique suivante
lis mes mails|mes mails|mes mails importants|mes rappels|mes démarches|mes rendez-vous|mon agenda|mes comptes|mes jeux Steam|quoi de neuf|les nouvelles|quel temps fait-il|quelle heure est-il|que sais-tu faire|tes commandes|répète
enregistre ce qui vient de se passer|garde ce moment|fais un clip|clippe ça|filme ma partie|filme mon écran|arrête de filmer|arrête l'enregistrement|prends une capture d'écran|regarde mon écran
ouvre Discord|ouvre Spotify|ouvre YouTube|ouvre Netflix|ouvre Steam|ouvre le bloc-notes|ouvre la calculatrice|mode concentration|mode privé|mode connecté|mode calme|mode normal|coupe ton micro|coupe tes bruits|remets tes bruits|libère la carte graphique|reprends la carte graphique|reviens normal|tableau de bord
mets-toi à jour|mise à jour|cherche une mise à jour|les nouveautés|les actualités|montre mes comptes|branche mes comptes|gère mes comptes|ouvre le guide|ouvre la liste des commandes|le guide|montre le guide|ouvre le tableau de bord|ouvre gaming guard|comment va le PC|comment va mon PC
redémarre-toi|branche ma télé|connecte ma télé|reprends la musique|remets la musique|parle plus fort|parle moins fort|monte ta voix|baisse ta voix|parle loupiot|parle avec des mots|parle normalement|tu as dit quoi|change de voix|montre tes voix|mets la voix du garçon|mets la voix de la fille|mets la voix de l'homme|mets la voix de la femme
libère ta mémoire|libère la mémoire|montre ta fenêtre|ouvre ta fenêtre|affiche ta fenêtre|cache ta fenêtre|ferme ta fenêtre|détache ça|détache la carte|détache la fenêtre|ferme ça|ferme la carte|ferme les cartes|tais-toi|branche mon iPhone|connecte mon iPhone|branche mon téléphone|connecte mon téléphone|
danse|arrête de danser|nouvel onglet|recharge la page|page précédente|page suivante|passe la pub|mets les sous-titres|enlève les sous-titres|montre les numéros|montre tes curseurs|va tout en bas|va tout en haut|change de thème|thème suivant|montre tes thèmes|ouvre les réglages|montre les premiers pas|où j'en étais|préviens-moi sur mon téléphone""".replace("\n", "|").split("|")
SONS = [(re.compile(motif), son) for motif, son in (
    (r"\b(?:t'es|tes|est|es|et|ai|ait|aies?)\b", lambda m: "te" if m[0][0] == "t" else "e"), (r"['’ -]", " "), (r"ph", "f"), (r"th", "t"), (r"(?<![cs])h", ""), (r"e?aux?\b|e?au", "o"), (r"oi", "wa"), (r"ou", "U"), (r"qu|k|q|c(?=[aouUlr])|c\b", "k"), (r"c(?=[eiy])|ss|ç", "s"),
    (r"(?:ai|ei)(?=n|m)", "i"), (r"ai|ei", "e"), (r"gu(?=[ei])", "G"), (r"g(?=[eiy])", "j"), (r"(?:[ae][nm])(?![aeiouyUnm])", "A"), (r"(?:o[nm])(?![aeiouyUnm])", "O"), (r"(?:[iyu][nm])(?![aeiouyUnm])", "I"), (r"y", "i"),
    (r"(?:er|ez)\b", "e"), (r"(?<=\w\w)[sxtpdz]+\b(?<!led)(?<!net)", ""), (r"(?<=\w[^aeiouAIOU ])es?\b|(?<=\w[iUu])e\b", ""), (r"(.)\1+", r"\1"), (r" ", ""))]
POLITESSE = re.compile(r"^(?:(?:est[ -]ce que |dis[ -]moi )?(?:tu peux|peux[ -]tu|tu pourrais|pourrais[ -]tu|tu veux bien|vas[ -]y|bon|alors|euh|ok|allez),? )+|,? (?:s'il (?:te|vous) pla[iî]t|stp|merci)$", re.I)


def cle(texte):
    """À quoi ressemble la phrase à l'oreille, sans son orthographe."""
    son = normaliser(texte).strip(PONCTUATION)
    for motif, remplace in SONS:
        son = motif.sub(remplace, son)
    return son


if not memoire.PARTAGE:  # le choix du cerveau n'existe que chez Untel
    CONNUS += ["utilise Claude", "utilise Nemotron", "utilise mon PC", "utilise ce PC", "utilise le PC", "utilise Qwen", "utilise Colibrì"]
CLES = {cle(phrase): phrase for phrase in reversed(CONNUS)}
SENS = re.compile(r"\b(?:ne|pas|plus|jamais|sans|re?allume|j'\w+|je)\b|\bn'|\d", re.I)


def rapprocher(ordre):
    """La phrase connue qui sonne comme celle-ci, sinon la phrase telle quelle. Une négation ou un nombre ne sont jamais devinés."""
    nu = POLITESSE.sub("", ordre.strip(PONCTUATION)).strip(PONCTUATION)
    if not nu or SENS.search(nu):
        return ordre
    entendu = cle(nu)
    if entendu in CLES:
        return ordre if normaliser(CLES[entendu]) == normaliser(ordre).strip(PONCTUATION) else CLES[entendu]
    proches = sorted(((difflib.SequenceMatcher(None, entendu, k).ratio(), k) for k in CLES), reverse=True)[:2]
    if len(entendu) >= 7 and proches[0][0] >= .88 and proches[0][0] - proches[1][0] >= .04:
        voulu = CLES[proches[0][1]]
        if not {"ta", "ton"} & set(voulu.split()) - set(nu.lower().split()):  # « ferme la fenêtre » ne parle pas de la sienne
            return voulu
    return ordre


def sonne_comme(texte, *phrases):
    """Vrai si toute la phrase sonne comme l'une d'elles : « Adaccord » vaut « ah d'accord », « les tombés » vaut « laisse tomber »."""
    entendu = cle(texte)
    return any(entendu == k or len(k) >= 6 and difflib.SequenceMatcher(None, entendu, k).ratio() >= .85 for k in map(cle, phrases))


def appel(texte):
    """(JARVIS est appelé, la phrase sans son nom). None quand son nom est au milieu : « J'ai montré Jarvis à Léo » parle de lui, pas à lui."""
    nom = trouver_nom(texte)
    if not nom:
        return False, texte
    avant, apres = texte[:nom[0]].strip(PONCTUATION), texte[nom[1]:].strip(PONCTUATION)
    if not apres:
        return not re.search(r"\b(?:à|de|avec|pour|par|sur)$", avant, re.I), avant
    return (True, apres) if AVANT_LE_NOM.fullmatch(avant) else (None, texte)


def retirer_nom(texte):
    nom = trouver_nom(texte)
    return " ".join((texte[:nom[0]] + " " + texte[nom[1]:]).split()) if nom else texte


def sans_nom(texte):
    """La phrase d'un traducteur plus précis, quand on sait déjà que JARVIS est appelé : « Guy Gervi tu peux » devient « tu peux »."""
    nom = trouver_nom(texte)
    if not nom:
        return texte
    avant, apres = texte[:nom[0]].strip(PONCTUATION), texte[nom[1]:].strip(PONCTUATION)
    return (apres if nom[0] <= 12 else texte) if apres else avant


def est_echo(entendu, dit):
    """Le micro a-t-il surtout repris ce que JARVIS vient de dire ?"""
    a, b = (set(re.findall(r"[a-z0-9]{2,}", normaliser(t))) for t in (entendu, dit))
    return len(a) >= 3 and len(a & b) / len(a) >= 0.6
