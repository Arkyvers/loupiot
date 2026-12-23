"""Le son de Windows : régler le volume exactement, et savoir si un autre programme utilise le micro (un appel, une réunion)."""
import os
import re
from ctypes import HRESULT, POINTER, c_float, c_int, c_uint, c_void_p, cast

import psutil
from comtypes import COMMETHOD, GUID, COMError, CoCreateInstance, CoInitialize, IUnknown

LECTURE, CAPTURE, ACTIF = 0, 1, 1


def _vides(combien):
    return [COMMETHOD([], HRESULT, f"_vide{k}") for k in range(combien)]


class _Session(IUnknown):  # IAudioSessionControl2
    _iid_ = GUID("{bfb7ff88-7239-4fc9-8fa2-07c950be9c6d}")
    _methods_ = [COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int), "etat")), *_vides(10), COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(c_uint), "numero"))]


class _Sessions(IUnknown):  # IAudioSessionEnumerator
    _iid_ = GUID("{e2f5bb11-0570-40ca-acdd-3aa01277dee8}")
    _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int), "n")), COMMETHOD([], HRESULT, "GetSession", (["in"], c_int, "i"), (["out"], POINTER(POINTER(IUnknown)), "s"))]


class _Gerant(IUnknown):  # IAudioSessionManager2
    _iid_ = GUID("{77aa99a0-1bd6-484f-8bc7-2c654c9a9b6f}")
    _methods_ = [*_vides(2), COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(_Sessions)), "e"))]


class _Volume(IUnknown):  # IAudioEndpointVolume
    _iid_ = GUID("{5cdf2c82-841e-4546-9722-0cf74078229a}")
    _methods_ = [*_vides(4), COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float, "niveau"), (["in"], c_void_p, "contexte")), *_vides(1),
                 COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "niveau"))]


class _Appareil(IUnknown):  # IMMDevice
    _iid_ = GUID("{d666063f-1587-4e43-81f1-b948e807363f}")
    _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], c_uint, "contexte"), (["in"], c_void_p, "options"), (["out"], POINTER(c_void_p), "objet"))]


class _Appareils(IUnknown):  # IMMDeviceCollection
    _iid_ = GUID("{0bd7a1be-7a1a-44db-8397-cc5392387b5e}")
    _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "n")), COMMETHOD([], HRESULT, "Item", (["in"], c_uint, "i"), (["out"], POINTER(POINTER(_Appareil)), "a"))]


class _Annuaire(IUnknown):  # IMMDeviceEnumerator
    _iid_ = GUID("{a95664d2-9614-4f35-a746-de8db63617e6}")
    _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "sens"), (["in"], c_uint, "etats"), (["out"], POINTER(POINTER(_Appareils)), "liste")),
                 COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "sens"), (["in"], c_int, "role"), (["out"], POINTER(POINTER(_Appareil)), "a"))]


def _annuaire():
    CoInitialize()
    return CoCreateInstance(GUID("{bcde0395-e52f-467c-8e3d-c4579291692e}"), _Annuaire)


def _ouvrir(appareil, quoi):
    return cast(appareil.Activate(quoi._iid_, 23, None), POINTER(quoi))


def volume(niveau=None):
    """Règle le volume de Windows de 0 à 100, et rend le volume actuel."""
    reglage = _ouvrir(_annuaire().GetDefaultAudioEndpoint(LECTURE, 1), _Volume)
    if niveau is not None:
        reglage.SetMasterVolumeLevelScalar(max(0, min(100, niveau)) / 100, None)
    return round(reglage.GetMasterVolumeLevelScalar() * 100)


def qui_ecoute():
    """Les numéros des programmes qui se servent d'un micro en ce moment."""
    numeros, micros = set(), _annuaire().EnumAudioEndpoints(CAPTURE, 1)
    for k in range(micros.GetCount()):
        sessions = _ouvrir(micros.Item(k), _Gerant).GetSessionEnumerator()
        for n in range(sessions.GetCount()):
            session = sessions.GetSession(n).QueryInterface(_Session)
            if session.GetState() == ACTIF:
                numeros.add(session.GetProcessId())
    return numeros - {0}


# Ceux-là gardent le micro ouvert toute la journée sans que personne ne parle à quelqu'un.
PERMANENTS = re.compile(r"nvidia|nvcontainer|broadcast|voicemeeter|audiodg|svchost|wavelink|steelseries|razer|krisp|equalizer|obs\d*|searchhost|textinputhost", re.I)


def en_appel():
    """Vrai si un autre programme écoute aussi : l'utilisateur parle sans doute à quelqu'un."""
    try:
        for numero in qui_ecoute() - {os.getpid()}:
            if not PERMANENTS.search(psutil.Process(numero).name()):
                return True
        return False
    except psutil.Error:
        return False
    except (OSError, COMError):  # aucun micro, ou service audio arrêté
        return False
