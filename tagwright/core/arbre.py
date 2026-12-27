"""
Restructurer l'arbre : déplacer, envelopper, fusionner, scinder, retirer.

Chaque opération garde le ParentTree cohérent : tout contenu qui change
d'élément y est réinscrit. Le contenu des pages n'est jamais modifié, sauf pour
scinder un paragraphe au milieu : on y insère alors des marques.

Toutes refusent, avant de rien modifier, ce qui donnerait un résultat faux.
"""

from pikepdf import Array, Dictionary, Name

from . import balisage, contenu, rolemap
from .balisage import BalisageError

GROUPES = balisage.GROUPEMENTS | {
    "L", "LI", "TOC", "TOCI", "Table", "THead", "TBody", "TFoot", "TR"}
# Ceux-là doivent garder leur forme exacte.
_TABLEAU = {"THead", "TBody", "TFoot", "TR", "TH", "TD"}
# Éléments qui vivent à l'intérieur d'une ligne de texte.
EN_LIGNE = {"Span", "Link", "Annot", "Reference", "Quote", "Code", "Note",
            "BibEntry", "Form", "Figure", "Formula"}
ROLES_ENVELOPPE = ["Sect", "Div", "Part", "Art", "BlockQuote", "L", "LI",
                   "LBody", "TOC", "TOCI", "Table", "TR", "Caption", "Link",
                   "Note", "NonStruct"]


# ------------------------------------------------------------------- outils

def est_element(k) -> bool:
    return isinstance(k, Dictionary) and "/S" in k


def type_de(pdf, element) -> str:
    return rolemap.resoudre(contenu.nom(element.get("/S")),
                            rolemap.lire_role_map(pdf))


def parent_de(pdf, element):
    parent = balisage._trouver_parent(pdf, element)
    if parent is None:
        raise BalisageError("Cet élément est introuvable dans l'arbre.")
    return parent


def _rang(elements, element) -> int:
    return next(i for i, k in enumerate(elements)
                if est_element(k) and balisage._meme_objet(k, element))


def poser(element, enfants) -> None:
    """Écrit /K et le parent de chaque enfant."""
    if enfants:
        element.K = Array(enfants)
    elif "/K" in element:
        del element.K
    for k in enfants:
        if est_element(k):
            k.P = element


def page_de(pdf, element):
    """Page de l'élément ou d'un ancêtre, ou None."""
    index = contenu.page_heritee(element, contenu.index_des_pages(pdf))
    return None if index is None else pdf.pages[index]


def ancrer(pdf, element) -> None:
    """Écrit la page sur l'élément : ailleurs, il n'en hériterait plus."""
    if "/Pg" not in element:
        page = page_de(pdf, element)
        if page is not None:
            element.Pg = page.obj


def _cle_libre(pdf) -> int:
    racine = pdf.Root.StructTreeRoot
    cle = max([int(racine.get("/ParentTreeNextKey") or 0)]
              + [int(c) + 1 for c in balisage._arbre_parents(pdf)])
    racine.ParentTreeNextKey = cle + 1
    return cle


def relier_objet(pdf, objet, element) -> None:
    """Inscrit une annotation ou un objet dans le ParentTree."""
    parents = balisage._arbre_parents(pdf)
    cle = objet.get("/StructParent")
    if cle is not None and int(cle) in parents:
        actuel = parents[int(cle)]
        # Certains logiciels donnent le même numéro à deux annotations.
        if getattr(actuel, "objgen", None) != element.objgen and any(
                a.get("/StructParent") == cle and a.objgen != objet.objgen
                for page in pdf.pages
                for a in page.obj.get("/Annots", [])
                if isinstance(a, Dictionary)):
            cle = None
    if cle is None:
        objet.StructParent = cle = _cle_libre(pdf)
        parents = balisage._arbre_parents(pdf)
    parents[int(cle)] = element


