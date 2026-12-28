"""
Grille d'audit : les 46 critères du RAPDF 1.1, et ce que TagWright en sait.

Pour chaque critère, trois sources se complètent :
  - une règle automatique peut PROUVER un défaut ;
  - le contenu du document peut rendre le critère sans objet ;
  - l'auditeur juge le reste.

Un défaut prouvé n'est jamais effacé par un jugement. À l'inverse, l'absence
de défaut automatique ne rend un critère conforme que si la machine le
contrôle entièrement.

RAPDF 1.1 : Service information et presse, Luxembourg, licence CC BY 3.0 LU.
"""

import functools
import json
import os
from dataclasses import dataclass, field

from . import regles
from .mots import accorder

_FICHIER = os.path.join(os.path.dirname(__file__), "referentiels",
                        "rapdf-1.1.json")


@dataclass
class Ligne:
    id: str
    texte: str
    niveau: str
    theme: str
    wcag: list
    en301549: list
    etat: str = regles.A_JUGER
    raison: str = ""
    jugement: dict = field(default_factory=dict)

    @property
    def cle(self) -> str:
        return f"critere:{self.id}"

    @property
    def a_juger(self) -> bool:
        return self.etat == regles.A_JUGER

    @property
    def references(self) -> str:
        bouts = [f"RAPDF {self.id}" if self.id[0] != "T"
                 else "Complément TagWright"]
        if self.wcag:
            bouts.append("WCAG " + ", ".join(self.wcag))
        if self.en301549:
            bouts.append("EN 301 549 " + ", ".join(self.en301549))
        return " ; ".join(bouts)


# critère : (règles qui prouvent un défaut, contenu nécessaire, ces règles
# suffisent-elles à conclure ?)
_LIENS = {
    **{c: ((), "visuels", False) for c in
       ("1.1", "1.3", "1.4", "1.5", "1.6", "1.7", "2.3",
        "9.1", "9.3", "9.4", "9.5", "9.6")},
    "1.2": (("IMG-01",), "visuels", False),
    "9.2": (("IMG-03",), "visuels", False),
    "2.2": (("CTR-01",), None, False),
    "3.3": (("TAB-01", "TAB-02", "TAB-03"), None, False),
    "4.1": ((), "liens", False),
    "4.2": (("LIE-01",), "liens", False),
    "6.3": ((), "liens", False),
    "5.1": (("DOC-01", "TIT-01"), None, False),
    "5.2": (("LIS-01",), None, False),
    "8.1": (("DOC-04",), None, True),
    "9.9": ((), "animations", False),
    "10.1": (("FOR-01",), "champs", True),
    **{f"10.{n}": ((), "champs", False) for n in (2, 3, 4, 5, 6, 7, 8, 11)},
    "10.9": (("FOR-01",), "boutons", True),
    "10.10": ((), "boutons", False),
    "T1": (("DOC-02", "DOC-03"), None, False),
}

_CONSEILS = {
    "2.2": "TagWright mesure le texte des pages. Restent à regarder : le "
           "texte dans les images et dans les champs.",
    "6.1": "Parcourir l'arbre dans la vue Structure : son ordre est celui "
           "de la lecture.",
}

_SANS_OBJET = {
    "visuels": "aucune image ni aucun dessin", "liens": "aucun lien",
    "champs": "aucun champ de formulaire", "boutons": "aucun bouton",
    "animations": "aucun contenu multimédia",
}


@functools.cache
def referentiel() -> dict:
    with open(_FICHIER, encoding="utf-8") as f:
        return json.load(f)


def evaluer(rapport, validations=None) -> list:
    """L'état de chaque critère, pour un rapport de structure donné."""
    lignes = [Ligne(**c) for c in referentiel()["criteres"]]
    lignes.append(Ligne(
        "T1", "La langue déclarée est-elle la bonne, et les passages dans une "
        "autre langue sont-ils signalés ?", "AA", "Langue",
        ["3.1.1", "3.1.2"], ["10.3.1.1", "10.3.1.2"]))
    etats = {r.regle.id: r for r in rapport.resultats}
    for ligne in lignes:
        preuves, besoin, suffit = _LIENS.get(ligne.id, ((), None, False))
        concernees = [etats[p] for p in preuves if p in etats]
        fautives = [r for r in concernees if r.etat == regles.NON_CONFORME]
        ligne.jugement = (validations.jugement(ligne.cle)
                          if validations is not None else None) or {}
        verdict = validations.verdict(ligne.cle) \
            if validations is not None else None
        if fautives:
            ligne.etat = regles.NON_CONFORME
            ligne.raison = "défaut prouvé par " + ", ".join(
                r.regle.id for r in fautives)
        elif verdict:
            ligne.etat, ligne.raison = verdict, "jugé par l'auditeur"
        elif besoin and rapport.presence.get(besoin) is False:
            ligne.etat = regles.NON_APPLICABLE
            ligne.raison = _SANS_OBJET[besoin]
        elif suffit and concernees and all(r.etat == regles.CONFORME
                                           for r in concernees):
            ligne.etat = regles.CONFORME
            ligne.raison = "contrôlé automatiquement"
        elif ligne.jugement.get("a_revoir"):
            ligne.raison = ("le document a changé depuis votre jugement "
                            f"(« {ligne.jugement['verdict']} »)")
        else:
            ligne.raison = _CONSEILS.get(ligne.id, "")
    return lignes


@dataclass
class Couverture:
    """Ce qui a été contrôlé, et ce qui ne l'a pas été."""
    controles: int
    sans_objet: int
    non_testes: int
    a_juger: int
    criteres: int

    @property
    def phrase(self) -> str:
        texte = (f"{self.controles} contrôle(s) automatique(s) effectué(s), "
                 f"{self.sans_objet} sans objet")
        if self.non_testes:
            texte += f", {self.non_testes} NON TESTÉ(S)"
        return accorder(f"{texte}. {self.a_juger} critère(s) à juger sur "
                        f"{self.criteres}.")


def couverture(rapport, lignes) -> Couverture:
    etats = [r.etat for r in rapport.resultats]
    sans_objet = etats.count(regles.NON_APPLICABLE)
    non_testes = etats.count(regles.NON_TESTE)
    return Couverture(
        controles=len(etats) - sans_objet - non_testes,
        sans_objet=sans_objet, non_testes=non_testes,
        a_juger=sum(1 for ligne in lignes if ligne.a_juger),
        criteres=len(lignes))


def taux(lignes):
    """
    Part des critères applicables qui sont conformes, en pourcentage. None
    tant qu'il reste des critères à juger : un taux partiel tromperait.
    """
    if any(ligne.a_juger for ligne in lignes):
        return None
    applicables = [x for x in lignes if x.etat != regles.NON_APPLICABLE]
    if not applicables:
        return None
    conformes = sum(1 for x in applicables if x.etat == regles.CONFORME)
    return 100 * conformes / len(applicables)
