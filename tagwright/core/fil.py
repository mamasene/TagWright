"""
Le fil de lecture d'une page : ses balises, numérotées dans l'ordre où un
lecteur d'écran les dit, avec leur place sur la page.
"""

from dataclasses import dataclass

from . import contenu, emplacement

_CONTENEURS = {"Document", "Part", "Sect", "Div", "Art", "NonStruct", "Index"}
_NOMS = {
    "H": "Titre", "P": "Paragraphe", "Figure": "Image", "L": "Liste",
    "Table": "Tableau", "TOC": "Sommaire", "Caption": "Légende",
    "BlockQuote": "Citation", "Formula": "Formule", "Link": "Lien",
    "Form": "Champ", "Note": "Note", "Code": "Code",
    **{f"H{n}": f"Titre {n}" for n in range(1, 7)}}


@dataclass
class Etape:
    numero: int
    nom: str
    boite: tuple              # repère de contenu.Page
    a_corriger: bool = False


def lire(pdf, racine, pages, page, a_corriger=(), maximum=60) -> list:
    """
    Les étapes d'une page (index). a_corriger : objgen des éléments fautifs ;
    un bloc l'est aussi quand c'est un de ses descendants qui est en cause.
    """
    if racine is None or pages is None:
        return []
    index = contenu.index_des_pages(pdf)
    a_corriger = set(a_corriger)
    etapes: list = []
    for noeud in _blocs(racine):
        if len(etapes) >= maximum:
            break
        depart = contenu.page_heritee(noeud._obj, index)
        # Peu coûteux : on ne cherche la place que des blocs de cette page.
        if not any(p == page or genre != "mcid" for genre, p, _ in
                   contenu.contenu_structure(noeud._obj, index, depart)):
            continue
        boite = emplacement.localiser(pdf, noeud._obj, pages).get(page)
        if boite is not None:
            etapes.append(Etape(
                len(etapes) + 1, _NOMS.get(noeud.type, noeud.type), boite,
                any(n._objgen in a_corriger for n in _descendance(noeud))))
    return etapes


def _blocs(noeud):
    for e in noeud.enfants:
        if e.type in _CONTENEURS:
            yield from _blocs(e)
        elif e._obj is not None:
            yield e


def _descendance(noeud):
    yield noeud
    for e in noeud.enfants:
        yield from _descendance(e)
