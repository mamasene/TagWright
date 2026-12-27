"""
Création du balisage d'un PDF, sans jamais en changer le rendu.

Un PDF balisé repose sur des pièces qui doivent rester cohérentes :

  - MarkInfo /Marked : déclare que le document est balisé ;
  - StructTreeRoot : la racine de l'arbre de structure, qui contient un
    élément Document (la norme interdit de placer du contenu sous la racine) ;
  - dans le flux des pages, des séquences marquées, chacune avec un numéro
    (MCID) propre à la page ;
  - ParentTree : l'index inverse, qui donne l'élément de chaque MCID.

Principe : on travaille sur la liste des instructions du flux (voir contenu.py)
et on ne fait qu'y INSÉRER des opérateurs de marquage. Aucune instruction
existante n'est changée, déplacée ni découpée. Un paragraphe écrit en plusieurs
endroits du flux devient un seul élément, relié à plusieurs MCID.

La détection des titres et des paragraphes est une aide : TagWright propose,
l'auditeur décide.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

import pikepdf
from pikepdf import Array, Dictionary, Name, Operator

from . import contenu
from .contenu import PageNonTraitable


class BalisageError(Exception):
    """Erreur lors de la création du balisage."""


GROUPEMENTS = {"Document", "Part", "Sect", "Div", "Art", "NonStruct"}


# --------------------------------------------------------------------- socle

def est_balise(pdf: pikepdf.Pdf) -> bool:
    """Vrai si le document possède déjà un arbre de structure."""
    return "/StructTreeRoot" in pdf.Root


def _exiger_socle(pdf):
    if not est_balise(pdf):
        raise BalisageError(
            "Le document n'a pas de socle de balisage. Créez-le d'abord.")


def creer_socle(pdf: pikepdf.Pdf, langue: str | None = None) -> dict:
    """
    Crée le socle d'un PDF balisé sur un document qui n'en a pas.

    La langue n'est écrite que si elle est fournie. On ne la suppose jamais :
    une langue fausse fait lire le document avec la mauvaise prononciation, et
    masque l'erreur « langue absente ».

    Renvoie {'pages': n, 'deja_balise': bool}.
    """
    if est_balise(pdf):
        return {"deja_balise": True, "pages": len(pdf.pages)}

    if not isinstance(pdf.Root.get("/MarkInfo"), Dictionary):
        pdf.Root.MarkInfo = Dictionary()
    pdf.Root.MarkInfo.Marked = True
    if langue and langue.strip():
        pdf.Root.Lang = pikepdf.String(langue.strip())

    nums = Array()
    for index, page in enumerate(pdf.pages):
        page.obj.StructParents = index
        nums.append(index)
        nums.append(pdf.make_indirect(Array([])))
        if "/Annots" in page.obj:
            # Tabulation dans l'ordre de la structure (exigence PDF/UA).
            page.obj.Tabs = Name.S

    racine = pdf.make_indirect(Dictionary(
        Type=Name.StructTreeRoot,
        ParentTree=pdf.make_indirect(Dictionary(Nums=nums)),
        ParentTreeNextKey=len(pdf.pages),
    ))
    racine.K = Array([pdf.make_indirect(Dictionary(
        Type=Name.StructElem, S=Name.Document, P=racine, K=Array([])))])
    pdf.Root.StructTreeRoot = racine
    return {"deja_balise": False, "pages": len(pdf.pages)}


def _role(element, role_map=None) -> str:
    role = contenu.nom(element.get("/S"))
    vus: set = set()
    while role_map and role in role_map and role not in vus:
        vus.add(role)
        role = role_map[role]
    return role


def etat_balisage(pdf: pikepdf.Pdf) -> dict:
    """
    Distingue trois situations : aucun socle, socle sans contenu balisé,
    contenu balisé.

    Renvoie {'socle', 'contenu_balise', 'nb_elements', 'nb_titres',
             'pages_marquees', 'total_pages'}.
    """
    from .rolemap import lire_role_map
    resultat = {"socle": est_balise(pdf), "contenu_balise": False,
                "nb_elements": 0, "nb_titres": 0, "pages_marquees": 0,
                "total_pages": len(pdf.pages)}
    if not resultat["socle"]:
        return resultat

    role_map = lire_role_map(pdf)

    def compter(element, profondeur=0):
        for k in contenu.enfants_structure(element):
            if isinstance(k, Dictionary) and "/S" in k and profondeur < 200:
                role = _role(k, role_map)
                resultat["nb_elements"] += role != "Document"
                resultat["nb_titres"] += bool(re.fullmatch("H[1-6]?", role))
                compter(k, profondeur + 1)

    compter(pdf.Root.StructTreeRoot)
    resultat["pages_marquees"] = sum(
        _page_reliee(pdf, page) for page in pdf.pages)
    resultat["contenu_balise"] = bool(
        resultat["nb_elements"] and resultat["pages_marquees"])
    return resultat


def verifier_socle(pdf: pikepdf.Pdf) -> list:
    """Anomalies du socle (liste vide si tout est correct)."""
    anomalies = []
    mark = pdf.Root.get("/MarkInfo")
    if not (isinstance(mark, Dictionary) and bool(mark.get("/Marked"))):
        anomalies.append("MarkInfo/Marked absent ou faux")
    racine = pdf.Root.get("/StructTreeRoot")
    if racine is None:
        return anomalies + ["StructTreeRoot absent"]
    if racine.get("/Type") != Name.StructTreeRoot:
        anomalies.append("StructTreeRoot sans /Type correct")
    if racine.get("/K") is None:
        anomalies.append("StructTreeRoot sans /K (aucun élément racine)")
    arbre = racine.get("/ParentTree")
    if arbre is None:
        anomalies.append("ParentTree absent")
    elif "/Nums" not in arbre and "/Kids" not in arbre:
        anomalies.append("ParentTree sans /Nums")
    elif "/Nums" in arbre and len(arbre.Nums) % 2:
        anomalies.append("ParentTree/Nums mal formé (longueur impaire)")
    if racine.get("/ParentTreeNextKey") is None:
        anomalies.append("ParentTreeNextKey absent")
    for i, page in enumerate(pdf.pages):
        if page.obj.get("/StructParents") is None:
            anomalies.append(f"Page {i + 1} sans StructParents")
    return anomalies


# ---------------------------------------------------------------- ParentTree

def _arbre_parents(pdf) -> pikepdf.NumberTree:
    racine = pdf.Root.StructTreeRoot
    if "/ParentTree" not in racine:
        racine.ParentTree = pdf.make_indirect(Dictionary(Nums=Array([])))
    return pikepdf.NumberTree(racine.ParentTree)


def _parents_page(pdf, page):
    """Tableau des éléments de la page, ou None."""
    cle = page.obj.get("/StructParents")
    if cle is None:
        return None
    try:
        valeur = _arbre_parents(pdf)[int(cle)]
    except (KeyError, IndexError):
        return None
    return valeur if isinstance(valeur, Array) else None


def _page_reliee(pdf, page) -> bool:
    """Vrai si l'arbre de structure référence du contenu de cette page."""
    parents = _parents_page(pdf, page)
    return parents is not None and any(
        isinstance(parents[i], Dictionary) for i in range(len(parents)))


