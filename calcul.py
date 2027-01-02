"""Le calculateur de Rebelle. Lui choisit l'opération et l'écrit ; ici, le PC la fait, avec les unités. Il ne reçoit qu'un résultat : ce qu'il en pense et ce qu'il en dit restent à lui.

Rien de ce qu'il écrit n'est exécuté : la ligne est découpée en nombres, unités et signes connus, puis calculée par le petit lecteur ci-dessous. Un mot inconnu est ignoré, une opération impossible est refusée."""
import math
import re
import unicodedata

# Sept grandeurs : mètre, kilo, seconde, kelvin, ampère, euro, octet
M, KG, S, K, A, EURO, OCTET = (tuple(float(i == j) for j in range(7)) for i in range(7))
RIEN = (0.0,) * 7


def _fois(a, b, sens=1):
    return tuple(x + sens * y for x, y in zip(a, b))


N = _fois(_fois(M, KG), _fois(S, S), -1)
J = _fois(N, M)
W = _fois(J, S, -1)
V = _fois(W, A, -1)
M2, M3 = _fois(M, M), _fois(_fois(M, M), M)
UNITES = {}
for noms, facteur, sorte in (
    ("m mètre mètres", 1, M), ("km kilomètre kilomètres", 1e3, M), ("dm", .1, M), ("cm centimètre centimètres", .01, M), ("mm millimètre millimètres", 1e-3, M), ("µm micron microns", 1e-6, M), ("nm", 1e-9, M), ("pouce pouces po in", .0254, M), ("pied pieds ft", .3048, M), ("mile miles", 1609.344, M),
    ("al année-lumière années-lumière", 9.4607304725808e15, M), ("ua", 1.495978707e11, M),
    ("m2 m² mètre-carré mètres-carrés", 1, M2), ("cm2 cm²", 1e-4, M2), ("mm2 mm²", 1e-6, M2), ("km2 km²", 1e6, M2), ("ha hectare hectares", 1e4, M2),
    ("m3 m³ mètre-cube mètres-cubes", 1, M3), ("cm3 cm³ mL ml", 1e-6, M3), ("dm3 dm³ L l litre litres", 1e-3, M3), ("cL cl", 1e-5, M3), ("dL dl", 1e-4, M3), ("hL hl", .1, M3),
    ("kg kilo kilos kilogramme kilogrammes", 1, KG), ("g gramme grammes", 1e-3, KG), ("mg", 1e-6, KG), ("t tonne tonnes", 1e3, KG), ("s sec seconde secondes", 1, S), ("ms", 1e-3, S), ("min minute minutes", 60, S), ("h heure heures", 3600, S),
    ("j jour jours", 86400, S), ("semaine semaines", 604800, S), ("mois", 2629800, S), ("an ans année années", 31557600, S), ("K °C C° °K degré degrés", 1, K), ("A ampère ampères", 1, A), ("mA", 1e-3, A), ("V volt volts", 1, V), ("kV", 1e3, V), ("mV", 1e-3, V),
    ("ohm ohms Ω", 1, _fois(V, A, -1)), ("Ah", 3600, _fois(A, S)), ("mAh", 3.6, _fois(A, S)), ("J joule joules", 1, J), ("kJ", 1e3, J), ("MJ", 1e6, J), ("GJ", 1e9, J), ("Wh", 3600, J), ("kWh", 3.6e6, J), ("MWh", 3.6e9, J), ("GWh", 3.6e12, J), ("TWh", 3.6e15, J),
    ("cal", 4.184, J), ("kcal", 4184, J), ("W watt watts", 1, W), ("mW", 1e-3, W), ("kW", 1e3, W), ("MW", 1e6, W), ("GW", 1e9, W), ("ch cv", 735.49875, W), ("N newton newtons", 1, N), ("kN", 1e3, N), ("Pa", 1, _fois(N, M2, -1)), ("hPa mbar", 100, _fois(N, M2, -1)), ("kPa", 1e3, _fois(N, M2, -1)),
    ("MPa", 1e6, _fois(N, M2, -1)), ("bar bars", 1e5, _fois(N, M2, -1)), ("Hz", 1, _fois(RIEN, S, -1)), ("kHz", 1e3, _fois(RIEN, S, -1)), ("MHz", 1e6, _fois(RIEN, S, -1)), ("GHz", 1e9, _fois(RIEN, S, -1)),
    ("€ euro euros eur EUR", 1, EURO), ("centime centimes", .01, EURO), ("o octet octets B", 1, OCTET), ("Ko ko KB kB", 1e3, OCTET), ("Mo MB mégaoctet mégaoctets", 1e6, OCTET), ("Go GB gigaoctet gigaoctets", 1e9, OCTET), ("To TB", 1e12, OCTET),
    ("bit bits", .125, OCTET), ("kbit Kbit kb Kb", 125, OCTET), ("Mbit Mb mégabit mégabits", 1.25e5, OCTET), ("Gbit Gb gigabit gigabits", 1.25e8, OCTET), ("kbps", 125, _fois(OCTET, S, -1)), ("Mbps", 1.25e5, _fois(OCTET, S, -1)), ("Gbps", 1.25e8, _fois(OCTET, S, -1)), ("° deg", math.pi / 180, RIEN), ("rad", 1, RIEN),
):
    for nom in noms.split():
        UNITES[nom] = facteur, sorte
