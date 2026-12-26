"""L'accueil d'un nouvel utilisateur : son prénom, le nom de l'assistant, puis le cerveau à télécharger. Rien ne part avant son clic."""
import json
import os
import shutil
import subprocess
import tempfile
import sys
import threading
import time
import urllib.request
from pathlib import Path

import psutil
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QLineEdit

import cartes
import cerveau
import profil

OLLAMA = Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"))
INSTALLEUR = "https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
TAILLES = {"qwen3.5:9b": 6.6, "qwen3.5:4b": 3.4}  # Go


def memoire_graphique():
    """En Mo ; 0 sans carte NVIDIA."""
    try:
        sortie = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return max(int(ligne) for ligne in sortie.split())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0


def choisir_modele():
    return "qwen3.5:9b" if memoire_graphique() >= 7500 else "qwen3.5:4b"


def repond():
    try:
        urllib.request.urlopen(cerveau.OLLAMA + "tags", timeout=2).close()
        return True
    except OSError:
        return False


def present():
    try:
        return cerveau.modele_local()
    except OSError:
        return None


def telecharger(url, fichier, avance):
    with urllib.request.urlopen(url, timeout=30) as source, open(fichier, "wb") as cible:
        total, recu = int(source.headers.get("Content-Length") or 0), 0
        while bloc := source.read(1 << 20):
            cible.write(bloc)
            recu += len(bloc)
            avance("Téléchargement d'Ollama", recu, total)
    if total and recu != total:
        raise RuntimeError("Le téléchargement s'est coupé. Réessaie.")


