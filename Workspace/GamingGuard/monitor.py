import psutil

GO = 1024**3


def processus():
    rows = []
    for p in psutil.process_iter():
        try:
            rows.append((p.memory_info().rss, p.name(), p.pid))
        except psutil.Error:
            continue
    return sorted(rows, reverse=True)


def mesurer():
    ram = psutil.virtual_memory()
    disks = {}
    for part in psutil.disk_partitions():
        if "fixed" in part.opts and "cdrom" not in part.opts:
            try:
                disks[part.mountpoint] = psutil.disk_usage(part.mountpoint)
            except OSError:
                disks[part.mountpoint] = None
    return dict(cpu=psutil.cpu_percent(interval=0.4), ram=ram,
                disks=disks, top=processus()[:5])
