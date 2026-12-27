"""Menus Structure et Outils, dialogues de correction, lecture et aperçu."""
import threading
import time
from collections import Counter

import pikepdf
import pytest

wx = pytest.importorskip("wx")

from test_corrections import Atelier, champ, ligne, lien  # noqa: E402
from test_interface import fenetre  # noqa: E402, F401

from tagwright.core import arbre  # noqa: E402

TEXTE = (ligne(50, 760, "Titre", 24) + ligne(50, 700, "Premier paragraphe")
         + ligne(50, 640, "Deuxieme paragraphe") + ligne(50, 580, "Troisieme"))


@pytest.fixture
def ouvrir(fenetre, tmp_path):  # noqa: F811
    def _ouvrir(flux=TEXTE, annotations=(), baliser=True):
        a = Atelier(tmp_path, flux, annotations, baliser)
        chemin = tmp_path / "ouvert.pdf"
        a.pdf.save(chemin)
        a.doc.fermer()
        fenetre.doc.ouvrir(str(chemin))
        fenetre._analyser_et_charger()
        return fenetre
    return _ouvrir


def _forme(noeud):
    enfants = "".join(f" {_forme(e)}" for e in noeud.enfants)
    return f"({noeud.role}{enfants})" if enfants else noeud.role


def _document(f):
    return f._rapport.racine.enfants[0]


def _choisir(f, rang):
    f._aller_au_noeud(_document(f).enfants[rang])
    _laisser_faire()


def _laisser_faire():
    """La sélection dans l'arbre est différée d'un tour de boucle."""
    wx.GetApp().ProcessPendingEvents()


def _repondre(monkeypatch, classe, reponse, avant=lambda dlg: None):
    """Le dialogue s'ouvre, `avant` y agit, puis il se ferme."""
    def montrer(self):
        avant(self)
        return reponse
    monkeypatch.setattr(classe, "ShowModal", montrer)


# ------------------------------------------------------------ lettres d'accès

def _lettre(libelle):
    libelle = libelle.split("\t")[0].replace("&&", "")
    i = libelle.find("&")
    return libelle[i + 1].lower() if i >= 0 else None


def _doublons(libelles):
    c = Counter(filter(None, map(_lettre, libelles)))
    return [x for x, n in c.items() if n > 1]


def test_lettres_distinctes_dans_les_menus(fenetre):  # noqa: F811
    barre = fenetre.GetMenuBar()
    assert _doublons(t for _, t in barre.GetMenus()) == []
    for menu, titre in barre.GetMenus():
        assert _doublons(e.GetItemLabel() for e in menu.GetMenuItems()) \
            == [], titre


def _descendants(fenetre_wx):
    for e in fenetre_wx.GetChildren():
        yield e
        yield from _descendants(e)


def _verifier_lettres(fenetre_wx, autres=()):
    libelles = [e.GetLabel() for e in _descendants(fenetre_wx)
                if isinstance(e, (wx.StaticText, wx.Button, wx.CheckBox))]
    assert _doublons([*libelles, *autres]) == [], fenetre_wx


def test_lettres_distinctes_dans_les_onglets(fenetre):  # noqa: F811
    barre = [t for _, t in fenetre.GetMenuBar().GetMenus()]
    for i in range(fenetre.notebook.GetPageCount()):
        _verifier_lettres(fenetre.notebook.GetPage(i), barre)


# ------------------------------------------------------------------- arbre

def test_deplacer_garde_la_selection(ouvrir):
    f = ouvrir()
    _choisir(f, 1)
    f.corrections.deplacer(False)
    _laisser_faire()
    assert [n.texte.split()[0] for n in _document(f).enfants] == [
        "Titre", "Deuxieme", "Premier", "Troisieme"]
    assert f.tree_panel.noeud_choisi().texte.startswith("Premier")
    f._annuler_ou_retablir(True)
    assert _document(f).enfants[1].texte.startswith("Premier")


