"""
Corriger l'arbre, les liens, les champs, les tableaux et les listes. Chaque
opération passe par Document.executer, qui refuse tout écart de rendu ; on
vérifie en plus que l'arbre et le ParentTree restent d'accord.
"""
import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name, String

from tagwright.core import (
    arbre, balisage, contenu, detection_tableaux, emplacement, interactifs,
    lecture, listes, parcours, regles, signets, tableaux)
from tagwright.core.balisage import BalisageError
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure


def ligne(x, y, texte, taille=12):
    return f"BT /F1 {taille} Tf {x} {y} Td ({texte}) Tj ET ".encode("latin-1")


class Atelier:
    """Un document ouvert, ses objets, et l'exécution sous contrôle."""

    def __init__(self, dossier, flux, annotations=(), baliser=True, pages=1):
        chemin = dossier / "a.pdf"
        with pikepdf.new() as pdf:
            for _ in range(pages):
                pdf.add_blank_page(page_size=(595, 842))
                page = pdf.pages[-1].obj
                page.Resources = Dictionary(Font=Dictionary(F1=Dictionary(
                    Type=Name.Font, Subtype=Name.Type1,
                    BaseFont=Name.Helvetica, Encoding=Name.WinAnsiEncoding)))
                page.Contents = pdf.make_stream(flux)
            if annotations:
                pdf.pages[0].obj.Annots = Array([
                    pdf.make_indirect(a) for a in annotations])
            pdf.save(chemin)
        self.doc = Document()
        self.doc.ouvrir(str(chemin))
        if baliser:
            self.faire(lambda pdf: (
                balisage.creer_socle(pdf, "fr-FR"),
                balisage.baliser_avec_titres(pdf)))

    @property
    def pdf(self):
        return self.doc._pdf

    @property
    def pages(self):
        return self.doc.analyse()[0]

    def faire(self, operation, **options):
        r = self.doc.executer("Essai", operation, **options)
        assert arbre.incoherences(self.pdf) == []
        return r

    def rapport(self):
        return lire_structure(self.pdf, textes=self.doc.textes(),
                              analyse=self.doc.analyse())

    def elements(self):
        """Enfants de l'élément Document."""
        return self.rapport().racine.enfants[0].enfants

    def objets(self):
        return [n._obj for n in self.elements()]

    def forme(self, noeud=None):
        noeud = noeud or self.rapport().racine.enfants[0]
        enfants = "".join(f" {self.forme(e)}" for e in noeud.enfants)
        return f"({noeud.role}{enfants})" if enfants else noeud.role

    def etat(self, regle):
        return next(r.etat for r in self.rapport().resultats
                    if r.regle.id == regle)


TROIS = ligne(50, 760, "Titre", 24) + ligne(50, 700, "Premier paragraphe") \
    + ligne(50, 640, "Deuxieme paragraphe") + ligne(50, 580, "Troisieme")


@pytest.fixture
def trois(tmp_path):
    atelier = Atelier(tmp_path, TROIS)
    yield atelier
    atelier.doc.fermer()


# ------------------------------------------------------------------- arbre

def _textes(atelier):
    return [n.texte.split()[0] for n in atelier.elements()]


def test_deplacer(trois):
    message = trois.faire(lambda pdf: arbre.deplacer(
        pdf, trois.objets()[1], False), pages_intactes=True)
    assert message == "Placé après P"
    assert _textes(trois) == ["Titre", "Deuxieme", "Premier", "Troisieme"]
    with pytest.raises(BalisageError, match="premier"):
        trois.faire(lambda pdf: arbre.deplacer(
            pdf, trois.objets()[0], True), pages_intactes=True)
    trois.doc.annuler()
    assert _textes(trois) == ["Titre", "Premier", "Deuxieme", "Troisieme"]