def _inscrire_parents(pdf, page, elements: dict):
    """Inscrit {mcid: élément} dans le ParentTree."""
    parents = _parents_page(pdf, page)
    valeurs = [] if parents is None else [
        parents[i] for i in range(len(parents))]
    for mcid, element in elements.items():
        while len(valeurs) <= mcid:
            valeurs.append(None)
        valeurs[mcid] = element

    racine = pdf.Root.StructTreeRoot
    arbre = _arbre_parents(pdf)
    if page.obj.get("/StructParents") is None:
        cles = [int(c) for c in arbre]
        page.obj.StructParents = max(
            [int(racine.get("/ParentTreeNextKey") or 0)]
            + [c + 1 for c in cles])
    cle = int(page.obj.StructParents)
    arbre[cle] = pdf.make_indirect(Array(valeurs))
    racine.ParentTreeNextKey = max(
        int(racine.get("/ParentTreeNextKey") or 0), cle + 1)


# ------------------------------------------------- regroupement en paragraphes

@dataclass
class _Ligne:
    """Des affichages consécutifs posés sur une même ligne."""
    elements: list
    direction: tuple
    hauteur: float          # position de la ligne de base
    debut: float
    fin: float
    taille: float
    gras: bool

    @property
    def texte(self):
        return contenu.assembler([e.affichage for e in self.elements])


@dataclass
class Bloc:
    """Un paragraphe ou un titre : une ou plusieurs lignes."""
    elements: list = field(default_factory=list)
    lignes: int = 0

    @property
    def affichages(self):
        return [e.affichage for e in self.elements]

    @property
    def texte(self):
        return contenu.assembler(self.affichages)

    @property
    def taille(self):
        return contenu.taille_dominante(self.affichages)


_PUCE = re.compile(
    r"^\s*([•◦▪‣●○■□–—\-*\uf0b7]|\d{1,3}[.)]|[a-zA-Z][.)])(\s|$)")


def _lignes(elements) -> tuple:
    """
    Réunit les affichages d'une même ligne, dans l'ordre du flux. L'écriture
    de droite à gauche est admise : la suite peut être posée avant le début.
    Renvoie (lignes, affichages blancs qui ne suivent aucune ligne).
    """
    lignes: list = []
    blancs: list = []
    for e in elements:
        if e.affichage.vide:
            # Une espace isolée suit la ligne en cours, sans l'influencer.
            (lignes[-1].elements if lignes else blancs).append(e)
            continue
        visibles = [c for c in e.affichage.caracteres if c.texte.strip()]
        reperes = [contenu.reperes_ligne(c) for c in visibles]
        nouvelle = _Ligne(
            [e], (visibles[0].cos, visibles[0].sin), reperes[0][2],
            min(r[0] for r in reperes), max(r[1] for r in reperes),
            max(c.taille for c in visibles), all(c.gras for c in visibles))
        if lignes and _meme_ligne(lignes[-1], nouvelle):
            ligne = lignes[-1]
            ligne.elements.append(e)
            ligne.debut = min(ligne.debut, nouvelle.debut)
            ligne.fin = max(ligne.fin, nouvelle.fin)
            ligne.gras = ligne.gras and nouvelle.gras
            if nouvelle.taille > ligne.taille:
                ligne.taille, ligne.hauteur = nouvelle.taille, nouvelle.hauteur
        else:
            lignes.append(nouvelle)
    return lignes, blancs


