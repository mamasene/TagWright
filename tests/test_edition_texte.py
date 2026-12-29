"""Modifier un texte change ce texte, et rien d'autre."""
import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name

from tagwright.core import (
    balisage, contenu, edition_texte, garde_fou, police)
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure

LONG = (b"BT /F1 12 Tf 14 TL 72 700 Td (Une premiere ligne assez longue pour "
        b"remplir la largeur) Tj T* (et une deuxieme ligne qui la suit "
        b"aussitot, presque pleine) Tj T* (puis la fin.) Tj ET "
        b"BT /F1 12 Tf 72 500 Td (Autre paragraphe) Tj ET")


def _document(tmp_path, flux, rotation=0, liens=()):
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612, 792))
    page.Resources = Dictionary(Font=Dictionary(F1=Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica,
        Encoding=Name.WinAnsiEncoding)))
    page.Contents = pdf.make_stream(flux)
    if rotation:
        page.obj.Rotate = rotation
    if liens:
        page.obj.Annots = Array([pdf.make_indirect(Dictionary(
            Type=Name.Annot, Subtype=Name.Link, Rect=Array(r)))
            for r in liens])
    balisage.creer_socle(pdf)
    balisage.baliser_avec_titres(pdf)
    chemin = tmp_path / "t.pdf"
    pdf.save(chemin)
    doc = Document()
    doc.ouvrir(str(chemin))
    return doc


def _noeuds(doc):
    pile, resultat = [lire_structure(
        doc._pdf, textes=doc.textes()).racine], []
    while pile:
        n = pile.pop()
        pile += reversed(n.enfants)
        if n.texte and not n.enfants:
            resultat.append(n)
    return resultat


def _changer(doc, i, texte):
    r = doc.modifier_texte(_noeuds(doc)[i]._obj, texte)
    return r, [n.texte for n in _noeuds(doc)]


@pytest.mark.parametrize("flux", [
    b"BT /F1 12 Tf 72 700 Td (Le 3 mai) Tj 0 -40 Td (Suite) Tj ET",
    b"BT /F1 12 Tf 72 700 Td [(L) 20 (e 3) -300 (mai)] TJ 0 -40 Td "
    b"(Suite) Tj ET",
    b"q .5 0 0 .5 0 0 cm BT /F1 1 Tf 24 0 0 24 144 1400 Tm (Le 3 mai) Tj "
    b"0 -4 Td (Suite) Tj ET Q",
    b"BT /F1 12 Tf 40 TL 72 740 Td (Le 3 mai) ' (Suite) ' ET",
    b"BT /F1 12 Tf 40 TL 72 740 Td 2 1 (Le 3 mai) \" (Suite) ' ET",
    b"BT /F1 12 Tf 80 Tz 1 Tc 72 700 Td (Le 3) Tj ( mai) Tj 0 -40 Td "
    b"(Suite) Tj ET",
])
def test_formes_du_flux(tmp_path, flux):
    doc = _document(tmp_path, flux)
    assert [n.texte for n in _noeuds(doc)] == ["Le 3 mai", "Suite"]
    assert _changer(doc, 0, "Le 14 juin")[1] == ["Le 14 juin", "Suite"]
    assert doc.annuler() == "Modifier un texte"
    assert [n.texte for n in _noeuds(doc)] == ["Le 3 mai", "Suite"]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_page_tournee(tmp_path, rotation):
    doc = _document(
        tmp_path, b"BT /F1 12 Tf 72 700 Td (Le 3 mai) Tj ET", rotation)
    assert _changer(doc, 0, "Le 4 mai")[1] == ["Le 4 mai"]


def test_couleur_et_taille_gardees(tmp_path):
    doc = _document(tmp_path, b"BT /F1 12 Tf 72 700 Td (Prix : ) Tj 1 0 0 rg "
                              b"(10 euros) Tj 0 g ( net) Tj ET")
    assert _changer(doc, 0, "Prix : 25 euros net")[1] == [
        "Prix : 25 euros net"]
    page = contenu.lire_affichages(contenu.octets(doc._pdf))[0]
    rouges = "".join(c.texte for a in page for c in a.caracteres
                     if c.couleur == (1, 0, 0))
    assert rouges.strip() == "25 euros"


def test_le_paragraphe_passe_a_la_ligne(tmp_path):
    doc = _document(tmp_path, LONG)
    neuf = ("Une toute premiere ligne assez longue pour remplir la largeur et "
            "une deuxieme ligne qui la suit aussitot, presque pleine puis la "
            "fin.")
    _, textes = _changer(doc, 0, neuf)
    assert textes == [neuf, "Autre paragraphe"]
    droite = max(c.x_fin for a in contenu.lire_affichages(
        contenu.octets(doc._pdf))[0] for c in a.caracteres)
    assert droite < 612 - 72


