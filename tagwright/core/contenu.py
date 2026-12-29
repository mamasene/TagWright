"""
Lecture du contenu des pages : ce qui est dessiné, où, et avec quel marquage.

Deux lectures complémentaires du même flux sont mises en correspondance :

  - pikepdf donne la liste exacte des INSTRUCTIONS, celle qu'on pourra
    réécrire. Les chaînes de texte y sont distinguées des opérateurs ;
  - pdfminer.six donne le TEXTE et sa POSITION, en tenant compte des polices
    (ToUnicode, largeurs) et de toutes les matrices.

Le Nième affichage vu par l'un est le Nième vu par l'autre. Si les deux
lectures divergent, la page est refusée (PageNonTraitable) : on préfère ne rien
faire plutôt que d'associer un texte à la mauvaise instruction.

Ce module ne modifie jamais le document.
"""

import io
import math
from collections import Counter
from dataclasses import dataclass, field

import pikepdf
from pdfminer.pdfdevice import PDFTextDevice
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pikepdf import Name


class PageNonTraitable(Exception):
    """La page ne peut pas être analysée de façon sûre."""


# --------------------------------------------------------------------- texte

@dataclass
class Caractere:
    texte: str
    x: float            # origine du caractère, sur la ligne de base
    y: float
    x_fin: float        # origine du caractère suivant
    y_fin: float
    taille: float       # taille réelle, toutes matrices comprises
    cos: float          # direction de l'écriture
    sin: float
    gras: bool
    couleur: object = None    # gris, (r, v, b) ou (c, m, j, n), de 0 à 1


@dataclass
class Affichage:
    """Ce qu'affiche une instruction : un texte (Tj, TJ…) ou un objet (Do)."""
    genre: str                                   # "texte" ou "objet"
    caracteres: list = field(default_factory=list)

    @property
    def texte(self) -> str:
        return "".join(c.texte for c in self.caracteres)

    @property
    def vide(self) -> bool:
        return not self.texte.strip()


class _Lecteur(PDFTextDevice):
    """Reçoit de pdfminer chaque caractère, avec sa matrice complète."""

    def __init__(self, ressources):
        super().__init__(ressources)
        self.affichages = []
        self.profondeur = 0

    def ouvrir(self, genre):
        # Dans un objet (Form XObject), tout revient à l'objet lui-même.
        if self.profondeur == 0:
            self.affichages.append(Affichage(genre))

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs,
                    graphicstate):
        a, b, c, d, e, f = matrix
        try:
            texte = font.to_unichr(cid)
        except Exception:
            texte = "\ufffd"
        avance = font.char_width(cid) * fontsize * scaling
        dx, dy = (0, avance) if font.is_vertical() else (avance, 0)
        norme = math.hypot(a, b) or 1.0
        self.affichages[-1].caracteres.append(Caractere(
            texte=texte,
            x=e + c * rise, y=f + d * rise,
            x_fin=e + c * rise + a * dx + c * dy,
            y_fin=f + d * rise + b * dx + d * dy,
            taille=abs(fontsize) * math.sqrt(abs(a * d - b * c)),
            cos=round(a / norme, 3), sin=round(b / norme, 3),
            gras=_est_gras(font), couleur=graphicstate.ncolor,
        ))
        return avance


def _est_gras(font) -> bool:
    nom = getattr(font, "fontname", "") or ""
    if isinstance(nom, bytes):
        nom = nom.decode("latin-1")
    nom = str(nom).lower()
    return any(m in nom for m in ("bold", "black", "heavy", "gras"))


class _Interprete(PDFPageInterpreter):
    """Numérote les affichages dans l'ordre exact des instructions."""

    def do_TJ(self, seq):
        self.device.ouvrir("texte")
        super().do_TJ(seq)

    def do__w(self, aw, ac, s):
        # pdfminer oublie que cet opérateur passe d'abord à la ligne.
        self.do_T_a()
        super().do__w(aw, ac, s)

    def do_Do(self, xobjid_arg):
        self.device.ouvrir("objet")
        self.device.profondeur += 1
        try:
            super().do_Do(xobjid_arg)
        finally:
            self.device.profondeur -= 1
            # pdfminer laisse la matrice de l'objet active après coup.
            self.device.set_ctm(self.ctm)