def _meme_ligne(a: _Ligne, b: _Ligne) -> bool:
    if a.direction != b.direction:
        return False
    grande, petite = max(a.taille, b.taille), min(a.taille, b.taille)
    # Un exposant ou un indice, plus petit, est décalé de la ligne.
    tolerance = 0.75 if petite < 0.85 * grande else 0.5
    if abs(a.hauteur - b.hauteur) >= tolerance * grande:
        return False
    # Après une puce ou un numéro, le texte commence plus loin.
    vide = 4 if len(a.texte) <= 4 and _PUCE.match(a.texte) else 1.2
    return -grande < b.debut - a.fin < vide * grande or \
        -grande < a.debut - b.fin < vide * grande


def _regrouper(elements) -> tuple:
    """
    Regroupe les textes d'une page en blocs, dans l'ordre du flux.

    Une ligne prolonge le paragraphe si elle est juste dessous, avec la même
    taille, la même graisse et la même marge, et ne commence pas par une puce.
    Renvoie (blocs, affichages blancs restés seuls).
    """
    lignes, blancs = _lignes(elements)
    blocs: list = []
    precedente = None
    gauche = droite = 0.0
    for ligne in lignes:
        suite = False
        if precedente is not None and ligne.direction == precedente.direction:
            taille = max(ligne.taille, precedente.taille)
            suite = (
                0.5 * taille < precedente.hauteur - ligne.hauteur
                < 1.75 * taille
                and abs(ligne.taille - precedente.taille) <= 0.08 * taille
                and ligne.gras == precedente.gras
                and (abs(ligne.debut - gauche) <= 2 * taille
                     or abs(ligne.fin - droite) <= 2 * taille)
                and not _PUCE.match(ligne.texte))
        if suite:
            gauche = min(gauche, ligne.debut)
            droite = max(droite, ligne.fin)
        else:
            blocs.append(Bloc())
            gauche, droite = ligne.debut, ligne.fin
        blocs[-1].elements += ligne.elements
        blocs[-1].lignes += 1
        precedente = ligne
    return blocs, blancs


# ----------------------------------------------------------- titres (tailles)

def _niveaux_de_titre(mesures) -> dict:
    """
    mesures : liste de (texte, taille, nombre de lignes).

    La taille qui couvre le plus de caractères est celle du corps. Les textes
    courts nettement plus grands sont des titres, du plus grand au plus petit.
    Renvoie {'corps': taille, 'niveaux': {taille: rôle}}.
    """
    poids: Counter = Counter()
    for texte, taille, _ in mesures:
        if taille:
            poids[taille] += len(texte)
    if not poids:
        return {"corps": None, "niveaux": {}}
    corps = min(poids, key=lambda t: (-poids[t], t))

    tailles = sorted({t for texte, t, lignes in mesures
                      if t and _peut_etre_titre(texte, t, lignes, corps)},
                     reverse=True)
    niveaux: dict = {}
    niveau, reference = 0, None
    for taille in tailles:
        # Des tailles presque égales forment un même niveau.
        if reference is None or taille < reference * 0.96:
            niveau, reference = niveau + 1, taille
        if niveau > 6:
            break
        niveaux[taille] = f"H{niveau}"
    return {"corps": corps, "niveaux": niveaux}


def _peut_etre_titre(texte, taille, lignes, corps) -> bool:
    return (taille >= corps * 1.12 and lignes <= 4 and len(texte) <= 250
            and sum(c.isalpha() for c in texte) >= 2)


def _blocs_libres(pages) -> list:
    """[(page, blocs, blancs)] pour les textes encore sans marquage."""
    resultat = []
    for page in pages:
        if page is not None:
            libres = [e for e in page.elements
                      if e.genre == "texte" and not e.marque]
            resultat.append((page, *_regrouper(libres)))
    return resultat


def analyser_tailles(pdf: pikepdf.Pdf) -> dict:
    """
    {'corps': taille, 'niveaux': {taille: rôle}}, d'après les tailles RÉELLES
    (police et matrices) de tout le texte du document.
    """
    pages, _ = contenu.analyser(pdf)
    mesures = []
    for page in pages:
        if page is not None:
            blocs, _ = _regrouper([
                e for e in page.elements
                if e.genre == "texte" and not e.artefact])
            mesures += [(b.texte, b.taille, b.lignes) for b in blocs]
    return _niveaux_de_titre(mesures)


# ------------------------------------------------------------------ marquage

