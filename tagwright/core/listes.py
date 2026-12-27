"""
Construire des listes et des tables des matières à partir de paragraphes.

La détection propose, d'après les puces et les numéros écrits en tête de
paragraphe. L'auditeur peut aussi désigner lui-même les éléments.
"""

import re
from dataclasses import dataclass

from pikepdf import Array, Dictionary, Name

from . import arbre, balisage, contenu
from .balisage import BalisageError

SANS, DISQUE, NOMBRES = "None", "Disc", "Decimal"
NUMEROTATIONS = {
    "Puces": DISQUE, "Nombres (1, 2, 3)": NOMBRES,
    "Lettres (a, b, c)": "LowerAlpha", "Lettres (A, B, C)": "UpperAlpha",
    "Chiffres romains (i, ii, iii)": "LowerRoman",
    "Chiffres romains (I, II, III)": "UpperRoman", "Sans marque": SANS}

_PUCE = re.compile(r"[•◦▪▫‣·●○■□➢➤✓✔\uf0b7\uf0a7\uf0d8]|[-–—*o](?=\s)")
_NUMERO = re.compile(r"\(?(\d{1,3})[.)°](?!\d)")
_LETTRE = re.compile(r"\(?([a-zA-Z])[.)](?=\s)")
# « Introduction ........ 3 »
_ENTREE = re.compile(r".*\w.*?(\.\s?){4,}\s*\d{1,4}\s*")


@dataclass
class Proposition:
    genre: str                 # "liste" ou "sommaire"
    noeuds: list               # NoeudStructure
    numerotation: str = SANS

    @property
    def description(self) -> str:
        nom = {"sommaire": "Table des matières", "liste": "Liste"}[self.genre]
        page = self.noeuds[0].page
        ou = f"page {page + 1}, " if page is not None else ""
        return (f"{nom}, {ou}{len(self.noeuds)} éléments, "
                f"de « {self.noeuds[0].texte[:50]} » "
                f"à « {self.noeuds[-1].texte[:50]} »")


def _marque(texte):
    """(famille, rang, marque) en tête du texte, ou None."""
    texte = texte.lstrip()
    m = _PUCE.match(texte)
    if m:
        return DISQUE, None, m.group()
    m = _NUMERO.match(texte)
    if m:
        return NOMBRES, int(m.group(1)), m.group()
    m = _LETTRE.match(texte)
    if m:
        lettre = m.group(1)
        return ("LowerAlpha" if lettre.islower() else "UpperAlpha",
                ord(lettre.lower()) - 96, m.group())
    return None


def est_marque(texte) -> bool:
    """Ce texte n'est-il qu'une puce ou un numéro, sans rien après ?"""
    m = _marque(texte.strip() + " ")
    return m is not None and m[2] == texte.strip()


def detecter(racine) -> list:
    """Suites de paragraphes voisins qui ressemblent à une liste."""
    propositions: list = []

    def parcourir(noeud):
        courant = None
        rang = None
        for e in noeud.enfants:
            genre = None
            if e.type == "P" and e._objgen and _ENTREE.fullmatch(e.texte):
                genre = ("sommaire", SANS, None)
            elif e.type == "P" and e._objgen and (m := _marque(e.texte)):
                genre = ("liste", m[0], m[1])
            suite = genre and courant and genre[:2] == (
                courant.genre, courant.numerotation) and (
                genre[2] is None or genre[2] == rang + 1)
            if suite:
                courant.noeuds.append(e)
            elif genre and genre[2] in (None, 1):
                courant = Proposition(genre[0], [e], genre[1])
                propositions.append(courant)
            else:
                courant = None
            rang = genre[2] if genre else None
            parcourir(e)

    if racine is not None:
        parcourir(racine)
    return [p for p in propositions if len(p.noeuds) >= 2]


def creer(pdf, propositions, pages) -> None:
    """Applique des propositions de detecter(). pages : contenu.analyser."""
    cles = [[n._objgen for n in p.noeuds] for p in propositions]
    for p, suite in zip(propositions, cles, strict=True):
        elements = [pdf.get_object(c) for c in suite]
        if p.genre == "sommaire":
            creer_sommaire(pdf, elements)
        else:
            creer_liste(pdf, elements, p.numerotation, pages)
            pages = contenu.analyser(pdf)[0]


