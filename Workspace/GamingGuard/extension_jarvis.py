import unicodedata

if __package__:
    from .monitor import mesurer, GO
    from .optimizer import nettoyer_temp, mode_gaming
else:
    from monitor import mesurer, GO
    from optimizer import nettoyer_temp, mode_gaming


def executer(ordre, accord=None):
    text = unicodedata.normalize("NFD", ordre.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    cmd = " ".join(text.strip(" .!?").split()).removeprefix("jarvis ").strip()
    if cmd == "etat du pc":
        m = mesurer()
        ram = m["ram"]
        disks = ", ".join(f"{d[0]} {s.free/GO:.0f} Go libres" if s else d[0]+" indisponible"
                          for d,s in m["disks"].items())
        return f"CPU à {m['cpu']:.0f} %, RAM à {ram.percent:.0f} %, soit {ram.used/GO:.1f} Go. {disks}."
    if cmd == "nettoie le pc":
        try:
            n, size, _ = nettoyer_temp(dry_run=True)
            if not n:
                return "Rien à nettoyer : aucun fichier temporaire de plus de sept jours."
            if not accord or not accord(f"Je supprime {n} fichiers temporaires de plus d'une semaine, {size/2**20:.0f} Mo ?", vocal=True):
                return "D'accord, je ne supprime rien."
            n, size, errors = nettoyer_temp(dry_run=False)
        except (OSError, ValueError, KeyError):
            return "Nettoyage interrompu. Vérifie le dossier TEMP."
        return f"Nettoyage terminé. {n} fichiers supprimés, {size/2**20:.1f} Mo libérés, {errors} erreurs."
    if cmd == "active le mode gaming":
        apps = mode_gaming(False)
        result = ", ".join(f"{name} {rss/2**20:.0f} Mo" for rss,name in apps)
        return "Diagnostic gaming. " + (result or "Aucune application ciblée à 256 Mo ou plus") + ". Aucun processus fermé."
    return None