def nouvel_element(pdf, role, parent=None, page=None, **champs):
    element = pdf.make_indirect(Dictionary(
        Type=Name.StructElem, S=Name("/" + role), **champs))
    if parent is not None:
        element.P = parent
    if page is not None:
        element.Pg = page.obj if hasattr(page, "obj") else page
    return element


def adopter(pdf, elements, source, dest) -> list:
    """
    Prépare des enfants de source à passer sous dest : le contenu direct est
    réinscrit dans le ParentTree, et sa page écrite si elle diffère.
    """
    page = page_de(pdf, source)
    if "/Pg" not in dest and page is not None:
        dest.Pg = page.obj
    page_dest = page_de(pdf, dest)
    resultat = []
    par_page: dict = {}
    for k in elements:
        if isinstance(k, int):
            if page is None:
                raise BalisageError("La page de ce contenu est inconnue.")
            par_page.setdefault(page.index, {})[k] = dest
            if page_dest is None or page_dest.index != page.index:
                k = Dictionary(Type=Name.MCR, Pg=page.obj, MCID=k)
        elif est_element(k):
            ancrer(pdf, k)
        elif isinstance(k, Dictionary) and "/MCID" in k:
            if "/Pg" not in k and page is not None:
                k.Pg = page.obj
            if "/Stm" in k:
                cle = k.Stm.get("/StructParents")
                if cle is not None:
                    parents = balisage._arbre_parents(pdf)[int(cle)]
                    parents[int(k.MCID)] = dest
            elif "/Pg" in k:
                index = contenu.index_des_pages(pdf)[k.Pg.objgen]
                par_page.setdefault(index, {})[int(k.MCID)] = dest
        elif isinstance(k, Dictionary) and "/Obj" in k:
            relier_objet(pdf, k.Obj, dest)
        resultat.append(k)
    for index, mcids in par_page.items():
        balisage._inscrire_parents(pdf, pdf.pages[index], mcids)
    return resultat


def _nommer(pdf, element) -> str:
    return type_de(pdf, element)


# --------------------------------------------------------------- déplacer

def deplacer(pdf, element, avant: bool) -> str:
    """Échange l'élément avec son voisin. Renvoie ce qu'il faut annoncer."""
    parent = parent_de(pdf, element)
    enfants = contenu.enfants_structure(parent)
    i = _rang(enfants, element)
    j = i - 1 if avant else i + 1
    if not 0 <= j < len(enfants):
        raise BalisageError(
            f"C'est déjà le {'premier' if avant else 'dernier'} élément à ce "
            "niveau.")
    voisin = enfants[j]
    enfants[i], enfants[j] = voisin, enfants[i]
    poser(parent, enfants)
    nom = _nommer(pdf, voisin) if est_element(voisin) else "du texte"
    return f"Placé {'avant' if avant else 'après'} {nom}"


def sortir(pdf, element) -> str:
    """
    Remonte l'élément d'un niveau. L'ordre de lecture ne change pas : si
    l'élément était au milieu de son parent, celui-ci est coupé en deux.
    """
    parent = parent_de(pdf, element)
    if not est_element(parent):
        raise BalisageError("Cet élément est déjà au premier niveau.")
    if type_de(pdf, parent) == "Document":
        raise BalisageError("Cet élément est déjà au premier niveau.")
    if type_de(pdf, element) in _TABLEAU:
        raise BalisageError("Cet élément fait partie d'un tableau : le sortir "
                            "casserait le tableau.")
    enfants = contenu.enfants_structure(parent)
    i = _rang(enfants, element)
    suite = enfants[i + 1:]
    if suite and enfants[:i]:
        _refuser_si_remplace(parent, "couper")
    grand = parent_de(pdf, parent)
    nom = _nommer(pdf, parent)
    ancrer(pdf, element)
    fratrie = contenu.enfants_structure(grand)
    r = _rang(fratrie, parent)
    if not enfants[:i]:
        nouveaux = [element, parent] if suite else [element]
        poser(parent, suite)
    else:
        nouveaux = [parent, element]
        if suite:
            nouveaux.append(_copie_vide(pdf, parent))
            poser(nouveaux[-1], adopter(pdf, suite, parent, nouveaux[-1]))
        poser(parent, enfants[:i])
    poser(grand, fratrie[:r] + nouveaux + fratrie[r + 1:])
    return f"Sorti de {nom}"


