"""
Lecture de l'arbre de structure logique d'un PDF + détection de problèmes.

Référentiel : WCAG 2.2 AA, appuyé sur PDF/UA (ISO 14289) et le Protocole
Matterhorn pour les règles spécifiques au PDF.

PRINCIPE CLÉ : on sépare deux catégories de constats.
  - ERREUR SÛRE : la machine est certaine que c'est un défaut
    (ex. document non balisé, figure sans aucun /Alt, langue absente).
  - À VÉRIFIER : la machine repère un point qui DEMANDE un jugement humain
    (ex. un /Alt existe mais est-il pertinent ? l'ordre de lecture est-il
    logique ? cette image est-elle décorative ou informative ?).

Un bon outil d'audit ne prétend pas trancher ce qui relève de l'expertise
humaine. TagWright signale, l'auditeur juge.

Aucune dépendance à l'interface : testable seul avec pikepdf.
"""

from dataclasses import dataclass, field
from typing import Optional
import pikepdf

from . import contenu, regles, rolemap


# Catégories de gravité / fiabilité d'un constat.
ERREUR = "erreur"            # défaut certain
A_VERIFIER = "a_verifier"    # à confirmer par un humain


@dataclass
class NoeudStructure:
    role: str
    texte: str = ""
    alt: Optional[str] = None
    page: Optional[int] = None
    enfants: list = field(default_factory=list)
    problemes: list = field(default_factory=list)
    # Référence vers l'objet pikepdf (StructElem) réel, pour l'édition.
    # None pour la racine artificielle "Document".
    _obj: object = None
    # objgen (num, gen) de l'objet, pour récupérer la référence VIVANTE via
    # pdf.get_object() au moment de l'édition (cf. note dans edition.py).
    _objgen: object = None
    # Référence au pikepdf.Pdf, pour get_object lors de l'édition.
    _pdf: object = None
    # Chemin positionnel dans l'arbre (ex. "0/3/1"), identifiant stable
    # pour la persistance des validations à travers les sauvegardes.
    _chemin: str = ""
    # Correspondances de types du document, partagées par tous les nœuds.
    _role_map: dict = field(default_factory=dict)

    @property
    def type(self) -> str:
        """Le type standard de l'élément, en suivant le RoleMap."""
        return rolemap.resoudre(self.role, self._role_map)

    @property
    def a_probleme(self) -> bool:
        return len(self.problemes) > 0


@dataclass
class Probleme:
    """Un constat d'audit."""
    categorie: str        # ERREUR ou A_VERIFIER
    critere: str          # ex. "WCAG 1.1.1", "PDF/UA Matterhorn 01-005"
    description: str      # explication lisible
    role: str = ""
    texte: str = ""
    _noeud: object = None
    regle: str = ""       # identifiant de la règle, ex. "IMG-01"
    page: Optional[int] = None        # index, à partir de 0
    correction: str = ""
    priorite: int = regles.MAJEUR
    source: str = "TagWright"         # ou "veraPDF"
    court: str = ""                   # quelques mots, pour une liste
    objet: Optional[tuple] = None     # objgen du lien ou du champ en cause


@dataclass
class RapportStructure:
    racine: Optional[NoeudStructure] = None
    inventaire: dict = field(default_factory=dict)
    problemes: list = field(default_factory=list)
    est_balise: bool = False
    # Un regles.Resultat par règle : ce qui a été contrôlé, et ce qui ne l'a
    # pas été.
    resultats: list = field(default_factory=list)
    # Ce qui permet de recalculer sans relire les pages.
    analyse: object = None            # (pages, refus) de contenu.analyser
    contrastes: object = None         # contraste.Contrastes
    verdict: object = None            # RapportVeraPDF à jour, ou None
    # Ce que contient le document, pour savoir quels critères s'appliquent.
    presence: dict = field(default_factory=dict)

    @property
    def erreurs(self):
        return [p for p in self.problemes if p.categorie == ERREUR]

    @property
    def a_verifier(self):
        return [p for p in self.problemes if p.categorie == A_VERIFIER]

    @property
    def a_traiter(self):
        """
        Compteur unique pour l'auditeur : tous les problèmes encore ouverts
        (erreurs sûres + points à vérifier non validés). Le filtrage des
        validés étant déjà appliqué sur self.problemes, on compte tout ce
        qui reste.
        """
        return list(self.problemes)


