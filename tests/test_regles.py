"""
Chaque règle sur un document sain, puis sur le même avec un seul défaut : elle
doit se taire dans le premier cas et parler dans le second.
"""
import json
from types import SimpleNamespace

import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name, String

from tagwright.core import (
    contenu, contraste, grille, rapport_audit, regles, verapdf)
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure
from tagwright.core.validations import Validations, chemin_compagnon


class Fabrique:
    """Un petit document entièrement conforme, qu'on abîme ensuite."""

    def __init__(self):
        self.pdf = p = pikepdf.new()
        p.add_blank_page(page_size=(595, 842))
        self.page = p.pages[0].obj
        self.page.Resources = Dictionary(Font=Dictionary(F1=Dictionary(
            Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica,
            Encoding=Name.WinAnsiEncoding)))
        self.page.Tabs = Name.S
        self.flux(b"/H1 <</MCID 0>> BDC BT /F1 20 Tf 50 750 Td (Titre) Tj ET "
                  b"EMC /P <</MCID 1>> BDC BT /F1 12 Tf 50 700 Td "
                  b"(Le guide complet) Tj ET EMC")
        self.titre = self.el("H1", 0)
        self.image = self.el("Figure", Alt=String("Un chat dort"))
        self.entete = self.el("TH", A=Dictionary(O=Name.Table,
                                                 Scope=Name.Column))
        self.donnee = self.el("TD")
        self.lignes = [self.el("TR", self.entete), self.el("TR", self.donnee)]
        self.table = self.el("Table", *self.lignes)
        self.puce = self.el("LI", self.el("LBody"))
        self.lien = self.annot("Link", Contents=String("Le guide complet"))
        self.el_lien = self.el("Link", 1, self.objr(self.lien))
        self.champ = self.annot("Widget", FT=Name.Tx, T=String("nom"),
                                TU=String("Votre nom"))
        self.el_champ = self.el("Form", self.objr(self.champ))
        self.note = self.el("Note", ID=String("n1"))
        self.formule = self.el("Formula", Alt=String("E = mc2"))
        self.doc = self.el(
            "Document", self.titre, self.image, self.table,
            self.el("L", self.puce), self.el("P", self.el_lien),
            self.el_champ, self.note, self.formule)
        p.Root.StructTreeRoot = p.make_indirect(Dictionary(
            Type=Name.StructTreeRoot, K=Array([self.doc]),
            RoleMap=Dictionary(Illustration=Name.Figure)))
        p.Root.MarkInfo = Dictionary(Marked=True)
        p.Root.Lang = String("fr-FR")
        p.Root.ViewerPreferences = Dictionary(DisplayDocTitle=True)
        with p.open_metadata() as m:
            m["dc:title"] = "Document sain"

    def flux(self, octets):
        self.page.Contents = self.pdf.make_stream(octets)

    def el(self, role, *enfants, **champs):
        return self.pdf.make_indirect(Dictionary(
            Type=Name.StructElem, S=Name("/" + role), Pg=self.page,
            K=Array(list(enfants)), **champs))

    def annot(self, genre, **champs):
        a = self.pdf.make_indirect(Dictionary(
            Type=Name.Annot, Subtype=Name("/" + genre),
            Rect=Array([50, 50, 90, 70]), **champs))
        if "/Annots" not in self.page:
            self.page.Annots = Array()
        self.page.Annots.append(a)
        return a

    def objr(self, annotation):
        return Dictionary(Type=Name.OBJR, Obj=annotation)

    def ajouter(self, *elements):
        for e in elements:
            self.doc.K.append(e)

    def rapport(self, **options):
        textes = {k: v.texte for k, v in contenu.contenus_marques(
            contenu.analyser(self.pdf)[0]).items()}
        analyse = contenu.analyser(self.pdf)
        return lire_structure(
            self.pdf, textes=textes, analyse=analyse,
            contrastes=contraste.mesurer(contenu.octets(self.pdf),
                                         analyse[0]), **options)