CONSTANTES = {"pi": math.pi, "π": math.pi}
FONCTIONS = {"sqrt": math.sqrt, "racine": math.sqrt, "ln": math.log, "log": math.log10, "log10": math.log10, "exp": math.exp, "sin": math.sin, "cos": math.cos, "tan": math.tan, "abs": abs}
MOTS = (r"divisé(?:e|s|es)? par", "/"), (r"multiplié(?:e|s|es)? par|fois", "*"), (r"\bplus\b", "+"), (r"\bmoins\b", "-"), (r"pour[ -]?cents?\b", "%")
SEPARES = (r"\bm[eè]tres? carr[eé]s?", "m²"), (r"\bm[eè]tres? cubes?", "m³"), (r"\bann[eé]es?[ -]lumi[eè]re", "al")
JETON = re.compile(r"\s*(?:(?P<nombre>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(?P<puissance>\*\*|\^)|(?P<signe>[-+*/()%=,;])|(?P<mot>[A-Za-zÀ-ÿµπΩ€°][\w°²³€-]*))")


def _jetons(ligne):
    t = ligne.replace("\u202f", " ").replace("\xa0", " ").replace("’", "'").replace("·", "*").replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-")
    for motif, signe in (*SEPARES, *MOTS):
        t = re.sub(motif, signe, t, flags=re.I)
    t = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", t)  # 41 860 000
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)  # 6,5
    t = re.sub(r"(?<=[\d)]) ?x ?(?=[\d(])", "*", t)  # 4 x 3
    jetons, ou = [], 0
    while ou < len(t.rstrip()):
        m = JETON.match(t, ou)
        if not m:
            raise ValueError("je ne lis pas cette opération")
        jetons.append((m.lastgroup, m[m.lastgroup]))
        ou = m.end()
    return jetons


CALENDRIER = {nom for nom, (_, sorte) in UNITES.items() if sorte == S and nom.startswith(("j", "sem", "mois", "an"))}


