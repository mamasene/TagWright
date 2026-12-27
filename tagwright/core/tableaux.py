"""
Correction des tableaux balisés (WCAG 1.3.1 / PDF/UA, Matterhorn 15).

Un tableau accessible suppose que chaque cellule de données puisse être
rattachée à ses en-têtes. Concrètement, cela demande :

  - une structure correcte : Table contient des TR (lignes), qui contiennent
    des TH (cellules d'en-tête) ou des TD (cellules de données) ;
  - des cellules d'en-tête déclarées comme TH et non comme TD ;
  - un attribut Scope sur chaque TH, qui indique si l'en-tête vaut pour sa
    colonne (Column), sa ligne (Row) ou les deux (Both). PDF/UA rend cet
    attribut obligatoire sur les TH.

Note utile : le Scope ne s'applique qu'aux TH. Une cellule de données qui
sert en réalité d'en-tête doit donc être requalifiée en TH — ce qui ne pose
aucun problème, les différences visuelles entre TD et TH n'ayant pas de sens
pour un lecteur d'écran.

Ce module fournit la lecture de la grille d'un tableau, la requalification
des cellules, et la pose des attributs Scope. Les tableaux complexes (cellules
fusionnées, en-têtes multiples) demandent RowSpan, ColSpan et Headers : voir
definir_etendue et associer_entetes.
"""

import pikepdf
from pikepdf import Name, Dictionary, Array

from . import contenu


SCOPES = ("Column", "Row", "Both")


class TableauError(Exception):
    """Erreur lors de la manipulation d'un tableau."""


def _role(element) -> str:
    try:
        return str(element.get("/S") or "").lstrip("/")
    except Exception:
        return ""


def _enfants(element):
    """Enfants directs d'un élément de structure, en objets vivants."""
    resultat = []
    try:
        k = element.get("/K")
    except Exception:
        return resultat
    if k is None:
        return resultat
    if isinstance(k, pikepdf.Array):
        for i in range(len(k)):
            e = k[i]
            if isinstance(e, pikepdf.Dictionary):
                resultat.append(e)
    elif isinstance(k, pikepdf.Dictionary):
        resultat.append(k)
    return resultat


def lire_grille(element_table) -> list:
    """
    Lit la grille d'un tableau : liste de lignes, chaque ligne étant une liste
    de cellules (objets de structure).

    Traverse les groupes THead / TBody / TFoot, qui peuvent s'intercaler
    entre le Table et ses TR.
    """
    lignes = []

    def collecter_tr(element):
        for enfant in _enfants(element):
            r = _role(enfant)
            if r == "TR":
                cellules = [c for c in _enfants(enfant)
                            if _role(c) in ("TH", "TD")]
                lignes.append(cellules)
            elif r in ("THead", "TBody", "TFoot"):
                collecter_tr(enfant)

    collecter_tr(element_table)
    return lignes


def decrire_tableau(element_table) -> dict:
    """
    Décrit un tableau : dimensions, répartition des cellules, anomalies.

    Renvoie {'lignes': n, 'colonnes': n, 'nb_th': n, 'nb_td': n,
             'th_sans_scope': n, 'irregulier': bool, 'grille': [...]}.
    """
    grille = lire_grille(element_table)
    nb_th = nb_td = th_sans_scope = 0
    colonnes = set(largeurs(element_table))

    for ligne in grille:
        for cellule in ligne:
            if _role(cellule) == "TH":
                nb_th += 1
                if not lire_scope(cellule):
                    th_sans_scope += 1
            else:
                nb_td += 1

    return {
        "lignes": len(grille),
        "colonnes": max(colonnes, default=0),
        "nb_th": nb_th,
        "nb_td": nb_td,
        "th_sans_scope": th_sans_scope,
        # Un tableau dont les lignes n'ont pas toutes le même nombre de
        # colonnes a probablement des fusions non déclarées : la correction
        # automatique n'est alors pas fiable.
        "irregulier": len(colonnes) > 1,
        "grille": grille,
    }


# ------------------------------------------------------------------- Scope

