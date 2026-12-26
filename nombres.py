"""Écrit les nombres en lettres : la voix de Loupiot ne sait pas lire les chiffres."""
import re
import unicodedata

UNITES = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split()
DIZAINES = "vingt trente quarante cinquante soixante".split()
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
MESURES = {"km/h": "kilomètre par heure", "km": "kilomètre", "cm": "centimètre", "mm": "millimètre", "m": "mètre", "kg": "kilo", "g": "gramme", "Ko": "kilooctet", "Mo": "mégaoctet", "Go": "gigaoctet", "To": "téraoctet",
           "min": "minute", "ms": "milliseconde", "s": "seconde", "l": "litre", "L": "litre", "cl": "centilitre", "Hz": "hertz", "GHz": "gigahertz", "W": "watt", "kWh": "kilowattheure"}
FEMININS = r"heures?|minutes?|secondes?|personnes?|fois|semaines?|années?|journées?|pages?|étapes?|choses?|images?|vidéos?|chansons?|voix|fenêtres?|lumières?|tâches?|questions?|places?|parties?"


def lettres(n):
    if n < 20:
        return UNITES[n]
    if n < 100:
        d, u = divmod(n, 10)
        if d in (7, 9):
            d, u = d - 1, u + 10
        base = "quatre-vingt" if d == 8 else DIZAINES[d - 2]
        if not u:
            return base + "s" * (d == 8)
        return f"{base} et {UNITES[u]}" if u in (1, 11) and d < 8 else f"{base}-{UNITES[u]}"
    if n < 1000:
        c, r = divmod(n, 100)
        return ("" if c == 1 else UNITES[c] + " ") + "cent" + ("s" if c > 1 and not r else "") + (" " + lettres(r) if r else "")
    if n < 10**6:
        m, r = divmod(n, 1000)
        return ("" if m == 1 else re.sub(r"(vingt|cent)s$", r"\1", lettres(m)) + " ") + "mille" + (" " + lettres(r) if r else "")
    if n >= 10**12:
        return " ".join(UNITES[int(c)] for c in str(n))
    grand, nom = (10**9, "milliard") if n >= 10**9 else (10**6, "million")
    g, r = divmod(n, grand)
    return f"{lettres(g)} {nom}" + "s" * (g > 1) + (" " + lettres(r) if r else "")


def _entier(chiffres):
    """Les zéros du début s'entendent : 007."""
    zeros = len(chiffres) - len(chiffres.lstrip("0"))
    return " ".join(["zéro"] * zeros + ([lettres(int(chiffres))] if zeros < len(chiffres) else []))


def _decimal(texte):
    entier, _, reste = texte.partition(",")
    return _entier(entier) + (f" virgule {_entier(reste)}" if reste else "")


def _heure(m):
    h, mn = int(m[1]), int(m[2] or 0)
    return re.sub(r"\bun$", "une", lettres(h)) + (" heures" if h > 1 else " heure") + (" " + re.sub(r"\bun$", "une", lettres(mn)) if mn else "")


def _date(m):
    j, mois = int(m[1]), int(m[2])
    if not (1 <= j <= 31 and 1 <= mois <= 12):
        return m[0]
    return ("premier" if j == 1 else lettres(j)) + " " + MOIS[mois - 1] + (" " + lettres(int(m[3])) if m[3] else "")


def _euros(m):
    e, c = int(m[1]), int((m[2] or "").ljust(2, "0"))
    return lettres(e) + (" euros" if e > 1 else " euro") + (" " + lettres(c) if c else "")


def _mesure(m):
    premier, *suite = MESURES[m[2]].split(" ", 1)
    pluriel = "s" if float(m[1].replace(",", ".")) >= 2 and not premier.endswith("z") else ""
    nombre = _decimal(m[1])
    return " ".join([re.sub(r"\bun$", "une", nombre) if premier.endswith("nde") or premier == "minute" else nombre, premier + pluriel, *suite])


def _rang(m):
    n = int(m[1])
    if n == 1:
        return "première" if m[2] in ("re", "ère") else "premier"
    mot = re.sub(r"(vingt|cent)s$", r"\1", lettres(n))
    return (mot[:-1] + "vième" if mot.endswith("neuf") else mot + "uième" if mot.endswith("cinq") else mot.removesuffix("e") + "ième")


REGLES = [(re.compile(motif), faire) for motif, faire in (
    (r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))(?<!\d{4}.)(?<!\b0\d.)", ""),  # 1 200
    (r"\b0\d(?:[ .]\d\d){4}\b", lambda m: ", ".join(_entier(p) for p in re.split(r"[ .]", m[0]))),  # un téléphone
    (r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", _date),
    (r"\b([01]?\d|2[0-4]) ?[hH](?: ?([0-5]\d))?\b", _heure),
    (r"\b([01]?\d|2[0-3]):([0-5]\d)\b(?!:)", _heure),
    (r"\b(\d+)(?:,(\d\d?))? ?(?:€|euros?\b)", _euros),
    (r"(?<![\w,.])[-−](?=\d)", "moins "),
    (r"\b1 ?°C?(?!\w)", "un degré"),
    (r" ?°C?(?!\w)", " degrés"),
    (r" ?%", " pour cent"),
    (r"\b(\d+(?:,\d+)?) ?(" + "|".join(sorted(MESURES, key=len, reverse=True)) + r")\b(?!')", _mesure),
    (r"\b(\d+)(ers?|res?|ères?|èmes?|es?)\b", _rang),
    (r"(?<=\d)[-–](?=\d)", " à "),
    (r"\b(\d*1)(?= (?:" + FEMININS + r")\b)", lambda m: re.sub(r"\bun$", "une", lettres(int(m[1])))),
    (r"\b\d+,\d+\b(?!,)", lambda m: _decimal(m[0])),
    (r"(?<=\d)\.(?=\d)", " point "),
    (r"(?<=[^\W\d])(?=\d)|(?<=\d)(?=[^\W\d])", " "),
    (r"\d+", lambda m: _entier(m[0])),
)]


def dire(texte):
    if not any(c.isnumeric() for c in texte):
        return texte
    texte = "".join(unicodedata.normalize("NFKC", c).replace("⁄", " sur ") if c.isnumeric() else c for c in texte)
    for motif, faire in REGLES:
        texte = motif.sub(faire, texte)
    return texte
