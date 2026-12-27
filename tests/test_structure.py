"""
Tests du moteur de structure (WCAG 2.2 + PDF/UA, catégories erreur/à-vérifier).
Nécessite pikepdf.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary, Array, String
from tagwright.core.structure import lire_structure, ERREUR, A_VERIFIER


def _pdf_non_balise():
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    return pdf


def _pdf_balise(avec_alt=False, avec_titre=True, avec_lang=True):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    fig_attrs = {"S": Name.Figure}
    if avec_alt:
        fig_attrs["Alt"] = String("Une description")
    fig = pdf.make_indirect(Dictionary(**fig_attrs))
    h1 = pdf.make_indirect(Dictionary(S=Name.H1))
    doc = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([h1, fig])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc]))
    )
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    if avec_lang:
        pdf.Root.Lang = String("fr-FR")
    if avec_titre:
        pdf.docinfo["/Title"] = "Titre de test"
    return pdf


def test_non_balise_est_erreur_sure():
    rap = lire_structure(_pdf_non_balise())
    assert rap.est_balise is False
    # L'absence de balisage doit être une ERREUR SÛRE
    non_balise = [p for p in rap.erreurs if "non balisé" in p.description.lower()
                  or "pas balisé" in p.description.lower()]
    assert len(non_balise) >= 1


def test_figure_sans_alt_est_erreur():
    rap = lire_structure(_pdf_balise(avec_alt=False))
    figs = [p for p in rap.erreurs if "1.1.1" in p.critere]
    assert len(figs) == 1


def test_figure_avec_alt_est_reglee():
    rap = lire_structure(_pdf_balise(avec_alt=True))
    # Avec un alt, la figure est réglée : ni erreur, ni à vérifier.
    figs_err = [p for p in rap.erreurs if "1.1.1" in p.critere]
    figs_ver = [p for p in rap.a_verifier if "1.1.1" in p.critere]
    assert len(figs_err) == 0
    assert len(figs_ver) == 0


def test_langue_absente_est_erreur():
    rap = lire_structure(_pdf_balise(avec_lang=False))
    langs = [p for p in rap.erreurs if "3.1.1" in p.critere]
    assert len(langs) == 1


def test_titre_absent_est_erreur():
    rap = lire_structure(_pdf_balise(avec_titre=False))
    titres = [p for p in rap.erreurs if "2.4.2" in p.critere]
    assert len(titres) == 1


def test_inventaire():
    rap = lire_structure(_pdf_balise())
    assert rap.inventaire.get("Figure") == 1
    assert rap.inventaire.get("H1") == 1


if __name__ == "__main__":
    test_non_balise_est_erreur_sure()
    test_figure_sans_alt_est_erreur()
    test_figure_avec_alt_est_reglee()
    test_langue_absente_est_erreur()
    test_titre_absent_est_erreur()
    test_inventaire()
    print("OK : tous les tests de structure (WCAG 2.2 / PDF-UA) passent.")
