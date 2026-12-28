"""
Où se trouve un élément dans la page, et à quoi il ressemble.

Sert à l'aperçu, et à sa description en toutes lettres : un auditeur qui ne voit
pas l'écran doit avoir la même information qu'un auditeur voyant.
"""

from collections import Counter

from pikepdf import Dictionary

from . import contenu, interactifs

CM = 2.54 / 72


def contenus(pdf, element, pages) -> list:
    """[(index de page, élément visible)] pour un élément de structure."""
    index = contenu.index_des_pages(pdf)
    page = contenu.page_heritee(element, index)
    cherches = {(p, m) for g, p, m
                in contenu.contenu_structure(element, index, page)
                if g == "mcid" and p is not None}
    return [(p, e) for p in sorted({p for p, _ in cherches})
            if pages[p] is not None for e in pages[p].elements
            if (p, e.mcid) in cherches and not e.artefact]


def _annotations(pdf, element, profondeur=0):
    index = contenu.index_des_pages(pdf)
    for k in contenu.enfants_structure(element):
        if not isinstance(k, Dictionary):
            continue
        if "/S" in k:
            if profondeur < 200:
                yield from _annotations(pdf, k, profondeur + 1)
        elif isinstance(k.get("/Obj"), Dictionary) and "/Rect" in k.Obj:
            pg = k.get("/Pg") or k.Obj.get("/P")
            p = index.get(pg.objgen) if pg is not None \
                else contenu.page_heritee(element, index)
            if p is not None:
                yield p, interactifs._boite(pdf.pages[p], k.Obj)


def localiser(pdf, element, pages) -> dict:
    """{index de page: (x0, y0, x1, y1)}, origine en bas à gauche."""
    boites: dict = {}
    for p, e in contenus(pdf, element, pages):
        boites.setdefault(p, []).append(interactifs.boite_element(e))
    for p, b in _annotations(pdf, element):
        boites.setdefault(p, []).append(b)
    return {p: u for p, b in sorted(boites.items())
            if (u := contenu.union(b)) is not None}


def situer(pdf, element, pages):
    """
    (pages où l'élément se trouve, sa boîte et ce qu'on en voit sur la
    première), ou None. Le détail s'arrête à la première page : un élément peut
    contenir tout le document.
    """
    par_page: dict = {}
    for p, e in contenus(pdf, element, pages):
        par_page.setdefault(p, ([], []))[0].append(e)
    for p, b in _annotations(pdf, element):
        par_page.setdefault(p, ([], []))[1].append(b)
    numeros = sorted(par_page)
    for i, p in enumerate(numeros):
        elements, annotations = par_page[p]
        boite = contenu.union(
            [interactifs.boite_element(e) for e in elements] + annotations)
        if boite is not None:
            return numeros[i:], boite, elements
    return None


def decrire(pdf, element, pages, lieu=...) -> str:
    """
    « Page 2, en haut à gauche, 8,0 sur 1,2 cm, texte de 12 points… »
    lieu : le résultat de situer(), s'il est déjà connu.
    """
    if pages is None:
        return "Emplacement inconnu : les pages n'ont pas pu être lues."
    if lieu is ...:
        lieu = situer(pdf, element, pages)
    if lieu is None:
        return "Aucun contenu visible localisé."
    numeros, boite, elements = lieu
    p = numeros[0]
    x0, y0, x1, y1 = boite
    morceaux = [f"Page {p + 1}"]
    page = pages[p]
    if page is not None:
        morceaux.append(position(page, boite))
    morceaux.append(f"{(x1 - x0) * CM:.1f} sur {(y1 - y0) * CM:.1f} cm"
                    .replace(".", ","))
    morceaux += apparence(elements)
    if len(numeros) > 1:
        morceaux.append("continue page " + ", ".join(
            str(n + 1) for n in numeros[1:6]))
    return ", ".join(morceaux) + "."


def position(page, boite) -> str:
    x = (boite[0] + boite[2]) / 2 / (page.largeur or 1)
    y = (boite[1] + boite[3]) / 2 / (page.hauteur or 1)
    return ("en haut" if y > 2 / 3 else "en bas" if y < 1 / 3
            else "au milieu") + " " + (
        "à gauche" if x < 1 / 3 else "à droite" if x > 2 / 3 else "au centre")


def apparence(elements) -> list:
    lettres = [c for e in elements if e.affichage is not None
               for c in e.affichage.caracteres if c.texte.strip()]
    if not lettres:
        return ["image"] if any(e.genre == "image" for e in elements) else []
    taille = Counter(round(c.taille, 1) for c in lettres).most_common(1)[0][0]
    resultat = [f"texte de {taille:g} points".replace(".", ",")]
    if sum(c.gras for c in lettres) > len(lettres) / 2:
        resultat.append("gras")
    couleurs = Counter(nommer_couleur(c.couleur) for c in lettres)
    principales = [n for n, _ in couleurs.most_common(2) if n]
    if principales:
        resultat.append("couleur " + " et ".join(principales))
    return resultat


def nommer_couleur(couleur) -> str:
    """Nom approché d'une couleur PDF, ou "" si elle n'est pas connue."""
    try:
        valeurs = [float(v) for v in couleur] \
            if isinstance(couleur, (tuple, list)) else [float(couleur)]
    except (TypeError, ValueError):
        return ""
    if len(valeurs) == 1:
        r = v = b = valeurs[0]
    elif len(valeurs) == 3:
        r, v, b = valeurs
    elif len(valeurs) == 4:
        c, m, j, n = valeurs
        r, v, b = ((1 - x) * (1 - n) for x in (c, m, j))
    else:
        return ""
    haut, bas = max(r, v, b), min(r, v, b)
    if haut - bas < 0.12:
        return "noire" if haut < 0.2 else "gris foncé" if haut < 0.45 \
            else "gris clair" if haut < 0.93 else "blanche"
    ecart = haut - bas
    if haut == r:
        teinte = 60 * (((v - b) / ecart) % 6)
    elif haut == v:
        teinte = 60 * ((b - r) / ecart + 2)
    else:
        teinte = 60 * ((r - v) / ecart + 4)
    nom = next(n for limite, n in (
        (15, "rouge"), (45, "orange"), (70, "jaune"), (165, "verte"),
        (200, "turquoise"), (260, "bleue"), (290, "violette"),
        (345, "rose"), (361, "rouge")) if teinte < limite)
    return nom + (" foncé" if haut < 0.45 else "")
