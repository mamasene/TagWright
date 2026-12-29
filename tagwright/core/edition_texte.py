"""
Modifier le texte d'un élément : corriger une faute, une date, un nom.

C'est la seule opération de TagWright qui change ce qu'on voit. Elle reste donc
étroite et contrôlée :

  - seules les lignes du passage modifié sont réécrites, avec leur police, leur
    taille et leur couleur ;
  - le texte passe à la ligne comme avant ; s'il n'a plus la place, on refuse ;
  - si la police du PDF n'a pas une lettre, le mot entier est écrit avec une
    police du système ;
  - controler() relit ensuite le document : le texte doit être celui demandé, et
    rien d'autre ne doit avoir bougé.

Chaque affichage de texte (Tj, TJ…) est d'abord ramené à des lettres placées
sur une ligne. On compare l'ancien et le nouveau texte, on replace les lettres,
puis on réécrit l'instruction, à sa place dans le flux : le balisage et l'état
graphique qui l'entourent restent les siens.
"""

import difflib
import io
import statistics
import unicodedata
from dataclasses import dataclass, field
from typing import Any

import pikepdf
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pikepdf import Array, Dictionary, Name, Operator, String

from . import contenu, garde_fou, interactifs, police

# Ce qu'un paragraphe peut contenir sans cesser d'être un paragraphe.
_DANS_LA_LIGNE = {
    "Span", "Link", "Reference", "Note", "Em", "Strong", "Quote", "Code",
    "BibEntry", "Lbl", "LBody", "Annot", "Sub", "Ruby", "RB", "RT", "RP",
    "Warichu", "WT", "WP", "Form", "FENote"}
_GROUPES = {"Document", "Part", "Sect", "Div", "Art", "TR", "Table", "THead",
            "TBody", "TFoot", "L", "TOC", "NonStruct"}
_MONTRER = {"Tj", "TJ", "'", '"', "Do"}
# Pour gagner la place qui manque : (largeur des espaces, écart ajouté entre
# les lettres, en fraction de la taille). Au-delà, cela se verrait.
_SERRAGES = ((1, 0), (.85, 0), (.8, -.015), (.75, -.03))
_PLACER = {"Td", "TD", "Tm", "T*", "BT"}


class TexteNonModifiable(Exception):
    """On ne sait pas modifier ce texte sans risque ; dit pourquoi."""


@dataclass
class _Etat:
    """L'état graphique au moment d'une instruction."""
    ctm: tuple
    police: str | None
    corps: float
    espacement: float       # Tc, multiplié par l'échelle horizontale
    mots: float             # Tw, de même
    echelle: float          # Tz / 100


@dataclass
class _Lettre:
    """Un dessin de lettre et sa place le long de la ligne."""
    texte: str
    rang: int                       # instruction qui le dessine
    debut: float = 0.0
    fin: float = 0.0
    hauteur: float = 0.0            # position de la ligne de base
    code: bytes | None = None       # None : à écrire avec l'autre police
    source: Any = None              # le Caractere dont il a l'aspect
    ligne: int = 0
    origine: int | None = None      # place dans l'ancien texte
    avance: float = 0.0
    x: float = 0.0                  # nouvelle place

    @property
    def espace(self) -> bool:
        return self.texte.isspace()


@dataclass
class _Espace:
    """Ce qui sépare deux mots, dessiné ou non."""
    rang: int
    ligne: int
    largeur: float | None           # None : c'était une fin de ligne
    dessin: _Lettre | None = None
    origine: int | None = None
    texte: str = " "
    espace = True


@dataclass
class Texte:
    """Le texte d'un élément, tel qu'on peut le modifier."""
    page: int
    unites: list
    lignes: list                    # (début, fin, hauteur) d'origine
    rangs: list                     # instructions de l'élément
    mcids: set
    sens: tuple                     # (cos, sin)
    releve: object = field(repr=False)

    @property
    def texte(self) -> str:
        return "".join(u.texte for u in self.unites)


# ------------------------------------------------------------------- lecture

class _Lecteur(contenu._Lecteur):
    """Note aussi, pour chaque lettre, sa police, son code et sa matrice."""

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs,
                    graphicstate):
        avance = super().render_char(matrix, font, fontsize, scaling, rise,
                                     cid, ncs, graphicstate)
        c = self.affichages[-1].caracteres[-1]
        c.police, c.cid, c.matrice, c.montee = font, cid, matrix, rise
        return avance


