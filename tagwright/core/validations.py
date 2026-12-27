"""
Jugements de l'auditeur.

L'auditeur se prononce sur trois sortes de choses :
  - un élément de l'arbre signalé « à vérifier » (clé : sa place, « 0/3/1 ») ;
  - une règle qui porte sur tout le document (clé : « regle:TIT-02 ») ;
  - un critère de la grille d'audit (clé : « critere:1.3 »).

Chaque jugement garde son auteur, sa date et un commentaire. Il est écrit dans
un FICHIER COMPAGNON, à côté du PDF, qui reste ainsi propre :
    catalogue.pdf  ->  catalogue.tagwright.json

Un jugement porte sur un état précis du document. Si le PDF a été modifié
ailleurs, ou si son balisage a été refait, le jugement est gardé mais marqué
« à revoir » : il ne compte plus tant que l'auditeur ne l'a pas confirmé.
"""

import copy
import hashlib
import json
import os
import tempfile
from datetime import datetime

CONFORME = "conforme"
NON_CONFORME = "non conforme"
NON_APPLICABLE = "non applicable"
VERDICTS = (CONFORME, NON_CONFORME, NON_APPLICABLE)


def chemin_compagnon(chemin_pdf: str) -> str:
    """catalogue.pdf -> catalogue.tagwright.json"""
    racine, _ = os.path.splitext(chemin_pdf)
    return racine + ".tagwright.json"


def cle_noeud(noeud) -> str | None:
    """
    Identifiant d'un nœud : sa position dans l'arbre, et non son numéro
    d'objet, qui peut changer quand le fichier est réécrit.
    """
    return getattr(noeud, "_chemin", None)


def _empreinte(chemin: str) -> str:
    try:
        with open(chemin, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    except OSError:
        return ""


class Validations:
    """Les jugements portés sur un document, et leur historique."""

    def __init__(self):
        self.auditeur = ""
        self.historique: list = []
        self._jugements: dict = {}
        self.fichier_modifie = False     # PDF changé depuis les jugements

    # ------------------------------------------------------- jugements
    def jugement(self, cle):
        """Le jugement porté, même s'il est à revoir, ou None."""
        return self._jugements.get(cle)

    def verdict(self, cle):
        """CONFORME, NON_CONFORME, NON_APPLICABLE, ou None."""
        j = self._jugements.get(cle)
        return j["verdict"] if j and not j.get("a_revoir") else None

    def juger(self, cle: str, verdict: str | None,
              commentaire: str = "") -> None:
        """Enregistre un jugement, ou le retire si verdict vaut None."""
        if verdict is not None and verdict not in VERDICTS:
            raise ValueError(f"Verdict inconnu : {verdict}")
        if verdict is None and cle not in self._jugements:
            return
        entree = {
            "verdict": verdict,
            "auditeur": self.auditeur,
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
            "commentaire": commentaire.strip(),
        }
        self.historique.append({"cle": cle, **entree})
        if verdict is None:
            del self._jugements[cle]
        else:
            self._jugements[cle] = entree

    def est_valide(self, noeud) -> bool:
        cle = cle_noeud(noeud)
        return bool(cle) and self.verdict(cle) in (CONFORME, NON_APPLICABLE)

    def regle_validee(self, identifiant: str) -> bool:
        return self.verdict(f"regle:{identifiant}") in (CONFORME,
                                                        NON_APPLICABLE)

    def definir(self, noeud, valide: bool) -> None:
        cle = cle_noeud(noeud)
        if cle:
            self.juger(cle, CONFORME if valide else None)

    def nombre(self) -> int:
        return sum(1 for cle in self._jugements if self.verdict(cle))

    # -------------------------------------------- suivi du document
    def copie(self) -> dict:
        return copy.deepcopy(self._jugements)

    def remplacer(self, jugements: dict) -> None:
        self._jugements = copy.deepcopy(jugements)

    def deplacer(self, places: dict) -> None:
        """
        Le balisage a été refait. places : {ancienne place: nouvelle} pour les
        éléments validés qui existent encore. Les jugements sur le document
        entier sont à revoir.
        """
        nouveaux = {}
        for cle, j in self._jugements.items():
            if ":" in cle:
                nouveaux[cle] = {**j, "a_revoir": True}
            elif cle in places:
                nouveaux[places[cle]] = j
        self._jugements = nouveaux

    # ---------------------------------------------------- persistance
    def charger(self, chemin_pdf: str) -> None:
        """Lit le fichier compagnon, s'il existe."""
        self._jugements, self.historique = {}, []
        self.fichier_modifie = False
        try:
            with open(chemin_compagnon(chemin_pdf), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for cle in _liste(data.get("validees")):       # ancien format
            if isinstance(cle, str):
                self._jugements[cle] = {"verdict": CONFORME, "auditeur": "",
                                        "date": "", "commentaire": ""}
        jugements = data.get("jugements")
        if isinstance(jugements, dict):
            for cle, j in jugements.items():
                if isinstance(j, dict) and j.get("verdict") in VERDICTS:
                    self._jugements[cle] = {
                        **{k: str(j.get(k) or "") for k in
                           ("verdict", "auditeur", "date", "commentaire")},
                        **({"a_revoir": True} if j.get("a_revoir") else {})}
        self.historique = [h for h in _liste(data.get("historique"))
                           if isinstance(h, dict)]
        attendue = data.get("empreinte")
        if attendue and attendue != _empreinte(chemin_pdf):
            self.fichier_modifie = bool(self._jugements)
            for j in self._jugements.values():
                j["a_revoir"] = True

    def enregistrer(self, chemin_pdf: str) -> None:
        """Écrit le fichier compagnon, d'un seul coup."""
        destination = chemin_compagnon(chemin_pdf)
        if not self._jugements and not self.historique \
                and not os.path.exists(destination):
            return
        data = {
            "format": "tagwright-validations-2",
            "pdf": os.path.basename(chemin_pdf),
            "empreinte": _empreinte(chemin_pdf),
            "jugements": dict(sorted(self._jugements.items())),
            "historique": self.historique,
        }
        fd, tmp = tempfile.mkstemp(prefix=".tagwright-", suffix=".tmp",
                                   dir=os.path.dirname(destination) or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, destination)
        except BaseException:
            os.remove(tmp)
            raise


def _liste(valeur) -> list:
    return valeur if isinstance(valeur, list) else []