def test_envelopper_entrer_sortir(trois):
    trois.faire(lambda pdf: arbre.envelopper(
        pdf, trois.objets()[0], 2, "Sect"), pages_intactes=True)
    assert trois.forme() == "(Document (Sect H1 P) P P)"
    trois.faire(lambda pdf: arbre.entrer(pdf, trois.objets()[1]),
                pages_intactes=True)
    assert trois.forme() == "(Document (Sect H1 P P) P)"
    # Sortir l'élément du milieu coupe la section : l'ordre ne change pas.
    milieu = trois.elements()[0].enfants[1]._obj
    trois.faire(lambda pdf: arbre.sortir(pdf, milieu), pages_intactes=True)
    assert trois.forme() == "(Document (Sect H1) P (Sect P) P)"
    with pytest.raises(BalisageError, match="premier niveau"):
        arbre.sortir(trois.pdf, trois.objets()[1])


def test_entrer_refuse(trois):
    with pytest.raises(BalisageError, match="ne peut pas contenir"):
        arbre.entrer(trois.pdf, trois.objets()[2])


def test_retirer_niveau(trois):
    section = trois.faire(lambda pdf: arbre.envelopper(
        pdf, trois.objets()[1], 2, "Sect").objgen, pages_intactes=True)
    trois.faire(lambda pdf: arbre.retirer_niveau(
        pdf, pdf.get_object(section)), pages_intactes=True)
    assert trois.forme() == "(Document H1 P P P)"
    with pytest.raises(BalisageError, match="directement du texte"):
        arbre.retirer_niveau(trois.pdf, trois.objets()[1])


def test_fusionner_et_scinder(trois):
    trois.faire(lambda pdf: arbre.fusionner(pdf, trois.objets()[1], 3),
                pages_intactes=True)
    assert trois.forme() == "(Document H1 P)"
    fusionne = trois.elements()[1]
    assert fusionne.texte == "Premier paragraphe Deuxieme paragraphe Troisieme"
    points = arbre.points_de_coupe(trois.pdf, fusionne._obj, trois.pages)
    assert [p[0] for p in points] == ["Deuxieme paragraphe", "Troisieme"]
    trois.faire(lambda pdf: arbre.scinder(
        pdf, trois.objets()[1], points[1][1], trois.pages))
    assert _textes(trois) == ["Titre", "Premier", "Troisieme"]


def test_scinder_au_milieu_d_un_meme_marquage(tmp_path):
    """Un paragraphe de trois lignes, écrit dans un seul bloc de texte."""
    a = Atelier(tmp_path, b"BT /F1 12 Tf 14 TL 50 700 Td (Ligne une) Tj T* "
                          b"(Ligne deux) Tj T* (Ligne trois) Tj ET")
    assert a.forme() == "(Document P)"
    points = arbre.points_de_coupe(a.pdf, a.objets()[0], a.pages)
    assert [p[0] for p in points] == ["Ligne deux", "Ligne trois"]
    a.faire(lambda pdf: arbre.scinder(
        pdf, a.objets()[0], points[0][1], a.pages))
    assert [n.texte for n in a.elements()] == [
        "Ligne une", "Ligne deux Ligne trois"]
    a.doc.annuler()
    assert a.forme() == "(Document P)"


def test_texte_de_remplacement_protege(trois):
    trois.objets()[1].ActualText = String("Autre texte")
    for operation in (
            lambda pdf: arbre.fusionner(pdf, trois.objets()[1], 2),
            lambda pdf: arbre.scinder(pdf, trois.objets()[1], (1, None),
                                      trois.pages)):
        with pytest.raises(BalisageError, match="remplacement"):
            operation(trois.pdf)


def test_fusion_de_natures_differentes_refusee(trois):
    trois.faire(lambda pdf: arbre.envelopper(
        pdf, trois.objets()[2], 1, "Sect"), pages_intactes=True)
    with pytest.raises(BalisageError, match="natures différentes"):
        arbre.fusionner(trois.pdf, trois.objets()[1], 2)


def test_arbre_seul_ne_touche_pas_aux_pages(trois):
    def abimer(pdf):
        pdf.pages[0].Contents = pdf.make_stream(b"")
    with pytest.raises(Exception, match="contenu d'une page"):
        trois.doc.executer("Essai", abimer, pages_intactes=True)
    assert trois.forme() == "(Document H1 P P P)"


# ---------------------------------------------------------- liens et champs

