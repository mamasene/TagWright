"""Contrôles de l'interface, sans l'afficher. Ignorés si wxPython est absent."""
from collections import Counter

import pikepdf
import pytest

wx = pytest.importorskip("wx")


@pytest.fixture
def fenetre(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "config"))
    (tmp_path / "config").mkdir()
    from tagwright.ui import main_frame
    app = wx.App(False)
    f = main_frame.MainFrame()
    messages = []
    monkeypatch.setattr(main_frame.wx, "MessageBox",
                        lambda texte, *a, **k: messages.append(texte) or wx.YES)
    f.messages = messages
    yield f
    f.Destroy()
    app.Destroy()


def _ouvrir(fenetre, chemin, contenu=b"BT ET"):
    with pikepdf.new() as pdf:
        pdf.add_blank_page(page_size=(595, 842))
        pdf.pages[0].Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(
            F1=pikepdf.Dictionary(
                Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                BaseFont=pikepdf.Name.Helvetica)))
        pdf.pages[0].Contents = pdf.make_stream(contenu)
        pdf.save(chemin)
    fenetre.doc.ouvrir(str(chemin))
    fenetre._analyser_et_charger()


def test_raccourcis_distincts(fenetre):
    raccourcis = Counter()
    for menu, _ in fenetre.GetMenuBar().GetMenus():
        for element in menu.GetMenuItems():
            if element.GetAccel():
                raccourcis[element.GetAccel().ToString()] += 1
    assert [r for r, n in raccourcis.items() if n > 1] == []


TEXTE = (b"BT /F1 20 Tf 72 700 Td (Un titre) Tj ET "
         b"BT /F1 10 Tf 72 660 Td (Un paragraphe de texte assez long.) Tj ET "
         b"72 500 100 100 re f 72 640 300 1 re f")


def _texte_visible(doc):
    from tagwright.core import contenu
    return [c for page in contenu.lire_affichages(contenu.octets(doc._pdf))
            for a in page for c in a.caracteres]


def _roles(racine):
    return [racine.role] + [r for e in racine.enfants for r in _roles(e)]


def test_baliser_decider_annuler(fenetre, tmp_path, monkeypatch):
    from tagwright.ui import graphiques_dialog
    monkeypatch.setattr(graphiques_dialog.GraphiquesDialog, "ShowModal",
                        lambda self: wx.ID_OK)
    _ouvrir(fenetre, tmp_path / "a.pdf", TEXTE)
    fenetre.metadata_panel.champ_langue.SetValue("fr-FR")
    avant = _texte_visible(fenetre.doc)

    fenetre._sur_creer_balisage(None)
    assert _roles(fenetre._rapport.racine) == [
        "Document", "Document", "H1", "P", "Figure"]
    h1 = fenetre._rapport.racine.enfants[0].enfants[0]
    assert h1.texte == "Un titre"
    assert _texte_visible(fenetre.doc) == avant
    assert fenetre._modifie is True

    # Décrire la figure, puis tout annuler et tout rétablir.
    figure = fenetre._rapport.racine.enfants[0].enfants[2]
    fenetre.props_panel.afficher(figure)
    fenetre.props_panel.champ_alt.SetValue("Un carré noir")
    fenetre.props_panel._on_appliquer(None)
    for _ in range(3):
        fenetre._annuler_ou_retablir(True)
    assert "/StructTreeRoot" not in fenetre.doc._pdf.Root
    assert fenetre.doc.libelle_annuler is None
    for _ in range(3):
        fenetre._annuler_ou_retablir(False)
    figure = fenetre._rapport.racine.enfants[0].enfants[2]
    assert figure.alt == "Un carré noir"

    fenetre._rendre_decoratif(figure)
    assert "Figure" not in _roles(fenetre._rapport.racine)