def entrer(pdf, element) -> str:
    """Place l'élément à la fin de celui qui le précède."""
    parent = parent_de(pdf, element)
    enfants = contenu.enfants_structure(parent)
    i = _rang(enfants, element)
    if i == 0 or not est_element(enfants[i - 1]):
        raise BalisageError("Aucun élément ne précède celui-ci à ce niveau.")
    cible = enfants[i - 1]
    type_cible, type_ = type_de(pdf, cible), type_de(pdf, element)
    accueille = type_cible in GROUPES or type_cible in (
        "LBody", "TH", "TD", "BlockQuote", "Caption", "Note")
    if not accueille and type_ not in EN_LIGNE:
        raise BalisageError(
            f"L'élément précédent est {type_cible} : il ne peut pas contenir "
            f"{type_}.")
    ancrer(pdf, element)
    poser(parent, enfants[:i] + enfants[i + 1:])
    poser(cible, contenu.enfants_structure(cible) + [element])
    return f"Placé dans {type_cible}"


# -------------------------------------------------- envelopper et retirer

def suivants(pdf, element) -> list:
    """L'élément et ceux qui le suivent sans interruption, au même niveau."""
    enfants = contenu.enfants_structure(parent_de(pdf, element))
    resultat = []
    for k in enfants[_rang(enfants, element):]:
        if not est_element(k) or not k.is_indirect:
            break
        resultat.append(k)
    return resultat


def envelopper(pdf, element, nombre: int, role: str):
    """Réunit `nombre` éléments, à partir de celui-ci, dans un nouveau."""
    if role not in ROLES_ENVELOPPE:
        raise BalisageError(f"Rôle non autorisé : {role}")
    concernes = _concernes(pdf, element, nombre)
    parent = parent_de(pdf, element)
    enfants = contenu.enfants_structure(parent)
    i = _rang(enfants, element)
    for k in concernes:
        ancrer(pdf, k)
    enveloppe = nouvel_element(pdf, role, parent)
    poser(enveloppe, concernes)
    poser(parent, enfants[:i] + [enveloppe] + enfants[i + nombre:])
    return enveloppe


def _concernes(pdf, element, nombre) -> list:
    concernes = suivants(pdf, element)[:nombre]
    if nombre < 1 or len(concernes) < nombre:
        raise BalisageError("Il n'y a pas assez d'éléments à la suite.")
    return concernes


def retirer_niveau(pdf, element) -> str:
    """Supprime l'élément mais garde ce qu'il contient, à sa place."""
    parent = parent_de(pdf, element)
    enfants = contenu.enfants_structure(element)
    direct = [k for k in enfants if not est_element(k)]
    if type_de(pdf, element) == "Document":
        raise BalisageError("L'élément Document doit rester.")
    if direct and (not est_element(parent)
                   or type_de(pdf, parent) in GROUPES):
        nom = _nommer(pdf, parent) if est_element(parent) else "la racine"
        raise BalisageError(
            f"Cet élément contient directement du texte ou une image, que "
            f"{nom} ne peut pas porter sans lui. Fusionnez-le avec un voisin, "
            "changez son rôle, ou marquez-le comme décoratif.")
    _refuser_si_remplace(element, "supprimer")
    nom = _nommer(pdf, element)
    freres = contenu.enfants_structure(parent)
    i = _rang(freres, element)
    if direct:
        enfants = adopter(pdf, enfants, element, parent)
    else:
        for k in enfants:
            ancrer(pdf, k)
    poser(parent, freres[:i] + enfants + freres[i + 1:])
    return f"{nom} supprimé, son contenu est conservé" if enfants \
        else f"{nom} vide supprimé"