def lire_scope(cellule) -> str:
    """Renvoie le Scope d'une cellule (Column, Row, Both) ou '' si absent."""
    try:
        a = cellule.get("/A")
    except Exception:
        return ""
    if a is None:
        return ""
    # /A peut être un dictionnaire d'attributs ou un tableau de dictionnaires.
    candidats = []
    if isinstance(a, pikepdf.Array):
        for i in range(len(a)):
            if isinstance(a[i], pikepdf.Dictionary):
                candidats.append(a[i])
    elif isinstance(a, pikepdf.Dictionary):
        candidats.append(a)
    for d in candidats:
        s = d.get("/Scope")
        if s is not None:
            return str(s).lstrip("/")
    return ""


def definir_scope(pdf, cellule, scope: str) -> None:
    """
    Pose l'attribut Scope sur une cellule d'en-tête.

    Le Scope n'ayant de sens que sur un TH, la cellule est requalifiée en TH
    si ce n'est pas déjà le cas.
    """
    if scope not in SCOPES:
        raise ValueError(
            f"Scope invalide : « {scope} ». Valeurs possibles : "
            + ", ".join(SCOPES)
        )
    # Le Scope ne s'applique qu'aux TH.
    if _role(cellule) != "TH":
        cellule.S = Name.TH

    definir_attribut(pdf, cellule, "/Scope", Name("/" + scope))


def _dicos_attributs(cellule) -> list:
    a = cellule.get("/A")
    if isinstance(a, pikepdf.Dictionary):
        return [a]
    if isinstance(a, pikepdf.Array):
        return [d for d in a if isinstance(d, pikepdf.Dictionary)]
    return []


def lire_attribut(cellule, cle):
    """Valeur d'un attribut de tableau (RowSpan, Headers…), ou None."""
    for d in _dicos_attributs(cellule):
        if d.get(cle) is not None:
            return d[cle]
    return None


def definir_attribut(pdf, cellule, cle: str, valeur) -> None:
    """Écrit un attribut de tableau, ou l'efface si valeur vaut None."""
    for d in _dicos_attributs(cellule):
        if cle in d:
            del d[cle]
    if valeur is None:
        return
    dico = next((d for d in _dicos_attributs(cellule)
                 if contenu.nom(d.get("/O")) == "Table"), None)
    if dico is None:
        dico = pdf.make_indirect(Dictionary(O=Name.Table))
        attributs = cellule.get("/A")
        if attributs is None:
            cellule.A = dico
        elif isinstance(attributs, pikepdf.Array):
            attributs.append(dico)
        else:
            cellule.A = Array([attributs, dico])
    dico[cle] = valeur


# ------------------------------------------- cellules fusionnées, Headers

def lire_etendue(cellule) -> tuple:
    """(lignes, colonnes) couvertes par la cellule."""
    def entier(cle):
        try:
            return min(max(int(lire_attribut(cellule, cle) or 1), 1), 1000)
        except (TypeError, ValueError):
            return 1
    return entier("/RowSpan"), entier("/ColSpan")


def definir_etendue(pdf, cellule, lignes: int, colonnes: int) -> None:
    for cle, n in (("/RowSpan", lignes), ("/ColSpan", colonnes)):
        definir_attribut(pdf, cellule, cle, n if n > 1 else None)


def grille_logique(element_table) -> list:
    """
    Place réelle de chaque cellule, fusions comprises :
    [(ligne, colonne, lignes couvertes, colonnes couvertes, cellule)].
    """
    occupees: set = set()
    resultat = []
    for i, ligne in enumerate(lire_grille(element_table)):
        colonne = 0
        for cellule in ligne:
            while (i, colonne) in occupees:
                colonne += 1
            haut, large = lire_etendue(cellule)
            occupees |= {(i + a, colonne + b)
                         for a in range(haut) for b in range(large)}
            resultat.append((i, colonne, haut, large, cellule))
            colonne += large
    return resultat


def largeurs(element_table) -> list:
    """Nombre de colonnes de chaque ligne, fusions comprises."""
    grille = grille_logique(element_table)
    return [sum(large for i, _, haut, large, _ in grille
                if i <= ligne < i + haut)
            for ligne in range(len(lire_grille(element_table)))]


