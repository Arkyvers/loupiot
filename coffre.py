"""Le coffre de Windows, pour les comptes branchés. Chaque version de l'assistant a ses propres noms : aucune ne voit les comptes d'une autre."""
import sys

import pywintypes
import win32cred

PREFIXE = "Loupiot/"  # remplacé à la fabrication de la version partagée
COMPTES = ("mails", "agenda", "tele", "samsung", "govee", "hue", "wiz", "alexa", "google", "secours", "nvidia", "telephone")


def lire(nom):
    try:
        return win32cred.CredRead(PREFIXE + nom, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"].decode("utf-16-le")
    except pywintypes.error:
        return None


def garder(nom, valeur):
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": PREFIXE + nom, "UserName": nom, "CredentialBlob": valeur, "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE})


def effacer(nom):
    try:
        win32cred.CredDelete(PREFIXE + nom, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error:
        pass  # rien n'était branché


if __name__ == "__main__" and sys.argv[1:] == ["vider"]:  # lancé par le désinstalleur : aucun accès ne reste derrière
    for compte in COMPTES:
        effacer(compte)
