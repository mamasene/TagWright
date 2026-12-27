"""
Tests du module d'intégration veraPDF (parsing du rapport XML).
On teste le parsing sans dépendre d'une installation veraPDF réelle, en
fournissant des rapports XML au format officiel documenté.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tagwright.core import verapdf


XML_CONFORME = '''<?xml version="1.0" encoding="utf-8"?>
<report>
  <buildInformation>
    <releaseDetails id="core" version="1.28.2" buildDate="2023-01-10T02:34:00Z"></releaseDetails>
  </buildInformation>
  <jobs><job>
    <item size="10230"><name>test.pdf</name></item>
    <validationReport profileName="PDF/UA-1 validation profile" statement="PDF file is compliant with Validation Profile requirements." isCompliant="true">
      <details passedRules="120" failedRules="0" passedChecks="600" failedChecks="0"></details>
    </validationReport>
  </job></jobs>
</report>'''

XML_NON_CONFORME = '''<?xml version="1.0" encoding="utf-8"?>
<report>
  <buildInformation>
    <releaseDetails id="core" version="1.28.2" buildDate="2023-01-10T02:34:00Z"></releaseDetails>
  </buildInformation>
  <jobs><job>
    <item size="6213"><name>test.pdf</name></item>
    <validationReport profileName="PDF/UA-1 validation profile" statement="PDF file is not compliant." isCompliant="false">
      <details passedRules="118" failedRules="2" passedChecks="358" failedChecks="151">
        <rule specification="ISO 14289-1:2014" clause="7.1" testNumber="1" status="failed" passedChecks="0" failedChecks="150">
          <description>A figure shall have an alternate text description.</description>
          <object>SEStructTreeRoot</object>
          <check status="failed"><context>root/document[0]/Figure</context></check>
        </rule>
        <rule specification="ISO 14289-1:2014" clause="7.2" testNumber="3" status="failed" passedChecks="0" failedChecks="1">
          <description>The document catalog shall contain a Lang entry.</description>
          <object>PDDocument</object>
          <check status="failed"><context>root/document[0]</context></check>
        </rule>
      </details>
    </validationReport>
  </job></jobs>
</report>'''


def test_parse_conforme():
    rap = verapdf._parser_rapport_xml(XML_CONFORME, "ua1")
    assert rap.conforme is True
    assert rap.regles_passees == 120
    assert rap.regles_echouees == 0
    assert rap.version_verapdf == "1.28.2"
    assert len(rap.regles) == 0


def test_parse_non_conforme():
    rap = verapdf._parser_rapport_xml(XML_NON_CONFORME, "ua1")
    assert rap.conforme is False
    assert rap.regles_echouees == 2
    assert rap.checks_echoues == 151
    assert len(rap.regles) == 2
    # Première règle : figure sans alt
    r0 = rap.regles[0]
    assert r0.clause == "7.1"
    assert "alternate text" in r0.description
    assert r0.nb_echecs == 150
    assert r0.objet == "SEStructTreeRoot"
    assert len(r0.contextes) == 1


def test_parse_xml_invalide():
    rap = verapdf._parser_rapport_xml("ceci n'est pas du XML", "ua1")
    assert rap.erreur != ""
    assert rap.conforme is False


def test_trouver_verapdf_absent():
    # Avec un chemin bidon, sans veraPDF dans le PATH de test
    res = verapdf.trouver_verapdf("/chemin/qui/nexiste/pas/verapdf")
    # Soit None, soit un verapdf réellement présent sur la machine de test
    assert res is None or os.path.isfile(res)




def test_objgen_depuis_contexte():
    """Extraction du numéro d'objet de l'élément fautif depuis un contexte."""
    ctx = ("root/document[0]/StructTreeRoot[0](6 0 obj PDStructTreeRoot)/"
           "K[0](28 0 obj SEDocument Document)/K[4](94 0 obj SEPart Part)/"
           "K[4](171 0 obj SEFigure Figure)")
    assert verapdf.objgen_depuis_contexte(ctx) == (171, 0)
    # Artifact non standard
    ctx2 = "root/.../K[11](128 0 obj SENonStandard Artifact)"
    assert verapdf.objgen_depuis_contexte(ctx2) == (128, 0)
    # Contexte sans référence d'objet
    assert verapdf.objgen_depuis_contexte("root/document[0]") is None
    assert verapdf.objgen_depuis_contexte("") is None


def test_pont_verapdf_vers_arbre():
    """Le pont contexte veraPDF -> nœud de l'arbre fonctionne."""
    import tempfile, os
    import pikepdf
    from pikepdf import Name, Dictionary, Array, String
    from tagwright.core.structure import (lire_structure,
                                          trouver_noeud_par_objgen)
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "t.pdf")
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    fig = pdf.make_indirect(Dictionary(S=Name.Figure))
    part = pdf.make_indirect(Dictionary(S=Name.Part, K=Array([fig])))
    doc_el = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([part])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc_el])))
    pdf.save(chemin)
    pdf.close()

    pdf = pikepdf.open(chemin)
    rap = lire_structure(pdf)
    # Trouver la figure dans l'arbre et récupérer son objgen réel (après
    # réouverture, les numéros peuvent différer de ceux d'avant sauvegarde).
    def _chercher_figure(n):
        if n.role == "Figure":
            return n
        for e in n.enfants:
            r = _chercher_figure(e)
            if r:
                return r
        return None
    fig_noeud = _chercher_figure(rap.racine)
    assert fig_noeud is not None
    og_fig = fig_noeud._objgen
    noeud = trouver_noeud_par_objgen(rap.racine, og_fig)
    assert noeud is not None
    assert noeud.role == "Figure"
    # objgen inexistant
    assert trouver_noeud_par_objgen(rap.racine, (99999, 0)) is None
    pdf.close()

if __name__ == "__main__":
    test_parse_conforme()
    test_parse_non_conforme()
    test_parse_xml_invalide()
    test_trouver_verapdf_absent()
    test_objgen_depuis_contexte()
    test_pont_verapdf_vers_arbre()
    print("OK : tous les tests veraPDF passent.")
