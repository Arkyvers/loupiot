"""« Dis à Claude Code qu'il peut continuer » : ce que l'assistant écrira pour lui dans l'application de Claude. Claude est aussi un prénom : sans « Code », seulement chez Untel.
Ici, on ne fait que comprendre la phrase et tourner le message. Il part après un « oui », et seulement s'il est bien écrit (controle.Controle.ecrire_a_claude)."""
import re

from Workspace.assistant_local import normaliser

CLAUDE = r"[ckg]l(?:au|ou|o|a)[dt]+(?:e?s?)(?:[ -]?co(?:de?s?|at|te)\b)?+"  # « Cloud Code », « clode code » : ce que l'oreille écrit
_APPLI = rf"(?:,? (?:sur|dans|par|via) (?:(?:l'|son |ton |mon |cette |la )?(?:application|appli|app)(?: (?:de |d'|du )?{CLAUDE})?|{CLAUDE}))?"
_LIEN = r"(?:,? (?P<lien>que |qu'|qui (?=il |elle |on |ils |tu |c'est )|de |d'|si |s'(?=il))| ?[:,] ?| )"
_QUOI = r"(?:(?:un|une|le|la|l'|ce|cet|cette|mon) ?)?(?:(?:petite? )?(?:message|mot|instruction|consigne|ordre|info) )?"
MAL_ENTENDU = re.compile(r"^(?:diacode(?: code)?|via cl(?:ou|au|o)de?(?= (?:de|que|si)\b| (?:d|qu)'))(?![\w])", re.I)  # « dis à Claude Code », « dis à Claude », tels que sa vraie oreille les a écrits
MOTIFS = [re.compile(motif) for motif in (
    rf"(?:ecri[st]|ecrire|envoi(?:e[rs]?)?|envoyer|transmets?|transmettre|donne[rz]?|laisse[rz]?|passe[rz]?) {_QUOI}l?a {CLAUDE}{_APPLI}(?: pour (?:lui )?(?:dire|demander))?{_LIEN}(?P<quoi>.+)",
    rf"(?P<verbe>di[st]|dire|reponds?|repondre|demande[rz]?|previens|prevenir|signale[rz]?|explique[rz]?) (?:a )?{CLAUDE}{_APPLI}{_LIEN}(?P<quoi>.+)")]
DEBUT = re.compile(r"(?:(?:est ce que )?(?:tu (?:peux|pourrais)|peux tu|pourrais tu) |(?:je (?:veux|voudrais)|j'aimerais) que tu |va |vas y |alors |bon |ok |non |et |s'il te plait )*")
FIN = re.compile(r"(?:,? (?:s'il te plait|stp|merci|de ma part))+[ .!]*$")
# « qu'il peut » parle de Claude : il le lira à la deuxième personne
TU = {"peut": "peux", "doit": "dois", "a": "as", "est": "es", "va": "vas", "sait": "sais", "veut": "veux", "fait": "fais", "avait": "avais", "etait": "étais", "pourra": "pourras", "devra": "devras", "fera": "feras", "pourrait": "pourrais",
      "devrait": "devrais", "aura": "auras", "sera": "seras", "vient": "viens", "prend": "prends", "met": "mets", "soit": "sois", "ait": "aies", "aille": "ailles"}
_PRONOMS = r"(?:(?:me |te |se |le |la |les |lui |leur |nous |y |en |m'|t'|s'|l')*)"
_IL = re.compile(rf"(?:il|elle) (?P<non>ne |n')?(?P<p>{_PRONOMS})(?P<v>[\wéèêàùç]+)(?P<reste>.*)", re.I | re.S)


def est_claude(nom, prenom=True):
    nom = normaliser(str(nom or "")).strip(" .!?")
    return bool(re.fullmatch(CLAUDE, nom) and (prenom or re.search(r"[ -]?co(?:de?s?|at|te)$", nom)))


def _a_toi(quoi, question=False):
    """« il peut le publier » devient « tu peux le publier » ; « il publie » devient « il faut que tu publies »."""
    m = _IL.fullmatch(quoi)
    if not m:
        return quoi
    verbe, subjonctif = m["v"], False
    if normaliser(verbe) in TU:
        verbe = TU[normaliser(verbe)]
        subjonctif = verbe in ("sois", "aies", "ailles")
    elif re.search(r"[a-zéè]e$", verbe):
        verbe, subjonctif = verbe + "s", True
    else:
        return quoi
    pronoms = re.sub(r"\bse ", "te ", re.sub(r"\bs'", "t'", m["p"]))
    dit = f"tu {m['non'] or ''}{pronoms}{verbe}{m['reste']}"
    return f"il faut que {dit}" if subjonctif and not question else dit


def _tourner(verbe, lien, quoi):
    quoi, lien = quoi.strip(" \"«»"), (lien or "").strip()
    nu = quoi.strip(" .!?")
    if lien in ("de", "d'"):
        dit = f"merci de {nu}." if re.match(r"(?:ne |n')", nu) else f"peux-tu {nu} ?"
    elif lien in ("si", "s'"):
        dit = _a_toi(nu, True)
        dit = ("est-ce qu'" if re.match(r"[aeiouyéèêh]", dit, re.I) else "est-ce que ") + dit + " ?"
    elif m := re.match(r"ce (?:que |qu')(.+)", nu, re.I):
        dit = f"qu'est-ce que {_a_toi(m[1], True)} ?"
    elif re.match(r"(?:pourquoi|comment|combien|quand|où|quels?|quelles?|qui|quoi)\b", nu, re.I) and not lien:
        dit = nu + " ?"
    else:
        fin = quoi[len(nu):].rstrip()
        dit = _a_toi(nu) + ("." if lien and "?" in fin else fin or ".")  # « tu peux dire à Claude que… ? » : la question est pour Nova
    return dit[:1].upper() + dit[1:]


def comprendre(ordre, prenom=True):
    """Le message à déposer chez Claude, ou None si la phrase ne lui est pas destinée. « Sur Discord » : c'est un ami qui s'appelle Claude. `prenom` : « Claude » suffit, sans « Code »."""
    texte = MAL_ENTENDU.sub("dis à Claude", " ".join(str(ordre).replace("’", "'").split()))
    nu = normaliser(texte).replace("-", " ")
    if len(nu) != len(texte) or re.search(r"\bdiscord\b", nu):
        return None
    debut = DEBUT.match(nu).end()
    fin = (m.start() if (m := FIN.search(nu)) else len(nu))
    for motif in MOTIFS:
        if (m := motif.fullmatch(nu, debut, fin)) and (prenom or re.search(rf"\b{CLAUDE}", nu[:m.start("quoi")]) and re.search(r"[ckg]l\w+[ -]?co(?:de?s?|at|te)\b", nu[:m.start("quoi")])):
            quoi = texte[m.start("quoi"):m.end("quoi")].lstrip("/@# ")  # « / » ouvrirait une commande chez Claude
            return _tourner(m.groupdict().get("verbe"), m["lien"], quoi)[:1000] if quoi.strip(" .!?,") else None
    return None
