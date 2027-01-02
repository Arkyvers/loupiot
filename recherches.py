"""Chercher pendant qu'il fait autre chose : « trouve-moi le meilleur prix de Hades », « renseigne-toi sur les serres ».
Deux sources qui l'autorisent : CheapShark pour les jeux PC (API publique et gratuite, à condition de passer par ses liens ; conditions lues le 02/01/2027) et Wikipédia. Chaque prix vient de la réponse reçue, avec son lien, jamais du cerveau.
Les boutiques et Google interdisent qu'un programme lise leurs pages : pour le reste, des comparateurs s'ouvrent et l'utilisateur lit lui-même."""
import difflib
import json
import re
import urllib.request
from urllib.parse import quote, urlencode

import enchainer
from Workspace.assistant_local import normaliser

AGENT = "assistant-local"  # CheapShark et Wikipédia veulent un nom ; comme pour la météo, rien qui dise qui demande
CHEAPSHARK, WIKIPEDIA = "https://www.cheapshark.com/api/1.0/", "https://fr.wikipedia.org/w/api.php?"
COMPARATEURS = {"idealo": "https://www.idealo.fr/prechcat.html?q={}", "leDénicheur": "https://ledenicheur.fr/search?search={}"}

_POLI = r"(?:(?:est ce que )?(?:tu (?:peux|pourrais|veux)|peux tu|pourrais tu) |(?:je (?:veux|voudrais)|j'aimerais) que tu |va |vas y )?(?:me |m'|te |t')?"
_CHERCHE = rf"{_POLI}(?:trouve[rsz]?|cherche[rsz]?|recherche[rsz]?|compare[rsz]?)(?: moi)?"
_VERBE = rf"(?:{_CHERCHE}|{_POLI}(?:regarde[rsz]?|verifie[rsz]?|donne[rsz]?|dis|dire)(?: moi)?|c'est quoi|c'est|quel(?:s|les?)? (?:est|sont)|tu connais|je (?:veux|voudrais|cherche)|j'aimerais(?: avoir| savoir| connaitre)?|il me faut)"
_MEILLEUR = r"(?:(?:le |les )?(?:meilleurs?|plus (?:petits?|bas|faibles?)) (?:prix|tarifs?|offres?)|(?:le )?prix (?:le )?(?:moins cher|plus (?:bas|petit))|le moins cher)(?: possibles?)?"
_DE, _QUE = r"(?:de |d'|du |des |pour |sur )", r"(?:est ce (?:que |qu'))?"
_CHER = r"(?:(?:au|pour le|le) )?(?:moins chere?s?|meilleur prix|prix le plus bas)(?: possible)?"
_PROMO = r"(?:promos?|promotions?|reductions?|soldes?)"
PRIX = [re.compile(motif) for motif in (
    rf"(?:{_VERBE} )?(?:ou (?:est|se trouve|trouver) )?{_MEILLEUR} (?P<quoi>{_DE}.+)",
    rf"{_CHERCHE} (?P<quoi>.+?) (?:au (?:meilleur|plus bas) (?:prix|tarif)|au prix le plus bas|(?:au|pour le|le) moins cher(?: possible)?)",
    rf"(?:{_VERBE} )?(?:ou|a quel endroit|sur quel site|chez qui) {_QUE}(?:je peux |on peut |peut on |puis je )?(?:acheter|trouver|avoir|prendre|commander|achete|trouve) (?P<quoi>.+?) {_CHER}",
    rf"(?:{_VERBE} )?(?:ou|sur quel site|chez qui) {_QUE}(?P<quoi>.+?) (?:est(?: il| elle)?|coute) (?:le |la )?moins chere?",
    rf"{_CHERCHE} (?:les |le |des )?(?:prix|tarifs?|offres?|{_PROMO}) (?P<quoi>{_DE}.+)",
    rf"{_QUE}(?:il y a|y a t il|y a|tu as vu|t'as vu) (?:une |des )?{_PROMO} (?P<quoi>(?:pour |sur ).+)",
    rf"{_QUE}(?P<quoi>.+?) (?:est|sont)(?: il| elle)? en {_PROMO}",
    rf"(?:{_VERBE} )?(?:(?:c'est )?combien (?:coute |vaut |est |pour )?|(?:c'est )?(?:le prix|combien) (?=de |d'|du ))(?P<quoi>(?:le |du )jeu .+|.+ sur (?:steam|pc|gog|epic(?: games)?))")]
