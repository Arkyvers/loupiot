"""Les petites fenêtres de JARVIS. Elles sortent des yeux, s'en détachent et se posent où l'on veut.
Programme à part : il reçoit une ligne JSON par carte sur son entrée, et rend une ligne JSON par geste d'Untel."""
import ctypes
import json
import math
import os
import random
import sys
import threading
import time
import traceback
import unicodedata

from PyQt6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QDesktopServices, QFont, QFontMetrics, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PyQt6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSystemTrayIcon, QVBoxLayout, QWidget

try:  # module facultatif : sans lui, la vidéo s'ouvre dans le navigateur ou sur la télé
    from PyQt6.QtWebEngineCore import QWebEngineSettings
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # sinon numpy réserve ici 30 Mo par cœur du processeur, pour des calculs qu'on ne fait pas
import bruits
import logo

MARGE, HAUT, TETE = 28, 7, 46
LARGEURS = {"video": 520, "images": 520, "etapes": 460, "comparatif": 500, "minuteur": 330, "texte": 460, "secret": 440, "comptes": 460, "fenetre": 480, "reveil": 380, "fiche": 540, "jauges": 420, "guide": 560, "liens": 520, "telephone": 520}
LUEURS = {"video": "#ff6e6e", "images": "#be82ff", "etapes": "#5abeff", "comparatif": "#6eeba0", "minuteur": "#ffbe46", "texte": "#5abeff", "secret": "#ffbe46", "comptes": "#5abeff", "reveil": "#ffbe46", "fiche": "#5abeff", "jauges": "#6eeba0", "guide": "#be82ff", "liens": "#5abeff", "fenetre": "#5abeff", "telephone": "#5abeff"}
STYLE = """* { color: white; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 14px; background: transparent; }
QPushButton { background: #1f1f23; border-radius: 17px; padding: 8px 16px; font-weight: 600; } QPushButton:hover { background: #38383f; } QPushButton:pressed { background: #505058; }
QPushButton:focus { border: 2px solid #5abeff; } QPushButton#clair { background: white; color: black; } QPushButton#clair:hover { background: #dcdce2; }
QPushButton#rond { border-radius: 14px; padding: 0; font-size: 13px; } QLabel#titre { font-size: 18px; font-weight: 600; } QLabel#doux { color: #a8a8b0; font-size: 13px; }
QLabel#temps { font-size: 46px; font-weight: 600; } QLabel#nom { font-size: 17px; font-weight: 600; }
QPushButton#etape { text-align: left; border-radius: 16px; padding: 12px 14px; background: #111113; color: #a8a8b0; font-weight: 400; } QPushButton#etape[etat="la"] { background: #1c3040; color: white; } QPushButton#etape[etat="fait"] { color: #6eeba0; }
QWidget#colonne { background: #131316; border-radius: 18px; } QWidget#choix { background: #13281c; border: 2px solid #6eeba0; border-radius: 18px; }
QLabel#moi { background: #1c3040; border-radius: 18px; padding: 10px 15px; } QLabel#lui { background: #161619; border-radius: 18px; padding: 10px 15px; } QLabel#autre { color: #a8a8b0; font-size: 12px; }
QPlainTextEdit, QLineEdit { background: #161619; border: 2px solid #161619; border-radius: 20px; padding: 8px 14px; selection-background-color: #2b6c99; } QPlainTextEdit:focus, QLineEdit:focus { border-color: #5abeff; }
QPlainTextEdit#detail { font-family: Consolas; font-size: 12px; background: black; border-color: black; border-radius: 12px; } QWidget#accord { background: #1d1810; border: 2px solid #ffbe46; border-radius: 20px; }
QPlainTextEdit#detail:focus { border-color: #38383f; } QLabel#gris { color: #a8a8b0; font-size: 12px; } QLabel#section { color: #be82ff; font-size: 12px; font-weight: 600; } QPushButton#lien { text-align: left; border-radius: 16px; padding: 11px 14px; background: #131316; font-weight: 400; } QPushButton#lien:hover { background: #26262c; } QPushButton#eteint { color: #8d8d96; background: #131316; } QPushButton#coupe { color: #ff8a80; background: #2a1616; } QPushButton#envoi { background: white; color: black; border-radius: 20px; padding: 0; font-size: 19px; } QPushButton#envoi:hover { background: #dcdce2; }
QScrollArea { border: none; } QScrollBar:vertical { width: 6px; } QScrollBar::handle:vertical { background: #38383f; border-radius: 3px; min-height: 30px; } QScrollBar::add-line, QScrollBar::sub-line { height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: black; }
QSlider { min-height: 26px; } QSlider::groove:horizontal { height: 7px; border-radius: 3px; background: #26262c; } QSlider::sub-page:horizontal { height: 7px; border-radius: 3px; background: #6eeba0; }
QSlider::handle:horizontal { width: 22px; height: 22px; margin: -8px 0; border-radius: 11px; background: white; } QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { background: #bfe3ff; }
QMenu { background: black; border: 1px solid #38383f; border-radius: 18px; padding: 7px; } QMenu::item { border-radius: 12px; padding: 9px 20px; } QMenu::item:selected { background: #26262c; }"""


def animations_permises():
    """« Afficher les animations » dans les réglages de Windows : certains les coupent, parce qu'elles leur donnent le tournis."""
    oui = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(oui), 0)
    return bool(oui.value)


def main_appuyee():
    """Le bouton de la souris est-il vraiment enfoncé ? Pendant que Windows déplace une fenêtre, Qt ne le voit plus."""
    u = ctypes.windll.user32
    return bool(u.GetAsyncKeyState(2 if u.GetSystemMetrics(23) else 1) & 0x8000)  # 23 : souris de gaucher


_lieu = None  # le coin de l'écran où sont ses yeux


def son_ecran():
    """L'écran où sont ses yeux : ce qu'il ouvre s'ouvre là."""
    return next((e for e in QApplication.screens() if [e.geometry().x(), e.geometry().y()] == _lieu), QApplication.primaryScreen())


