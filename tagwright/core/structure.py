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

from . import contenu


NIVEAUX_TITRE = {"H1": 1, "H2": 2, "H3": 3, "H4": 4, "H5": 5, "H6": 6}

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


@dataclass
class RapportStructure:
    racine: Optional[NoeudStructure] = None
    inventaire: dict = field(default_factory=dict)
    problemes: list = field(default_factory=list)
    est_balise: bool = False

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

def recalculer_rapport(rapport: RapportStructure, pdf, validations=None) -> None:
    """
    Recalcule les problèmes d'un rapport EXISTANT après des éditions, sans
    reconstruire l'arbre (donc sans casser les références que l'interface
    détient déjà vers les nœuds).

    On efface les problèmes de chaque nœud et la liste globale, on revérifie
    les métadonnées globales, puis on relance la détection sur l'arbre en place.
    """
    if rapport.racine is None:
        return
    # Vider les problèmes de tous les nœuds.
    def vider(noeud):
        noeud.problemes = []
        for e in noeud.enfants:
            vider(e)
    vider(rapport.racine)
    # Vider la liste globale et l'inventaire, puis tout recalculer.
    rapport.problemes = []
    rapport.inventaire = {}
    _inventorier(rapport.racine, rapport.inventaire)
    _verifier_metadonnees_globales(pdf, rapport)
    _detecter_problemes(rapport.racine, rapport, validations)


def lire_structure(pdf: pikepdf.Pdf, validations=None,
                   textes=None) -> RapportStructure:
    """
    Lit l'arbre et détecte les problèmes. textes, {(page, mcid): texte}, sert
    à nommer chaque élément par ce qu'il affiche (voir contenu.textes_marques).
    """
    rapport = RapportStructure()

    # --- Cas 1 : document NON balisé. C'est l'échec PDF/UA le plus grave. ---
    if "/StructTreeRoot" not in pdf.Root:
        rapport.est_balise = False
        rapport.problemes.append(Probleme(
            categorie=ERREUR,
            critere="WCAG 1.3.1 / PDF/UA (document non balisé)",
            description="Le document n'a aucun arbre de structure : il n'est "
                        "pas balisé. Un lecteur d'écran ne peut ni naviguer "
                        "par titres, ni identifier listes, tableaux ou images. "
                        "C'est l'obstacle d'accessibilité le plus grave. "
                        "Le document doit être entièrement balisé.",
        ))
        # On vérifie quand même les métadonnées de base (langue, titre),
        # car elles existent indépendamment du balisage.
        _verifier_metadonnees_globales(pdf, rapport)
        return rapport

    rapport.est_balise = True
    struct_root = pdf.Root.StructTreeRoot

    racine = NoeudStructure(role="Document")
    index_pages = contenu.index_des_pages(pdf)
    for i, enfant in enumerate(_iter_enfants(struct_root.get("/K"))):
        n = _construire_noeud(enfant, 0, chemin=str(i), pdf=pdf,
                              textes=textes, index_pages=index_pages)
        if n is not None:
            racine.enfants.append(n)
    rapport.racine = racine

    _inventorier(racine, rapport.inventaire)
    _verifier_metadonnees_globales(pdf, rapport)
    _detecter_problemes(racine, rapport, validations)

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
                      index_pages=None, page=None):
    if not isinstance(elem, pikepdf.Dictionary):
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
    )
    if profondeur > 100:
        return noeud
    for i, enfant in enumerate(_iter_enfants(elem.get("/K"))):
        n = _construire_noeud(enfant, profondeur + 1,
                              chemin=f"{chemin}/{i}", pdf=pdf, textes=textes,
                              index_pages=index_pages, page=page)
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


# --------------------------------------------------------------- métadonnées