@pytest.fixture
def f():
    fabrique = Fabrique()
    yield fabrique
    fabrique.pdf.close()


def _etats(rapport):
    return {r.regle.id: r.etat for r in rapport.resultats}


def test_document_sain(f):
    rapport = f.rapport()
    assert [(p.regle, p.description) for p in rapport.problemes] == []
    assert regles.NON_TESTE not in _etats(rapport).values()


def _sans_balisage(f):
    del f.pdf.Root.StructTreeRoot


def _vingt_pages(f):
    for _ in range(20):
        f.pdf.add_blank_page()


def _page_numerisee(f):
    f.pdf.add_blank_page(page_size=(595, 842))
    image = f.pdf.make_stream(b"\x00", Type=Name.XObject, Subtype=Name.Image,
                              Width=1, Height=1, BitsPerComponent=8,
                              ColorSpace=Name.DeviceGray)
    page = f.pdf.pages[1].obj
    page.Resources = Dictionary(XObject=Dictionary(I=image))
    page.Contents = f.pdf.make_stream(
        b"/Artifact BMC q 595 0 0 842 0 0 cm /I Do Q EMC")


def _xfa(f, valeur):
    f.pdf.Root.AcroForm = Dictionary(XFA=f.pdf.make_stream(
        b"<acrobat7><dynamicRender\n>" + valeur + b"</dynamicRender>"))


C, D = regles.NON_CONFORME, regles.A_JUGER