def cote(widget):
    """D'où vient son bruit : de -1, tout à gauche de l'écran, à 1."""
    ecran = (widget.screen() or son_ecran()).geometry()
    x = widget.mapToGlobal(QPoint(widget.width() // 2, 0)).x()
    return max(-1.0, min(1.0, (x - ecran.center().x()) / (ecran.width() / 2))) * .7


def dire(**geste):
    print(json.dumps(geste), flush=True)


def texte(contenu, nom=""):
    e = QLabel(contenu)
    e.setObjectName(nom)
    e.setTextFormat(Qt.TextFormat.PlainText)  # un titre venu d'Internet reste du texte
    e.setWordWrap(True)
    return e


# fond, fond survolé, encre
TEINTES = {"": ("#1f1f23", "#3a3a42", "#ffffff"), "clair": ("#ffffff", "#d6d6de", "#000000"), "envoi": ("#ffffff", "#d6d6de", "#000000"), "rond": ("#1f1f23", "#3a3a42", "#ffffff"),
           "eteint": ("#131316", "#26262c", "#8d8d96"), "coupe": ("#2a1616", "#472222", "#ff8a80")}


def melange(a, b, t):
    """Une valeur, un point ou une couleur entre a et b."""
    if isinstance(a, QColor):
        return QColor.fromRgbF(*(max(0.0, min(1.0, x + (y - x) * t)) for x, y in zip(a.getRgbF(), b.getRgbF())))
    return a + (b - a) * t


class Rythme(QObject):
    """Un seul battement pour toutes les animations, à la vitesse de l'écran : elles avancent ensemble, et rien ne tourne au repos."""
    def __init__(self):
        super().__init__()
        self.vivantes, self.horloge = [], QTimer(self, timerType=Qt.TimerType.PreciseTimer, timeout=self.battre)

    def ajouter(self, animation):
        self.vivantes.append(animation)
        if not self.horloge.isActive():
            self.horloge.start(max(4, int(1000 / max(60, QApplication.primaryScreen().refreshRate()))))

    def battre(self):
        maintenant = time.perf_counter()
        for a in list(self.vivantes):
            if a in self.vivantes:
                a.avancer(maintenant)
        if not self.vivantes:
            self.horloge.stop()


class Animation:
    def __init__(self, depuis, vers, duree, courbe, pas, fin, bruit):
        self.depuis, self.vers, self.duree, self.courbe, self.pas, self.fin, self.bruit, self.debut = depuis, vers, duree, QEasingCurve(courbe), pas, fin, bruit, None
        pas(depuis)
        Animation.rythme = getattr(Animation, "rythme", None) or Rythme()
        self.rythme.ajouter(self)

    def avancer(self, maintenant):
        if self.debut is None:
            self.debut = maintenant  # le chrono part à la première image : une préparation lente ne fait rien sauter, et le bruit part avec lui
            if self.bruit:
                bruits.jouer(*self.bruit)
        t = min(1.0, (maintenant - self.debut) * 1000 / self.duree)
        try:
            self.pas(melange(self.depuis, self.vers, self.courbe.valueForProgress(t)))
            if t == 1:
                self.stop()
                if self.fin:
                    self.fin()
        except RuntimeError:  # la fenêtre animée vient d'être détruite
            self.stop()

    def stop(self):
        if self in self.rythme.vivantes:
            self.rythme.vivantes.remove(self)


def anime(depuis, vers, duree, courbe, pas, fin=None, bruit=None):
    return Animation(depuis, vers, duree, courbe, pas, fin, bruit)


class Ballant:
    """Ce que fait une fenêtre qui se déplace, tirée à la main ou toute seule : le point tenu reste sous la main, le reste suit avec un temps de retard, comme de l'encre, puis se pose en se balançant.
    Un souffle suit sa vitesse et passe de gauche à droite avec elle. Lancée, elle glisse encore un peu, et rebondit au bord de l'écran."""
    RAIDEUR, FREIN, TRAINE, PLEIN = 300.0, 10.0, 3.2, 2400.0  # un ressort à trois battements par seconde ; PLEIN : pixels par seconde à toute allure
    LARGE = 20.0  # elle ne traîne jamais de plus : sa lueur sortirait du cadre
    LANCER, GLISSE = 650.0, .15  # au-dessus de cette vitesse elle est lancée ; secondes pour ralentir

    def __init__(self, carte, ancre, tenue):
        self.carte, self.ancre, self.tenue, self.image, self.partie, self.libre = carte, ancre, tenue, None, False, None
        self.place, self.vitesse, self.retard, self.elan = QPointF(carte.pos()), QPointF(), QPointF(), QPointF()
        self.debut = self.avant = None
        self.leve, self.sens, self.virages, self.prise, self.suit = 0.0, 0.0, [], None, False  # prise : où la souris la tient
        carte.a1.rythme.ajouter(self)

    def avancer(self, maintenant):
        try:
            self._avancer(maintenant)
        except RuntimeError:  # la fenêtre vient d'être détruite
            self.stop()

    def _avancer(self, maintenant):
        if self.avant is None:
            self.debut = self.avant = maintenant
            return
        dt, self.avant = max(.001, min(.05, maintenant - self.avant)), maintenant
        if self.tenue and not main_appuyee():
            self.lacher()
        if self.tenue and self.prise is not None:
            self._suivre_la_main()
        if self.libre:
            self._filer(dt)
        place = QPointF(self.carte.pos())
        if place != self.place and not self.partie:
            self.partie = True
            if self.tenue:
                bruits.jouer("prend", 1, cote(self.carte))
            self.figer()
        self.vitesse += ((place - self.place) / dt - self.vitesse) * (1 - math.exp(-dt / .035))
        self.place = place
        allure = math.hypot(self.vitesse.x(), self.vitesse.y())
        tire = self.vitesse * (math.tanh(allure / self.PLEIN) * self.PLEIN / allure if allure > 1 else 1.0)  # un geste très vif ne la déchire pas
        for _ in range(3):  # trois petits pas : le ressort reste stable même si une image a du retard
            self.elan += (self.retard * -self.RAIDEUR - self.elan * self.FREIN - tire * self.TRAINE) * (dt / 3)
            self.retard += self.elan * (dt / 3)
        self.leve += (float(self.tenue and self.partie) - self.leve) * (1 - math.exp(-dt / .06))
        if abs(self.vitesse.x()) > 700 and self.vitesse.x() * self.sens <= 0:  # secouée, la tête lui tourne
            self.sens, self.virages = self.vitesse.x(), [v for v in self.virages if maintenant - v < 1.3] + [maintenant]
            if len(self.virages) >= 6:
                self.carte.vertige = time.monotonic() + 1.6
        balance = math.hypot(self.elan.x(), self.elan.y())
        bruits.souffler(self, min(1.0, allure / self.PLEIN + balance / 2200) if self.partie else 0, cote(self.carte))
        self.carte.update()
        if not self.tenue and not self.libre and maintenant - self.debut > .2 and allure < 12 and balance < 9 and math.hypot(self.retard.x(), self.retard.y()) < .4:
            self.stop()
            self.carte._reposer()

    def _suivre_la_main(self):
        """Elle avance en même temps qu'elle ondule, une fois par image : tenue par Windows, elle bougerait entre deux de nos images et tremblerait."""
        souris = QPointF(QCursor.pos())
        self.suit = self.suit or (souris - self.place - self.prise).manhattanLength() >= 4  # un clic qui tremble n'est pas un geste
        if self.suit:
            self.carte.move((souris - self.prise).toPoint())

    def lacher(self):
        if not self.tenue:
            return
        self.tenue, allure = False, math.hypot(self.vitesse.x(), self.vitesse.y())
        if allure > self.LANCER and animations_permises():
            self.libre, self.exact = QPointF(self.vitesse), QPointF(self.carte.pos())
        elif self.partie:
            bruits.jouer("pose", min(1.0, .5 + allure / 900), cote(self.carte))

    def _filer(self, dt):
        """Elle continue sur sa lancée, sans jamais sortir de l'écran où on l'a lâchée."""
        c, milieu = self.carte, self.carte.frameGeometry().center()
        g = (QApplication.screenAt(milieu) or QApplication.primaryScreen()).availableGeometry()
        self.libre *= math.exp(-dt / self.GLISSE)
        self.exact += self.libre * dt
        for lire, poser, mini, maxi in ((QPointF.x, QPointF.setX, g.left() - MARGE + 6, g.right() - MARGE - c.l - 6), (QPointF.y, QPointF.setY, g.top() - HAUT + 6, g.bottom() - HAUT - c.h - 6)):
            v, dedans = lire(self.libre), max(mini, min(maxi, lire(self.exact)))
            if mini < maxi and dedans != lire(self.exact):
                poser(self.exact, dedans)
                if abs(v) > 120:
                    bruits.jouer("bord", min(1.0, .3 + abs(v) / 1600), cote(c))
                poser(self.libre, -.32 * v)
        c.move(self.exact.toPoint())
        if math.hypot(self.libre.x(), self.libre.y()) < 30:
            self.libre = None
            bruits.jouer("pose", .5, cote(c))

    def figer(self):
        """Une image de toute la carte, lueur comprise : c'est elle qui ondule. Le vrai contenu attend hors du cadre, sans perdre le clavier."""
        c = self.carte
        if not self.partie or QWebEngineView and c.findChildren(QWebEngineView) or not animations_permises():  # une vidéo ne se photographie pas : elle se déplace d'un bloc
            return
        contenu, echelle = photographier(c.corps), QApplication.primaryScreen().devicePixelRatio()
        self.image = QPixmap(int(c.width() * echelle), int(c.height() * echelle))
        self.image.setDevicePixelRatio(echelle)
        self.image.fill(Qt.GlobalColor.transparent)
        p = QPainter(self.image)
        poser_lueur(p, c.forme, lueur(c.lueur))
        p.drawPixmap(c.forme.topLeft(), contenu)
        p.end()
        c.clip.move(-5000, 0)

    def decalage(self, y):
        """De combien ce point de la carte traîne derrière la main : plus il en est loin, plus il est en retard."""
        loin = abs(y - self.ancre.y()) / max(1.0, self.ancre.y(), self.carte.height() - self.ancre.y())
        return self.LARGE * math.tanh(self.retard.x() / self.LARGE) * loin ** 1.5

    def peindre(self, p):
        """L'image en bandes penchées, bout à bout : ensemble elles font une courbe."""
        large, haut, ancre, e = self.carte.width(), self.carte.height(), self.ancre, self.image.devicePixelRatio()
        grand, loin = 1 + .012 * self.leve, max(1.0, ancre.y(), haut - ancre.y())
        etire = max(-5.0 * loin / max(1.0, ancre.y()), self.LARGE * math.tanh(self.retard.y() / self.LARGE)) / loin  # sept pixels seulement au-dessus d'elle

        def source(y):
            ecart = (y - ancre.y()) / grand
            return ancre.y() + ecart / (1 + etire * (1 if ecart > 0 else -1))
        bords = sorted({round(haut * k / 14) for k in range(15)} | {max(0, min(haut, round(ancre.y())))})
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)  # des bords de bande nets se touchent ; lissés, ils laisseraient des rayures
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for y0, y1 in zip(bords, bords[1:]):
            s0, s1 = source(y0), source(y1)
            d0, d1 = self.decalage(s0), self.decalage(s1)
            penche = (d1 - d0) / (y1 - y0)
            p.setTransform(QTransform(grand, 0, penche, 1, ancre.x() * (1 - grand) + d0 - penche * y0, 0))
            p.drawPixmap(QRectF(0, y0, large, y1 - y0), self.image, QRectF(0, s0 * e, large * e, (s1 - s0) * e))
        p.restore()

    def stop(self):
        bruits.souffler(self, 0)
        if self in self.carte.a1.rythme.vivantes:
            self.carte.a1.rythme.vivantes.remove(self)


class Bouton(QPushButton):
    """Un bouton dont la couleur glisse et qui s'enfonce un peu sous le doigt."""
    def __init__(self, contenu, action, nom):
        super().__init__(contenu)
        self.setObjectName(nom)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: action())
        self.fond, self.encre, self.appui, self.dessus, self.clavier = QColor(TEINTES[nom][0]), QColor(TEINTES[nom][2]), 0.0, False, False
        self.a, self.b = None, None
        self.pressed.connect(lambda: self._appuyer(1.0, 70, "appui"))
        self.released.connect(lambda: self._appuyer(0.0, 260, "relache"))

    def _appuyer(self, vers, duree, bruit):
        def pas(v):
            self.appui = v
            self.update()
        if self.b:
            self.b.stop()
        self.b = anime(self.appui, vers, duree, QEasingCurve.Type.OutCubic if vers else QEasingCurve.Type.OutBack, pas, bruit=(bruit, 1, cote(self)))

    def teinter(self, duree=150):
        fond, survol, encre = TEINTES[self.objectName()]
        d1, d2, v1, v2 = self.fond, self.encre, QColor(survol if self.dessus else fond), QColor(encre)

        def pas(t):
            self.fond, self.encre = melange(d1, v1, t), melange(d2, v2, t)
            self.update()
        if self.a:
            self.a.stop()
        self.a = anime(0.0, 1.0, duree, QEasingCurve.Type.OutCubic, pas)

    def nommer(self, nom):
        if nom != self.objectName():
            self.setObjectName(nom)
            self.teinter(260)

    def focusInEvent(self, e):
        self.clavier = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)  # le contour ne sert qu'au clavier
        super().focusInEvent(e)

    def enterEvent(self, e):
        self.dessus = True
        if self.isEnabled():
            bruits.jouer("survol", 1, cote(self))
        self.teinter()

    def leaveEvent(self, e):
        self.dessus = False
        self.teinter(240)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        milieu, taille = QRectF(self.rect()).center(), 1 - .07 * self.appui
        p.translate(milieu)
        p.scale(taille, taille)
        p.translate(-milieu)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        if not self.isEnabled():
            p.setOpacity(.45)
        p.setBrush(self.fond)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self.hasFocus() and self.clavier:
            p.setPen(QPen(QColor("#5abeff"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), r.height() / 2 - 1, r.height() / 2 - 1)
        p.setPen(self.encre)
        p.setFont(self.font())
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text())