def creer_liste(pdf, elements, numerotation=SANS, pages=None):
    """
    Transforme des éléments voisins en liste : L, LI, LBody, et Lbl quand la
    puce ou le numéro est dessiné à part. Renvoie l'élément L.
    """
    _exiger_paragraphes(pdf, elements)
    etiquettes = _separer_marques(pdf, elements, pages) if pages else {}
    parent, enfants, i = _place(pdf, elements)
    liste = arbre.nouvel_element(
        pdf, "L", parent,
        A=Dictionary(O=Name.List, ListNumbering=Name("/" + numerotation)))
    items = []
    for e in elements:
        arbre.ancrer(pdf, e)
        li = arbre.nouvel_element(pdf, "LI", liste)
        morceaux = [e]
        if e.objgen in etiquettes:
            page, mcids = etiquettes[e.objgen]
            lbl = arbre.nouvel_element(pdf, "Lbl", li, pdf.pages[page])
            lbl.K = Array(mcids)
            balisage._inscrire_parents(pdf, pdf.pages[page],
                                       dict.fromkeys(mcids, lbl))
            morceaux = [lbl, e]
        e.S = Name.LBody
        arbre.poser(li, morceaux)
        items.append(li)
    arbre.poser(liste, items)
    arbre.poser(parent, enfants[:i] + [liste] + enfants[i + len(elements):])
    return liste


def creer_sommaire(pdf, elements):
    """Transforme des éléments voisins en table des matières (TOC, TOCI)."""
    _exiger_paragraphes(pdf, elements)
    parent, enfants, i = _place(pdf, elements)
    sommaire = arbre.nouvel_element(pdf, "TOC", parent)
    entrees = []
    for e in elements:
        arbre.ancrer(pdf, e)
        entree = arbre.nouvel_element(pdf, "TOCI", sommaire)
        arbre.poser(entree, [e])
        entrees.append(entree)
    arbre.poser(sommaire, entrees)
    arbre.poser(parent, enfants[:i] + [sommaire]
                + enfants[i + len(elements):])
    return sommaire


def _exiger_paragraphes(pdf, elements) -> None:
    for e in elements:
        type_ = arbre.type_de(pdf, e)
        if type_ in arbre.GROUPES or type_ in ("TH", "TD", "LBody", "Lbl"):
            raise BalisageError(
                f"Un élément {type_} ne peut pas devenir un élément de liste. "
                "Choisissez des paragraphes.")


def _place(pdf, elements):
    parent = arbre.parent_de(pdf, elements[0])
    enfants = contenu.enfants_structure(parent)
    i = arbre._rang(enfants, elements[0])
    voisins = enfants[i:i + len(elements)]
    if len(voisins) < len(elements) or any(
            not balisage._meme_objet(a, b)
            for a, b in zip(voisins, elements, strict=True)):
        raise BalisageError("Ces éléments ne se suivent pas.")
    return parent, enfants, i


def _separer_marques(pdf, elements, pages) -> dict:
    """
    Détache la puce ou le numéro quand une instruction le dessine à part.
    Renvoie {objgen de l'élément: (page, MCID de la marque)}. Le contenu des
    pages change : les marques sont insérées en une fois par page.
    """
    index = contenu.index_des_pages(pdf)
    par_page: dict = {}
    for e in elements:
        enfants = contenu.enfants_structure(e)
        if not enfants or e.get("/ActualText") is not None:
            continue
        p, mcid = arbre._mcid(enfants[0], contenu.page_heritee(e, index),
                              index)
        if mcid is None or p is None or pages[p] is None:
            continue
        visibles = [v for v in pages[p].elements
                    if v.mcid == mcid and not v.artefact]
        if any(v.genre != "texte" for v in visibles):
            continue
        marque = _marque(contenu.assembler(
            [v.affichage for v in visibles]))
        if marque is None:
            continue
        for n in range(1, len(visibles) + 1):
            debut = "".join(v.affichage.texte
                            for v in visibles[:n]).strip()
            if debut == marque[2]:
                reste = visibles[n:]
                if any(not v.affichage.vide for v in reste):
                    par_page.setdefault(p, {})[mcid] = (
                        e, [visibles[:n], reste])
                elif len(enfants) > 1:
                    par_page.setdefault(p, {})[mcid] = (e, None)
                break
            if not marque[2].startswith(debut):
                break
    resultat = {}
    for p, contenus in par_page.items():
        a_couper = {m: g for m, (_, g) in contenus.items() if g}
        nouveaux = balisage.remarquer(pdf, pages[p], a_couper) \
            if a_couper else {}
        for mcid, (e, _) in contenus.items():
            tete, corps = nouveaux.get(mcid, ([mcid], []))
            arbre.poser(e, [
                Dictionary(Type=Name.MCR, Pg=pdf.pages[p].obj, MCID=m)
                for m in corps] + contenu.enfants_structure(e)[1:])
            balisage._inscrire_parents(pdf, pdf.pages[p],
                                       dict.fromkeys(corps, e))
            resultat[e.objgen] = (p, tete)
    return resultat
