"""Tests de la génération du rapport d'audit."""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary, Array, String
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure
from tagwright.core import rapport_audit


def _document_test():
    """PDF balisé avec une figure sans alt (donc une erreur certaine)."""
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "t.pdf")
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    fig = pdf.make_indirect(Dictionary(S=Name.Figure))
    part = pdf.make_indirect(Dictionary(S=Name.Part, K=Array([fig])))
    doc_el = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([part])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc_el])))
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.Root.Lang = String("fr-FR")
    with pdf.open_metadata() as xmp:
        xmp["dc:title"] = "Document de test"
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_rassembler_donnees():
    chemin = _document_test()
    doc = Document(); doc.ouvrir(chemin)
    rap = lire_structure(doc._pdf, doc.validations)
    d = rapport_audit.rassembler_donnees(doc, rap,
                                         validations=doc.validations)
    assert d["fichier"].endswith(".pdf")
    assert d["metadonnees"]["titre"] == "Document de test"
    assert d["metadonnees"]["langue"] == "fr-FR"
    assert d["marqueur_pdfua"] == 0  # pas encore posé
    assert len(d["erreurs"]) >= 1    # la figure sans alt
    doc.fermer()


def test_generer_markdown():
    chemin = _document_test()
    doc = Document(); doc.ouvrir(chemin)
    rap = lire_structure(doc._pdf, doc.validations)
    d = rapport_audit.rassembler_donnees(doc, rap)
    md = rapport_audit.generer_markdown(d)
    assert "# Rapport d'audit d'accessibilité" in md
    assert "## Synthèse" in md
    assert "## Erreurs certaines" in md
    assert "Document de test" in md or "titre" in md.lower()
    doc.fermer()


def test_generer_html_accessible():
    """Le rapport HTML doit lui-même être accessible."""
    chemin = _document_test()
    doc = Document(); doc.ouvrir(chemin)
    rap = lire_structure(doc._pdf, doc.validations)
    d = rapport_audit.rassembler_donnees(doc, rap)
    h = rapport_audit.generer_html(d)
    # Langue déclarée
    assert '<html lang="fr">' in h
    # Titre de page
    assert "<title>" in h
    # Un seul H1
    assert h.count("<h1>") == 1
    # Tableaux avec en-têtes de colonnes et légende
    assert 'scope="col"' in h
    assert "<caption>" in h
    doc.fermer()


def test_enregistrer_formats():
    chemin = _document_test()
    doc = Document(); doc.ouvrir(chemin)
    rap = lire_structure(doc._pdf, doc.validations)
    d = rapport_audit.rassembler_donnees(doc, rap)
    dossier = tempfile.mkdtemp()
    p_html = os.path.join(dossier, "r.html")
    p_md = os.path.join(dossier, "r.md")
    rapport_audit.enregistrer(d, p_html)
    rapport_audit.enregistrer(d, p_md)
    assert os.path.isfile(p_html) and os.path.isfile(p_md)
    with open(p_html, encoding="utf-8") as f:
        assert "<!DOCTYPE html>" in f.read()
    with open(p_md, encoding="utf-8") as f:
        assert f.read().startswith("# Rapport")
    doc.fermer()


def test_rapport_avec_verapdf():
    """Le verdict veraPDF est intégré quand il est fourni."""
    from tagwright.core import verapdf
    chemin = _document_test()
    doc = Document(); doc.ouvrir(chemin)
    rap = lire_structure(doc._pdf, doc.validations)
    xml = '''<?xml version="1.0"?>
<report><jobs><job>
<validationReport profileName="PDF/UA-1" statement="non conforme" isCompliant="false">
<details passedRules="100" failedRules="1" passedChecks="50" failedChecks="3">
<rule specification="ISO 14289-1:2014" clause="7.3" testNumber="1" status="failed" failedChecks="3">
<description>Les figures doivent avoir un texte alternatif</description><object>SEFigure</object>
<check status="failed"><context>ctx</context></check>
</rule>
</details></validationReport></job></jobs></report>'''
    rv = verapdf._parser_rapport_xml(xml, "ua1")
    rv.empreinte = verapdf.empreinte_fichier(chemin)
    d = rapport_audit.rassembler_donnees(doc, rap, rapport_verapdf=rv)
    assert d["verapdf"] is not None
    assert d["verapdf"]["conforme"] is False
    md = rapport_audit.generer_markdown(d)
    assert "veraPDF" in md
    assert "7.3" in md

    # Le verdict d'un autre document, ou d'une version modifiée, est écarté.
    perimes = [rapport_audit.rassembler_donnees(
        doc, rap, rapport_verapdf=rv, modifie=True)]
    rv.empreinte = "0" * 64
    perimes.append(rapport_audit.rassembler_donnees(
        doc, rap, rapport_verapdf=rv))
    for d in perimes:
        assert d["verapdf"] is None and d["verapdf_perime"] is True
        assert "non incluse" in rapport_audit.generer_markdown(d)
        assert "non incluse" in rapport_audit.generer_html(d)
    doc.fermer()


if __name__ == "__main__":
    test_rassembler_donnees()
    test_generer_markdown()
    test_generer_html_accessible()
    test_enregistrer_formats()
    test_rapport_avec_verapdf()
    print("OK : tous les tests du rapport d'audit passent.")
