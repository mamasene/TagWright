"""
Fabrique la version Windows de TagWright : un dossier qui marche sans Python.

    python -m pip install pyinstaller
    python outils/compiler.py

Le résultat est dans dist/ : le dossier TagWright, et le même en .zip.
"""

import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import tempfile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

from tagwright import __version__  # noqa: E402

TRAVAIL = os.path.join(tempfile.gettempdir(), "tagwright-compilation")
SORTIE = os.path.join(RACINE, "dist")
# Les bibliothèques livrées avec le programme : leurs licences le suivent.
LIVREES = ("wxPython", "pikepdf", "pypdfium2", "pdfminer.six", "Pillow",
           "lxml", "cryptography", "cffi", "charset-normalizer", "pycparser",
           "Deprecated", "wrapt")

VERSION = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={n}, prodvers={n}),
  kids=[StringFileInfo([StringTable('040C04B0', [
    StringStruct('ProductName', 'TagWright'),
    StringStruct('FileDescription', 'TagWright'),
    StringStruct('FileVersion', '{v}'),
    StringStruct('ProductVersion', '{v}'),
    StringStruct('LegalCopyright', 'Licence Apache 2.0')])]),
    VarFileInfo([VarStruct('Translation', [0x40C, 1200])])])
"""


def preparer():
    os.makedirs(TRAVAIL, exist_ok=True)
    nombres = [int(x) for x in re.findall(r"\d+", __version__)][:4]
    nombres = tuple(nombres + [0] * (4 - len(nombres)))
    with open(os.path.join(TRAVAIL, "version.txt"), "w",
              encoding="utf-8") as f:
        f.write(VERSION.format(n=nombres, v=__version__))

    import wx
    from tagwright.ui.fil_panel import image_icone
    app = wx.App()
    image = image_icone(256)
    pixels, alpha = bytes(image.GetData()), bytes(image.GetAlpha())
    from PIL import Image
    icone = Image.frombytes("RGB", (256, 256), pixels)
    icone.putalpha(Image.frombytes("L", (256, 256), alpha))
    icone.save(os.path.join(TRAVAIL, "tagwright.ico"),
               sizes=[(t, t) for t in (16, 24, 32, 48, 64, 128, 256)])
    app.Destroy()


def licences(dossier):
    """La licence de TagWright et celles des bibliothèques."""
    for nom in ("LICENSE", "NOTICE"):
        shutil.copy(os.path.join(RACINE, nom), dossier)
    dossier = os.path.join(dossier, "licences")
    sans = []
    for nom in LIVREES:
        try:
            d = importlib.metadata.distribution(nom)
        except importlib.metadata.PackageNotFoundError:
            continue                              # pas utilisée ici
        trouvees = [f for f in d.files or () if re.search(
            r"licen[cs]e|copying|notice", str(f), re.I)
            and f.suffix not in (".py", ".pyc")]
        if not trouvees:
            sans.append(nom)
        for f in trouvees:
            vers = os.path.join(dossier, nom, "-".join(f.parts[-2:]))
            os.makedirs(os.path.dirname(vers), exist_ok=True)
            shutil.copy(d.locate_file(f), vers)
    python = os.path.join(sys.base_prefix, "LICENSE.txt")
    if os.path.exists(python):
        shutil.copy(python, os.path.join(dossier, "Python.txt"))
    return sans


def main():
    preparer()
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--log-level", "WARN", "--distpath", SORTIE,
         "--workpath", TRAVAIL,
         os.path.join(RACINE, "outils", "windows", "tagwright.spec")],
        check=True, cwd=RACINE,
        env={**os.environ, "TAGWRIGHT_TRAVAIL": TRAVAIL})
    dossier = os.path.join(SORTIE, "TagWright")
    sans = licences(dossier)
    shutil.copy(os.path.join(RACINE, "outils", "windows", "LISEZMOI.txt"),
                dossier)
    archive = shutil.make_archive(
        os.path.join(SORTIE, f"TagWright-{__version__}-windows"), "zip",
        SORTIE, "TagWright")
    print("Dossier :", dossier)
    print("Archive :", archive, f"({os.path.getsize(archive) / 1e6:.0f} Mo)")
    if sans:
        print("Licence à ajouter à la main :", ", ".join(sans))


if __name__ == "__main__":
    main()
