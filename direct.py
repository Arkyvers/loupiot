"""Une réponse qui se dit pendant qu'elle s'écrit encore. Ici, seulement les mots : où une phrase peut respirer, ce qui est déjà parti chez la voix, et ce qu'il reste à dire une fois la réponse vérifiée."""
import re
import threading
import time
from collections import namedtuple

import humeur
from Workspace.assistant_local import normaliser

Idee = namedtuple("Idee", "texte ton apres", defaults=("",))  # apres : les mots suivants, quand la phrase continue. La voix les lit aussi, pour garder son élan, et s'arrête juste avant
COURTE, SEULE, GROUPE = 25, 12, 15  # lettres : une phrase plus courte se dit avec la suivante ; elle peut quand même partir seule ; un groupe de mots plus court attend
LENT = 20  # lettres par seconde : un cerveau qui écrit moins vite qu'elle ne parle la laisserait en plan au milieu de sa phrase
# On respire après une virgule, et devant ces mots-là. Jamais devant « où », « quand » ou « comme » : « je ne sais pas où » ne se coupe pas.
SOUFFLE = re.compile(r"(?<=[,;:])\s+|\s+(?=(?:mais|parce qu\w*|car|donc|puis|sauf|sinon|afin|puisqu\w*|lorsqu\w*|alors que|tandis que|même si|dès que|pour que|et (?:tu|il|elle|on|je|j['’]|ça|c['’]est|là|puis|surtout|aussi|même))\b)", re.I)
MOT, PONCTUATION = re.compile(r"[\w%€$°+=<>]+"), re.compile(r"[\s.,;:!?…»)]*")


def phrases(texte, ton=None):
    """(début, fin, humeur) de chaque phrase, la dernière peut-être encore à moitié écrite."""
    fin, sortie = 0, []
    for phrase, humeur_ici in humeur.placer(texte, ton):
        debut = texte.index(phrase, fin)
        fin = debut + len(phrase)
        sortie.append((debut, fin, humeur_ici))
    return sortie


def souffles(texte, debut, fin, ecrite=False):
    """(fin du groupe, reprise, mots suivants) à chaque endroit où cette phrase peut respirer. Il faut deux mots entiers après : ils disent si la suite promet quelque chose, et donnent l'élan à la voix."""
    connu = fin if ecrite else texte.rfind(" ", debut, fin)
    for m in SOUFFLE.finditer(texte, debut, fin):
        groupe, suite = texte[debut:m.start()].rstrip(" ,;:"), texte[m.end():max(connu, m.end())].split()
        if len(suite) >= 2 and len(groupe) >= GROUPE and groupe.count(" ") >= 2 and max(map(groupe.rfind, ",;:.!?…")) < .6 * len(groupe):  # une autre pause plus près : la voix s'y arrêterait, et avalerait les derniers mots (timbre.Pose.pause)
            yield debut + len(groupe), m.end(), suite


def apres(texte, dit):
    """Où reprendre dans ce texte après ces mots déjà dits, ou None s'il ne commence pas par eux. La ponctuation ne compte pas : « bleu, » est peut-être devenu « bleu. »"""
    mots, trouves = MOT.findall(dit), list(MOT.finditer(texte))
    if [normaliser(m) for m in mots] != [normaliser(m[0]) for m in trouves[:len(mots)]]:
        return None
    return PONCTUATION.match(texte, trouves[len(mots) - 1].end()).end() if mots else 0


