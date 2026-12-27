"""Mesure des contrastes, comparée à des couleurs connues d'avance."""
import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name

from tagwright.core import balisage, contenu, contraste, grille, regles
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure


def _pdf(flux, **page):
    pdf = pikepdf.new()
    polices = Dictionary(
        F1=Dictionary(Type=Name.Font, Subtype=Name.Type1,
                      BaseFont=Name.Helvetica),
        F2=Dictionary(Type=Name.Font, Subtype=Name.Type1,
                      BaseFont=Name("/Helvetica-Bold")))
    pdf.add_blank_page(page_size=(600, 800))
    p = pdf.pages[0].obj
    p.Resources = Dictionary(Font=polices)
    for cle, valeur in page.items():
        if cle == "objets":
            p.Resources.XObject = Dictionary()
            for nom, (octets, champs) in valeur.items():
                p.Resources.XObject[nom] = pdf.make_stream(octets, **champs)
        elif cle == "etats":
            p.Resources.ExtGState = valeur
        else:
            p[f"/{cle}"] = valeur
    p.Contents = pdf.make_stream(flux)
    return pdf


def _texte(couleur, taille=11, mots="Bonjour a tous", x=60, y=600, police="F1"):
    return (f"BT /{police} {taille} Tf {couleur} {x} {y} Td ({mots}) Tj ET\n"
            .encode())


def _mesurer(flux, **page):
    pdf = _pdf(flux, **page)
    return contraste.mesurer(contenu.octets(pdf), contenu.analyser(pdf)[0])


def _seule(flux, **page):
    mesures = _mesurer(flux, **page).mesures
    assert len(mesures) == 1, mesures
    return mesures[0]


def _gris(v):
    return f"{v / 255:.5f} g"


# ---------------------------------------------------------------- calculs

def test_valeurs_de_reference():
    noir, blanc = (0, 0, 0), (255, 255, 255)
    assert contraste.rapport(noir, blanc) == pytest.approx(21)
    assert contraste.rapport(blanc, blanc) == 1
    # Les deux gris qui encadrent le seuil de 4,5 sur fond blanc.
    assert contraste.rapport((118,) * 3, blanc) >= 4.5
    assert contraste.rapport((119,) * 3, blanc) < 4.5
    assert contraste.en_francais(4.4999) == "4,49 pour 1"


def test_lire_une_couleur():
    assert contraste.lire_hexa(" #1a2B3c ") == (26, 43, 60)
    assert contraste.lire_hexa("abc") == (170, 187, 204)
    for faux in ("", "#12", "#12345g", "rouge", "#1234567", "٣٣٣"):
        assert contraste.lire_hexa(faux) is None


@pytest.mark.parametrize("fond", [(255,) * 3, (0,) * 3, (200, 30, 30),
                                  (120,) * 3])
def test_proposer_une_couleur(fond):
    texte = (150, 150, 160)
    trouvee = contraste.proposer(texte, fond)
    assert contraste.rapport(trouvee, fond) >= 4.5
    assert contraste.proposer(trouvee, fond) == trouvee


# ----------------------------------------------------------------- mesure

@pytest.mark.parametrize("taille", [6, 8, 11, 40])
@pytest.mark.parametrize("gris", [118, 119])
def test_gris_au_bord_du_seuil(taille, gris):
    m = _seule(_texte(_gris(gris), taille))
    assert m.couleur == (gris,) * 3 and m.fond == (255,) * 3 and m.uni
    assert m.suffisant == (gris == 118 or taille >= 18)


def test_texte_sur_un_aplat():
    m = _seule(b"0 0 0.5 rg 40 580 300 50 re f " + _texte("1 0.5 0 rg"))
    assert m.fond == (0, 0, 128)
    assert m.couleur == pytest.approx((255, 128, 0), abs=1)


def test_grand_texte_et_gras():
    clair = _gris(140)                       # environ 3,4 pour 1
    assert not _seule(_texte(clair, 17)).suffisant
    assert _seule(_texte(clair, 18)).suffisant
    assert not _seule(_texte(clair, 14)).suffisant
    assert _seule(_texte(clair, 14, police="F2")).suffisant


def test_transparence():
    """La couleur écrite est noire, mais le texte se voit gris clair."""
    m = _seule(b"/G gs " + _texte("0 g"),
               etats=Dictionary(G=Dictionary(ca=0.3)))
    assert m.couleur == pytest.approx((178,) * 3, abs=2)
    assert not m.suffisant


def test_fond_varie():
    """À moitié sur du blanc, à moitié sur du noir : la pire moitié compte."""
    m = _seule(b"0 g 0 580 110 50 re f " + _texte(_gris(60), 14))
    assert not m.uni and not m.suffisant and m.fond == (0,) * 3


def test_texte_invisible():
    for flux in (_texte("1 g"), _texte("3 Tr 0 g"),
                 _texte("0 g") + b"0.5 g 0 0 600 800 re f"):
        r = _mesurer(flux)
        assert r.mesures == [] and r.caches == {0}