def test_deplacer_impossible_explique(ouvrir):
    f = ouvrir()
    _choisir(f, 0)
    f.corrections.deplacer(True)
    assert f.messages and f._modifie is False
    _laisser_faire()
    assert f.tree_panel.noeud_choisi().texte == "Titre"


def test_sans_element_choisi(ouvrir):
    f = ouvrir()
    f.tree_panel.tree.UnselectAll()
    f.corrections.fusionner()
    assert "Choisissez" in f.messages[-1]


def test_envelopper_fusionner_scinder(ouvrir, monkeypatch):
    from tagwright.ui.groupe_dialog import GroupeDialog
    f = ouvrir()

    def deux(dlg):
        _verifier_lettres(dlg)
        dlg.nombre.SetValue(2)
        dlg._remplir()
        assert dlg.concernes.GetCount() == 2
    _repondre(monkeypatch, GroupeDialog, wx.ID_OK, deux)
    _choisir(f, 1)
    f.corrections.fusionner()
    assert _forme(_document(f)) == "(Document H1 P P)"
    _choisir(f, 1)
    f.corrections.envelopper()
    role = arbre.ROLES_ENVELOPPE[0]
    assert _forme(_document(f)) == f"(Document H1 ({role} P P))"
    _choisir(f, 1)
    f.corrections.retirer_niveau()
    assert _forme(_document(f)) == "(Document H1 P P)"
    _repondre(monkeypatch, wx.SingleChoiceDialog, wx.ID_OK)
    _choisir(f, 1)
    f.corrections.scinder()
    assert _forme(_document(f)) == "(Document H1 P P P)"
    assert arbre.incoherences(f.doc._pdf) == []


# ----------------------------------------------- listes, liens, tableaux

def test_listes_acceptees_ou_ignorees(ouvrir, monkeypatch):
    from tagwright.ui.propositions_dialog import PropositionsDialog
    f = ouvrir(b"".join(ligne(50, 700 - 30 * i, f"{i + 1}. Element")
                        for i in range(3)))

    def espace(dlg):
        _verifier_lettres(dlg)
        touche = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        touche.SetKeyCode(wx.WXK_SPACE)
        dlg._sur_touche(touche)
        assert dlg.liste.GetItemText(0) == "Ignorer"
    _repondre(monkeypatch, PropositionsDialog, wx.ID_OK, espace)
    f.corrections.detecter_listes()
    assert "L" not in _forme(_document(f))
    _repondre(monkeypatch, PropositionsDialog, wx.ID_OK)
    f.corrections.detecter_listes()
    assert _forme(_document(f)).count("LI") == 3


def test_liens_et_champs(ouvrir, monkeypatch):
    from tagwright.ui.interactifs_dialog import InteractifsDialog
    f = ouvrir(b"BT /F1 12 Tf 50 700 Td (Voir le ) Tj (guide complet) Tj ET "
               + ligne(50, 600, "Nom :"),
               [lien(87, 696, 163, 712), champ(100, 596, 300, 612, "nom")])

    def relire(dlg):
        _verifier_lettres(dlg)
        assert dlg.liste.GetItemCount() == 2
        dlg.champ.SetValue("Guide complet, site Exemple")
        dlg.liste.Select(1)
        assert dlg._textes[0] == "Guide complet, site Exemple"
    _repondre(monkeypatch, InteractifsDialog, wx.ID_OK, relire)
    f.corrections.liens()
    assert "2 élément(s) balisé(s)" in f.messages[-1]
    forme = _forme(_document(f))
    assert "Link" in forme and "Form" in forme
    textes = {str(a.get("/Contents") or a.get("/TU"))
              for a in f.doc._pdf.pages[0].obj.Annots}
    assert "Guide complet, site Exemple" in textes