def _refuser_si_remplace(element, verbe) -> None:
    if element.get("/ActualText") is not None \
            or element.get("/Alt") is not None:
        raise BalisageError(
            f"Cet élément a un texte de remplacement, qui vaut pour tout son "
            f"contenu : impossible de le {verbe} sans le perdre. Effacez "
            "d'abord ce texte.")


# ---------------------------------------------------- fusionner et scinder

def fusionner(pdf, element, nombre: int):
    """Verse dans l'élément le contenu des `nombre - 1` suivants."""
    concernes = _concernes(pdf, element, nombre)
    if nombre < 2:
        raise BalisageError("Il faut au moins deux éléments.")
    types = {type_de(pdf, k) for k in concernes}
    if len(types) > 1 and types & (GROUPES | _TABLEAU | {"Figure"}):
        raise BalisageError(
            "Ces éléments sont de natures différentes : "
            f"{', '.join(sorted(types))}. Leur fusion n'aurait pas de sens.")
    if any(k.get("/ActualText") is not None for k in concernes):
        _refuser_si_remplace(next(
            k for k in concernes if k.get("/ActualText") is not None),
            "fusionner")
    alts = [str(k.Alt).strip() for k in concernes if k.get("/Alt") is not None]
    if alts and "Figure" not in types:
        _refuser_si_remplace(next(
            k for k in concernes if k.get("/Alt") is not None), "fusionner")
    parent = parent_de(pdf, element)
    freres = contenu.enfants_structure(parent)
    i = _rang(freres, element)
    premier = freres[i]
    tout = contenu.enfants_structure(premier)
    ancrer(pdf, premier)
    for k in concernes[1:]:
        tout += adopter(pdf, contenu.enfants_structure(k), k, premier)
    poser(premier, tout)
    if alts:
        premier.Alt = ". ".join(a.rstrip(".") for a in alts if a)
    poser(parent, freres[:i + 1] + freres[i + nombre:])
    return premier


def _copie_vide(pdf, element):
    """Même rôle et mêmes attributs, sans contenu ni identifiant."""
    copie = nouvel_element(pdf, contenu.nom(element.S))
    for cle in ("/Lang", "/A", "/C"):
        if cle in element:
            copie[cle] = element[cle]
    return copie


def points_de_coupe(pdf, element, pages) -> list:
    """
    Où l'élément peut être scindé : [(début de la seconde partie, coupure)].
    Une coupure est (rang de l'enfant, None) ou (rang, 1re instruction).
    """
    index = contenu.index_des_pages(pdf)
    page = contenu.page_heritee(element, index)
    textes = {cle: c.texte for cle, c
              in contenu.contenus_marques(pages).items()}
    points = []
    for i, k in enumerate(contenu.enfants_structure(element)):
        if est_element(k):
            if i:
                texte = " ".join(
                    textes.get((p, m), "") for g, p, m
                    in contenu.contenu_structure(k, index, page)
                    if g == "mcid")
                points.append((f"{_nommer(pdf, k)} : {texte[:80]}", (i, None)))
            continue
        p, mcid = _mcid(k, page, index)
        if mcid is None or p is None or pages[p] is None:
            if i:
                points.append(("Contenu suivant", (i, None)))
            continue
        for rang, ligne in enumerate(_lignes(pages[p], mcid)):
            texte = contenu.assembler([e.affichage for e in ligne])
            if rang:
                points.append((texte[:100], (i, ligne[0].debut)))
            elif i:
                points.append((texte[:100] or "Contenu suivant", (i, None)))
    return points


def _mcid(k, page, index):
    if isinstance(k, int):
        return page, k
    if isinstance(k, Dictionary) and "/MCID" in k and "/Stm" not in k:
        return (index.get(k.Pg.objgen) if "/Pg" in k else page), int(k.MCID)
    return None, None


def _lignes(page, mcid) -> list:
    """Textes de ce MCID, réunis par ligne visible."""
    lignes: list = []
    precedent = None
    for e in page.elements:
        if e.mcid != mcid or e.artefact or e.affichage is None \
                or e.affichage.vide:
            continue
        c = e.affichage.caracteres[0]
        ligne = contenu.reperes_ligne(c)[2]
        if precedent is None or abs(ligne - precedent) > 0.5 * c.taille:
            lignes.append([])
        lignes[-1].append(e)
        precedent = ligne
    return lignes


