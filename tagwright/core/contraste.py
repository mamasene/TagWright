"""
Mesure du contraste entre le texte et ce qu'il y a derrière.

On ne se fie pas aux couleurs écrites dans le PDF : un fond peut être une image,
un dégradé ou un calque transparent, et une encre nommée ne dit pas sa teinte.
On dessine donc la page deux fois, avec et sans son texte. Les points qui
changent sont le texte ; la seconde image donne le vrai fond, exactement là.

La mesure ne dépend que de l'apparence, que TagWright ne change jamais : elle
reste valable quand on corrige le balisage.
"""

import functools
import itertools
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import pypdfium2
import pypdfium2.raw as pdfium

from .garde_fou import PDFIUM

NORMAL, GRAND = 4.5, 3.0           # WCAG 1.4.3, niveau AA
NORMAL_AAA, GRAND_AAA = 7.0, 4.5   # WCAG 1.4.6, niveau AAA
_ECHELLE = 2.0
_CADRATIN = 90                     # points par cadratin, pour la mesure fine
_INVISIBLE = 3                     # mode de rendu « ni rempli ni tracé »


# ---------------------------------------------------------------- couleurs

@functools.lru_cache(maxsize=100_000)
def luminance(couleur) -> float:
    """Luminance relative (WCAG) d'une couleur (r, v, b) de 0 à 255."""
    r, v, b = (x / 255 / 12.92 if x / 255 <= 0.04045
               else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in couleur)
    return 0.2126 * r + 0.7152 * v + 0.0722 * b


def rapport(a, b) -> float:
    """Contraste de 1 à 21, dans un sens comme dans l'autre."""
    x, y = luminance(a), luminance(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def en_hexa(couleur) -> str:
    return "#{:02X}{:02X}{:02X}".format(*couleur)


def lire_hexa(texte: str):
    """(r, v, b) pour « #1A2B3C », « 1a2b3c » ou « #abc », sinon None."""
    t = texte.strip().lstrip("#")
    if len(t) == 3:
        t = "".join(c * 2 for c in t)
    if len(t) != 6 or any(c not in "0123456789abcdefABCDEF" for c in t):
        return None
    return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))


def en_francais(valeur: float) -> str:
    """« 4,49 pour 1 ». Jamais arrondi vers le haut : 4,499 n'est pas 4,5."""
    return f"{math.floor(valeur * 100) / 100:.2f}".replace(".", ",") \
        + " pour 1"


def proposer(texte, fond, seuil=NORMAL):
    """
    La couleur la plus proche de texte, de même teinte, qui atteint le seuil sur
    ce fond : plus sombre ou plus claire. None si aucune ne convient.
    """
    if rapport(texte, fond) >= seuil:
        return texte
    essais = []
    for cible in ((0, 0, 0), (255, 255, 255)):
        for pas in range(1, 256):
            essai = tuple(round(x + (y - x) * pas / 255)
                          for x, y in zip(texte, cible, strict=True))
            if rapport(essai, fond) >= seuil:
                essais.append((pas * math.dist(texte, cible), essai))
                break
    return min(essais)[1] if essais else None


# ------------------------------------------------------------------ mesure

@dataclass
class Mesure:
    """Un passage de texte de même apparence, sur une ligne."""
    page: int
    texte: str
    boite: tuple                  # repère de contenu.Page
    taille: float
    gras: bool
    couleur: tuple
    fond: tuple
    contraste: float              # le plus faible, si le fond varie
    uni: bool                     # le fond est d'une seule couleur
    origine: tuple = ()           # premier caractère, pour retrouver l'élément
    noeud: object = None          # élément de l'arbre, posé par la règle

    @property
    def grand(self) -> bool:
        return self.taille >= 17.95 or self.gras and self.taille >= 13.95

    @property
    def seuil(self) -> float:
        return GRAND if self.grand else NORMAL

    @property
    def suffisant(self) -> bool:
        return self.contraste >= self.seuil

    @property
    def lisible(self) -> bool:
        """Contient au moins une lettre ou un chiffre."""
        return any(c.isalnum() for c in self.texte)


