"""
TagWright depuis Python, sans interface.

    from tagwright import api

    audit = api.auditer("rapport.pdf", verapdf=True)
    print(len(audit.erreurs), audit.donnees["couverture"].phrase)
    audit.enregistrer("rapport.html")

    r = api.corriger("rapport.pdf", "corrige.pdf", langue="fr-FR",
                     operations=["balisage", "liens"])
    for action in r.actions:
        print(action.etat, action.detail)

    bilan = api.traiter_dossier("documents", "resultats")

Les documents ne quittent pas l'ordinateur. L'original n'est jamais modifié.
DocumentError est levée quand un document ne peut pas être lu ou écrit.
"""

import json
import os
from dataclasses import dataclass, field

from .core import rapport_audit
from .core import verapdf as _verapdf
from .core.correction import OPERATIONS, Action
from .core.correction import corriger as _corriger
from .core.document import Document, DocumentError
from .core.structure import lire_structure

__all__ = ["Action", "Audit", "Correction", "DocumentError", "OPERATIONS",
           "auditer", "corriger", "traiter_dossier"]


@dataclass
class Audit:
    """
    Le résultat d'un audit. donnees contient tout ce que dit le rapport.
    verapdf_erreur explique pourquoi une validation demandée a échoué.
    """
    donnees: dict
    verapdf_erreur: str = ""

    @property
    def erreurs(self) -> list:
        """Défauts certains."""
        return self.donnees["erreurs"]

    @property
    def a_verifier(self) -> list:
        """Situations repérées, à trancher par une personne."""
        return self.donnees["a_verifier"]

    def en_dict(self) -> dict:
        """Les données du format JSON tagwright-audit-1."""
        return json.loads(rapport_audit.generer_json(self.donnees))

    def enregistrer(self, chemin: str) -> str:
        """HTML, Markdown, CSV ou JSON, selon l'extension."""
        return rapport_audit.enregistrer(self.donnees, chemin)


@dataclass
class Correction:
    sortie: str
    actions: list
    avant: Audit
    apres: Audit
    avertissements: list = field(default_factory=list)


def _auditer(doc, rap=None) -> Audit:
    erreur = rap.erreur if rap is not None else ""
    if erreur:
        rap = None
    try:
        analyse, textes = doc.analyse(), doc.textes()
    except Exception:
        # Les règles qui lisent les pages seront « non testées ».
        analyse, textes = None, {}
    try:
        contrastes = doc.contrastes() if analyse else None
    except Exception:
        contrastes = None
    rapport = lire_structure(doc._pdf, doc.validations, textes, analyse, rap,
                             contrastes)
    return Audit(rapport_audit.rassembler_donnees(
        doc, rapport, rap, doc.validations), erreur)


def auditer(chemin: str, verapdf: bool = False, delai: int = 600) -> Audit:
    """
    Audite un PDF. Les jugements déjà donnés dans TagWright sont repris.

    verapdf : valider aussi avec veraPDF, pendant delai secondes au plus. Lève
    VeraPDFIndisponible s'il n'est pas installé.
    """
    doc = Document()
    doc.ouvrir(chemin)
    try:
        return _auditer(doc, _verapdf.valider(chemin, timeout=delai)
                        if verapdf else None)
    finally:
        doc.fermer()


def corriger(chemin: str, sortie: str, operations=(), langue: str = "",
             titre: str = "", remplacer: bool = False) -> Correction:
    """
    Écrit une copie corrigée. Voir OPERATIONS pour ce qui repose sur une
    détection ; sans elles, seules les métadonnées sont complétées.
    """
    if os.path.exists(sortie):
        if os.path.samefile(chemin, sortie):
            raise DocumentError("La copie corrigée doit porter un autre nom "
                                "que l'original.")
        if not remplacer:
            raise DocumentError(f"Ce fichier existe déjà : {sortie}")
    doc = Document()
    doc.ouvrir(chemin)
    try:
        avant = _auditer(doc)
        actions = _corriger(doc, operations, langue, titre)
        avertissements = doc.enregistrer_sous(sortie)
        return Correction(sortie, actions, avant, _auditer(doc),
                          avertissements)
    finally:
        doc.fermer()


def traiter_dossier(dossier: str, sortie: str, **options) -> dict:
    """
    Audite tous les PDF d'un dossier et écrit un rapport pour chacun, plus un
    tableau de bord. Renvoie les données du format tagwright-lot-1.
    options : celles de lots.auditer.
    """
    from . import lots
    return lots.auditer([dossier], sortie=sortie, **options)