class _Releve:
    """Une page, lue assez finement pour être réécrite."""

    def __init__(self, pdf, donnees, index):
        self.pdf, self.donnees, self.index = pdf, donnees, index
        self.page = pdf.pages[index]
        self.instructions = contenu.instructions_page(self.page)
        self._ressources = PDFResourceManager()
        self._codes: dict = {}
        self._lues = {index}
        affichages = iter(self._lire(index))
        self.affichages: dict = {}
        self.etats: dict = {}
        etat = _Etat(contenu._repere_initial(self.page)[0], None, 0, 0, 0, 1)
        pile, tc, tw = [], 0.0, 0.0
        derive = 0.0
        for i, instruction in enumerate(self.instructions):
            op, args = str(instruction.operator), instruction.operands
            if op == "q":
                pile.append((etat, tc, tw))
            elif op == "Q" and pile:
                etat, tc, tw = pile.pop()
            elif op == "cm":
                etat = _changer(etat, ctm=contenu._multiplier(
                    tuple(float(v) for v in args), etat.ctm))
            elif op == "Tf":
                etat = _changer(etat, police=str(args[0]),
                                corps=float(args[1]))
            elif op == "Tz":
                etat = _changer(etat, echelle=float(args[0]) / 100)
            elif op == "Tc":
                tc = float(args[0])
            elif op == "Tw":
                tw = float(args[0])
            elif op == '"':
                tw, tc = float(args[0]), float(args[1])
            if op in _PLACER or op in ("'", '"'):
                derive = 0.0
            if op not in _MONTRER:
                continue
            etat = _changer(etat, espacement=tc * etat.echelle,
                            mots=tw * etat.echelle)
            a = next(affichages)
            self.affichages[i], self.etats[i] = a, etat
            if op != "Do" and a.caracteres:
                # pdfminer oublie l'espacement entre deux affichages qui se
                # suivent sans déplacement.
                for c in a.caracteres:
                    c.derive = derive
                derive += etat.espacement * _norme(a.caracteres[-1])

    def _lire(self, index) -> list:
        for page in PDFPage.get_pages(io.BytesIO(self.donnees), {index},
                                      check_extractable=False):
            lecteur = _Lecteur(self._ressources)
            contenu._Interprete(self._ressources, lecteur).process_page(page)
            for a in lecteur.affichages:
                for c in a.caracteres:
                    if len(c.texte) == 1 and c.texte != "\ufffd":
                        self._codes.setdefault(id(c.police), {}).setdefault(
                            c.texte, c.cid)
            return lecteur.affichages
        return []

    def objet_police(self, rang):
        """Le dictionnaire PDF de la police en cours à cette instruction."""
        polices = contenu.ressources_page(self.page).get("/Font")
        nom = self.etats[rang].police
        if not nom or not isinstance(polices, Dictionary) \
                or nom not in polices:
            raise TexteNonModifiable("sa police est introuvable.")
        return polices[nom]

    def coder(self, lettre, source, rang):
        """
        Le code de cette lettre dans la police du passage, ou None. Une police
        réduite ne contient que les lettres déjà employées dans le document.
        """
        connus = self._codes.setdefault(id(source.police), {})
        if lettre in connus:
            return connus[lettre]
        objet = self.objet_police(rang)
        if objet.get("/Subtype") in (Name.Type0, Name.Type3) \
                or "+" in contenu.nom(objet.get("/BaseFont")):
            for p in range(min(len(self.pdf.pages), 40)):
                if p not in self._lues:
                    self._lues.add(p)
                    try:
                        self._lire(p)
                    except Exception:
                        continue
                    if lettre in connus:
                        return connus[lettre]
            return None
        premier = int(objet.get("/FirstChar", 0))
        dernier = int(objet.get("/LastChar", 255))
        for code in range(max(premier, 32), min(dernier, 255) + 1):
            try:
                if source.police.to_unichr(code) == lettre \
                        and source.police.char_width(code) > 0:
                    connus[lettre] = code
                    return code
            except Exception:
                continue
        return None


def _changer(etat, **valeurs):
    return _Etat(**{**etat.__dict__, **valeurs})


def _norme(c) -> float:
    a, b = c.matrice[:2]
    return (a * a + b * b) ** 0.5


def _refuser_selon_la_structure(element, index):
    """Un texte de remplacement deviendrait faux ; un tableau n'est pas un
    passage."""
    blocs = [0]

    def parcourir(e, profondeur=0):
        if "/ActualText" in e:
            raise TexteNonModifiable(
                "il porte un texte de remplacement (ActualText), que les "
                "lecteurs d'écran lisent à la place de ce qu'on voit.")
        propre = False
        for k in contenu.enfants_structure(e):
            if isinstance(k, Dictionary) and "/S" in k and profondeur < 200:
                if contenu.nom(k.S) in _DANS_LA_LIGNE:
                    propre = parcourir(k, profondeur + 1) or propre
                elif parcourir(k, profondeur + 1):
                    blocs[0] += 1
            elif isinstance(k, int) or (isinstance(k, Dictionary)
                                        and "/MCID" in k):
                propre = True
        return propre

    if parcourir(element) + blocs[0] > 1:
        raise TexteNonModifiable(
            "il contient plusieurs paragraphes. Choisissez dans l'arbre "
            "celui qu'il faut modifier.")


def peut_etre_modifiable(noeud) -> bool:
    """Réponse rapide, pour l'interface ; lire() tranche."""
    return bool(noeud.texte.strip()) and noeud._obj is not None \
        and noeud.type not in _GROUPES


def passage(element):
    """
    Le paragraphe d'un lien ou d'un mot en gras : modifier un mot peut déplacer
    ceux qui le suivent.
    """
    for _ in range(20):
        parent = element.get("/P")
        if contenu.nom(element.get("/S")) not in _DANS_LA_LIGNE - {
                "Lbl", "LBody"} or not isinstance(parent, Dictionary) \
                or "/S" not in parent or contenu.nom(parent.S) in _GROUPES:
            break
        element = parent
    return element


