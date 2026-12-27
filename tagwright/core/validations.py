"""
Validations de l'auditeur (Phase 4+).

Quand TagWright signale un point « à vérifier » (ex. un texte alternatif
ajouté dont il faut confirmer la pertinence), l'auditeur peut le marquer
comme VALIDÉ. Cette validation est SON jugement, pas une propriété du PDF.

On la stocke donc dans un FICHIER COMPAGNON, à côté du PDF :
    catalogue.pdf  ->  catalogue.tagwright.json

Avantages : le PDF reste propre (on n'y écrit pas de notes d'audit), les
validations sont archivables/partageables séparément, et ça prépare un
futur rapport d'audit exportable.

Chaque élément est identifié par son numéro d'objet PDF (objgen), stable
dans le fichier, ce qui permet de retrouver les validations à la réouverture.
"""

import os
import json


def chemin_compagnon(chemin_pdf: str) -> str:
    """catalogue.pdf -> catalogue.tagwright.json"""
    racine, _ = os.path.splitext(chemin_pdf)
    return racine + ".tagwright.json"


def cle_noeud(noeud) -> str | None:
    """
    Identifiant stable d'un nœud, basé sur sa POSITION dans l'arbre
    (le chemin depuis la racine), et non sur le numéro d'objet PDF.

    Pourquoi : les numéros d'objet (objgen) peuvent changer quand pikepdf
    réécrit le fichier. La position dans l'arbre de structure, elle, reste
    stable tant qu'on n'ajoute/supprime pas d'éléments — ce qui est le cas
    en « édition facile » (on modifie alt/rôle, on ne déplace rien).

    La clé est calculée et stockée sur le nœud au moment de la lecture
    (champ _chemin). Voir structure.lire_structure.
    """
    return getattr(noeud, "_chemin", None)


class Validations:
    """
    Gère l'ensemble des validations d'un document, et leur persistance.
    """

    def __init__(self):
        self._validees = set()   # ensemble de clés de nœuds validés

    # ---------------------------------------------------------- état
    def est_valide(self, noeud) -> bool:
        cle = cle_noeud(noeud)
        return cle is not None and cle in self._validees

    def definir(self, noeud, valide: bool) -> None:
        cle = cle_noeud(noeud)
        if cle is None:
            return
        if valide:
            self._validees.add(cle)
        else:
            self._validees.discard(cle)

    def copie(self) -> set:
        return set(self._validees)

    def remplacer(self, cles) -> None:
        self._validees = set(cles)

    def nombre(self) -> int:
        return len(self._validees)

    # ---------------------------------------------------- persistance
    def charger(self, chemin_pdf: str) -> None:
        """Charge les validations depuis le fichier compagnon, s'il existe."""
        self._validees = set()
        comp = chemin_compagnon(chemin_pdf)
        if not os.path.isfile(comp):
            return
        try:
            with open(comp, encoding="utf-8") as f:
                data = json.load(f)
            self._validees = set(data.get("validees", []))
        except Exception:
            # Fichier corrompu ou illisible : on repart d'un état vide
            # plutôt que de planter.
            self._validees = set()

    def enregistrer(self, chemin_pdf: str) -> None:
        """Écrit les validations dans le fichier compagnon."""
        comp = chemin_compagnon(chemin_pdf)
        data = {
            "format": "tagwright-validations-1",
            "pdf": os.path.basename(chemin_pdf),
            "validees": sorted(self._validees),
        }
        try:
            with open(comp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            # On ne bloque pas le travail si l'écriture échoue ; l'appelant
            # peut décider d'avertir.
            raise
