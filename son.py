"""Le son de Windows : régler le volume exactement, et savoir si un autre programme utilise le micro (un appel, une réunion)."""
import os
import re
import threading
import time
from collections import deque
from ctypes import HRESULT, POINTER, Structure, byref, c_float, c_int, c_longlong, c_uint, c_ulonglong, c_ushort, c_void_p, cast, string_at

import numpy as np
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


class _Crete(IUnknown):  # IAudioMeterInformation
    _iid_ = GUID("{c02216f6-8c67-4b5b-9d00-d008e73e0064}")
    _methods_ = [COMMETHOD([], HRESULT, "GetPeakValue", (["out"], POINTER(c_float), "crete"))]


class _Reglage(IUnknown):  # ISimpleAudioVolume : la ligne d'un programme dans le mélangeur de Windows
    _iid_ = GUID("{87ce5498-68d6-44e5-9215-6da47ef883d8}")
    _methods_ = [COMMETHOD([], HRESULT, "SetMasterVolume", (["in"], c_float, "niveau"), (["in"], c_void_p, "contexte")), COMMETHOD([], HRESULT, "GetMasterVolume", (["out"], POINTER(c_float), "niveau")),
                 COMMETHOD([], HRESULT, "SetMute", (["in"], c_int, "coupe"), (["in"], c_void_p, "contexte")), COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(c_int), "coupe"))]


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


def plein_volume():
    """Remet l'assistant à fond dans le mélangeur de Windows, et lui seul : son volume se règle chez lui. Vrai si Windows le retenait (à 27 % chez Untel le 26/12/2026, sans que rien ne le montre)."""
    retenu, siens = False, {os.getpid(), *(p.pid for p in psutil.Process().children(recursive=True))}
    try:
        sorties = _annuaire().EnumAudioEndpoints(LECTURE, 1)
        for k in range(sorties.GetCount()):
            seances = _ouvrir(sorties.Item(k), _Gerant).GetSessionEnumerator()
            for n in range(seances.GetCount()):
                seance = seances.GetSession(n)
                if seance.QueryInterface(_Session).GetProcessId() in siens:
                    reglage = seance.QueryInterface(_Reglage)
                    if reglage.GetMasterVolume() < .99 or reglage.GetMute():
                        reglage.SetMasterVolume(1.0, None), reglage.SetMute(0, None)
                        retenu = True
    except (OSError, COMError) as e:
        print("Mélangeur de Windows :", type(e).__name__, e)
    return retenu


def joue(secondes=.6):
    """Un autre programme fait-il entendre quelque chose en ce moment ? Sa voix et ses bruits à elle ne comptent pas."""
    toutes, siens = _ouvrir(_annuaire().GetDefaultAudioEndpoint(LECTURE, 1), _Gerant).GetSessionEnumerator(), {os.getpid(), *(p.pid for p in psutil.Process().children(recursive=True))}
    seances = [toutes.GetSession(k) for k in range(toutes.GetCount())]
    cretes, fin = [s.QueryInterface(_Crete) for s in seances if s.QueryInterface(_Session).GetProcessId() not in siens], time.monotonic() + secondes
    while time.monotonic() < fin:
        if any(crete.GetPeakValue() > .001 for crete in cretes):
            return True
        time.sleep(.03)
    return False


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


def _lisible(nom):
    """PyAudio lit parfois les accents de travers : « RÃ©seau » est « Réseau »."""
    try:
        return nom.encode("cp1252").decode("utf-8")
    except UnicodeError:
        return nom


def micros():
    """{nom: numéro} des micros branchés. Le nom entier vient de WASAPI ; le numéro de MME, le chemin de « celui de Windows », où Windows s'occupe de la cadence.
    Jamais DirectSound : sur un Windows 11 récent, il rend du bruit deux mille fois trop vite (26/12/2026)."""
    import pyaudio
    audio = pyaudio.PyAudio()
    try:
        genres = [audio.get_host_api_info_by_index(k)["type"] for k in range(audio.get_host_api_count())]
        tous = [a for k in range(audio.get_device_count()) if (a := audio.get_device_info_by_index(k))["maxInputChannels"]]
        entiers, coupes = ([(_lisible(a["name"]), a["index"]) for a in tous if genres[a["hostApi"]] == genre] for genre in (pyaudio.paWASAPI, pyaudio.paMME))
        trouves = {}
        for nom, _ in entiers:
            if memes := [m for m in coupes if nom.startswith(m[0])]:  # MME coupe les noms à 31 lettres
                trouves[nom] = memes[0][1]
                coupes.remove(memes[0])  # deux micros presque du même nom : chacun le sien
        return trouves
    except OSError:
        return {}
    finally:
        audio.terminate()


def sorties():
    """Les noms des casques et haut-parleurs branchés, tels que pygame sait les ouvrir."""
    import pygame
    try:
        from pygame._sdl2 import audio
        return list(audio.get_audio_device_names(False))
    except (ImportError, RuntimeError):  # sans aucune sortie, cette partie de pygame lève une autre erreur que pygame.error
        return []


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