def scinder(pdf, element, coupure, pages):
    """Coupe l'élément en deux. Renvoie la seconde partie."""
    _refuser_si_remplace(element, "scinder")
    if type_de(pdf, element) == "Document":
        raise BalisageError("L'élément Document ne peut pas être scindé.")
    rang, debut = coupure
    parent = parent_de(pdf, element)
    enfants = contenu.enfants_structure(element)
    if debut is not None:
        index = contenu.index_des_pages(pdf)
        p, mcid = _mcid(enfants[rang],
                        contenu.page_heritee(element, index), index)
        visibles = [e for e in pages[p].elements
                    if e.mcid == mcid and not e.artefact]
        a, b = balisage.remarquer(pdf, pages[p], {mcid: [
            [e for e in visibles if e.debut < debut],
            [e for e in visibles if e.debut >= debut]]})[mcid]
        nouveaux = [Dictionary(Type=Name.MCR, Pg=pdf.pages[p].obj, MCID=m)
                    for m in a + b]
        balisage._inscrire_parents(pdf, pdf.pages[p],
                                   dict.fromkeys(a + b, element))
        enfants[rang:rang + 1] = nouveaux
        rang += len(a)
    if not 0 < rang < len(enfants):
        raise BalisageError("Une des deux parties serait vide.")
    seconde = _copie_vide(pdf, element)
    poser(seconde, adopter(pdf, enfants[rang:], element, seconde))
    poser(element, enfants[:rang])
    freres = contenu.enfants_structure(parent)
    i = _rang(freres, element)
    poser(parent, freres[:i + 1] + [seconde] + freres[i + 1:])
    return seconde


# --------------------------------------------------------------- contrôle

def incoherences(pdf) -> list:
    """
    Compare l'arbre et le ParentTree : chaque contenu doit renvoyer à
    l'élément qui le porte. Liste vide si tout concorde.
    """
    if "/StructTreeRoot" not in pdf.Root:
        return []
    index = contenu.index_des_pages(pdf)
    parents = {}
    for i, page in enumerate(pdf.pages):
        tableau = balisage._parents_page(pdf, page)
        for mcid in range(len(tableau) if tableau is not None else 0):
            if isinstance(tableau[mcid], Dictionary):
                parents[(i, mcid)] = tableau[mcid].objgen
    defauts, vus = [], set()
    pile = [(pdf.Root.StructTreeRoot, None, 0)]
    while pile:
        element, page, profondeur = pile.pop()
        if element.get("/Pg") is not None:
            page = index.get(element.Pg.objgen)
        for k in contenu.enfants_structure(element):
            if est_element(k):
                if not (isinstance(k.get("/P"), Dictionary)
                        and k.P.objgen == element.objgen):
                    defauts.append(f"parent faux : {contenu.nom(k.S)}")
                if profondeur < 200:
                    pile.append((k, page, profondeur + 1))
                continue
            p, mcid = _mcid(k, page, index)
            if mcid is not None:
                if (p, mcid) in vus:
                    defauts.append(f"contenu cité deux fois : {p}, {mcid}")
                vus.add((p, mcid))
                if parents.get((p, mcid)) != element.objgen:
                    defauts.append(f"ParentTree faux : {p}, {mcid}")
            elif isinstance(k, Dictionary) and "/Obj" in k:
                try:
                    lien = balisage._arbre_parents(pdf)[
                        int(k.Obj["/StructParent"])]
                    if lien.objgen != element.objgen:
                        defauts.append("objet relié au mauvais élément")
                except (KeyError, IndexError, AttributeError):
                    defauts.append("objet absent du ParentTree")
    defauts += [f"contenu orphelin : {cle}" for cle in parents
                if cle not in vus]
    return defauts
