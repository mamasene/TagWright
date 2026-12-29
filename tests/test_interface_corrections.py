"""Menus Structure et Corriger, dialogues de correction, lecture et aperçu."""
import threading
import time
from collections import Counter

import pikepdf
import pytest

wx = pytest.importorskip("wx")

from test_corrections import Atelier, champ, ligne, lien  # noqa: E402
from test_interface import fenetre  # noqa: E402, F401

from tagwright.core import arbre  # noqa: E402
from tagwright.ui.vues import LECTURE, STRUCTURE  # noqa: E402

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


def test_lettres_distinctes_dans_les_vues(fenetre):  # noqa: F811
    barre = [t for _, t in fenetre.GetMenuBar().GetMenus()]
    for i in range(fenetre.vues.GetPageCount()):
        _verifier_lettres(fenetre.vues.GetPage(i), barre)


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
    assert "2 éléments balisés" in f.messages[-1]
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
    f.aller(LECTURE)
    texte = f.lecture_panel.texte
    assert "Deuxieme paragraphe" in texte.GetValue()
    rang = texte.GetValue().split("\n").index("Deuxieme paragraphe")
    texte.SetInsertionPoint(texte.XYToPosition(3, rang))
    f.lecture_panel.aller()
    _laisser_faire()
    assert f.vues.GetSelection() == STRUCTURE
    assert f.tree_panel.noeud_choisi().texte == "Deuxieme paragraphe"
    # Un changement se voit sans rien relancer.
    f.corrections.deplacer(False)
    f.aller(LECTURE)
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
    cle = (0, (400, 400))
    f.apercu._demander(cle)              # dessinée dans un autre fil
    fin = time.monotonic() + 10
    while cle not in f.apercu._images and time.monotonic() < fin:
        wx.Yield()
        time.sleep(0.01)
    _, image = f.apercu._images[cle]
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
    monkeypatch.setattr(verapdf, "trouver_verapdf", lambda *_: "verapdf")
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
    monkeypatch.setattr(verapdf, "trouver_verapdf", lambda *_: "verapdf")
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
        p = dlg.panneau
        assert p.liste.GetItemCount() == 3
        assert p.liste.GetItemText(0) == "Insuffisant"
        assert p.texte.GetValue() in ("#B2B2B2", "#B3B3B3")
        assert "Texte trop clair" in p.exemples.GetValue()
        assert "INSUFFISANT" in p.resultat.GetValue()
        p._sur_proposer(None)
        assert "Texte courant : suffisant" in p.resultat.GetValue()
        assert dits and "pour 1" in dits[0]
        p.fond.SetValue("bleu")
        assert "hexadécimaux" in p.resultat.GetValue()
        assert not p.proposer.IsEnabled()
        dlg.choisie = p.choisie()
    _repondre(monkeypatch, ContrastesDialog, wx.ID_OK, agir)
    f.corrections.contrastes()
    _laisser_faire()
    assert f.props_panel._noeud.texte == "Texte trop clair"


def test_contrastes_sans_document(fenetre, monkeypatch):  # noqa: F811
    from tagwright.ui.contrastes_dialog import ContrastesDialog
    vus = []
    _repondre(monkeypatch, ContrastesDialog, wx.ID_CANCEL, lambda dlg:
              vus.append((dlg.panneau.liste.IsShown(),
                          dlg.panneau.resultat.GetValue())))
    fenetre.corrections.contrastes()
    assert vus[0][0] is False and "21,00 pour 1" in vus[0][1]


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


# ---------------------------------------------------------- vues et accueil

def _zone(f, controle, sens=1):
    """La fonction de focus que F6 choisit depuis ce contrôle."""
    zones = f.vues._zones()
    appels = []
    f.vues._zones = lambda: [(c, lambda i=i: appels.append(i))
                             for i, (c, _) in enumerate(zones)]
    f.vues.zone_suivante(sens, controle)
    del f.vues._zones
    return appels[0]


def test_vues_et_comptes(ouvrir):
    from tagwright.ui.vues import CORRIGER, DOCUMENT, JUGER
    f = ouvrir()
    onglets = f.vues.livre
    nb, a_juger = len(f._rapport.problemes), f.audit_panel.a_juger
    assert onglets.GetPageText(CORRIGER) == f"À corriger, {nb}"
    assert onglets.GetPageText(JUGER) == f"À juger, {a_juger}"
    onglets.SetSelection(LECTURE)
    assert f.vues.GetSelection() == LECTURE and f._lecture_a_jour
    f.aller(CORRIGER)
    assert onglets.GetSelection() == CORRIGER
    # Vider la liste des problèmes change le compte et l'action conseillée.
    f.aller(DOCUMENT)
    assert str(nb) in f.document_panel.b_agir.GetLabel()
    f._rapport.problemes.clear()
    f._maj_vues()
    assert onglets.GetPageText(CORRIGER) == "À corriger"
    assert f.document_panel.b_agir.GetLabel() == f"Juger {a_juger} critères"
    f.document_panel._action()
    assert f.vues.GetSelection() == JUGER


