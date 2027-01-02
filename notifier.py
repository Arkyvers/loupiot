"""Prévenir le téléphone quand l'application y est fermée (Web Push, norme RFC 8030 et 8292).
Le message envoyé chez Apple, Google ou Mozilla est **vide** : il dit seulement « réveille l'application ». Le texte, lui, se lit sur ce PC, par Tailscale. Rien de ce que dit l'utilisateur ne passe ailleurs.
La clé est faite et signée par Windows (bcrypt.dll) ; elle vit dans le coffre de Windows, avec l'abonnement du téléphone."""
import base64
import ctypes
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from urllib.parse import urlsplit

import coffre

COFFRE = "notifications"
SERVICES = re.compile(r"(?:web\.push\.apple\.com|[\w-]+\.push\.apple\.com|fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|[\w-]+\.notify\.windows\.com)")  # jamais ailleurs : l'adresse vient du téléphone
CONTACT = "https://example.com"  # Apple exige une adresse ici ; celle-ci, réservée aux exemples, ne désigne personne
ECS2, TAILLE = 0x32534345, 32  # BCRYPT_ECDSA_PRIVATE_P256_MAGIC ; octets par nombre
_jetons = {}  # {(service, notre clé): (jeton, jusqu'à quand)} : Apple ne veut pas qu'il change plus d'une fois par heure
en_attente = []  # [(moment, texte)] : ce que le téléphone viendra lire


def _b64(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def _verifier(code):
    if code & 0xFFFFFFFF:
        raise OSError(f"bcrypt {code & 0xFFFFFFFF:#x}")


def _cng(algorithme="ECDSA_P256"):
    b, h = ctypes.windll.bcrypt, ctypes.c_void_p()
    _verifier(b.BCryptOpenAlgorithmProvider(ctypes.byref(h), ctypes.c_wchar_p(algorithme), None, 0))
    return b, h


def _nouvelle_cle():
    """Les octets d'une paire de clés P-256 : en-tête, X, Y, puis le secret."""
    b, h = _cng()
    cle, recu, forme = ctypes.c_void_p(), wintypes.ULONG(), ctypes.create_string_buffer(8 + 3 * TAILLE)
    try:
        _verifier(b.BCryptGenerateKeyPair(h, ctypes.byref(cle), 256, 0))
        _verifier(b.BCryptFinalizeKeyPair(cle, 0))
        _verifier(b.BCryptExportKey(cle, None, ctypes.c_wchar_p("ECCPRIVATEBLOB"), forme, len(forme), ctypes.byref(recu), 0))
        return forme.raw[:recu.value]
    finally:
        cle and b.BCryptDestroyKey(cle)
        b.BCryptCloseAlgorithmProvider(h, 0)


def _signer(octets, texte):
    """La signature ES256 : deux nombres de 32 octets, comme la veut la norme."""
    b, h = _cng()
    cle, recu, empreinte, signature = ctypes.c_void_p(), wintypes.ULONG(), hashlib.sha256(texte).digest(), ctypes.create_string_buffer(2 * TAILLE)
    try:
        _verifier(b.BCryptImportKeyPair(h, None, ctypes.c_wchar_p("ECCPRIVATEBLOB"), ctypes.byref(cle), octets, len(octets), 0))
        _verifier(b.BCryptSignHash(cle, None, empreinte, len(empreinte), signature, len(signature), ctypes.byref(recu), 0))
        return signature.raw[:recu.value]
    finally:
        cle and b.BCryptDestroyKey(cle)
        b.BCryptCloseAlgorithmProvider(h, 0)


def _garde():
    try:
        return json.loads(coffre.lire(COFFRE) or "{}")
    except ValueError:
        return {}


def _cle():
    garde = _garde()
    if "cle" not in garde:
        garde["cle"] = base64.b64encode(_nouvelle_cle()).decode()
        coffre.garder(COFFRE, json.dumps(garde))
    return base64.b64decode(garde["cle"])


def publique():
    """Ce que le téléphone donne à Apple en s'abonnant : notre clé publique."""
    return _b64(b"\x04" + _cle()[8:8 + 2 * TAILLE])


def abonner(abonnement):
    """Garde l'adresse de notification du téléphone. ValueError si elle n'est pas celle d'un service connu."""
    adresse = str((abonnement or {}).get("endpoint") or "")
    u = urlsplit(adresse)
    if u.scheme != "https" or not SERVICES.fullmatch(u.hostname or "") or u.port not in (None, 443) or len(adresse) > 2000:
        raise ValueError("adresse de notification inconnue")
    _cle()
    coffre.garder(COFFRE, json.dumps({**_garde(), "adresse": adresse}))


def desabonner():
    garde = _garde()
    if garde.pop("adresse", None):
        coffre.garder(COFFRE, json.dumps(garde))


def abonne():
    return bool(_garde().get("adresse"))


def jeton(adresse, maintenant=None):
    """La preuve que c'est bien ce PC qui écrit (VAPID), valable douze heures et refaite au bout de six."""
    u, maintenant = urlsplit(adresse), maintenant or time.time()
    service = f"{u.scheme}://{u.netloc}"
    garde, jusqu_a = _jetons.get((service, publique()), ("", 0))
    if maintenant < jusqu_a:
        return garde
    morceaux = ".".join(_b64(json.dumps(m, separators=(",", ":")).encode()) for m in ({"typ": "JWT", "alg": "ES256"}, {"aud": service, "exp": int(maintenant) + 43200, "sub": CONTACT}))
    _jetons[service, publique()] = f"{morceaux}.{_b64(_signer(_cle(), morceaux.encode()))}", maintenant + 21600
    return _jetons[service, publique()][0]


def prevenir(texte):
    """Réveille l'application fermée. Le texte attend ici qu'elle vienne le lire. Vrai si le service a accepté."""
    if not (adresse := _garde().get("adresse")):
        return False
    en_attente[:] = [*en_attente[-4:], (time.time(), " ".join(str(texte).split())[:180])]
    requete = urllib.request.Request(adresse, b"", {"TTL": "3600", "Urgency": "high", "Content-Length": "0", "Authorization": f"vapid t={jeton(adresse)}, k={publique()}"}, method="POST")
    try:
        with urllib.request.urlopen(requete, timeout=10) as reponse:
            return reponse.status in (200, 201, 202)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            desabonner()  # l'application a été retirée du téléphone
        print("Notification :", e.code)
    except OSError as e:
        print("Notification :", type(e).__name__)
    return False


def dernier():
    """Ce que le téléphone doit afficher, s'il vient le lire dans les deux minutes."""
    return next((texte for quand, texte in reversed(en_attente) if time.time() - quand < 120), "")