class _Marqueur:
    """
    Prépare les insertions d'une page, puis réécrit son flux en une fois.
    Les instructions existantes sont recopiées telles quelles.
    """

    def __init__(self, pdf, page: contenu.Page):
        self.pdf = pdf
        self.page = page
        self.obj = pdf.pages[page.index]
        self.avant: dict = {}
        self.apres: dict = {}
        self.supprimees: set = set()
        self.nouveaux: dict = {}       # mcid -> élément de structure
        self.position: dict = {}       # mcid -> instruction d'origine
        self.langues: dict = {}        # mcid libéré -> langue de son marquage
        self.rang = {id(e): i for i, e in enumerate(page.elements)}
        ressources = contenu.ressources_page(self.obj)
        self.marques = {}              # instruction BDC -> mcid
        for i, instruction in enumerate(page.instructions):
            if str(instruction.operator) == "BDC":
                mcid = contenu.mcid_de(instruction.operands, ressources)
                if mcid is not None:
                    self.marques[i] = mcid
                    self.position[mcid] = i
        self.suivant = max(self.marques.values(), default=-1) + 1

    def retirer_marques_orphelines(self):
        """
        Retire les MCID d'un flux que l'arbre ne référence pas (reste d'un
        ancien balisage). Seuls les opérateurs de marquage disparaissent.
        """
        pile = []
        for i, instruction in enumerate(self.page.instructions):
            op = str(instruction.operator)
            if op in ("BDC", "BMC"):
                pile.append(i)
            elif op == "EMC":
                debut = pile.pop()
                if debut in self.marques:
                    self.supprimees |= {debut, i}
        for e in self.page.elements:
            e.mcid = None
        self.marques, self.position, self.suivant = {}, {}, 0

    def _suites(self, elements):
        """Découpe en suites contiguës, sans frontière ni intrus."""
        suites: list = []
        for e in sorted(elements, key=lambda e: e.debut):
            if suites:
                precedent = suites[-1][-1]
                if precedent.segment == e.segment and \
                        self.langues.get(e.mcid) \
                        == self.langues.get(precedent.mcid) and \
                        self.rang[id(e)] == self.rang[id(precedent)] + 1:
                    suites[-1].append(e)
                    continue
            suites.append([e])
        return suites

    def _entourer(self, suite, ouverture):
        self.avant.setdefault(suite[0].debut, []).append(ouverture)
        self.apres[suite[-1].fin] = True

    def liberer(self, mcid: int):
        """
        Retire le marquage de ce MCID, pour en marquer autrement le contenu.
        Sa langue sera reportée sur les nouvelles marques ; tout autre champ
        (texte de remplacement…) vaut pour l'ensemble : on refuse.
        """
        ressources = contenu.ressources_page(self.obj)
        pile = []
        for i, instruction in enumerate(self.page.instructions):
            op = str(instruction.operator)
            if op in ("BDC", "BMC"):
                pile.append(i)
            elif op == "EMC":
                debut = pile.pop()
                if self.marques.get(debut) != mcid:
                    continue
                champs = self.page.instructions[debut].operands[1]
                if isinstance(champs, Name):
                    champs = ressources["/Properties"][str(champs)]
                if set(champs.keys()) - {"/MCID", "/Lang"}:
                    raise BalisageError(
                        "Ce contenu porte un texte de remplacement : "
                        "TagWright ne le découpe pas.")
                if "/Lang" in champs:
                    self.langues[mcid] = str(champs.Lang)
                self.supprimees |= {debut, i}
        self.position.pop(mcid, None)
        self.nouveaux[mcid] = None

    def marquer(self, elements, role: str) -> list:
        """Marque ces éléments visibles. Renvoie les MCID créés."""
        mcids = []
        for suite in self._suites(elements):
            mcid, self.suivant = self.suivant, self.suivant + 1
            champs = Dictionary(MCID=mcid)
            if suite[0].mcid in self.langues:
                champs.Lang = pikepdf.String(self.langues[suite[0].mcid])
            self._entourer(suite, pikepdf.ContentStreamInstruction(
                [Name("/" + role), champs], Operator("BDC")))
            self.position[mcid] = suite[0].debut
            mcids.append(mcid)
        return mcids

    def baliser(self, elements, role: str):
        """Crée un élément de structure relié à ces éléments visibles."""
        mcids = self.marquer(elements, role)
        element = self.pdf.make_indirect(Dictionary(
            Type=Name.StructElem, S=Name("/" + role), Pg=self.obj.obj,
            K=mcids[0] if len(mcids) == 1 else Array(mcids)))
        for mcid in mcids:
            self.nouveaux[mcid] = element
        return element

    def artefact(self, elements):
        for suite in self._suites(elements):
            self._entourer(suite, pikepdf.ContentStreamInstruction(
                [Name.Artifact], Operator("BMC")))

    def ecrire(self):
        if not (self.avant or self.supprimees):
            return
        fin = pikepdf.ContentStreamInstruction([], Operator("EMC"))
        sortie: list = []
        for i, instruction in enumerate(self.page.instructions):
            sortie += self.avant.get(i, [])
            if i not in self.supprimees:
                sortie.append(instruction)
            if i in self.apres:
                sortie.append(fin)
        _ecrire_flux(self.pdf, self.obj, sortie)
        if self.nouveaux:
            _inscrire_parents(self.pdf, self.obj, self.nouveaux)