class _Lecteur:
    """Lit de gauche à droite, avec les priorités habituelles. Un nombre tient plus fort à son unité qu'au signe d'après : « 100 / 5 h » divise par cinq heures.
    `compte` : « 30 jours » ne vaut plus une durée mais trente fois. « 1,8 kWh * 30 jours » n'a de sens que comme cela."""
    def __init__(self, jetons, connus, compte=False):
        self.j, self.k, self.connus, self.compte = jetons, 0, connus, compte

    def taille(self, nom):
        return (1.0, RIEN) if self.compte and nom in CALENDRIER else UNITES[nom]

    def voir(self):
        return self.j[self.k] if self.k < len(self.j) else ("fin", "")

    def prendre(self):
        self.k += 1
        return self.j[self.k - 1]

    def somme(self):
        x, d = self.produit()
        while self.voir()[1] in ("+", "-") and self.voir()[0] == "signe":
            signe = self.prendre()[1]
            part = self.k
            y, e = self.produit()
            if self.j[self.k - 1][1] == "%" and not any(e) and self.k - part == 2:  # « 389 € - 35 % »
                y, e = x * y, d
            if any(abs(a - b) > 1e-9 for a, b in zip(d, e)):
                raise ValueError("on n'additionne pas deux choses différentes")
            x += y if signe == "+" else -y
        return x, d

    def produit(self):
        x, d = self.puissance()
        while True:
            sorte, v = self.voir()
            if sorte == "signe" and v in "*/":
                self.prendre()
                y, e = self.puissance()
                x, d = (x * y, _fois(d, e)) if v == "*" else (x / y, _fois(d, e, -1))
            elif sorte == "signe" and v == "(" or sorte in ("nombre", "mot"):  # « 2 (3 + 4) », « 3 kg m »
                y, e = self.puissance()
                x, d = x * y, _fois(d, e)
            else:
                return x, d

    def puissance(self):
        x, d = self.valeur()
        if self.voir()[0] == "puissance":
            self.prendre()
            n, e = self.puissance()
            if any(e) or abs(n) > 400:
                raise ValueError("cette puissance est impossible")
            return float(x) ** n, tuple(a * n for a in d)
        return x, d

    def valeur(self):
        sorte, v = self.prendre() if self.k < len(self.j) else ("fin", "")
        if sorte == "signe" and v in "+-":
            x, d = self.puissance()
            return (-x if v == "-" else x), d
        if sorte == "signe" and v == "(":
            x, d = self.somme()
            if self.voir()[1] != ")":
                raise ValueError("il manque une parenthèse")
            self.prendre()
        elif sorte == "nombre":
            x, d = float(v), RIEN
        elif sorte == "mot":
            return self.mot(v)
        else:
            raise ValueError("l'opération s'arrête au milieu")
        if self.voir()[1] == "%":
            self.prendre()
            return x / 100, d
        sens = 1
        while self.unite():  # « 200 Mbit/s » est une seule chose, même après un signe « divisé »
            f, e = self.taille(self.prendre()[1])
            if self.voir()[0] == "puissance" and self.j[self.k + 1:self.k + 2] and self.j[self.k + 1][0] == "nombre":  # « 9,81 m/s^2 »
                self.prendre()
                n = float(self.prendre()[1])
                f, e = f ** n, tuple(a * n for a in e)
            x, d = x * f ** sens, _fois(d, e, sens)
            if self.voir() != ("signe", "/") or not self.unite(1):
                break
            self.prendre()
            sens = -1
        return x, d

    def unite(self, apres=0):
        sorte, v = self.j[self.k + apres] if self.k + apres < len(self.j) else ("fin", "")
        return sorte == "mot" and v in UNITES and _cle(v) not in self.connus

    def mot(self, v):
        if v.lower() in FONCTIONS and self.voir()[1] == "(":
            self.prendre()
            x, d = self.somme()
            if self.voir()[1] != ")":
                raise ValueError("il manque une parenthèse")
            self.prendre()
            f = FONCTIONS[v.lower()]
            if f is math.sqrt:
                return f(x), tuple(a / 2 for a in d)
            if any(d) and f is not abs:
                raise ValueError("cette fonction veut un nombre sans unité")
            return f(x), d
        if _cle(v) in self.connus:
            if self.connus[_cle(v)][self.compte] is None:
                raise ValueError(f"« {v} » ne se calcule pas")
            return self.connus[_cle(v)][self.compte]
        if v.lower() in CONSTANTES:
            return CONSTANTES[v.lower()], RIEN
        if v in UNITES:
            return self.taille(v)
        if self.voir()[0] in ("nombre", "mot", "fin") or self.voir()[1] in (")", "/", "*", "+", "-", "%"):  # « 3 personnes », « 12 parties » : un mot qui ne compte pas
            return 1.0, RIEN
        raise ValueError(f"je ne connais pas « {v} »")


def _cle(nom):
    return re.sub(r"\W+", "_", "".join(c for c in unicodedata.normalize("NFD", nom.lower()) if unicodedata.category(c) != "Mn")).strip("_")