@dataclass
class Contrastes:
    """Le résultat pour un document."""
    mesures: list = field(default_factory=list)
    caches: set = field(default_factory=set)    # pages au texte invisible
    echecs: dict = field(default_factory=dict)  # {index de page: raison}


def cle(page: int, c) -> tuple:
    return page, round(c.x, 1), round(c.y, 1)


def mesurer(donnees: bytes, pages) -> Contrastes:
    """
    donnees : le document enregistré ; pages : contenu.analyser. Une page que
    TagWright ne sait pas lire figure dans echecs.
    """
    with PDFIUM:
        return _mesurer(donnees, pages)


def _mesurer(donnees, pages) -> Contrastes:
    resultat = Contrastes()
    document = pypdfium2.PdfDocument(donnees)
    try:
        for i, page in enumerate(pages):
            if page is None:
                resultat.echecs[i] = "page illisible"
                continue
            passages = _passages(page)
            if passages:
                try:
                    _mesurer_page(document, page, passages, resultat)
                except (pypdfium2.PdfiumError, ValueError, MemoryError) as e:
                    resultat.echecs[i] = f"rendu impossible ({e})"
    finally:
        document.close()
    return resultat


def _passages(page) -> list:
    """Listes de caractères visibles, coupées par ligne et par style."""
    passages: list = []
    precedent, marque = None, None
    for e in page.elements:
        if e.affichage is None:
            continue
        if marque != (e.mcid, e.artefact):
            precedent, marque = None, (e.mcid, e.artefact)
        for c in e.affichage.caracteres:
            if not c.texte.strip():
                continue
            if precedent is not None \
                    and _suite(precedent, c) and len(passages[-1]) < 80:
                passages[-1].append(c)
            else:
                passages.append([c])
            precedent = c
    return passages


def _suite(a, b) -> bool:
    return (a.couleur == b.couleur and a.gras == b.gras
            and abs(a.taille - b.taille) < 0.5
            and (a.cos, a.sin) == (b.cos, b.sin)
            and math.hypot(b.x - a.x_fin, b.y - a.y_fin) < 3 * a.taille)