# --------------------------------------------------------------------- lecture

def recalculer_rapport(rapport: RapportStructure, pdf, validations=None,
                       verdict=None) -> None:
    """
    Refait l'audit d'un rapport EXISTANT après une édition, sans reconstruire
    l'arbre : l'interface garde ses références vers les nœuds.

    verdict est le rapport veraPDF, seulement s'il porte sur l'état actuel.
    """
    rapport.verdict = verdict
    _auditer(rapport, pdf, validations)


def lire_arbre(pdf: pikepdf.Pdf, textes=None) -> Optional[NoeudStructure]:
    """L'arbre de structure, ou None si le document n'est pas balisé."""
    struct_root = pdf.Root.get("/StructTreeRoot")
    if not isinstance(struct_root, pikepdf.Dictionary):
        return None
    racine = NoeudStructure(role="Document")
    index_pages = contenu.index_des_pages(pdf)
    role_map = rolemap.lire_role_map(pdf)
    for i, enfant in enumerate(_iter_enfants(struct_root.get("/K"))):
        n = _construire_noeud(enfant, 0, chemin=str(i), pdf=pdf,
                              textes=textes, index_pages=index_pages,
                              role_map=role_map)
        if n is not None:
            racine.enfants.append(n)
    return racine


def lire_structure(pdf: pikepdf.Pdf, validations=None, textes=None,
                   analyse=None, verdict=None,
                   contrastes=None) -> RapportStructure:
    """
    Lit l'arbre et fait l'audit. textes, {(page, mcid): texte}, sert à nommer
    chaque élément par ce qu'il affiche. analyse, le résultat de
    contenu.analyser, permet de contrôler le contenu des pages : sans lui, ces
    règles sont « non testées ». De même pour contrastes, le résultat de
    contraste.mesurer.
    """
    rapport = RapportStructure(analyse=analyse, verdict=verdict,
                               contrastes=contrastes)
    rapport.racine = lire_arbre(pdf, textes)
    rapport.est_balise = rapport.racine is not None
    _auditer(rapport, pdf, validations)
    return rapport


# Éléments qui regroupent : leur texte est celui de leurs enfants.
_SANS_TEXTE_PROPRE = {
    "Document", "Part", "Sect", "Div", "Art", "NonStruct", "TOC", "L",
    "Table", "THead", "TBody", "TFoot", "TR",
}


def _texte_affiche(elem, textes, index_pages, page) -> str:
    """Ce que l'élément affiche dans la page, limité à une longueur utile."""
    if not textes or _role(elem) in _SANS_TEXTE_PROPRE:
        return ""
    texte = " ".join(
        textes.get((p, mcid), "") for genre, p, mcid
        in contenu.contenu_structure(elem, index_pages, page)
        if genre == "mcid")
    texte = " ".join(texte.split())
    return texte if len(texte) <= 300 else texte[:299] + "…"


def _construire_noeud(elem, profondeur, chemin="", pdf=None, textes=None,
                      index_pages=None, page=None, role_map=None):
    # Sans type (/S), ce n'est pas un élément mais une référence : contenu
    # marqué d'une page, lien ou champ de formulaire.
    if not isinstance(elem, pikepdf.Dictionary) or "/S" not in elem:
        return None
    if elem.get("/Pg") is not None and index_pages:
        page = index_pages.get(elem.Pg.objgen, page)
    # Récupérer l'objgen si l'objet est indirect (pour l'édition vivante).
    objgen = None
    try:
        if elem.is_indirect:
            objgen = elem.objgen
    except Exception:
        objgen = None
    noeud = NoeudStructure(
        role=_role(elem),
        texte=_texte_libelle(elem) or _texte_affiche(
            elem, textes, index_pages, page),
        alt=_valeur_str(elem.get("/Alt")) or None,
        _obj=elem,
        _objgen=objgen,
        _pdf=pdf,
        _chemin=chemin,
        _role_map=role_map or {},
    )
    if profondeur > 100:
        return noeud
    for i, enfant in enumerate(_iter_enfants(elem.get("/K"))):
        n = _construire_noeud(enfant, profondeur + 1,
                              chemin=f"{chemin}/{i}", pdf=pdf, textes=textes,
                              index_pages=index_pages, page=page,
                              role_map=role_map)
        if n is not None:
            noeud.enfants.append(n)
    return noeud