SUJET = re.compile(rf"(?:{_POLI}(?:renseigne[rsz]?|documente[rsz]?|informe[rsz]?)(?: toi)?|{_POLI}(?:fais|faire|lance[rsz]?)(?: moi)? (?:une |des |quelques |ta |tes )?(?:petites? )?recherches?"
                   rf"|{_CHERCHE} (?:des |les |quelques |plus d'|toutes les )?(?:infos?|informations?|renseignements?)|{_POLI}(?:fais|faire)(?: moi)? (?:un |le )?(?:petit )?(?:topo|resume|dossier|expose|point))"
                   r" (?:sur|concernant|(?:a propos|au sujet) (?:de la|de l'|du|des|de|d'))(?P<quoi> .+|(?<=')\S.+)")
# Ce qui suit la demande : il travaille en fond de toute façon
FIN = re.compile(r"(?:(?: et| puis|,)* (?:(?:tu )?(?:me |m')?(?:dis|previens|avertis|appelles?|reviens|diras|previendras|fais(?: moi)? signe)(?: moi| vers moi)?(?: le| ca)?(?: (?:quand|des que|lorsque|une fois que?|si) .+)?|pendant (?:que .+|ce temps(?: la)?)"
                 r"|en (?:arriere plan|fond|attendant|ce moment|ligne)|quand tu (?:peux|as|auras)(?: .+)?|tranquillement|actuellement|aujourd'hui|sur (?:internet|le net|le web)|s'il te plait|stp|svp|pour moi|du moment|merci))+$")
BOUTIQUE = re.compile(r" (?:sur|chez) (?:steam|pc|mon pc|gog|epic(?: games)?|ordinateur)$")
ARTICLES = re.compile(r"^(?:(?:du|des|de la|de|le|la|les|un|une|pour|sur) |de l'|d'|l')+")
UN_OBJET = re.compile(r"^(?:(?:de |pour |sur )?(?:une?|des) |d'une? )")  # « une table » n'est pas le jeu qui s'appelle « Table »
# Un programme ne sait pas comparer ceux-là, et les comparateurs d'objets non plus
AILLEURS = re.compile(r"\b(?:vols?|avions?|billets?|hotels?|trains?|voyages?|locations?|appart\w*|maisons?|loyers?|essence|gasoil|diesel|carburants?|electricite|gaz|assurances?|forfaits?|restos?|restaurants?|bitcoins?|cryptos?|ethereum|bourse|actions?|immobilier|courses|permis|coiffeurs?|garages?)\b")
FLOU = re.compile(r"^(?:(?:ma|mon|mes|ta|ton|tes|sa|son|ses|notre|nos|votre|vos|leurs?|ce|cet|cette|ces|ca|cela|moi|toi|lui|elle|eux|nous|comment|pourquoi|si|quand|ou|qui|que|quoi|l'ecran|tout|rien|celui|celle)\b|(?:la page|la fenetre|le pc)$)")
DU_JOUR = re.compile(r"\b(?:hier|aujourd'hui|ce soir|ce matin|demain|cette semaine|derni(?:er|ere)s?|actu\w*|meteo|horaires?|programme)\b")  # Wikipédia ne sait pas ce qui se passe aujourd'hui

SIGLES = {"gta": "grand theft auto", "rdr": "red dead redemption", "cod": "call of duty", "bf": "battlefield", "ff": "final fantasy", "kcd": "kingdom come deliverance", "bg": "baldur's gate", "ac": "assassin's creed",
          "re": "resident evil", "mgs": "metal gear solid", "nfs": "need for speed", "mk": "mortal kombat", "dbd": "dead by daylight", "tlou": "the last of us", "civ": "civilization"}
