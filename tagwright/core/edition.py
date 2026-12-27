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

import pikepdf
from pikepdf import Name, String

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
    Marque un élément comme artefact (contenu décoratif, ignoré par les
    lecteurs d'écran). En pratique, pour la structure, on lui donne le rôle
    'Artifact'. Note : un vrai artefact se gère aussi au niveau du contenu de
    page ; ici on agit au niveau de l'élément de structure, ce qui suffit pour
    qu'il soit traité comme non significatif et retire l'exigence de /Alt.
    """
    obj = _exiger_obj(noeud)
    obj.S = Name.Artifact
    noeud.role = "Artifact"
    # Un artefact n'a pas besoin de texte alternatif.
    if "/Alt" in obj:
        del obj.Alt
    noeud.alt = None
    recalculer_problemes_noeud(noeud)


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