def associer_entetes(pdf, element_table) -> int:
    """
    Écrit sur chaque donnée la liste de ses en-têtes (Headers), d'après la
    portée et la place des en-têtes. C'est ce qu'il faut à un tableau complexe.
    Renvoie le nombre de cellules reliées.
    """
    grille = grille_logique(element_table)
    entetes = [g for g in grille if _role(g[4]) == "TH"]
    if not entetes:
        raise TableauError("Ce tableau n'a aucun en-tête (TH).")
    if any(not lire_scope(g[4]) for g in entetes):
        raise TableauError("Donnez d'abord une portée à chaque en-tête.")
    reliees = 0
    for i, j, haut, large, cellule in grille:
        if _role(cellule) != "TD":
            continue
        cles = []
        for a, b, h, w, th in entetes:
            portee = lire_scope(th)
            colonne = portee in ("Column", "Both") and a < i \
                and b < j + large and j < b + w
            rangee = portee in ("Row", "Both") and b < j \
                and a < i + haut and i < a + h
            if colonne or rangee:
                cles.append(_identifiant(pdf, th))
        definir_attribut(pdf, cellule, "/Headers", Array(
            [pikepdf.String(c) for c in cles]) if cles else None)
        reliees += bool(cles)
    return reliees


def _identifiant(pdf, element) -> str:
    """L'identifiant de l'élément, créé et inscrit s'il n'en a pas."""
    if element.get("/ID") is None:
        element.ID = pikepdf.String(f"tw-{element.objgen[0]}")
    cle = str(element.ID)
    racine = pdf.Root.StructTreeRoot
    if "/IDTree" not in racine:
        racine.IDTree = pdf.make_indirect(Dictionary(Names=Array([])))
    noms = pikepdf.NameTree(racine.IDTree)
    if cle in noms and noms[cle].objgen != element.objgen:
        element.ID = pikepdf.String(f"{cle}-{element.objgen[0]}")
        cle = str(element.ID)
    noms[cle] = element
    return cle


def retirer_scope(cellule) -> None:
    """Retire l'attribut Scope d'une cellule, s'il existe."""
    for d in _dicos_attributs(cellule):
        if "/Scope" in d:
            del d["/Scope"]


# ------------------------------------------------- requalification TD -> TH

def definir_role_cellule(cellule, role: str) -> None:
    """Change le rôle d'une cellule (TH ou TD)."""
    if role not in ("TH", "TD"):
        raise ValueError("Le rôle d'une cellule doit être TH ou TD.")
    cellule.S = Name("/" + role)


# --------------------------------------------------- correction automatique

def proposer_corrections(element_table) -> dict:
    """
    Propose une correction pour un tableau simple, sans l'appliquer.

    Convention retenue, alignée sur les valeurs implicites de PDF 2.0 :
      - la cellule en haut à gauche, si elle est en-tête, a le scope « Both » ;
      - les autres cellules de la première ligne : « Column » ;
      - les autres cellules de la première colonne : « Row ».

    Renvoie {'applicable': bool, 'raison': str, 'actions': [...]} où chaque
    action est un dict {'cellule': obj, 'role': 'TH', 'scope': 'Column'}.
    """
    infos = decrire_tableau(element_table)
    grille = infos["grille"]

    if not grille:
        return {"applicable": False,
                "raison": "Aucune ligne (TR) trouvée dans ce tableau.",
                "actions": []}

    if infos["irregulier"]:
        return {
            "applicable": False,
            "raison": ("Les lignes de ce tableau n'ont pas toutes le même "
                       "nombre de cellules : il comporte probablement des "
                       "cellules fusionnées. La correction automatique "
                       "risquerait d'associer les mauvaises cellules ; "
                       "corrigez-le cellule par cellule."),
            "actions": [],
        }

    actions = []

    # Première ligne : en-têtes de colonnes.
    premiere = grille[0]
    for index, cellule in enumerate(premiere):
        scope = "Both" if index == 0 and len(grille) > 1 else "Column"
        actions.append({"cellule": cellule, "role": "TH", "scope": scope})

    # Première colonne des lignes suivantes : en-têtes de lignes.
    # On ne propose cette requalification que si la première colonne semble
    # bien contenir des en-têtes (au moins un TH déjà présent), pour éviter
    # de transformer à tort des données en en-têtes.
    premiere_colonne_est_entete = any(
        _role(ligne[0]) == "TH" for ligne in grille[1:] if ligne
    )
    if premiere_colonne_est_entete:
        for ligne in grille[1:]:
            if ligne:
                actions.append({"cellule": ligne[0], "role": "TH",
                                "scope": "Row"})

    return {"applicable": True, "raison": "", "actions": actions}