def octets(pdf: pikepdf.Pdf) -> bytes:
    """Le document tel qu'il serait enregistré."""
    tampon = io.BytesIO()
    pdf.save(tampon)
    return tampon.getvalue()


def lire_affichages(donnees: bytes, numeros=None) -> list:
    """
    Pour chaque page, la liste des Affichage dans l'ordre du flux, ou None si
    la page est illisible. numeros : les index des pages à lire, sinon toutes.
    """
    pages = []
    ressources = PDFResourceManager()
    for page in PDFPage.get_pages(io.BytesIO(donnees), numeros,
                                  check_extractable=False):
        lecteur = _Lecteur(ressources)
        try:
            _Interprete(ressources, lecteur).process_page(page)
            pages.append(lecteur.affichages)
        except Exception:
            pages.append(None)
    return pages


# -------------------------------------------------------------- instructions

@dataclass
class Element:
    """Un élément visible de la page, et les instructions qui le dessinent."""
    genre: str              # "texte", "image" ou "trace"
    debut: int              # première instruction (incluse)
    fin: int                # dernière instruction (incluse)
    segment: int            # portion de flux sans frontière interne
    boite: tuple | None = None          # (x0, y0, x1, y1)
    affichage: Affichage | None = None
    mcid: int | None = None             # identifiant du marquage qui l'englobe
    artefact: bool = False
    rectiligne: bool = False            # tracé fait d'horizontales/verticales
    contour_seul: bool = False          # tracé sans remplissage

    @property
    def marque(self) -> bool:
        return self.artefact or self.mcid is not None


@dataclass
class Page:
    index: int
    instructions: list
    elements: list
    largeur: float
    hauteur: float


IDENTITE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_TEXTE = {"Tj", "TJ", "'", '"'}
_REMPLIR = {"f", "F", "f*", "B", "B*", "b", "b*"}
_CONTOUR = {"S", "s"}
_CHEMIN = {"m", "l", "c", "v", "y", "re", "h"}
_FRONTIERES = {"BT", "ET", "q", "Q"}


def _multiplier(m, n):
    a, b, c, d, e, f = m
    g, h, i, j, k, m_ = n
    return (a * g + b * i, a * h + b * j, c * g + d * i, c * h + d * j,
            e * g + f * i + k, e * h + f * j + m_)


