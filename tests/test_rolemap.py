"""Tests du module rolemap (clause 7.1 : types non standard)."""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary, Array
from tagwright.core import rolemap
from tagwright.core.structure import lire_structure


def _pdf_avec_types(types):
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "t.pdf")
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    elems = [pdf.make_indirect(Dictionary(S=Name("/" + t))) for t in types]
    part = pdf.make_indirect(Dictionary(S=Name.Part, K=Array(elems)))
    doc = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([part])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc])))
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_est_standard():
    assert rolemap.est_standard("Figure")
    assert rolemap.est_standard("H1")
    assert not rolemap.est_standard("MonType")
    # Avec un role map
    assert rolemap.est_standard("MonType", {"MonType": "P"})
    # Mapping indirect
    assert rolemap.est_standard("A", {"A": "B", "B": "P"})
    # Boucle : ne doit pas planter
    assert not rolemap.est_standard("A", {"A": "B", "B": "A"})


def test_detection_non_mappes():
    chemin = _pdf_avec_types(["MonType", "Artifact", "Figure"])
    pdf = pikepdf.open(chemin)
    rap = lire_structure(pdf)
    nm = rolemap.types_non_mappes(rap.racine, {})
    assert "MonType" in nm
    assert "Artifact" in nm
    assert "Figure" not in nm  # standard
    pdf.close()


def test_mapping_et_persistance():
    chemin = _pdf_avec_types(["MonType"])
    pdf = pikepdf.open(chemin)
    assert rolemap.lire_role_map(pdf) == {}
    rolemap.definir_correspondance(pdf, "MonType", "P")
    pdf.save(chemin + ".out")
    pdf.close()
    pdf2 = pikepdf.open(chemin + ".out")
    rm = rolemap.lire_role_map(pdf2)
    assert rm.get("MonType") == "P"
    # Après mapping, plus détecté comme fautif
    rap = lire_structure(pdf2)
    assert "MonType" not in rolemap.types_non_mappes(rap.racine, rm)
    pdf2.close()


def test_refus_cible_non_standard():
    chemin = _pdf_avec_types(["MonType"])
    pdf = pikepdf.open(chemin)
    try:
        rolemap.definir_correspondance(pdf, "MonType", "PasStandard")
        raise AssertionError("aurait dû lever ValueError")
    except ValueError:
        pass
    pdf.close()


if __name__ == "__main__":
    test_est_standard()
    test_detection_non_mappes()
    test_mapping_et_persistance()
    test_refus_cible_non_standard()
    print("OK : tous les tests rolemap (clause 7.1) passent.")
