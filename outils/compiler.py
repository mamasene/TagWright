"""
Fabrique la version Windows de TagWright, qui marche sans Python.

    python -m pip install pyinstaller
    winget install JRSoftware.InnoSetup
    python outils/compiler.py

Le résultat est dans dist/ : le dossier TagWright, le même en .zip, et le
programme d'installation si Inno Setup est présent.

Pour signer, donner la commande de signature, où {} est le fichier (voir
docs/SIGNATURE.md) :

    $env:TAGWRIGHT_SIGNER = 'signtool sign /n "Nom" /fd sha256 {}'
"""

import hashlib
import importlib.metadata
import os
import re
import shlex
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


def nombres_de_version() -> tuple:
    nombres = [int(x) for x in re.findall(r"\d+", __version__)][:4]
    return tuple(nombres + [0] * (4 - len(nombres)))


def preparer():
    os.makedirs(TRAVAIL, exist_ok=True)
    nombres = nombres_de_version()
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
    # Les images de l'installation : la même marque, sur le fond des onglets.
    from tagwright.ui import theme
    grande = Image.new("RGB", (328, 628), theme.PETROLE)
    grande.paste(icone.resize((180, 180)), (74, 200),
                 icone.resize((180, 180)))
    grande.save(os.path.join(TRAVAIL, "installation-grande.bmp"))
    petite = Image.new("RGB", (138, 138), "white")
    petite.paste(icone.resize((118, 118)), (10, 10), icone.resize((118, 118)))
    petite.save(os.path.join(TRAVAIL, "installation-petite.bmp"))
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


def signer(*fichiers):
    """Signe des programmes, si une commande de signature est donnée."""
    commande = os.environ.get("TAGWRIGHT_SIGNER")
    for f in fichiers if commande else ():
        subprocess.run([a.replace("{}", f) for a in shlex.split(
            commande, posix=True)], check=True)


def trouver_inno():
    for base in (os.environ.get("LOCALAPPDATA", "") + r"\Programs",
                 os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("ProgramFiles", "")):
        chemin = os.path.join(base, "Inno Setup 6", "ISCC.exe")
        if os.path.isfile(chemin):
            return chemin
    return shutil.which("ISCC")


def installateur(dossier):
    """Le programme d'installation, ou None sans Inno Setup."""
    inno = trouver_inno()
    if inno is None:
        return None
    options = [f"/DVersion={__version__}", f"/DSource={dossier}",
               "/DVersionNombre=" + ".".join(map(str, nombres_de_version())),
               f"/DTravail={TRAVAIL}", f"/O{TRAVAIL}", "/Q"]
    commande = os.environ.get("TAGWRIGHT_SIGNER")
    if commande:                  # $f : le fichier, $q : un guillemet
        options += ["/DSigner=1", "/Ssignature=" + commande.replace(
            '"', "$q").replace("{}", "$f")]
    subprocess.run([inno, *options, os.path.join(
        RACINE, "outils", "windows", "installateur.iss")], check=True)
    # Construit hors du dossier synchronisé, puis copié d'un coup.
    nom = f"TagWright-{__version__}-installation.exe"
    return shutil.copy(os.path.join(TRAVAIL, nom), os.path.join(SORTIE, nom))


def emballer(dossier):
    """Le .zip, l'installation, et leurs empreintes."""
    produits = [shutil.make_archive(
        os.path.join(SORTIE, f"TagWright-{__version__}-windows"), "zip",
        SORTIE, "TagWright")]
    installation = installateur(dossier)
    if installation:
        produits.append(installation)
    else:
        print("Inno Setup absent : pas de programme d'installation.")
    # De quoi vérifier qu'un téléchargement est intact.
    with open(os.path.join(SORTIE, "SHA256SUMS.txt"), "w",
              encoding="ascii", newline="\n") as f:
        for p in produits:
            print("Produit :", p, f"({os.path.getsize(p) / 1e6:.0f} Mo)")
            with open(p, "rb") as g:
                empreinte = hashlib.file_digest(g, "sha256").hexdigest()
            f.write(f"{empreinte}  {os.path.basename(p)}\n")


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
    signer(*(os.path.join(dossier, n)
             for n in ("TagWright.exe", "tagwright-cmd.exe")))
    emballer(dossier)
    if sans:
        print("Licence à ajouter à la main :", ", ".join(sans))


if __name__ == "__main__":
    main()