def trouver_noeud_par_objgen(racine, objgen):
    """
    Retrouve le nœud de l'arbre dont l'_objgen correspond à celui donné.

    Sert à sauter directement d'un contexte veraPDF (qui référence un numéro
    d'objet PDF) vers l'élément correspondant dans l'arbre de structure de
    TagWright. Renvoie le NoeudStructure trouvé, ou None.
    """
    if racine is None or objgen is None:
        return None
    if getattr(racine, "_objgen", None) == objgen:
        return racine
    for enfant in racine.enfants:
        trouve = trouver_noeud_par_objgen(enfant, objgen)
        if trouve is not None:
            return trouve
    return None


def _iter_enfants(K):
    if K is None:
        return
    if isinstance(K, pikepdf.Array):
        for k in K:
            yield k
    elif isinstance(K, pikepdf.Dictionary):
        yield K


# --------------------------------------------------------------- inventaire

def _inventorier(noeud, compteur):
    if noeud.role != "Document":
        compteur[noeud.role] = compteur.get(noeud.role, 0) + 1
    for e in noeud.enfants:
        _inventorier(e, compteur)


# --------------------------------------------------------------- détection

def _auditer(rapport, pdf, validations=None):
    """Applique toutes les règles et remplit le rapport et les nœuds."""
    pages, refus = rapport.analyse or (None, [])
    contexte = regles.Contexte(pdf, rapport.racine, pages, refus,
                               rapport.contrastes)
    rapport.resultats = regles.evaluer(contexte)
    rapport.presence = _presence(contexte)
    rapport.problemes = []
    rapport.inventaire = {}
    if rapport.racine is not None:
        _inventorier(rapport.racine, rapport.inventaire)
    for n in contexte.noeuds:
        n.problemes = []
    for resultat in rapport.resultats:
        r = resultat.regle
        for c in resultat.constats:
            n = c.noeud
            if n is not None and c.court:
                n.problemes.append(c.court)
            rapport.problemes.append(Probleme(
                categorie=ERREUR if c.certain else A_VERIFIER,
                critere=r.references, description=c.description,
                role=n.role if n is not None else "",
                texte=(n.texte if n is not None else "") or c.texte,
                _noeud=n, regle=r.id, correction=r.correction,
                priorite=r.priorite, court=c.court, objet=c.objet,
                page=c.page if c.page is not None
                else getattr(n, "page", None)))
    if rapport.verdict is not None:
        _reunir_verapdf(rapport)
    if validations is not None:
        _filtrer_valides(rapport, validations)


def _presence(contexte) -> dict:
    """
    {contenu: vrai, faux, ou None si on ne sait pas}. Faux doit être certain :
    il permet d'écarter un critère sans intervention humaine.
    """
    genres = {contenu.nom(a.get("/Subtype")) for _, a in contexte.annotations}
    visuels = contexte.types["Figure"] > 0
    if not visuels:
        if contexte.pages is None or contexte.refus:
            visuels = None
        else:
            visuels = any(e.genre != "texte" for p in contexte.pages
                          for e in p.elements)
    champs = [a for _, a in contexte.annotations
              if contenu.nom(a.get("/Subtype")) == "Widget"]
    return {
        "visuels": visuels,
        "liens": "Link" in genres or contexte.types["Link"] > 0,
        "champs": bool(champs),
        "boutons": any(regles.est_bouton(a) for a in champs),
        "animations": bool(genres & {"Movie", "Screen", "RichMedia", "3D",
                                     "Sound"}),
    }


