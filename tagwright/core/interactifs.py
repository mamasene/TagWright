"""
Baliser les liens, les champs de formulaire et les autres annotations.

Un lien de PDF est un rectangle posé sur la page, sans rapport avec le texte
qu'il recouvre. Pour qu'un lecteur d'écran l'annonce, il faut un élément Link
qui réunit les deux. On retrouve donc le texte sous le rectangle et on le marque
à part. Si le texte ne peut pas être isolé (une même instruction dessine le lien
et ce qui l'entoure), l'élément Link ne contient que le rectangle, avec sa
description : c'est conforme, et signalé.

Les descriptions sont proposées à l'auditeur, qui décide.
"""

from dataclasses import dataclass

from pikepdf import Array, Dictionary, Name, String

from . import arbre, balisage, contenu, regles
from .balisage import BalisageError

LIEN, CHAMP, AUTRE = "lien", "champ", "annotation"
_ROLES = {LIEN: "Link", CHAMP: "Form", AUTRE: "Annot"}
_IGNOREES = ("Popup", "PrinterMark", "TrapNet")


@dataclass
class Interactif:
    page: int                  # index
    rang: int                  # dans /Annots
    genre: str
    balise: bool
    description: str           # celle du document, ou ""
    proposition: str           # déduite de la page, ou ""
    detail: str                # destination, ou nom et nature du champ
    objgen: tuple = (0, 0)     # l'annotation dans le document


def lister(pdf, pages) -> list:
    """Tous les liens, champs et annotations visibles, dans l'ordre."""
    index_struct = _elements_annotations(pdf)
    resultat = []
    for p, page in enumerate(pdf.pages):
        annots = page.obj.get("/Annots")
        if not isinstance(annots, Array):
            continue
        for rang, a in enumerate(annots):
            if not isinstance(a, Dictionary) or regles._cachee(a, page):
                continue
            sous_type = contenu.nom(a.get("/Subtype"))
            if sous_type in _IGNOREES:
                continue
            genre = {"Link": LIEN, "Widget": CHAMP}.get(sous_type, AUTRE)
            lue = pages[p] if pages else None
            boite = _boite(page, a)
            if genre == LIEN:
                texte = _texte_dessous(lue, boite)
                adresse = _destination(pdf, a)
                description = _chaine(a.get("/Contents"))
                proposition = texte.rstrip(" .,;:") or adresse
                detail = adresse or "destination inconnue"
            elif genre == CHAMP:
                description = regles._herite_champ(a, "/TU")
                proposition = etiquette_probable(lue, boite, a)
                detail = f"{_nature(a)} « " \
                    f"{regles._herite_champ(a, '/T') or 'sans nom'} »"
            else:
                description = _chaine(a.get("/Contents"))
                proposition, detail = "", sous_type or "inconnue"
            element = index_struct.get(a.objgen) if a.is_indirect else None
            resultat.append(Interactif(
                p, rang, genre, _dans(pdf, element, _ROLES[genre]),
                description, proposition, detail,
                a.objgen if a.is_indirect else (0, 0)))
    return resultat


def _chaine(valeur) -> str:
    return "" if valeur is None else " ".join(str(valeur).split())


def _elements_annotations(pdf) -> dict:
    """{objgen de l'annotation: élément qui la cite}"""
    resultat: dict = {}
    if "/StructTreeRoot" not in pdf.Root:
        return resultat
    pile = [(pdf.Root.StructTreeRoot, 0)]
    while pile:
        element, profondeur = pile.pop()
        for k in contenu.enfants_structure(element):
            if arbre.est_element(k):
                if profondeur < 200:
                    pile.append((k, profondeur + 1))
            elif isinstance(k, Dictionary) and "/Obj" in k:
                resultat[k.Obj.objgen] = element
    return resultat


def _dans(pdf, element, role) -> bool:
    for _ in range(200):
        if not isinstance(element, Dictionary) or "/S" not in element:
            return False
        if arbre.type_de(pdf, element) == role:
            return True
        element = element.get("/P")
    return False