DEFAUTS = [
    ("DOC-01", C, _sans_balisage),
    ("DOC-01", C, lambda f: f.pdf.Root.__delattr__("MarkInfo")),
    ("DOC-02", C, lambda f: f.pdf.Root.__delattr__("Lang")),
    ("DOC-03", C, lambda f: f.titre.__setattr__("Lang", String("français"))),
    ("DOC-03", D, lambda f: f.titre.__setattr__("Lang", String("f-fr"))),
    ("DOC-04", C, lambda f: f.pdf.Root.__delattr__("Metadata")),
    ("DOC-05", C, lambda f: f.pdf.Root.__delattr__("ViewerPreferences")),
    ("DOC-06", C, lambda f: f.pdf.Root.MarkInfo.__setattr__("Suspects",
                                                            True)),
    ("DOC-08", C, lambda f: _xfa(f, b"required")),
    ("DOC-09", D, _vingt_pages),
    ("CON-01", C, lambda f: f.titre.__setattr__("K", Array())),
    ("CON-01", C, lambda f: f.flux(b"BT /F1 12 Tf 9 9 Td (Oubli) Tj ET")),
    ("CON-02", D, _page_numerisee),
    ("CTR-01", C, lambda f: f.flux(
        b"/H1 <</MCID 0>> BDC 0.8 g BT /F1 20 Tf 50 750 Td (Titre) Tj ET EMC "
        b"/P <</MCID 1>> BDC 0 g BT /F1 12 Tf 50 700 Td (Le guide) Tj ET "
        b"EMC")),
    ("STR-01", C, lambda f: f.titre.__setattr__("S", Name.Titre)),
    ("STR-01", C, lambda f: f.pdf.Root.StructTreeRoot.RoleMap.__setattr__(
        "Boucle", Name.Boucle)),
    ("STR-02", C, lambda f: f.pdf.Root.StructTreeRoot.RoleMap.__setattr__(
        "P", Name.H1)),
    ("IMG-01", C, lambda f: f.image.__delattr__("Alt")),
    ("IMG-01", C, lambda f: (f.image.__delattr__("Alt"),
                             f.image.__setattr__("S", Name.Illustration))),
    ("IMG-02", D, lambda f: f.image.__setattr__("Alt", String("IMG_0123"))),
    ("IMG-02", D, lambda f: f.image.__setattr__("Alt", String("photo.jpg"))),
    ("IMG-02", D, lambda f: f.image.__setattr__("Alt", String("Une image"))),
    ("IMG-03", C, lambda f: f.formule.__delattr__("Alt")),
    ("TIT-01", C, lambda f: f.titre.__setattr__("S", Name.H2)),
    ("TIT-01", C, lambda f: f.ajouter(f.el("H3"))),
    ("TIT-02", D, lambda f: f.titre.__setattr__("S", Name.P)),
    ("TIT-03", D, lambda f: f.ajouter(f.el("H2"))),
    ("TIT-04", C, lambda f: f.ajouter(f.el("H"))),
    ("LIS-01", C, lambda f: f.ajouter(f.el("LI"))),
    ("LIS-01", C, lambda f: f.puce.K.append(f.el("P"))),
    ("LIS-02", C, lambda f: f.ajouter(f.el("TOCI"))),
    ("TAB-01", C, lambda f: f.entete.__setattr__("S", Name.TD)),
    ("TAB-02", C, lambda f: f.table.K.append(f.el("P"))),
    ("TAB-02", C, lambda f: f.table.K.append(f.el("THead"))),
    ("TAB-03", C, lambda f: f.entete.__delattr__("A")),
    ("TAB-04", D, lambda f: f.entete.A.__setattr__("Scope", Name.Row)
     or f.lignes[0].K.append(f.el("TH", A=Dictionary(
         O=Name.Table, Scope=Name.Row)))),
    ("TAB-05", C, lambda f: f.lignes[1].K.append(f.el("TD"))),
    ("NOT-01", C, lambda f: f.note.__delattr__("ID")),
    ("LIE-01", C, lambda f: f.el_lien.__setattr__("K", Array([1]))),
    ("LIE-02", C, lambda f: f.lien.__delattr__("Contents")),
    ("LIE-03", D, lambda f: f.flux(
        b"/H1 <</MCID 0>> BDC BT /F1 20 Tf 50 750 Td (Titre) Tj ET EMC /P "
        b"<</MCID 1>> BDC BT /F1 12 Tf 50 700 Td (Cliquez ici) Tj ET EMC")),
    ("FOR-01", C, lambda f: f.champ.__delattr__("TU")),
    ("FOR-02", C, lambda f: f.el_champ.__setattr__("S", Name.P)),
    ("ANN-01", C, lambda f: f.annot("Text", Contents=String("à revoir"))),
    ("ANN-02", C, lambda f: f.page.__delattr__("Tabs")),
]


@pytest.mark.parametrize(
    "identifiant, etat, abimer", DEFAUTS,
    ids=[f"{d[0]}-{i}" for i, d in enumerate(DEFAUTS)])
def test_defaut_signale(f, identifiant, etat, abimer):
    abimer(f)
    assert _etats(f.rapport())[identifiant] == etat


def test_toutes_les_regles_ont_un_test_de_defaut():
    # DOC-07 demande un fichier chiffré, CON-03 une police défectueuse : ils
    # ont leur propre test.
    assert {r.id for r in regles.REGLES} - {d[0] for d in DEFAUTS} \
        == {"DOC-07", "CON-03"}


def test_protection_et_police(f):
    # qpdf autorise toujours l'accessibilité quand il chiffre : on simule.
    def controler(p):
        pdf = SimpleNamespace(is_encrypted=True,
                              encryption=SimpleNamespace(P=p))
        return list(regles.par_id("DOC-07").fonction(
            SimpleNamespace(pdf=pdf)))
    assert not controler(-1) and controler(-1 & ~(1 << 9))
    # Une correspondance vers U+0000 : le texte affiché n'a pas de sens.
    f.page.Resources.Font.F1.ToUnicode = f.pdf.make_stream(
        b"/CIDInit /ProcSet findresource begin begincmap "
        b"1 begincodespacerange <00> <FF> endcodespacerange "
        b"1 beginbfchar <54> <0000> endbfchar endcmap end")
    assert _etats(f.rapport())["CON-03"] == regles.NON_CONFORME