def nombre(x, chiffres=4):
    """Comme on l'écrit : quatre chiffres utiles, des espaces, une virgule."""
    if x and not 1e-4 <= abs(x) < 1e15:
        a, _, b = f"{x:.3e}".partition("e")
        return f"{a.rstrip('0').rstrip('.').replace('.', ',')} x 10^{int(b)}"
    apres = max(0, chiffres - 1 - math.floor(math.log10(abs(x)))) if x else 0
    dit = f"{x:,.{min(apres, 8)}f}".replace(",", " ").replace(".", ",")
    return dit.rstrip("0").rstrip(",") if "," in dit else dit


MONTRER = {  # comment se dit chaque grandeur : (unité, à partir de combien), de la plus grande à la plus petite
    M: (("km", 1e3), ("m", 1), ("cm", .01), ("mm", 0)), M2: (("km²", 1e6), ("m²", .01), ("cm²", 0)), M3: (("m³", 1), ("L", 1e-3), ("mL", 0)), KG: (("t", 1e4), ("kg", 1), ("g", 0)), J: (("kWh", 3.6e4), ("J", 0)), W: (("kW", 1e4), ("W", 0)),
    OCTET: (("To", 1e12), ("Go", 1e9), ("Mo", 1e6), ("Ko", 0)), _fois(OCTET, S, -1): (("Mo/s", 1e6), ("Ko/s", 0)), _fois(M, S, -1): (("km/h", 0),), A: (("A", 0),), V: (("V", 0),), N: (("N", 0),), K: (("°C", 0),), _fois(A, S): (("Ah", 0),),
    _fois(N, M2, -1): (("bar", 1e4), ("Pa", 0)), _fois(EURO, J, -1): (("€/kWh", 0),), _fois(M3, S, -1): (("m³/h", 0),), _fois(KG, M3, -1): (("kg/m³", 0),), _fois(W, M2, -1): (("W/m²", 0),)}


def _facteur(unite):
    f, d = 1.0, RIEN
    for k, bout in enumerate(unite.split("/")):
        g, e = UNITES[bout]
        f, d = (f * g, _fois(d, e)) if not k else (f / g, _fois(d, e, -1))
    return f, d


def duree(s):
    """« 1 h 20 min », et sa valeur dans l'unité d'à côté : le même temps se dit de deux façons."""
    for unite, mini in (("ans", 31557600 * 2), ("jours", 86400 * 2), ("h", 3600), ("min", 60), ("s", 0)):
        if s >= mini:
            break
    f = UNITES[unite][0]
    dit = f"{nombre(s / f)} {unite}"
    if unite == "h" and (m := round(s / 60)) % 60:
        dit += f", soit {m // 60} h {m % 60:02} min"
    return dit + (f", soit {nombre(s / 60)} min" if unite == "h" and s < 36000 else f", soit {nombre(s)} s" if unite == "min" else "")


def dire(x, d, voulu=None):
    """Le résultat dans l'unité demandée, ou dans celle qu'on emploie tous les jours."""
    if voulu and (f := _facteur(voulu)) and all(abs(a - b) < 1e-9 for a, b in zip(f[1], d)):
        return f"{nombre(x / f[0])} {voulu}"
    if all(abs(a) < 1e-9 for a in d):
        return nombre(x)
    if d == EURO:
        return f"{x:,.2f} €".replace(",", " ").replace(".", ",")
    if d == S:
        return duree(x) if x >= 0 else f"{nombre(x)} s"
    for sorte, choix in MONTRER.items():
        if all(abs(a - b) < 1e-9 for a, b in zip(sorte, d)):
            unite = next(u for u, mini in choix if abs(x) >= mini)
            return f"{nombre(x / _facteur(unite)[0])} {unite}"
    return f"{nombre(x)} " + "·".join(f"{u}^{n:g}" if n != 1 else u for u, n in zip(("m", "kg", "s", "K", "A", "€", "o"), d) if abs(n) > 1e-9)