def _boite(page, annotation):
    """Rectangle de l'annotation, dans le repère du contenu analysé."""
    try:
        x0, y0, x1, y1 = (float(v) for v in annotation.Rect)
    except (AttributeError, TypeError, ValueError):
        return None
    m = contenu._repere_initial(page)[0]
    return contenu._boite([contenu._point(m, x, y)
                           for x in (x0, x1) for y in (y0, y1)])


def _destination(pdf, a) -> str:
    action = a.get("/A")
    if isinstance(action, Dictionary):
        uri = _chaine(action.get("/URI"))
        if uri:
            return uri
        if contenu.nom(action.get("/S")) in ("GoToR", "Launch"):
            return "un autre fichier"
        dest = action.get("/D")
    else:
        dest = a.get("/Dest")
    if isinstance(dest, Array) and len(dest) \
            and isinstance(dest[0], Dictionary):
        p = contenu.index_des_pages(pdf).get(dest[0].objgen)
        if p is not None:
            return f"page {p + 1}"
    return "un autre endroit du document" if dest is not None else ""


def _nature(a) -> str:
    champ = a
    for _ in range(50):
        if "/FT" in champ or not isinstance(champ.get("/Parent"), Dictionary):
            break
        champ = champ.Parent
    genre = contenu.nom(champ.get("/FT"))
    if genre == "Btn":
        drapeaux = int(champ.get("/Ff") or 0)
        return "bouton" if drapeaux & (1 << 16) \
            else "bouton radio" if drapeaux & (1 << 15) else "case à cocher"
    return {"Tx": "champ de texte", "Ch": "liste de choix",
            "Sig": "signature"}.get(genre, "champ")


# ---------------------------------------------------- texte et rectangles

def _caracteres(page):
    for e in page.elements if page is not None else ():
        if e.genre == "texte" and not e.artefact:
            for c in e.affichage.caracteres:
                yield e, c


def _sous(c, boite) -> bool:
    x, y = (c.x + c.x_fin) / 2, (c.y + c.y_fin) / 2 + 0.25 * c.taille
    return boite[0] <= x <= boite[2] and boite[1] <= y <= boite[3]


def _texte_dessous(page, boite) -> str:
    if boite is None:
        return ""
    trouves = [c for _, c in _caracteres(page) if _sous(c, boite)]
    return contenu.assembler([contenu.Affichage("texte", trouves)])


def etiquette_probable(page, boite, annotation=None) -> str:
    """
    Le texte qui sert d'étiquette à un champ : à gauche sur la même ligne,
    sinon juste au-dessus ; à droite d'abord pour une case.
    """
    if page is None or boite is None:
        return ""
    x0, y0, x1, y1 = boite
    lettres = [c for _, c in _caracteres(page)]
    meme_ligne = [c for c in lettres
                  if y0 - 3 <= c.y + 0.25 * c.taille <= y1 + 3]
    gauche = _morceau([c for c in meme_ligne if c.x_fin <= x0 + 2], True)
    droite = _morceau([c for c in meme_ligne if c.x >= x1 - 2], False)
    dessus = [c for c in lettres if y1 - 2 <= c.y <= y1 + 2.5 * c.taille
              and x0 - 5 <= c.x <= x1]
    if dessus:
        ligne = min(c.y for c in dessus)
        dessus = [c for c in dessus if abs(c.y - ligne) < 2]
    au_dessus = contenu.assembler([contenu.Affichage("texte", dessus)])
    case = annotation is not None and _nature(annotation) in (
        "case à cocher", "bouton radio")
    ordre = (droite, gauche, au_dessus) if case \
        else (gauche, au_dessus, droite)
    return next((t for t in ordre if t), "").strip(" :*…._")


def _morceau(lettres, a_gauche) -> str:
    """La suite de texte la plus proche, jusqu'au premier grand vide."""
    lettres.sort(key=lambda c: c.x, reverse=a_gauche)
    garde: list = []
    for c in lettres:
        if garde:
            vide = garde[-1].x - c.x_fin if a_gauche else c.x - garde[-1].x_fin
            if vide > 2 * max(c.taille, 1):
                break
        garde.append(c)
    if a_gauche:
        garde.reverse()
    return contenu.assembler([contenu.Affichage("texte", garde)])


