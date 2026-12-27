"""
Le moteur de balisage ne change jamais ce qu'on voit, et le garde-fou le
prouve. Les pages ci-dessous reproduisent les constructions qui ont piégé
l'ancien moteur, ou qu'on rencontre dans les PDF réels.
"""
import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name

from tagwright.core import balisage, contenu, edition, garde_fou
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure

PAGES = {
    "lignes relatives": b"BT /F1 12 Tf 14 TL 72 700 Td (Un) Tj T* (Deux) Tj "
                        b"(Trois) ' 1 0 (Quatre) \" ET",
    "operateurs dans le texte": b"BT /F1 12 Tf 72 700 Td (BT q EMC ET Q) Tj "
                                b"(\\) Tj ET) Tj ET",
    "chaines hexadecimales": b"BT /F1 12 Tf 72 700 Td <4554> Tj "
                             b"[<42> -200 (T)] TJ ET",
    "etat graphique dans le texte": b"BT /F1 12 Tf 72 700 Td (A) Tj 1 0 0 rg "
                                    b"(B) Tj /F1 20 Tf (C) Tj ET",
    "matrices": b"q .5 0 0 .5 100 100 cm BT /F1 1 Tf 24 0 0 24 0 800 Tm "
                b"(Grand) Tj ET Q BT 0 1 -1 0 300 300 Tm /F1 9 Tf (Haut) Tj ET",
    "marquages existants": b"/Artifact BMC BT /F1 8 Tf 72 30 Td (Page 1) Tj ET "
                           b"EMC /Span <</Lang (en)>> BDC BT /F1 12 Tf "
                           b"72 700 Td (Hello) Tj ET EMC",
    "graphiques": b"q 1 0 0 rg 72 500 80 80 re f Q 72 480 400 .5 re f "
                  b"0 0 1 rg 100 100 m 200 200 l 300 50 l b* "
                  b"q 50 0 0 50 300 300 cm /Im Do Q",
    "decoupe": b"q 72 600 100 100 re W n 72 600 200 200 re f Q "
               b"BT /F1 12 Tf 72 650 Td (Dedans) Tj ET",
    "objet partage": b"/Fm Do q 1 0 0 1 0 -100 cm /Fm Do Q",
    "vide": b"",
}


def _pdf(contenus, rotation=0):
    pdf = pikepdf.new()
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    image = pdf.make_stream(
        b"\xff\x00\x00\x00\xff\x00\x00\x00\xff\x00\x00\x00", Type=Name.XObject,
        Subtype=Name.Image, Width=2, Height=2, BitsPerComponent=8,
        ColorSpace=Name.DeviceRGB)
    forme = pdf.make_stream(
        b"BT /F1 12 Tf 72 700 Td (Partage) Tj ET", Type=Name.XObject,
        Subtype=Name.Form, BBox=Array([0, 0, 612, 792]),
        Resources=Dictionary(Font=Dictionary(F1=police)))
    for flux in contenus:
        page = pdf.add_blank_page(page_size=(612, 792))
        page.Resources = Dictionary(
            Font=Dictionary(F1=police), XObject=Dictionary(Im=image, Fm=forme))
        page.Contents = pdf.make_stream(flux)
        if rotation:
            page.obj.Rotate = rotation
    return pdf


def _baliser_tout(pdf):
    balisage.creer_socle(pdf)
    r = balisage.baliser_avec_titres(pdf)
    n = len(balisage.graphiques_non_qualifies(pdf))
    balisage.qualifier_graphiques(pdf, {
        i: "figure" if i % 2 else "artefact" for i in range(n)})
    return r


def _elements(pdf):
    racine = pdf.Root.StructTreeRoot.K[0]
    textes = contenu.textes_marques(pdf)
    index = contenu.index_des_pages(pdf)
    return [(contenu.nom(e.S), " ".join(
        textes[(p, m)] for g, p, m in contenu.contenu_structure(e, index)))
        for e in racine.K]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("nom", PAGES)
def test_rien_ne_bouge(nom, rotation):
    pdf = _pdf([PAGES[nom]], rotation)
    avant = garde_fou.empreintes(contenu.octets(pdf))
    r = _baliser_tout(pdf)
    assert r["refus"] == []
    assert garde_fou.ecarts(
        avant, garde_fou.empreintes(contenu.octets(pdf))) == []
    # Tout ce qui est visible est balisé ou décoratif.
    for page in contenu.analyser(pdf)[0]:
        assert all(e.marque for e in page.elements)
    assert balisage.verifier_socle(pdf) == []