def lien(x0, y0, x1, y1, uri="https://exemple.org"):
    return Dictionary(Type=Name.Annot, Subtype=Name.Link,
                      Rect=Array([x0, y0, x1, y1]),
                      A=Dictionary(S=Name.URI, URI=String(uri)))


def champ(x0, y0, x1, y1, nom, genre=Name.Tx, **champs):
    return Dictionary(Type=Name.Annot, Subtype=Name.Widget, FT=genre,
                      T=String(nom), Rect=Array([x0, y0, x1, y1]), **champs)


def _baliser_interactifs(a):
    presents = interactifs.lister(a.pdf, a.pages)
    return presents, a.faire(lambda pdf: interactifs.baliser(
        pdf, a.pages, {(i.page, i.rang): i.description or i.proposition
                       for i in presents}))


def test_lien_au_milieu_d_un_paragraphe(tmp_path):
    a = Atelier(tmp_path, b"BT /F1 12 Tf 50 700 Td (Voir le ) Tj "
                          b"(guide complet) Tj ( en ligne.) Tj ET",
                [lien(87, 696, 163, 712)])
    presents, compte = _baliser_interactifs(a)
    assert presents[0].proposition == "guide complet"
    assert presents[0].detail == "https://exemple.org"
    assert compte == {"balises": 1, "decrits": 1, "sans_texte": 0}
    assert a.forme() == "(Document (P Link))"
    p = a.elements()[0]
    assert p.enfants[0].texte == "guide complet"
    lignes = [t for t, _ in lecture.lire(
        a.pdf, a.rapport().racine, a.doc.textes(), a.pages)]
    assert lignes == ["— Page 1 —",
                      "Voir le [lien : guide complet] en ligne."]
    for regle in ("LIE-01", "LIE-02", "LIE-03", "ANN-02"):
        assert a.etat(regle) == regles.CONFORME
    # Une seconde fois : il n'y a plus rien à faire.
    assert _baliser_interactifs(a)[1]["balises"] == 0


def test_deux_liens_dans_le_meme_paragraphe(tmp_path):
    a = Atelier(tmp_path, b"BT /F1 12 Tf 50 700 Td (Un) Tj ( et ) Tj (Deux) "
                          b"Tj ET", [lien(49, 696, 66, 712),
                                     lien(86, 696, 118, 712, "http://b.org")])
    _, compte = _baliser_interactifs(a)
    assert compte["sans_texte"] == 0
    assert a.forme() == "(Document (P Link Link))"
    assert [e.texte for e in a.elements()[0].enfants] == ["Un", "Deux"]


def test_lien_inseparable_du_texte(tmp_path):
    """Une seule instruction dessine tout : le texte n'est pas découpé."""
    a = Atelier(tmp_path, ligne(50, 700, "Voir le guide complet en ligne"),
                [lien(87, 696, 163, 712)])
    presents, compte = _baliser_interactifs(a)
    assert "guide" in presents[0].proposition
    assert compte["sans_texte"] == 1
    assert a.forme() == "(Document (P Link))"
    assert a.etat("LIE-01") == regles.CONFORME


def test_formulaire(tmp_path):
    a = Atelier(
        tmp_path, ligne(50, 700, "Nom :") + ligne(50, 600, "Adresse")
        + ligne(80, 500, "Oui, je veux"),
        [champ(50, 495, 65, 510, "accord", Name.Btn),
         champ(100, 695, 300, 712, "n1"), champ(50, 575, 300, 592, "a1")])
    presents, compte = _baliser_interactifs(a)
    assert [i.proposition for i in presents] == [
        "Oui, je veux", "Nom", "Adresse"]
    assert "case à cocher" in presents[0].detail
    assert compte["balises"] == 3
    assert a.etat("FOR-01") == a.etat("FOR-02") == regles.CONFORME
    texte = " ".join(t for t, _ in lecture.lire(
        a.pdf, a.rapport().racine, a.doc.textes()))
    assert texte.index("Nom") < texte.index("[champ : Adresse]") \
        < texte.index("[champ : Oui, je veux]")