EN_PLUS = re.compile(r"\b(?:credits?|coins?|points|tokens|gems|soundtrack|ost|art ?book|dlc|packs?|pass|expansion|upgrade|skins?|bundle|demo|vr)\b")  # ce qui s'ajoute au jeu n'est pas le jeu
CHIFFRES = {"deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8", "neuf": "9", "dix": "10"}
ROMAINS = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9"}


def comprendre(ordre):
    """(genre, ce qu'il cherche), ou None. Genres : « jeu » (il l'a dit), « prix » (peut-être un jeu), « objet », « sujet »."""
    dit = " ".join(re.sub(r"[;:!?.…]+(?= |$)", " ", normaliser(ordre).replace("-", " ").replace(",", " ")).split())
    dit = re.sub(r"^(?:(?:salut|bonjour|bon|ok|alors|euh|allez|et|dis|s'il te plait|nova) )+(?!moi\b)", "", dit)
    dit = FIN.sub("", dit)
    if len(dit) > 160:
        return None
    if m := SUJET.fullmatch(dit):
        quoi = m["quoi"].strip()
        return None if FLOU.match(quoi) or DU_JOUR.search(quoi) or _deux_demandes(quoi) else ("sujet", _ses_mots(ARTICLES.sub("", quoi), ordre))
    if not (m := next(filter(None, (motif.fullmatch(dit) for motif in PRIX)), None)):
        return None
    quoi, steam = BOUTIQUE.subn("", m["quoi"].strip())
    objet, quoi = UN_OBJET.match(quoi), ARTICLES.sub("", quoi)
    quoi, jeu = re.subn(r"^jeux? (?:video )?", "", quoi)
    if not quoi or len(quoi.split()) > 9 or FLOU.match(quoi) or AILLEURS.search(quoi) or _deux_demandes(quoi):
        return None
    return "jeu" if jeu or steam else "objet" if objet else "prix", _ses_mots(quoi, ordre)


def _deux_demandes(quoi):
    """« … de Hades et mets de la musique » : la phrase se coupe d'abord (enchainer.py)."""
    return any(enchainer.COMMENCE.match(suite) for suite in re.split(r" (?:et|puis|ensuite) ", quoi)[1:])


def _ses_mots(quoi, ordre):
    """Ce qu'il cherche, avec ses accents et ses majuscules : c'est ce qui s'affichera."""
    mots, n = re.split(r"[\s-]+", ordre.strip()), len(quoi.split())
    for i in range(len(mots) - n + 1):
        brut = " ".join(mots[i:i + n]).strip(" .,;:!?…")
        if normaliser(brut).endswith(quoi):
            return brut[-len(quoi):] if len(normaliser(brut)) == len(brut) else quoi
    return quoi


def _lire(adresse):
    with urllib.request.urlopen(urllib.request.Request(adresse, headers={"User-Agent": AGENT}), timeout=12) as reponse:
        return json.load(reponse)


def _somme(x, mot=" $"):
    return f"{float(x):.2f}".removesuffix(".00").replace(".", ",") + mot


def _nom(titre):
    """Le même nom, quelle que soit la façon de l'écrire : « GTA cinq », « GTA 5 » et « Grand Theft Auto V »."""
    mots = re.sub(r"[^a-z0-9' ]", " ", re.sub(r"\b([a-z]{2,4})(\d)\b", r"\1 \2", normaliser(titre))).split()
    return " ".join(SIGLES.get(m, m) if k == 0 else CHIFFRES.get(m, ROMAINS.get(m, m)) for k, m in enumerate(mots)).replace("'", "")


def _ressemble(voulu, titre):
    """De 0 à 1. Le nom exact d'abord, puis le titre qui le contient en entier (« skyrim »), le plus court des deux."""
    a, b = _nom(voulu), _nom(titre)
    proche = difflib.SequenceMatcher(None, a, b).ratio()
    note = 1 if a == b else .9 + proche / 20 if b.startswith(a + " ") else .8 + proche / 20 if f" {a} " in f" {b} " else proche * .9
    return note - .15 * bool(EN_PLUS.search(b) and not EN_PLUS.search(a))