def lire(pdf, donnees, element, pages) -> Texte:
    """Le texte modifiable d'un élément de structure."""
    element = passage(element)
    index = contenu.index_des_pages(pdf)
    _refuser_selon_la_structure(element, index)
    ordre = [(p, m) for g, p, m in contenu.contenu_structure(
        element, index, contenu.page_heritee(element, index))
        if g == "mcid" and p is not None]
    if not ordre:
        raise TexteNonModifiable("il ne contient aucun texte.")
    if len({p for p, _ in ordre}) > 1:
        raise TexteNonModifiable("il continue sur une autre page.")
    p = ordre[0][0]
    if pages[p] is None:
        raise TexteNonModifiable("sa page n'a pas pu être analysée.")
    try:
        releve = _Releve(pdf, donnees, p)
    except StopIteration:
        raise TexteNonModifiable("sa page n'a pas pu être relue.") from None
    rangs = [e.debut for _, m in ordre for e in pages[p].elements
             if e.mcid == m and not e.artefact and e.genre == "texte"]
    rangs = [r for r in rangs if r in releve.affichages
             and releve.affichages[r].caracteres]
    if not rangs:
        raise TexteNonModifiable(
            "il ne contient aucun texte : c'est peut-être une image de texte.")
    _verifier_marquage(releve, rangs)
    sens = _verifier_lettres(releve, rangs)
    unites, lignes = _assembler(releve, rangs, sens)
    if not unites:
        raise TexteNonModifiable("il ne contient aucun texte.")
    return Texte(p, unites, lignes, rangs, {m for _, m in ordre}, sens, releve)


def _verifier_marquage(releve, rangs):
    ressources = contenu.ressources_page(releve.page)
    pile, vus = [], set(rangs)
    for i, instruction in enumerate(releve.instructions):
        op, args = str(instruction.operator), instruction.operands
        if op in ("BDC", "BMC"):
            proprietes = args[1] if len(args) > 1 else None
            if isinstance(proprietes, Name):
                proprietes = (ressources.get("/Properties") or Dictionary()
                              ).get(str(proprietes))
            pile.append(isinstance(proprietes, Dictionary)
                        and "/ActualText" in proprietes)
        elif op == "EMC" and pile:
            pile.pop()
        elif i in vus and any(pile):
            raise TexteNonModifiable(
                "il porte un texte de remplacement (ActualText).")


def _verifier_lettres(releve, rangs) -> tuple:
    sens: Any = None
    for r in rangs:
        a = releve.affichages[r]
        if a.genre == "objet":
            raise TexteNonModifiable(
                "il est dessiné dans un objet réutilisable, peut-être présent "
                "sur d'autres pages.")
        objet = releve.objet_police(r)
        if objet.get("/Subtype") == Name.Type0 \
                and objet.get("/Encoding") != "/Identity-H":
            raise TexteNonModifiable("sa police a un codage particulier.")
        for c in a.caracteres:
            if c.police.is_vertical() or _de_droite_a_gauche(c.texte):
                raise TexteNonModifiable(
                    "son écriture verticale, ou de droite à gauche, n'est pas "
                    "encore prise en charge.")
            sens = sens or (c.cos, c.sin)
            avance = (c.x_fin - c.x) * c.cos + (c.y_fin - c.y) * c.sin
            if abs(c.cos - sens[0]) > .01 or abs(c.sin - sens[1]) > .01 \
                    or avance < 0:
                raise TexteNonModifiable("ses lignes n'ont pas toutes la même "
                                         "direction.")
    return sens


def _de_droite_a_gauche(texte) -> bool:
    return any(unicodedata.bidirectional(x) in ("R", "AL", "AN")
               for x in texte)


def _assembler(releve, rangs, sens) -> tuple:
    """(lettres et espaces, lignes)"""
    cos, sin = sens
    unites: list = []
    lignes: list = []
    precedente = None
    for r in rangs:
        for c in releve.affichages[r].caracteres:
            debut = c.x * cos + c.y * sin + c.derive
            fin = c.x_fin * cos + c.y_fin * sin + c.derive
            hauteur = -c.x * sin + c.y * cos
            taille = max(c.taille, .1)
            lettre = _Lettre(
                c.texte, r, debut, fin, hauteur, source=c,
                code=c.cid.to_bytes(
                    2 if c.police.is_multibyte() else 1, "big"),
                avance=fin - debut)
            trou = False
            if precedente is None:
                lignes.append([debut, fin, hauteur])
            else:
                haut = max(taille, precedente.source.taille)
                ecart = debut - precedente.fin
                if abs(hauteur - precedente.hauteur) > .6 * haut \
                        or ecart < -1.5 * haut:
                    lignes.append([debut, fin, hauteur])
                    trou = None
                else:
                    trou = ecart > .18 * haut
            lettre.ligne = len(lignes) - 1
            precedente = lettre
            if not lettre.texte.replace("\0", ""):
                continue
            if lettre.espace:
                if unites and unites[-1].espace:
                    unites[-1].dessin = unites[-1].dessin or lettre
                elif unites:
                    unites.append(_Espace(r, unites[-1].ligne, 0.0, lettre))
                continue
            if trou is not False and unites and not unites[-1].espace:
                unites.append(_Espace(unites[-1].rang, unites[-1].ligne, 0.0))
            ligne = lignes[-1]
            ligne[1] = max(ligne[1], fin)
            unites.append(lettre)
    while unites and unites[-1].espace:
        unites.pop()
    for i, u in enumerate(unites):
        u.origine = i
        if u.espace:
            avant, apres = unites[i - 1], unites[i + 1]
            u.largeur = apres.debut - avant.fin \
                if avant.ligne == apres.ligne else None
    # Le vrai début d'une ligne est sa première lettre, pas une espace.
    for u in reversed(unites):
        if not u.espace:
            lignes[u.ligne][0] = u.debut
    return unites, lignes


# ------------------------------------------------------------- comparaison

def normaliser(texte) -> str:
    return " ".join(unicodedata.normalize("NFC", texte).split())