def _verifier_metadonnees_globales(pdf, rapport):
    """Langue et titre du document : exigences PDF/UA de base."""
    root = pdf.Root

    # Langue (PDF/UA : /Lang requis ; WCAG 3.1.1)
    lang = root.get("/Lang")
    if not lang or not str(lang).strip():
        rapport.problemes.append(Probleme(
            categorie=ERREUR,
            critere="WCAG 3.1.1 / PDF/UA",
            description="La langue du document n'est pas déclarée (/Lang). "
                        "Le lecteur d'écran ne saura pas dans quelle langue "
                        "prononcer le texte.",
        ))

    # Titre du document (PDF/UA : titre requis ; WCAG 2.4.2)
    titre = pdf.docinfo.get("/Title")
    if not titre or not str(titre).strip():
        rapport.problemes.append(Probleme(
            categorie=ERREUR,
            critere="WCAG 2.4.2 / PDF/UA",
            description="Le document n'a pas de titre dans ses métadonnées.",
        ))
    else:
        # Titre présent : vérifier que DisplayDocTitle est activé.
        vp = root.get("/ViewerPreferences")
        ddt = vp.get("/DisplayDocTitle") if vp else None
        if not ddt:
            rapport.problemes.append(Probleme(
                categorie=A_VERIFIER,
                critere="PDF/UA (DisplayDocTitle)",
                description="Un titre existe mais l'option « afficher le titre "
                            "plutôt que le nom de fichier » (DisplayDocTitle) "
                            "n'est pas activée. À corriger pour PDF/UA.",
            ))


# --------------------------------------------------------------- inventaire

def _inventorier(noeud, compteur):
    if noeud.role != "Document":
        compteur[noeud.role] = compteur.get(noeud.role, 0) + 1
    for e in noeud.enfants:
        _inventorier(e, compteur)


# --------------------------------------------------------------- détection

def _detecter_problemes(racine, rapport, validations=None):
    _verifier_figures(racine, rapport)
    _verifier_titres(racine, rapport)
    _verifier_tableaux(racine, rapport)
    _verifier_liens(racine, rapport)
    # Retirer les points "à vérifier" que l'auditeur a déjà validés.
    if validations is not None:
        _filtrer_valides(racine, rapport, validations)


def _filtrer_valides(racine, rapport, validations):
    """
    Retire les constats « à vérifier » que l'auditeur a marqués comme validés,
    À LA FOIS de la liste globale ET du nœud lui-même (pour que l'arbre cesse
    d'afficher le marqueur de problème). Les erreurs sûres ne sont jamais
    masquées par une validation (un défaut certain reste un défaut).
    """
    # 1. Vider le(s) problème(s) "à vérifier" sur les nœuds validés, MAIS
    #    seulement si le nœud ne porte pas d'erreur sûre (une erreur certaine
    #    ne doit jamais être masquée par une validation).
    erreurs_par_noeud = set()
    for p in rapport.problemes:
        if p.categorie == ERREUR and p._noeud is not None:
            erreurs_par_noeud.add(id(p._noeud))

    def nettoyer_noeud(noeud):
        if validations.est_valide(noeud) and noeud.problemes \
                and id(noeud) not in erreurs_par_noeud:
            noeud.problemes = []
        for e in noeud.enfants:
            nettoyer_noeud(e)
    nettoyer_noeud(racine)

    # 2. Retirer de la liste globale les "à vérifier" liés à un nœud validé.
    gardes = []
    for p in rapport.problemes:
        if p.categorie == A_VERIFIER and p._noeud is not None \
                and validations.est_valide(p._noeud):
            continue
        gardes.append(p)
    rapport.problemes = gardes


def _verifier_figures(racine, rapport):
    """
    WCAG 1.1.1 + PDF/UA. Figure sans /Alt -> ERREUR SÛRE.
    Figure AVEC /Alt -> réglée (plus aucun problème) : décrire une image
    la retire directement des problèmes, sans étape « à vérifier ».
    """
    def parcourir(noeud):
        if noeud.role == "Figure":
            if not (noeud.alt and noeud.alt.strip()):
                noeud.problemes.append("Image sans texte alternatif")
                rapport.problemes.append(Probleme(
                    categorie=ERREUR,
                    critere="WCAG 1.1.1 / PDF/UA Matterhorn 13-004",
                    description="Image (Figure) sans texte alternatif (/Alt).",
                    role=noeud.role, texte=noeud.texte, _noeud=noeud,
                ))
            # Sinon : figure décrite = aucun problème, rien à signaler.
        for e in noeud.enfants:
            parcourir(e)
    parcourir(racine)