def remarquer(pdf, page: contenu.Page, groupes: dict) -> dict:
    """
    Redécoupe des contenus marqués, sans toucher à ce qui est dessiné.

    groupes : {mcid: [éléments visibles du 1er morceau, du 2e…]}. Renvoie
    {mcid: [MCID du 1er morceau, du 2e…]}. C'est à l'appelant de relier les
    nouveaux MCID à l'arbre.
    """
    marqueur = _Marqueur(pdf, page)
    roles = {mcid: contenu.nom(page.instructions[i].operands[0]) or "Span"
             for i, mcid in marqueur.marques.items()}
    resultat = {}
    for mcid, morceaux in groupes.items():
        marqueur.liberer(mcid)
        resultat[mcid] = [marqueur.marquer(m, roles[mcid]) if m else []
                          for m in morceaux]
    marqueur.ecrire()
    return resultat


def _ecrire_flux(pdf, page, instructions):
    page.obj.Contents = pdf.make_stream(
        pikepdf.unparse_content_stream(instructions))


def _element_document(pdf):
    """L'élément Document, créé autour de l'existant s'il manque."""
    racine = pdf.Root.StructTreeRoot
    enfants = contenu.enfants_structure(racine)
    for e in enfants:
        if isinstance(e, Dictionary) and _role(e) == "Document":
            return e
    document = pdf.make_indirect(Dictionary(
        Type=Name.StructElem, S=Name.Document, P=racine, K=Array(enfants)))
    for e in enfants:
        if isinstance(e, Dictionary):
            e.P = document
    racine.K = Array([document])
    return document


def _inserer(pdf, nouveaux: list, positions: dict):
    """
    Place de nouveaux éléments dans l'arbre, à leur rang de lecture.

    nouveaux : [(page, instruction, élément)], positions : {(page, mcid):
    instruction}. On descend dans les groupements (Sect, Div…) pour placer un
    élément à côté de ses voisins.
    """
    if not nouveaux:
        return
    index_pages = contenu.index_des_pages(pdf)
    racine = _element_document(pdf)

    def rang(element):
        rangs = [(page, positions.get((page, mcid), 0))
                 for genre, page, mcid
                 in contenu.contenu_structure(element, index_pages)
                 if genre == "mcid" and page is not None]
        return min(rangs, default=None)

    def placer(conteneur, lot, profondeur=0):
        # Les enfants sans contenu gardent le rang de celui qui les précède.
        courant = (-1, -1)
        existants = []
        for k in contenu.enfants_structure(conteneur):
            r = rang(k) if isinstance(k, Dictionary) and "/S" in k else None
            courant = max(courant, r) if r else courant
            existants.append((courant, k))

        resultat: list = []
        en_attente = sorted(lot, key=lambda n: n[:2])
        for i in range(len(existants) + 1):
            limite = existants[i][0] if i < len(existants) else None
            ici = []
            while en_attente and (limite is None
                                  or en_attente[0][:2] < limite):
                ici.append(en_attente.pop(0))
            if ici:
                voisin = existants[i - 1][1] if i else None
                if isinstance(voisin, Dictionary) and profondeur < 200 \
                        and _role(voisin) in GROUPEMENTS:
                    placer(voisin, ici, profondeur + 1)
                else:
                    for _, _, element in ici:
                        element.P = conteneur
                        resultat.append(element)
            if i < len(existants):
                resultat.append(existants[i][1])
        conteneur.K = Array(resultat)

    placer(racine, nouveaux)


# ------------------------------------------------------- balisage du texte

def _baliser_texte(pdf, role_de, pages_voulues=None, exclues=()) -> dict:
    """
    Balise le texte de toutes les pages qui ne le sont pas encore.

    role_de(bloc) donne le rôle d'un bloc ; il est appelé après l'analyse de
    tout le document. Les pages déjà reliées à l'arbre ne sont pas touchées.
    """
    _exiger_socle(pdf)
    pages, refus = contenu.analyser(pdf)
    refus += [(n, "le contrôle a détecté un changement du document visible")
              for n in sorted(exclues)]
    a_traiter = []
    for page in pages:
        if page is None or page.index + 1 in exclues or (pages_voulues is not None
                            and page.index not in pages_voulues):
            continue
        if _page_reliee(pdf, pdf.pages[page.index]):
            continue
        marqueur = _Marqueur(pdf, page)
        if marqueur.marques:
            marqueur.retirer_marques_orphelines()
        a_traiter.append((page, marqueur))

    libres = _blocs_libres([page for page, _ in a_traiter])
    choisir = role_de([b for _, blocs, _ in libres for b in blocs])

    roles: Counter = Counter()
    nouveaux: list = []
    positions: dict = {}
    for (page, marqueur), (_, blocs, blancs) in zip(
            a_traiter, libres, strict=True):
        for bloc in blocs:
            role = choisir(bloc)
            element = marqueur.baliser(bloc.elements, role)
            premier = min(e.debut for e in bloc.elements)
            nouveaux.append((page.index, premier, element))
            roles[role] += 1
        if blancs:
            marqueur.artefact(blancs)      # espaces seules : aucun contenu
        marqueur.ecrire()
        positions.update({(page.index, mcid): i
                          for mcid, i in marqueur.position.items()})
    _inserer(pdf, nouveaux, positions)
    return {"pages": len(pdf.pages), "segments": sum(roles.values()),
            "roles": dict(roles), "refus": refus}


