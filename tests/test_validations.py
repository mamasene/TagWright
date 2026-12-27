"""
Tests des validations de l'auditeur (case « validé ») et de leur persistance.
"""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary, Array, String
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure, recalculer_rapport
from tagwright.core import edition
from tagwright.core.validations import chemin_compagnon


def _pdf_avec_figure(chemin):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    fig = pdf.make_indirect(Dictionary(S=Name.Figure))
    doc = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([fig])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc]))
    )
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.Root.Lang = String("fr-FR")
    pdf.docinfo["/Title"] = "Test"
    pdf.save(chemin)
    pdf.close()




def _pdf_titre_problematique(chemin):
    """PDF balisé dont une image a une description douteuse -> à vérifier."""
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    fig = pdf.make_indirect(Dictionary(S=Name.Figure, Alt=String("image1")))
    h1 = pdf.make_indirect(Dictionary(S=Name.H1))
    doc = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([h1, fig])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc]))
    )
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.Root.Lang = String("fr-FR")
    pdf.docinfo["/Title"] = "Test"
    pdf.save(chemin)
    pdf.close()


def _premier_titre(racine):
    if racine.role == "Figure":
        return racine
    for e in racine.enfants:
        r = _premier_titre(e)
        if r:
            return r
    return None


def _fig(racine):
    if racine.role == "Figure":
        return racine
    for e in racine.enfants:
        r = _fig(e)
        if r:
            return r
    return None


def test_validation_sort_de_a_verifier():
    """Un point « à vérifier » (ici un titre mal hiérarchisé) sort de la
    liste quand on le valide."""
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_titre_problematique(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf, doc.validations)
    # Il doit y avoir un point à vérifier (premier titre = H2, pas H1)
    nb_av = len(rap.a_verifier)
    assert nb_av >= 1
    # Trouver le titre concerné
    titre = _premier_titre(rap.racine)
    doc.validations.definir(titre, True)
    recalculer_rapport(rap, doc._pdf, doc.validations)
    assert len(rap.a_verifier) == nb_av - 1
    doc.fermer()


def test_validation_persiste():
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf, doc.validations)
    fig = _fig(rap.racine)
    edition.definir_alt(fig, "Desc")
    doc.validations.definir(fig, True)
    doc.enregistrer_validations()
    doc.fermer()
    # Le fichier compagnon doit exister
    assert os.path.isfile(chemin_compagnon(src))
    # Réouvrir : la validation doit être chargée et appliquée
    doc2 = Document(); doc2.ouvrir(src)
    rap2 = lire_structure(doc2._pdf, doc2.validations)
    fig2 = _fig(rap2.racine)
    assert doc2.validations.est_valide(fig2)
    doc2.fermer()


def test_validation_ne_masque_pas_erreur_sure():
    """Une validation ne doit jamais masquer une ERREUR SÛRE."""
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf, doc.validations)
    fig = _fig(rap.racine)  # figure SANS alt = erreur sûre
    # Tenter de valider une figure encore en erreur sûre
    doc.validations.definir(fig, True)
    recalculer_rapport(rap, doc._pdf, doc.validations)
    # L'erreur sûre (figure sans alt) doit toujours être présente
    assert [p.regle for p in rap.erreurs if p._noeud is fig] == ["IMG-01"]
    doc.fermer()


def test_validation_vide_le_probleme_du_noeud():
    """ANTI-RÉGRESSION : valider doit vider le problème AU NIVEAU DU NŒUD,
    pas seulement dans la liste globale. Sinon l'arbre garde son marqueur.
    On utilise un titre problématique (point « à vérifier » persistant)."""
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_titre_problematique(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf, doc.validations)
    titre = _premier_titre(rap.racine)
    assert titre.a_probleme is True  # "à vérifier" présent
    doc.validations.definir(titre, True)
    recalculer_rapport(rap, doc._pdf, doc.validations)
    # Le NŒUD ne doit plus porter de problème (marqueur arbre disparaît)
    assert titre.a_probleme is False
    assert titre.problemes == []
    doc.fermer()


def test_validation_ne_vide_pas_si_erreur_sure():
    """Si un nœud validé porte encore une ERREUR SÛRE, on ne vide pas."""
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf, doc.validations)
    fig = _fig(rap.racine)  # figure SANS alt = erreur sûre
    # Valider une figure encore en erreur sûre ne doit PAS vider son problème
    doc.validations.definir(fig, True)
    recalculer_rapport(rap, doc._pdf, doc.validations)
    assert fig.a_probleme is True  # l'erreur sûre reste visible
    doc.fermer()


if __name__ == "__main__":
    test_validation_sort_de_a_verifier()
    test_validation_persiste()
    test_validation_ne_masque_pas_erreur_sure()
    test_validation_vide_le_probleme_du_noeud()
    test_validation_ne_vide_pas_si_erreur_sure()
    print("OK : tous les tests de validations passent.")