def test_creer_un_tableau_puis_fusionner_une_cellule(ouvrir, monkeypatch):
    from tagwright.ui.detection_tableaux_dialog import DetectionTableauxDialog
    from tagwright.ui.tableau_dialog import TableauDialog
    f = ouvrir(b"".join(
        ligne(x, y, f"c{x}{y}") for y in (600, 570, 540)
        for x in (50, 200, 350)))
    _repondre(monkeypatch, DetectionTableauxDialog, wx.ID_APPLY,
              _verifier_lettres)
    f.corrections.detecter_tableaux()
    assert _forme(_document(f)).count("TH") == 3
    with TableauDialog(
            f, f.doc._pdf, _document(f).enfants[0], f.doc.textes()) as dlg:
        _verifier_lettres(dlg)
        dlg._on_headers(None)
    donnee = _document(f).enfants[0].enfants[1].enfants[0]
    assert "/Headers" in str(donnee._obj.A)


def test_signets(ouvrir):
    from tagwright.core import signets
    f = ouvrir()
    f.corrections.signets()
    assert signets.compter(f.doc._pdf) == 1


# ------------------------------------------------------- lecture, aperçu

def test_ordre_de_lecture_mene_a_l_element(ouvrir):
    f = ouvrir()
    f._sur_focus_lecture(None)
    texte = f.lecture_panel.texte
    assert "Deuxieme paragraphe" in texte.GetValue()
    rang = texte.GetValue().split("\n").index("Deuxieme paragraphe")
    texte.SetInsertionPoint(texte.XYToPosition(3, rang))
    f.lecture_panel.aller()
    _laisser_faire()
    assert f.notebook.GetSelection() == 1
    assert f.tree_panel.noeud_choisi().texte == "Deuxieme paragraphe"
    # Un changement se voit sans rien relancer.
    f.corrections.deplacer(False)
    f._sur_focus_lecture(None)
    lignes = texte.GetValue().split("\n")
    assert lignes.index("Troisieme") < lignes.index("Deuxieme paragraphe")


def test_emplacement_en_toutes_lettres(ouvrir):
    f = ouvrir()
    _choisir(f, 1)
    assert "age 1" in f.props_panel.val_ou.GetValue()


def test_apercu(ouvrir):
    f = ouvrir()
    f._montrer_apercu(True)
    _choisir(f, 1)
    assert f.apercu._page == 0 and f.apercu._boite
    _, echelle, image = f.apercu._bitmap(400, 400)
    assert image.IsOk() and max(image.Width, image.Height) <= 401
    assert not f.apercu.AcceptsFocus()
    f._montrer_apercu(False)
    assert not f.droite.IsSplit()


def test_parcours_guide(ouvrir, monkeypatch):
    from tagwright.ui.parcours_dialog import ParcoursDialog
    f = ouvrir()
    vues = []

    def signets_puis_fermer(dlg):
        _verifier_lettres(dlg)
        etats = {e.id: e.etat for e in dlg._etapes}
        vues.append(etats["signets"])
        rang = [e.id for e in dlg._etapes].index("signets")
        dlg.liste.Select(rang)
    monkeypatch.setattr(
        ParcoursDialog, "ShowModal",
        lambda dlg: signets_puis_fermer(dlg) or (
            wx.ID_OK if len(vues) == 1 else wx.ID_CANCEL))
    f.corrections.parcours()
    assert len(vues) == 2 and vues[1] == "Fait"


# --------------------------------------------------- veraPDF en arrière-plan

def _attendre(condition):
    fin = time.monotonic() + 10
    while not condition() and time.monotonic() < fin:
        wx.GetApp().ProcessPendingEvents()
        time.sleep(0.01)
    assert condition()


def test_validation_en_arriere_plan_puis_annulee(ouvrir, monkeypatch):
    from tagwright.core import verapdf
    f = ouvrir()
    p = f.verapdf_panel
    libre = threading.Event()

    def valider(chemin, annulation=None, **_):
        while not libre.is_set():
            if annulation.wait(0.01):
                raise verapdf.ValidationAnnulee
        return verapdf.RapportVeraPDF(
            conforme=True, empreinte=verapdf.empreinte_fichier(chemin))
    monkeypatch.setattr(verapdf, "valider", valider)

    p._on_valider(None)
    assert "Annuler" in p.btn_valider.GetLabel()
    fil = p._fil
    p._on_valider(None)
    fil.join(5)
    assert not fil.is_alive()
    wx.GetApp().ProcessPendingEvents()
    assert p.synthese.GetLabel() == "Validation annulée."
    assert p._dernier_rapport is None

    libre.set()
    p._on_valider(None)
    _attendre(lambda: p._dernier_rapport is not None)
    assert p.verdict.GetLabel() == "CONFORME PDF/UA"


