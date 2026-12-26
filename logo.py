"""Son logo : un petit loup, pour Loupiot, avec son noir, ses deux yeux et la lueur bleue de quand elle écoute. Dessiné ici à toutes les tailles : aucune image à livrer,
donc une mise à jour l'apporte aussi. L'original vectoriel est dans docs/logo/loupiot.svg."""
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ICI = Path(__file__).resolve().parent
ICONE = ICI / "logo.ico"
TAILLES = 256, 128, 96, 64, 48, 40, 32, 24, 20, 16
IDENTITE = "Loupiot"  # sous ce nom, Windows réunit sa fenêtre et ses raccourcis dans la barre des tâches ; le même dans installateur.iss
BLEUS = (0, "#a5e0ff"), (1, "#3d97ff")
NOIRS = (0, "#1b1b21"), (.55, "#050506"), (1, "#000000")
# La moitié droite, du sommet du crâne au menton, sur une feuille de 1024 points de côté ; la gauche est son reflet.
OREILLE = ((512, 292), (560, 292), (610, 300), (648, 318)), ((648, 318), (690, 240), (740, 170), (792, 118)), ((792, 118), (818, 92), (850, 100), (858, 136)), ((858, 136), (880, 230), (888, 330), (890, 430))
JOUE = (*OREILLE, ((890, 430), (905, 490), (932, 540), (962, 584)), ((962, 584), (974, 606), (964, 622), (940, 624)), ((940, 624), (925, 626), (910, 624), (896, 620)), ((896, 620), (900, 670), (912, 704), (926, 734)),
        ((926, 734), (934, 758), (920, 770), (898, 766)), ((898, 766), (870, 762), (846, 752), (826, 742)), ((826, 742), (760, 850), (640, 918), (512, 918)))
JOUE_SIMPLE = (*OREILLE, ((890, 430), (905, 520), (930, 610), (966, 690)), ((966, 690), (920, 706), (880, 706), (842, 700)), ((842, 700), (780, 850), (650, 918), (512, 918)))  # une seule touffe : en tout petit, deux se mélangent


def _courbe(points, pas=80):
    """Une courbe de Bézier, en petits traits."""
    t, reste = np.linspace(0, 1, pas)[:, None], np.array(points, float)
    while len(reste) > 1:
        reste = [a + (b - a) * t for a, b in zip(reste, reste[1:])]
    return reste[0]


def _oeil(x, y, l, h, rond=.7):
    a, b = l * rond, h * rond
    quarts = ((x, y - h), (x + a, y - h), (x + l, y - b), (x + l, y)), ((x + l, y), (x + l, y + b), (x + a, y + h), (x, y + h)), ((x, y + h), (x - a, y + h), (x - l, y + b), (x - l, y)), ((x - l, y), (x - l, y - b), (x - a, y - h), (x, y - h))
    return np.concatenate([_courbe(q, 24) for q in quarts])


def _degrade(n, etapes, debut, fin):
    """Une feuille dont la couleur glisse d'un point à l'autre."""
    y, x = np.mgrid[0:n, 0:n] * 1024 / n
    vers = np.subtract(fin, debut)
    t = ((x - debut[0]) * vers[0] + (y - debut[1]) * vers[1]) / (vers @ vers)
    couleurs = np.array([[int(c[k:k + 2], 16) for k in (1, 3, 5)] for _, c in etapes])
    return Image.fromarray(np.stack([np.interp(t, [e for e, _ in etapes], couleurs[:, k]) for k in range(3)], -1).astype(np.uint8), "RGB")


def dessiner(cote):
    """Le logo sur fond transparent. En tout petit, le trait et les yeux grossissent et la lueur s'en va, sinon on ne verrait qu'une tache."""
    petit = cote <= 32
    n = cote * max(4 if cote <= 256 else 2, 512 // cote)  # trop grand, puis réduit : des bords lisses, même en tout petit
    e, moitie = n / 1024, np.concatenate([_courbe(c) for c in (JOUE_SIMPLE if petit else JOUE)])
    corps = np.concatenate([moitie, (moitie * (-1, 1) + (1024, 0))[::-1]])

    def pochoir(points, large=0):
        """La forme pleine, ou seulement son contour."""
        feuille, trace = Image.new("L", (n, n)), [tuple(p) for p in points * e]
        d, r = ImageDraw.Draw(feuille), large * e / 2
        if not large:
            d.polygon(trace, fill=255)
            return feuille
        d.line([*trace, trace[0]], fill=255, width=round(large * e))
        for x, y in trace:  # un rond à chaque coude : sans eux, le trait a de fines entailles
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        return feuille
    bleus, image = _degrade(n, BLEUS, (150, 130), (860, 900)), Image.new("RGBA", (n, n))

    def poser(couleur, trou):
        image.alpha_composite(Image.merge("RGBA", (*couleur.split(), trou)))
    if not petit:
        poser(bleus, pochoir(corps, 50).filter(ImageFilter.GaussianBlur(24 * e)).point(lambda v: int(v * .85)))
    poser(_degrade(n, NOIRS, (0, 100), (0, 918)), pochoir(corps))
    poser(bleus, pochoir(corps, 62 if petit else 26))
    for x in (347, 677) if petit else (354, 670):
        poser(Image.new("RGB", (n, n), "white"), pochoir(_oeil(x, 590, *((102, 164) if petit else (84, 134)))))
    return image.resize((cote, cote), Image.LANCZOS)


def ecrire(chemin):
    """Le fichier d'icône de Windows, avec un dessin fait exprès pour chaque taille."""
    grande, *autres = map(dessiner, TAILLES)
    grande.save(chemin, format="ICO", sizes=[(t, t) for t in TAILLES], append_images=autres)


def habiller(dossiers=None):
    """Met le logo sur ses raccourcis : ceux qui l'ont installé avant avaient l'icône de Python, et ne le retrouvaient pas. Une icône choisie par l'utilisateur reste, et une épingle de la barre des tâches se refait à la main."""
    import pythoncom
    import win32com.client
    from win32com.propsys import propsys, pscon
    from win32com.shell import shell, shellcon
    pythoncom.CoInitialize()
    if not ICONE.exists():
        ecrire(ICONE)
    fenetres, lanceur = win32com.client.Dispatch("WScript.Shell"), str(ICI / "lanceur.pyw").lower()
    for dossier in dossiers or map(fenetres.SpecialFolders, ("Programs", "Desktop", "Startup")):  # pas la barre des tâches : une épingle réécrite peut en disparaître
        for fichier in map(str, Path(dossier).glob("*.lnk")):
            try:
                lien = fenetres.CreateShortcut(fichier)
                if lanceur not in lien.Arguments.lower() or not lien.IconLocation.startswith(","):
                    continue  # un autre logiciel, ou une icône déjà choisie
                lien.IconLocation = f"{ICONE},0"
                lien.Save()
                fiche = propsys.SHGetPropertyStoreFromParsingName(fichier, None, shellcon.GPS_READWRITE, propsys.IID_IPropertyStore)
                fiche.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(IDENTITE))
                fiche.Commit()
                shell.SHChangeNotify(shellcon.SHCNE_UPDATEITEM, shellcon.SHCNF_PATHW, fichier, None)
            except pythoncom.com_error as e:  # abîmé ou protégé : les autres passent quand même
                print("Raccourci :", os.path.basename(fichier), e)