def _boite(c) -> tuple:
    """Rectangle du caractère, de la jambe à la hampe."""
    t = c.taille
    coins = [(x - c.sin * h * t, y + c.cos * h * t)
             for x, y in ((c.x, c.y), (c.x_fin, c.y_fin))
             for h in (-0.25, 0.85)]
    xs, ys = zip(*coins, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _reunir(boites) -> tuple:
    a, b, c, d = zip(*boites, strict=True)
    return min(a), min(b), max(c), max(d)


class _Rendu:
    """La page avec et sans texte, à l'échelle voulue."""

    def __init__(self, document, page):
        self.avec = document[page.index]
        self.sans = document[page.index]
        for objet in self.sans.get_objects(max_depth=15):
            if objet.type == pdfium.FPDF_PAGEOBJ_TEXT:
                pdfium.FPDFTextObj_SetTextRenderMode(objet, _INVISIBLE)
        self.largeur, self.hauteur = self.avec.get_size()
        # La boîte de rognage peut décaler l'image par rapport à la page.
        self.x0, self.y0 = _decalage(self.avec, page)

    def image(self, source, echelle, zone=None):
        """zone en points, repère de l'image, origine en bas à gauche."""
        marges = (0, 0, 0, 0) if zone is None else (
            max(0, zone[0]), max(0, zone[1]),
            max(0, self.largeur - zone[2]), max(0, self.hauteur - zone[3]))
        return source.render(scale=echelle, crop=marges).to_pil() \
            .convert("RGB")

    def fermer(self):
        self.avec.close()
        self.sans.close()


def _decalage(page, contenu_page) -> tuple:
    m = page.get_mediabox()
    c = page.get_cropbox()
    rognee = (max(m[0], c[0]), max(m[1], c[1]),
              min(m[2], c[2]), min(m[3], c[3]))
    return {0: (rognee[0] - m[0], rognee[1] - m[1]),
            90: (rognee[1] - m[1], m[2] - rognee[2]),
            180: (m[2] - rognee[2], m[3] - rognee[3]),
            270: (m[3] - rognee[3], rognee[0] - m[0])}[page.get_rotation()]


def _mesurer_page(document, page, passages, resultat) -> None:
    rendu = _Rendu(document, page)
    try:
        avec = rendu.image(rendu.avec, _ECHELLE)
        sans = rendu.image(rendu.sans, _ECHELLE)
        for lettres in passages:
            x0, y0, x1, y1 = _reunir([_boite(c) for c in lettres])
            zone = (x0 - rendu.x0, y0 - rendu.y0, x1 - rendu.x0,
                    y1 - rendu.y0)
            if zone[2] <= 0 or zone[3] <= 0 or zone[0] >= rendu.largeur \
                    or zone[1] >= rendu.hauteur or lettres[0].taille < 1:
                continue                          # hors de la page visible
            cadre = _cadre(zone, _ECHELLE, avec.size)
            r = _comparer(avec.crop(cadre), sans.crop(cadre), 0.9)
            if r is None:
                resultat.caches.add(page.index)
                continue
            taille = lettres[0].taille
            m = Mesure(
                page.index, "", (x0, y0, x1, y1), taille,
                sum(c.gras for c in lettres) * 2 > len(lettres),
                r[0], r[1], r[2], r[3], cle(page.index, lettres[0]))
            # Le lissage affaiblit les traits fins : on agrandit avant
            # d'affirmer un défaut.
            if m.contraste < NORMAL + 0.5:
                echelle = min(_CADRATIN / taille, 30.0,
                              4000 / max(x1 - x0, y1 - y0, 1))
                if echelle > _ECHELLE:
                    fin = _comparer(rendu.image(rendu.avec, echelle, zone),
                                    rendu.image(rendu.sans, echelle, zone),
                                    0.6)
                    if fin is not None:
                        m.couleur, m.fond, m.contraste, m.uni = fin
            m.couleur, m.contraste = _sans_lissage(
                m, lettres[0].couleur)
            m.texte = _texte(lettres)
            resultat.mesures.append(m)
    finally:
        rendu.fermer()


def _sans_lissage(m, declaree) -> tuple:
    """
    Une couleur écrite dans le PDF et presque égale à la couleur mesurée est la
    bonne : l'écart vient du lissage. Un écart plus grand vient d'autre chose,
    par exemple de la transparence, et la mesure l'emporte.
    """
    try:
        valeurs = [float(v) for v in declaree] \
            if isinstance(declaree, (tuple, list)) else [float(declaree)] * 3
    except (TypeError, ValueError):
        return m.couleur, m.contraste
    if len(valeurs) == 3:
        # Près du seuil, la mesure fine est exacte : on ne la corrige pas.
        tolerance = 40 if m.contraste >= NORMAL + 0.5 else 2
        exacte = tuple(round(255 * min(max(v, 0), 1)) for v in valeurs)
        if _ecart(exacte, m.couleur) <= tolerance:
            return exacte, rapport(exacte, m.fond)
    return m.couleur, m.contraste


def _cadre(zone, echelle, taille) -> tuple:
    largeur, hauteur = taille
    x0 = max(0, math.floor(zone[0] * echelle))
    y0 = max(0, math.floor(hauteur - zone[3] * echelle))
    return (min(x0, largeur - 1), min(y0, hauteur - 1),
            min(largeur, max(x0 + 1, math.ceil(zone[2] * echelle))),
            min(hauteur, max(y0 + 1,
                             math.ceil(hauteur - zone[1] * echelle))))


def _texte(lettres) -> str:
    from .contenu import Affichage, assembler
    return assembler([Affichage("texte", lettres)])


def _comparer(avec, sans, rang):
    """
    (couleur, fond, contraste, fond uni) d'un passage, ou None si son texte ne
    se voit pas. rang : quelle part des points, du moins au plus contrasté,
    écarter comme lissage.
    """
    # La limite est aussi la taille de la table réservée : au plus juste.
    limite = sans.width * sans.height
    fonds = sans.getcolors(limite)
    if len(fonds) == 1:
        fond = fonds[0][1]
        points = [(n, c, fond) for n, c in avec.getcolors(limite)
                  if c != fond]
    else:
        points = [(n, c, f) for (c, f), n in Counter(
            zip(_pixels(avec), _pixels(sans), strict=True)).items() if c != f]
    points = [p for p in points if _ecart(p[1], p[2]) > 6]
    if sum(n for n, _, _ in points) < 3:
        return None
    clairs = {max(p[2]) for p in points}
    if max(clairs) - min(clairs) <= 12 and _proches(points):
        return (*_representant(points, rang), True)
    # Le fond varie : on garde la zone la moins favorable, parmi celles qui
    # comptent assez de points pour ne pas être du lissage.
    zones: dict = defaultdict(list)
    for p in points:
        zones[tuple(x // 32 for x in p[2])].append(p)
    total = sum(n for n, _, _ in points)
    grandes = [z for z in zones.values()
               if sum(n for n, _, _ in z) >= 0.08 * total] or [points]
    return (*min((_representant(z, rang) for z in grandes),
                 key=lambda r: r[2]), False)


def _pixels(image) -> list:
    octets = image.tobytes()
    return list(zip(octets[::3], octets[1::3], octets[2::3], strict=True))


def _ecart(a, b) -> int:
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def _proches(points) -> bool:
    premier = points[0][2]
    return all(_ecart(premier, f) <= 12 for _, _, f in points)


def _representant(points, rang) -> tuple:
    """La couleur pleine du texte, une fois écartés les bords lissés."""
    ordonnes = sorted((rapport(c, f), n, c, f) for n, c, f in points)
    vise = rang * sum(n for _, n, _, _ in ordonnes)
    cumuls = itertools.accumulate(n for _, n, _, _ in ordonnes)
    rang_vise = next(i for i, cumul in enumerate(cumuls)
                     if cumul >= vise or i == len(ordonnes) - 1)
    contraste, _, couleur, fond = ordonnes[rang_vise]
    return couleur, fond, contraste


# ---------------------------------------------------------------- synthèse

@dataclass
class Paire:
    """Tous les passages d'un document qui ont la même apparence."""
    mesures: list

    @property
    def pire(self) -> Mesure:
        return min(self.mesures, key=lambda m: m.contraste)

    @property
    def pages(self) -> list:
        return sorted({m.page for m in self.mesures})

    @property
    def ou(self) -> str:
        """« page 2 » ou « pages 1, 2, 5 »"""
        numeros = [str(p + 1) for p in self.pages]
        suite = " et autres" if len(numeros) > 8 else ""
        return ("page " if len(numeros) == 1 else "pages ") \
            + ", ".join(numeros[:8]) + suite

    @property
    def style(self) -> str:
        """« texte de 10 à 12 points, gras »"""
        tailles = sorted({round(m.taille) for m in self.mesures})
        texte = f"texte de {tailles[0]}" + (
            f" à {tailles[-1]}" if len(tailles) > 1 else "") + " points"
        return texte + (", gras" if self.pire.gras else "")


def paires(mesures) -> list:
    """Regroupe par couleurs et par seuil, du moins au plus contrasté."""
    groupes: dict = defaultdict(list)
    for m in mesures:
        groupes[(m.couleur, m.fond if m.uni else None, m.grand,
                 m.uni)].append(m)
    return sorted((Paire(g) for g in groupes.values()),
                  key=lambda p: p.pire.contraste - p.pire.seuil)