def marquer_contenu_page(pdf: pikepdf.Pdf, index_page: int,
                         role: str = "P") -> int:
    """Balise une page avec un rôle unique. Renvoie le nombre d'éléments."""
    return _baliser_texte(pdf, lambda blocs: lambda b: role,
                          {index_page})["segments"]


def marquer_tout_le_document(pdf: pikepdf.Pdf, role: str = "P") -> dict:
    """Balise toutes les pages avec un rôle unique."""
    r = _baliser_texte(pdf, lambda blocs: lambda b: role)
    return {"pages": r["pages"], "blocs": r["segments"], "refus": r["refus"]}


def baliser_avec_titres(pdf: pikepdf.Pdf, exclues=()) -> dict:
    """
    Balise le texte du document en détectant paragraphes et titres.

    Les images et les tracés ne sont pas touchés : ils demandent une décision
    (voir graphiques_non_qualifies). exclues : numéros des pages à laisser.

    Renvoie {'pages', 'segments', 'roles', 'corps', 'niveaux', 'refus'} où
    refus liste les pages laissées intactes : [(numéro, raison)].
    """
    tailles = {"corps": None, "niveaux": {}}

    def role_de(blocs):
        tailles.update(_niveaux_de_titre(
            [(b.texte, b.taille, b.lignes) for b in blocs]))

        def choisir(bloc):
            role = tailles["niveaux"].get(bloc.taille)
            if role and _peut_etre_titre(bloc.texte, bloc.taille, bloc.lignes,
                                         tailles["corps"]):
                return role
            return "P"
        return choisir

    return {**_baliser_texte(pdf, role_de, exclues=exclues), **tailles}


def ameliorer_roles(pdf: pikepdf.Pdf) -> dict:
    """
    Requalifie en titres des paragraphes d'un document déjà balisé.

    Seuls des éléments P changent de rôle. Ni le contenu, ni les autres
    éléments (cellules, listes, titres existants) ne sont touchés.
    """
    from .rolemap import lire_role_map
    _exiger_socle(pdf)
    role_map = lire_role_map(pdf)
    index_pages = contenu.index_des_pages(pdf)
    marques = contenu.contenus_marques(contenu.analyser(pdf)[0])

    paragraphes = []
    mesures = []
    roles: Counter = Counter()

    def parcourir(element, page=None, profondeur=0):
        if element.get("/Pg") is not None:
            page = index_pages.get(element.Pg.objgen)
        for k in contenu.enfants_structure(element):
            if not isinstance(k, Dictionary) or "/S" not in k \
                    or profondeur > 200:
                continue
            role = _role(k, role_map)
            if role not in ("P", "H", "H1", "H2", "H3", "H4", "H5", "H6"):
                parcourir(k, page, profondeur + 1)
                continue
            affichages = [
                a for genre, p, mcid
                in contenu.contenu_structure(k, index_pages, page)
                if genre == "mcid" and (p, mcid) in marques
                for a in marques[(p, mcid)].affichages]
            blocs, _ = _regrouper([
                contenu.Element("texte", 0, 0, 0, affichage=a)
                for a in affichages])
            mesure = (contenu.assembler(affichages),
                      contenu.taille_dominante(affichages),
                      sum(b.lignes for b in blocs))
            mesures.append(mesure)
            if role == "P":
                paragraphes.append((k, mesure))
            else:
                roles[role] += 1

    parcourir(pdf.Root.StructTreeRoot)
    tailles = _niveaux_de_titre(mesures)
    modifies = 0
    for element, (texte, taille, lignes) in paragraphes:
        role = tailles["niveaux"].get(taille)
        if role and _peut_etre_titre(texte, taille, lignes, tailles["corps"]):
            element.S = Name("/" + role)
            modifies += 1
            roles[role] += 1
        else:
            roles["P"] += 1
    return {"modifies": modifies, "roles": dict(roles), **tailles}


# ------------------------------------------------------- images et tracés

@dataclass
class Graphique:
    """Une image ou un groupe de tracés, encore sans qualification."""
    page: int                      # index
    genre: str                     # "image", "dessin" ou "decor"
    elements: list
    boite: tuple | None
    description: str = ""

    @property
    def decoratif_probable(self) -> bool:
        return self.genre == "decor"


def graphiques_non_qualifies(pdf: pikepdf.Pdf) -> list:
    """
    Images et tracés ni balisés ni déclarés décoratifs, dans l'ordre du
    document. Chacun est décrit en texte, pour décider sans le voir.

    genre « decor » : filets, cadres, puces et fonds placés sous du texte ; c'est
    une proposition. Une image n'est jamais proposée comme décorative.
    """
    return _graphiques(contenu.analyser(pdf)[0])