def bouton(contenu, action, nom=""):
    if nom in TEINTES:
        return Bouton(contenu, action, nom)
    b = QPushButton(contenu)
    b.setObjectName(nom)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # le contour bleu ne sert qu'au clavier
    b.pressed.connect(lambda: bruits.jouer("appui", 1, cote(b)))
    if nom != "etape":  # cocher une étape a son propre bruit
        b.released.connect(lambda: bruits.jouer("relache", 1, cote(b)))
    b.clicked.connect(lambda: action())
    return b


def photographier(widget):
    """Une image du contenu sur fond transparent."""
    echelle = QApplication.primaryScreen().devicePixelRatio()
    image = QPixmap(int(widget.width() * echelle), int(widget.height() * echelle))
    image.setDevicePixelRatio(echelle)
    image.fill(Qt.GlobalColor.transparent)
    widget.render(image, QPoint(), flags=QWidget.RenderFlag.DrawChildren)
    return image


COIN = 28 + 20  # le rayon, puis l'épaisseur de la lueur
_lueurs = {}


def lueur(couleur):
    """La lueur et le noir arrondi, dessinés une fois : l'agrandir ne coûte ensuite presque rien."""
    if couleur.rgb() not in _lueurs:
        if len(_lueurs) > 24:
            _lueurs.clear()
        echelle, cote = QApplication.primaryScreen().devicePixelRatio(), 2 * COIN + 24
        dessin = QPixmap(int(cote * echelle), int(cote * echelle))
        dessin.setDevicePixelRatio(echelle)
        dessin.fill(Qt.GlobalColor.transparent)
        p = QPainter(dessin)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _halo(p, QRectF(20, 20, cote - 40, cote - 40), 28, couleur, 1.0)
        p.end()
        _lueurs[couleur.rgb()] = dessin
    return _lueurs[couleur.rgb()]


def _halo(p, r, rayon, couleur, force):
    p.setPen(Qt.PenStyle.NoPen)
    for k in range(8, 0, -1):  # fine : sept pixels, en couches de plus en plus pâles
        c, e = QColor(couleur), k * .9
        c.setAlphaF(.045 * force * (9 - k) / 4)
        p.setBrush(c)
        p.drawRoundedRect(r.adjusted(-e, -min(e, r.y()), e, e), rayon + e, rayon + e)
    p.setBrush(QColor("black"))
    p.drawRoundedRect(r, rayon, rayon)


def poser_lueur(p, r, dessin):
    """Étire les bords et le centre, jamais les coins."""
    dehors, e, cote = r.adjusted(-20, -20, 20, 20), dessin.devicePixelRatio(), dessin.width() / dessin.devicePixelRatio()
    net = lambda v: round(v * e) / e  # deux morceaux qui se touchent au milieu d'un point laisseraient voir un trait entre eux
    xs, ys = (dehors.x(), net(dehors.x() + COIN), net(dehors.right() - COIN), dehors.right()), (dehors.y(), net(dehors.y() + COIN), net(dehors.bottom() - COIN), dehors.bottom())
    zs = (0, COIN, cote - COIN, cote)
    for i in range(3):
        for j in range(3):
            p.drawPixmap(QRectF(xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j]), dessin, QRectF(zs[i] * e, zs[j] * e, (zs[i + 1] - zs[i]) * e, (zs[j + 1] - zs[j]) * e))