# ---------------------------------------------------------------- balisage

def baliser(pdf, pages, descriptions: dict) -> dict:
    """
    Balise ce qui ne l'est pas et écrit les descriptions.

    descriptions : {(page, rang): texte}. Un texte vide laisse le document tel
    qu'il est. Renvoie {'balises', 'decrits', 'sans_texte'} : le dernier
    compte les liens qui n'ont pas pu être reliés à leur texte.
    """
    balisage._exiger_socle(pdf)
    compte = {"balises": 0, "decrits": 0, "sans_texte": 0}
    presents = lister(pdf, pages)
    for it in presents:
        a = _annotation(pdf, it)
        texte = descriptions.get((it.page, it.rang), "").strip()
        if texte and texte != it.description:
            _decrire(a, it.genre, texte)
            compte["decrits"] += 1
    for p in sorted({it.page for it in presents}):
        pdf.pages[p].obj.Tabs = Name.S
        a_baliser = [it for it in presents if it.page == p and not it.balise]
        if a_baliser:
            _baliser_page(pdf, p, pages[p], a_baliser, compte)
    return compte


def decrire(pdf, page, rang, texte) -> None:
    """Écrit la description d'un seul lien ou champ, sans rien baliser."""
    annotation = pdf.pages[page].obj.Annots[rang]
    genre = CHAMP if annotation.get("/Subtype") == Name.Widget else LIEN
    _decrire(annotation, genre, texte)


def _annotation(pdf, it):
    """L'annotation, rendue indirecte s'il le faut pour être citée."""
    annots = pdf.pages[it.page].obj.Annots
    a = annots[it.rang]
    if not a.is_indirect:
        annots[it.rang] = pdf.make_indirect(a)
        a = annots[it.rang]
    return a


def _decrire(a, genre, texte) -> None:
    if genre != CHAMP:
        a.Contents = String(texte)
        return
    # L'étiquette est celle du champ, pas de chacune de ses cases.
    champ = a
    while "/T" not in champ and isinstance(champ.get("/Parent"), Dictionary):
        champ = champ.Parent
    champ.TU = String(texte)