def test_document_modifie_pendant_la_validation(ouvrir, monkeypatch):
    """Le verdict porte sur le fichier enregistré : il arrive périmé."""
    from tagwright.core import verapdf
    f = ouvrir()
    p = f.verapdf_panel
    monkeypatch.setattr(verapdf, "valider", lambda c, **_:
                        verapdf.RapportVeraPDF(
                            conforme=True,
                            empreinte=verapdf.empreinte_fichier(c)))
    p._on_valider(None)
    f._marquer_modifie()
    _attendre(lambda: p._dernier_rapport is not None)
    assert p.verdict.GetLabel() == "VERDICT PÉRIMÉ"


def test_branches_ouvertes_conservees(ouvrir):
    f = ouvrir()
    arbre_wx = f.tree_panel.tree
    document = arbre_wx.GetFirstChild(arbre_wx.GetRootItem())[0]
    arbre_wx.Expand(document)
    f._analyser_et_charger()
    document = arbre_wx.GetFirstChild(arbre_wx.GetRootItem())[0]
    assert arbre_wx.IsExpanded(document)


def test_lettres_distinctes_dans_les_autres_boites(ouvrir):
    from tagwright.ui.parcours_dialog import ParcoursDialog
    f = ouvrir()
    from tagwright.core import parcours
    with ParcoursDialog(f, parcours.etapes(
            f.doc._pdf, f._rapport, f.doc.analyse())) as dlg:
        _verifier_lettres(dlg)


# ------------------------------------------------------------- contrastes

def test_contrastes(ouvrir, monkeypatch):
    from tagwright.ui.contrastes_dialog import ContrastesDialog
    f = ouvrir(TEXTE + b"0.7 g " + ligne(50, 500, "Texte trop clair"))
    dits = []
    monkeypatch.setattr("tagwright.ui.contrastes_dialog.announce",
                        dits.append)

    def agir(dlg):
        assert dlg.liste.GetItemCount() == 3
        assert dlg.liste.GetItemText(0) == "Insuffisant"
        assert dlg.texte.GetValue() in ("#B2B2B2", "#B3B3B3")
        assert "Texte trop clair" in dlg.exemples.GetValue()
        assert "INSUFFISANT" in dlg.resultat.GetValue()
        dlg._sur_proposer(None)
        assert "Texte courant : suffisant" in dlg.resultat.GetValue()
        assert dits and "pour 1" in dits[0]
        dlg.fond.SetValue("bleu")
        assert "hexadécimaux" in dlg.resultat.GetValue()
        assert not dlg.proposer.IsEnabled()
        dlg.choisie = dlg._paires[0].pire
    _repondre(monkeypatch, ContrastesDialog, wx.ID_OK, agir)
    f.corrections.contrastes()
    _laisser_faire()
    assert f.props_panel._noeud.texte == "Texte trop clair"


def test_contrastes_sans_document(fenetre, monkeypatch):  # noqa: F811
    from tagwright.ui.contrastes_dialog import ContrastesDialog
    vus = []
    _repondre(monkeypatch, ContrastesDialog, wx.ID_CANCEL, lambda dlg:
              vus.append((dlg.liste, dlg.resultat.GetValue())))
    fenetre.corrections.contrastes()
    assert vus[0][0] is None and "21,00 pour 1" in vus[0][1]


def test_parcours_etape_titres(ouvrir):
    """Avec une erreur de titre, l'étape va au titre fautif."""
    f = ouvrir()
    titre = _document(f).enfants[0]
    titre._obj.S = pikepdf.Name.H4
    f._analyser_et_charger()
    assert any(p.regle.startswith("TIT") for p in f._rapport.problemes)
    f.corrections._etape_titres()
    _laisser_faire()
    assert f.props_panel._noeud.role == "H4"
