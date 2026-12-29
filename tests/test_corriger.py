"""Vue « À corriger » : la bonne correction, sur place, puis le suivant."""
import time

import pikepdf
import pytest

wx = pytest.importorskip("wx")

from test_corrections import champ, ligne, lien  # noqa: E402
from test_interface import fenetre  # noqa: E402, F401
from test_interface_corrections import (  # noqa: E402, F401
    _document, _laisser_faire, _repondre, ouvrir)

from tagwright.core import regles, remedes  # noqa: E402
from tagwright.core.structure import NoeudStructure, Probleme  # noqa: E402
from tagwright.ui.vues import CORRIGER  # noqa: E402

TITRE = ligne(50, 760, "Titre", 24)
IMAGES = TITRE + b"".join(b"60 %d 40 40 re f " % y + ligne(
    300, y - 60, "Un paragraphe entre deux images") for y in (600, 400, 200))


# --------------------------------------------------------------- remèdes

def test_chaque_regle_a_une_reponse():
    """Un bouton ou un champ, ou bien une règle connue pour ne pas en avoir."""
    sans = {r.id for r in regles.REGLES if remedes.proposer(
        Probleme("", "", "", regle=r.id)).genre == remedes.AUCUN}
    assert sans == {
        # Sans élément précis, ces règles n'ont pas de champ à montrer.
        "IMG-01", "IMG-02", "IMG-03", "TIT-01", "TIT-03", "TIT-04",
        "LIS-01", "LIS-02", "TAB-02", "LIE-03",
        # Se corrigent dans le document d'origine.
        "DOC-06", "DOC-07", "DOC-08", "CON-02", "CON-03", "STR-02",
        "NOT-01"}


def test_niveau_conseille():
    titres = [NoeudStructure(r) for r in ("H2", "H4", "H", "P", "H3", "H3")]
    racine = NoeudStructure("Document", enfants=titres)
    assert [remedes.niveau_conseille(racine, n) for n in titres] \
        == ["H1", "H3", "H4", "P", "H3", "H3"]


def test_refus():
    assert remedes.refus(remedes.ALT, "  ")
    assert "fr-FR" in remedes.refus(remedes.LANGUE, "français")
    assert remedes.refus(remedes.LANGUE, "wo") == ""


# ------------------------------------------------------------------- vue

@pytest.fixture
def vue(ouvrir, monkeypatch):  # noqa: F811
    """Ouvre un document sur la vue ; vue.dits garde les annonces."""
    dits = []
    monkeypatch.setattr("tagwright.ui.corriger_panel.announce", dits.append)
    # Un événement fabriqué n'a pas les indicateurs que donne Windows.
    monkeypatch.setattr("tagwright.ui.corriger_panel.touche_repetee",
                        lambda e: False)

    def _vue(*args, **options):
        f = ouvrir(*args, **options)
        f.metadata_panel.charger(f.doc.lire_metadonnees())
        f.aller(CORRIGER)
        f.corriger_panel.dits = dits
        return f, f.corriger_panel
    return _vue


def _images(flux=IMAGES):
    from tagwright.core import balisage

    def preparer(f):
        f._executer("Figures", lambda pdf: balisage.qualifier_graphiques(
            pdf, {0: "figure", 1: "figure", 2: "figure"}))
    return flux, preparer


def _aller_a(p, regle):
    p._choisir([x.regle for x in p._problemes].index(regle))
    return p._courant


def _regles(p):
    return [x.regle for x in p._problemes]


def _touche(p, code):
    e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    e.SetKeyCode(code)
    p._sur_touche(e)
    _laisser_faire()


def _focus(monkeypatch, controle):
    """Les fenêtres de test ne sont pas affichées : on simule le focus."""
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(
        lambda: controle))