def test_les_references_ne_sont_pas_des_elements(f):
    """Un lien pointe vers une annotation : ce n'est pas un élément « ? »."""
    assert "?" not in f.rapport().inventaire


def test_cellules_fusionnees_acceptees(f):
    fusion = f.el("TH", A=Dictionary(O=Name.Table, Scope=Name.Column,
                                     ColSpan=2))
    haute = f.el("TD", A=Dictionary(O=Name.Table, RowSpan=2))
    f.table.K = Array([f.el("TR", fusion), f.el("TR", haute, f.el("TD")),
                       f.el("TR", f.el("TD"))])
    assert _etats(f.rapport())["TAB-05"] == regles.CONFORME


def test_non_teste_n_est_pas_conforme(f):
    """Sans lecture des pages, l'audit dit qu'il n'a pas contrôlé."""
    etats = _etats(lire_structure(f.pdf))
    assert etats["CON-01"] == etats["CON-02"] == regles.NON_TESTE
    rapport = f.rapport()
    rapport.analyse = ([None], [(1, "illisible")])
    from tagwright.core.structure import recalculer_rapport
    recalculer_rapport(rapport, f.pdf)
    assert _etats(rapport)["CON-01"] == regles.NON_TESTE
    couverture = grille.couverture(rapport, grille.evaluer(rapport))
    assert "NON TESTÉ" in couverture.phrase


# ----------------------------------------------------------------- veraPDF

def _verdict(*tests):
    return verapdf.RapportVeraPDF(regles=[
        verapdf.RegleEchouee(clause=t.split("-")[0],
                             test_number=t.split("-")[1], nb_echecs=2,
                             description="Rule") for t in tests])


def test_verapdf_complete_l_audit_sans_doublon(f):
    f.image.__delattr__("Alt")
    rapport = f.rapport(verdict=_verdict("7.3-1", "7.21.4.1-1", "7.9-1"))
    vera = [p for p in rapport.problemes if p.source == "veraPDF"]
    # 7.3-1 est déjà signalé par IMG-01.
    assert [p.regle for p in vera] == ["UA 7.21.4.1-1", "NOT-01"]
    assert "polices" in vera[0].description
    assert _etats(rapport)["NOT-01"] == regles.NON_CONFORME


def test_marqueur_permis():
    permis = verapdf.marqueur_permis
    assert permis(_verdict("5-1"), True)[0]
    assert not permis(_verdict("5-1"), False)[0]
    assert not permis(_verdict("5-1", "7.3-1"), True)[0]
    assert not permis(None, True)[0]
    assert not permis(verapdf.RapportVeraPDF(), True)[0]


# ------------------------------------------------------------------ grille

def _critere(lignes, identifiant):
    return next(x for x in lignes if x.id == identifiant)


def test_grille(f):
    v = Validations()
    lignes = grille.evaluer(f.rapport(), v)
    assert len(lignes) == 47                 # 46 critères et un complément
    assert _critere(lignes, "8.1").etat == regles.CONFORME
    assert _critere(lignes, "1.3").a_juger
    assert _critere(lignes, "9.9").etat == regles.NON_APPLICABLE
    assert grille.taux(lignes) is None

    for x in lignes:
        v.juger(x.cle, "conforme")
    assert grille.taux(grille.evaluer(f.rapport(), v)) == 100

    # Un défaut prouvé l'emporte sur le jugement.
    f.image.__delattr__("Alt")
    ligne = _critere(grille.evaluer(f.rapport(), v), "1.2")
    assert ligne.etat == regles.NON_CONFORME and "IMG-01" in ligne.raison


# --------------------------------------------------------------- jugements