def test_action_conseillee_sans_balisage(ouvrir):
    f = ouvrir(baliser=False)
    assert "balisage" in f.document_panel.b_agir.GetLabel()
    assert "non balisé" in f.document_panel.etat.GetValue()


def test_etat_enregistre(ouvrir):
    f = ouvrir()
    assert f.vues.etat.GetLabel() == "Enregistré"
    _choisir(f, 1)
    f.corrections.deplacer(False)
    assert "non enregistrées" in f.vues.etat.GetLabel()
    assert "non enregistrées" in f.document_panel.etat.GetValue()


def test_f6_fait_le_tour(ouvrir):
    f = ouvrir()
    f.vues.SetSelection(STRUCTURE)
    v = f.vues
    assert _zone(f, v.livre) == 1
    assert _zone(f, f.tree_panel.tree) == 2
    assert _zone(f, f.props_panel.champ_alt) == 0
    assert _zone(f, v.livre, -1) == 2
    assert _zone(f, f.props_panel.champ_alt, -1) == 1


def _touche(code, ctrl=False, maj=False):
    e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    e.SetKeyCode(code)
    e.SetControlDown(ctrl)
    e.SetShiftDown(maj)
    return e


def test_clavier_des_onglets(ouvrir, monkeypatch):
    f = ouvrir()
    v, n = f.vues, f.vues.GetPageCount()
    vus = []
    # De n'importe quelle vue, dans les deux sens, et en boucle.
    for sens, maj in ((1, False), (-1, True)):
        for _ in range(n):
            attendu = (v.GetSelection() + sens) % n
            depart = v._zones()[1][0]
            depart.GetEventHandler().ProcessEvent(
                _touche(wx.WXK_TAB, True, maj))
            assert v.GetSelection() == attendu
            vus.append(attendu)
    assert set(vus) == set(range(n))
    # Tab seul n'est pas pris ; Entrée n'agit que sur un onglet.
    entrees = []
    monkeypatch.setattr(v, "entrer", lambda: entrees.append(1))
    ici = v.GetSelection()
    v.ProcessEvent(_touche(wx.WXK_TAB))
    monkeypatch.setattr(wx.Window, "FindFocus",
                        staticmethod(lambda: f.document_panel.b_agir))
    v.ProcessEvent(_touche(wx.WXK_RETURN))
    assert v.GetSelection() == ici and not entrees
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: v.livre))
    v.ProcessEvent(_touche(wx.WXK_RETURN))
    assert entrees == [1]


def test_avant_de_livrer(ouvrir):
    from tagwright.ui.vues import CORRIGER, LIVRER
    f = ouvrir()
    f.aller(LIVRER)
    p = f.livrer_panel
    nb = len(f._rapport.problemes)
    assert p.liste.GetItemText(0, 1) == f"{nb} à corriger"
    assert p.liste.GetItemText(2, 1) == "enregistré"
    f._marquer_modifie()
    f._maj_vues()
    assert "non enregistrées" in p.liste.GetItemText(2, 1)
    p.focus_liste()
    e = wx.ListEvent(wx.wxEVT_LIST_ITEM_ACTIVATED, p.liste.GetId())
    e.SetIndex(0)
    p.liste.ProcessEvent(e)
    assert f.vues.GetSelection() == CORRIGER


def test_accueil_et_documents_recents(ouvrir, tmp_path, monkeypatch):
    from tagwright.ui import accueil_panel
    f = ouvrir()
    chemin = f.doc.chemin
    accueil = f.accueil
    f._sur_fermer_pdf(None)
    assert accueil.IsShown() and not f.vues.livre.IsShown()
    assert not accueil.liste.IsShown()
    f.ouvrir_chemin(chemin)
    _laisser_faire()
    assert not accueil.IsShown() and f.vues.livre.IsShown()
    f.ouvrir_chemin(chemin)                      # une seule fois dans la liste
    f._sur_fermer_pdf(None)
    assert accueil.liste.GetItemCount() == 1
    assert accueil.liste.GetItemText(0) == "ouvert.pdf"
    f._maj_recents()
    assert [i.GetItemLabelText() for i in f._menu_recents.GetMenuItems()] \
        == ["1 ouvert.pdf"]
    # Un fichier disparu quitte la liste ; on peut aussi tout effacer.
    accueil_panel.retenir(str(tmp_path / "absent.pdf"))
    assert [c for c in accueil_panel.recents() if "absent" in c] == []
    accueil._sur_oublier(None)
    assert accueil_panel.recents() == [] and not accueil.liste.IsShown()