def calculer(ligne, connus=None):
    """« prix = 54 kWh * 0,25 €/kWh » : (« prix », « 13,50 € »). `connus` garde chaque résultat sous son nom, pour la ligne suivante. ValueError si elle ne se calcule pas."""
    connus = {} if connus is None else connus
    nom, signe, droite = ligne.partition("=")
    if not signe or not re.search(r"\w", droite):
        nom, droite = "résultat", nom
    droite = droite.split("=")[0]  # « 4 * 3 = 12 » : il a voulu donner le résultat lui-même, on ne lit que l'opération
    voulu = re.search(r"(?:\ben|\bin|->|→)\s*([\w°²³€/]+)\s*$", droite)
    if voulu:
        droite = droite[:voulu.start()]
        voulu = voulu[1] if all(u in UNITES for u in voulu[1].split("/")) else None
    jetons, lus, pourquoi = _jetons(droite), [None, None], "cette opération ne se calcule pas"
    if not any(sorte == "nombre" or _cle(v) in connus for sorte, v in jetons):
        raise ValueError("il n'y a rien à calculer")
    for compte in (False, True):
        try:
            lecteur = _Lecteur(jetons, connus, compte)
            x, d = lecteur.somme()
            if lecteur.k == len(jetons) and not isinstance(x, complex) and math.isfinite(x):
                lus[compte] = x, d
        except ValueError as e:
            pourquoi = str(e)
        except (ZeroDivisionError, OverflowError, RecursionError, IndexError):
            continue
    bons = [lu for lu in lus if lu and connue(lu[1])] or [lu for lu in lus if lu]
    if not bons:
        raise ValueError(pourquoi)
    connus[_cle(nom)] = tuple(lu or bons[0] for lu in lus)
    return nom.strip(), dire(*bons[0], voulu)


def connue(d):
    """Cela mesure-t-il quelque chose qui a un nom ? Des secondes d'euros, non."""
    return any(all(abs(a - b) < 1e-9 for a, b in zip(d, sorte)) for sorte in (RIEN, EURO, S, *MONTRER, *(e for _, e in UNITES.values())))


_HEURE = r"(\d{1,2}) ?(?:h|heures?)(?: ?(\d{2}))?"
_ENTRE = re.compile(rf"\b(?:de|entre) {_HEURE} (?:a|et|jusqu'a) {_HEURE}\b")


def entre(question):
    """« de 23 h 40 à 7 h 15 » : « durée = 7 h 35 min », en passant minuit s'il le faut. None s'il y a autre chose à compter."""
    nue = "".join(c for c in unicodedata.normalize("NFD", question.lower().replace("’", "'")) if unicodedata.category(c) != "Mn").replace("minuit", "0 h").replace("midi", "12 h")
    m = _ENTRE.search(nue)
    if not m or re.search(r"\d", nue[:m.start()] + nue[m.end():]):
        return None
    debut, fin = (int(m[k]) * 60 + int(m[k + 1] or 0) for k in (1, 3))
    minutes = (fin - debut) % 1440
    return f"durée = {minutes // 60} h {minutes % 60:02} min, soit {nombre(minutes / 60)} h"


DEMANDE = re.compile(r"^(?:(?:dis moi|calcule|combien (?:ca )?f(?:ont|ait)|ca fait combien|c'est quoi|c'est combien|quel est le resultat de) )*(.+?)(?:,? (?:ca (?:fait|donne)(?: combien| quoi)?|egale? combien|s'il te plait))*$")


def directe(question):
    """« 17 fois 23 plus 489 divisé par 3, ça fait combien ? » : l'opération toute seule s'il n'y a qu'elle dans la question, sinon None. Les priorités sont celles du calcul écrit."""
    nue = "".join(c for c in unicodedata.normalize("NFD", question.lower().replace("’", "'").replace("-", " ").strip(" ?!.")) if unicodedata.category(c) != "Mn")
    if not (m := DEMANDE.match(nue)):
        return None
    op = re.sub(r"\bdivisee?s? par\b", "/", re.sub(r"\bmultipliee?s? par\b|\bfois\b", "*", re.sub(r"\bplus\b", "+", re.sub(r"\bmoins\b", "-", re.sub(r"\bpour ?cents? de\b|% de\b", "% *", m[1])))))
    op = re.sub(r"\bracine(?: carree)?(?: de)? (\d[\d ,.]*)", r"sqrt(\1)", re.sub(r"\b(?:puissance|exposant)\b", "^", re.sub(r"\bpour ?cents?\b", "%", op))).strip(" ,")
    return op if re.fullmatch(r"(?:sqrt|[\d\s.,+*/^()%-])+", op) and re.search(r"\d.*[+*/^%-].*\d|sqrt", op) else None
