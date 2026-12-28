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
propose donc des candidats ; la conversion (voir convertir) n'a lieu que si
l'auditeur la demande.
"""

from collections import defaultdict

from pikepdf import Dictionary, Name

from . import arbre, balisage, contenu, listes
from .balisage import BalisageError


# Tolérance, en points, pour considérer deux fragments alignés.
TOLERANCE_COLONNE = 6.0
TOLERANCE_LIGNE = 4.0

# En deçà, on ne parle pas de tableau.
MIN_LIGNES = 2
MIN_COLONNES = 2


def fragments_page(page, exclus=()) -> list:
    """
    Morceaux de texte d'une page analysée, avec leur position : une suite sans
    grand vide sur une même ligne. exclus : MCID à ignorer.

    Renvoie des dicts {'x', 'x1', 'y', 'texte', 'elements'}.
    """
    textes = []
    for e in page.elements:
        if e.genre != "texte" or e.artefact or e.affichage.vide \
                or e.mcid in exclus:
            continue
        lettres = [c for c in e.affichage.caracteres if c.texte.strip()]
        if lettres[0].cos < 0.99:
            continue                             # texte tourné
        textes.append((lettres[0].x, lettres[-1].x_fin, lettres[0].y,
                       lettres[0].taille, e))
    textes.sort(key=lambda t: (-round(t[2]), t[0]))
    fragments: list = []
    for x, x1, y, taille, e in textes:
        f = fragments[-1] if fragments else None
        if f and abs(f["y"] - y) <= 1.5 and -taille < x - f["x1"] <= taille:
            f["x1"] = max(x1, f["x1"])
            f["elements"].append(e)
        else:
            fragments.append({"x": x, "x1": x1, "y": y, "elements": [e]})
    for f in fragments:
        f["texte"] = contenu.assembler([e.affichage for e in f["elements"]])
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


def detecter_grilles(fragments) -> list:
    """
    Repère les grilles candidates parmi les fragments d'une page.

    Renvoie une liste de dicts :
      {'lignes': n, 'colonnes': n, 'y_min', 'y_max', 'grille': [[texte, …], …],
       'cellules': [[[éléments visibles], …], …], 'confiance': 0..1}

    La confiance reflète la régularité de la grille : une grille dont toutes
    les lignes ont le même nombre de cellules remplies est plus crédible
    qu'une grille lacunaire.
    """
    resultat = []
    for bande in _bandes(fragments):
        resultat += _grille(bande)
    return resultat


def _bandes(fragments) -> list:
    """
    Coupe la page là où une ligne de texte, seule, traverse les colonnes : un
    paragraphe ou un titre entre deux tableaux n'est pas une cellule.
    """
    recurrents = [c for c, membres in _grouper(
        [f["x"] for f in fragments], TOLERANCE_COLONNE)
        if len(membres) >= MIN_LIGNES]
    bandes: list = [[]]
    niveaux: dict = defaultdict(list)
    for centre, membres in _grouper([f["y"] for f in fragments],
                                    TOLERANCE_LIGNE):
        for f in fragments:
            if membres[0] <= f["y"] <= membres[-1]:
                niveaux[centre].append(f)
    for centre in sorted(niveaux, reverse=True):
        ligne = niveaux[centre]
        if len(ligne) == 1 and any(
                ligne[0]["x"] + TOLERANCE_COLONNE < c
                < ligne[0]["x1"] - TOLERANCE_COLONNE for c in recurrents):
            bandes.append([])
        else:
            bandes[-1] += ligne
    return bandes


def _grille(fragments) -> list:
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

    # Des puces ou des numéros, puis du texte : c'est une liste.
    if nb_colonnes == 2 and all(
            listes.est_marque("".join(f["texte"] for i in niveaux
                                      for f in matrice.get((i, 0), [])))
            for niveaux in lignes_reelles):
        return []

    textes = []
    cellules = []
    for niveaux in lignes_reelles:
        ligne = []
        cellules_ligne = []
        for j in range(nb_colonnes):
            bouts = []
            for i in niveaux:
                bouts.extend(matrice.get((i, j), []))
            # Ordonner le texte d'une cellule : de haut en bas, puis de
            # gauche à droite — l'ordre de lecture naturel.
            bouts = sorted(bouts, key=lambda b: (-round(b["y"], 1), b["x"]))
            ligne.append(" ".join(b["texte"] for b in bouts))
            cellules_ligne.append([e for b in bouts for e in b["elements"]])
        textes.append(ligne)
        cellules.append(cellules_ligne)

    total = len(textes) * nb_colonnes
    remplies = sum(1 for ligne in textes for c in ligne if c)
    confiance = remplies / total if total else 0

    return [{
        "lignes": len(textes),
        "colonnes": nb_colonnes,
        "y_max": centres_y[lignes_reelles[0][0]],
        "y_min": centres_y[lignes_reelles[-1][-1]],
        "grille": textes,
        "cellules": cellules,
        "confiance": round(confiance, 2),
    }]


def detecter(pdf, pages) -> dict:
    """
    {index de page: [grilles]}. pages vient de contenu.analyser. Le contenu
    déjà placé dans un élément Table est ignoré.
    """
    deja: dict = defaultdict(set)
    if balisage.est_balise(pdf):
        index = contenu.index_des_pages(pdf)
        pile = [(pdf.Root.StructTreeRoot, None, False, 0)]
        while pile:
            element, page, dans, profondeur = pile.pop()
            if element.get("/Pg") is not None:
                page = index.get(element.Pg.objgen)
            for k in contenu.enfants_structure(element):
                if arbre.est_element(k):
                    if profondeur < 200:
                        pile.append((
                            k, page, dans
                            or arbre.type_de(pdf, k) == "Table",
                            profondeur + 1))
                elif dans:
                    p, mcid = arbre._mcid(k, page, index)
                    if mcid is not None:
                        deja[p].add(mcid)
    resultat = {}
    for page in pages:
        if page is not None:
            grilles = detecter_grilles(
                fragments_page(page, deja[page.index]))
            if grilles:
                resultat[page.index] = grilles
    return resultat


def convertir(pdf, pages, index_page: int, cellules,
              entetes_colonnes=True, entetes_lignes=False):
    """
    Transforme une grille détectée en tableau balisé. Renvoie l'élément Table.

    Le texte garde sa place et son apparence ; il quitte les paragraphes qui le
    portaient. cellules : celles de detecter(), faites des éléments de `pages`.
    """
    page = pages[index_page]
    objet_page = pdf.pages[index_page]
    if not balisage._page_reliee(pdf, objet_page):
        raise BalisageError("Cette page n'est pas balisée. Créez d'abord le "
                            "balisage (menu Corriger).")
    dans_tableau = {id(e) for ligne in cellules for c in ligne for e in c}
    touches = {e.mcid for e in page.elements
               if id(e) in dans_tableau and e.mcid is not None}
    parents = balisage._parents_page(pdf, objet_page)
    index = contenu.index_des_pages(pdf)
    porteurs: dict = {}
    for mcid in touches:
        porteur = parents[mcid] if parents is not None \
            and mcid < len(parents) else None
        if not arbre.est_element(porteur):
            raise BalisageError("L'arbre et la page ne concordent pas.")
        assert porteur is not None
        if any(not isinstance(k, int) and "/Obj" in k
               for k in contenu.enfants_structure(porteur)):
            raise BalisageError(
                "Cette zone contient déjà un lien ou un champ balisé. "
                "Annulez son balisage, créez le tableau, puis balisez les "
                "liens.")
        if porteur.get("/ActualText") is not None:
            raise BalisageError("Un texte de cette zone a un texte de "
                                "remplacement. Effacez-le d'abord.")
        porteurs[mcid] = porteur

    # 1. Marquer les cellules, et ce qui restait à côté d'elles.
    marqueur = balisage._Marqueur(pdf, page)
    debut = min(e.debut for ligne in cellules for c in ligne for e in c)
    restes: dict = {}
    for mcid, porteur in porteurs.items():
        marqueur.liberer(mcid)
        autres = [e for e in page.elements if e.mcid == mcid
                  and not e.artefact and id(e) not in dans_tableau]
        visibles = [e for e in autres
                    if e.affichage is None or not e.affichage.vide
                    or e.genre == "image"]
        restes[mcid] = marqueur.marquer(
            autres, contenu.nom(porteur.S)) if visibles else []
        if autres and not visibles:
            marqueur.artefact(autres)          # espaces entre les cellules
        for m in restes[mcid]:
            marqueur.nouveaux[m] = porteur
    table = arbre.nouvel_element(pdf, "Table", None, objet_page)
    lignes = []
    for i, ligne in enumerate(cellules):
        tr = arbre.nouvel_element(pdf, "TR", table, objet_page)
        elements = []
        for j, c in enumerate(ligne):
            colonne = entetes_colonnes and i == 0
            rangee = entetes_lignes and j == 0
            role = "TH" if colonne or rangee else "TD"
            cellule = marqueur.baliser(c, role) if c \
                else arbre.nouvel_element(pdf, role, None, objet_page)
            if role == "TH":
                portee = Name.Both if colonne and rangee \
                    else Name.Column if colonne else Name.Row
                cellule.A = Dictionary(O=Name.Table, Scope=portee)
            elements.append(cellule)
        arbre.poser(tr, elements)
        lignes.append(tr)
    arbre.poser(table, lignes)
    marqueur.ecrire()

    # 2. Retirer ce contenu de ses anciens éléments.
    for mcid, porteur in porteurs.items():
        page_porteur = contenu.page_heritee(porteur, index)
        enfants: list = []
        for k in contenu.enfants_structure(porteur):
            if arbre._mcid(k, page_porteur, index) == (index_page, mcid):
                enfants += [Dictionary(Type=Name.MCR, Pg=objet_page.obj,
                                       MCID=m) for m in restes[mcid]]
            else:
                enfants.append(k)
        arbre.poser(porteur, enfants)
    for porteur in porteurs.values():
        _elaguer(pdf, porteur)

    # 3. Placer le tableau à son rang de lecture.
    balisage._inserer(pdf, [(index_page, debut, table)], {
        (index_page, m): i for m, i in marqueur.position.items()})
    return table


def _elaguer(pdf, element) -> None:
    """Retire un élément devenu vide, puis ses parents vides."""
    while arbre.est_element(element) \
            and not contenu.enfants_structure(element) \
            and arbre.type_de(pdf, element) != "Document":
        parent = balisage._trouver_parent(pdf, element)
        if parent is None:
            return                                # déjà retiré
        arbre.poser(parent, [
            k for k in contenu.enfants_structure(parent)
            if not balisage._meme_objet(k, element)])
        element = parent