def _graphiques(pages) -> list:
    resultat = []
    for page in pages:
        if page is None:
            continue
        textes = [e for e in page.elements
                  if e.genre == "texte" and not e.affichage.vide]
        groupes: list = []
        precedent = None
        for rang, e in enumerate(page.elements):
            if e.genre == "texte" or e.marque:
                precedent = None
                continue
            genre = "image" if e.genre == "image" \
                else _genre_trace(e, page, textes)
            if genre != "image" and precedent == (rang - 1, genre):
                groupes[-1].elements.append(e)
            else:
                groupes.append(Graphique(page.index, genre, [e], None))
            precedent = (rang, genre)
        for g in groupes:
            g.boite = contenu.union(e.boite for e in g.elements)
        groupes = _reunir_dessins(groupes)
        for g in groupes:
            g.description = _decrire(g, page, textes)
        resultat += groupes
    return resultat


def _genre_trace(e, page, textes) -> str:
    """« decor » pour un filet, un cadre, un fond, une puce ; sinon « dessin »."""
    if e.boite is None:
        return "dessin"
    x0, y0, x1, y1 = e.boite
    if max(x1 - x0, y1 - y0) <= 8 and any(
            _sous(t, (x1, y0 - 6, x1 + 30, y1 + 2)) for t in textes):
        return "decor"                      # puce dessinée devant un texte
    if min(x1 - x0, y1 - y0) <= 3:
        return "decor"
    if not e.rectiligne:
        return "dessin"
    if e.contour_seul:
        return "decor"
    if (x1 - x0) * (y1 - y0) >= 0.8 * page.largeur * page.hauteur:
        return "decor"
    return "decor" if any(_sous(t, e.boite) for t in textes) else "dessin"


def _sous(texte, boite) -> bool:
    c = next(c for c in texte.affichage.caracteres if c.texte.strip())
    return boite[0] - 1 <= c.x <= boite[2] + 1 \
        and boite[1] - 1 <= c.y <= boite[3] + 1


def _proches(a, b, marge) -> bool:
    return bool(a and b) and a[0] - marge <= b[2] and b[0] - marge <= a[2] \
        and a[1] - marge <= b[3] and b[1] - marge <= a[3]


def _reunir_dessins(groupes) -> list:
    """
    Une illustration est faite de nombreux tracés : on réunit les dessins
    voisins, avec les filets qui se trouvent à l'intérieur (axes…).
    """
    dessins: list = []
    autres = []
    for g in groupes:
        if g.genre != "dessin":
            autres.append(g)
            continue
        while True:
            voisin = next((d for d in dessins
                           if _proches(d.boite, g.boite, 10)), None)
            if voisin is None:
                break
            dessins.remove(voisin)
            g.elements = voisin.elements + g.elements
            g.boite = contenu.union([voisin.boite, g.boite])
        dessins.append(g)
    for g in list(autres):
        if g.genre != "decor" or not g.boite:
            continue
        for d in dessins:
            if d.boite and d.boite[0] - 5 <= g.boite[0] \
                    and d.boite[1] - 5 <= g.boite[1] \
                    and g.boite[2] <= d.boite[2] + 5 \
                    and g.boite[3] <= d.boite[3] + 5:
                d.elements += g.elements
                autres.remove(g)
                break
    for d in dessins:
        d.elements.sort(key=lambda e: e.debut)
    return sorted(dessins + autres, key=lambda g: g.elements[0].debut)


def _decrire(g, page, textes) -> str:
    n = len(g.elements)
    nature = {"image": "image",
              "dessin": f"dessin ({n} tracé{'s' if n > 1 else ''})",
              "decor": f"filets, cadres, fonds ou puces ({n})"}[g.genre]
    morceaux = [f"Page {g.page + 1}", nature]
    if g.boite:
        x0, y0, x1, y1 = g.boite
        cm = 2.54 / 72
        morceaux.append(f"{(x1 - x0) * cm:.1f} sur {(y1 - y0) * cm:.1f} cm")
        x = (x0 + x1) / 2 / (page.largeur or 1)
        y = (y0 + y1) / 2 / (page.hauteur or 1)
        vertical = "en haut" if y > 2 / 3 else "en bas" if y < 1 / 3 \
            else "au milieu"
        horizontal = "à gauche" if x < 1 / 3 else "à droite" if x > 2 / 3 \
            else "au centre"
        morceaux.append(f"{vertical}, {horizontal}")
    avant = [t for t in textes if t.debut < g.elements[0].debut]
    if avant:
        # Quelques affichages suffisent à situer l'élément.
        extrait = contenu.assembler([t.affichage for t in avant[-12:]])[-50:]
        morceaux.append(f"après « {extrait.strip()} »")
    else:
        morceaux.append("avant tout texte de la page")
    return ", ".join(morceaux)


