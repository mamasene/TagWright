"""
Tests du moteur de métadonnées (Phase 1). Nécessite pikepdf, pas wxPython.
Lancer : python -m pytest tests/  ou  python tests/test_metadonnees.py
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import os, tempfile, pikepdf
from tagwright.core.document import Document
from tagwright.core.metadata import Metadonnees


def _pdf_vierge(chemin):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    pdf.save(chemin)
    pdf.close()


def test_cycle_complet():
    d = tempfile.mkdtemp()
    src = os.path.join(d, "v.pdf")
    out = os.path.join(d, "o.pdf")
    _pdf_vierge(src)

    doc = Document()
    doc.ouvrir(src)
    # Lecture initiale : vide
    m = doc.lire_metadonnees()
    assert m.titre == "" and m.langue == ""
    # Écriture
    doc.appliquer_metadonnees(Metadonnees(
        titre="T", langue="fr-FR", auteur="A1, A2",
        sujet="S", mots_cles="k1, k2", afficher_titre=True))
    doc.enregistrer_sous(out)
    doc.fermer()
    # Relecture
    doc.ouvrir(out)
    m = doc.lire_metadonnees()
    assert m.titre == "T"
    assert m.langue == "fr-FR"
    assert m.auteur == "A1, A2"
    assert m.sujet == "S"
    assert "k1" in m.mots_cles
    assert m.afficher_titre is True
    doc.fermer()


def test_langue_sur_catalogue():
    d = tempfile.mkdtemp()
    src = os.path.join(d, "v.pdf")
    out = os.path.join(d, "o.pdf")
    _pdf_vierge(src)
    doc = Document(); doc.ouvrir(src)
    doc.appliquer_metadonnees(Metadonnees(titre="x", langue="en-US"))
    doc.enregistrer_sous(out); doc.fermer()
    # La langue doit être sur le catalogue racine /Lang
    raw = pikepdf.open(out)
    assert str(raw.Root.Lang) == "en-US"
    raw.close()


def test_ecraser_original():
    d = tempfile.mkdtemp()
    src = os.path.join(d, "v.pdf")
    _pdf_vierge(src)
    doc = Document(); doc.ouvrir(src)
    doc.appliquer_metadonnees(Metadonnees(titre="sur place", langue="fr-FR"))
    doc.ecraser_original()
    m = doc.lire_metadonnees()
    assert m.titre == "sur place"
    doc.fermer()


def test_marqueur_pdfua():
    """Le marqueur PDF/UA se pose, persiste, se lit et se retire."""
    import tempfile, os
    from tagwright.core import metadata
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "m.pdf")
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    pdf.Root.MarkInfo = pikepdf.Dictionary(Marked=True)
    pdf.save(chemin)
    pdf.close()

    pdf = pikepdf.open(chemin)
    assert metadata.lire_marqueur_pdfua(pdf) == 0  # absent au départ
    metadata.definir_marqueur_pdfua(pdf, 1)
    assert metadata.lire_marqueur_pdfua(pdf) == 1
    pdf.save(chemin + ".out")
    pdf.close()

    # Persistance après sauvegarde + réouverture
    pdf2 = pikepdf.open(chemin + ".out")
    assert metadata.lire_marqueur_pdfua(pdf2) == 1
    xml = bytes(pdf2.Root.Metadata.read_bytes()).decode("utf-8", "replace")
    assert "http://www.aiim.org/pdfua/ns/id/" in xml  # URI officielle
    # Retrait
    metadata.retirer_marqueur_pdfua(pdf2)
    assert metadata.lire_marqueur_pdfua(pdf2) == 0
    pdf2.close()


if __name__ == "__main__":
    test_cycle_complet()
    test_langue_sur_catalogue()
    test_ecraser_original()
    test_marqueur_pdfua()
    print("OK : tous les tests de métadonnées (Phase 1) passent.")
