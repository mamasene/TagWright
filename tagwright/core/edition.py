"""
Édition de l'arbre de structure (Phase 4, « édition facile »).

Modifie des éléments DÉJÀ présents dans le StructTreeRoot :
  - définir / effacer le texte alternatif (/Alt) d'une figure
  - changer le rôle (/S) d'un élément
  - marquer un élément comme artefact (décoratif)

On agit sur l'objet pikepdf réel référencé par NoeudStructure._obj.
Les modifications se font EN MÉMOIRE ; le document n'est écrit sur disque
que lors d'une sauvegarde explicite (Document.enregistrer_sous / ecraser).

Aucune dépendance à l'interface.
"""

from pikepdf import Name, String

from .balisage import BalisageError, rendre_decoratif
from .rolemap import lire_role_map
from .structure import NoeudStructure


# Rôles que l'on autorise à choisir dans l'interface.
ROLES_AUTORISES = [
    "Document", "Part", "Sect", "Art", "Div",
    "H1", "H2", "H3", "H4", "H5", "H6",
    "P", "L", "LI", "Lbl", "LBody",
    "Table", "TR", "TH", "TD", "THead", "TBody",
    "Figure", "Caption", "Link", "Note", "Reference",
    "BlockQuote", "Quote", "Code",
]


class EditionError(Exception):
    pass


def est_image(noeud: NoeudStructure, role: str | None = None) -> bool:
    """
    Vrai si l'élément est une image, donc s'il attend un texte alternatif. Un
    rôle personnalisé relié à Figure compte. role : rôle envisagé, s'il diffère
    du rôle actuel.
    """
    role = role or noeud.role
    role_map = lire_role_map(noeud._pdf) if noeud._pdf is not None else {}  # type: ignore[arg-type]
    vus: set = set()
    while role != "Figure" and role in role_map and role not in vus:
        vus.add(role)
        role = role_map[role]
    return role == "Figure"


def definir_alt(noeud: NoeudStructure, texte: str) -> None:
    """
    Définit le texte alternatif d'un élément. Une chaîne vide efface le /Alt.

    Met à jour l'objet PDF réel, le NoeudStructure, ET recalcule les
    problèmes du nœud pour que l'interface reflète immédiatement le résultat.
    """
    obj = _exiger_obj(noeud)
    texte = (texte or "").strip()
    if texte:
        obj.Alt = String(texte)
        noeud.alt = texte
    else:
        if "/Alt" in obj:
            del obj.Alt
        noeud.alt = None
    recalculer_problemes_noeud(noeud)


def recalculer_problemes_noeud(noeud: NoeudStructure) -> None:
    """
    Réévalue les problèmes propres à CE nœud après une édition.

    Centralisé ici pour que moteur et interface partagent la même logique.
    Ne couvre que les problèmes locaux (sur le nœud lui-même), pas les
    problèmes de hiérarchie globale (titres), qui dépendent du document entier.
    """
    noeud.problemes = []
    if noeud.role == "Figure" and not (noeud.alt and noeud.alt.strip()):
        noeud.problemes.append("Image sans texte alternatif")


def changer_role(noeud: NoeudStructure, nouveau_role: str) -> None:
    """Change le rôle (/S) d'un élément."""
    obj = _exiger_obj(noeud)
    nouveau_role = (nouveau_role or "").strip()
    if nouveau_role not in ROLES_AUTORISES:
        raise EditionError(f"Rôle non autorisé : {nouveau_role}")
    obj.S = Name("/" + nouveau_role)
    noeud.role = nouveau_role
    recalculer_problemes_noeud(noeud)


def marquer_artefact(noeud: NoeudStructure) -> None:
    """
    Déclare un élément décoratif : son contenu devient un artefact dans la
    page, et l'élément sort de l'arbre. Il faut ensuite relire la structure.
    """
    try:
        rendre_decoratif(noeud._pdf, _exiger_obj(noeud))  # type: ignore[arg-type]
    except BalisageError as e:
        raise EditionError(str(e)) from e


def _exiger_obj(noeud):
    """
    Retourne l'objet pikepdf VIVANT à éditer.

    IMPORTANT : on récupère l'objet via pdf.get_object(objgen) plutôt que via
    la référence noeud._obj obtenue lors du parcours de l'arbre. Raison : en
    itérant sur l'arbre de structure, pikepdf peut renvoyer des COPIES
    détachées d'objets imbriqués ; modifier une copie ne se propage pas à la
    sauvegarde. get_object(objgen) renvoie la référence canonique que pikepdf
    sérialisera réellement. C'est ce qui garantit que les textes alternatifs
    sont bien écrits dans le fichier enregistré.
    """
    pdf = getattr(noeud, "_pdf", None)
    objgen = getattr(noeud, "_objgen", None)
    if pdf is not None and objgen is not None:
        try:
            return pdf.get_object(objgen)
        except Exception:
            pass
    # Repli : la référence directe (cas des objets de premier niveau, ou si
    # get_object échoue).
    obj = getattr(noeud, "_obj", None)
    if obj is None:
        raise EditionError(
            "Cet élément ne peut pas être édité (pas d'objet PDF associé)."
        )
    return obj