def qualifier_graphiques(pdf: pikepdf.Pdf, decisions: dict) -> dict:
    """
    Applique les décisions de l'auditeur.

    decisions : {rang dans graphiques_non_qualifies(): "artefact" | "figure"}.
    Un graphique sans décision reste intact. Une figure est créée sans texte
    alternatif : l'audit la signale tant qu'elle n'est pas décrite.

    Renvoie {'artefacts': n, 'figures': n}.
    """
    _exiger_socle(pdf)
    pages, _ = contenu.analyser(pdf)
    par_page: dict = {}
    for rang, g in enumerate(_graphiques(pages)):
        if decisions.get(rang) in ("artefact", "figure"):
            par_page.setdefault(g.page, []).append((g, decisions[rang]))

    compte = {"artefacts": 0, "figures": 0}
    nouveaux: list = []
    positions: dict = {}
    for index, choix in par_page.items():
        marqueur = _Marqueur(pdf, pages[index])
        for g, decision in choix:
            if decision == "artefact":
                marqueur.artefact(g.elements)
                compte["artefacts"] += 1
            else:
                element = marqueur.baliser(g.elements, "Figure")
                nouveaux.append((index, g.elements[0].debut, element))
                compte["figures"] += 1
        marqueur.ecrire()
        positions.update({(index, mcid): i
                          for mcid, i in marqueur.position.items()})
    _inserer(pdf, nouveaux, positions)
    return compte


def marquer_artefacts(pdf: pikepdf.Pdf) -> dict:
    """
    Déclare décoratifs les seuls filets, cadres, puces et fonds de texte. Les
    images et les dessins restent à décider.
    """
    decisions = {i: "artefact"
                 for i, g in enumerate(graphiques_non_qualifies(pdf))
                 if g.decoratif_probable}
    r = qualifier_graphiques(pdf, decisions)
    return {"pages": len(pdf.pages), "artefacts": r["artefacts"]}


# --------------------------------------------- rendre un élément décoratif

def rendre_decoratif(pdf: pikepdf.Pdf, element) -> None:
    """
    Transforme un élément de structure en véritable artefact : son contenu est
    marqué /Artifact dans la page, il sort de l'arbre et du ParentTree.

    Refuse, sans rien modifier, les cas où l'opération serait fausse.
    """
    index_pages = contenu.index_des_pages(pdf)
    parent = _trouver_parent(pdf, element)
    if parent is None:
        raise BalisageError("Cet élément est introuvable dans l'arbre.")
    page = contenu.page_heritee(parent, index_pages)

    cibles: dict = {}
    for genre, p, mcid in contenu.contenu_structure(
            element, index_pages, page):
        if genre == "annotation":
            raise BalisageError(
                "Cet élément contient un lien ou un champ de formulaire : il "
                "ne peut pas être décoratif.")
        if genre == "forme" or p is None:
            raise BalisageError(
                "Le contenu de cet élément se trouve dans un objet "
                "réutilisable. TagWright ne sait pas encore le traiter.")
        cibles.setdefault(p, set()).add(mcid)

    flux = {p: _flux_artefact(pdf.pages[p], mcids)
            for p, mcids in cibles.items()}

    freres = [k for k in contenu.enfants_structure(parent)
              if not _meme_objet(k, element)]

    for p, instructions in flux.items():
        _ecrire_flux(pdf, pdf.pages[p], instructions)
        if _parents_page(pdf, pdf.pages[p]) is not None:
            _inscrire_parents(pdf, pdf.pages[p],
                              dict.fromkeys(cibles[p], None))
    parent.K = Array(freres)


def _trouver_parent(pdf, element):
    """Cherche dans l'arbre : /P manque ou se trompe dans certains PDF."""
    pile = [(pdf.Root.StructTreeRoot, 0)]
    while pile:
        parent, profondeur = pile.pop()
        for k in contenu.enfants_structure(parent):
            if _meme_objet(k, element):
                return parent
            if isinstance(k, Dictionary) and "/S" in k and profondeur < 200:
                pile.append((k, profondeur + 1))
    return None


def _meme_objet(a, b) -> bool:
    return isinstance(a, Dictionary) and a.is_indirect and b.is_indirect \
        and a.objgen == b.objgen


def _flux_artefact(page, mcids) -> list:
    """Instructions de la page, où ces MCID sont devenus des artefacts."""
    try:
        instructions = contenu.instructions_page(page)
    except PageNonTraitable as e:
        raise BalisageError(f"Page impossible à modifier : {e}") from e
    ressources = contenu.ressources_page(page)
    artefact = pikepdf.ContentStreamInstruction(
        [Name.Artifact], Operator("BMC"))
    sortie: list = []
    pile: list = []            # "cible", "interne", "autre" ou None
    for instruction in instructions:
        op = str(instruction.operator)
        if op in ("BDC", "BMC"):
            mcid = contenu.mcid_de(instruction.operands, ressources) \
                if op == "BDC" else None
            dans_cible = "cible" in pile
            if mcid in mcids:
                if "autre" in pile:
                    raise BalisageError(
                        "Cet élément est imbriqué dans un autre contenu : "
                        "marquez plutôt l'élément qui l'englobe.")
                # Une cible déjà dans une cible perd simplement son marquage.
                pile.append("interne" if dans_cible else "cible")
                if not dans_cible:
                    sortie.append(artefact)
                continue
            if mcid is not None:
                if dans_cible:
                    raise BalisageError(
                        "Cet élément englobe un autre contenu balisé.")
                pile.append("autre")
            else:
                pile.append(None)
        elif op == "EMC":
            if not pile:
                raise BalisageError("Le marquage de la page est mal formé.")
            if pile.pop() == "interne":
                continue
        sortie.append(instruction)
    return sortie