def _jeu(quoi):
    """Le jeu que les boutiques connaissent sous ce nom, ou None."""
    mots = _nom(quoi).split()
    romain = {v: k for k, v in ROMAINS.items()}
    trouves = {}
    for essai in dict.fromkeys((" ".join(mots), " ".join(romain.get(m, m) if k else m for k, m in enumerate(mots)), quoi)):
        trouves |= {j["gameID"]: j for j in _lire(CHEAPSHARK + "games?" + urlencode({"title": essai, "limit": 40}))}
        if any(_nom(j["external"]) == _nom(quoi) for j in trouves.values()):
            break
    jeu = max(trouves.values(), key=lambda j: _ressemble(quoi, j["external"]), default=None)
    return jeu if jeu and _ressemble(quoi, jeu["external"]) > .72 else None


def prix(quoi):
    """{titre, liens, dit} avec les offres du moment, de la moins chère à la plus chère. None si ce n'est pas un jeu en vente."""
    if not (jeu := _jeu(quoi)):
        return None
    fiche, magasins = _lire(CHEAPSHARK + "games?" + urlencode({"id": jeu["gameID"]})), {m["storeID"]: m["storeName"] for m in _lire(CHEAPSHARK + "stores")}
    offres = sorted(fiche.get("deals") or [], key=lambda o: float(o["price"]))[:5]
    if not offres:
        return None
    nom, liens, premiere = fiche["info"]["title"], [], offres[0]
    nom = nom.title() if nom.isupper() and " " in nom else nom  # « ELDEN RING » se dit mal
    for o in offres:
        remise = float(o.get("savings") or 0) >= 1
        liens.append({"titre": f"{magasins.get(o['storeID'], 'Boutique')} : " + ("gratuit" if not float(o["price"]) else _somme(o["price"])) + (f" au lieu de {_somme(o['retailPrice'])}" if remise else ""),
                      "source": "CheapShark, prix en dollars", "lien": "https://www.cheapshark.com/redirect?dealID=" + quote(o["dealID"], safe="%")})
    somme, bas = float(premiere["price"]), float((fiche.get("cheapestPriceEver") or {}).get("price") or 0)
    dit = f"{nom} est " + ("gratuit" if not somme else f"à {_somme(somme, ' dollars')}") + f" chez {magasins.get(premiere['storeID'], 'une boutique')}"
    dit += f", au lieu de {_somme(premiere['retailPrice'])[:-2]}." if float(premiere.get("savings") or 0) >= 1 else "."
    if somme and bas:
        dit += " C'est son prix le plus bas." if somme <= bas + .01 else f" Il est déjà descendu à {_somme(bas)[:-2]}."
    return {"titre": nom, "liens": liens, "dit": dit}


def comparateurs(quoi):
    return [{"titre": f"{quoi[:1].upper() + quoi[1:]}, sur {nom}", "source": "Comparateur de prix", "lien": adresse.format(quote(quoi))} for nom, adresse in COMPARATEURS.items()]


def sujet(quoi):
    """{titre, liens, texte} : le début des trois pages de Wikipédia les plus proches. None s'il n'y en a pas."""
    pages = _lire(WIKIPEDIA + urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": quoi, "gsrlimit": 4, "prop": "extracts|info|pageprops", "ppprop": "disambiguation", "exintro": 1, "explaintext": 1, "exlimit": 4, "inprop": "url"})).get("query", {}).get("pages", {})
    meme = lambda titre: normaliser(titre).split(" (")[0].rstrip("sx") == normaliser(quoi).rstrip("sx")  # « les serres » : la page « Serre » avant « Michel Serres »
    pages = sorted((p for p in pages.values() if p.get("extract") and "pageprops" not in p), key=lambda p: (not meme(p["title"]), p.get("index", 9)))[:3]  # une page d'homonymes ne dit rien
    if not pages:
        return None
    return {"titre": quoi[:1].upper() + quoi[1:], "liens": [{"titre": p["title"], "source": "Wikipédia", "lien": p["fullurl"]} for p in pages], "texte": "\n\n".join(f"{p['title']} : {p['extract'][:1800]}" for p in pages)}