def test_page_tournee(tmp_path):
    a = Atelier(tmp_path, ligne(50, 700, "Un lien"),
                [lien(48, 696, 95, 712)], baliser=False)
    a.pdf.pages[0].obj.Rotate = 90
    a.doc._analyse = None
    assert interactifs.lister(a.pdf, a.pages)[0].proposition == "Un lien"


# ---------------------------------------------------------------- tableaux

def _grille(x=(50, 200, 350), y=(600, 570, 540)):
    return b"".join(ligne(a, b, f"L{i}C{j}") for i, b in enumerate(y)
                    for j, a in enumerate(x))


def test_convertir_une_zone_en_tableau(tmp_path):
    long = "Un paragraphe assez long pour traverser toutes les colonnes ici"
    a = Atelier(tmp_path, ligne(50, 700, long) + _grille()
                + ligne(50, 400, long))
    grille, = detection_tableaux.detecter(a.pdf, a.pages)[0]
    assert (grille["lignes"], grille["colonnes"]) == (3, 3)
    a.faire(lambda pdf: detection_tableaux.convertir(
        pdf, a.pages, 0, grille["cellules"], True, True))
    ligne_ = "(TR TH TH TH) (TR TH TD TD) (TR TH TD TD)"
    assert a.forme() == f"(Document P (Table {ligne_}) P)"
    table = a.elements()[1]
    assert [c.texte for c in table.enfants[1].enfants] == [
        "L1C0", "L1C1", "L1C2"]
    for regle in ("TAB-01", "TAB-02", "TAB-03", "TAB-05", "CON-01"):
        assert a.etat(regle) == regles.CONFORME
    # Le tableau n'est plus proposé.
    assert detection_tableaux.detecter(a.pdf, a.pages) == {}


def test_deux_tableaux_separes_par_un_titre(tmp_path):
    a = Atelier(tmp_path, _grille() + ligne(
        50, 480, "Un second tableau, avec un titre qui traverse la page")
        + _grille(y=(420, 390)))
    grilles = detection_tableaux.detecter(a.pdf, a.pages)[0]
    assert [g["lignes"] for g in grilles] == [3, 2]


def test_convertir_refuse_un_lien_deja_balise(tmp_path):
    a = Atelier(tmp_path, _grille(), [lien(48, 595, 80, 612)])
    _baliser_interactifs(a)
    grille = detection_tableaux.detecter(a.pdf, a.pages)[0][0]
    with pytest.raises(BalisageError, match="déjà un lien"):
        detection_tableaux.convertir(a.pdf, a.pages, 0, grille["cellules"])


def test_fusions_et_headers(tmp_path):
    a = Atelier(tmp_path, ligne(50, 600, "Annee") + ligne(200, 600, "Ventes")
                + _grille(y=(570, 540)))
    page = a.pages[0]
    textes = [e for e in page.elements if e.genre == "texte"]
    cellules = [[[textes[0]], [textes[1]]], [[e] for e in textes[2:5]],
                [[e] for e in textes[5:8]]]
    table = a.faire(lambda pdf: detection_tableaux.convertir(
        pdf, a.pages, 0, cellules, True, True).objgen)
    assert a.etat("TAB-05") == regles.NON_CONFORME

    def corriger(pdf):
        t = pdf.get_object(table)
        tableaux.definir_etendue(pdf, tableaux.lire_grille(t)[0][1], 1, 2)
        return tableaux.associer_entetes(pdf, t)
    assert a.faire(corriger, pages_intactes=True) == 4
    assert a.etat("TAB-05") == regles.CONFORME
    t = a.pdf.get_object(table)
    grille = tableaux.lire_grille(t)
    assert not tableaux.decrire_tableau(t)["irregulier"]
    ventes, coin, rangee = grille[0][1], grille[0][0], grille[2][0]
    cles = [str(c) for c in tableaux.lire_attribut(grille[2][2], "/Headers")]
    assert cles == [str(ventes.ID), str(rangee.ID)]
    assert "/ID" not in coin
    noms = pikepdf.NameTree(a.pdf.Root.StructTreeRoot.IDTree)
    assert noms[str(ventes.ID)].objgen == ventes.objgen