def _comparer(texte, nouveau) -> tuple:
    """(nouvelle suite de lettres et d'espaces, lignes touchées)"""
    unites = texte.unites
    anciens = [(u, j) for u in unites for j in range(len(u.texte))]
    lettres = [u.texte[j] for u, j in anciens]
    suite: list = []
    touchees: set = set()

    def modele(i):
        """La lettre dont une nouvelle lettre prend l'aspect."""
        for j in (i, i - 1, *range(i + 1, len(anciens)), *range(i, -1, -1)):
            if 0 <= j < len(anciens) and not anciens[j][0].espace:
                return anciens[j][0]
        raise TexteNonModifiable("il ne contient aucune lettre.")

    def neuve(lettre, i):
        u = modele(i)
        touchees.add(u.ligne)
        if lettre.isspace():
            suite.append(_Espace(u.rang, u.ligne, None))
        else:
            suite.append(_Lettre(lettre, u.rang, hauteur=u.hauteur,
                                 source=u.source, ligne=u.ligne))

    comparaison = difflib.SequenceMatcher(None, lettres, list(nouveau), False)
    for genre, a0, a1, b0, b1 in comparaison.get_opcodes():
        if genre == "equal":
            for k in range(a0, a1):
                u, j = anciens[k]
                if len(u.texte) == 1:
                    suite.append(u)
                elif k - j >= a0 and k - j + len(u.texte) <= a1:
                    if j == 0:                    # ligature gardée entière
                        suite.append(u)
                else:
                    neuve(u.texte[j], k)
            continue
        for k in range(a0, a1):
            touchees.add(anciens[k][0].ligne)
        for n, k in enumerate(range(b0, b1)):
            if a1 > a0:
                neuve(nouveau[k], min(a0 + n, a1 - 1))
            else:
                # Collé au mot d'avant, sinon au mot d'après.
                colle = a0 > 0 and not anciens[a0 - 1][0].espace
                neuve(nouveau[k], a0 - 1 if colle else a0)
    return suite, touchees


def _mots(suite):
    mot: list = []
    for u in suite:
        if u.espace:
            if mot:
                yield mot
            mot = []
        else:
            mot.append(u)
    if mot:
        yield mot


def _choisir_les_codes(texte, suite) -> dict:
    """
    Donne un code et une largeur aux nouvelles lettres. Renvoie
    {instruction: police du système} pour celles qui en ont besoin.
    """
    releve, secours = texte.releve, {}
    for mot in list(_mots(suite)):
        neuves = [u for u in mot if u.origine is None]
        codes = {}
        for u in neuves:
            if _de_droite_a_gauche(u.texte):
                raise TexteNonModifiable(
                    "l'écriture de droite à gauche n'est pas encore prise en "
                    "charge.")
            codes[id(u)] = releve.coder(u.texte, u.source, u.rang)
        if None not in codes.values():
            for u in neuves:
                code, c = codes[id(u)], u.source
                u.code = code.to_bytes(
                    2 if c.police.is_multibyte() else 1, "big")
                etat = releve.etats[u.rang]
                u.avance = c.police.char_width(code) * abs(etat.corps) \
                    * etat.echelle * _norme(c)
            continue
        # Tout le mot change de police : une seule lettre se verrait.
        for u in mot:
            p = secours.get(u.rang)
            if p is None:
                p = secours[u.rang] = _police_de_secours(
                    releve.objet_police(u.rang))
            if len(u.texte) > 1 or p is None or p.glyphe(u.texte) is None:
                manque = next((x.texte for x in mot
                               if codes.get(id(x), 0) is None), u.texte)
                raise TexteNonModifiable(
                    f"ni la police du document, ni celles de cet ordinateur "
                    f"ne permettent d'écrire « {manque} ».")
            etat = releve.etats[u.rang]
            nouvelle = _Lettre(
                u.texte, u.rang, hauteur=u.hauteur, source=u.source,
                ligne=u.ligne, avance=p.largeur(p.glyphe(u.texte))
                * abs(etat.corps) * etat.echelle * _norme(u.source))
            suite[next(k for k, x in enumerate(suite) if x is u)] = nouvelle
    return secours


def _police_de_secours(objet):
    nom = contenu.nom(objet.get("/BaseFont")).lower()
    if "/DescendantFonts" in objet:
        objet = objet.DescendantFonts[0]
    drapeaux = int((objet.get("/FontDescriptor") or Dictionary()
                    ).get("/Flags", 0))
    fixe = drapeaux & 1 or any(m in nom for m in ("cour", "mono", "consol"))
    # Beaucoup de logiciels déclarent « serif » à tort : le nom l'emporte.
    sans = any(m in nom for m in ("sans", "arial", "helvet", "calibri",
                                  "verdana", "segoe", "aptos", "tahoma"))
    genre = police.FIXE if fixe else police.SERIF \
        if not sans and (drapeaux & 2 or "times" in nom or "serif" in nom) \
        else police.SANS
    return police.trouver(
        genre, any(m in nom for m in ("bold", "black", "heavy", "gras")),
        bool(drapeaux & 64) or "ital" in nom or "obli" in nom)


# ------------------------------------------------------------ mise en place

