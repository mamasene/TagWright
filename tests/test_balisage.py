"""Tests de la création de balisage (socle) pour PDF non balisés."""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from tagwright.core import balisage


def _pdf_non_balise(nb_pages=3):
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "nb.pdf")
    pdf = pikepdf.new()
    for _ in range(nb_pages):
        pdf.add_blank_page(page_size=(612, 792))
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_detection_non_balise():
    chemin = _pdf_non_balise()
    pdf = pikepdf.open(chemin)
    assert not balisage.est_balise(pdf)
    anomalies = balisage.verifier_socle(pdf)
    assert any("StructTreeRoot" in a for a in anomalies)
    pdf.close()


def test_creation_socle():
    chemin = _pdf_non_balise(3)
    pdf = pikepdf.open(chemin)
    rapport = balisage.creer_socle(pdf)
    assert rapport["deja_balise"] is False
    assert rapport["pages"] == 3
    # Aucune anomalie après création
    assert balisage.verifier_socle(pdf) == []
    assert balisage.est_balise(pdf)
    pdf.save(chemin + ".out")
    pdf.close()

    # Persistance
    pdf2 = pikepdf.open(chemin + ".out")
    assert balisage.est_balise(pdf2)
    assert balisage.verifier_socle(pdf2) == []
    sr = pdf2.Root.StructTreeRoot
    # ParentTreeNextKey = nombre de pages
    assert int(sr.ParentTreeNextKey) == 3
    # Nums : 2 entrées par page (clé + valeur)
    assert len(sr.ParentTree.Nums) == 6
    # Chaque page a son StructParents
    for i, page in enumerate(pdf2.pages):
        assert int(page.StructParents) == i
    # L'élément racine est un Document (pas du contenu direct)
    assert str(sr.K[0].get("/S")) == "/Document"
    pdf2.close()


def test_pas_deux_fois():
    """Créer le socle sur un document déjà balisé ne fait rien."""
    chemin = _pdf_non_balise(2)
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    rapport = balisage.creer_socle(pdf)  # deuxième appel
    assert rapport["deja_balise"] is True
    pdf.close()


def test_langue_preservee():
    chemin = _pdf_non_balise(1)
    pdf = pikepdf.open(chemin)
    pdf.Root.Lang = pikepdf.String("en-US")
    balisage.creer_socle(pdf)
    assert str(pdf.Root.Lang) == "en-US"  # non écrasée
    pdf.close()



def _pdf_avec_texte(nb_blocs=2):
    """PDF non balisé contenant nb_blocs blocs de texte."""
    from pikepdf import Name, Dictionary
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "txt.pdf")
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612, 792))
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    page.Resources = Dictionary(Font=Dictionary(F1=police))
    flux = b""
    for i in range(nb_blocs):
        y = 700 - i * 40
        flux += (f"BT\n/F1 12 Tf\n72 {y} Td\n(Bloc {i}) Tj\nET\n"
                 ).encode("latin-1")
    page.Contents = pdf.make_stream(flux)
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_marquage_contenu():
    """Le marquage insère les MCID et crée les balises correspondantes."""
    chemin = _pdf_avec_texte(3)
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    nb = balisage.marquer_contenu_page(pdf, 0)
    assert nb == 3
    # Le flux contient les marqueurs
    flux = pdf.pages[0].Contents.read_bytes().decode("latin-1")
    assert "BDC" in flux and "EMC" in flux
    assert "/MCID 0" in flux and "/MCID 2" in flux
    pdf.save(chemin + ".out")
    pdf.close()

    pdf2 = pikepdf.open(chemin + ".out")
    sr = pdf2.Root.StructTreeRoot
    doc_el = sr.K[0]
    # Un élément de structure par bloc
    assert len(doc_el.K) == 3
    for i in range(3):
        e = doc_el.K[i]
        assert str(e.get("/S")) == "/P"
        assert int(e.get("/K")) == i
        assert e.get("/Pg") is not None
    # ParentTree cohérent : autant de parents que de MCID
    nums = sr.ParentTree.Nums
    assert len(nums[1]) == 3
    assert balisage.verifier_socle(pdf2) == []
    pdf2.close()


def test_marquage_sans_socle_refuse():
    chemin = _pdf_avec_texte(1)
    pdf = pikepdf.open(chemin)
    try:
        balisage.marquer_contenu_page(pdf, 0)
        raise AssertionError("aurait dû lever BalisageError")
    except balisage.BalisageError:
        pass
    pdf.close()