def test_vue_sans_document(fenetre, monkeypatch):  # noqa: F811
    dits = []
    monkeypatch.setattr("tagwright.ui.main_frame.announce", dits.append)
    fenetre.aller(STRUCTURE)
    assert "Ctrl+O" in dits[0] and fenetre.accueil.IsShown()


def test_vue_couleurs(ouvrir):
    from tagwright.ui.vues import COULEURS
    f = ouvrir(TEXTE + b"0.7 g " + ligne(50, 500, "Texte trop clair"))
    assert f.vues.livre.GetPageText(COULEURS) == "Couleurs, 1"
    f._voir_couleurs()
    p = f.couleurs_panel
    assert p.liste.GetItemText(0) == "Insuffisant"
    f.corrections.aller_a_la_mesure(p.choisie())
    _laisser_faire()
    assert f.vues.GetSelection() == STRUCTURE
    assert f.props_panel._noeud.texte == "Texte trop clair"


def test_auditer_un_dossier(ouvrir, tmp_path, monkeypatch):
    from tagwright import lots
    f = ouvrir()
    (tmp_path / "s").mkdir()
    choix = [str(tmp_path / "s"), str(tmp_path / "r")]
    recu = []
    monkeypatch.setattr(wx.DirDialog, "ShowModal", lambda d: wx.ID_OK)
    monkeypatch.setattr(wx.DirDialog, "GetPath", lambda d: choix.pop(0))
    monkeypatch.setattr(wx, "LaunchDefaultBrowser", recu.append)
    monkeypatch.setattr(lots, "auditer", lambda cibles, sortie: (
        recu.append((cibles, sortie)) or {"resume": {
            "documents": 2, "avec_erreurs": 1, "echecs": 0}}))
    f._auditer_dossier()
    assert recu[0] == ([str(tmp_path / "s")], str(tmp_path / "r"))
    assert "2 documents audités" in f.messages[-1]
    assert recu[1].startswith("file:") and recu[1].endswith("index.html")


def test_contraste_eleve_garde_les_couleurs_de_windows(monkeypatch):
    from tagwright.ui import theme
    app = wx.App(False)
    monkeypatch.setattr(theme, "contraste_eleve", lambda: True)
    f = wx.Frame(None)
    b = wx.Button(f, label="x")
    avant = b.GetBackgroundColour()
    theme.principal(b)
    assert b.GetBackgroundColour() == avant
    f.Destroy()
    app.Destroy()


def test_couleurs_du_theme_lisibles():
    from tagwright.core import contraste
    from tagwright.ui import theme
    for nom in ("ENCRE", "CANARD", "ROUGE", "OCRE", "VERT"):
        for fond in (theme.PAGE, theme.MARGE):
            assert contraste.rapport(
                contraste.lire_hexa(getattr(theme, nom)),
                contraste.lire_hexa(fond)) >= 4.5
    for fond in (theme.PETROLE, theme.PETROLE_CLAIR):
        for nom in ("PAGE", "AMBRE"):
            assert contraste.rapport(
                contraste.lire_hexa(getattr(theme, nom)),
                contraste.lire_hexa(fond)) >= 4.5
    assert contraste.rapport(contraste.lire_hexa(theme.GRIS),
                             contraste.lire_hexa(theme.MARGE)) >= 4.5


# ------------------------------------------------------------------ dessin

def test_fil_de_lecture(ouvrir):
    f = ouvrir()
    page, etapes = f.corrections.fil_de_lecture()
    assert page == 0
    assert [e.numero for e in etapes] == list(range(1, len(etapes) + 1))
    assert etapes[0].nom.startswith("Titre")
    assert {e.nom for e in etapes[1:]} == {"Paragraphe"}
    # L'ordre est celui de l'arbre, pas celui de la page.
    _choisir(f, 1)
    f.corrections.deplacer(False)
    hauts = [e.boite[3] for e in f.corrections.fil_de_lecture()[1]]
    assert hauts != sorted(hauts, reverse=True)
    # Le panneau suit, sans attendre une ouverture.
    from tagwright.ui.vues import DOCUMENT
    f.aller(DOCUMENT)
    assert [e.boite[3] for e in f.document_panel.fil._etapes] == hauts


def test_fil_sans_balise(ouvrir):
    f = ouvrir(baliser=False)
    assert f.corrections.fil_de_lecture() == (0, [])
    assert "sans aucune balise" in f.document_panel.legende.GetLabel()