def _verifier_titres(racine, rapport):
    """WCAG 1.3.1 / 2.4.6. Hiérarchie de titres."""
    titres = []

    def collecter(noeud):
        if noeud.role in NIVEAUX_TITRE:
            titres.append(noeud)
        for e in noeud.enfants:
            collecter(e)
    collecter(racine)

    if not titres:
        # Document balisé mais sans aucun titre : suspect.
        rapport.problemes.append(Probleme(
            categorie=A_VERIFIER,
            critere="WCAG 1.3.1 / 2.4.6",
            description="Aucun titre (H1–H6) dans la structure. Si le document "
                        "a des sections, elles devraient être balisées comme "
                        "titres.",
        ))
        return

    niveau_precedent = 0
    for i, t in enumerate(titres):
        niveau = NIVEAUX_TITRE[t.role]
        if i == 0 and niveau != 1:
            t.problemes.append(f"Premier titre {t.role} au lieu de H1")
            rapport.problemes.append(Probleme(
                categorie=A_VERIFIER,
                critere="WCAG 1.3.1 / 2.4.6",
                description=f"Le premier titre est un {t.role} au lieu d'un H1.",
                role=t.role, texte=t.texte, _noeud=t,
            ))
        elif niveau > niveau_precedent + 1 and niveau_precedent > 0:
            t.problemes.append(
                f"Saut de niveau : {t.role} après H{niveau_precedent}"
            )
            rapport.problemes.append(Probleme(
                categorie=A_VERIFIER,
                critere="WCAG 1.3.1",
                description=f"Saut dans la hiérarchie : {t.role} arrive après "
                            f"un titre de niveau {niveau_precedent}. Les niveaux "
                            f"ne doivent pas sauter (ex. H2 directement après H4).",
                role=t.role, texte=t.texte, _noeud=t,
            ))
        niveau_precedent = niveau


def _verifier_tableaux(racine, rapport):
    """
    WCAG 1.3.1 / PDF/UA. Un tableau (Table) doit avoir des cellules d'en-tête
    (TH). Sans TH -> ERREUR. Présence de TH -> on ne juge pas la portée (scope),
    qui demanderait un humain.
    """
    def parcourir(noeud):
        if noeud.role == "Table":
            a_th = _contient_role(noeud, "TH")
            if not a_th:
                noeud.problemes.append("Tableau sans cellule d'en-tête (TH)")
                rapport.problemes.append(Probleme(
                    categorie=ERREUR,
                    critere="WCAG 1.3.1 / PDF/UA Matterhorn 15",
                    description="Tableau (Table) sans aucune cellule d'en-tête "
                                "(TH). Les lecteurs d'écran ne pourront pas "
                                "associer les données à leurs en-têtes.",
                    role=noeud.role, texte=noeud.texte, _noeud=noeud,
                ))
            else:
                noeud.problemes.append("Vérifier la portée des en-têtes (scope)")
                rapport.problemes.append(Probleme(
                    categorie=A_VERIFIER,
                    critere="WCAG 1.3.1",
                    description="Tableau avec en-têtes : vérifier que la portée "
                                "(Scope ou Headers) associe bien chaque cellule "
                                "à son en-tête, surtout pour les tableaux "
                                "complexes.",
                    role=noeud.role, texte=noeud.texte, _noeud=noeud,
                ))
        for e in noeud.enfants:
            parcourir(e)
    parcourir(racine)


def _verifier_liens(racine, rapport):
    """
    WCAG 2.4.4 / PDF/UA. Un lien (Link) devrait avoir un texte qui décrit sa
    destination. On ne peut pas juger automatiquement la pertinence ->
    À VÉRIFIER (et c'est souvent un point d'audit important).
    """
    nb_liens = [0]

    def parcourir(noeud):
        if noeud.role == "Link":
            nb_liens[0] += 1
        for e in noeud.enfants:
            parcourir(e)
    parcourir(racine)

    if nb_liens[0] > 0:
        rapport.problemes.append(Probleme(
            categorie=A_VERIFIER,
            critere="WCAG 2.4.4",
            description=f"{nb_liens[0]} lien(s) détecté(s) : vérifier que "
                        f"l'intitulé de chaque lien décrit sa destination "
                        f"(éviter « cliquez ici »).",
        ))


# ------------------------------------------------------------------ utilitaires

def _contient_role(noeud, role_cible):
    """Vrai si le sous-arbre de noeud contient au moins un role_cible."""
    if noeud.role == role_cible:
        return True
    return any(_contient_role(e, role_cible) for e in noeud.enfants)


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
