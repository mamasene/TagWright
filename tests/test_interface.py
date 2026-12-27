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
        pdf.add_blank_page()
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


def test_balisage_suspendu_ne_modifie_rien(fenetre, tmp_path):
    _ouvrir(fenetre, tmp_path / "a.pdf")
    fenetre._sur_creer_balisage(None)
    fenetre._sur_artefacts(None)
    assert len(fenetre.messages) == 2
    assert all("suspendue" in m for m in fenetre.messages)
    assert "/StructTreeRoot" not in fenetre.doc._pdf.Root
    assert fenetre._modifie is False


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