def signature_valide(fichier):
    """Windows confirme que le fichier vient bien d'Ollama et n'a pas été modifié."""
    commande = "$s = Get-AuthenticodeSignature -LiteralPath $env:FICHIER; if ($s.Status -eq 'Valid') { $s.SignerCertificate.Subject }"
    sujet = subprocess.run(["powershell", "-NoProfile", "-Command", commande], env={**os.environ, "FICHIER": str(fichier)}, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    return "ollama" in sujet.lower()


def installer_ollama(avance, neuf=False):
    if neuf or not OLLAMA.exists():
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "OllamaSetup.exe"
            telecharger(INSTALLEUR, fichier, avance)
            if not signature_valide(fichier):
                raise RuntimeError("Le fichier reçu n'est pas signé par Ollama. Je ne l'installe pas.")
            avance("Installation d'Ollama", 0, 0)
            subprocess.run([str(fichier), "/VERYSILENT", "/NORESTART"], check=True)
    if not repond():
        subprocess.Popen([str(OLLAMA)])
    for _ in range(60):
        if repond():
            return
        time.sleep(1)
    raise RuntimeError("Ollama ne démarre pas. Redémarre le PC et réessaie.")


class TropAncien(RuntimeError):
    """La version d'Ollama déjà présente ne connaît pas encore ce modèle."""


def telecharger_modele(modele, avance):
    requete = urllib.request.Request(cerveau.OLLAMA + "pull", json.dumps({"model": modele}).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=300) as lignes:
        for ligne in lignes:
            etat = json.loads(ligne)
            if "newer version" in str(etat.get("error")):
                raise TropAncien("Ton Ollama est trop ancien.")
            if etat.get("error"):
                raise RuntimeError("Le téléchargement a échoué. Vérifie ta connexion et réessaie : il reprendra où il en était.")
            if etat.get("total"):
                avance("Téléchargement de son cerveau", etat.get("completed", 0), etat["total"])
    if not present():
        raise RuntimeError("Son cerveau n'est pas arrivé en entier. Réessaie.")


def preparer(modele, avance):
    if not repond():
        installer_ollama(avance)
    if not present():
        try:
            telecharger_modele(modele, avance)
        except TropAncien:
            installer_ollama(avance, neuf=True)
            telecharger_modele(modele, avance)


def a_telecharger(modele):
    """Les Go restants, téléchargement d'Ollama compris."""
    return (0 if OLLAMA.exists() or repond() else 2.1) + (0 if present() else TAILLES[modele])


class Accueil(cartes.Carte):
    """La première rencontre, dessinée comme le reste. Rien n'est téléchargé avant son clic."""
    DRAPEAUX = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
    avancer, finir = pyqtSignal(str, float, float), pyqtSignal(str)

    def __init__(self):
        cartes.LARGEURS["accueil"], cartes.LUEURS["accueil"] = 460, "#5abeff"
        self.modele, self.occupe = choisir_modele(), False
        super().__init__({"forme": "accueil", "titre": "Faisons connaissance"}, lambda *_, **__: QTimer.singleShot(300, QApplication.quit))
        self.detachee, self.yeux = True, 1.0
        self.setWindowTitle("Bienvenue")
        ecran = QApplication.primaryScreen().availableGeometry()
        self.move(self.x(), ecran.y() + max(20, (ecran.height() - self.height()) // 2))
        self.oeil.start()
        self.avancer.connect(self.montrer)
        self.finir.connect(self.conclure)
        QTimer.singleShot(600, lambda: (self.activateWindow(), self.prenom.setFocus()))

    def _accueil(self, pile):
        self.poser.hide()
        self.prenom, self.nom = self.champ(pile, "Ton prénom", ""), self.champ(pile, "Son nom : dis-le pour lui parler", "Loupiot")
        self.nom.returnPressed.connect(self.partir)
        self.prenom.returnPressed.connect(self.nom.setFocus)
        go, libre = a_telecharger(self.modele), shutil.disk_usage(Path.home()).free / 1e9
        virgule = lambda n: f"{n:.1f}".replace(".", ",")
        mots = ["Il réfléchit, écoute et parle sur ton PC : gratuit, sans compte. Ta voix ne part nulle part, et tu peux couper son micro quand tu veux."]
        if go:
            mots.append(f"Pour cela, il télécharge Ollama et Qwen 3.5, environ {virgule(go)} Go. Il te reste {libre:.0f} Go.")
        if not memoire_graphique():
            mots.append("Sans carte graphique NVIDIA, il répondra plus lentement.")
        if psutil.virtual_memory().total < 7.5 * 2**30:
            mots.append("Ton PC a peu de mémoire : il risque de ramer. Seize gigaoctets sont conseillés.")
        pile.addWidget(cartes.texte("\n\n".join(mots), "doux"))
        self.jauge = cartes.Jauge("Téléchargement")
        place = self.jauge.sizePolicy()
        place.setRetainSizeWhenHidden(True)  # sa place est prévue : rien ne se tasse quand elle apparaît
        self.jauge.setSizePolicy(place)
        self.jauge.hide()
        pile.addWidget(self.jauge)
        self.etat = cartes.texte("")
        self.etat.setFixedHeight(38)
        pile.addWidget(self.etat)
        self.bouton = cartes.bouton("Télécharger et démarrer" if go else "Démarrer", self.partir, "clair")
        self._rang(pile, self.bouton)
        if go and libre < go + 5:
            self.etat.setText("Il manque de la place sur ton disque. Libère-la, puis relance.")
            self.bouton.setEnabled(False)

    def champ(self, pile, titre, valeur):
        champ = QLineEdit(valeur)
        champ.setAccessibleName(titre)
        pile.addWidget(cartes.texte(titre))
        pile.addWidget(champ)
        return champ

    def montrer(self, quoi, fait, total):
        self.etat.setText(f"{quoi}…")
        if total:
            self.jauge.show()
            self.jauge.aller(100 * fait / total, f"{fait / 1e9:.1f} sur {total / 1e9:.1f} Go".replace(".", ","))

    def partir(self):
        if self.occupe or not self.bouton.isEnabled():
            return
        prenom, nom = self.prenom.text(), self.nom.text()
        for qui, valeur, champ in (("utilisateur", prenom, self.prenom), ("assistant", nom, self.nom)):
            if refus := profil.refuser(qui, valeur):
                self.etat.setText(refus)
                champ.setFocus()
                return
        self.occupe = True
        self.bouton.setEnabled(False)
        self.etat.setText("Je prépare tout…")
        threading.Thread(target=self.travailler, args=(prenom, nom), daemon=True).start()

    def travailler(self, prenom, nom):
        dernier = [0.0]

        def avance(quoi, fait, total):
            if time.monotonic() - dernier[0] > .2 or not total:  # cinq fois par seconde suffisent à l'œil
                dernier[0] = time.monotonic()
                self.avancer.emit(quoi, float(fait), float(total))
        try:
            preparer(self.modele, avance)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
            print("Accueil :", type(e).__name__, e)
            self.finir.emit(str(e) if isinstance(e, RuntimeError) else "Le téléchargement a échoué. Vérifie ta connexion et réessaie : il reprendra où il en était.")
            return
        profil.nommer("assistant", nom)
        profil.nommer("utilisateur", prenom)  # en dernier : ce réglage dit que l'accueil est terminé
        self.finir.emit("")

    def conclure(self, probleme):
        self.occupe = False
        if probleme:
            self.etat.setText(probleme)
            self.bouton.setText("Réessayer")
            self.bouton.setEnabled(True)
        else:
            self.fermer()


if __name__ == "__main__":
    application = QApplication(sys.argv)
    application.setQuitOnLastWindowClosed(False)
    cartes.se_presenter(application)
    fenetre = Accueil()
    application.exec()