def appliquer_corrections(pdf, actions) -> int:
    """Applique une liste d'actions produite par proposer_corrections()."""
    n = 0
    for action in actions:
        cellule = action["cellule"]
        definir_role_cellule(cellule, action.get("role", "TH"))
        definir_scope(pdf, cellule, action["scope"])
        n += 1
    return n


def texte_par_mcid(pdf, page) -> dict:
    """
    Texte affiché pour chaque séquence marquée d'une page : {mcid: texte}.

    Sans cela, une cellule dont le contenu est dans le flux de la page (et non
    dans un ActualText) apparaîtrait vide, et l'auditeur ne pourrait pas
    décider quelle portée lui attribuer.
    """
    index = contenu.index_des_pages(pdf).get(page.obj.objgen)
    return {mcid: texte
            for (p, mcid), texte in contenu.textes_marques(pdf).items()
            if p == index}


def textes_cellules(pdf, grille, textes: dict) -> dict:
    """
    {numéro d'objet de la cellule: texte affiché}. textes vient de
    contenu.textes_marques. Vaut pour un tableau sur plusieurs pages et pour
    des cellules qui contiennent elles-mêmes des paragraphes.
    """
    index = contenu.index_des_pages(pdf)
    resultat = {}
    for ligne in grille:
        for cellule in ligne:
            if cellule.is_indirect:
                page = contenu.page_heritee(cellule, index)
                resultat[cellule.objgen] = " ".join(
                    t for genre, p, mcid
                    in contenu.contenu_structure(cellule, index, page)
                    if genre == "mcid" and (t := textes.get((p, mcid))))
    return resultat


def texte_cellule(cellule, textes_page: dict = None) -> str:
    """
    Libellé lisible d'une cellule : ActualText ou Alt s'ils existent, sinon
    le texte réellement affiché, retrouvé par la cellule ou par le MCID.
    """
    for cle in ("/ActualText", "/Alt"):
        v = cellule.get(cle)
        if v is not None:
            return str(v)
    if textes_page and cellule.is_indirect and cellule.objgen in textes_page:
        return textes_page[cellule.objgen]
    if textes_page:
        k = cellule.get("/K")
        # Cas simple : /K est directement un MCID.
        try:
            return textes_page.get(int(k), "")
        except (TypeError, ValueError):
            pass
        # Cas d'un tableau de MCID : on concatène.
        if isinstance(k, pikepdf.Array):
            bouts = []
            for i in range(len(k)):
                try:
                    bouts.append(textes_page.get(int(k[i]), ""))
                except (TypeError, ValueError):
                    continue
            return " ".join(b for b in bouts if b)
    return ""