class _Mise:
    """Replace les lettres sur les lignes, et passe à la ligne au besoin."""

    def __init__(self, texte, suite, touchees, page, serrage=(1, 0)):
        self.texte, self.page, self.serrage = texte, page, serrage
        self.lignes = [list(x) for x in texte.lignes]
        self.contenus: list = [[] for _ in self.lignes]
        for u in suite:
            self.contenus[u.ligne].append(u)
        self.touchees = set(touchees)
        self.taille = max(u.source.taille for u in texte.unites
                          if not u.espace)
        self._obstacles = self._relever_obstacles()
        self.droite = max(x[1] for x in self.lignes)
        if len(self.lignes) == 1:
            self.droite = max(self.droite, self._marge_droite())
        self._pleines = self._lignes_pleines()

    # --------------------------------------------------------- place libre
    def _relever_obstacles(self) -> list:
        if abs(self.texte.sens[0] - 1) > .01:
            return []
        siens = set(self.texte.rangs)
        return [(b, e.genre) for e in self.page.elements
                if e.debut not in siens
                and (b := interactifs.boite_element(e)) is not None]

    def _marge_droite(self) -> float:
        if abs(self.texte.sens[0] - 1) > .01:
            return 0.0                     # texte tourné : sa seule longueur
        textes = [b for b, genre in self._obstacles if genre == "texte"]
        gauche = min([b[0] for b in textes] + [self.lignes[0][0]])
        return max([b[2] for b in textes]
                   + [self.page.largeur - max(gauche, 0)])

    def _limite(self, i) -> float:
        """Jusqu'où cette ligne peut aller sans toucher autre chose."""
        debut, fin, t = self.lignes[i]
        bas, haut = t - .2 * self.taille, t + .75 * self.taille
        limite = max(self.droite, fin)
        for (x0, y0, x1, y1), _ in self._obstacles:
            if y0 >= haut or y1 <= bas:
                continue
            if x0 <= debut + .5 and x1 >= fin - .5:      # cellule, encadré
                limite = min(limite, max(x1 - .2 * self.taille, fin))
            elif x0 >= fin - .5:
                limite = min(limite, max(x0 - .25 * self.taille, fin))
        return limite

    def _nouvelle_ligne(self):
        """Une ligne de plus sous la dernière, si la place est libre."""
        debut, _, t = self.lignes[-1]
        pas = self.lignes[-2][2] - t if len(self.lignes) > 1 \
            else 1.2 * self.taille
        if abs(self.texte.sens[0] - 1) > .01 or not 0 < pas < 4 * self.taille:
            return False
        t2 = t - pas
        bas, haut = t2 - .25 * self.taille, t2 + .75 * self.taille
        if bas < .04 * self.page.hauteur:
            return False
        for (x0, y0, x1, y1), _ in self._obstacles:
            contient = x0 <= debut + .5 and y1 >= t + .5 * self.taille
            if contient and y0 <= bas:
                continue
            if y0 < haut and y1 > bas and x0 < self.droite and x1 > debut:
                return False
        self.lignes.append([debut, debut, t2])
        self.contenus.append([])
        self._pleines.append(False)
        return True

    def _lignes_pleines(self) -> list:
        """
        Une ligne est pleine si le premier mot de la suivante n'y tenait pas.
        Sinon le retour à la ligne était voulu : une adresse, un poème.
        """
        premiers: dict = {}
        for mot in _mots(self.texte.unites):
            premiers.setdefault(mot[0].ligne, mot[-1].fin - mot[0].debut)
        return [i + 1 in premiers and self.lignes[i][1] + .2 * self.taille
                + premiers[i + 1] > self.droite
                for i in range(len(self.lignes))]

    # ------------------------------------------------------------ longueurs
    def _largeur_espace(self, u, i) -> float:
        connues = [x.largeur for x in self.texte.unites if x.espace
                   and x.ligne == i and x.largeur
                   and x.largeur < .7 * self.taille]
        return statistics.median(connues) if connues else .27 * self.taille

    def _poser(self, i) -> float:
        """Place les lettres de la ligne ; renvoie sa fin."""
        x, precedente = self.lignes[i][0], None
        fin = x
        espaces, lettres = self.serrage
        for u in self.contenus[i]:
            if u.espace:
                x += (u.largeur or self._largeur_espace(u, i)) * espaces
                precedente = u
                continue
            if precedente is not None and not precedente.espace:
                if None not in (u.origine, precedente.origine) \
                        and u.origine == precedente.origine + 1:
                    x += u.debut - precedente.fin        # crénage d'origine
                else:
                    x += self.texte.releve.etats[u.rang].espacement \
                        * _norme(u.source)
                x += lettres * self.taille
            u.x = x
            x = fin = u.x + u.avance
            precedente = u
        return fin

    @staticmethod
    def _coupures(contenu_ligne) -> list:
        """Rangs des espaces où l'on peut passer à la ligne."""
        def ferme(texte):
            return texte[:1] in ":;!?»%€"
        return [k for k, u in enumerate(contenu_ligne)
                if u.espace and 0 < k < len(contenu_ligne) - 1
                and not (u.dessin and u.dessin.texte in "\u00a0\u202f")
                and not ferme(contenu_ligne[k + 1].texte)
                and contenu_ligne[k - 1].texte[-1:] != "«"]

    def _alleger(self, i):
        """Retire les espaces en tête de ligne ou en double."""
        ligne = self.contenus[i]
        ligne[:] = [u for k, u in enumerate(ligne)
                    if not u.espace or k and not ligne[k - 1].espace]

    # --------------------------------------------------------------- calcul
    def calculer(self) -> list:
        """Les lettres placées, ligne par ligne."""
        i = 0
        while i < len(self.contenus):
            if i in self.touchees:
                self._remplir(i)
            i += 1
        return self.contenus

    def _remplir(self, i):
        self._alleger(i)
        limite = self._limite(i) + .1 * self.taille
        self._remonter(i, limite)
        self._alleger(i)
        fin = self._poser(i)
        reportees: list = []
        while fin > limite:
            coupures = self._coupures(self.contenus[i])
            if not coupures:
                raise TexteNonModifiable(self._trop_long(fin - limite))
            k = coupures[-1]
            reportees = self.contenus[i][k + 1:] + (
                [_Espace(self.contenus[i][k].rang, i, None)]
                + reportees if reportees else [])
            # L'espace dessinée reste en bout de ligne : elle sépare les mots
            # pour les logiciels qui lisent le texte.
            del self.contenus[i][k + 1:]
            fin = self._poser(i)
        if not reportees:
            return
        if i + 1 == len(self.contenus) and not self._nouvelle_ligne():
            raise TexteNonModifiable(self._trop_long(
                sum(u.avance for u in reportees if not u.espace)))
        suivante = self.contenus[i + 1]
        if suivante:
            reportees.append(_Espace(reportees[-1].rang, i + 1, None))
        self.contenus[i + 1] = reportees + suivante
        self.touchees.add(i + 1)
        self._pleines[i] = True

    def _remonter(self, i, limite):
        """Rappelle les mots de la ligne suivante si on a libéré la place."""
        while self._pleines[i] and i + 1 < len(self.contenus):
            self._alleger(i + 1)
            suivante = self.contenus[i + 1]
            if not suivante:
                # Ligne vidée : ce qui suit remonte d'autant.
                k = next((k for k in range(i + 2, len(self.contenus))
                          if self.contenus[k]), None)
                if k is None:
                    return
                self.contenus[i + 1] = self.contenus[k]
                self.contenus[k] = []
                self.touchees |= {i + 1, k}
                self._pleines[i + 1] = self._pleines[k]
                continue
            n = next((k for k, u in enumerate(suivante) if u.espace),
                     len(suivante))
            actuelle = self.contenus[i]
            essai = list(actuelle)
            if essai and not essai[-1].espace:
                essai.append(_Espace(essai[-1].rang, i, None))
            essai += suivante[:n]
            self.contenus[i] = essai
            if self._poser(i) > limite:
                self.contenus[i] = actuelle
                return
            self.contenus[i + 1] = suivante[n:]
            self.touchees.add(i + 1)

    def _trop_long(self, exces) -> str:
        n = max(round(exces / (.5 * self.taille)), 1)
        return (f"le nouveau texte est trop long d'environ {n} caractère(s) "
                "pour la place disponible. Raccourcissez-le.")


