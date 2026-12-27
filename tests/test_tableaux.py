"""Tests de la correction des tableaux (TH, Scope)."""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary, Array
from tagwright.core import tableaux


def _pdf_tableau(roles_par_ligne, groupes=False):
    """
    Construit un PDF avec un tableau dont les rôles sont donnés.
    roles_par_ligne : ex. [["TH","TH"], ["TD","TD"]]
    groupes : si vrai, place la 1re ligne dans THead et le reste dans TBody.
    """
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "t.pdf")
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))

    trs = []
    for roles in roles_par_ligne:
        cells = [pdf.make_indirect(Dictionary(Type=Name.StructElem,
                                              S=Name("/" + r))) for r in roles]
        trs.append(pdf.make_indirect(Dictionary(Type=Name.StructElem,
                                                S=Name.TR, K=Array(cells))))
    if groupes and len(trs) > 1:
        thead = pdf.make_indirect(Dictionary(S=Name.THead, K=Array([trs[0]])))
        tbody = pdf.make_indirect(Dictionary(S=Name.TBody, K=Array(trs[1:])))
        enfants = [thead, tbody]
    else:
        enfants = trs

    table = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.Table,
                                         K=Array(enfants)))
    doc = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.Document,
                                       K=Array([table])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(
        Dictionary(Type=Name.StructTreeRoot, K=Array([doc])))
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.save(chemin)
    pdf.close()
    return chemin


def _table_de(pdf):
    return pdf.Root.StructTreeRoot.K[0].K[0]


def test_lire_grille():
    chemin = _pdf_tableau([["TH", "TH", "TH"], ["TD", "TD", "TD"]])
    pdf = pikepdf.open(chemin)
    g = tableaux.lire_grille(_table_de(pdf))
    assert len(g) == 2
    assert len(g[0]) == 3
    pdf.close()


def test_lire_grille_avec_groupes():
    """THead et TBody doivent être traversés."""
    chemin = _pdf_tableau([["TH", "TH"], ["TD", "TD"]], groupes=True)
    pdf = pikepdf.open(chemin)
    infos = tableaux.decrire_tableau(_table_de(pdf))
    assert infos["lignes"] == 2
    assert infos["nb_th"] == 2 and infos["nb_td"] == 2
    pdf.close()