def _baliser_page(pdf, p, page, a_baliser, compte) -> None:
    objet_page = pdf.pages[p]
    parents = balisage._parents_page(pdf, objet_page)
    boites = {id(it): _boite(objet_page, _annotation(pdf, it))
              for it in a_baliser}

    def porteur(mcid):
        if parents is None or mcid is None or mcid >= len(parents):
            return None
        element = parents[mcid]
        return element if arbre.est_element(element) else None

    # 1. Isoler le texte de chaque lien, en une seule réécriture de la page.
    dessous: dict = {}                       # id(lien) -> éléments visibles
    pris: set = set()
    for it in a_baliser:
        if it.genre == LIEN and page is not None and boites[id(it)]:
            trouves = [e for e in _recouverts(page, boites[id(it)])
                       if id(e) not in pris and porteur(e.mcid) is not None]
            # Un lien à cheval sur plusieurs éléments garde le premier.
            cles = [porteur(e.mcid).objgen for e in trouves]  # type: ignore[union-attr]
            trouves = [e for e, cle in zip(trouves, cles, strict=True)
                       if cle == cles[0]]
            pris |= {id(e) for e in trouves}
            dessous[id(it)] = trouves
    groupes: dict = {}
    proprietaires: dict = {}
    if page is not None:
        lien_de = {id(e): i for i, es in dessous.items() for e in es}
        for mcid in {e.mcid for es in dessous.values() for e in es}:
            suites: list = []
            for e in (e for e in page.elements
                      if e.mcid == mcid and not e.artefact):
                cle = lien_de.get(id(e))
                if not suites or suites[-1][0] != cle:
                    suites.append((cle, []))
                suites[-1][1].append(e)
            groupes[mcid] = suites
    nouveaux = balisage.remarquer(pdf, page, {
        m: [es for _, es in suites] for m, suites in groupes.items()
        if len(suites) > 1}) if groupes else {}

    # 2. Remplacer chaque contenu découpé par ses morceaux.
    index = contenu.index_des_pages(pdf)
    liens: dict = {}
    for mcid, suites in groupes.items():
        element = porteur(mcid)
        enfants = contenu.enfants_structure(element)
        page_element = contenu.page_heritee(element, index)
        rang = next((i for i, k in enumerate(enfants)
                     if arbre._mcid(k, page_element, index) == (p, mcid)),
                    None)
        if rang is None:
            raise BalisageError("L'arbre et la page ne concordent pas.")
        morceaux = nouveaux.get(mcid, [[mcid]])
        remplacement: list = []
        for (cle, _), mcids in zip(suites, morceaux, strict=True):
            refs = [Dictionary(Type=Name.MCR, Pg=objet_page.obj, MCID=m)
                    for m in mcids]
            if cle is None:
                remplacement += refs
                proprietaires.update(dict.fromkeys(mcids, element))
                continue
            if cle not in liens:
                liens[cle] = arbre.nouvel_element(
                    pdf, "Link", element, objet_page, K=Array([]))
                remplacement.append(liens[cle])
            for r in refs:
                liens[cle].K.append(r)
            proprietaires.update(dict.fromkeys(mcids, liens[cle]))
        enfants[rang:rang + 1] = remplacement
        arbre.poser(element, enfants)
    if proprietaires:
        balisage._inscrire_parents(pdf, objet_page, proprietaires)

    # 3. Relier chaque annotation, à sa place dans l'ordre de lecture.
    # `nouveaux` a changé des MCID : les voisins se cherchent par élément.
    actuels = {id(e): (nouveaux[m][n][0] if m in nouveaux else m)
               for m, suites in groupes.items()
               for n, (_, es) in enumerate(suites) for e in es
               if m not in nouveaux or nouveaux[m][n]}
    dernier: dict = {}
    for it in sorted(a_baliser, key=lambda it: _ordre(boites[id(it)])):
        a = _annotation(pdf, it)
        ref = Dictionary(Type=Name.OBJR, Obj=a, Pg=objet_page.obj)
        element = liens.get(id(it))
        ancien = _elements_annotations(pdf).get(a.objgen)
        if element is not None and ancien is not None:
            # Cité ailleurs que dans son lien : une seule citation suffit.
            arbre.poser(ancien, [
                k for k in contenu.enfants_structure(ancien)
                if not (isinstance(k, Dictionary) and "/Obj" in k
                        and k.Obj.objgen == a.objgen)])
        if element is None:
            element = ancien
            if element is not None:          # cité, mais hors du bon rôle
                k = contenu.enfants_structure(element)
                nouveau = arbre.nouvel_element(
                    pdf, _ROLES[it.genre], element, objet_page)
                arbre.poser(element, [
                    nouveau if isinstance(x, Dictionary) and "/Obj" in x
                    and x.Obj.objgen == a.objgen else x for x in k])
                element = nouveau
            else:
                element = arbre.nouvel_element(
                    pdf, _ROLES[it.genre], None, objet_page)
                _placer(pdf, p, page, element, boites[id(it)], actuels,
                        dernier)
            if it.genre == LIEN:
                compte["sans_texte"] += 1
        arbre.poser(element, contenu.enfants_structure(element) + [ref])
        arbre.relier_objet(pdf, a, element)
        compte["balises"] += 1


def _ordre(boite) -> tuple:
    return (-round((boite[1] + boite[3]) / 2 / 6), boite[0]) if boite \
        else (0, 0)


def _recouverts(page, boite) -> list:
    """Éléments visibles qui tiennent (presque) entièrement sous le lien."""
    trouves = []
    for e in page.elements:
        if e.mcid is None or e.artefact:
            continue
        if e.genre == "texte":
            lettres = [c for c in e.affichage.caracteres if c.texte.strip()]
            if lettres and sum(_sous(c, boite) for c in lettres) \
                    >= 0.9 * len(lettres):
                trouves.append(e)
        elif e.boite and _centre_dans(e.boite, boite) \
                and e.boite[2] - e.boite[0] <= 1.2 * (boite[2] - boite[0]):
            trouves.append(e)
    # Les espaces entre deux morceaux du lien lui appartiennent.
    if len(trouves) > 1:
        rangs = {id(e): i for i, e in enumerate(page.elements)}
        debut, fin = rangs[id(trouves[0])], rangs[id(trouves[-1])]
        garde = {id(e) for e in trouves}
        trouves = [e for e in page.elements[debut:fin + 1]
                   if id(e) in garde or (
                       e.mcid == trouves[0].mcid and e.genre == "texte"
                       and not e.artefact and e.affichage.vide)]
    return trouves