class Reponse:
    """Les mots, de celui qui les écrit vers celle qui les dit. Rien ne part au-delà de `sur` : le reste peut encore changer."""
    fil, debut = None, 0.0  # qui la dit, et depuis quand

    def __init__(self, texte="", finie=True):
        self.texte, self.ton, self.sur, self.pris = texte, None, len(texte) if finie else 0, 0
        self.ecrite = self.finie = finie  # écrite : le cerveau a posé son dernier mot. finie : elle est vérifiée, plus rien ne changera
        self._entamee, self._avant, self._depuis = None, (0, None), None  # l'humeur de la phrase commencée ; ce qu'elles étaient avant la dernière idée ; le premier mot écrit
        self._nouveau = threading.Condition()

    def ecrire(self, texte, sur, ton, ecrite=False):
        """Le cerveau a écrit un peu plus."""
        with self._nouveau:
            self._depuis = self._depuis or time.monotonic()
            if not self.finie and texte.startswith(self.texte[:self.pris]):
                self.texte, self.sur, self.ton, self.ecrite = texte, max(sur, self.pris), ton, ecrite
                self._nouveau.notify_all()

    def _suivante(self, presse, seule=SEULE):
        """(la prochaine idée, où reprendre ensuite, l'humeur si sa phrase continue), ou None s'il faut attendre."""
        reste = [(max(a, self.pris), b, self._entamee if a < self.pris and self._entamee else ton) for a, b, ton in phrases(self.texte, self.ton) if b > self.pris]
        entieres = [p for p in (reste if self.ecrite else reste[:-1]) if p[1] <= self.sur]
        if entieres:
            debut, fin, ton = entieres[0]
            rang = 1
            while rang < len(entieres) and entieres[rang][2] == ton and fin - debut < COURTE and entieres[rang][1] - debut < 60:  # d'un seul élan, c'est plus naturel. Pas davantage : une longue phrase se ferait attendre
                fin, rang = entieres[rang][1], rang + 1
            if fin - debut >= seule or rang < len(entieres) or rang == len(reste) or reste[rang][2] != ton:  # sinon, la suivante s'écrit encore et se dira peut-être avec elle
                return Idee(self.texte[debut:fin], ton), fin, None
        if len(reste) > len(entieres) and presse() and len(self.texte) > LENT * (time.monotonic() - self._depuis):
            debut, (_, fin, ton) = reste[0][0], reste[len(entieres)]
            for bout, reprise, suite in reversed(list(souffles(self.texte, debut, fin, self.ecrite))):
                if bout <= self.sur:
                    return Idee(self.texte[debut:bout], ton, " ".join(suite[:3])), reprise, ton
        return None

    def prendre(self, presse=lambda: True, lasse=lambda: False):
        """La prochaine idée à dire. `presse()` : la voix va manquer de mots, un groupe suffit. None : plus rien, ou elle n'attend plus."""
        with self._nouveau:
            while not (trouvee := self._suivante(presse)):
                if self.finie or lasse():
                    return None
                self._nouveau.wait(.02)
            self._avant = self.pris, self._entamee
            idee, self.pris, self._entamee = trouvee
            return idee

    def prete(self):
        """Vrai si elle peut commencer à parler."""
        with self._nouveau:
            return bool(self._suivante(lambda: True))

    def premiere(self):
        """La première idée, une fois écrite en entier, même si elle peut encore changer : sa voix se prépare déjà."""
        with self._nouveau:
            sur, self.sur = self.sur, len(self.texte)
            trouvee, self.sur = self._suivante(lambda: False, COURTE), sur
            return trouvee and trouvee[0]

    def aussi(self, idee):
        """La voix n'a pas fait de pause : elle a dit les mots d'après dans la foulée."""
        with self._nouveau:
            place = PONCTUATION.match(self.texte, self.pris).end()
            if self.texte.startswith(idee.apres, place):
                self.pris = PONCTUATION.match(self.texte, place + len(idee.apres)).end()

    def rendre(self):
        """La voix est tombée en panne : cette idée reste à dire."""
        with self._nouveau:
            self.pris, self._entamee = self._avant

    def finir(self, texte):
        """La réponse vérifiée. Vrai si ce qui est déjà parti en est le début : la voix continue. Sinon, elle s'arrête au bout de sa phrase, ou de ce qui en est sûr."""
        with self._nouveau:
            place = apres(texte, self.texte[:self.pris])
            if place is None:
                fin = next((b for a, b, _ in phrases(self.texte, self.ton) if a < self.pris <= b), self.pris) if self._entamee else self.pris
                self.texte = self.texte[:fin if fin <= self.sur else self.pris]
            else:
                self.texte, self.ton, self.pris = texte, None, place
            self.sur, self.ecrite, self.finie = len(self.texte), True, True
            self._nouveau.notify_all()
            return place is not None

    def connu(self):
        """Ce qu'elle dit et va dire à coup sûr."""
        return self.texte[:self.sur]

    def reste(self):
        return self.texte[self.pris:]

    def plus_rien(self):
        """Vrai si l'idée qu'elle dit est la dernière."""
        return self.ecrite and not self.reste().strip()
