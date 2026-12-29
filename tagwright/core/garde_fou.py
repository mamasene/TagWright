"""
Garde-fou : une opération d'accessibilité ne change jamais ce qu'on voit.

On prend une empreinte du document avant et après l'opération, puis on compare,
page par page :
  - le texte, caractère par caractère, avec sa position et sa taille ;
  - l'image de la page, au pixel près.

Le contrôle est indépendant du moteur de balisage : il relit le document
enregistré, avec un autre logiciel de rendu (PDFium, celui de Chrome).
"""

import hashlib
import threading
from dataclasses import dataclass

from .contenu import lire_affichages


# PDFium ne supporte qu'un appel à la fois, dans tout le programme.
PDFIUM = threading.RLock()


class ControleImpossible(Exception):
    """Le document ne peut pas être contrôlé : l'opération est refusée."""


class RenduModifie(Exception):
    """L'opération a changé le texte ou l'apparence d'une page."""

    def __init__(self, differences):
        self.pages = {page for page, _ in differences}      # numéros
        detail = " ; ".join(
            f"page {page} : {nature}" for page, nature in differences[:10])
        super().__init__(
            "Le contrôle a détecté un changement du document visible "
            f"({detail}). L'opération a été annulée.")


@dataclass
class EmpreintePage:
    texte: str
    image: str


def empreintes(donnees: bytes, echelle: float = 1.0, sauf=None) -> list:
    """
    Empreinte de chaque page d'un document enregistré. sauf : l'index d'une
    page à ne pas dessiner, contrôlée autrement.
    """
    with PDFIUM:
        return _empreintes(donnees, echelle, sauf)


def differe_hors_de(avant, apres, page, boites, cadre) -> bool:
    """
    Vrai si l'image de la page a changé en dehors de ces boîtes. Elles sont
    données, comme le cadre (la partie visible), dans le repère de
    contenu.Page.
    """
    import pypdfium2
    from PIL import ImageChops, ImageDraw
    echelle, images = 1.5, []
    with PDFIUM:
        for donnees in (avant, apres):
            document = pypdfium2.PdfDocument(donnees)
            try:
                image = document[page].render(scale=echelle).to_pil()
            finally:
                document.close()
            image = image.convert("RGB")
            dessin = ImageDraw.Draw(image)
            for x0, y0, x1, y1 in boites:
                dessin.rectangle(
                    [(x0 - cadre[0]) * echelle, (cadre[3] - y1) * echelle,
                     (x1 - cadre[0]) * echelle, (cadre[3] - y0) * echelle],
                    fill="white")
            images.append(image)
    if images[0].size != images[1].size:
        return True
    ecart = ImageChops.difference(*images).convert("L")
    # Une place arrondie au millième change un peu le bord des lettres.
    return ecart.point(lambda v: 255 if v > 40 else 0).getbbox() is not None


def _empreintes(donnees, echelle, sauf):
    try:
        import pypdfium2
    except ImportError as e:
        raise ControleImpossible(
            "Le contrôle du rendu demande pypdfium2. Installez-le avec : "
            "pip install pypdfium2") from e

    textes = lire_affichages(donnees)
    try:
        document = pypdfium2.PdfDocument(donnees)
    except Exception as e:
        raise ControleImpossible(f"rendu impossible : {e}") from e
    try:
        if len(document) != len(textes):
            raise ControleImpossible("nombre de pages incohérent")
        resultat = []
        for i, affichages in enumerate(textes):
            if i == sauf:
                resultat.append(EmpreintePage("", ""))
                continue
            try:
                image = document[i].render(scale=echelle)
            except Exception as e:
                raise ControleImpossible(
                    f"rendu impossible, page {i + 1} : {e}") from e
            resultat.append(EmpreintePage(
                texte=_hacher(_decrire(affichages).encode("utf-8", "replace")),
                image=_hacher(
                    f"{image.width}x{image.height}".encode()
                    + bytes(image.buffer)),
            ))
        return resultat
    finally:
        document.close()


def _decrire(affichages) -> str:
    if affichages is None:
        return "illisible"
    return "\n".join(
        f"{c.texte!r} {c.x:.2f} {c.y:.2f} {c.x_fin:.2f} {c.taille:.2f}"
        for a in affichages for c in a.caracteres)


def _hacher(donnees: bytes) -> str:
    return hashlib.sha256(donnees).hexdigest()


def ecarts(avant: list, apres: list) -> list:
    """[(numéro de page, nature du changement)] ; vide si rien n'a changé."""
    if len(avant) != len(apres):
        return [(0, "nombre de pages")]
    resultat = []
    for i, (a, b) in enumerate(zip(avant, apres, strict=True), start=1):
        if a.texte != b.texte:
            resultat.append((i, "texte ou position du texte"))
        if a.image != b.image:
            resultat.append((i, "apparence"))
    return resultat