def test_decrire_trois_images_de_suite(vue, monkeypatch):
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    assert _regles(p).count("IMG-01") == 3
    _aller_a(p, "IMG-01")
    assert p.texte.IsShown() and p.b_decoratif.IsShown()
    assert "Texte alternatif" in p.lbl_texte.GetLabel().replace("&", "")
    assert p.apercu._page == 0 and p.apercu._boite
    chemins = [x._noeud._chemin for x in p._problemes
               if x.regle == "IMG-01"]
    total = len(p._problemes)
    _focus(monkeypatch, p.texte)

    # Vide : refusé, et rien ne change.
    _touche(p, wx.WXK_RETURN)
    assert "Écrivez" in p.dits[-1] and len(p._problemes) == total

    for n in range(3):
        assert p._courant.regle == "IMG-01" and p.texte.GetValue() == ""
        p.texte.SetValue(f"Un carré noir, numéro {n}")
        _touche(p, wx.WXK_RETURN)
        assert f"Reste {total - 1 - n} problème" in p.dits[-1]
    assert "Suivant" in p.dits[-2] and "Suivant" not in p.dits[-1]
    assert "IMG-01" not in _regles(p)
    assert [n.alt for n in _document(f).enfants if n.role == "Figure"] == [
        f"Un carré noir, numéro {n}" for n in range(3)]
    assert f.vues.GetSelection() == CORRIGER

    # Annuler revient au problème annulé.
    _focus(monkeypatch, p.liste)
    for chemin in reversed(chemins):
        f._annuler_ou_retablir(True)
        assert p._courant.regle == "IMG-01"
        assert p._courant._noeud._chemin == chemin
    assert _regles(p).count("IMG-01") == 3


def test_ctrl_z_dans_le_champ(vue, monkeypatch):
    """Rien à annuler dans la frappe : c'est la correction qu'on annule."""
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    _aller_a(p, "IMG-01")
    p.texte.ChangeValue("Un carré")
    p.appliquer()
    _focus(monkeypatch, p.texte)
    monkeypatch.setattr(f, "_frappe_a_annuler", lambda *a: False)
    f._annuler_ou_retablir(True)
    assert _regles(p).count("IMG-01") == 3


def test_image_decorative(vue):
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    _aller_a(p, "IMG-01")
    p._rendre_decoratif()
    _laisser_faire()
    assert _regles(p).count("IMG-01") == 2 and p._courant.regle == "IMG-01"
    assert f.vues.GetSelection() == CORRIGER


def test_titre_langue_et_option(vue):
    f, p = vue(TITRE + ligne(50, 700, "Un paragraphe"))
    _aller_a(p, "DOC-04")
    f.metadata_panel.champ_sujet.SetValue("en cours de saisie")
    p.texte.SetValue("Rapport annuel")
    p.appliquer()
    assert "DOC-04" not in _regles(p)
    # La vue Document, écrite à l'enregistrement, dit la même chose.
    assert f.metadata_panel.champ_titre.GetValue() == "Rapport annuel"
    _aller_a(p, "DOC-05")
    assert p._controle() is p.b_outil
    p._ouvrir_outil()
    assert "DOC-05" not in _regles(p)
    assert f.metadata_panel.case_afficher_titre.GetValue()

    assert str(f.doc._pdf.Root.Lang) == "fr-FR"
    del f.doc._pdf.Root.Lang
    f.metadata_panel.champ_langue.SetValue("")
    f._analyser_et_charger()
    _aller_a(p, "DOC-02")
    _laisser_faire()
    p.langue.SetValue("français")
    p.appliquer()
    _laisser_faire()
    assert "DOC-02" in _regles(p) and "fr-FR" in p.dits[-1]
    p.langue.SetValue("fr-FR")
    p.appliquer()
    assert "DOC-02" not in _regles(p)

    # Annuler le titre l'enlève aussi de la vue Document.
    for _ in range(3):
        f._annuler_ou_retablir(True)
    assert f.metadata_panel.champ_titre.GetValue() == ""
    assert f.metadata_panel.champ_sujet.GetValue() == "en cours de saisie"
    assert "DOC-04" in _regles(p)


def test_saut_de_titre(vue):
    f, p = vue(TITRE + ligne(50, 700, "Un paragraphe"))
    _document(f).enfants[0]._obj.S = pikepdf.Name.H4
    f._analyser_et_charger()
    _aller_a(p, "TIT-01")
    assert p.role.GetStringSelection() == "H1"
    # Un choix qui ne corrige rien : on reste sur le problème.
    p.role.SetStringSelection("H3")
    p.appliquer()
    _laisser_faire()
    assert "encore signalé" in p.dits[-1] and p._courant.regle == "TIT-01"
    p.role.SetStringSelection("H1")
    p.appliquer()
    assert "TIT-01" not in _regles(p)


