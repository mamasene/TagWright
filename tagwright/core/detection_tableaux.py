"""
Détection des tableaux visuels non balisés.

Beaucoup de documents comportent des tableaux à l'écran — des données
alignées en lignes et colonnes — sans qu'aucune structure Table ne les
décrive. Un lecteur d'écran lit alors les cellules à la suite, comme du
texte ordinaire : la relation entre une valeur et son en-tête est perdue.

Ce module repère ces grilles en analysant la POSITION du texte sur la page.
Le principe est simple : quand plusieurs fragments partagent la même
coordonnée horizontale, ils forment probablement une colonne ; quand ils
partagent la même coordonnée verticale, une ligne. Un ensemble régulier de
lignes et de colonnes trahit un tableau.

Cette détection est une AIDE, jamais une certitude. Un document peut aligner
du texte sans qu'il s'agisse d'un tableau (une mise en page en colonnes, une
liste indentée), et certains vrais tableaux échappent à l'analyse. Le module
propose donc des candidats à valider par l'auditeur ; il ne modifie rien.

Il s'appuie sur pdfminer.six, qui calcule les positions réelles du texte en
tenant compte des transformations graphiques — ce qu'une simple lecture du
flux de contenu ne permet pas.
"""

from collections import defaultdict


# Tolérance, en points, pour considérer deux fragments alignés.
TOLERANCE_COLONNE = 6.0
TOLERANCE_LIGNE = 4.0

# En deçà, on ne parle pas de tableau.
MIN_LIGNES = 2
MIN_COLONNES = 2


class DetectionIndisponible(Exception):
    """pdfminer.six n'est pas installé."""


def _fragments_page(chemin_pdf: str, index_page: int) -> list:
    """
    Extrait les fragments de texte d'une page avec leur position réelle.

    Renvoie une liste de dicts {'x', 'y', 'x1', 'texte'}, coordonnées en
    points, origine en bas à gauche.
    """
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTTextContainer, LTTextLine, LAParams
    except ImportError as e:
        raise DetectionIndisponible(
            "La détection de tableaux nécessite pdfminer.six. "
            "Installez-le avec : pip install pdfminer.six"
        ) from e

    fragments = []
    pages = extract_pages(chemin_pdf, page_numbers=[index_page],
                          laparams=LAParams())
    for page in pages:
        for element in page:
            if not isinstance(element, LTTextContainer):
                continue
            for ligne in element:
                if not isinstance(ligne, LTTextLine):
                    continue
                texte = ligne.get_text().strip()
                if texte:
                    fragments.append({
                        "x": ligne.x0, "x1": ligne.x1,
                        "y": ligne.y0, "texte": texte,
                    })
    return fragments


def _grouper(valeurs, tolerance):
    """
    Regroupe des valeurs proches. Renvoie une liste de groupes, chaque groupe
    étant (valeur_representative, [valeurs_du_groupe]).
    """
    if not valeurs:
        return []
    triees = sorted(valeurs)
    groupes = [[triees[0]]]
    for v in triees[1:]:
        if v - groupes[-1][-1] <= tolerance:
            groupes[-1].append(v)
        else:
            groupes.append([v])
    return [(sum(g) / len(g), g) for g in groupes]


