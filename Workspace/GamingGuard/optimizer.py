import os
import stat
import time
from pathlib import Path

if __package__:
    from .monitor import processus
else:
    from monitor import processus


def nettoyer_temp(dry_run=True, dossier=None):
    root = Path(dossier if dossier is not None else os.environ["TEMP"])
    if not root.is_absolute() or root.parent == root or root.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Dossier temporaire non sûr")
    cutoff = time.time() - 7 * 86400
    count = size = skipped = 0
    for path in root.glob("*.tmp"):
        try:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or max(info.st_mtime, info.st_atime) >= cutoff):
                continue
            if not dry_run:
                path.unlink()
            count += 1
            size += info.st_size
        except OSError:
            skipped += 1
    return count, size, skipped


def mode_gaming(dry_run=True):
    """Diagnostic uniquement, même en mode réel."""
    apps = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
            "epicgameslauncher.exe", "battle.net.exe", "opera.exe"}
    totals = {}
    for rss, name, _ in processus():
        key = name.lower()
        if key in apps:
            totals[key] = totals.get(key, 0) + rss
    return sorted(((rss, name) for name, rss in totals.items()
                   if rss >= 256 * 1024**2), reverse=True)