def force(son):
    """La force d'une voix (son à 16 kHz), sans ses silences."""
    return float(np.percentile(np.sqrt((son[:len(son) // 800 * 800].reshape(-1, 800) ** 2).mean(1)), 90)) if len(son) >= 800 else 0.0


class Guet:
    """Voit passer le son du micro pendant que l'écoute attend la fin de la phrase : l'assistant sait qu'on lui parle dès la première demi-seconde.
    Il règle aussi le seuil de l'écoute, dans le silence seulement : SpeechRecognition le relevait pendant la phrase et en coupait la fin, dite plus doucement (4 sur 30 le 25/12/2026).
    `est_lui(son brut, début)` dit si c'est la voix de l'utilisateur. Rien n'est gardé."""
    DEBUT, PAUSE, FENETRE = .35, .6, .8  # secondes : de voix pour s'y intéresser, de silence pour finir une phrase, de son à examiner

    BRUIT = 3  # secondes sans aucun creux : ce n'est pas une voix, le seuil passe au-dessus
    PLANCHER = 60  # même dans un silence parfait, moins que ça n'est pas une voix : une voix basse fait 100 à 300

    def __init__(self, flux, cadence, capteur, est_lui):
        self.flux, self.cadence, self.capteur, self.est_lui = flux, cadence, capteur, est_lui
        capteur.dynamic_energy_threshold = False
        self._forces = deque()
        self.reconnue, self.debut_voix, self.dernier_fort = False, 0.0, -1e9
        self._blocs, self._forts = deque(), 0
        self._ouvert, self._recu = None, 0.0

    def read(self, n):
        bloc, moment = self.flux.read(n), time.monotonic()
        if not bloc:
            return bloc  # le micro vient de se fermer
        self._ouvert, self._recu = self._ouvert or moment, self._recu + n / self.cadence
        if self._recu > 2 * (moment - self._ouvert) + 3:  # trois secondes de son en un instant : ce n'est pas un micro qui écoute
            raise OSError("ce micro rend du bruit sans attendre")
        energie = float(np.sqrt(np.mean(np.frombuffer(bloc, np.int16).astype(np.float32) ** 2)))
        self._regler(energie, n, moment)
        if energie > self.capteur.energy_threshold:
            if moment - self.dernier_fort > self.PAUSE:
                self._blocs.clear()
                self._forts = 0
            self.dernier_fort, self._forts = moment, self._forts + n
        self._blocs.append(bloc)
        while len(self._blocs) * n > self.FENETRE * self.cadence:
            self._blocs.popleft()
        if self._forts >= self.DEBUT * self.cadence:  # puis de nouveau toutes les 0,35 s : il peut parler par-dessus elle
            self._forts = 0
            if not self.reconnue:
                threading.Thread(target=self._examiner, args=(b"".join(self._blocs), moment - len(self._blocs) * n / self.cadence), daemon=True).start()
        return bloc

    def _regler(self, energie, n, moment):
        self._forces.append(energie)
        if len(self._forces) * n > self.BRUIT * self.cadence:
            self._forces.popleft()
            if (creux := min(self._forces)) > self.capteur.energy_threshold:
                self.capteur.energy_threshold = creux * self.capteur.dynamic_energy_ratio
        if energie <= self.capteur.energy_threshold and moment - self.dernier_fort > self.PAUSE:
            garde = self.capteur.dynamic_energy_adjustment_damping ** (n / self.cadence)
            self.capteur.energy_threshold = max(self.PLANCHER, self.capteur.energy_threshold * garde + energie * self.capteur.dynamic_energy_ratio * (1 - garde))

    def _examiner(self, brut, debut):
        if self.est_lui(brut, debut) and not self.reconnue:
            self.reconnue, self.debut_voix = True, debut

    def on_parle(self, en_attente):
        """Vrai pendant qu'il parle, puis tant qu'une phrase captée attend d'être comprise."""
        if self.reconnue and not en_attente and time.monotonic() - self.dernier_fort > 2 * self.PAUSE:
            self.reconnue = False
        return self.reconnue

    def close(self):
        self.flux.close()


class _Format(Structure):  # WAVEFORMATEX
    _pack_ = 1
    _fields_ = [("genre", c_ushort), ("voies", c_ushort), ("cadence", c_uint), ("debit", c_uint), ("bloc", c_ushort), ("bits", c_ushort), ("reste", c_ushort)]


class _Prise(IUnknown):  # IAudioCaptureClient
    _iid_ = GUID("{c8adbd64-e71e-48a0-a4de-185c395cd317}")
    _methods_ = [COMMETHOD([], HRESULT, "GetBuffer", (["in"], POINTER(c_void_p), "donnees"), (["in"], POINTER(c_uint), "n"), (["in"], POINTER(c_uint), "drapeaux"), (["in"], c_void_p, "place"), (["in"], POINTER(c_ulonglong), "moment")),
                 COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint, "n")), COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], POINTER(c_uint), "n"))]