# ------------------------------------------------ listes, sommaire, signets

def test_listes(tmp_path):
    a = Atelier(tmp_path, b"".join(
        f"BT /F1 12 Tf 50 {y} Td (\\225) Tj 15 0 Td ({t}) Tj ET ".encode()
        for y, t in ((700, "Pomme"), (660, "Poire"))) + ligne(
            50, 600, "1. Un") + ligne(50, 560, "2. Deux")
        + ligne(50, 500, "Fin du texte"))
    propositions = listes.detecter(a.rapport().racine)
    assert [(p.numerotation, len(p.noeuds)) for p in propositions] == [
        ("Disc", 2), ("Decimal", 2)]
    for p in propositions:
        a.faire(lambda pdf, p=p: listes.creer_liste(
            pdf, [pdf.get_object(n._objgen) for n in p.noeuds],
            p.numerotation, a.pages))
    assert a.forme() == ("(Document (L (LI Lbl LBody) (LI Lbl LBody)) "
                         "(L (LI LBody) (LI LBody)) P)")
    assert a.etat("LIS-01") == regles.CONFORME
    assert a.elements()[0].enfants[1].enfants[1].texte == "Poire"
    assert listes.detecter(a.rapport().racine) == []
    lignes = [t for t, _ in lecture.lire(
        a.pdf, a.rapport().racine, a.doc.textes(), a.pages)]
    assert lignes[1:4] == ["Liste de 2 éléments", "Élément : • Pomme",
                           "Élément : • Poire"]


def test_pas_de_liste_inventee(tmp_path):
    a = Atelier(tmp_path, ligne(50, 700, "3. Trois") + ligne(
        50, 660, "7. Sept") + ligne(50, 600, "2024. Une annee"))
    assert listes.detecter(a.rapport().racine) == []


def test_sommaire(tmp_path):
    a = Atelier(tmp_path, ligne(50, 700, "Introduction ........... 1")
                + ligne(50, 660, "Methode ........... 4"))
    p, = listes.detecter(a.rapport().racine)
    assert p.genre == "sommaire"
    a.faire(lambda pdf: listes.creer_sommaire(
        pdf, [pdf.get_object(n._objgen) for n in p.noeuds]),
        pages_intactes=True)
    assert a.forme() == "(Document (TOC (TOCI P) (TOCI P)))"
    assert a.etat("LIS-02") == regles.CONFORME


def test_signets(tmp_path):
    a = Atelier(tmp_path, TROIS, pages=2)
    a.elements()[1]._obj.S = Name.H2
    for _ in range(2):                    # la seconde fois remplace
        assert a.faire(lambda pdf: signets.creer(
            pdf, a.rapport().racine, a.pages), pages_intactes=True) == 3
    assert signets.compter(a.pdf) == 3
    with a.pdf.open_outline() as plan:
        assert [s.title for s in plan.root] == ["Titre", "Titre"]
        assert plan.root[0].children[0].title == "Premier paragraphe"


# --------------------------------------------- lecture, emplacement, parcours

def test_lecture_signale_les_oublis_et_les_retours(tmp_path):
    a = Atelier(tmp_path, ligne(50, 760, "Bonjour", 24), pages=2)
    a.faire(lambda pdf: arbre.deplacer(pdf, a.objets()[0], False),
            pages_intactes=True)
    page = a.pdf.pages[1]
    page.obj.Contents = a.pdf.make_stream(
        page.obj.Contents.read_bytes() + ligne(50, 100, "Oublie"))
    a.doc._analyse = None
    lignes = [t for t, _ in lecture.lire(
        a.pdf, a.rapport().racine, a.doc.textes(), a.pages)]
    assert lignes[:2] == ["— Page 2 —", "Bonjour"]
    assert lignes[2] == "— Page 1 (retour en arrière) —"
    assert "page 2" in lignes[-1] and "Oublie" in lignes[-1]


def test_emplacement(tmp_path):
    a = Atelier(tmp_path, b"1 0 0 rg " + ligne(50, 760, "Bonjour", 24))
    texte = emplacement.decrire(a.pdf, a.objets()[0], a.pages)
    assert texte.startswith("Page 1, en haut à gauche, ")
    assert "texte de 24 points" in texte and "couleur rouge" in texte