def test_texte_preserve():
    """Le marquage ne doit pas altérer le texte visible."""
    chemin = _pdf_avec_texte(2)
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    balisage.marquer_contenu_page(pdf, 0)
    pdf.save(chemin + ".out")
    pdf.close()
    from pypdf import PdfReader
    texte = PdfReader(chemin + ".out").pages[0].extract_text()
    assert "Bloc 0" in texte and "Bloc 1" in texte



def test_etat_balisage_trois_cas():
    """Les trois états (rien / socle seul / complet) sont distingués."""
    chemin = _pdf_avec_texte(2)
    pdf = pikepdf.open(chemin)

    # 1. Rien
    e = balisage.etat_balisage(pdf)
    assert not e["socle"] and not e["contenu_balise"]

    # 2. Socle seul — le cas où l'utilisateur reprend un document
    balisage.creer_socle(pdf)
    e = balisage.etat_balisage(pdf)
    assert e["socle"] and not e["contenu_balise"]
    assert e["nb_elements"] == 0
    assert e["pages_marquees"] == 0

    # 3. Complet
    balisage.marquer_tout_le_document(pdf)
    e = balisage.etat_balisage(pdf)
    assert e["socle"] and e["contenu_balise"]
    assert e["nb_elements"] == 2
    assert e["pages_marquees"] == 1
    pdf.close()


def test_pas_de_double_marquage():
    """Marquer deux fois ne doit pas dupliquer les MCID."""
    chemin = _pdf_avec_texte(3)
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    premier = balisage.marquer_tout_le_document(pdf)
    assert premier["blocs"] == 3
    second = balisage.marquer_tout_le_document(pdf)
    assert second["blocs"] == 0, "le second marquage doit être refusé"
    # Le flux ne contient pas de MCID en double
    flux = pdf.pages[0].Contents.read_bytes().decode("latin-1")
    assert flux.count("/MCID 0") == 1
    pdf.close()



def _pdf_avec_titres():
    """PDF non balisé avec un titre 24pt, un sous-titre 18pt et du corps 12pt."""
    from pikepdf import Name, Dictionary
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "titres.pdf")
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612, 792))
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    page.Resources = Dictionary(Font=Dictionary(F1=police))
    flux = (b"BT\n/F1 24 Tf\n72 700 Td\n(Grand titre) Tj\n"
            b"/F1 18 Tf\n72 660 Td\n(Sous titre) Tj\n"
            b"/F1 12 Tf\n72 620 Td\n(Corps du texte ici) Tj\n"
            b"/F1 12 Tf\n72 600 Td\n(Suite du corps) Tj\nET\n")
    page.Contents = pdf.make_stream(flux)
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_analyse_tailles():
    """La taille dominante est le corps ; les plus grandes deviennent H1, H2."""
    chemin = _pdf_avec_titres()
    pdf = pikepdf.open(chemin)
    a = balisage.analyser_tailles(pdf)
    assert a["corps"] == 12.0
    assert a["niveaux"][24.0] == "H1"
    assert a["niveaux"][18.0] == "H2"
    pdf.close()


def test_balisage_avec_titres():
    """Les titres sont détectés et balisés selon leur taille."""
    chemin = _pdf_avec_titres()
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    r = balisage.baliser_avec_titres(pdf)
    assert r["roles"].get("H1", 0) >= 1
    assert r["roles"].get("H2", 0) >= 1
    assert r["roles"].get("P", 0) >= 1
    pdf.save(chemin + ".out")
    pdf.close()
    # La structure contient bien des titres
    pdf2 = pikepdf.open(chemin + ".out")
    sr = pdf2.Root.StructTreeRoot
    roles = [str(sr.K[0].K[i].get("/S")) for i in range(len(sr.K[0].K))]
    assert "/H1" in roles and "/H2" in roles and "/P" in roles
    assert balisage.verifier_socle(pdf2) == []
    pdf2.close()


def test_texte_non_fragmente():
    """ANTI-RÉGRESSION : le balisage ne doit pas couper les mots."""
    chemin = _pdf_avec_titres()
    from pypdf import PdfReader
    avant = PdfReader(chemin).pages[0].extract_text()
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    balisage.baliser_avec_titres(pdf)
    pdf.save(chemin + ".out")
    pdf.close()
    apres = PdfReader(chemin + ".out").pages[0].extract_text()
    # Les mots complets doivent être préservés
    for mot in ("Grand titre", "Sous titre", "Corps du texte ici"):
        assert mot in apres, f"« {mot} » fragmenté ou perdu"
    # Pas d'explosion du nombre de sauts de ligne
    assert apres.count("\n") <= avant.count("\n") + 1