def test_scope_pose_et_relu():
    chemin = _pdf_tableau([["TH", "TH"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    g = tableaux.lire_grille(_table_de(pdf))
    cellule = g[0][0]
    assert tableaux.lire_scope(cellule) == ""
    tableaux.definir_scope(pdf, cellule, "Column")
    assert tableaux.lire_scope(cellule) == "Column"
    pdf.save(chemin + ".out")
    pdf.close()
    # Persistance
    pdf2 = pikepdf.open(chemin + ".out")
    g2 = tableaux.lire_grille(_table_de(pdf2))
    assert tableaux.lire_scope(g2[0][0]) == "Column"
    pdf2.close()


def test_scope_requalifie_en_th():
    """Poser un Scope sur un TD doit le requalifier en TH (exigence norme)."""
    chemin = _pdf_tableau([["TD", "TD"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    g = tableaux.lire_grille(_table_de(pdf))
    cellule = g[0][0]
    tableaux.definir_scope(pdf, cellule, "Column")
    assert str(cellule.get("/S")) == "/TH"
    pdf.close()


def test_scope_invalide_refuse():
    chemin = _pdf_tableau([["TH", "TH"]])
    pdf = pikepdf.open(chemin)
    g = tableaux.lire_grille(_table_de(pdf))
    try:
        tableaux.definir_scope(pdf, g[0][0], "Diagonal")
        raise AssertionError("aurait dû lever ValueError")
    except ValueError:
        pass
    pdf.close()


def test_correction_automatique():
    """Première ligne en Column, première colonne en Row, angle en Both."""
    chemin = _pdf_tableau([["TH", "TH", "TH"],
                           ["TH", "TD", "TD"],
                           ["TH", "TD", "TD"]])
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    prop = tableaux.proposer_corrections(table)
    assert prop["applicable"]
    n = tableaux.appliquer_corrections(pdf, prop["actions"])
    assert n == 5  # 3 en première ligne + 2 en première colonne
    g = tableaux.lire_grille(table)
    assert tableaux.lire_scope(g[0][0]) == "Both"
    assert tableaux.lire_scope(g[0][1]) == "Column"
    assert tableaux.lire_scope(g[1][0]) == "Row"
    # Plus aucun TH sans portée
    assert tableaux.decrire_tableau(table)["th_sans_scope"] == 0
    pdf.close()


def test_tableau_irregulier_refuse():
    """Un tableau à lignes inégales (fusions) ne doit pas être corrigé
    automatiquement : le risque d'associer les mauvaises cellules est réel."""
    chemin = _pdf_tableau([["TH", "TH", "TH"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    assert tableaux.decrire_tableau(table)["irregulier"] is True
    prop = tableaux.proposer_corrections(table)
    assert prop["applicable"] is False
    assert "fusionn" in prop["raison"]
    assert prop["actions"] == []
    pdf.close()


def test_retirer_scope():
    chemin = _pdf_tableau([["TH", "TH"]])
    pdf = pikepdf.open(chemin)
    g = tableaux.lire_grille(_table_de(pdf))
    tableaux.definir_scope(pdf, g[0][0], "Row")
    assert tableaux.lire_scope(g[0][0]) == "Row"
    tableaux.retirer_scope(g[0][0])
    assert tableaux.lire_scope(g[0][0]) == ""
    pdf.close()



def _pdf_tableau_avec_contenu():
    """Tableau dont les cellules pointent vers du texte réellement affiché."""
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "reel.pdf")
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(595, 842))
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    page.Resources = Dictionary(Font=Dictionary(F1=police))

    libelles = ["Priorite", "Critere", "Critique", "Tache impossible"]
    flux = []
    for m, txt in enumerate(libelles):
        role = "TH" if m < 2 or m == 2 else "TD"
        flux.append(
            f"/{role} <</MCID {m}>> BDC\nBT\n/F1 11 Tf\n"
            f"{60 + (m % 2) * 200} {700 - (m // 2) * 30} Td\n"
            f"({txt}) Tj\nET\nEMC\n".encode("latin-1"))
    page.Contents = pdf.make_stream(b"".join(flux))
    page.StructParents = 0

    def cel(role, mcid):
        return pdf.make_indirect(Dictionary(
            Type=Name.StructElem, S=Name("/" + role),
            Pg=page.obj, K=mcid))

    tr1 = pdf.make_indirect(Dictionary(S=Name.TR,
                                       K=Array([cel("TH", 0), cel("TH", 1)])))
    tr2 = pdf.make_indirect(Dictionary(S=Name.TR,
                                       K=Array([cel("TH", 2), cel("TD", 3)])))
    table = pdf.make_indirect(Dictionary(S=Name.Table, K=Array([tr1, tr2])))
    doc = pdf.make_indirect(Dictionary(S=Name.Document, K=Array([table])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(Dictionary(
        Type=Name.StructTreeRoot, K=Array([doc]),
        ParentTree=pdf.make_indirect(Dictionary(Nums=Array([0, Array([])]))),
        ParentTreeNextKey=1))
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_extraction_texte_cellules():
    """Le texte affiché doit être retrouvé pour chaque cellule.

    Sans cela, l'auditeur ne peut pas savoir ce que contient une cellule et
    donc pas décider de sa portée : l'interface serait inutilisable."""
    chemin = _pdf_tableau_avec_contenu()
    pdf = pikepdf.open(chemin)
    textes = tableaux.texte_par_mcid(pdf, pdf.pages[0])
    assert textes.get(0) == "Priorite"
    assert textes.get(1) == "Critere"
    assert textes.get(3) == "Tache impossible"

    g = tableaux.lire_grille(_table_de(pdf))
    assert tableaux.texte_cellule(g[0][0], textes) == "Priorite"
    assert tableaux.texte_cellule(g[1][1], textes) == "Tache impossible"
    pdf.close()


def test_texte_cellule_prefere_actualtext():
    """Un ActualText explicite prime sur le texte du flux."""
    chemin = _pdf_tableau([["TH", "TH"]])
    pdf = pikepdf.open(chemin)
    g = tableaux.lire_grille(_table_de(pdf))
    g[0][0].ActualText = pikepdf.String("Libelle explicite")
    assert tableaux.texte_cellule(g[0][0], {}) == "Libelle explicite"
    pdf.close()



def test_coherence_tableau_correct():
    """Un tableau bien balisé ne doit produire aucune anomalie."""
    chemin = _pdf_tableau([["TH", "TH", "TH"],
                           ["TH", "TD", "TD"],
                           ["TH", "TD", "TD"]])
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    prop = tableaux.proposer_corrections(table)
    tableaux.appliquer_corrections(pdf, prop["actions"])
    assert tableaux.verifier_coherence(table, {}) == []
    pdf.close()


def test_coherence_th_sans_portee():
    chemin = _pdf_tableau([["TH", "TH"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    an = tableaux.verifier_coherence(_table_de(pdf), {})
    erreurs = [a for a in an if a["niveau"] == "erreur"]
    assert len(erreurs) == 2  # les deux TH sans portée
    assert all("portée" in a["message"] for a in erreurs)
    pdf.close()


def test_coherence_th_isole_au_milieu():
    """Un en-tête au milieu des données doit être signalé.

    C'est l'erreur typique : déclarer une valeur comme en-tête par
    inadvertance en corrigeant cellule par cellule."""
    chemin = _pdf_tableau([["TH", "TH", "TH"],
                           ["TD", "TD", "TD"],
                           ["TD", "TH", "TD"]])  # TH suspect en L3C2
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    g = tableaux.lire_grille(table)
    for c in g[0]:
        tableaux.definir_scope(pdf, c, "Column")
    tableaux.definir_scope(pdf, g[2][1], "Column")
    an = tableaux.verifier_coherence(table, {})
    messages = " ".join(a["message"] for a in an)
    assert "milieu des données" in messages
    pdf.close()


def test_coherence_angle_devrait_etre_both():
    """Le coin haut-gauche d'un tableau à double en-tête doit être Both."""
    chemin = _pdf_tableau([["TH", "TH"], ["TH", "TD"]])
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    g = tableaux.lire_grille(table)
    tableaux.definir_scope(pdf, g[0][0], "Row")     # devrait être Both
    tableaux.definir_scope(pdf, g[0][1], "Column")
    tableaux.definir_scope(pdf, g[1][0], "Row")
    an = tableaux.verifier_coherence(table, {})
    messages = " ".join(a["message"] for a in an)
    assert "Both" in messages
    pdf.close()


def test_coherence_portee_sur_td():
    """Une portée sur une cellule de données est une erreur certaine."""
    chemin = _pdf_tableau([["TH", "TH"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    g = tableaux.lire_grille(table)
    for c in g[0]:
        tableaux.definir_scope(pdf, c, "Column")
    # Forcer une portée sur un TD sans le requalifier
    from pikepdf import Name, Dictionary
    g[1][0].A = pdf.make_indirect(Dictionary(O=Name.Table, Scope=Name("/Row")))
    an = tableaux.verifier_coherence(table, {})
    erreurs = [a for a in an if a["niveau"] == "erreur"]
    assert any("données" in a["message"] for a in erreurs)
    pdf.close()


def test_coherence_aucun_entete():
    chemin = _pdf_tableau([["TD", "TD"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    an = tableaux.verifier_coherence(_table_de(pdf), {})
    assert any("aucune cellule d'en-tête" in a["message"] for a in an)
    pdf.close()


def test_coherence_pas_de_faux_positif_entetes_colonne():
    """Tableau sans en-tête de ligne : le coin en Column est correct."""
    chemin = _pdf_tableau([["TH", "TH"], ["TD", "TD"]])
    pdf = pikepdf.open(chemin)
    table = _table_de(pdf)
    g = tableaux.lire_grille(table)
    for c in g[0]:
        tableaux.definir_scope(pdf, c, "Column")
    an = tableaux.verifier_coherence(table, {})
    assert an == [], f"faux positif : {[a['message'] for a in an]}"
    pdf.close()


if __name__ == "__main__":
    test_lire_grille()
    test_lire_grille_avec_groupes()
    test_scope_pose_et_relu()
    test_scope_requalifie_en_th()
    test_scope_invalide_refuse()
    test_correction_automatique()
    test_tableau_irregulier_refuse()
    test_retirer_scope()
    test_extraction_texte_cellules()
    test_texte_cellule_prefere_actualtext()
    test_coherence_tableau_correct()
    test_coherence_th_sans_portee()
    test_coherence_th_isole_au_milieu()
    test_coherence_angle_devrait_etre_both()
    test_coherence_portee_sur_td()
    test_coherence_aucun_entete()
    test_coherence_pas_de_faux_positif_entetes_colonne()
    print("OK : tous les tests des tableaux passent.")