class _Client(IUnknown):  # IAudioClient
    _iid_ = GUID("{1cb9ad4c-dbfa-4c32-b178-c2f568a703b2}")
    _methods_ = [COMMETHOD([], HRESULT, "Initialize", (["in"], c_int, "partage"), (["in"], c_uint, "drapeaux"), (["in"], c_longlong, "duree"), (["in"], c_longlong, "periode"), (["in"], POINTER(_Format), "forme"), (["in"], c_void_p, "session")),
                 *_vides(6), COMMETHOD([], HRESULT, "Start"), *_vides(3), COMMETHOD([], HRESULT, "GetService", (["in"], POINTER(GUID), "iid"), (["out"], POINTER(c_void_p), "objet"))]


class Sortie:
    """Ce que le PC joue, gardé vingt secondes en mémoire et jamais écrit ni envoyé. Une phrase du micro qui en est surtout la copie
    vient du PC (un ami sur Discord, une vidéo, l'assistant lui-même), pas de l'utilisateur."""
    CADENCE, SEUIL = 16000, .3  # mesuré : le PC seul dépasse .5, l'utilisateur reste sous .1 même si le PC joue en même temps
    # shortcut: un retour de sa propre voix dans le casque par Windows passerait pour le PC, comparer les retards si quelqu'un s'en sert

    def __init__(self):
        self.morceaux = deque()  # (moment, son)

    def _brancher(self):
        prises, sorties = [], _annuaire().EnumAudioEndpoints(LECTURE, 1)
        for k in range(sorties.GetCount()):
            try:
                client = _ouvrir(sorties.Item(k), _Client)
                forme = _Format(1, 1, self.CADENCE, self.CADENCE * 2, 2, 16, 0)
                client.Initialize(0, 0x88020000, 10_000_000, 0, byref(forme), None)  # la copie de ce qui sort, convertie par Windows
                prise = cast(client.GetService(_Prise._iid_), POINTER(_Prise))
                client.Start()
                prises.append((client, prise))
            except (OSError, COMError):
                continue  # cette sortie est réservée par un autre programme
        return prises

    def surveiller(self):
        prises, prochain = [], 0
        while True:
            try:
                if time.monotonic() > prochain:  # un casque se branche en cours de route
                    prises, prochain = self._brancher(), time.monotonic() + 60
                for _, prise in prises:
                    while prise.GetNextPacketSize():
                        donnees, n, drapeaux, moment = c_void_p(), c_uint(), c_uint(), c_ulonglong()
                        prise.GetBuffer(byref(donnees), byref(n), byref(drapeaux), None, byref(moment))
                        if not drapeaux.value & 2:  # 2 : silence
                            age = time.perf_counter() - moment.value / 1e7
                            self.morceaux.append((time.monotonic() - age, np.frombuffer(string_at(donnees, n.value * 2), np.int16).astype(np.float32) / 32768))
                        prise.ReleaseBuffer(n.value)
                while self.morceaux and self.morceaux[0][0] < time.monotonic() - 20:
                    self.morceaux.popleft()
            except (OSError, COMError):
                prochain = 0
                time.sleep(1)
            time.sleep(.05)

    def part_du_pc(self, micro, debut):
        """De 0 à 1 : la part de ce que le micro a capté qui s'explique par ce que le PC jouait."""
        c, marge = self.CADENCE, self.CADENCE
        joue = np.zeros(len(micro) + 2 * marge, np.float32)
        for moment, son in list(self.morceaux):
            place = round((moment - debut) * c) + marge
            a, b = max(place, 0), min(place + len(son), len(joue))
            if a < b:
                joue[a:b] += son[a - place:b - place]
        if len(micro) < c // 3 or np.sqrt(np.mean(joue ** 2)) < 1e-4:
            return 0.0
        taille = 1 << (len(joue) + len(micro)).bit_length()
        croise = np.fft.rfft(joue, taille) * np.conj(np.fft.rfft(micro, taille))
        retard = int(np.argmax(np.abs(np.fft.irfft(croise / (np.abs(croise) + 1e-9), taille)[:2 * marge])))
        fenetre, blocs = np.hanning(1024), range(0, len(micro) - 1024, 256)
        x, y = (np.array([np.fft.rfft(s[k:k + 1024] * fenetre)[4:256] for k in blocs]) for s in (micro, joue[retard:retard + len(micro)]))
        capte = (np.abs(x) ** 2).mean(0)
        copie = np.abs((x * np.conj(y)).mean(0)) ** 2 / ((np.abs(y) ** 2).mean(0) + 1e-12)
        bruit = np.percentile(np.abs(x) ** 2, 10, axis=0) * 1.5  # le souffle du micro n'est la voix de personne
        return float(min(1, copie.sum() / max((capte - bruit).clip(0).sum(), copie.sum(), 1e-12)))

    def vient_du_pc(self, micro, debut):
        return self.part_du_pc(micro, debut) >= self.SEUIL