def test_flux_en_plusieurs_morceaux():
    """Une instruction peut commencer dans un flux et finir dans l'autre."""
    pdf = _pdf([b""])
    pdf.pages[0].Contents = Array([
        pdf.make_stream(b"BT /F1 12 Tf 72 700 Td [(Un)"),
        pdf.make_stream(b"-300 (deux)] TJ ET")])
    avant = garde_fou.empreintes(contenu.octets(pdf))
    _baliser_tout(pdf)
    assert _elements(pdf) == [("P", "Un deux")]
    assert garde_fou.ecarts(
        avant, garde_fou.empreintes(contenu.octets(pdf))) == []


def test_paragraphe_puces_et_ordre():
    lignes = [b"BT /F1 20 Tf 72 740 Td (Titre) Tj ET"]
    for y, texte in ((700, b"Une premiere ligne de texte"),
                     (686, b"et la suite du paragraphe."),
                     (672, b"- premier point"), (658, b"- second point")):
        lignes.append(b"BT /F1 11 Tf 72 %d Td (%s) Tj ET" % (y, texte))
    pdf = _pdf([b" ".join(lignes)])
    _baliser_tout(pdf)
    assert _elements(pdf) == [
        ("H1", "Titre"),
        ("P", "Une premiere ligne de texte et la suite du paragraphe."),
        ("P", "- premier point"), ("P", "- second point")]


def test_figure_a_sa_place_dans_la_lecture():
    pdf = _pdf([b"BT /F1 12 Tf 72 700 Td (Avant) Tj ET "
                b"q 50 0 0 50 72 600 cm /Im Do Q "
                b"BT /F1 12 Tf 72 500 Td (Apres) Tj ET"])
    balisage.creer_socle(pdf)
    balisage.baliser_avec_titres(pdf)
    graphiques = balisage.graphiques_non_qualifies(pdf)
    assert [g.decoratif_probable for g in graphiques] == [False]
    assert "après « Avant »" in graphiques[0].description
    balisage.qualifier_graphiques(pdf, {0: "figure"})
    assert [role for role, _ in _elements(pdf)] == ["P", "Figure", "P"]


def test_image_jamais_decorative_sans_decision():
    pdf = _pdf([PAGES["graphiques"]])
    balisage.creer_socle(pdf)
    balisage.marquer_artefacts(pdf)
    reste = balisage.graphiques_non_qualifies(pdf)
    assert "image" in [g.genre for g in reste]


def test_page_douteuse_refusee_et_les_autres_balisees():
    pdf = _pdf([b"BT /F1 12 Tf 72 700 Td (Bon) Tj ET",
                b"/P <</X 1>> BDC BT /F1 12 Tf 72 700 Td (Mal) Tj ET"])
    intact = pdf.pages[1].Contents.read_bytes()
    r = _baliser_tout(pdf)
    assert [n for n, _ in r["refus"]] == [2]
    assert pdf.pages[1].Contents.read_bytes() == intact
    assert _elements(pdf) == [("P", "Bon")]


def test_langue_jamais_supposee():
    pdf = _pdf([b""])
    balisage.creer_socle(pdf)
    assert "/Lang" not in pdf.Root


@pytest.mark.parametrize("flux, attendu", [
    (b"BT /F1 12 Tf 73 700 Td (Texte) Tj ET", True),
    (b"BT /F1 12 Tf 72 700 Td (Texta) Tj ET", True),
    (b"1 0 0 rg BT /F1 12 Tf 72 700 Td (Texte) Tj ET", True),
    (b"/P BMC BT /F1 12 Tf 72 700 Td (Texte) Tj ET EMC", False),
])
def test_le_garde_fou_voit_les_changements(flux, attendu):
    a = _pdf([b"BT /F1 12 Tf 72 700 Td (Texte) Tj ET"])
    b = _pdf([flux])
    differences = garde_fou.ecarts(
        garde_fou.empreintes(contenu.octets(a)),
        garde_fou.empreintes(contenu.octets(b)))
    assert bool(differences) is attendu


# ------------------------------------------------------------- transactions

@pytest.fixture
def doc(tmp_path):
    chemin = tmp_path / "a.pdf"
    _pdf([b"BT /F1 20 Tf 72 700 Td (Titre) Tj ET "
          b"BT /F1 10 Tf 72 660 Td (Un texte plus long ici) Tj ET",
          b"BT /F1 10 Tf 72 700 Td (Seconde page du texte) Tj ET"]).save(chemin)
    d = Document()
    d.ouvrir(str(chemin))
    yield d
    d.fermer()


