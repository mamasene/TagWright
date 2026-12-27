"""
Boussole de l'étape 1 : baliser ne doit ni déplacer ni altérer le texte.

Ces tests échouent avec le moteur actuel, ce qui est attendu (xfail strict).
Quand le nouveau moteur les fera passer, pytest le signalera : il faudra
retirer la marque xfail.
"""
import pikepdf
import pytest
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTContainer
from pikepdf import Dictionary, Name

from tagwright.core import balisage


def _caracteres(chemin):
    trouves = []

    def parcourir(element):
        if isinstance(element, LTChar):
            trouves.append((element.get_text(), round(element.x0, 1),
                            round(element.y0, 1)))
        elif isinstance(element, LTContainer):
            for enfant in element:
                parcourir(enfant)

    for page in extract_pages(str(chemin)):
        parcourir(page)
    return sorted(trouves)


@pytest.mark.xfail(strict=True, reason="C1 et C2, corrigés à l'étape 1")
@pytest.mark.parametrize("flux", [
    b"BT /F1 12 Tf 72 700 Td (Un) Tj 0 -20 Td (Deux) Tj ET",
    b"BT /F1 12 Tf 72 700 Td (LE TAUX BT ET LE RESTE) Tj ET",
], ids=["lignes relatives", "mots BT et ET"])
def test_balisage_preserve_le_texte(tmp_path, flux):
    avant, apres = tmp_path / "avant.pdf", tmp_path / "apres.pdf"
    with pikepdf.new() as pdf:
        pdf.add_blank_page()
        page = pdf.pages[0]
        page.Resources = Dictionary(Font=Dictionary(F1=Dictionary(
            Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica)))
        page.Contents = pdf.make_stream(flux)
        pdf.save(avant)
        balisage.creer_socle(pdf)
        balisage.baliser_avec_titres(pdf)
        pdf.save(apres)
    assert _caracteres(apres) == _caracteres(avant)
