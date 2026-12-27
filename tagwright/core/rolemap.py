"""
Gestion du RoleMap — correspondance des types de structure non standard
vers des types standard (clause 7.1 du Protocole Matterhorn / PDF/UA).

Dans l'arbre de structure d'un PDF, chaque élément a un type (son « rôle » :
Document, H1, P, Figure, Table…). La norme définit une liste de types
STANDARD. Un document peut utiliser des types personnalisés (non standard),
mais chacun doit alors être relié à un type standard équivalent via le
RoleMap, un dictionnaire situé à la racine de l'arbre de structure
(StructTreeRoot/RoleMap). Sinon, une technologie d'assistance ne sait pas
comment interpréter le type personnalisé.

Ce module permet de :
  - lister les types réellement utilisés dans un document ;
  - repérer ceux qui sont non standard ET non mappés (les fautifs) ;
  - lire et compléter le RoleMap.

Le choix de la correspondance (vers quel type standard mapper) relève du
jugement de l'auditeur : ce module fournit l'outillage, pas la décision.
"""

import pikepdf


# Types de structure standard définis par ISO 32000-1 (PDF 1.7), tels que
# repris par PDF/UA. Un type hors de cet ensemble doit être mappé.
TYPES_STANDARD = {
    # Groupements
    "Document", "Part", "Art", "Sect", "Div", "BlockQuote", "Caption",
    "TOC", "TOCI", "Index", "NonStruct", "Private",
    # Titres et paragraphes
    "H", "H1", "H2", "H3", "H4", "H5", "H6", "P",
    # Listes
    "L", "LI", "Lbl", "LBody",
    # Tableaux
    "Table", "TR", "TH", "TD", "THead", "TBody", "TFoot",
    # Contenu en ligne
    "Span", "Quote", "Note", "Reference", "BibEntry", "Code", "Link", "Annot",
    # Ruby / Warichu (annotations asiatiques)
    "Ruby", "RB", "RT", "RP", "Warichu", "WT", "WP",
    # Illustrations
    "Figure", "Formula", "Form",
}

# Suggestions de correspondance courantes (aide à la décision, non imposée).
SUGGESTIONS = {
    "Artifact": "P",       # souvent du contenu à requalifier ou à artefacter
    "Text": "P",
    "Textbox": "P",
    "Paragraph": "P",
    "Title": "H1",
    "Heading": "H1",
    "Subtitle": "H2",
    "Image": "Figure",
    "Picture": "Figure",
    "Graphic": "Figure",
    "List": "L",
    "ListItem": "LI",
    "Cell": "TD",
    "Header": "TH",
    "Hyperlink": "Link",
    "Caption": "Caption",
}


def lire_role_map(pdf: pikepdf.Pdf) -> dict:
    """Renvoie le RoleMap existant sous forme de dict {type: type_standard}."""
    resultat = {}
    try:
        sr = pdf.Root.StructTreeRoot
        rm = sr.get("/RoleMap")
        if isinstance(rm, pikepdf.Dictionary):
            for cle in rm.keys():
                nom = str(cle).lstrip("/")
                resultat[nom] = str(rm[cle]).lstrip("/")
    except Exception:
        pass
    return resultat


def resoudre(role: str, role_map: dict = None) -> str:
    """
    Type standard d'un rôle, en suivant le RoleMap. Le rôle lui-même s'il ne
    mène à aucun type standard.
    """
    courant, vus = role, set()
    while courant not in TYPES_STANDARD:
        if not role_map or courant in vus or courant not in role_map:
            return role
        vus.add(courant)
        courant = role_map[courant]
    return courant


def est_standard(role: str, role_map: dict = None) -> bool:
    """Vrai si le rôle est standard, directement ou par correspondance."""
    return resoudre(role, role_map) in TYPES_STANDARD


def definir_correspondance(pdf: pikepdf.Pdf, type_source: str,
                           type_standard: str) -> None:
    """
    Ajoute (ou met à jour) une correspondance type_source -> type_standard
    dans le RoleMap, en le créant s'il n'existe pas.
    """
    if type_standard not in TYPES_STANDARD:
        raise ValueError(
            f"« {type_standard} » n'est pas un type standard. La cible d'un "
            "mapping doit être un type standard reconnu."
        )
    sr = pdf.Root.StructTreeRoot
    rm = sr.get("/RoleMap")
    if not isinstance(rm, pikepdf.Dictionary):
        # Créer un RoleMap indirect.
        rm = pdf.make_indirect(pikepdf.Dictionary())
        sr.RoleMap = rm
    rm[pikepdf.Name("/" + type_source)] = pikepdf.Name("/" + type_standard)


def suggestion_pour(type_source: str) -> str:
    """
    Propose un type standard pour un type non standard donné (aide à la
    décision). Renvoie 'P' par défaut, valeur neutre la plus sûre.
    """
    return SUGGESTIONS.get(type_source, "P")


def types_non_mappes(racine, role_map: dict = None) -> dict:
    """
    Parcourt l'arbre (NoeudStructure) et renvoie les types non standard qui
    ne sont PAS (encore) mappés vers un type standard, avec leur nombre
    d'occurrences : {type: nb}. Ce sont les types à corriger pour la clause 7.1.

    On s'appuie sur l'arbre TagWright (et non sur un parcours pikepdf direct)
    pour éviter le piège des objets détachés.
    """
    role_map = role_map or {}
    compte = {}

    def parcourir(n):
        r = getattr(n, "role", None)
        # On ignore la racine artificielle "Document" ajoutée par la lecture.
        if r and not (r == "Document" and getattr(n, "_obj", None) is None):
            if not est_standard(r, role_map):
                compte[r] = compte.get(r, 0) + 1
        for e in getattr(n, "enfants", []):
            parcourir(e)

    parcourir(racine)
    return compte