def detecter_grilles(chemin_pdf: str, index_page: int) -> list:
    """
    Repère les grilles candidates sur une page.

    Renvoie une liste de dicts :
      {'lignes': n, 'colonnes': n, 'y_min', 'y_max',
       'grille': [[texte, …], …], 'confiance': 0..1}

    La confiance reflète la régularité de la grille : une grille dont toutes
    les lignes ont le même nombre de cellules remplies est plus crédible
    qu'une grille lacunaire.
    """
    fragments = _fragments_page(chemin_pdf, index_page)
    if len(fragments) < MIN_LIGNES * MIN_COLONNES:
        return []

    # 1. Repérer les colonnes : les positions horizontales récurrentes.
    groupes_x = _grouper([f["x"] for f in fragments], TOLERANCE_COLONNE)
    colonnes = [(centre, len(membres)) for centre, membres in groupes_x]
    # Une colonne crédible rassemble au moins MIN_LIGNES fragments.
    colonnes = [c for c in colonnes if c[1] >= MIN_LIGNES]
    if len(colonnes) < MIN_COLONNES:
        return []
    colonnes.sort()
    centres_x = [c[0] for c in colonnes]

    # 2. Affecter chaque fragment à une colonne.
    def colonne_de(f):
        for i, cx in enumerate(centres_x):
            if abs(f["x"] - cx) <= TOLERANCE_COLONNE:
                return i
        return None

    retenus = []
    for f in fragments:
        i = colonne_de(f)
        if i is not None:
            retenus.append({**f, "col": i})
    if not retenus:
        return []

    # 3. Repérer les lignes : positions verticales récurrentes.
    groupes_y = _grouper([f["y"] for f in retenus], TOLERANCE_LIGNE)
    centres_y = sorted((c for c, _ in groupes_y), reverse=True)

    def ligne_de(f):
        for i, cy in enumerate(centres_y):
            if abs(f["y"] - cy) <= TOLERANCE_LIGNE:
                return i
        return None

    # 4. Construire la matrice. Plusieurs fragments peuvent occuper la même
    #    cellule (texte sur plusieurs lignes) : on les concatène.
    matrice = defaultdict(list)
    for f in retenus:
        i = ligne_de(f)
        if i is not None:
            matrice[(i, f["col"])].append(f)

    if not matrice:
        return []

    nb_lignes = len(centres_y)
    nb_colonnes = len(centres_x)

    # 5. Écarter les niveaux où une seule colonne est remplie ET qui se
    #    situent hors de la zone dense : ce sont les titres et paragraphes
    #    qui entourent le tableau, alignés sur la même marge gauche.
    densite = {}
    for i in range(nb_lignes):
        densite[i] = sum(1 for j in range(nb_colonnes) if (i, j) in matrice)

    # La zone du tableau est la plus longue suite de niveaux où au moins
    # deux colonnes sont remplies (ou qui prolongent une telle suite).
    niveaux_denses = [i for i in range(nb_lignes) if densite[i] >= 2]
    if len(niveaux_denses) < MIN_LIGNES:
        return []
    debut_zone, fin_zone = min(niveaux_denses), max(niveaux_denses)

    # 6. Regrouper les niveaux en VRAIES lignes de tableau.
    #
    #    Une cellule au texte long occupe plusieurs niveaux verticaux :
    #    « Navigation clavier / impossible, titres absents / … » est une
    #    seule cellule, pas trois lignes. Une nouvelle ligne de tableau
    #    commence lorsque PLUSIEURS colonnes reçoivent du contenu en même
    #    temps — signe d'un nouvel enregistrement — et non au simple retour
    #    à la ligne d'une cellule.
    lignes_reelles = []
    for i in range(debut_zone, fin_zone + 1):
        if densite[i] == 0:
            continue
        nouvelle = (densite[i] >= max(2, nb_colonnes - 1))
        if nouvelle or not lignes_reelles:
            lignes_reelles.append([i])
        else:
            lignes_reelles[-1].append(i)

    if len(lignes_reelles) < MIN_LIGNES:
        return []

    contenu = []
    for niveaux in lignes_reelles:
        ligne = []
        for j in range(nb_colonnes):
            bouts = []
            for i in niveaux:
                bouts.extend(matrice.get((i, j), []))
            # Ordonner le texte d'une cellule : de haut en bas, puis de
            # gauche à droite — l'ordre de lecture naturel.
            bouts = sorted(bouts, key=lambda b: (-round(b["y"], 1), b["x"]))
            ligne.append(" ".join(b["texte"] for b in bouts))
        contenu.append(ligne)

    total = len(contenu) * nb_colonnes
    remplies = sum(1 for l in contenu for c in l if c)
    confiance = remplies / total if total else 0

    return [{
        "lignes": len(contenu),
        "colonnes": nb_colonnes,
        "y_max": centres_y[lignes_reelles[0][0]],
        "y_min": centres_y[lignes_reelles[-1][-1]],
        "grille": contenu,
        "confiance": round(confiance, 2),
    }]


def _bandes_consecutives(indices):
    """Découpe une liste d'indices en bandes d'indices consécutifs."""
    if not indices:
        return []
    bandes = [[indices[0]]]
    for i in indices[1:]:
        if i == bandes[-1][-1] + 1:
            bandes[-1].append(i)
        else:
            bandes.append([i])
    return bandes


def detecter_dans_document(chemin_pdf: str, nb_pages: int = None) -> dict:
    """
    Parcourt le document et renvoie {index_page: [grilles]} pour les pages
    contenant des grilles candidates.
    """
    import pikepdf
    if nb_pages is None:
        with pikepdf.open(chemin_pdf) as pdf:
            nb_pages = len(pdf.pages)

    resultat = {}
    for i in range(nb_pages):
        try:
            grilles = detecter_grilles(chemin_pdf, i)
        except DetectionIndisponible:
            raise
        except Exception:
            continue
        if grilles:
            resultat[i] = grilles
    return resultat