def test_lien_et_champ(vue):
    f, p = vue(
        TITRE + b"BT /F1 12 Tf 50 700 Td (Voir le ) Tj (guide complet) Tj ET "
        + ligne(50, 600, "Nom :"),
        [lien(87, 696, 163, 712), champ(100, 596, 300, 612, "nom")])
    _aller_a(p, "LIE-02")
    assert p.texte.GetValue() == "guide complet"          # proposition
    p.appliquer()
    assert "LIE-02" not in _regles(p) and "LIE-01" in _regles(p)
    _aller_a(p, "FOR-01")
    assert p.texte.GetValue() == "Nom"
    p.texte.SetValue("Votre nom")
    p.appliquer()
    assert "FOR-01" not in _regles(p)
    annots = f.doc._pdf.pages[0].obj.Annots
    assert str(annots[0].Contents) == "guide complet"
    assert str(annots[1].TU) == "Votre nom"


def test_outil_abandonne_puis_utilise(vue, monkeypatch):
    from tagwright.ui.interactifs_dialog import InteractifsDialog
    f, p = vue(TITRE + ligne(50, 700, "guide"), [lien(50, 696, 90, 712)])
    _aller_a(p, "LIE-01")
    _repondre(monkeypatch, InteractifsDialog, wx.ID_CANCEL)
    p._ouvrir_outil()
    _laisser_faire()
    assert p.dits == [] and p._courant.regle == "LIE-01"
    _repondre(monkeypatch, InteractifsDialog, wx.ID_OK)
    p._ouvrir_outil()
    _laisser_faire()
    assert "LIE-01" not in _regles(p) and p.dits[-1].startswith("Fait. ")


def test_valider_un_point(vue):
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    _aller_a(p, "IMG-01")
    assert not p.b_correct.IsShown()              # une erreur ne se valide pas
    p.texte.SetValue("photo.jpg")
    p.appliquer()
    _aller_a(p, "IMG-02")
    assert p.b_correct.IsShown() and p.texte.GetValue() == "photo.jpg"
    p._valider()
    assert "IMG-02" not in _regles(p)


def test_bon_tableau(vue, monkeypatch):
    """Avec deux tableaux, on ouvre celui du problème, sans demander."""
    from tagwright.ui import main_frame
    a, b = (NoeudStructure("Table", _chemin=c) for c in ("0/1", "0/12"))
    th = NoeudStructure("TH", _chemin="0/12/0/1")
    assert remedes.tableau_de(th, [a, b]) is b
    assert remedes.tableau_de(a, [a, b]) is a
    assert remedes.tableau_de(NoeudStructure("P", _chemin="0/3"), [a]) is None
    f, p = vue(TITRE)
    vus = []
    monkeypatch.setattr(main_frame.MainFrame, "_corriger_tableau",
                        lambda self, t: vus.append(t))
    monkeypatch.setattr("tagwright.ui.actions_corriger.tableaux."
                        "trouver_tableaux", lambda r: [a, b])
    p._actions.ouvrir("tableau", Probleme("", "", "", _noeud=th))
    assert vus == [b]


def test_clavier(vue, monkeypatch):
    f, p = vue(TITRE)
    _aller_a(p, "DOC-04")
    recus = []
    monkeypatch.setattr(p, "focus_liste", lambda: recus.append("liste"))
    monkeypatch.setattr(p, "appliquer", lambda: recus.append("appliquer"))
    _focus(monkeypatch, p.liste)
    _touche(p, wx.WXK_RETURN)                    # la liste gère son Entrée
    _touche(p, wx.WXK_ESCAPE)
    assert recus == []
    _focus(monkeypatch, p.b_arbre)
    _touche(p, wx.WXK_RETURN)                    # un bouton aussi
    assert recus == []
    _focus(monkeypatch, p.texte)
    _touche(p, wx.WXK_RETURN)
    _touche(p, wx.WXK_ESCAPE)
    assert recus == ["appliquer", "liste"]


def test_vide_puis_ferme(vue):
    f, p = vue(TITRE)
    p.charger([], f.doc.chemin)
    assert "critères à juger" in p.detail.GetValue()
    assert p._controle() is p.detail
    f._modifie = False
    f._sur_fermer_pdf(None)
    assert "Ctrl+O" in p.resume.GetLabel() and p.liste.GetItemCount() == 0