def _point(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _boite(points):
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def union(boites):
    """Plus petite boîte contenant toutes les autres."""
    boites = [b for b in boites if b]
    if not boites:
        return None
    return (min(b[0] for b in boites), min(b[1] for b in boites),
            max(b[2] for b in boites), max(b[3] for b in boites))


def nom(valeur) -> str:
    """Un nom PDF sans sa barre, même si ses octets ne sont pas de l'UTF-8."""
    if valeur is None:
        return ""
    try:
        return str(valeur).lstrip("/")
    except UnicodeDecodeError:
        return bytes(valeur).decode("latin-1").lstrip("/")


def _herite(page, cle):
    """Valeur d'un attribut de page, éventuellement hérité d'un parent."""
    noeud = page.obj
    for _ in range(50):
        if not isinstance(noeud, pikepdf.Dictionary):
            return None
        if cle in noeud:
            return noeud[cle]
        noeud = noeud.get("/Parent")
    return None


def _repere_initial(page):
    """Matrice, largeur et hauteur : même repère que pdfminer."""
    x0, y0, x1, y1 = (float(v) for v in page.mediabox)
    rotation = int(_herite(page, "/Rotate") or 0) % 360
    if rotation == 90:
        return (0, -1, 1, 0, -y0, x1), y1 - y0, x1 - x0
    if rotation == 180:
        return (-1, 0, 0, -1, x1, y1), x1 - x0, y1 - y0
    if rotation == 270:
        return (0, 1, -1, 0, y1, -x0), y1 - y0, x1 - x0
    return (1, 0, 0, 1, -x0, -y0), x1 - x0, y1 - y0


def cadre_visible(page) -> tuple:
    """La partie visible de la page (CropBox), dans le repère de Page."""
    matrice = _repere_initial(page)[0]
    x0, y0, x1, y1 = (float(v) for v in page.cropbox)
    return _boite([_point(matrice, x, y) for x in (x0, x1) for y in (y0, y1)])


def mcid_de(operandes, ressources):
    """MCID d'un opérateur BDC, ou None. Suit les propriétés nommées."""
    if len(operandes) < 2:
        return None
    proprietes = operandes[1]
    if isinstance(proprietes, pikepdf.Name):
        try:
            proprietes = ressources["/Properties"][str(proprietes)]
        except (KeyError, TypeError, ValueError):
            return None
    if isinstance(proprietes, pikepdf.Dictionary):
        valeur = proprietes.get("/MCID")
        if valeur is not None:
            return int(valeur)
    return None


def instructions_page(page) -> list:
    """Instructions de la page. Les flux multiples sont réunis."""
    if "/Contents" not in page.obj:
        return []
    try:
        return list(pikepdf.parse_content_stream(page))
    except Exception as e:
        raise PageNonTraitable(f"contenu illisible ({e})") from e


def ressources_page(page):
    ressources = _herite(page, "/Resources")
    return ressources if ressources is not None else pikepdf.Dictionary()


def _contient_mcid(objet, vus=None) -> bool:
    """Vrai si un Form XObject, ou l'un de ceux qu'il appelle, est marqué."""
    vus = set() if vus is None else vus
    if objet.is_indirect:
        if objet.objgen in vus:
            return False
        vus.add(objet.objgen)
    ressources = objet.get("/Resources") or pikepdf.Dictionary()
    try:
        for instruction in pikepdf.parse_content_stream(objet):
            if str(instruction.operator) == "BDC" \
                    and mcid_de(instruction.operands, ressources) is not None:
                return True
    except Exception as e:
        raise PageNonTraitable(f"objet illisible ({e})") from e
    objets = ressources.get("/XObject") or pikepdf.Dictionary()
    return any(_contient_mcid(o, vus) for _, o in objets.items()
               if isinstance(o, pikepdf.Stream)
               and o.get("/Subtype") == Name.Form)


def analyser_page(page, index: int, affichages) -> Page:
    """Décrit tous les éléments visibles d'une page."""
    if affichages is None:
        raise PageNonTraitable("texte illisible")
    instructions = instructions_page(page)
    ressources = ressources_page(page)
    objets = ressources.get("/XObject") or pikepdf.Dictionary()
    ctm, largeur, hauteur = _repere_initial(page)

    elements: list = []
    pile_ctm: list = []
    marques: list = []           # (mcid, artefact, instruction)
    suivants = iter(affichages)
    segment = 0
    chemin_debut = None
    chemin_marques = 0
    points: list = []
    rectiligne = True

    def prochain(genre):
        a = next(suivants, None)
        if a is None or a.genre != genre:
            raise PageNonTraitable("les deux lectures du texte divergent")
        return a

    def ajouter(genre, debut, fin, **champs):
        mcids = [m[0] for m in marques if m[0] is not None]
        elements.append(Element(
            genre, debut, fin, segment,
            mcid=mcids[-1] if mcids else None,
            artefact=any(m[1] for m in marques), **champs))

    for i, instruction in enumerate(instructions):
        op = str(instruction.operator)
        args = instruction.operands

        if op in _FRONTIERES or op in ("BDC", "BMC", "EMC"):
            segment += 1

        if op == "q":
            pile_ctm.append(ctm)
        elif op == "Q":
            if pile_ctm:
                ctm = pile_ctm.pop()
        elif op == "cm":
            ctm = _multiplier(tuple(float(v) for v in args), ctm)
        elif op in ("BDC", "BMC"):
            mcid = mcid_de(args, ressources) if op == "BDC" else None
            artefact = bool(args) and args[0] == Name.Artifact
            marques.append((mcid, artefact, i))
        elif op == "EMC":
            if not marques:
                raise PageNonTraitable("marquage mal équilibré")
            marques.pop()

        elif op in _TEXTE:
            attendu = pikepdf.Array if op == "TJ" else pikepdf.String
            if not args or not isinstance(args[-1], attendu):
                raise PageNonTraitable("chaîne de texte invalide")
            ajouter("texte", i, i, affichage=prochain("texte"))
        elif op == "Do":
            affichage = prochain("objet")
            try:
                objet = objets[str(args[0])]
            except KeyError:
                continue
            if objet.get("/Subtype") == Name.Form:
                if not marques or all(m[0] is None and not m[1]
                                      for m in marques):
                    if _contient_mcid(objet):
                        raise PageNonTraitable(
                            "un objet réutilisable contient déjà un marquage")
                matrice = tuple(float(v) for v in
                                objet.get("/Matrix") or IDENTITE)
                x0, y0, x1, y1 = (float(v) for v in objet.BBox)
                repere = _multiplier(matrice, ctm)
            else:
                x0, y0, x1, y1 = 0.0, 0.0, 1.0, 1.0
                repere = ctm
            boite = _boite([_point(repere, x, y)
                            for x in (x0, x1) for y in (y0, y1)])
            ajouter("image" if affichage.vide else "texte", i, i,
                    boite=boite, affichage=affichage)
        elif op == "INLINE IMAGE":
            ajouter("image", i, i, boite=_boite(
                [_point(ctm, x, y) for x in (0, 1) for y in (0, 1)]))
        elif op == "sh":
            ajouter("trace", i, i)

        elif op in _CHEMIN:
            if chemin_debut is None:
                chemin_debut, chemin_marques = i, segment
                points, rectiligne = [], True
            v = [float(x) for x in args]
            if op == "re":
                x, y, w, h = v
                points += [_point(ctm, x, y), _point(ctm, x + w, y),
                           _point(ctm, x + w, y + h), _point(ctm, x, y + h)]
            elif op in ("c", "v", "y"):
                rectiligne = False
                points += [_point(ctm, v[k], v[k + 1])
                           for k in range(0, len(v), 2)]
            elif op in ("m", "l"):
                p = _point(ctm, v[0], v[1])
                if op == "l" and points and \
                        min(abs(p[0] - points[-1][0]),
                            abs(p[1] - points[-1][1])) > 0.5:
                    rectiligne = False
                points.append(p)
        elif op in _REMPLIR or op in _CONTOUR:
            if chemin_debut is not None:
                if chemin_marques != segment:
                    raise PageNonTraitable("tracé coupé par un marquage")
                ajouter("trace", chemin_debut, i, boite=_boite(points),
                        rectiligne=rectiligne, contour_seul=op in _CONTOUR)
            chemin_debut = None
        elif op == "n":
            chemin_debut = None

    if marques:
        raise PageNonTraitable("marquage non refermé")
    if next(suivants, None) is not None:
        raise PageNonTraitable("les deux lectures du texte divergent")
    return Page(index, instructions, elements, largeur, hauteur)


def analyser(pdf: pikepdf.Pdf) -> tuple:
    """
    Analyse toutes les pages. Renvoie (pages, refus) : pages est une liste de
    Page ou None, refus une liste de (numéro de page, raison).
    """
    affichages = lire_affichages(octets(pdf))
    if len(affichages) != len(pdf.pages):
        affichages = [None] * len(pdf.pages)
    pages: list = []
    refus: list = []
    for i, page in enumerate(pdf.pages):
        try:
            pages.append(analyser_page(page, i, affichages[i]))
        except (PageNonTraitable, ValueError, TypeError, AttributeError) as e:
            pages.append(None)
            refus.append((i + 1, str(e)))
    return pages, refus


# ------------------------------------------------------------ texte continu

def reperes_ligne(c: Caractere) -> tuple:
    """
    Position le long de la ligne (début, fin) et position de la ligne, dans le
    sens de l'écriture : la même logique vaut pour un texte tourné.
    """
    return (c.x * c.cos + c.y * c.sin, c.x_fin * c.cos + c.y_fin * c.sin,
            -c.x * c.sin + c.y * c.cos)


def assembler(affichages) -> str:
    """Texte continu d'une suite d'affichages, avec les espaces déduites."""
    morceaux: list = []
    precedent = None
    for affichage in affichages:
        for c in affichage.caracteres:
            if precedent is not None:
                _, fin, ligne = reperes_ligne(precedent)
                debut, _, ligne_c = reperes_ligne(c)
                taille = max(c.taille, precedent.taille, 0.1)
                if abs(ligne_c - ligne) > 0.6 * taille \
                        or debut - fin > 0.18 * taille \
                        or debut - fin < -1.5 * taille:
                    morceaux.append(" ")
            morceaux.append(c.texte)
            precedent = c
    return " ".join("".join(morceaux).replace("\x00", "").split())


def taille_dominante(affichages):
    """Taille de police la plus représentée, ou None."""
    compteur: Counter = Counter()
    for a in affichages:
        for c in a.caracteres:
            if c.texte.strip():
                compteur[round(c.taille, 1)] += 1
    return compteur.most_common(1)[0][0] if compteur else None


@dataclass
class ContenuMarque:
    """Ce que contient une séquence marquée (un MCID)."""
    affichages: list = field(default_factory=list)

    @property
    def texte(self) -> str:
        return assembler(self.affichages)


def contenus_marques(pages) -> dict:
    """{(index de page, mcid): ContenuMarque} pour les pages analysées."""
    resultat: dict = {}
    for page in pages:
        if page is None:
            continue
        for e in page.elements:
            if e.mcid is None or e.artefact:
                continue
            contenu = resultat.setdefault((page.index, e.mcid),
                                          ContenuMarque())
            if e.affichage is not None:
                contenu.affichages.append(e.affichage)
    return resultat


def textes_marques(pdf: pikepdf.Pdf) -> dict:
    """{(index de page, mcid): texte} pour tout le document."""
    return {cle: c.texte
            for cle, c in contenus_marques(analyser(pdf)[0]).items()}


# ------------------------------------------------------ arbre de structure

def index_des_pages(pdf: pikepdf.Pdf) -> dict:
    return {page.obj.objgen: i for i, page in enumerate(pdf.pages)}


def enfants_structure(element) -> list:
    """Le contenu de /K, toujours sous forme de liste."""
    k = element.get("/K")
    if k is None:
        return []
    if isinstance(k, pikepdf.Array):
        return [k[i] for i in range(len(k))]
    return [k]


def page_heritee(element, index_pages):
    """Index de la page de l'élément, ou de son premier ancêtre qui en a une."""
    for _ in range(200):
        if not isinstance(element, pikepdf.Dictionary):
            return None
        if element.get("/Pg") is not None:
            return index_pages.get(element.Pg.objgen)
        element = element.get("/P")
    return None


def contenu_structure(element, index_pages, page=None, profondeur=0):
    """
    Parcourt un élément et ses descendants. Produit des tuples :
      ("mcid", index de page, mcid)   contenu marqué dans une page
      ("forme", None, mcid)           contenu marqué dans un objet
      ("annotation", None, None)      lien, champ de formulaire…
    """
    if profondeur > 200:
        return
    pg = element.get("/Pg")
    if pg is not None:
        page = index_pages.get(pg.objgen)
    for k in enfants_structure(element):
        if isinstance(k, int):
            yield ("mcid", page, k)
        elif not isinstance(k, pikepdf.Dictionary):
            continue
        elif "/MCID" in k:
            if "/Stm" in k:
                yield ("forme", None, int(k.MCID))
                continue
            autre = k.get("/Pg")
            yield ("mcid", index_pages.get(autre.objgen) if autre is not None
                   else page, int(k.MCID))
        elif k.get("/Type") == Name.OBJR:
            yield ("annotation", None, None)
        elif "/S" in k:
            yield from contenu_structure(k, index_pages, page, profondeur + 1)