class Image(QLabel):
    """Une image qui remplit son cadre, aux coins ronds."""
    def __init__(self, fichier, l, h, ouvrir=None):
        super().__init__()
        self.setFixedSize(l, h)
        source, echelle = QPixmap(fichier), QApplication.primaryScreen().devicePixelRatio()
        taille = QSize(int(l * echelle), int(h * echelle))
        rendu = QPixmap(taille)
        rendu.fill(Qt.GlobalColor.transparent)
        p = QPainter(rendu)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        chemin = QPainterPath()
        chemin.addRoundedRect(QRectF(rendu.rect()), 16 * echelle, 16 * echelle)
        p.setClipPath(chemin)
        p.fillRect(rendu.rect(), QColor("#131316"))
        if not source.isNull():
            grande = source.scaled(taille, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((taille.width() - grande.width()) // 2, (taille.height() - grande.height()) // 2, grande)
        p.end()
        rendu.setDevicePixelRatio(echelle)
        self.setPixmap(rendu)
        self.ouvrir = ouvrir
        if ouvrir:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if self.ouvrir:
            self.ouvrir()


class Carte(QWidget):
    DRAPEAUX = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
    posees = -1

    def __init__(self, contenu, fermee):
        super().__init__(None, self.DRAPEAUX)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)
        self.c, self.fermee, self.detachee, self.yeux, self.cligne, self.finie = contenu, fermee, False, 0.0, time.monotonic() + 2, False
        self.lueur, self.force, self.cliche, self.opacite, self.regard = QColor(LUEURS[contenu["forme"]]), 1.0, None, 0.0, [0.0, 0.0, 1.0]
        self.ballant, self.rangs, self.entree, self.vertige = None, [], 0.0, 0.0  # rangs : les lignes du contenu, qui arrivent l'une après l'autre
        self.l = LARGEURS[contenu["forme"]]
        self.clip = QWidget(self)
        self.corps = QWidget(self.clip)
        self.corps.setFixedWidth(self.l)
        pile = QVBoxLayout(self.corps)
        pile.setContentsMargins(16, 9, 16, 16)
        pile.setSpacing(12)
        tete = QHBoxLayout()
        tete.addStretch()
        self.poser = bouton("⇱", self.detacher, "rond")
        self.poser.setToolTip("Détacher")
        croix = bouton("✕", self.fermer, "rond")
        croix.setToolTip("Fermer")
        for b in (self.poser, croix):
            b.setFixedSize(28, 28)
            b.setAccessibleName(b.toolTip())
            tete.addWidget(b)
        pile.addLayout(tete)
        if contenu.get("titre"):
            pile.addWidget(texte(contenu["titre"], "titre"))
        getattr(self, "_" + contenu["forme"])(pile)
        self.corps.setFixedHeight(self.corps.layout().heightForWidth(self.l) if self.corps.layout().hasHeightForWidth() else self.corps.sizeHint().height())
        self.h = self.corps.height()
        ecran = son_ecran().geometry()
        self.setGeometry(ecran.x() + (ecran.width() - self.l) // 2 - MARGE, ecran.y(), self.l + 2 * MARGE, HAUT + self.h + MARGE)
        self.depart, self.arrivee = QRectF(MARGE + self.l / 2 - 58, HAUT, 116, 34), QRectF(MARGE, HAUT, self.l, self.h)
        self._photographier()
        self._former(self.depart)
        self.show()
        # La hauteur suit la largeur avec un léger retard : la carte coule vers le bas au lieu de grossir d'un bloc
        self.a1 = anime(0.0, 1.0, 460, QEasingCurve.Type.Linear, self._ouvrir, self._ouverte, ("ouvre", 1, cote(self)))
        self.oeil = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer, timeout=self._regarder)

    def _photographier(self):
        """Pendant un mouvement, on déplace une image du contenu : redessiner chaque texte à chaque image ferait des saccades."""
        self.corps.ensurePolished()
        self.corps.layout().activate()
        self.cliche = photographier(self.corps)
        self.clip.hide()
        pile = self.corps.layout()
        bords = [0, *(max(0, pile.itemAt(k).geometry().top() - pile.spacing() // 2) for k in range(1, pile.count())), self.corps.height()]
        self.rangs = [(a, b) for a, b in zip(bords, bords[1:]) if b > a]

    def _ouvrir(self, t):
        rebond = QEasingCurve(QEasingCurve.Type.OutBack)
        rebond.setOvershoot(1.1)
        x, y = rebond.valueForProgress(min(1, t / .75)), rebond.valueForProgress(max(0, min(1, (t - .12) / .88)))
        d, a = self.depart, self.arrivee
        l, h = d.width() + (a.width() - d.width()) * x, d.height() + (a.height() - d.height()) * y
        self._former(QRectF(a.center().x() - l / 2, HAUT, l, h))
        self.entree = t

    def _ouverte(self):
        self._former(self.arrivee)
        self.clip.show()
        self.cliche, self.entree, self.opacite = None, 1.0, 1.0
        self.update()

    def _former(self, r):
        self.forme = r
        self.clip.setGeometry(r.toRect())
        self.corps.move(int(self.arrivee.x() - r.x()) if hasattr(self, "arrivee") else 0, int((r.height() - self.h) * .12) if r.height() < self.h else 0)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, rayon = self.forme, min(28.0, self.forme.height() / 2)
        if self.ballant and self.ballant.image:
            self.ballant.peindre(p)
            self._yeux(p, self.ballant.decalage(r.y() + 24))
            return
        if r.height() >= 60 and r.width() >= 60:
            p.setOpacity(1.0)
            poser_lueur(p, r, lueur(self.lueur))
        else:
            _halo(p, r, rayon, self.lueur, self.force)
        if self.cliche and (self.entree < 1 or self.opacite):
            chemin, e = QPainterPath(), self.cliche.devicePixelRatio()
            chemin.addRoundedRect(r, rayon, rayon)
            p.save()
            p.setClipPath(chemin)
            pas = min(.07, .36 / max(1, len(self.rangs) - 1))
            for k, (haut, bas) in enumerate(self.rangs):
                part = max(0.0, min(1.0, (self.entree - .2 - pas * k) / .42)) if self.entree < 1 else self.opacite
                p.setOpacity(part)
                p.drawPixmap(QPointF(r.center().x() - self.l / 2, r.y() + haut + 18 * (1 - part) ** 2), self.cliche, QRectF(0, haut * e, self.l * e, (bas - haut) * e))
            p.restore()
        self._yeux(p)

    def _yeux(self, p, decale=0.0):
        """Détachée, la carte a ses propres yeux. Ils s'ouvrent l'un après l'autre."""
        if not self.yeux:
            return
        x, y, ouvert = self.regard
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white"))
        for cote_droit in (0, 1):
            h = max(1.6, 14 * max(0.0, min(1.15, self.yeux * 1.5 - .5 * cote_droit)) * ouvert)
            p.drawRoundedRect(QRectF(self.forme.x() + 20 + 19 * cote_droit + x + decale, self.forme.y() + 24 + y - h / 2, 9.5, h), min(4.7, h / 2), min(4.7, h / 2))

    def _regarder(self):
        """Les yeux glissent vers la souris et clignent en douceur. Rien n'est redessiné s'ils ne bougent pas."""
        souris = QPointF(self.mapFromGlobal(QCursor.pos())) - QPointF(self.forme.x() + 34, self.forme.y() + 24)
        loin = max(1.0, math.hypot(souris.x(), souris.y()))
        maintenant = time.monotonic()
        if maintenant > self.cligne + .13:
            self.cligne = maintenant + (.2 if random.random() < .15 else random.uniform(2.2, 6))
        but = (souris.x() / loin * min(3, loin / 60), souris.y() / loin * min(2.5, loin / 60), 0.0 if 0 <= maintenant - self.cligne else 1.0)
        if maintenant < self.vertige:
            but = 4.5 * math.cos(maintenant * 11), 3.5 * math.sin(maintenant * 11), .75
        elif self.ballant and self.ballant.partie:  # emportée, elle ouvre de grands yeux
            but = *but[:2], max(but[2], .9) + .35 * min(1.0, math.hypot(self.ballant.vitesse.x(), self.ballant.vitesse.y()) / Ballant.PLEIN)
        avant = list(self.regard)
        self.regard = [a + (b - a) * v for a, b, v in zip(self.regard, but, (.18, .18, .38))]
        if max(abs(a - b) for a, b in zip(avant, self.regard)) > .01:
            self.update(QRect(int(self.forme.x()) + 10, int(self.forme.y()) + 8, 60, 34))

    def detacher(self, glisser=False):
        if self.detachee:
            return
        self.detachee = True
        self.poser.hide()
        self.fermee(self, garder=True)
        self.oeil.start()
        self.a3 = anime(0.0, 1.0, 380, QEasingCurve.Type.OutBack, self._naitre, bruit=("detache", 1, cote(self)))
        if not glisser:  # elle glisse à droite, pour laisser la place sous les yeux
            Carte.posees = (Carte.posees + 1) % 5
            ecran = (self.screen() or son_ecran()).availableGeometry()
            but = QPoint(ecran.right() - self.width() - 10, min(ecran.y() + 60 + 46 * Carte.posees, ecran.bottom() - self.height()))
            self.tirer(QPointF(self.width() / 2, HAUT + TETE / 2), tenue=False)
            self.a4 = anime(QPointF(self.pos()), QPointF(but), 520, QEasingCurve.Type.OutBack, lambda q: self.move(q.toPoint()))

    def _naitre(self, v):
        self.yeux = max(0.01, v)
        self.update()

    def tirer(self, ancre, tenue=True):
        """À partir d'ici, tout ce qui la déplace la fait onduler."""
        if self.cliche and not self.finie:  # attrapée pendant qu'elle s'ouvre : elle finit d'un coup
            self.a1.stop()
            self._ouverte()
        avant, self.ballant = self.ballant, Ballant(self, ancre, tenue)
        if avant:
            avant.stop()
            if avant.partie:  # rattrapée au vol : elle garde son élan
                self.ballant.retard, self.ballant.elan, self.ballant.partie = avant.retard, avant.elan, True
                self.ballant.figer()
                bruits.jouer("prend", 1, cote(self))

    def _reposer(self):
        """Le vrai contenu reprend sa place."""
        self.ballant = None
        self.clip.setGeometry(self.forme.toRect())
        self.update()

    def actualiser(self):
        """Son contenu vient de changer pendant qu'elle ondule : on refait l'image."""
        if self.ballant:
            self.ballant.figer()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.finie:
            self.detacher(glisser=True)  # la tirer suffit à la détacher
            if getattr(self, "a4", None):
                self.a4.stop()
            self.tirer(e.position())
            if main_appuyee() and len({ecran.devicePixelRatio() for ecran in QApplication.screens()}) == 1:
                self.ballant.prise = e.globalPosition() - QPointF(self.pos())
            else:  # au doigt, ou entre deux écrans de zooms différents, Windows s'en sort mieux
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, e):
        if self.ballant:
            self.ballant.lacher()

    def fermer(self):
        if self.finie:
            return
        self.finie = True
        self.fermee(self)
        if self.ballant:
            self.ballant.stop()
            self._reposer()
        self.a1.stop()
        if not self.cliche:
            self._photographier()
        debut, but, voile = QRectF(self.forme), self._sortie(), self.opacite if self.entree >= 1 else max(0.0, self.entree * 1.25 - .25)
        self.entree = 1.0

        def pas(t):
            self._former(QRectF(*(getattr(debut, n)() + (getattr(but, n)() - getattr(debut, n)()) * t for n in ("x", "y", "width", "height"))))
            self.opacite = max(0, voile - t * 2.4)
            self.force = 1 - t
            if self.detachee:
                self.yeux = max(0.0, 1 - t * 2)
                self.setWindowOpacity(1 - t ** 3)
        self.a2 = anime(0.0, 1.0, 280, QEasingCurve.Type.InOutCubic, pas, self._partir, ("ferme", 1, cote(self)))

    def _sortie(self):
        """Où la carte se replie : dans les yeux, ou sur elle-même si elle vivait ailleurs."""
        return self.depart if not self.detachee else QRectF(self.forme.center().x() - 20, self.forme.center().y() - 14, 40, 28)

    def _partir(self):
        self.hide()
        self.deleteLater()

    def _rang(self, pile, *widgets):
        rang = QHBoxLayout()
        rang.setSpacing(8)
        for w in widgets:
            rang.addWidget(w)
        rang.addStretch()
        pile.addLayout(rang)

    def _images(self, pile):
        g, l = QGridLayout(), self.l - 32
        g.setSpacing(6)
        ouvrir = lambda: QDesktopServices.openUrl(QUrl(self.c["source"]))
        F = self.c["images"]
        if len(F) == 3:
            petit = (l - 6) // 3
            g.addWidget(Image(F[0], l - petit - 6, 246, ouvrir), 0, 0, 2, 1)
            g.addWidget(Image(F[1], petit, 120, ouvrir), 0, 1)
            g.addWidget(Image(F[2], petit, 120, ouvrir), 1, 1)
        else:
            for k, f in enumerate(F):
                g.addWidget(Image(f, (l - 6 * (len(F) - 1)) // len(F), 246, ouvrir), 0, k)
        pile.addLayout(g)
        pile.addWidget(texte(self.c["credit"], "doux"))

    def _telephone(self, pile):
        """Un pas du branchement du téléphone : où on en est, quoi faire, et le bouton qui y mène. La suite arrive toute seule."""
        ou = texte("●  " * self.c["pas"] + "○  " * (4 - self.c["pas"]) + f"Étape {self.c['pas']} sur 4", "doux")
        ou.setStyleSheet("color: #5abeff; font-size: 13px;")
        pile.insertWidget(1, ou)
        if self.c.get("image"):
            pile.addWidget(Image(self.c["image"], self.l - 32, 246))
        pile.addWidget(texte(self.c["texte"]))
        if self.c["boutons"]:
            self._rang(pile, *(bouton(b["texte"], (lambda lien=b["lien"]: self._ouvrir_page(lien)) if b.get("lien") else (lambda quoi=b["quoi"]: dire(geste="telephone", quoi=quoi)), "" if k else "clair") for k, b in enumerate(self.c["boutons"])))

    def _video(self, pile):
        l, h, adresse = self.l - 32, (self.l - 32) * 9 // 16, "https://www.youtube.com/watch?v=" + self.c["id"]
        vignette = Image(self.c["vignette"], l, h, lambda: lire())
        jouer = bouton("▶", lambda: lire())
        jouer.setParent(vignette)
        jouer.setStyleSheet("QPushButton { background: rgba(0,0,0,190); border-radius: 33px; font-size: 24px; padding: 0 0 0 5px; } QPushButton:hover { background: #e03c3c; }")
        jouer.setAccessibleName("Lire la vidéo")
        jouer.setGeometry(l // 2 - 33, h // 2 - 33, 66, 66)
        pile.addWidget(vignette)

        def lire():
            if not QWebEngineView:
                QDesktopServices.openUrl(QUrl(adresse))
                return
            ecran = QWebEngineView()
            ecran.setFixedSize(l, h)
            ecran.page().setBackgroundColor(QColor("black"))
            ecran.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
            ecran.setHtml(f"<style>body{{margin:0;background:#000}}iframe{{border:0;border-radius:16px;width:100vw;height:100vh}}</style>"
                          f"<iframe src='https://www.youtube-nocookie.com/embed/{self.c['id']}?autoplay=1&hl=fr' allow='autoplay; encrypted-media; fullscreen'></iframe>", QUrl("https://jarvis.localhost/"))
            pile.replaceWidget(vignette, ecran)
            vignette.hide()
        qui = texte(f"{self.c['chaine'][:24]}, {self.c['duree']}".strip(", "), "doux")
        qui.setWordWrap(False)
        self._rang(pile, bouton("Sur la télé", lambda: (dire(geste="tele", id=self.c["id"]), self.fermer()), "clair"), bouton("Navigateur", lambda: QDesktopServices.openUrl(QUrl(adresse))), qui)

    def _etapes(self, pile):
        boutons, colonne = [], QVBoxLayout()
        colonne.setSpacing(6)

        def cocher(k):
            faits = [b.property("etat") == "fait" for b in boutons]
            faits[k] = not faits[k]
            bruits.jouer(f"coche{min(sum(faits) - 1, 5)}" if faits[k] else "decoche", 1, cote(boutons[k]))  # une note plus haute à chaque étape faite
            la = next((i for i, f in enumerate(faits) if not f), None)
            for i, b in enumerate(boutons):
                b.setProperty("etat", "fait" if faits[i] else "la" if i == la else "")
                b.findChild(QLabel).setText(f"{'✓' if faits[i] else i + 1}    {self.c['etapes'][i]}")
                for w in (b, b.findChild(QLabel)):
                    w.style().unpolish(w), w.style().polish(w)
                b.findChild(QLabel).setStyleSheet("color: " + ("#6eeba0" if faits[i] else "white" if i == la else "#a8a8b0"))
            if la is None:
                dire(geste="etapes finies")
        for k, e in enumerate(self.c["etapes"]):
            b, dedans = bouton("", lambda k=k: cocher(k), "etape"), QHBoxLayout()
            b.setAccessibleName(e)
            etiquette = texte(f"{k + 1}    {e}")
            etiquette.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            etiquette.setStyleSheet("color: " + ("white" if k == 0 else "#a8a8b0"))
            dedans.setContentsMargins(14, 10, 14, 10)
            dedans.addWidget(etiquette)
            b.setLayout(dedans)
            b.setFixedHeight(max(44, etiquette.heightForWidth(self.l - 60) + 22))
            b.setProperty("etat", "la" if k == 0 else "")
            boutons.append(b)
            colonne.addWidget(b)
        pile.addLayout(colonne)

    def _comparatif(self, pile):
        rang = QHBoxLayout()
        rang.setSpacing(8)
        for c in self.c["colonnes"]:
            w = QWidget(objectName="choix" if c["choix"] else "colonne")
            w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            v = QVBoxLayout(w)
            v.setContentsMargins(16, 14, 16, 14)
            v.addWidget(texte(c["nom"], "nom"))
            for point in c["points"]:
                v.addWidget(texte(point, "doux"))
            v.addStretch()
            rang.addWidget(w, 1)
        pile.addLayout(rang)

    def _comptes(self, pile):
        """Un compte par ligne : son état, et un bouton pour le brancher ou le débrancher. Un micro ou un casque : `etat` et `bouton` remplacent ces mots."""
        if "volume" in self.c:
            self._volume(pile, self.c["volume"])
        for compte in self.c["comptes"]:
            ligne = QWidget(objectName="colonne")
            ligne.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            rang, mots = QHBoxLayout(ligne), QVBoxLayout()
            rang.setContentsMargins(16, 10, 12, 10)
            mots.setSpacing(1)
            etat = texte(" · ".join(filter(None, (f"● {compte.get('etat', 'Branché')}" * compte["branche"], compte["detail"]))), "doux")
            etat.setStyleSheet(f"color: {'#6eeba0' if compte['branche'] else '#a8a8b0'}; font-size: 12px;")
            mots.addWidget(texte(compte["titre"], "nom"))
            mots.addWidget(etat)
            rang.addLayout(mots, 1)
            choix = compte.get("choix")  # la ligne ouvre une liste de marques
            rang.addWidget(bouton(compte.get("bouton") or "Choisir" if choix or compte.get("bouton") else "Débrancher" if compte["branche"] else "Brancher", lambda c=compte: dire(geste="compte", nom=c["nom"], brancher=bool(c.get("choix")) or not c["branche"]), "" if compte["branche"] else "clair"))
            pile.addWidget(ligne)
        pile.addWidget(texte(self.c.get("note", ""), "doux"))

    def _volume(self, pile, pour_cent):
        """Le curseur de sa voix, de 20 à 200 % par pas de 10. Il l'essaie quand on le lâche, ou un instant après la dernière touche du clavier."""
        ligne = QWidget(objectName="colonne")
        ligne.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        dedans, haut, valeur = QVBoxLayout(ligne), QHBoxLayout(), texte(f"{pour_cent} %", "doux")
        dedans.setContentsMargins(16, 10, 16, 8)
        dedans.setSpacing(4)
        valeur.setFixedWidth(52)  # la place du plus long : rien ne bouge quand le nombre change
        valeur.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        haut.addWidget(texte("Son volume", "nom"), 1)
        haut.addWidget(valeur)
        curseur = QSlider(Qt.Orientation.Horizontal, minimum=2, maximum=20, pageStep=2, value=round(pour_cent / 10))
        curseur.setAccessibleName("Son volume")
        dit = [curseur.value()]

        def choisir():
            if curseur.value() != dit[0]:
                dit[0] = curseur.value()
                dire(geste="volume", valeur=dit[0] * 10)
        self.volume_choisi = QTimer(self, singleShot=True, interval=350, timeout=choisir)

        def bouger(cran):
            valeur.setText(f"{cran * 10} %")
            if not curseur.isSliderDown():
                self.volume_choisi.start()
        curseur.valueChanged.connect(bouger)
        curseur.sliderReleased.connect(lambda: (self.volume_choisi.stop(), self.volume_choisi.timeout.emit()))  # le clic sur la barre l'avait lancé : il parlerait deux fois
        dedans.addLayout(haut)
        dedans.addWidget(curseur)
        pile.addWidget(ligne)

    def _texte(self, pile):
        pile.addWidget(texte(self.c["texte"]))
        if self.c.get("copier"):
            def copier():
                QApplication.clipboard().setText(self.c["texte"])
                b.setText("Copié")
            b = bouton("Copier", copier, "clair")
            self._rang(pile, b, *([bouton("Ouvrir la page", lambda: self._ouvrir_page(self.c["lien"]))] if self.c.get("lien") else []))

    def _fiche(self, pile):
        """Des phrases officielles, mot pour mot, avec le cas qu'elles concernent."""
        pile.addWidget(texte(f"service-public.gouv.fr, vérifié le {self.c['verifie']}" if self.c.get("verifie") else "service-public.gouv.fr", "gris"))
        for cas, phrase in self.c["extraits"]:
            bloc = QWidget(objectName="colonne")
            bloc.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            dedans = QVBoxLayout(bloc)
            dedans.setContentsMargins(16, 12, 16, 12)
            dedans.setSpacing(4)
            if cas:
                dedans.addWidget(texte(cas, "gris"))
            dedans.addWidget(texte(phrase))
            pile.addWidget(bloc)
        self._rang(pile, bouton("Lire la fiche entière", lambda: self._ouvrir_page(self.c["lien"]), "clair"))

    def _liens(self, pile):
        """Des titres à lire dans le navigateur."""
        for lien in self.c["liens"]:
            b, dedans = bouton("", lambda l=lien: self._ouvrir_page(l["lien"]), "lien"), QVBoxLayout()
            b.setAccessibleName(lien["titre"])
            mots = [texte(lien["titre"]), texte(lien["source"], "gris")]
            dedans.setContentsMargins(14, 10, 14, 10)
            dedans.setSpacing(2)
            for m in mots:
                m.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                dedans.addWidget(m)
            b.setLayout(dedans)
            b.setFixedHeight(mots[0].heightForWidth(self.l - 60) + 40)
            pile.addWidget(b)

    @staticmethod
    def _ouvrir_page(adresse):
        if str(adresse).startswith("https://"):  # une adresse venue d'Internet ne lance jamais un programme
            QDesktopServices.openUrl(QUrl(adresse))

    def _jauges(self, pile):
        """L'état du PC, relu toutes les deux secondes tant que la carte est ouverte."""
        import psutil
        disques = [d for d in psutil.disk_partitions() if "fixed" in d.opts and "cdrom" not in d.opts][:4]
        jauges = [Jauge("Processeur"), Jauge("Mémoire"), *(Jauge(f"Disque {d.device[:1]}") for d in disques)]
        for j in jauges:
            pile.addWidget(j)
        gourmands = texte("", "gris")
        gourmands.setFixedHeight(54)
        pile.addWidget(gourmands)
        psutil.cpu_percent()

        def lire():
            ram = psutil.virtual_memory()
            jauges[0].aller(psutil.cpu_percent(), "")
            jauges[1].aller(ram.percent, f"{ram.used / 2**30:.0f} sur {ram.total / 2**30:.0f} Go")
            for j, d in zip(jauges[2:], disques):
                try:
                    place = psutil.disk_usage(d.mountpoint)
                    j.aller(place.percent, f"{place.free / 2**30:.0f} Go libres")
                except OSError:
                    j.aller(0, "illisible")
            self.actualiser()
        noms = {}
        for p in psutil.process_iter(["name", "memory_info"]):
            if p.info["memory_info"] and p.info["name"]:
                nom = p.info["name"].removesuffix(".exe")
                noms[nom] = noms.get(nom, 0) + p.info["memory_info"].rss
        gourmands.setText("Les plus gourmands en mémoire : " + ", ".join(f"{n} {t / 2**30:.1f} Go".replace(".", ",") for n, t in sorted(noms.items(), key=lambda x: -x[1])[:4]))
        lire()
        QTimer.singleShot(250, lambda: bruits.jouer("jauge"))  # quand elles apparaissent
        self.horloge = QTimer(self, interval=2000, timeout=lire)
        self.horloge.start()

    def _guide(self, pile):
        """Toutes les commandes, avec une recherche."""
        cherche, zone, dedans = QLineEdit(placeholderText="Chercher : télé, rappel, micro…"), QScrollArea(widgetResizable=True), QWidget()
        cherche.setAccessibleName("Chercher une commande")
        colonne, lignes = QVBoxLayout(dedans), []
        colonne.setContentsMargins(0, 0, 10, 0)
        colonne.setSpacing(5)
        for section in self.c["sections"]:
            titre, siennes = texte(section["titre"], "section"), []
            colonne.addSpacing(8)
            colonne.addWidget(titre)
            for commande, sens in section["lignes"]:
                ligne, rang = QWidget(), QHBoxLayout()
                rang.setContentsMargins(0, 0, 0, 0)
                rang.setSpacing(12)
                gauche = texte(commande)
                rang.addWidget(gauche, 5)
                if sens:
                    rang.addWidget(texte(sens, "gris"), 4)
                ligne.setLayout(rang)
                colonne.addWidget(ligne)
                siennes.append((ligne, sans_accents(f"{section['titre']} {commande} {sens}")))
            lignes.append((titre, siennes))
        colonne.addStretch()

        def filtrer(voulu):
            mots = sans_accents(voulu).split()
            for titre, siennes in lignes:
                montre = [all(m in contenu for m in mots) for _, contenu in siennes]
                for (ligne, _), oui in zip(siennes, montre):
                    ligne.setVisible(oui)
                titre.setVisible(any(montre))
        cherche.textChanged.connect(filtrer)
        zone.setWidget(dedans)
        zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        zone.setFixedHeight(430)
        pile.addWidget(cherche)
        pile.addWidget(zone)

    def _minuteur(self, pile):
        self.reste = self.c["secondes"]
        temps = texte("", "temps")
        temps.setWordWrap(False)

        def montrer():
            h, m, s = self.reste // 3600, self.reste // 60 % 60, self.reste % 60
            temps.setText(f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}")

        def tic():
            self.reste -= 1
            montrer()
            self.actualiser()
            if 0 < self.reste <= 3:
                bruits.jouer("compte", 1, cote(self))
            if self.reste <= 0:
                self.horloge.stop()
                dire(geste="minuteur fini", titre=self.c["titre"])
                QTimer.singleShot(4000, self.fermer)

        def pause():
            self.horloge.stop() if self.horloge.isActive() else self.horloge.start()
            arret.setText("Pause" if self.horloge.isActive() else "Reprendre")
        self.horloge = QTimer(self, interval=1000, timeout=tic)
        self.horloge.start()
        arret = bouton("Pause", pause)
        montrer()
        self._rang(pile, temps, arret)


def sans_accents(mots):
    return "".join(c for c in unicodedata.normalize("NFD", mots.lower()) if not unicodedata.combining(c))


class Jauge(QWidget):
    """Une barre qui glisse vers sa valeur."""
    def __init__(self, nom):
        super().__init__()
        self.nom, self.detail, self.part, self.a = nom, "", 0.0, None
        self.setFixedHeight(40)

    def aller(self, pour_cent, detail):
        self.detail = f"{detail}   {pour_cent:.0f} %".strip()
        self.setAccessibleName(f"{self.nom} {self.detail}")

        def pas(v):
            self.part = v
            self.update()
        if self.a:
            self.a.stop()
        self.a = anime(self.part, float(pour_cent), 500, QEasingCurve.Type.OutCubic, pas)

    def paintEvent(self, _):
        p, r = QPainter(self), QRectF(0, 27, self.width(), 7)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self.font())
        p.setPen(QColor("white"))
        p.drawText(QRectF(0, 0, self.width(), 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.nom)
        p.setPen(QColor("#a8a8b0"))
        p.drawText(QRectF(0, 0, self.width(), 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.detail)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#26262c"))
        p.drawRoundedRect(r, 3.5, 3.5)
        p.setBrush(melange(QColor("#6eeba0"), QColor("#ff6e5a"), max(0.0, min(1.0, (self.part - 75) / 20))))
        p.drawRoundedRect(QRectF(0, 27, max(7.0, self.width() * self.part / 100), 7), 3.5, 3.5)


class Reveil(Carte):
    """L'heure en grand et deux gros boutons. La lueur respire tant qu'il sonne."""
    def _reveil(self, pile):
        self.repondu = False
        heure = texte(self.c["heure"], "temps")
        heure.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pile.addWidget(heure)
        self._rang(pile, bouton("Arrêter", lambda: self.repondre("arrete"), "clair"), bouton("Encore 10 minutes", lambda: self.repondre("encore")))
        self.souffle = QTimer(self, interval=33, timeout=self._respirer)
        self.souffle.start()

    def _respirer(self):
        self.lueur = melange(QColor("#6b4a12"), QColor("#ffbe46"), round((.5 + .5 * math.sin(time.monotonic() * 2.6)) * 9) / 9)
        self.actualiser()
        self.update()

    def repondre(self, quoi):
        if not self.repondu:
            self.repondu = True
            dire(geste="reveil", quoi=quoi)
        self.fermer()

    def fermer(self):
        if not self.repondu:  # la croix arrête aussi la sonnerie
            self.repondu = True
            dire(geste="reveil", quoi="arrete")
        super().fermer()


class Secret(Carte):
    """Une clé à coller : masquée, et rendue une seule fois."""
    def _secret(self, pile):
        self.rendu = False
        self.autre = QLineEdit(placeholderText=self.c["autre"]) if self.c.get("autre") else None
        self.champ = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText=self.c.get("quoi", ""))
        self.champ.setAccessibleName(self.c["titre"])
        self.champ.returnPressed.connect(self.valider)
        pile.addWidget(texte(self.c["texte"], "doux"))
        if self.autre:
            self.autre.setAccessibleName(self.c["autre"])
            self.autre.returnPressed.connect(self.champ.setFocus)
            pile.addWidget(self.autre)
        pile.addWidget(self.champ)
        lien = [bouton("Ouvrir la page", lambda: QDesktopServices.openUrl(QUrl(self.c["lien"])))] if self.c.get("lien") else []
        self._rang(pile, bouton("Valider", self.valider, "clair"), *lien, bouton("Annuler", self.fermer))
        QTimer.singleShot(600, lambda: (self.activateWindow(), (self.autre or self.champ).setFocus()))

    def valider(self):
        self.rendre([self.autre.text(), self.champ.text()] if self.autre else self.champ.text())
        self.fermer()

    def rendre(self, valeur):
        if not self.rendu:
            self.rendu = True
            dire(geste="secret", valeur=valeur)

    def fermer(self):
        self.rendre(None)  # fermée ou remplacée par une autre carte : c'est non
        self.champ.clear()
        super().fermer()


class Saisie(QPlainTextEdit):
    """Entrée envoie, Maj et Entrée va à la ligne."""
    envoye = pyqtSignal(str)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.envoyer()
        else:
            super().keyPressEvent(e)

    def envoyer(self):
        if message := self.toPlainText().strip():
            self.clear()
            self.envoye.emit(message)


class Bulle(QWidget):
    """Un message. Il naît du coin de celui qui parle, puis redevient un texte ordinaire que l'on peut copier."""
    def __init__(self, contenu, qui, parent):
        super().__init__(parent)
        self.qui, self.t, self.cliche = qui, 1.0, None
        self.mots = texte(contenu, qui)
        self.mots.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rang = QHBoxLayout(self)
        rang.setContentsMargins(0, 0, 0, 0)
        rang.addWidget(self.mots)
        self.mots.ensurePolished()  # la police du style, pour mesurer juste
        large = 330 if qui != "autre" else 420
        self.setFixedWidth(min(large, max(QFontMetrics(self.mots.font()).horizontalAdvance(l) for l in contenu.split("\n")) + 36))
        self.setFixedHeight(self.mots.heightForWidth(self.width()))

    def naitre(self):
        self.layout().activate()
        self.cliche = photographier(self.mots)
        self.mots.hide()
        self.a = anime(0.0, 1.0, 300, QEasingCurve.Type.OutBack, self._grandir, self._finir, (self.qui,))

    def _grandir(self, t):
        self.t = t
        self.update()

    def _finir(self):
        self.cliche = None
        self.mots.show()

    def paintEvent(self, _):
        if self.cliche:
            p = QPainter(self)
            p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
            coin = QPointF(self.width() if self.qui == "moi" else 0, self.height())
            p.setOpacity(max(0.0, min(1.0, self.t * 1.6)))
            p.translate(coin)
            p.scale(.72 + .28 * self.t, .72 + .28 * self.t)
            p.translate(-coin)
            p.drawPixmap(0, 0, self.cliche)


class Points(QWidget):
    """Trois points qui ondulent pendant qu'il réfléchit."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(64, 38)
        self.horloge = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer, timeout=self.update)

    def showEvent(self, _):
        self.horloge.start()

    def hideEvent(self, _):
        self.horloge.stop()

    def paintEvent(self, _):
        p, t = QPainter(self), time.perf_counter()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#161619"))
        p.drawRoundedRect(QRectF(self.rect()), 19, 19)
        for k in range(3):
            v = max(0.0, math.sin(t * 5.5 - k * .85))
            p.setBrush(melange(QColor("#5a5a64"), QColor("#b9a8ff"), v))
            p.drawEllipse(QPointF(20 + k * 12, 20 - 4.5 * v), 3 + .8 * v, 3 + .8 * v)


class Fenetre(Carte):
    """La conversation, dans une grande carte qu'on garde ouverte. Ce qu'elle montre vit dans Bureau : la fermer n'efface rien."""
    DRAPEAUX = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window

    def __init__(self, bureau):
        self.bureau, self.prete, self.depuis = bureau, False, 0.0
        super().__init__({"forme": "fenetre"}, lambda *_, **__: bureau.fenetre_fermee())
        self.detachee, self.yeux, self.prete = True, 1.0, True
        self.setWindowTitle(bureau.nom)
        self.move(self.x(), son_ecran().availableGeometry().y() + 60)  # juste sous les yeux
        self.oeil.start()

    def _photographier(self):
        dedans, vue = self.zone.widget(), self.zone.viewport()
        self.corps.layout().activate()
        dedans.layout().activate()
        dedans.resize(self.l - 32, max(self.zone.height(), dedans.layout().sizeHint().height()))
        dedans.move(0, self.zone.height() - dedans.height())  # le bas du fil, là où il s'ouvrira
        vue.resize(self.l - 32, self.zone.height())
        super()._photographier()

    def autoriser(self):
        if time.monotonic() - self.depuis > .5:  # une demande qui surgit sous la souris ne doit pas être acceptée par un clic déjà parti
            dire(geste="accord", oui=True)

    def _fenetre(self, pile):
        self.poser.hide()
        pile.setContentsMargins(16, 9, 16, 14)
        self.statut = QLabel(self.corps)  # à droite des yeux
        self.statut.setGeometry(66, 11, self.l - 130, 26)
        self.fil = QVBoxLayout()
        self.fil.setContentsMargins(0, 0, 8, 0)
        self.fil.setSpacing(8)
        self.fil.addStretch()
        self.points = None
        dedans, self.zone = QWidget(), QScrollArea(widgetResizable=True)
        dedans.setLayout(self.fil)
        self.zone.setWidget(dedans)
        self.zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.zone.setFixedHeight(360)
        self.zone.verticalScrollBar().rangeChanged.connect(lambda _, bas: self.descendre(bas))
        pile.addWidget(self.zone)
        self.tiroir = QWidget()  # l'accord y glisse, sans jamais écraser son contenu
        self.accord = QWidget(self.tiroir, objectName="accord")
        self.accord.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        demande = QVBoxLayout(self.accord)
        demande.setContentsMargins(16, 14, 16, 14)
        self.question, self.detail = texte("", "nom"), QPlainTextEdit(readOnly=True, objectName="detail")
        self.detail.setFixedHeight(110)
        demande.addWidget(self.question)
        demande.addWidget(self.detail)
        self._rang(demande, bouton("Autoriser", self.autoriser, "clair"), bouton("Refuser", lambda: dire(geste="accord", oui=False)))
        pile.addWidget(self.tiroir)
        self.champ, envoi, rang = Saisie(), bouton("↑", lambda: self.champ.envoyer(), "envoi"), QHBoxLayout()
        self.champ.setPlaceholderText("Écris-lui…")
        self.champ.setAccessibleName("Ton message")
        self.champ.setFixedHeight(42)
        self.champ.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.champ.envoye.connect(lambda message: dire(geste="ecrit", texte=message))
        envoi.setFixedSize(40, 40)
        envoi.setAccessibleName("Envoyer")
        rang.addWidget(self.champ)
        rang.addWidget(envoi)
        pile.addLayout(rang)
        self.micro, self.voix, self.vue = (bouton("", lambda quoi=quoi: dire(geste=quoi)) for quoi in ("micro", "voix", "vue"))
        self._rang(pile, self.micro, self.voix, self.vue, bouton("Comptes", lambda: dire(geste="comptes")), self._eteindre())
        for qui, contenu in self.bureau.messages:
            self.ajouter(qui, contenu)
        self.rafraichir()

    def _eteindre(self):
        b = bouton("⏻", lambda: dire(geste="quitter"), "eteint")
        b.setAccessibleName("Éteindre")
        b.setToolTip("Éteindre")
        return b

    def ajouter(self, qui, contenu, anime_la=False):
        bulle, rang = Bulle(contenu, qui, self.zone.widget()), QHBoxLayout()
        if qui == "moi":
            rang.addStretch()
        rang.addWidget(bulle)
        if qui != "moi":
            rang.addStretch()
        self.fil.insertLayout(self.fil.count() - (self.points is not None), rang)  # toujours au-dessus des trois points
        if self.fil.count() > 90:
            vieux = self.fil.takeAt(1)
            vieux.itemAt(0 if vieux.itemAt(0).widget() else 1).widget().deleteLater()
        if anime_la:
            bulle.naitre()

    def descendre(self, bas):
        """Le fil glisse vers le dernier message au lieu d'y sauter."""
        barre = self.zone.verticalScrollBar()
        if getattr(self, "a5", None):
            self.a5.stop()
        if self.cliche or not self.prete or not self.isVisible():
            barre.setValue(bas)
        else:
            self.a5 = anime(float(barre.value()), float(bas), 260, QEasingCurve.Type.OutCubic, lambda v: barre.setValue(round(v)))

    def reflechir(self, oui):
        if oui and not self.points:
            self.points = Points(self.zone.widget())
            self.fil.addWidget(self.points)
        elif not oui and self.points:
            self.fil.removeWidget(self.points)
            self.points.deleteLater()
            self.points = None

    def _sortie(self):
        return self.depart  # elle remonte vers les yeux

    def _tirer(self, vers):
        """Ouvre ou ferme le tiroir de l'accord ; le fil cède exactement la même place."""
        self.ouvert = vers
        haut = self.accord.height()

        def pas(t):
            place = max(0, round(haut * t))
            self.tiroir.setFixedHeight(place)
            self.accord.move(0, place - haut)
            self.zone.setFixedHeight(360 - place)
        if getattr(self, "a6", None):
            self.a6.stop()
        if not self.prete or self.cliche:
            pas(vers)
            if self.prete:
                self._photographier()
        else:
            self.a6 = anime(self.tiroir.height() / max(1, haut), vers, 300, QEasingCurve.Type.OutCubic, pas)

    def colorer(self, couleur):
        """La lueur change comme celle des yeux : bleue, violette quand il réfléchit, dorée pour un accord, rouge micro coupé."""
        but = QColor(couleur)
        if but != getattr(self, "but", None):
            self.but, depart = but, QColor(self.lueur)

            def pas(t):
                self.lueur = melange(depart, but, round(t * 10) / 10)  # dix teintes suffisent, et chacune est gardée
                self.actualiser()
                self.update()
            self.a7 = anime(0.0, 1.0, 320, QEasingCurve.Type.Linear, pas)

    def rafraichir(self):
        b = self.bureau
        contenu, couleur = b.statut
        self.statut.setText(QFontMetrics(self.statut.font()).elidedText(contenu, Qt.TextElideMode.ElideRight, self.statut.width()))
        self.statut.setStyleSheet(f"color: {couleur}; font-size: 13px;")
        for w, actif, oui, non in ((self.micro, b.reglages["micro"], "Micro", "Micro coupé"), (self.voix, b.reglages["voix"], "Voix", "Voix coupée"), (self.vue, b.reglages["vue"], "Vue", "Vue coupée")):
            w.setText(oui if actif else non)
            w.nommer("" if actif else "coupe")
        self.reflechir("réfléchis" in contenu)
        demande = b.accord or {}
        if demande and demande is not getattr(self, "vue_demande", None):
            self.vue_demande, self.depuis = demande, time.monotonic()
        if demande:  # le texte reste pendant que le tiroir se referme
            self.question.setText(demande.get("question", ""))
            self.detail.setPlainText(demande.get("detail", ""))
            self.detail.setVisible(bool(demande.get("detail")))
            self.accord.setFixedWidth(self.l - 32)
            self.accord.layout().invalidate()
            self.accord.setFixedHeight(self.accord.layout().heightForWidth(self.l - 32))
        self.accord.setEnabled(bool(demande))
        if getattr(self, "ouvert", None) != float(bool(demande)):
            self._tirer(float(bool(demande)))
        self.colorer("#ffbe46" if demande else "#9682ff" if "réfléchis" in contenu else "#ff6e5a" if not b.reglages["micro"] else LUEURS["fenetre"])


class Curseur(QWidget):
    """Un curseur de l'assistant : il file en courbe, s'étire avec la vitesse, et fait une onde en cliquant."""
    TEINTES = ("#5abeff", "#be82ff", "#6eeba0")

    def __init__(self, numero, x, y):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.teinte, self.mot, self.onde, self.elan, self.angle, self.taille, self.note = QColor(self.TEINTES[numero % 3]), "", 0.0, 0.0, 0.0, 0.0, numero % 3
        self.dessin = self._dessiner(self.teinte)
        self.resize(260, 90)
        self.point = QPointF(x, y)
        self.move(int(x) - 40, int(y) - 40)
        self.show()
        self.c = anime(0.0, 1.0, 240, QEasingCurve.Type.OutBack, self._grandir, bruit=(f"nait{self.note}", 1, cote(self)))

    def _grandir(self, v):
        self.taille = v
        self.update()

    def rentrer(self, x, y):
        """Il retourne dans les yeux en rapetissant."""
        self.aller(x, y, False, "")
        self.c.stop()
        self.c = anime(self.taille, 0.0, 300, QEasingCurve.Type.InCubic, self._grandir, self.deleteLater, ("rentre", 1, cote(self)))

    @staticmethod
    def _dessiner(teinte):
        """La flèche et sa lueur, dessinées une seule fois : plusieurs curseurs ne coûtent alors presque rien."""
        echelle = QApplication.primaryScreen().devicePixelRatio() * 2  # deux fois trop fine, elle reste nette quand on l'étire
        dessin = QPixmap(int(52 * echelle), int(52 * echelle))
        dessin.setDevicePixelRatio(echelle)
        dessin.fill(Qt.GlobalColor.transparent)
        p = QPainter(dessin)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(12, 12)
        forme = QPainterPath(QPointF(0, 0))
        for a, b in (((3, 26), (4, 28)), ((12, 19), (13, 18.500)), ((25, 18), (26, 16.500))):
            forme.lineTo(*a)
            forme.quadTo(QPointF(a[0] + 1, a[1] + 2 if a[0] < 10 else a[1]), QPointF(*b))
        forme.closeSubpath()
        for k in range(4, 0, -1):
            c = QColor(teinte)
            c.setAlphaF(.15)
            p.strokePath(forme, QPen(c, 3.4 + k * 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.strokePath(forme, QPen(QColor("white"), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.fillPath(forme, QColor("black"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white"))
        for x in (6, 11.5):  # lui aussi a ses petits yeux
            p.drawRoundedRect(QRectF(x, 10.5, 2.8, 4.6), 1.4, 1.4)
        p.end()
        return dessin

    def aller(self, x, y, clic, mot):
        depart, but = QPointF(self.point), QPointF(x, y)
        ecart = but - depart
        loin = (ecart.x() ** 2 + ecart.y() ** 2) ** .5
        coude = (depart + but) / 2 + QPointF(-ecart.y(), ecart.x()) * .16  # une courbe, comme une main
        self.mot = mot

        def pas(t):
            avant = QPointF(self.point)
            self.point = depart * (1 - t) ** 2 + coude * 2 * t * (1 - t) + but * t * t
            v = self.point - avant
            cadence = QApplication.primaryScreen().refreshRate() / 60  # la même allure sur un écran à 60 ou à 144 images
            self.elan += (min(1.0, math.hypot(v.x(), v.y()) * cadence / 60) - self.elan) * .35
            self.angle += (max(-14.0, min(14.0, v.x() * cadence * .5)) - self.angle) * .3  # il se penche dans le virage
            self.move(int(self.point.x()) - 40, int(self.point.y()) - 40)
            bruits.souffler(self, .45 * self.elan, cote(self))
            self.update()

        def arrive():
            elan, angle = self.elan, self.angle
            bruits.souffler(self, 0)

            def poser(t):
                self.elan, self.angle = elan * (1 - t), angle * (1 - t)
                self.update()
            self.d = anime(0.0, 1.0, 220, QEasingCurve.Type.OutBack, poser)
            if clic:
                self.b = anime(0.0, 1.0, 420, QEasingCurve.Type.OutCubic, self._onde, bruit=(f"clic{self.note}", 1, cote(self)))
        self.a = anime(0.0, 1.0, int(min(300, 130 + loin * .2)), QEasingCurve.Type.InOutCubic, pas, arrive)

    def _onde(self, v):
        self.onde = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if 0 < self.onde < 1:
            c = QColor(self.teinte)
            c.setAlphaF(1 - self.onde)
            p.setPen(QPen(c, 3 * (1 - self.onde) + .5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(40, 40), 6 + 28 * self.onde, 6 + 28 * self.onde)
        p.translate(40, 40)
        appui = 1 - .22 * max(0.0, 1 - self.onde * 3) if self.onde else 1.0
        p.rotate(self.angle)
        p.scale(max(.01, self.taille) * appui * (1 + .18 * self.elan), max(.01, self.taille) * appui * (1 - .12 * self.elan))
        p.drawPixmap(QPointF(-12, -12), self.dessin)
        if self.mot:
            p.resetTransform()
            p.setPen(Qt.PenStyle.NoPen)
            police = QFont("Segoe UI Semibold", 9)
            p.setFont(police)
            l = QFontMetrics(police).horizontalAdvance(self.mot) + 20
            p.setBrush(QColor("black"))
            p.drawRoundedRect(QRectF(64, 58, l, 24), 12, 12)
            p.setPen(self.teinte)
            p.drawText(QRectF(64, 58, l, 24), Qt.AlignmentFlag.AlignCenter, self.mot)


class Icone(QSystemTrayIcon):
    """Ses yeux près de l'heure : un clic montre la fenêtre, un clic droit permet de le fermer."""
    def __init__(self, montrer):
        self.images = [self._dessiner(coupe) for coupe in (False, True)]
        super().__init__(self.images[0])
        self.menu = QMenu()
        self.menu.setStyleSheet(STYLE)
        self.menu.setWindowFlags(self.menu.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.menu.aboutToShow.connect(lambda: setattr(self, "a", anime(0.0, 1.0, 140, QEasingCurve.Type.OutCubic, self.menu.setWindowOpacity, bruit=("relache",))))
        self.menu.addAction("Montrer la fenêtre", montrer)
        self.micro = self.menu.addAction("Couper le micro", lambda: dire(geste="micro"))
        self.menu.addAction("Mes comptes", lambda: dire(geste="comptes"))
        self.menu.addAction("Mon micro et mon casque", lambda: dire(geste="son"))
        self.menu.addAction("Sa voix et son volume", lambda: dire(geste="timbre"))
        self.loupiot = self.menu.addAction("Parler loupiot", lambda: dire(geste="loupiot"))
        self.menu.addAction("Signaler un problème", lambda: dire(geste="probleme"))
        self.bruits = self.menu.addAction("Couper ses bruits", lambda: dire(geste="bruits"))
        self.demarrage = self.menu.addAction("Démarrer avec Windows", lambda: dire(geste="demarrage"))
        self.menu.addAction("Redémarrer", lambda: dire(geste="redemarrer"))
        self.quitter = self.menu.addAction("Fermer", lambda: dire(geste="quitter"))
        self.setContextMenu(self.menu)
        self.activated.connect(lambda raison: raison == self.ActivationReason.Trigger and montrer())

    @staticmethod
    def _dessiner(coupe):
        dessin = QPixmap(64, 64)
        dessin.fill(Qt.GlobalColor.transparent)
        p = QPainter(dessin)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#5a5a66"), 3))  # un bord, pour rester visible sur une barre noire
        p.setBrush(QColor("black"))
        p.drawRoundedRect(QRectF(2, 8, 60, 48), 22, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white"))
        for x in (16, 37):
            p.drawEllipse(QRectF(x, 20, 11, 24))
        if coupe:
            p.setPen(QPen(QColor("#ff5f55"), 7))
            p.drawLine(10, 56, 54, 8)
        p.end()
        return QIcon(dessin)

    def ecouter(self, actif, touche=""):
        self.setIcon(self.images[not actif])
        self.micro.setText(("Couper le micro" if actif else "Rallumer le micro") + (f"   ({touche})" if touche else ""))

    def nommer(self, nom):
        self.setToolTip(nom)
        self.quitter.setText(f"Fermer {nom}")
        self.show()


class Bureau(QObject):
    """Une carte à la fois sous les yeux ; les détachées vivent leur vie."""
    recu, fini = pyqtSignal(str), pyqtSignal()

    def __init__(self):
        super().__init__()
        self.attachee, self.toutes, self.curseurs, self.icone = None, [], {}, Icone(self.montrer)
        self.fenetre, self.pour_accord, self.nom, self.messages, self.accord = None, False, "", [], None
        self.statut, self.reglages = ("", "#a8a8b0"), {"micro": True, "voix": True, "vue": True, "demarrage": False}
        self.recu.connect(self.traiter)
        self.sortie = self  # aucune encore

    def sonoriser(self, sortie):
        """Ses bruits sortent là où elle parle. Dans un fil à part : les fabriquer prend une demi-seconde."""
        self.sortie = sortie
        threading.Thread(target=lambda: (bruits.pygame.mixer.quit(), bruits.preparer(bruits.FENETRES, sortie)), daemon=True).start()

    def traiter(self, ligne):
        global _lieu
        m = json.loads(ligne)
        _lieu = m.get("lieu", _lieu)
        if not isinstance(m.get("carte", {}), dict):
            return
        if m.get("muette"):
            bruits.taire(1.5)  # le temps que tout ce qui part de là ait fini de bouger
        if "icone" in m:
            self.nom = str(m["icone"])
            self.icone.nommer(self.nom)
        elif "dit" in m:
            self.messages = [*self.messages[-79:], m["dit"]]
            if self.fenetre:
                self.fenetre.ajouter(*m["dit"], anime_la=True)
        elif "statut" in m or "reglages" in m:
            self.statut, self.reglages = tuple(m.get("statut", self.statut)), m.get("reglages", self.reglages)
            self.icone.ecouter(self.reglages["micro"], self.reglages.get("touche", ""))
            self.icone.demarrage.setText("Ne plus démarrer avec Windows" if self.reglages.get("demarrage") else "Démarrer avec Windows")
            self.icone.loupiot.setText("Parler avec des mots" if self.reglages.get("loupiot") else "Parler loupiot")
            self.icone.bruits.setText("Couper ses bruits" if self.reglages.get("bruits", True) else "Remettre ses bruits")
            bruits.regler(self.reglages.get("volume", 0))
            gain = self.reglages.get("gain", bruits.gain)
            if self.reglages.get("sortie", self.sortie) != self.sortie or gain != bruits.gain:
                bruits.gain = gain
                self.sonoriser(self.reglages.get("sortie"))
            if self.fenetre:
                self.fenetre.rafraichir()
        elif "fenetre" in m:
            self.montrer() if m["fenetre"] else self.fenetre and self.fenetre.fermer()
        elif "accord" in m:
            self.demander(m["accord"])
        elif "curseurs" in m:
            echelle = QApplication.primaryScreen().devicePixelRatio()  # l'assistant compte en vrais points, Qt en points logiques
            for c in m["curseurs"]:
                if c["id"] not in self.curseurs:  # ils naissent sous les yeux
                    haut = son_ecran().geometry()
                    self.curseurs[c["id"]] = Curseur(c["id"], haut.center().x(), haut.y() + 30)
                self.curseurs[c["id"]].aller(c["x"] / echelle, c["y"] / echelle, c["clic"], c["texte"])
            if not m["curseurs"]:
                for c in self.curseurs.values():
                    haut = son_ecran().geometry()
                    c.rentrer(haut.center().x(), haut.y() + 30)  # et y retournent
                self.curseurs = {}
        elif m.get("ordre") == "detacher" and self.attachee:
            self.attachee.detacher()
        elif m.get("ordre") == "fermer":
            for c in list(self.toutes):
                c.fermer()
        elif "carte" in m:
            if self.attachee:
                # un minuteur en cours n'est jamais perdu : il se détache
                self.attachee.detacher() if self.attachee.c["forme"] == "minuteur" else self.attachee.fermer()
            self.attachee = {"secret": Secret, "reveil": Reveil}.get(m["carte"]["forme"], Carte)(m["carte"], self.fermee)
            self.toutes.append(self.attachee)
            dire(geste="ouverte")
        if self.fenetre:
            self.fenetre.actualiser()

    def montrer(self):
        self.pour_accord = False
        self._ouvrir()
        self.fenetre.activateWindow()
        self.fenetre.champ.setFocus()

    def _ouvrir(self):
        if not self.fenetre:
            self.fenetre = Fenetre(self)
        self.fenetre.showNormal()
        self.fenetre.raise_()

    def demander(self, accord):
        """La fenêtre vient d'elle-même pour une demande d'accord, et repart si elle n'était pas ouverte."""
        self.accord = accord
        if accord:
            self.pour_accord = self.pour_accord or not self.fenetre
            self._ouvrir()
        if self.fenetre:
            self.fenetre.rafraichir()
            if not accord and self.pour_accord:
                self.fenetre.fermer()

    def fenetre_fermee(self):
        self.fenetre, self.pour_accord = None, False

    def fermee(self, carte, garder=False):
        if not garder:
            self.toutes.remove(carte)
        if carte is self.attachee:
            self.attachee = None
            dire(geste="fermee", avalee=not garder, muette=bruits.silencieuse())  # détachée, elle s'en va ; fermée, elle rentre dans les yeux


def se_presenter(application):
    """Dans la barre des tâches, ses fenêtres portent son logo, et non celui de Python. Dessiné en mémoire : au premier démarrage, le fichier d'icône n'existe pas encore."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(logo.IDENTITE)
    icone = QIcon()
    for cote in (16, 20, 24, 32, 40, 48):
        points = logo.dessiner(cote).tobytes()
        icone.addPixmap(QPixmap.fromImage(QImage(points, cote, cote, QImage.Format.Format_RGBA8888)))
    application.setWindowIcon(icone)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.excepthook = lambda *erreur: traceback.print_exception(*erreur)  # sans cela, Qt ferme tout à la première erreur
    application = QApplication(sys.argv)
    application.setQuitOnLastWindowClosed(False)
    se_presenter(application)
    bureau = Bureau()
    bureau.fini.connect(application.quit)

    def ecouter():
        for ligne in sys.stdin:
            bureau.recu.emit(ligne)
        bureau.fini.emit()  # JARVIS s'est éteint
    threading.Thread(target=ecouter, daemon=True).start()
    application.exec()