def test_ecart_annule_et_explique(fenetre, tmp_path):
    _ouvrir(fenetre, tmp_path / "a.pdf", TEXTE)

    def abimer(pdf):
        pdf.pages[0].Contents = pdf.make_stream(b"")

    reussi, _ = fenetre._executer("Essai", abimer)
    assert reussi is False
    assert "n'a pas été modifié" in fenetre.messages[-1]
    assert fenetre._modifie is False
    assert fenetre.doc._pdf.pages[0].Contents.read_bytes() == TEXTE


def test_verdict_perime_puis_oublie(fenetre, tmp_path):
    from tagwright.core.verapdf import RapportVeraPDF
    panneau = fenetre.verapdf_panel
    _ouvrir(fenetre, tmp_path / "a.pdf")
    panneau._afficher_rapport(RapportVeraPDF(conforme=True), "a.pdf")
    assert panneau.verdict.GetLabel() == "CONFORME PDF/UA"
    fenetre._marquer_modifie()
    assert panneau.verdict.GetLabel() == "VERDICT PÉRIMÉ"
    panneau.reinitialiser()
    assert panneau._dernier_rapport is None
    assert panneau.verdict.GetLabel() == ""


def test_texte_alternatif_reserve_aux_images(fenetre, tmp_path):
    from tagwright.core import balisage
    _ouvrir(fenetre, tmp_path / "a.pdf", TEXTE)
    balisage.creer_socle(fenetre.doc._pdf, "fr-FR")
    balisage.baliser_avec_titres(fenetre.doc._pdf)
    balisage.qualifier_graphiques(
        fenetre.doc._pdf, {0: "figure", 1: "artefact"})
    fenetre.doc._textes = None
    fenetre._analyser_et_charger()
    panneau = fenetre.props_panel
    visible = {}
    for noeud in fenetre._rapport.racine.enfants[0].enfants:
        panneau.afficher(noeud)
        visible[noeud.role] = panneau.champ_alt.IsShown()
        assert panneau.focus_alt() is visible[noeud.role]
    assert visible == {"H1": False, "P": False, "Figure": True}

    # Le champ suit le rôle choisi ; quitter Figure retire la description.
    figure = noeud
    panneau.champ_alt.SetValue("Un carré")
    panneau._on_appliquer(None)
    assert figure.alt == "Un carré"
    panneau.choix_role.SetStringSelection("P")
    panneau._montrer_alt()
    assert panneau.champ_alt.IsShown() is False
    panneau._on_appliquer(None)
    assert (figure.role, figure.alt) == ("P", None)


def test_role_personnalise_relie_a_figure():
    from tagwright.core import edition
    from tagwright.core.structure import NoeudStructure
    with pikepdf.new() as pdf:
        pdf.Root.StructTreeRoot = pikepdf.Dictionary(
            RoleMap=pikepdf.Dictionary(Illustration=pikepdf.Name.Figure))
        assert edition.est_image(NoeudStructure("Illustration", _pdf=pdf))
        assert not edition.est_image(NoeudStructure("Titre", _pdf=pdf))


def test_espace_change_et_annonce_la_decision(fenetre, monkeypatch):
    from tagwright.core.balisage import Graphique
    from tagwright.ui import graphiques_dialog
    dits = []
    monkeypatch.setattr(graphiques_dialog, "announce", dits.append)
    with graphiques_dialog.GraphiquesDialog(
            fenetre, [Graphique(0, "image", [], None, "Image")]) as dlg:
        touche = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        touche.SetKeyCode(wx.WXK_SPACE)
        dlg._sur_touche(touche)
        dlg._sur_touche(touche)
        dlg._sur_touche(touche)
        assert dits == ["Décoratif", "Figure à décrire", "Décoratif"]
        assert dlg.liste.GetItemText(0) == "Décoratif"
        assert dlg.decisions() == {0: "artefact"}


def test_notification_envoyee_au_lecteur_d_ecran(fenetre):
    import sys
    from tagwright.ui.notification import notifier
    attendu = sys.platform == "win32"
    assert notifier(fenetre.GetHandle(), "Décoratif, 100 %") is attendu