# --------------------------------------------------------------- réécriture

def _inverser(m) -> tuple:
    a, b, c, d, e, f = m
    det = a * d - b * c
    if abs(det) < 1e-12:
        raise TexteNonModifiable("sa mise en page est trop particulière.")
    return (d / det, -b / det, -c / det, a / det,
            (c * f - d * e) / det, (b * e - a * f) / det)


class _Ecrivain:

    def __init__(self, texte, contenus, lignes, touchees, secours):
        self.t, self.releve = texte, texte.releve
        self.polices = {}                 # police du système -> nom
        self._lettres: dict = {}
        self.secours = secours
        self.segments: dict = {}          # instruction -> [lettres alignées]
        hauteurs = texte.lignes
        for i, contenu_ligne in enumerate(contenus):
            if i not in touchees:
                continue
            for k, u in enumerate(contenu_ligne):
                if u.espace:
                    u = self._espace(contenu_ligne, k)
                    if u is None:
                        continue
                # L'écart d'un exposant à sa ligne est conservé.
                hauteur = lignes[i][2] + (u.source_hauteur
                                          if hasattr(u, "source_hauteur")
                                          else u.hauteur
                                          - hauteurs[u.ligne][2])
                self.segments.setdefault(u.rang, []).append((u, hauteur))
        # Une instruction touchée est réécrite en entier.
        rangs = {u.rang for u in texte.unites if u.ligne in touchees}
        self.rangs = rangs | set(self.segments)
        for i, contenu_ligne in enumerate(contenus):
            if i in touchees:
                continue
            for u in contenu_ligne:
                u = u.dessin if u.espace else u
                if u is not None and u.rang in self.rangs:
                    u.x = u.debut
                    self.segments.setdefault(u.rang, []).append(
                        (u, u.hauteur))

    def _espace(self, ligne, k):
        """La lettre « espace » à dessiner, s'il y en a une dans la police."""
        u = ligne[k]
        if k == 0:
            return None
        avant = ligne[k - 1]
        d = u.dessin
        if d is None or d.rang != avant.rang and avant.code is None:
            if u.origine is not None and u.largeur is not None:
                return None                      # espace déduite d'un écart
            try:
                code = self.releve.coder(" ", avant.source, avant.rang)
            except TexteNonModifiable:
                code = None
            if code is None:
                return None
            d = _Lettre(" ", avant.rang, source=avant.source,
                        code=code.to_bytes(
                            2 if avant.source.police.is_multibyte() else 1,
                            "big"))
            etat = self.releve.etats[avant.rang]
            d.avance = avant.source.police.char_width(code) \
                * abs(etat.corps) * etat.echelle * _norme(avant.source)
        d.x = avant.x + avant.avance
        d.source_hauteur = avant.hauteur \
            - self.t.lignes[avant.ligne][2]
        return d

    def _nom_police(self, p) -> str:
        if id(p) not in self.polices:
            self.polices[id(p)] = (
                f"/TagWright{len(self.polices) + 1}", p)
            presentes = contenu.ressources_page(self.releve.page).get(
                "/Font") or Dictionary()
            n = len(self.polices)
            while f"/TagWright{n}" in presentes:
                n += 1
            self.polices[id(p)] = (f"/TagWright{n}", p)
        return self.polices[id(p)][0]

    def _montrer(self, rang) -> list:
        """Les instructions qui dessinent les lettres d'une instruction."""
        etat = self.releve.etats[rang]
        lettres = self.segments.get(rang, [])
        resultat, groupe = [], []

        def finir():
            if groupe:
                resultat.extend(self._un_groupe(groupe, etat))
                groupe.clear()

        for u, hauteur in lettres:
            if groupe:
                avant, h = groupe[-1]
                if abs(h - hauteur) > .001 or u.x < avant.x - .5 \
                        or (u.code is None) != (avant.code is None):
                    finir()
            groupe.append((u, hauteur))
        finir()
        return resultat

    def _un_groupe(self, groupe, etat) -> list:
        premiere, hauteur = groupe[0]
        c = premiere.source
        echelle = _norme(c)
        instructions = [_placer(self._matrice(
            c, premiere.x, hauteur), etat.ctm)]
        p = self.secours.get(premiere.rang) if premiere.code is None else None
        if p is not None:
            nom = self._nom_police(p)
            self._lettres.setdefault(nom, set()).update(
                u.texte for u, _ in groupe)
            instructions.insert(0, _instruction("Tf", Name(nom), etat.corps))
        morceaux = Array()
        chaine, plume = b"", premiere.x
        for u, _ in groupe:
            ecart = u.x - plume
            if abs(ecart) > .001:
                if chaine:
                    morceaux.append(String(chaine))
                    chaine = b""
                morceaux.append(round(-ecart * 1000 / (
                    echelle * abs(etat.corps) * etat.echelle), 3))
            code = u.code if p is None \
                else p.glyphe(u.texte).to_bytes(2, "big")
            chaine += code
            plume = u.x + u.avance + etat.espacement * echelle
            if code == b" ":
                plume += etat.mots * echelle
        morceaux.append(String(chaine))
        instructions.append(_instruction("TJ", morceaux))
        if p is not None:
            instructions.append(
                _instruction("Tf", Name(etat.police), etat.corps))
        return instructions

    def _matrice(self, c, s, t) -> tuple:
        cos, sin = self.t.sens
        a, b, cc, d = c.matrice[:4]
        return (a, b, cc, d, s * cos - t * sin - cc * c.montee,
                s * sin + t * cos - d * c.montee)

    def ecrire(self, pdf):
        """Remplace le flux de la page."""
        sortie: list = []
        actif = False           # une instruction du bloc a déjà changé
        for i, instruction in enumerate(self.releve.instructions):
            op = str(instruction.operator)
            if op == "BT":
                actif = False
            if op not in _MONTRER or op == "Do" \
                    or not (actif or i in self.rangs):
                sortie.append(instruction)
                continue
            actif = True
            if op == '"':
                sortie += [_instruction("Tw", instruction.operands[0]),
                           _instruction("Tc", instruction.operands[1])]
            if i in self.rangs:
                sortie += self._montrer(i)
                continue
            # Inchangée, mais elle pouvait dépendre de la précédente : on lui
            # redonne sa place exacte.
            caracteres = self.releve.affichages[i].caracteres
            if not caracteres:
                sortie.append(_instruction("TJ", Array()))
                continue
            c = caracteres[0]
            if c.police.is_vertical():
                raise TexteNonModifiable(
                    "une écriture verticale se trouve dans le même bloc.")
            a, b = c.matrice[:2]
            n = _norme(c)
            m = (*c.matrice[:4], c.matrice[4] + c.derive * a / n,
                 c.matrice[5] + c.derive * b / n)
            sortie.append(_placer(m, self.releve.etats[i].ctm))
            valeur = instruction.operands[-1]
            if op == "TJ":
                elements = list(valeur)
                while elements and not isinstance(elements[0], String):
                    elements.pop(0)
                valeur = Array(elements)
            sortie.append(_instruction("TJ" if op == "TJ" else "Tj", valeur))
        self._ajouter_les_polices(pdf)
        self.releve.page.obj.Contents = pdf.make_stream(
            pikepdf.unparse_content_stream(sortie))

    def _ajouter_les_polices(self, pdf):
        if not self.polices:
            return
        ressources = contenu.ressources_page(self.releve.page)
        if "/Font" not in ressources:
            ressources.Font = Dictionary()
        for nom, p in self.polices.values():
            ressources.Font[nom] = p.objet(pdf, self._lettres[nom])