@pytest.mark.parametrize("page", [
    {}, {"Rotate": 90}, {"Rotate": 180}, {"Rotate": 270},
    {"CropBox": Array([30, 40, 500, 700])},
    {"CropBox": Array([30, 40, 500, 700]), "Rotate": 90},
    {"CropBox": Array([30, 40, 500, 700]), "Rotate": 270},
    {"MediaBox": Array([-50, -20, 550, 780])}])
def test_page_tournee_ou_rognee(page):
    """Un second texte, noir, trahirait un décalage."""
    r = _mesurer(_texte(_gris(150)) + _texte("0 g", y=570)
                 + b"0.9 1 0.9 rg 55 595 120 16 re f "
                 + _texte(_gris(150)), **page)
    assert {(m.couleur, m.fond) for m in r.mesures} \
        == {((150,) * 3, (230, 255, 230)), ((0,) * 3, (255,) * 3)}


def test_texte_dans_un_objet():
    police = Dictionary(Font=Dictionary(F1=Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica)))
    m = _seule(b"q 2 0 0 2 0 -600 cm /X Do Q", objets={"/X": (
        _texte(_gris(170)), dict(Type=Name.XObject, Subtype=Name.Form,
                                 BBox=Array([0, 0, 600, 800]),
                                 Resources=police))})
    assert m.taille == 22 and m.couleur == (170,) * 3 and not m.suffisant


def test_une_lettre_par_instruction():
    """Comme les PDF de navigateurs : un seul passage, pas quinze."""
    flux = b"BT /F1 12 Tf 0.6 g 60 600 Td (B) Tj 8 0 Td (o) Tj " \
           b"7 0 Td (n) Tj ET"
    assert _seule(flux).texte == "Bon"


def test_regrouper():
    r = _mesurer(_texte(_gris(150)) + _texte(_gris(150), y=500)
                 + _texte("0 g", y=400))
    paires = contraste.paires(r.mesures)
    assert [len(p.mesures) for p in paires] == [2, 1]
    assert paires[0].ou == "page 1" and "11 points" in paires[0].style


# ------------------------------------------------------------------ audit

@pytest.fixture
def auditer(tmp_path):
    ouverts = []

    def _auditer(flux, baliser=True):
        doc = Document()
        ouverts.append(doc)
        _pdf(flux).save(tmp_path / "d.pdf")
        doc.ouvrir(str(tmp_path / "d.pdf"))
        doc.contrastes()
        if baliser:
            doc.executer("Baliser", lambda pdf: (
                balisage.creer_socle(pdf, "fr-FR"),
                balisage.baliser_avec_titres(pdf)))
        return doc, _rapport(doc)
    yield _auditer
    for d in ouverts:
        d.fermer()


def _rapport(doc):
    return lire_structure(doc._pdf, doc.validations, doc.textes(),
                          doc.analyse(), contrastes=doc.contrastes())


def _ctr(rapport):
    return next(r for r in rapport.resultats if r.regle.id == "CTR-01")


def test_regle(auditer):
    """Mesuré avant le balisage, relié ensuite au bon élément."""
    doc, rapport = auditer(_texte("0 g", 24, "Titre", y=700)
                           + _texte(_gris(170), mots="Trop clair"))
    r = _ctr(rapport)
    assert r.etat == regles.NON_CONFORME and len(r.constats) == 1
    c = r.constats[0]
    assert c.noeud.texte == "Trop clair" and "#AAAAAA" in c.description
    assert "Contraste insuffisant" in c.noeud.problemes
    ligne = next(x for x in grille.evaluer(rapport) if x.id == "2.2")
    assert ligne.etat == regles.NON_CONFORME


def test_regle_conforme_mais_critere_a_juger(auditer):
    _, rapport = auditer(_texte("0 g"))
    assert _ctr(rapport).etat == regles.CONFORME
    ligne = next(x for x in grille.evaluer(rapport) if x.id == "2.2")
    assert ligne.a_juger and "images" in ligne.raison


def test_regle_sans_certitude(auditer):
    """Fond varié, artefact ou Figure : à l'auditeur de trancher."""
    _, rapport = auditer(b"/Artifact BMC " + _texte(_gris(170)) + b" EMC "
                         + _texte("0 g", y=400))
    assert _ctr(rapport).etat == regles.A_JUGER
    _, rapport = auditer(b"0 g 0 580 110 50 re f " + _texte(_gris(60)))
    assert _ctr(rapport).etat == regles.A_JUGER


def test_regle_non_testee_ou_sans_objet(auditer):
    doc, rapport = auditer(b"0 g 0 0 9 9 re f", baliser=False)
    assert _ctr(rapport).etat == regles.NON_APPLICABLE
    assert _ctr(lire_structure(doc._pdf)).etat == regles.NON_TESTE


def test_ponctuation_ignoree(auditer):
    _, rapport = auditer(_texte(_gris(170), mots="....")
                         + _texte("0 g", y=400))
    assert _ctr(rapport).etat == regles.CONFORME