@pytest.mark.parametrize("valeur, nom", [
    (0, "noire"), (1, "blanche"), ((0, 0, 1), "bleue"), ((0, 0, 0, 1), "noire"),
    ((0, .5, 0), "verte"), ("P1", ""), (None, "")])
def test_couleurs(valeur, nom):
    assert emplacement.nommer_couleur(valeur) == nom


def test_parcours(tmp_path):
    a = Atelier(tmp_path, TROIS, [lien(48, 696, 160, 712)], baliser=False)
    def etats():
        return {e.id: e.etat for e in parcours.etapes(
            a.pdf, a.rapport(), a.doc.analyse(), None, True)}
    avant = etats()
    assert avant["balisage"] == avant["liens"] == parcours.A_FAIRE
    a.faire(lambda pdf: (balisage.creer_socle(pdf, "fr-FR"),
                         balisage.baliser_avec_titres(pdf)))
    _baliser_interactifs(a)
    apres = etats()
    assert apres["balisage"] == apres["liens"] == parcours.FAIT
    assert apres["images"] == parcours.SANS_OBJET
    assert apres["lecture"] == parcours.A_VOUS
    assert list(avant) == list(apres)


def test_contenu_partage_entre_pages(trois):
    """Le contenu reste relié même si la page n'était écrite qu'au-dessus."""
    p = trois.objets()[1]
    trois.doc._pdf.Root.StructTreeRoot.K[0].Pg = trois.pdf.pages[0].obj
    del p.Pg
    trois.faire(lambda pdf: arbre.envelopper(
        pdf, trois.objets()[1], 2, "Div"), pages_intactes=True)
    trois.faire(lambda pdf: arbre.fusionner(
        pdf, trois.elements()[1].enfants[0]._obj, 2), pages_intactes=True)
    assert trois.elements()[1].enfants[0].texte.startswith(
        "Premier paragraphe Deuxieme")
    assert contenu.page_heritee(trois.elements()[1].enfants[0]._obj, {
        trois.pdf.pages[0].obj.objgen: 0}) == 0


def test_langue_des_marques_conservee(tmp_path):
    """Word écrit la langue dans chaque marque : la découpe la reporte."""
    a = Atelier(tmp_path, b"BT /F1 12 Tf 50 700 Td (Voir le ) Tj "
                          b"(guide complet) Tj ET",
                [lien(87, 696, 163, 712)])
    flux = a.pdf.pages[0].obj.Contents.read_bytes()
    assert flux.count(b"/MCID 0") == 1
    a.pdf.pages[0].Contents = a.pdf.make_stream(
        flux.replace(b"/MCID 0", b"/Lang (en-US) /MCID 0"))
    a.doc._analyse = None
    _baliser_interactifs(a)
    assert a.forme() == "(Document (P Link))"
    assert a.pdf.pages[0].obj.Contents.read_bytes().count(b"en-US") == 2


def test_annotation_deja_citee_hors_de_son_lien(tmp_path):
    """L'ancienne citation disparaît, et chaque annotation a son numéro."""
    a = Atelier(tmp_path, b"BT /F1 12 Tf 50 700 Td (Voir le ) Tj "
                          b"(guide complet) Tj ET",
                [lien(87, 696, 163, 712), champ(50, 600, 200, 620, "nom")])

    def mal_citer(pdf):
        p = pdf.Root.StructTreeRoot.K[0].K[0]
        for annotation in pdf.pages[0].obj.Annots:
            annotation.StructParent = 7
        arbre.poser(p, contenu.enfants_structure(p) + [Dictionary(
            Type=Name.OBJR, Obj=pdf.pages[0].obj.Annots[0],
            Pg=pdf.pages[0].obj)])
        balisage._arbre_parents(pdf)[7] = p
    a.faire(mal_citer)
    _baliser_interactifs(a)
    assert a.forme() == "(Document (P Link Form))"
    annots = a.pdf.pages[0].obj.Annots
    assert annots[0].StructParent != annots[1].StructParent