# Ce que couvre chaque clause de PDF/UA-1, du plus précis au plus général.
_CLAUSES = {
    "5": "identification PDF/UA", "7.1": "contenu et métadonnées",
    "7.2": "texte, langue, listes et tableaux", "7.3": "images",
    "7.4": "titres", "7.5": "tableaux", "7.7": "formules", "7.9": "notes",
    "7.10": "calques", "7.11": "fichiers joints", "7.15": "formulaire XFA",
    "7.16": "protection", "7.18": "liens, champs et annotations",
    "7.20": "objets réutilisés", "7.21": "polices",
}


def theme_clause(clause: str) -> str:
    morceaux = clause.split(".")
    while morceaux:
        theme = _CLAUSES.get(".".join(morceaux))
        if theme:
            return theme
        morceaux.pop()
    return "autre exigence"


def _reunir_verapdf(rapport):
    """
    Ajoute les échecs veraPDF que TagWright n'a pas déjà signalés, pour qu'il
    n'y ait qu'une liste. L'audit ne peut donc plus annoncer « aucun problème »
    quand veraPDF en trouve.
    """
    from .verapdf import objgen_depuis_contexte
    for echec in rapport.verdict.regles:
        test = f"{echec.clause}-{echec.test_number}"
        concernes = [r for r in rapport.resultats if test in r.regle.verapdf]
        if any(r.etat == regles.NON_CONFORME for r in concernes):
            continue                          # déjà signalé, et en français
        if concernes and not rapport.est_balise \
                and concernes[0].etat == regles.NON_APPLICABLE:
            continue                          # conséquence de DOC-01
        resultat = concernes[0] if concernes else None
        if resultat is not None:
            resultat.etat = regles.NON_CONFORME
            resultat.raison = "signalé par veraPDF"
        noeud = None
        for contexte in echec.contextes[:1]:
            noeud = trouver_noeud_par_objgen(
                rapport.racine, objgen_depuis_contexte(contexte))
        theme = theme_clause(echec.clause)
        description = (f"veraPDF signale {echec.nb_echecs} échec(s), {theme}. "
                       "Texte de la règle, en anglais : "
                       f"{echec.description}")
        correction = resultat.regle.correction if resultat else ""
        priorite = regles.MAJEUR
        if test == "5-1":
            description = ("Le marqueur PDF/UA est absent. C'est normal tant "
                           "que les autres problèmes ne sont pas corrigés.")
            correction = ("En dernier : onglet Validation PDF/UA, bouton "
                          "« Marqueur PDF/UA ».")
            priorite = regles.MINEUR
        if noeud is not None:
            noeud.problemes.append(f"veraPDF, {theme}")
        rapport.problemes.append(Probleme(
            categorie=ERREUR,
            critere=f"PDF/UA, clause {echec.clause}",
            description=description, priorite=priorite,
            role=noeud.role if noeud is not None else "",
            texte=noeud.texte if noeud is not None else "",
            _noeud=noeud, source="veraPDF",
            regle=resultat.regle.id if resultat is not None
            else f"UA {test}",
            correction=correction))


def _filtrer_valides(rapport, validations):
    """
    Retire les points « à vérifier » que l'auditeur a validés, de la liste et
    de l'arbre. Une erreur sûre n'est jamais masquée par une validation.
    """
    en_erreur = {id(p._noeud) for p in rapport.erreurs
                 if p._noeud is not None}

    def valide(p):
        if p.categorie != A_VERIFIER:
            return False
        if p._noeud is None:
            return validations.regle_validee(p.regle)
        return validations.est_valide(p._noeud)

    gardes = []
    for p in rapport.problemes:
        if not valide(p):
            gardes.append(p)
        elif p._noeud is not None and id(p._noeud) not in en_erreur:
            p._noeud.problemes = []
    rapport.problemes = gardes
    restants = {p.regle for p in gardes}
    for r in rapport.resultats:
        if r.etat == regles.A_JUGER and r.regle.id not in restants:
            r.etat, r.raison = regles.CONFORME, "validé par l'auditeur"


# ------------------------------------------------------------------ utilitaires

def _role(elem):
    return contenu.nom(elem.get("/S")) or "?"


def _texte_libelle(elem):
    for cle in ("/Alt", "/ActualText", "/T", "/E"):
        t = _valeur_str(elem.get(cle))
        if t:
            return t
    return ""


def _valeur_str(v):
    if v is None:
        return ""
    return str(v).strip()