def _centre_dans(a, b) -> bool:
    return b[0] <= (a[0] + a[2]) / 2 <= b[2] \
        and b[1] <= (a[1] + a[3]) / 2 <= b[3]


def _placer(pdf, p, page, element, boite, actuels, dernier) -> None:
    """Insère l'élément après le contenu le plus proche dans la page."""
    voisin = _voisin(page, boite)
    mcid = actuels.get(id(voisin), voisin.mcid) if voisin else None
    parents = balisage._parents_page(pdf, pdf.pages[p])
    porteur = parents[mcid] if mcid is not None and parents is not None \
        and mcid < len(parents) else None
    if not arbre.est_element(porteur):
        document = balisage._element_document(pdf)
        arbre.poser(document, contenu.enfants_structure(document) + [element])
        return
    index = contenu.index_des_pages(pdf)
    enfants = contenu.enfants_structure(porteur)
    page_porteur = contenu.page_heritee(porteur, index)
    rang = next((i for i, k in enumerate(enfants)
                 if arbre._mcid(k, page_porteur, index) == (p, mcid)), None)
    # Une image ou un titre ne contient pas de champ : on le place après.
    while rang is None or arbre.type_de(pdf, porteur) in (
            "Figure", "Formula", "Link", "Form", "Annot", "Lbl",
            "H", "H1", "H2", "H3", "H4", "H5", "H6"):
        suivant = arbre.parent_de(pdf, porteur)
        enfants = contenu.enfants_structure(suivant)
        rang = arbre._rang(enfants, porteur)
        porteur = suivant
        if not arbre.est_element(suivant):
            porteur = balisage._element_document(pdf)
            enfants = contenu.enfants_structure(porteur)
            rang = len(enfants) - 1
            break
    assert porteur is not None
    # Plusieurs champs au même endroit : garder leur ordre de lecture.
    cle = (porteur.objgen, rang if mcid is None else mcid)
    rang += 1 + dernier.get(cle, 0)
    dernier[cle] = dernier.get(cle, 0) + 1
    arbre.poser(porteur, enfants[:rang] + [element] + enfants[rang:])


def _voisin(page, boite):
    """
    Le contenu balisé qui précède le champ : sur la même ligne à gauche, sinon
    au-dessus, sinon le plus proche.
    """
    if page is None or boite is None:
        return None
    x0, y0, x1, y1 = boite
    meilleur, note = None, None
    for e in page.elements:
        if e.mcid is None or e.artefact:
            continue
        b = boite_element(e)
        if b is None:
            continue
        dx = max(x0 - b[2], b[0] - x1, 0)
        dy = max(y0 - b[3], b[1] - y1, 0)
        apres = b[3] < y0 or (dy == 0 and b[0] >= x1)
        n = (dy * 3 + dx + (200 if apres else 0))
        if note is None or n <= note:
            meilleur, note = e, n
    return meilleur


def boite_element(e):
    """Boîte d'un élément visible, calculée pour le texte."""
    if e.boite:
        return e.boite
    if e.affichage is None:
        return None
    lettres = [c for c in e.affichage.caracteres if c.texte.strip()]
    if not lettres:
        return None
    return contenu.union(
        (min(c.x, c.x_fin) - 0.2 * c.taille * abs(c.sin),
         min(c.y, c.y_fin) - 0.2 * c.taille * abs(c.cos),
         max(c.x, c.x_fin) + 0.8 * c.taille * abs(c.sin),
         max(c.y, c.y_fin) + 0.8 * c.taille * abs(c.cos)) for c in lettres)


