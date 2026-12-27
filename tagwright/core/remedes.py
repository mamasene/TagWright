"""
Quelle correction proposer pour un problème de l'audit.

L'interface n'a qu'à afficher le contrôle correspondant au genre. Une règle sans
remède ici ne se corrige pas dans TagWright : sa correction conseillée le dit.
"""

import re
from dataclasses import dataclass

from .regles import CODE_LANGUE

# Genres de correction : ce que l'interface doit montrer.
ALT, LANGUE, TITRE, ROLE, DESCRIPTION = (
    "alt", "langue", "titre", "role", "description")          # une saisie
OPTION_TITRE, OUTIL = "option_titre", "outil"                 # un bouton
ARBRE, AUCUN = "arbre", "aucun"                 # rien à saisir sur place

SAISIES = (ALT, LANGUE, TITRE, ROLE, DESCRIPTION)


@dataclass
class Remede:
    genre: str
    libelle: str = ""        # étiquette du champ, ou texte du bouton
    valeur: str = ""         # ce que le champ contient au départ
    outil: str = ""          # pour OUTIL : quelle boîte ouvrir
    decoratif: bool = False  # l'élément peut aussi être déclaré décoratif


_TITRE = ("TIT-01", "TIT-03", "TIT-04")

_OUTILS = {
    "DOC-01": ("balisage", "Créer le balisage…"),
    "DOC-09": ("signets", "Créer les signets…"),
    "CTR-01": ("contrastes", "Voir les couleurs…"),
    "STR-01": ("roles", "Corriger les types non standard…"),
    "TIT-02": ("balisage", "Détecter les titres…"),
    "TAB-01": ("tableau", "Corriger ce tableau…"),
    "TAB-03": ("tableau", "Corriger ce tableau…"),
    "TAB-04": ("tableau", "Corriger ce tableau…"),
    "TAB-05": ("tableau", "Corriger ce tableau…"),
    "LIE-01": ("liens", "Baliser les liens et champs…"),
    "FOR-02": ("liens", "Baliser les liens et champs…"),
    "ANN-01": ("liens", "Baliser les liens et champs…"),
    "ANN-02": ("liens", "Baliser les liens et champs…"),
    "UA 5-1": ("verapdf", "Ouvrir la validation PDF/UA"),
}

# En quelques mots, pour une liste, ce qui ne concerne pas un élément précis.
_RESUMES = {
    "DOC-01": "Document non balisé",
    "DOC-02": "Langue du document non déclarée",
    "DOC-03": "Code de langue du document invalide",
    "DOC-04": "Document sans titre",
    "DOC-05": "Titre du document non affiché",
    "DOC-06": "Balisage déclaré incertain",
    "DOC-07": "Protection qui bloque les lecteurs d'écran",
    "DOC-08": "Formulaire XFA dynamique",
    "DOC-09": "Long document sans signets",
    "CON-01": "Contenu hors du balisage",
    "CON-02": "Page probablement numérisée",
    "TIT-02": "Aucun titre de section",
    "ANN-02": "Ordre de tabulation non réglé",
    "UA 5-1": "Marqueur PDF/UA absent",
}


def resumer(probleme) -> str:
    return probleme.court or _RESUMES.get(probleme.regle) \
        or probleme.description


def proposer(probleme, racine=None, presents=()) -> Remede:
    """
    presents : interactifs.lister(), pour proposer la description d'un lien ou
    d'un champ.
    """
    regle, noeud = probleme.regle, probleme._noeud
    if regle in ("IMG-01", "IMG-02", "IMG-03") and noeud is not None:
        return Remede(ALT, "Texte alternatif", noeud.alt or "",
                      decoratif=regle != "IMG-03")
    if regle == "DOC-02" or regle == "DOC-03":
        return Remede(LANGUE, "Langue de cet élément" if noeud is not None
                      else "Langue du document",
                      str(noeud._obj.get("/Lang") or "")
                      if noeud is not None else "")
    if regle == "DOC-04":
        return Remede(TITRE, "Titre du document")
    if regle == "DOC-05":
        return Remede(OPTION_TITRE, "Afficher le titre du document")
    if regle in _TITRE and noeud is not None:
        return Remede(ROLE, "Rôle de l'élément",
                      niveau_conseille(racine, noeud))
    if regle in ("LIE-02", "FOR-01"):
        trouve = annotation(probleme, presents)
        if trouve is not None:
            return Remede(
                DESCRIPTION, "Description du lien" if regle == "LIE-02"
                else "Étiquette du champ",
                trouve.description or trouve.proposition)
        return Remede(OUTIL, "Décrire les liens et champs…", outil="liens")
    if regle == "CON-01":
        # Du texte oublié se balise ; une image ou un trait se qualifie.
        if probleme.texte:
            return Remede(OUTIL, "Créer le balisage…", outil="balisage")
        return Remede(OUTIL, "Choisir ce qui est décoratif…",
                      outil="decoratifs")
    if regle == "DOC-01" and racine is not None:
        # L'arbre existe : il manque seulement sa déclaration.
        return Remede(OUTIL, "Déclarer le document balisé", outil="declarer")
    if regle in _OUTILS:
        outil, libelle = _OUTILS[regle]
        return Remede(OUTIL, libelle, outil=outil)
    if noeud is not None and noeud._objgen is not None:
        return Remede(ARBRE)
    return Remede(AUCUN)


def annotation(probleme, presents):
    """L'Interactif dont parle un problème, ou None."""
    if probleme.objet is None:
        return None
    return next((i for i in presents if i.objgen == probleme.objet), None)


def niveau_conseille(racine, noeud) -> str:
    """
    Le rôle qui rend la suite des titres correcte : un niveau de plus, au plus,
    que le titre précédent. Un titre sans défaut de niveau garde son rôle.
    """
    precedent = 0
    for n in _parcourir(racine):
        niveau = re.fullmatch(r"H([1-6])", n.type)
        if n is noeud:
            if niveau is None:
                return f"H{max(precedent, 1)}" if n.type == "H" else n.role
            return f"H{min(int(niveau[1]), precedent + 1)}"
        if niveau:
            precedent = int(niveau[1])
    return noeud.role


def _parcourir(noeud):
    if noeud is not None:
        yield noeud
        for e in noeud.enfants:
            yield from _parcourir(e)


def refus(genre, valeur) -> str:
    """Pourquoi cette saisie ne convient pas, ou une chaîne vide."""
    valeur = valeur.strip()
    if not valeur:
        return {ALT: "Écrivez d'abord ce que l'image apporte au lecteur.",
                LANGUE: "Choisissez ou écrivez d'abord une langue.",
                TITRE: "Écrivez d'abord le titre du document.",
                ROLE: "Choisissez d'abord un rôle.",
                }.get(genre, "Écrivez d'abord une description.")
    if genre == LANGUE and not CODE_LANGUE.fullmatch(valeur):
        return "Écrivez un code comme fr-FR, en-US ou ar."
    return ""


def tableau_de(noeud, tableaux):
    """Le tableau le plus proche qui contient l'élément, ou None."""
    if noeud is None:
        return None
    return max((t for t in tableaux if t is noeud
                or noeud._chemin.startswith(t._chemin + "/")),
               key=lambda t: len(t._chemin), default=None)