def _enregistrer(f, tmp_path):
    chemin = tmp_path / "doc.pdf"
    f.pdf.save(chemin)
    doc = Document()
    doc.ouvrir(str(chemin))
    return doc, chemin


def test_jugements_dates_et_relus(f, tmp_path):
    doc, chemin = _enregistrer(f, tmp_path)
    doc.validations.auditeur = "Awa"
    doc.validations.juger("critere:1.3", "non conforme", "Page 2")
    doc.enregistrer_validations()
    doc.fermer()
    doc.ouvrir(str(chemin))
    j = doc.validations.jugement("critere:1.3")
    assert (j["auditeur"], j["commentaire"]) == ("Awa", "Page 2")
    assert j["date"] and len(doc.validations.historique) == 1
    doc.fermer()
    # Le PDF change ailleurs : le jugement reste, mais ne compte plus.
    with pikepdf.open(chemin, allow_overwriting_input=True) as pdf:
        pdf.Root.Lang = String("en")
        pdf.save(chemin)
    doc.ouvrir(str(chemin))
    assert doc.validations.fichier_modifie
    assert doc.validations.verdict("critere:1.3") is None
    ligne = _critere(grille.evaluer(lire_structure(doc._pdf),
                                    doc.validations), "1.3")
    assert ligne.a_juger and "a changé" in ligne.raison
    doc.fermer()


def test_ancien_format_et_fichier_abime(tmp_path):
    chemin = str(tmp_path / "x.pdf")
    v = Validations()
    for texte, nombre in (('{"validees": ["0/1", "0/2"]}', 2), ("[1]", 0),
                          ("{", 0), ('{"jugements": {"a": 3}}', 0)):
        with open(chemin_compagnon(chemin), "w", encoding="utf-8") as c:
            c.write(texte)
        v.charger(chemin)
        assert v.nombre() == nombre


def test_balisage_refait_puis_annule(f, tmp_path):
    doc, _ = _enregistrer(f, tmp_path)
    doc.validations.juger("critere:6.1", "conforme")
    doc.executer("Essai", lambda pdf: None)
    assert doc.validations.verdict("critere:6.1") is None
    doc.annuler()
    assert doc.validations.verdict("critere:6.1") == "conforme"
    doc.fermer()


def test_regle_sur_tout_le_document_validee(f):
    f.titre.S = Name.P
    v = Validations()
    assert [p.regle for p in f.rapport(validations=v).problemes] == ["TIT-02"]
    v.juger("regle:TIT-02", "conforme")
    rapport = f.rapport(validations=v)
    assert not rapport.problemes
    assert _etats(rapport)["TIT-02"] == regles.CONFORME


# ----------------------------------------------------------------- rapport

def test_formats_du_rapport(f, tmp_path):
    f.image.Alt = String("=1+1.png")
    f.titre.S = Name.H2
    doc, _ = _enregistrer(f, tmp_path)
    doc.validations.juger("critere:1.3", "conforme", "=<b>vu</b>|")
    donnees = rapport_audit.rassembler_donnees(
        doc, lire_structure(doc._pdf, analyse=doc.analyse()),
        validations=doc.validations)
    doc.fermer()

    page = rapport_audit.generer_html(donnees)
    assert "<b>" not in page and "&lt;b&gt;" in page
    assert "Cet audit n'est pas terminé" in page.replace("&#x27;", "'")
    assert "CC BY 3.0 LU" in page
    assert "\\<b\\>vu\\</b\\>\\|" in rapport_audit.generer_markdown(donnees)

    tableau = rapport_audit.generer_csv(donnees)
    assert all(cellule[:1] not in "=+@" or not cellule
               for ligne in tableau.splitlines()
               for cellule in ligne.split(";"))
    donnees_json = json.loads(rapport_audit.generer_json(donnees))
    assert "TIT-01" in {p["regle"] for p in donnees_json["erreurs"]}
    assert len(donnees_json["criteres"]) == 47
    assert donnees_json["empreinte"]