def _instruction(op, *operandes):
    return pikepdf.ContentStreamInstruction(list(operandes), Operator(op))


def _placer(matrice, ctm):
    return _instruction("Tm", *(
        round(v, 6) for v in contenu._multiplier(matrice, _inverser(ctm))))


# ------------------------------------------------------------------- liens

def _suivre_les_liens(texte, contenus, lignes):
    """La zone cliquable d'un lien suit les mots qu'elle couvrait."""
    page = texte.releve.page
    cos, sin = texte.sens
    for a in page.obj.get("/Annots", []):
        boite = interactifs._boite(page, a) if isinstance(a, Dictionary) \
            else None
        if boite is None:
            continue
        x0, y0, x1, y1 = boite
        dessous = []
        for u in texte.unites:
            if u.espace:
                continue
            s, t = (u.debut + u.fin) / 2, u.hauteur + .25 * u.source.taille
            x, y = s * cos - t * sin, s * sin + t * cos
            if x0 <= x <= x1 and y0 <= y <= y1:
                dessous.append(u)
        if not dessous:
            continue
        places = {u.origine: (u.x - u.debut,
                              lignes[i][2] - texte.lignes[u.ligne][2])
                  for i, ligne in enumerate(contenus) for u in ligne
                  if not u.espace and u.origine is not None}
        ecarts = [places[u.origine] for u in dessous if u.origine in places]
        if ecarts and all(abs(s) < .3 and abs(t) < .3 for s, t in ecarts):
            continue
        if not ecarts or abs(cos - 1) > .01 \
                or int(contenu._herite(page, "/Rotate") or 0) % 360 \
                or max(t for _, t in ecarts) - min(t for _, t in ecarts) > .3 \
                or len({u.ligne for u in dessous}) > 1:
            raise TexteNonModifiable(
                "un lien se trouve dans le passage à déplacer, et sa zone "
                "cliquable ne peut pas suivre.")
        gauche, droite, monte = ecarts[0][0], ecarts[-1][0], ecarts[0][1]
        r = [float(v) for v in a.Rect]
        a.Rect = Array([round(v, 3) for v in (
            min(r[0], r[2]) + gauche, min(r[1], r[3]) + monte,
            max(r[0], r[2]) + droite, max(r[1], r[3]) + monte)])
        if "/QuadPoints" in a:
            x0, y0, x1, y1 = (float(v) for v in a.Rect)
            a.QuadPoints = Array([x0, y1, x1, y1, x0, y0, x1, y0])