def _baliser(pdf, exclues=()):
    balisage.creer_socle(pdf, "fr")
    return balisage.baliser_avec_titres(pdf, exclues)


def _noeuds(doc):
    return lire_structure(doc._pdf, textes=doc.textes()).racine.enfants[0].enfants


def test_ecart_annule_tout(doc):
    def abimer(pdf):
        _baliser(pdf)
        pdf.pages[1].Contents = pdf.make_stream(b"")

    with pytest.raises(garde_fou.RenduModifie) as e:
        doc.executer("essai", abimer)
    assert e.value.pages == {2}
    assert "/StructTreeRoot" not in doc._pdf.Root
    assert doc.libelle_annuler is None


def test_page_en_ecart_laissee_de_cote(doc):
    def operation(pdf, exclues):
        r = _baliser(pdf, exclues)
        if 2 not in exclues:
            pdf.pages[1].Contents = pdf.make_stream(b"")
        return r

    r = doc.executer_par_page("essai", operation)
    assert [n for n, _ in r["refus"]] == [2]
    assert [n.texte for n in _noeuds(doc)] == [
        "Titre", "Un texte plus long ici"]


def test_controle_impossible_refuse(doc, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "pypdfium2", None)
    with pytest.raises(garde_fou.ControleImpossible):
        doc.executer("essai", _baliser)
    assert "/StructTreeRoot" not in doc._pdf.Root


def test_historique_et_validations(doc, tmp_path):
    doc.executer("baliser", _baliser)
    dernier = _noeuds(doc)[2]
    doc.validations.definir(dernier, True)

    # Le titre sort de l'arbre : la validation suit son élément.
    premier = _noeuds(doc)[0]
    doc.executer("décoratif", lambda pdf: edition.marquer_artefact(premier))
    noeuds = _noeuds(doc)
    assert [n.texte for n in noeuds] == [
        "Un texte plus long ici", "Seconde page du texte"]
    assert [doc.validations.est_valide(n) for n in noeuds] == [False, True]
    assert b"/Artifact BMC" in doc._pdf.pages[0].Contents.read_bytes()
    parents = doc._pdf.Root.StructTreeRoot.ParentTree.Nums[1]
    assert not isinstance(parents[0], Dictionary)

    assert doc.annuler() == "décoratif"
    assert doc.numeros_du_disque is False
    assert [doc.validations.est_valide(n) for n in _noeuds(doc)] == [
        False, False, True]
    assert doc.retablir() == "décoratif"
    assert len(_noeuds(doc)) == 2
    doc.enregistrer_sous(str(tmp_path / "b.pdf"))
    assert doc.numeros_du_disque is True
    doc.annuler()
    doc.annuler()
    assert "/StructTreeRoot" not in doc._pdf.Root


def test_historique_limite_en_memoire(doc, monkeypatch):
    from tagwright.core import document
    monkeypatch.setattr(document, "BUDGET_HISTORIQUE", 1)
    for _ in range(3):
        doc.memoriser(doc.capturer(), "x")
    assert len(doc._annulables) == 1


def test_lien_jamais_decoratif(doc):
    doc.executer("baliser", _baliser)
    element = _noeuds(doc)[0]
    objet = doc._pdf.get_object(element._objgen)
    objet.K = Array([objet.K, Dictionary(Type=Name.OBJR)])
    with pytest.raises(edition.EditionError):
        doc.executer("décoratif", lambda pdf: edition.marquer_artefact(element))
    assert len(_noeuds(doc)) == 3


def test_tableau_sur_deux_pages():
    """Le même MCID existe sur deux pages : les textes ne se mélangent pas."""
    from tagwright.core import tableaux
    pdf = _pdf([b"/TD <</MCID 0>> BDC BT /F1 9 Tf 72 700 Td (Un) Tj ET EMC",
                b"/TD <</MCID 0>> BDC BT /F1 9 Tf 72 700 Td (Deux) Tj ET EMC"])
    cellules = [pdf.make_indirect(Dictionary(
        S=Name.TD, Pg=page.obj, K=0)) for page in pdf.pages]
    textes = tableaux.textes_cellules(
        pdf, [cellules], contenu.textes_marques(pdf))
    assert [tableaux.texte_cellule(c, textes) for c in cellules] == [
        "Un", "Deux"]