def verifier_coherence(element_table, textes_page: dict = None) -> list:
    """
    Repère les incohérences dans le balisage d'un tableau.

    Corriger un tableau cellule par cellule fait perdre la vue d'ensemble :
    on peut déclarer un en-tête au milieu des données, ou donner à une
    cellule d'angle une portée qui ne couvre qu'une direction. Ces erreurs
    sont difficiles à voir en parcourant une liste linéairement, alors
    qu'elles sautent aux yeux sur une grille.

    Cette fonction sert de garde-fou : elle signale, elle ne corrige pas.
    Chaque anomalie est un dict :
      {'niveau': 'erreur'|'a_verifier', 'position': 'L2 C3',
       'texte': '…', 'message': '…', 'cellule': obj}
    """
    anomalies = []
    grille = lire_grille(element_table)
    if not grille:
        return anomalies

    def libelle(cellule):
        return texte_cellule(cellule, textes_page or {})

    def pos(i, j):
        return f"L{i + 1} C{j + 1}"

    nb_th = sum(1 for ligne in grille for c in ligne if _role(c) == "TH")
    if nb_th == 0:
        anomalies.append({
            "niveau": "erreur", "position": "", "texte": "",
            "message": ("Ce tableau ne contient aucune cellule d'en-tête. "
                        "Les valeurs ne peuvent être rattachées à rien : un "
                        "lecteur d'écran les annoncera sans contexte."),
            "cellule": None,
        })

    for i, ligne in enumerate(grille):
        for j, cellule in enumerate(ligne):
            role = _role(cellule)
            scope = lire_scope(cellule)
            texte = libelle(cellule)
            position = pos(i, j)

            # 1. Une portée n'a de sens que sur un en-tête.
            if role != "TH" and scope:
                anomalies.append({
                    "niveau": "erreur", "position": position,
                    "texte": texte, "cellule": cellule,
                    "message": ("Cette cellule de données porte une portée, "
                                "ce qui n'a pas de sens : la portée ne "
                                "s'applique qu'aux en-têtes."),
                })
                continue

            if role != "TH":
                continue

            # 2. Un en-tête doit avoir une portée (exigence PDF/UA).
            if not scope:
                anomalies.append({
                    "niveau": "erreur", "position": position,
                    "texte": texte, "cellule": cellule,
                    "message": ("En-tête sans portée. PDF/UA exige une portée "
                                "sur chaque en-tête : Column, Row ou Both."),
                })

            en_premiere_ligne = (i == 0)
            en_premiere_colonne = (j == 0)

            # 3. Le coin haut-gauche gouverne souvent les deux directions.
            if en_premiere_ligne and en_premiere_colonne and scope \
                    and scope != "Both" and len(grille) > 1 \
                    and len(grille[0]) > 1:
                # Signalé seulement si la première colonne contient d'autres
                # en-têtes : sinon « Column » est parfaitement correct.
                autres_th_colonne = any(
                    len(l) > 0 and _role(l[0]) == "TH" for l in grille[1:])
                if autres_th_colonne and scope != "Both":
                    anomalies.append({
                        "niveau": "a_verifier", "position": position,
                        "texte": texte, "cellule": cellule,
                        "message": ("Cette cellule d'angle chapeaute à la fois "
                                    "sa ligne et sa colonne : la portée "
                                    f"« Both » conviendrait mieux que "
                                    f"« {scope} »."),
                    })

            # 4. En-tête de première ligne avec une portée de ligne.
            elif en_premiere_ligne and scope == "Row":
                anomalies.append({
                    "niveau": "a_verifier", "position": position,
                    "texte": texte, "cellule": cellule,
                    "message": ("En-tête situé en première ligne mais de "
                                "portée « Row » : un intitulé placé en haut "
                                "gouverne normalement sa colonne."),
                })

            # 5. En-tête de première colonne avec une portée de colonne.
            elif en_premiere_colonne and not en_premiere_ligne \
                    and scope == "Column":
                anomalies.append({
                    "niveau": "a_verifier", "position": position,
                    "texte": texte, "cellule": cellule,
                    "message": ("En-tête situé en première colonne mais de "
                                "portée « Column » : un intitulé placé à "
                                "gauche gouverne normalement sa ligne."),
                })

            # 6. En-tête isolé au milieu des données : très suspect.
            elif not en_premiere_ligne and not en_premiere_colonne:
                anomalies.append({
                    "niveau": "a_verifier", "position": position,
                    "texte": texte, "cellule": cellule,
                    "message": ("En-tête situé au milieu des données, ni en "
                                "première ligne ni en première colonne. "
                                "S'agit-il vraiment d'un intitulé, ou d'une "
                                "valeur déclarée en-tête par erreur ?"),
                })

    # 7. Deux en-têtes concurrents dans une même colonne.
    if grille:
        nb_colonnes = max(len(l) for l in grille)
        for j in range(nb_colonnes):
            entetes = [(i, l[j]) for i, l in enumerate(grille)
                       if len(l) > j and _role(l[j]) == "TH"
                       and lire_scope(l[j]) in ("Column", "Both")]
            if len(entetes) > 1:
                # Le premier est légitime ; les suivants sont douteux.
                for i, cellule in entetes[1:]:
                    anomalies.append({
                        "niveau": "a_verifier", "position": pos(i, j),
                        "texte": libelle(cellule), "cellule": cellule,
                        "message": ("Cette colonne a déjà un en-tête plus "
                                    "haut. Deux en-têtes de colonne "
                                    "concurrents rendent la lecture "
                                    "ambiguë."),
                    })

    return anomalies


def trouver_tableaux(racine) -> list:
    """
    Repère les nœuds de type Table dans l'arbre TagWright.
    Renvoie une liste de NoeudStructure.
    """
    trouves = []

    def parcourir(n):
        if getattr(n, "role", "") == "Table":
            trouves.append(n)
        for e in getattr(n, "enfants", []):
            parcourir(e)

    parcourir(racine)
    return trouves