def _demander_dessin(controle, etape):
    """Ce que fait Windows avant de dessiner ; rend la réponse."""
    import ctypes
    from tagwright.ui import dessin
    dc = wx.ClientDC(controle)
    d = dessin._Demande()
    d.entete.fenetre = controle.GetHandle()
    d.entete.code = dessin._NM_CUSTOMDRAW
    d.etape, d.hdc = etape, dc.GetHandle()
    d.rect.right, d.rect.bottom = 200, 40
    envoyer = ctypes.windll.user32.SendMessageW
    envoyer.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                        ctypes.c_void_p]
    return envoyer(controle.GetParent().GetHandle(), dessin._WM_NOTIFY, 0,
                   ctypes.addressof(d))


def test_controles_peints(ouvrir, monkeypatch):
    from tagwright.ui import dessin
    f = ouvrir()
    bouton = f.document_panel.b_agir
    assert _demander_dessin(bouton, dessin._AVANT) == dessin._DEJA_FAIT
    # Un dessin qui échoue rend la main à Windows, sans rien casser.
    monkeypatch.setitem(dessin._peints, bouton.GetHandle(),
                        (bouton, lambda *a: 1 / 0))
    assert _demander_dessin(bouton, dessin._AVANT) != dessin._DEJA_FAIT


def test_lettre_soulignee():
    from tagwright.ui.dessin import touche
    assert touche("Appli&quer") == ("Appliquer", 5)
    assert touche("Tom && &Co") == ("Tom & Co", 6)
    assert touche("Fermer") == ("Fermer", -1)


def test_petite_fenetre(ouvrir):
    """Rien n'est écrasé dans la plus petite fenêtre permise."""
    from tagwright.ui.vues import CORRIGER, JUGER
    f = ouvrir()
    f.Show()
    f.SetSize(f.GetMinSize())
    for vue, p in ((CORRIGER, f.corriger_panel), (JUGER, f.audit_panel)):
        f.aller(vue)
        for _ in range(3):
            _laisser_faire()
        assert p.liste.GetSize().height >= f.FromDIP(70)
        assert p.detail.GetSize().height >= f.FromDIP(70)
        dernier = max(c.GetScreenRect().Bottom for c in _descendants(p)
                      if isinstance(c, wx.Button) and c.IsShownOnScreen())
        assert dernier <= p.GetScreenRect().Bottom


def test_echap_quitte_les_verdicts(ouvrir, monkeypatch):
    from tagwright.ui.vues import JUGER
    f = ouvrir()
    p = f.audit_panel
    f.vues.SetSelection(JUGER)
    vus = []
    monkeypatch.setattr(p, "focus_liste", lambda: vus.append(1))
    monkeypatch.setattr(wx.Window, "FindFocus",
                        staticmethod(lambda: p.verdicts["conforme"]))
    e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    e.SetKeyCode(wx.WXK_ESCAPE)
    p.ProcessEvent(e)
    assert vus == [1]


def test_modifier_le_texte(ouvrir, monkeypatch):
    from tagwright.ui import texte_dialog
    f = ouvrir()
    _choisir(f, 1)
    vus = []

    def saisir(dlg):
        vus.append(dlg.texte.GetValue())
        dlg.texte.SetValue("Premier passage")
    _repondre(monkeypatch, texte_dialog.TexteDialog, wx.ID_OK, saisir)
    f.corrections.modifier_texte()
    _laisser_faire()
    assert vus == ["Premier paragraphe"]
    assert [n.texte for n in _document(f).enfants] == [
        "Titre", "Premier passage", "Deuxieme paragraphe", "Troisieme"]
    assert f.tree_panel.noeud_choisi().texte == "Premier passage"
    assert f._modifie
    # Les aperçus montrent le nouveau texte, pas le fichier du disque.
    assert f.apercu._donnees == f.corriger_panel.apercu._donnees is not None
    f._annuler_ou_retablir(True)
    assert _document(f).enfants[1].texte == "Premier paragraphe"


def test_texte_trop_long_puis_corrige(ouvrir, monkeypatch):
    from tagwright.ui import texte_dialog
    f = ouvrir()
    _choisir(f, 1)
    saisies = iter(["long " * 400, "Court"])
    vus = []

    def saisir(dlg):
        vus.append(dlg.texte.GetValue())
        dlg.texte.SetValue(next(saisies))
    _repondre(monkeypatch, texte_dialog.TexteDialog, wx.ID_OK, saisir)
    f.corrections.modifier_texte()
    assert any("trop long" in m for m in f.messages)
    assert vus[1].startswith("long long")          # la saisie n'est pas perdue
    assert _document(f).enfants[1].texte == "Court"