# --------------------------------------------------------------- opération

def modifier(pdf, donnees, element, pages, nouveau) -> dict:
    """
    Remplace le texte d'un élément. donnees : le document enregistré, avant.

    Renvoie de quoi le contrôler : {page, mcids, texte, boites, polices}.
    """
    nouveau = normaliser(nouveau)
    if not nouveau:
        raise TexteNonModifiable(
            "le nouveau texte est vide. Pour retirer un élément de la "
            "lecture, rendez-le décoratif.")
    texte = lire(pdf, donnees, element, pages)
    if nouveau == texte.texte:
        raise TexteNonModifiable("le texte est le même.")
    suite, touchees = _comparer(texte, nouveau)
    if not touchees:
        raise TexteNonModifiable("le texte est le même.")
    secours = _choisir_les_codes(texte, suite)
    page = pages[texte.page]
    # Hors des lignes recalculées, chaque lettre garde sa place.
    for u in texte.unites:
        if not u.espace:
            u.x = u.debut
    for serrage in _SERRAGES:
        mise = _Mise(texte, suite, touchees, page, serrage)
        try:
            contenus = mise.calculer()
            break
        except TexteNonModifiable:
            if serrage == _SERRAGES[-1]:
                raise
    _suivre_les_liens(texte, contenus, mise.lignes)
    ecrivain = _Ecrivain(texte, contenus, mise.lignes, mise.touchees, secours)
    ecrivain.ecrire(pdf)
    return {"page": texte.page, "mcids": texte.mcids, "texte": nouveau,
            "boites": _boites(texte, contenus, mise.lignes),
            "polices": [p.nom for _, p in ecrivain.polices.values()]}


def _boites(texte, contenus, lignes) -> list:
    """Les zones de la page qui ont le droit de changer."""
    cos, sin = texte.sens
    taille = max(u.source.taille for u in texte.unites if not u.espace)
    resultat = []
    for i, (debut, fin, t) in enumerate(lignes):
        for u in contenus[i]:
            if not u.espace:
                fin = max(fin, u.x + u.avance)
        coins = [(s * cos - h * sin, s * sin + h * cos)
                 for s in (debut - .3 * taille, fin + .3 * taille)
                 for h in (t - .4 * taille, t + 1.1 * taille)]
        resultat.append(contenu._boite(coins))
    return resultat


def controler(avant, apres, fait):
    """
    Lève RenduModifie si autre chose que le passage demandé a changé. avant et
    apres : le document enregistré.
    """
    p = fait["page"]
    differences = garde_fou.ecarts(garde_fou.empreintes(avant, sauf=p),
                                   garde_fou.empreintes(apres, sauf=p))
    with pikepdf.open(io.BytesIO(avant)) as a, \
            pikepdf.open(io.BytesIO(apres)) as b:
        pages = [contenu.analyser_page(
            pdf.pages[p], p, contenu.lire_affichages(d, {p})[0])
            for pdf, d in ((a, avant), (b, apres))]
        autres = [[c for e in page.elements if e.affichage is not None
                   and (e.mcid not in fait["mcids"] or e.artefact)
                   for c in e.affichage.caracteres] for page in pages]
        if len(autres[0]) != len(autres[1]) or any(
                x.texte != y.texte or abs(x.x - y.x) > 1.5
                or abs(x.y - y.y) > .1 or abs(x.taille - y.taille) > .05
                for x, y in zip(*autres, strict=True)):
            differences.append((p + 1, "un autre texte a bougé"))
        obtenu = contenu.assembler(
            [e.affichage for e in pages[1].elements
             if e.affichage is not None and e.mcid in fait["mcids"]])
        if "".join(obtenu.split()) != "".join(fait["texte"].split()):
            differences.append((p + 1, "le texte écrit n'est pas celui "
                                       "demandé"))
        cadre = contenu.cadre_visible(a.pages[p])
    if garde_fou.differe_hors_de(avant, apres, p, fait["boites"], cadre):
        differences.append((p + 1, "l'apparence, en dehors du passage"))
    if differences:
        raise garde_fou.RenduModifie(differences)