def test_amelioration_document_deja_balise():
    """Un document balisé sans titres peut être requalifié."""
    chemin = _pdf_avec_titres()
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    # Balisage sommaire : tout en P (ancienne méthode)
    balisage.marquer_tout_le_document(pdf)
    e = balisage.etat_balisage(pdf)
    assert e["contenu_balise"]
    assert e["nb_titres"] == 0, "au départ, aucun titre"

    # Amélioration : détection des titres
    r = balisage.ameliorer_roles(pdf)
    assert r["modifies"] >= 1, "au moins un titre doit être détecté"
    e2 = balisage.etat_balisage(pdf)
    assert e2["nb_titres"] >= 1
    # Le nombre d'éléments ne change pas : on requalifie, on n'ajoute pas
    assert e2["nb_elements"] == e["nb_elements"]
    pdf.close()


def test_amelioration_preserve_texte():
    """L'amélioration des rôles ne touche pas au contenu."""
    chemin = _pdf_avec_titres()
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    balisage.marquer_tout_le_document(pdf)
    pdf.save(chemin + ".avant")
    balisage.ameliorer_roles(pdf)
    pdf.save(chemin + ".apres")
    pdf.close()
    from pypdf import PdfReader
    avant = PdfReader(chemin + ".avant").pages[0].extract_text()
    apres = PdfReader(chemin + ".apres").pages[0].extract_text()
    assert avant == apres, "le texte ne doit pas changer"



def _pdf_avec_graphique():
    """PDF non balisé avec du texte ET des éléments graphiques décoratifs."""
    from pikepdf import Name, Dictionary
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "graph.pdf")
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612, 792))
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    page.Resources = Dictionary(Font=Dictionary(F1=police))
    flux = (b"q\n0.5 0.5 0.5 rg\n72 700 400 2 re\nf\nQ\n"
            b"BT\n/F1 12 Tf\n72 650 Td\n(Du texte) Tj\nET\n"
            b"q\n0.8 0.8 0.8 rg\n72 600 400 2 re\nf*\nQ\n")
    page.Contents = pdf.make_stream(flux)
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_marquage_artefacts():
    """Les éléments graphiques sont marqués comme artefacts."""
    chemin = _pdf_avec_graphique()
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    balisage.baliser_avec_titres(pdf)
    r = balisage.marquer_artefacts(pdf)
    assert r["artefacts"] >= 1, "au moins un artefact doit être marqué"
    flux = pdf.pages[0].Contents.read_bytes()
    assert b"/Artifact BMC" in flux
    pdf.close()


def test_artefacts_ne_cassent_pas_le_pdf():
    """ANTI-RÉGRESSION : le marquage ne doit ni couper les opérateurs
    ni déséquilibrer l'état graphique."""
    chemin = _pdf_avec_graphique()
    pdf = pikepdf.open(chemin)
    balisage.creer_socle(pdf)
    balisage.baliser_avec_titres(pdf)
    balisage.marquer_artefacts(pdf)
    flux = pdf.pages[0].Contents.read_bytes()
    pdf.save(chemin + ".out")
    pdf.close()

    import re as _re
    # Aucun opérateur f* coupé en f + *
    assert b"f/Artifact" not in flux
    # Équilibre q / Q
    assert len(_re.findall(rb"\bq\b", flux)) == len(
        _re.findall(rb"\bQ\b", flux))
    # Équilibre des marqueurs
    assert flux.count(b"BMC") + flux.count(b"BDC") == flux.count(b"EMC")
    # Le PDF reste lisible et le texte intact
    from pypdf import PdfReader
    texte = PdfReader(chemin + ".out").pages[0].extract_text()
    assert "Du texte" in texte


if __name__ == "__main__":
    test_detection_non_balise()
    test_creation_socle()
    test_pas_deux_fois()
    test_langue_preservee()
    test_marquage_contenu()
    test_marquage_sans_socle_refuse()
    test_texte_preserve()
    test_etat_balisage_trois_cas()
    test_pas_de_double_marquage()
    test_analyse_tailles()
    test_balisage_avec_titres()
    test_texte_non_fragmente()
    test_amelioration_document_deja_balise()
    test_amelioration_preserve_texte()
    test_marquage_artefacts()
    test_artefacts_ne_cassent_pas_le_pdf()
    print("OK : tous les tests de balisage (socle) passent.")
