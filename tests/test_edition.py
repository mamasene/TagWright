"""
Tests du moteur d'édition de structure (Phase 4). Nécessite pikepdf.
Vérifie que les modifications persistent après sauvegarde/réouverture.
"""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary, Array, String
from tagwright.core.document import Document
from tagwright.core.structure import lire_structure
from tagwright.core import edition


def _pdf_avec_figure(chemin):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    fig = pdf.make_indirect(Dictionary(S=Name.Figure))
    h2 = pdf.make_indirect(Dictionary(S=Name.H2))
    doc = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([h2, fig])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc]))
    )
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.Root.Lang = String("fr-FR")
    pdf.docinfo["/Title"] = "Test"
    pdf.save(chemin)
    pdf.close()


def _trouver(racine, role):
    if racine.role == role:
        return racine
    for e in racine.enfants:
        r = _trouver(e, role)
        if r:
            return r
    return None


def test_definir_alt_persiste():
    d = tempfile.mkdtemp()
    src, out = os.path.join(d, "s.pdf"), os.path.join(d, "o.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf)
    fig = _trouver(rap.racine, "Figure")
    edition.definir_alt(fig, "Mon image décrite")
    doc.enregistrer_sous(out); doc.fermer()
    # Réouvrir
    doc.ouvrir(out)
    rap2 = lire_structure(doc._pdf)
    fig2 = _trouver(rap2.racine, "Figure")
    assert fig2.alt == "Mon image décrite"
    doc.fermer()


def test_changer_role_persiste():
    d = tempfile.mkdtemp()
    src, out = os.path.join(d, "s.pdf"), os.path.join(d, "o.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf)
    h2 = _trouver(rap.racine, "H2")
    edition.changer_role(h2, "H1")
    doc.enregistrer_sous(out); doc.fermer()
    doc.ouvrir(out)
    rap2 = lire_structure(doc._pdf)
    assert _trouver(rap2.racine, "H1") is not None
    assert _trouver(rap2.racine, "H2") is None
    doc.fermer()


def test_marquer_artefact_supprime_erreur():
    d = tempfile.mkdtemp()
    src, out = os.path.join(d, "s.pdf"), os.path.join(d, "o.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf)
    err_avant = len([p for p in rap.erreurs if "1.1.1" in p.critere])
    assert err_avant == 1  # figure sans alt
    fig = _trouver(rap.racine, "Figure")
    edition.marquer_artefact(fig)
    doc.enregistrer_sous(out); doc.fermer()
    doc.ouvrir(out)
    rap2 = lire_structure(doc._pdf)
    err_apres = len([p for p in rap2.erreurs if "1.1.1" in p.critere])
    assert err_apres == 0  # plus de figure sans alt
    doc.fermer()


def test_role_invalide_rejete():
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf)
    fig = _trouver(rap.racine, "Figure")
    try:
        edition.changer_role(fig, "RoleQuiNexistePas")
        assert False, "aurait dû lever EditionError"
    except edition.EditionError:
        pass
    doc.fermer()





def test_recalcul_compteur_apres_edition():
    """ANTI-RÉGRESSION : le compteur d'erreurs doit descendre après édition.

    Reproduit le bug remonté en test : après definir_alt + recalcul, le nombre
    d'erreurs sûres doit diminuer, et le nœud ne doit plus porter l'erreur
    'sans texte alternatif'.
    """
    import tempfile, os
    from tagwright.core.structure import lire_structure, recalculer_rapport, ERREUR
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf)
    err_avant = len(rap.erreurs)
    fig = _trouver(rap.racine, "Figure")
    # La figure porte bien l'erreur au départ
    assert any("alternatif" in p.lower() for p in fig.problemes)

    edition.definir_alt(fig, "Une description")
    # definir_alt doit avoir vidé l'erreur locale
    assert not any("alternatif" in p.lower() for p in fig.problemes)

    recalculer_rapport(rap, doc._pdf)
    # Le compteur global d'erreurs sûres doit avoir baissé
    assert len(rap.erreurs) == err_avant - 1
    doc.fermer()


def test_recalcul_ne_desynchronise_pas():
    """ANTI-RÉGRESSION : après recalcul, le nœud édité reste le même objet."""
    import tempfile, os
    from tagwright.core.structure import lire_structure, recalculer_rapport
    d = tempfile.mkdtemp()
    src = os.path.join(d, "s.pdf")
    _pdf_avec_figure(src)
    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf)
    fig = _trouver(rap.racine, "Figure")
    id_avant = id(fig)
    edition.definir_alt(fig, "desc")
    recalculer_rapport(rap, doc._pdf)
    # Le même objet fig doit toujours être dans l'arbre (pas recréé)
    fig_apres = _trouver(rap.racine, "Figure")
    assert id(fig_apres) == id_avant
    doc.fermer()




def test_alt_persiste_dans_arbre_imbrique():
    """ANTI-RÉGRESSION CRITIQUE : les alt doivent persister même pour des
    figures profondément imbriquées (Document > Part > Figure), et la
    vérification se fait via get_object (le parcours d'arbre peut renvoyer
    des copies détachées). Reproduit le bug de sauvegarde réel."""
    import tempfile
    from tagwright.core.structure import lire_structure, recalculer_rapport
    d = tempfile.mkdtemp()
    src, out = os.path.join(d, "s.pdf"), os.path.join(d, "o.pdf")
    # Construire un arbre imbriqué : Document > Part > 3 Figures
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    figs = [pdf.make_indirect(Dictionary(S=Name.Figure)) for _ in range(3)]
    part = pdf.make_indirect(Dictionary(S=Name.Part, K=Array(figs)))
    doc_el = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([part])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc_el])))
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.Root.Lang = String("fr-FR")
    pdf.docinfo["/Title"] = "Test"
    pdf.save(src)
    pdf.close()

    doc = Document(); doc.ouvrir(src)
    rap = lire_structure(doc._pdf, doc.validations)
    # Décrire les 3 figures et mémoriser leurs objgen
    objgens = []
    def collect(n):
        if n.role == "Figure" and not n.alt:
            objgens.append(n._objgen)
            edition.definir_alt(n, f"Description {len(objgens)}")
    def parcourir(n):
        collect(n)
        for e in n.enfants:
            parcourir(e)
    parcourir(rap.racine)
    doc.enregistrer_sous(out)
    doc.fermer()

    # Vérifier via get_object (méthode fiable)
    verif = pikepdf.open(out)
    n_ok = 0
    for og in objgens:
        o = verif.get_object(og)
        if o.get("/Alt"):
            n_ok += 1
    verif.close()
    assert n_ok == 3, f"seulement {n_ok}/3 alt persistés dans l'arbre imbriqué"

if __name__ == "__main__":
    test_definir_alt_persiste()
    test_changer_role_persiste()
    test_marquer_artefact_supprime_erreur()
    test_role_invalide_rejete()
    test_recalcul_compteur_apres_edition()
    test_recalcul_ne_desynchronise_pas()
    test_alt_persiste_dans_arbre_imbrique()
    print("OK : tous les tests d'édition (Phase 4) passent.")