def test_lettres_distinctes_selon_la_correction(vue):
    from test_interface_corrections import _descendants, _doublons
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    barre = [t for _, t in f.GetMenuBar().GetMenus()]
    for i in range(len(p._problemes)):
        p._choisir(i)
        visibles = [e.GetLabel() for e in _descendants(p) if e.IsShown()
                    and isinstance(e, (wx.StaticText, wx.Button))]
        assert _doublons([*visibles, *barre]) == []


def test_declarer_le_document_balise(vue):
    f, p = vue(TITRE)
    del f.doc._pdf.Root.MarkInfo
    f._analyser_et_charger()
    _aller_a(p, "DOC-01")
    p._ouvrir_outil()
    assert "DOC-01" not in _regles(p)


def test_chaque_ligne_est_courte(vue):
    """Rien de coupé dans la liste : la phrase entière est à droite."""
    f, p = vue(TITRE, baliser=False)
    assert all(len(p.liste.GetItemText(i)) < 45
               for i in range(p.liste.GetItemCount()))


def test_entree_arrive_jusqu_a_la_vue(vue, monkeypatch):
    """L'événement remonte du champ jusqu'à la vue, comme en vrai."""
    f, p = vue(TITRE)
    _aller_a(p, "DOC-04")
    p.texte.SetValue("Rapport")
    _focus(monkeypatch, p.texte)
    e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    e.SetKeyCode(wx.WXK_RETURN)
    assert p.texte.GetEventHandler().ProcessEvent(e)
    assert "DOC-04" not in _regles(p)


def test_la_fiche_attend_que_le_curseur_se_pose(vue, monkeypatch):
    """Tout travail pendant une flèche retarde ce que dit NVDA."""
    f, p = vue(_images()[0])
    _images()[1](f)
    images = [x for x in p._problemes if x.regle == "IMG-01"]
    p._choisir(p._problemes.index(images[0]))
    monkeypatch.setattr(p.liste, "HasFocus", lambda: True)
    p.repos.demander(images[1])
    p.repos.demander(images[2])
    assert p._courant is images[0]           # rien ne bouge en parcourant
    e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    e.SetKeyCode(wx.WXK_TAB)
    p.repos._sur_touche(e)
    assert p._courant is images[2]           # Tab va s'en servir
    p.repos.demander(images[1])
    boucle = wx.GUIEventLoop()               # les minuteurs en ont besoin
    with wx.EventLoopActivator(boucle):
        fin = time.monotonic() + 5
        while p._courant is not images[1] and time.monotonic() < fin:
            boucle.YieldFor(wx.EVT_CATEGORY_ALL)
            time.sleep(0.01)
    assert p._courant is images[1]           # le curseur s'est posé


def test_la_fenetre_n_est_pas_recomposee(vue):
    """Sinon chaque flèche fait redessiner toute la vue, et retarde NVDA."""
    f, p = vue(_images()[0])
    element = p                      # la liste, seule, évite le clignotement
    while element is not None:
        assert not element.IsDoubleBuffered()
        element = element.GetParent()


def test_proposition_de_gemini(vue, monkeypatch):
    """Elle remplit le champ ; rien n'est écrit dans le PDF sans l'auditeur."""
    from tagwright.core import gemini
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    _aller_a(p, "IMG-01")
    assert p.b_gemini.IsShown()
    envois = []
    monkeypatch.setattr(gemini, "cle", lambda: "x")
    monkeypatch.setattr(gemini, "decrire", lambda *a: envois.append(a)
                        or "Une carte du parc")
    noeud = p._courant._noeud
    p.proposer()
    assert p.texte.GetValue() == "Une carte du parc"
    assert not noeud.alt
    assert envois[0][0].startswith(b"\x89PNG")
    p.appliquer()
    assert "Une carte du parc" in str(f.doc._pdf.get_object(noeud._objgen).Alt)


def test_gemini_demande_l_accord(vue, monkeypatch):
    from tagwright.core import gemini
    from tagwright.ui import main_frame
    flux, preparer = _images()
    f, p = vue(flux)
    preparer(f)
    _aller_a(p, "IMG-01")
    monkeypatch.setattr(gemini, "cle", lambda: "x")
    monkeypatch.setattr(gemini, "decrire",
                        lambda *a: pytest.fail("envoyé sans accord"))
    monkeypatch.setattr(main_frame.wx, "MessageBox", lambda *a, **k: wx.NO)
    p.proposer()
    assert p.texte.GetValue() == ""
