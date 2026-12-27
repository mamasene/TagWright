"""Tests de la détection des tableaux visuels non balisés."""
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pikepdf
from pikepdf import Name, Dictionary
from tagwright.core import contenu, detection_tableaux as detection


def _detecter(chemin):
    with pikepdf.open(chemin) as pdf:
        return detection.detecter(pdf, contenu.analyser(pdf)[0])


def _pdf_avec_grille(colonnes_x=(60, 200, 340), lignes_y=(700, 670, 640)):
    """PDF non balisé dont le texte est disposé en grille."""
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "grille.pdf")
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(595, 842))
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    page.Resources = Dictionary(Font=Dictionary(F1=police))
    flux = []
    for i, y in enumerate(lignes_y):
        for j, x in enumerate(colonnes_x):
            txt = f"Cellule{i}{j}" if i else f"Entete{j}"
            flux.append(
                f"BT\n/F1 11 Tf\n{x} {y} Td\n({txt}) Tj\nET\n".encode("latin-1"))
    page.Contents = pdf.make_stream(b"".join(flux))
    pdf.save(chemin)
    pdf.close()
    return chemin


def _pdf_sans_grille():
    """PDF dont le texte est en paragraphes, sans alignement en colonnes."""
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "texte.pdf")
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(595, 842))
    police = pdf.make_indirect(Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
    page.Resources = Dictionary(Font=Dictionary(F1=police))
    flux = []
    for i in range(6):
        flux.append(
            f"BT\n/F1 11 Tf\n60 {700 - i * 25} Td\n"
            f"(Ceci est un paragraphe ordinaire numero {i}) Tj\nET\n"
            .encode("latin-1"))
    page.Contents = pdf.make_stream(b"".join(flux))
    pdf.save(chemin)
    pdf.close()
    return chemin


def test_detection_grille_simple():
    chemin = _pdf_avec_grille()
    grilles = _detecter(chemin).get(0, [])
    assert len(grilles) == 1
    g = grilles[0]
    assert g["colonnes"] == 3
    assert g["lignes"] == 3
    assert g["confiance"] >= 0.9
    # Le contenu est restitué dans le bon ordre
    assert g["grille"][0][0] == "Entete0"
    assert g["grille"][1][2] == "Cellule12"


def test_pas_de_faux_positif_sur_paragraphes():
    """Du texte en paragraphes ne doit pas être pris pour un tableau."""
    chemin = _pdf_sans_grille()
    grilles = _detecter(chemin).get(0, [])
    assert grilles == [], f"faux positif : {grilles}"


def test_detection_document_entier():
    chemin = _pdf_avec_grille()
    resultats = _detecter(chemin)
    assert 0 in resultats
    assert resultats[0][0]["colonnes"] == 3


def test_deux_colonnes_minimum():
    """Une seule colonne ne constitue pas un tableau."""
    chemin = _pdf_avec_grille(colonnes_x=(60,))
    assert _detecter(chemin).get(0, []) == []


if __name__ == "__main__":
    test_detection_grille_simple()
    test_pas_de_faux_positif_sur_paragraphes()
    test_detection_document_entier()
    test_deux_colonnes_minimum()
    print("OK : tous les tests de détection de tableaux passent.")


def test_liste_a_puces_n_est_pas_un_tableau():
    from tagwright.core.detection_tableaux import detecter_grilles

    def grille(*marques):
        return detecter_grilles([
            {"x": x, "x1": x + 5, "y": 700 - 20 * i, "texte": t,
             "elements": []}
            for i, m in enumerate(marques) for x, t in ((50, m), (70, "Mot"))])
    assert grille("•", "•", "•") == []
    assert grille("1.", "2.", "3.") == []
    assert grille("o", "o") == []
    assert len(grille("2024", "2025")) == 1
    assert len(grille("A", "B")) == 1