def test_raccourcir_remonte_les_mots(tmp_path):
    doc = _document(tmp_path, LONG)
    neuf = "Une ligne et une deuxieme ligne puis la fin."
    assert _changer(doc, 0, neuf)[1][0] == neuf
    hauteurs = {round(c.y) for a in contenu.lire_affichages(
        contenu.octets(doc._pdf))[0] for c in a.caracteres if c.texte.strip()}
    assert hauteurs == {700, 500}


def test_retour_a_la_ligne_voulu(tmp_path):
    """Une adresse garde ses lignes, même si la place existe."""
    doc = _document(tmp_path, b"BT /F1 12 Tf 14 TL 72 700 Td (Mairie) Tj T* "
                              b"(12 avenue de la grande Republique) Tj T* "
                              b"(Lyon) Tj ET")
    n = len(_noeuds(doc))
    assert n == 1
    _changer(doc, 0, "Mairies 12 avenue de la grande Republique Lyon")
    page = contenu.lire_affichages(contenu.octets(doc._pdf))[0]
    premiere = "".join(c.texte for a in page for c in a.caracteres
                       if round(c.y) == 700)
    assert premiere.strip() == "Mairies"


def test_trop_long(tmp_path):
    doc = _document(tmp_path, b"BT /F1 12 Tf 72 700 Td (Titre) Tj ET")
    avant = contenu.octets(doc._pdf)
    with pytest.raises(edition_texte.TexteNonModifiable, match="trop long"):
        doc.modifier_texte(_noeuds(doc)[0]._obj, "x" * 300)
    assert [n.texte for n in _noeuds(doc)] == ["Titre"]
    assert not garde_fou.ecarts(garde_fou.empreintes(avant),
                                garde_fou.empreintes(contenu.octets(doc._pdf)))


def test_lettre_absente_de_la_police(tmp_path):
    if police.trouver() is None:
        pytest.skip("aucune police système")
    doc = _document(tmp_path, b"BT /F1 12 Tf 72 700 Td (Le coeur) Tj ET")
    r, textes = _changer(doc, 0, "Le cœur, Dvořák")
    assert textes == ["Le cœur, Dvořák"]
    assert len(r["polices"]) == 1            # « ř » n'est pas en WinAnsi
    # La police incorporée ne contient que les lettres utiles.
    polices = doc._pdf.pages[0].Resources.Font
    f = next(p for n, p in polices.items() if n.startswith("/TagWright"))
    fichier = f.DescendantFonts[0].FontDescriptor.FontFile2
    assert len(fichier.read_raw_bytes()) < 60_000


def test_le_lien_suit(tmp_path):
    doc = _document(
        tmp_path, b"BT /F1 12 Tf 72 700 Td (Voir ici le site officiel) Tj ET",
        liens=[(118, 696, 206, 712)])
    avant = [float(v) for v in doc._pdf.pages[0].Annots[0].Rect]
    _changer(doc, 0, "Voir donc ici le site officiel")
    apres = [float(v) for v in doc._pdf.pages[0].Annots[0].Rect]
    assert apres[0] - avant[0] == pytest.approx(30, abs=3)
    assert apres[2] - apres[0] == pytest.approx(avant[2] - avant[0], abs=.5)


def test_refus_expliques(tmp_path):
    doc = _document(tmp_path, LONG)
    document = doc._pdf.Root.StructTreeRoot.K[0]
    with pytest.raises(edition_texte.TexteNonModifiable, match="plusieurs"):
        doc.texte_modifiable(document)
    n = _noeuds(doc)[0]._obj
    with pytest.raises(edition_texte.TexteNonModifiable, match="vide"):
        doc.modifier_texte(n, "  ")
    n = _noeuds(doc)[0]._obj
    n.ActualText = pikepdf.String("autre")
    with pytest.raises(edition_texte.TexteNonModifiable, match="ActualText"):
        doc.texte_modifiable(n)


def test_un_autre_texte_touche_est_refuse(tmp_path, monkeypatch):
    """Le contrôle est indépendant : il voit ce que le moteur aurait raté."""
    doc = _document(tmp_path, LONG)
    vrai = edition_texte.modifier

    def fautif(pdf, *args):
        fait = vrai(pdf, *args)
        flux = pdf.pages[0].Contents.read_bytes()
        pdf.pages[0].Contents = pdf.make_stream(
            flux + b" 1 0 0 rg 300 300 50 50 re f")
        return fait
    monkeypatch.setattr(edition_texte, "modifier", fautif)
    with pytest.raises(garde_fou.RenduModifie):
        doc.modifier_texte(_noeuds(doc)[1]._obj, "Autre texte")
    assert _noeuds(doc)[1].texte == "Autre paragraphe"


def test_contrastes_mesures_a_nouveau(tmp_path):
    doc = _document(tmp_path, LONG)
    avant = doc.contrastes()
    _changer(doc, 1, "Autre chose")
    assert doc.contrastes() is not avant
