"""
Moteur de règles de l'audit.

Chaque règle a un identifiant stable, ses références (WCAG, Protocole
Matterhorn 1.1, tests veraPDF équivalents), une correction conseillée, et rend
toujours l'un de ces états :

  - conforme        la règle a été contrôlée partout, sans défaut ;
  - non conforme    défaut certain ;
  - à vérifier      la machine a repéré un point qui demande un jugement ;
  - non applicable  le document ne contient rien de concerné ;
  - non testé       le contrôle n'a pas pu être fait, avec la raison.

Une règle ne se tait jamais : « aucun problème » et « rien n'a été contrôlé »
ne doivent pas se ressembler.

Écrire une règle : une fonction décorée par @regle, qui reçoit un Contexte et
produit des Constat. Elle lève NonApplicable ou NonTeste s'il y a lieu.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

import pikepdf
from pikepdf import Name

from . import contenu, contraste, metadata, rolemap, tableaux

CONFORME = "conforme"
NON_CONFORME = "non conforme"
A_JUGER = "à vérifier"
NON_APPLICABLE = "non applicable"
NON_TESTE = "non testé"

BLOQUANT, MAJEUR, MINEUR = 1, 2, 3
PRIORITES = {BLOQUANT: "bloquant", MAJEUR: "majeur", MINEUR: "mineur"}


class NonApplicable(Exception):
    pass


class NonTeste(Exception):
    pass


@dataclass
class Constat:
    description: str
    noeud: object = None
    page: Optional[int] = None         # index, à partir de 0
    texte: str = ""
    certain: bool = True               # faux : demande un jugement humain
    court: str = ""                    # ce que l'arbre affiche sur l'élément
    objet: Optional[tuple] = None      # objgen du lien ou du champ en cause


@dataclass(frozen=True)
class Regle:
    id: str
    titre: str
    fonction: object
    wcag: tuple = ()
    matterhorn: tuple = ()
    verapdf: tuple = ()                # tests veraPDF équivalents
    priorite: int = MAJEUR
    correction: str = ""

    @property
    def references(self) -> str:
        bouts = []
        if self.wcag:
            bouts.append("WCAG " + ", ".join(self.wcag))
        if self.matterhorn:
            bouts.append("PDF/UA Matterhorn " + ", ".join(self.matterhorn))
        elif self.verapdf:
            bouts.append("PDF/UA")
        return " ; ".join(bouts) or "Bonne pratique"


@dataclass
class Resultat:
    regle: Regle
    etat: str
    raison: str = ""
    constats: list = field(default_factory=list)


REGLES: list = []


def regle(id, titre, **champs):
    def enregistrer(fonction):
        REGLES.append(Regle(id, titre, fonction, **champs))
        return fonction
    return enregistrer


def par_id(identifiant):
    return next((r for r in REGLES if r.id == identifiant), None)


# ----------------------------------------------------------------- contexte

@dataclass
class Contexte:
    """Tout ce que les règles peuvent lire. pages et refus : contenu.analyser."""
    pdf: pikepdf.Pdf
    racine: object = None              # NoeudStructure, ou None si non balisé
    pages: Optional[list] = None       # None : contenu des pages non lu
    refus: list = field(default_factory=list)
    contrastes: object = None          # contraste.Contrastes, ou None

    def __post_init__(self):
        self.index_pages = contenu.index_des_pages(self.pdf)
        self.noeuds = []
        self.types = Counter()
        self.references = {}           # {objgen d'annotation: nœud qui la cite}
        self.mcids = {}                # contenus reliés à l'arbre
        self._ancetres = {}
        if self.racine is not None:
            for n in self.racine.enfants:
                self._parcourir(n, None, None)
        self.annotations = self._lire_annotations()

    @property
    def balise(self) -> bool:
        return self.racine is not None

    def _parcourir(self, noeud, parent, page):
        self.noeuds.append(noeud)
        self.types[noeud.type] += 1
        self._ancetres[id(noeud)] = parent
        obj = noeud._obj
        if obj is not None:
            if obj.get("/Pg") is not None:
                page = self.index_pages.get(obj.Pg.objgen, page)
            for k in contenu.enfants_structure(obj):
                if isinstance(k, int):
                    self.mcids[(page, k)] = noeud
                elif not isinstance(k, pikepdf.Dictionary):
                    continue
                elif "/MCID" in k and "/Stm" not in k:
                    autre = k.get("/Pg")
                    p = page if autre is None \
                        else self.index_pages.get(autre.objgen)
                    self.mcids[(p, int(k.MCID))] = noeud
                elif isinstance(k.get("/Obj"), pikepdf.Dictionary):
                    self.references[k.Obj.objgen] = noeud
        noeud.page = page
        for e in noeud.enfants:
            self._parcourir(e, noeud, page)

    def parent(self, noeud):
        return self._ancetres.get(id(noeud))

    def dans(self, noeud, type_) -> bool:
        while noeud is not None:
            if noeud.type == type_:
                return True
            noeud = self.parent(noeud)
        return False

    def exiger_balisage(self):
        if not self.balise:
            raise NonApplicable("le document n'est pas balisé")

    def exiger_type(self, *types):
        self.exiger_balisage()
        if not any(self.types[t] for t in types):
            raise NonApplicable("aucun élément de ce type")
        return [n for n in self.noeuds if n.type in types]

    def pages_lues(self):
        if self.pages is None:
            raise NonTeste("le contenu des pages n'a pas été lu")
        return [p for p in self.pages if p is not None]

    def controler_refus(self):
        """À appeler en fin de règle : des pages illisibles restent."""
        if self.refus:
            numeros = ", ".join(str(n) for n, _ in self.refus[:10])
            raise NonTeste(f"page(s) que TagWright ne sait pas lire : "
                           f"{numeros}")

    def _lire_annotations(self) -> list:
        """(index de page, annotation) pour les annotations visibles."""
        resultat = []
        for i, page in enumerate(self.pdf.pages):
            annots = page.obj.get("/Annots")
            if not isinstance(annots, pikepdf.Array):
                continue
            for a in annots:
                if isinstance(a, pikepdf.Dictionary) \
                        and not _cachee(a, page):
                    resultat.append((i, a))
        return resultat

    def annotations_de(self, *types):
        trouvees = [(i, a) for i, a in self.annotations
                    if contenu.nom(a.get("/Subtype")) in types]
        if not trouvees:
            raise NonApplicable("aucun élément de ce type")
        return trouvees

    def texte_de(self, noeud) -> str:
        """Texte affiché par l'élément et ses descendants."""
        bouts = [noeud.texte] + [self.texte_de(e) for e in noeud.enfants]
        return " ".join(b for b in bouts if b)


def _texte(valeur) -> str:
    return "" if valeur is None else str(valeur).strip()


def _cachee(annotation, page) -> bool:
    if int(annotation.get("/F") or 0) & 2:
        return True
    try:
        x0, y0, x1, y1 = (float(v) for v in annotation.Rect)
        a, b, c, d = (float(v) for v in page.cropbox)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    return max(x0, x1) < min(a, c) or min(x0, x1) > max(a, c) \
        or max(y0, y1) < min(b, d) or min(y0, y1) > max(b, d)


def evaluer(contexte: Contexte) -> list:
    """Applique toutes les règles. Une règle en panne est « non testée »."""
    resultats = []
    for r in REGLES:
        constats: list = []
        raison, etat = "", CONFORME
        try:
            for c in r.fonction(contexte):
                constats.append(c)
        except NonApplicable as e:
            etat, raison = NON_APPLICABLE, str(e)
        except NonTeste as e:
            etat, raison = NON_TESTE, str(e)
        except Exception as e:
            etat, raison = NON_TESTE, f"structure inattendue ({e})"
        if any(c.certain for c in constats):
            etat = NON_CONFORME
        elif constats and etat != NON_TESTE:
            etat = A_JUGER
        resultats.append(Resultat(r, etat, raison, constats))
    return resultats


# ================================================================= document

@regle("DOC-01", "Le document est balisé", wcag=("1.3.1",),
       verapdf=("7.1-11", "6.2-1"), priorite=BLOQUANT,
       correction="Menu Corriger, « Créer le balisage ».")
def _balise(c):
    if not c.balise:
        yield Constat(
            "Le document n'est pas balisé : il n'a aucun arbre de structure. "
            "Un lecteur d'écran ne peut ni naviguer par titres, ni identifier "
            "listes, tableaux ou images. C'est l'obstacle le plus grave.")
        return
    info = c.pdf.Root.get("/MarkInfo")
    if not isinstance(info, pikepdf.Dictionary) \
            or info.get("/Marked") is not True:
        yield Constat("Le document a un arbre de structure, mais ne se "
                      "déclare pas balisé : certains lecteurs d'écran "
                      "l'ignoreront.")


@regle("DOC-02", "La langue du document est déclarée", wcag=("3.1.1",),
       matterhorn=("11-001", "11-006"),
       verapdf=("7.2-2", "7.2-21", "7.2-22", "7.2-23", "7.2-24", "7.2-25",
                "7.2-30", "7.2-31", "7.2-32", "7.2-33", "7.2-34"),
       correction="Vue Document (F5), champ Langue.")
def _langue(c):
    if _texte(c.pdf.Root.get("/Lang")):
        return
    porteurs = [n for n in c.noeuds if _porte_contenu(n)]
    if porteurs and "/Outlines" not in c.pdf.Root and not c.annotations \
            and all(_langue_heritee(c, n) for n in porteurs):
        yield Constat(
            "La langue est indiquée sur chaque élément, mais pas pour le "
            "document entier.", certain=False)
    else:
        yield Constat(
            "La langue du document n'est pas déclarée (/Lang). Le lecteur "
            "d'écran ne saura pas dans quelle langue prononcer le texte.")


def _porte_contenu(noeud) -> bool:
    return any(isinstance(k, int) or "/S" not in k
               for k in contenu.enfants_structure(noeud._obj)
               if isinstance(k, (int, pikepdf.Dictionary)))


def _langue_heritee(c, noeud) -> bool:
    while noeud is not None:
        if _attribut(noeud, "/Lang"):
            return True
        noeud = c.parent(noeud)
    return False


# Forme d'un code de langue (BCP 47), sans vérifier que la langue existe.
CODE_LANGUE = re.compile(
    r"([a-z]{2,3}(-[a-z]{3}){0,3}|[a-z]{4,8}|[xi])(-[a-z0-9]{1,8})*",
    re.IGNORECASE)


@regle("DOC-03", "Les codes de langue sont valides", wcag=("3.1.1", "3.1.2"),
       verapdf=("7.2-29",),
       correction="Utiliser un code comme fr-FR, en-US ou ar.")
def _codes_langue(c):
    declarees = [(_texte(c.pdf.Root["/Lang"]), None)] \
        if "/Lang" in c.pdf.Root else []
    declarees += [(_texte(n._obj.get("/Lang")), n) for n in c.noeuds
                  if n._obj is not None and "/Lang" in n._obj]
    if not declarees:
        raise NonApplicable("aucune langue déclarée")
    for code, n in declarees:
        if not CODE_LANGUE.fullmatch(code):
            # « p-pt » a la forme d'un code, mais ne désigne aucune langue.
            forme = re.fullmatch(r"[A-Za-z]{1,8}(-[A-Za-z0-9]{1,8})*", code)
            yield Constat(f"« {code} » n'est pas un code de langue valide."
                          if code else "Un code de langue est vide.",
                          noeud=n, certain=not forme,
                          court="Code de langue invalide")


@regle("DOC-04", "Le document a un titre", wcag=("2.4.2",),
       matterhorn=("06-001", "06-003"), verapdf=("7.1-8", "7.1-9"),
       correction="Vue Document (F5), champ Titre.")
def _titre(c):
    xmp = ""
    if "/Metadata" in c.pdf.Root:
        try:
            with c.pdf.open_metadata(set_pikepdf_as_editor=False,
                                     update_docinfo=False) as m:
                xmp = metadata._premier(m.get("dc:title", "")).strip()
        except Exception:
            xmp = ""
    if xmp:
        return
    if _texte(c.pdf.docinfo.get("/Title")):
        yield Constat(
            "Le titre existe, mais seulement dans l'ancien emplacement des "
            "propriétés. PDF/UA l'exige aussi dans les métadonnées XMP. "
            "Enregistrer le document depuis TagWright suffit à le corriger.")
    else:
        yield Constat("Le document n'a pas de titre dans ses métadonnées.")


@regle("DOC-05", "Le titre s'affiche à la place du nom de fichier",
       wcag=("2.4.2",), matterhorn=("07-001", "07-002"),
       verapdf=("7.1-10",), priorite=MINEUR,
       correction="Vue Document (F5), case « Afficher le titre du document ».")
def _afficher_titre(c):
    if not metadata._lire_display_doc_title(c.pdf):
        yield Constat("L'option « afficher le titre du document plutôt que le "
                      "nom de fichier » n'est pas activée.")


@regle("DOC-06", "Le balisage n'est pas déclaré douteux",
       matterhorn=("08-003",), verapdf=("7.1-4",), priorite=MINEUR,
       correction="Vérifier le balisage, puis produire un nouveau PDF.")
def _suspects(c):
    c.exiger_balisage()
    info = c.pdf.Root.get("/MarkInfo")
    if isinstance(info, pikepdf.Dictionary) and info.get("/Suspects") is True:
        yield Constat("Le logiciel d'origine a marqué ce balisage comme "
                      "incertain (Suspects).")


@regle("DOC-07", "La protection n'empêche pas les technologies d'assistance",
       matterhorn=("26-001", "26-002"), verapdf=("7.16-1",),
       priorite=BLOQUANT,
       correction="Autoriser l'extraction pour l'accessibilité dans les "
                  "paramètres de sécurité.")
def _protection(c):
    if not c.pdf.is_encrypted:
        raise NonApplicable("document non protégé")
    # 10e bit de P. pdf.allow.accessibility répond toujours oui avec les
    # chiffrements récents.
    if not c.pdf.encryption.P & (1 << 9):
        yield Constat("La protection du document interdit l'accès aux "
                      "lecteurs d'écran.")


@regle("DOC-08", "Le document n'est pas un formulaire XFA dynamique",
       matterhorn=("25-001",), verapdf=("7.15-1",), priorite=BLOQUANT,
       correction="Refaire le formulaire avec des champs PDF classiques.")
def _xfa(c):
    formulaire = c.pdf.Root.get("/AcroForm")
    xfa = formulaire.get("/XFA") \
        if isinstance(formulaire, pikepdf.Dictionary) else None
    if xfa is None:
        raise NonApplicable("aucun formulaire XFA")
    morceaux = xfa if isinstance(xfa, pikepdf.Array) else [xfa]
    donnees = b"".join(m.read_bytes() for m in morceaux
                       if isinstance(m, pikepdf.Stream))
    if re.search(rb"dynamicRender\s*>\s*required", donnees):
        yield Constat("Formulaire XFA dynamique : la plupart des lecteurs "
                      "d'écran et des logiciels ne peuvent pas le lire.")


@regle("DOC-09", "Un long document a des signets", wcag=("2.4.5",),
       priorite=MINEUR,
       correction="Menu Corriger, « Créer les signets ».")
def _signets(c):
    if len(c.pdf.pages) <= 20:
        raise NonApplicable("document de 20 pages ou moins")
    signets = c.pdf.Root.get("/Outlines")
    if not isinstance(signets, pikepdf.Dictionary) or "/First" not in signets:
        yield Constat(f"Document de {len(c.pdf.pages)} pages sans signets : "
                      "la navigation sera difficile.", certain=False)


# ================================================================== contenu

@regle("CON-01", "Tout contenu est balisé ou déclaré décoratif",
       wcag=("1.3.1",), matterhorn=("01-005",), verapdf=("7.1-3",),
       priorite=BLOQUANT,
       correction="Menu Corriger : « Créer le balisage » pour le texte, "
                  "« Images et éléments décoratifs » pour le reste.")
def _contenu_balise(c):
    c.exiger_balisage()
    for page in c.pages_lues():
        oublies = [e for e in page.elements if not e.artefact
                   and (e.mcid is None or (page.index, e.mcid) not in c.mcids)]
        textes = [e.affichage for e in oublies if e.genre == "texte"]
        extrait = contenu.assembler(textes)
        visuels = sum(1 for e in oublies if e.genre != "texte")
        if extrait or visuels:
            quoi = [f"du texte (« {extrait[:80]} »)"] if extrait else []
            if visuels:
                quoi.append(f"{visuels} image(s) ou tracé(s)")
            yield Constat(
                f"Page {page.index + 1} : {' et '.join(quoi)} hors du "
                "balisage. Un lecteur d'écran ne le signalera pas.",
                page=page.index, texte=extrait)
    c.controler_refus()


@regle("CON-02", "Aucune page n'est une simple image de texte",
       wcag=("1.1.1", "1.4.5"), priorite=BLOQUANT,
       correction="Reconnaître le texte (OCR), puis baliser. Si la page est "
                  "une vraie illustration, la décrire.")
def _page_numerisee(c):
    for page in c.pages_lues():
        if any(e.affichage is not None and not e.affichage.vide
               for e in page.elements):
            continue
        surface = sum((e.boite[2] - e.boite[0]) * (e.boite[3] - e.boite[1])
                      for e in page.elements
                      if e.genre == "image" and e.boite)
        if surface > 0.5 * page.largeur * page.hauteur:
            yield Constat(
                f"Page {page.index + 1} : une image couvre la page et il n'y "
                "a aucun texte. C'est probablement une page numérisée.",
                page=page.index, certain=False)
    c.controler_refus()


@regle("CTR-01", "Le texte est assez contrasté", wcag=("1.4.3",),
       correction="Changer la couleur du texte ou du fond dans le document "
                  "d'origine, puis produire de nouveau le PDF. Le menu "
                  "Vérifier, « Contrastes des couleurs », propose une couleur. "
                  "Un logo fait de texte échappe à cette exigence : le "
                  "baliser en Figure.")
def _contraste(c):
    mesure = c.contrastes
    if mesure is None:
        raise NonTeste("les contrastes n'ont pas été mesurés")
    lisibles = [m for m in mesure.mesures if m.lisible]
    faibles = [m for m in lisibles if not m.suffisant]
    if faibles:
        # Les couleurs ne changent pas, le balisage oui : on cherche où
        # chaque texte se trouve maintenant.
        reperes = {contraste.cle(p.index, x): e for p in c.pages_lues()
                   for e in p.elements if e.affichage is not None
                   for x in e.affichage.caracteres}
        surs, douteux = [], []
        for m in faibles:
            e = reperes.get(m.origine)
            noeud = c.mcids.get((m.page, e.mcid)) if e is not None else None
            m.noeud = noeud
            certain = (m.uni and e is not None and not e.artefact
                       and not c.dans(noeud, "Figure"))
            (surs if certain else douteux).append(m)
        for groupe, certain in ((surs, True), (douteux, False)):
            for paire in contraste.paires(groupe):
                yield _constat_contraste(paire, certain)
    if mesure.echecs:
        raise NonTeste("page(s) non mesurée(s) : " + ", ".join(
            str(p + 1) for p in sorted(mesure.echecs)[:10]))
    if not lisibles:
        raise NonApplicable("aucun texte visible à mesurer")


def _constat_contraste(paire, certain):
    m = paire.pire
    nb = len(paire.mesures)
    reserve = "" if certain else (
        " Le fond varie : à vérifier à l'œil." if not m.uni else
        " Texte décoratif ou dans une image : à vérifier.")
    return Constat(
        f"Contraste de {contraste.en_francais(m.contraste)}, il faut "
        f"{m.seuil:g}".replace(".", ",") + " : texte "
        f"{contraste.en_hexa(m.couleur)} sur fond "
        f"{contraste.en_hexa(m.fond)}, {paire.style}, {nb} passage(s), "
        f"{paire.ou}.{reserve}",
        noeud=m.noeud, page=m.page, texte=m.texte, certain=certain,
        court="Contraste insuffisant")


@regle("CON-03", "Le texte affiché correspond à de vrais caractères",
       wcag=("1.3.1",), matterhorn=("10-001",),
       verapdf=("7.21.7-1", "7.21.7-2"), priorite=BLOQUANT,
       correction="Produire de nouveau le PDF avec d'autres polices ou un "
                  "autre logiciel.")
def _unicode(c):
    for page in c.pages_lues():
        total = inconnus = 0
        invalides = False              # valeurs interdites, donc certaines
        for e in page.elements:
            for car in (e.affichage.caracteres if e.affichage else ()):
                total += 1
                inconnus += car.texte in ("\ufffd", "\x00", "\ufeff",
                                          "\ufffe") \
                    or car.texte.startswith("(cid:")
                invalides |= car.texte in ("\x00", "\ufeff", "\ufffe")
        if inconnus:
            yield Constat(
                f"Page {page.index + 1} : {inconnus} caractère(s) sur {total} "
                "sans correspondance connue. Le lecteur d'écran risque de "
                "lire autre chose que ce qui est affiché.",
                page=page.index, certain=invalides)
    c.controler_refus()


# ================================================================ structure

@regle("STR-01", "Les types d'éléments sont standard ou reliés à un standard",
       wcag=("1.3.1",), matterhorn=("02-001", "02-003"),
       verapdf=("7.1-5", "7.1-6"),
       correction="Menu Corriger, « Corriger les types non standard (rôles) ».")
def _types_standard(c):
    c.exiger_balisage()
    for role, nb in sorted(Counter(
            n.role for n in c.noeuds
            if n.type not in rolemap.TYPES_STANDARD).items()):
        premier = next(n for n in c.noeuds if n.role == role)
        yield Constat(
            f"Le type « {role} » ({nb} élément(s)) n'est ni standard, ni "
            "relié à un type standard : un lecteur d'écran l'ignorera.",
            noeud=premier, court=f"Type non standard : {role}")
    table = rolemap.lire_role_map(c.pdf)
    for source in sorted(table):
        vus, courant = set(), source
        while courant in table and courant not in vus:
            vus.add(courant)
            courant = table[courant]
        if courant == source:
            yield Constat(f"La correspondance du type « {source} » tourne en "
                          "rond.")


@regle("STR-02", "Les types standard ne sont pas détournés",
       matterhorn=("02-004",), verapdf=("7.1-7",),
       correction="Retirer cette correspondance dans le logiciel d'origine.")
def _types_detournes(c):
    c.exiger_balisage()
    for source, cible in sorted(rolemap.lire_role_map(c.pdf).items()):
        if source in rolemap.TYPES_STANDARD and source != cible:
            yield Constat(f"Le type standard « {source} » est redéfini en "
                          f"« {cible} ».")


@regle("IMG-01", "Chaque image a un texte alternatif", wcag=("1.1.1",),
       matterhorn=("13-004",), verapdf=("7.3-1",), priorite=BLOQUANT,
       correction="Vue Structure, champ « Texte alternatif », ou "
                  "« Marquer comme décoratif ».")
def _alt(c):
    for n in c.exiger_type("Figure"):
        if not _texte(n.alt) and not _attribut(n, "/ActualText"):
            yield Constat("Image (Figure) sans texte alternatif.", noeud=n,
                          court="Image sans texte alternatif")


_ALT_GENERIQUE = re.compile(
    r"(une? )?(image|photo|photographie|figure|logo|graphique|sch[ée]ma|"
    r"illustration|picture|graphic|icon|ic[oô]ne|dessin|capture d.[ée]cran|"
    r"screenshot|untitled|sans titre|alt|alternative text|texte alternatif)"
    r"[\s._\-:]*\d*\.?", re.IGNORECASE)
_NOM_FICHIER = re.compile(
    r"\S*\.(png|jpe?g|gif|bmp|tiff?|svg|webp|emf|wmf|eps|pdf)|"
    r"(img|dsc|dscn|p)[_\-]?\d{3,}|https?://\S+|[a-z]:\\.*", re.IGNORECASE)


@regle("IMG-02", "Les textes alternatifs décrivent vraiment l'image",
       wcag=("1.1.1",), matterhorn=("13-004",),
       correction="Écrire ce que l'image apporte au lecteur.")
def _alt_suspect(c):
    decrites = [n for n in c.exiger_type("Figure") if _texte(n.alt)]
    if not decrites:
        raise NonApplicable("aucune image décrite")
    for n in decrites:
        alt = _texte(n.alt)
        if _NOM_FICHIER.fullmatch(alt):
            raison = "ressemble à un nom de fichier ou à une adresse"
        elif _ALT_GENERIQUE.fullmatch(alt):
            raison = "est trop générique"
        elif len(alt) < 3:
            raison = "est très court"
        elif len(alt) > 400:
            raison = (f"est très long ({len(alt)} caractères) : une "
                      "description dans le texte conviendrait mieux")
        else:
            continue
        yield Constat(f"Le texte alternatif « {alt[:80]} » {raison}.",
                      noeud=n, certain=False,
                      court="Texte alternatif à vérifier")


@regle("IMG-03", "Chaque formule a une alternative", wcag=("1.1.1",),
       matterhorn=("17-002",), verapdf=("7.7-1",),
       correction="Ajouter un texte alternatif à la formule.")
def _formules(c):
    for n in c.exiger_type("Formula"):
        if not _texte(n.alt) and not _attribut(n, "/ActualText"):
            yield Constat("Formule sans texte alternatif.", noeud=n,
                          court="Formule sans texte alternatif")


def _attribut(noeud, cle) -> str:
    return "" if noeud._obj is None else _texte(noeud._obj.get(cle))


_NIVEAU = re.compile(r"H([1-9]\d*)")


def _niveau(noeud):
    m = _NIVEAU.fullmatch(noeud.type)
    return int(m[1]) if m else None


@regle("TIT-01", "Les niveaux de titre se suivent", wcag=("1.3.1",),
       matterhorn=("14-002", "14-003"), verapdf=("7.4.2-1",),
       correction="Vue Structure : changer le rôle du titre.")
def _hierarchie(c):
    c.exiger_balisage()
    titres = [n for n in c.noeuds if _niveau(n)]
    if not titres:
        raise NonApplicable("aucun titre numéroté")
    precedent = 0
    for n in titres:
        niveau = _niveau(n)
        if not precedent and niveau != 1:
            yield Constat(f"Le premier titre est un {n.type} au lieu d'un H1.",
                          noeud=n, court=f"Premier titre {n.type} au lieu de "
                                         "H1")
        elif precedent and niveau > precedent + 1:
            yield Constat(
                f"Saut dans la hiérarchie : {n.type} arrive après un titre de "
                f"niveau {precedent}.", noeud=n,
                court=f"Saut de niveau : {n.type} après H{precedent}")
        precedent = niveau


@regle("TIT-02", "Le document contient des titres", wcag=("1.3.1", "2.4.6"),
       correction="Vue Structure : donner le rôle H1, H2… aux intitulés.")
def _titres_presents(c):
    c.exiger_balisage()
    if not any(_niveau(n) or n.type == "H" for n in c.noeuds):
        yield Constat("Aucun titre (H1 à H6) dans la structure. Si le "
                      "document a des sections, elles doivent avoir un titre.",
                      certain=False)


@regle("TIT-03", "Aucun titre n'est vide", wcag=("2.4.6",),
       correction="Supprimer ce titre, ou lui donner un autre rôle.")
def _titres_vides(c):
    c.exiger_balisage()
    titres = [n for n in c.noeuds if _niveau(n) or n.type == "H"]
    if not titres:
        raise NonApplicable("aucun titre")
    c.pages_lues()
    c.controler_refus()
    for n in titres:
        if not c.texte_de(n).strip():
            yield Constat(f"Titre {n.type} sans texte lisible.", noeud=n,
                          certain=False, court="Titre vide")


@regle("TIT-04", "Un seul système de titres est utilisé",
       matterhorn=("14-006", "14-007"),
       verapdf=("7.4.4-1", "7.4.4-2", "7.4.4-3"),
       correction="Utiliser H1 à H6 partout.")
def _systemes_titres(c):
    generiques = c.exiger_type("H")
    if any(_niveau(n) for n in c.noeuds):
        yield Constat("Le document mélange des titres H et des titres "
                      "numérotés H1 à H6.", noeud=generiques[0],
                      court="Titre H dans un document à titres numérotés")
    for parent, nb in Counter(id(c.parent(n)) for n in generiques).items():
        if nb > 1:
            n = [n for n in generiques if id(c.parent(n)) == parent][1]
            yield Constat("Deux titres H dans la même section.", noeud=n,
                          court="Deuxième titre H de la section")


# -------------------------------------------- imbrication des éléments

# type : (parents permis ou None, enfants permis ou None)
_EMBOITEMENT = {
    "L": (None, {"L", "LI", "Caption"}),
    "LI": ({"L"}, {"Lbl", "LBody"}),
    "LBody": ({"LI"}, None),
    "Table": (None, {"TR", "THead", "TBody", "TFoot", "Caption"}),
    "THead": ({"Table"}, {"TR"}),
    "TBody": ({"Table"}, {"TR"}),
    "TFoot": ({"Table"}, {"TR"}),
    "TR": ({"Table", "THead", "TBody", "TFoot"}, {"TH", "TD"}),
    "TH": ({"TR"}, None),
    "TD": ({"TR"}, None),
    "TOC": (None, {"TOC", "TOCI", "Caption"}),
    "TOCI": ({"TOC"}, None),
}


def _emboitement(c, *types):
    for n in c.exiger_type(*types):
        parents, enfants = _EMBOITEMENT[n.type]
        parent = c.parent(n)
        type_parent = parent.type if parent is not None else "racine"
        if parents and type_parent not in parents:
            yield Constat(
                f"Un élément {n.type} est placé dans {type_parent}, au lieu "
                f"de {' ou '.join(sorted(parents))}.", noeud=n,
                court=f"{n.type} mal placé")
        if enfants:
            # Un enfant qui a sa propre règle de parent sera signalé seul.
            for e in n.enfants:
                permis_ailleurs = _EMBOITEMENT.get(e.type, (None,))[0]
                # NonStruct et Private sont transparents.
                if e.type not in enfants and not permis_ailleurs \
                        and e.type not in ("NonStruct", "Private"):
                    yield Constat(
                        f"Un élément {n.type} contient {e.type}, ce qui n'est "
                        "pas permis.", noeud=e,
                        court=f"{e.type} mal placé dans {n.type}")


def _legende(c, type_, derniere):
    """Une légende au plus, en première (ou dernière) position."""
    for n in c.noeuds:
        if n.type != type_:
            continue
        places = [i for i, e in enumerate(n.enfants) if e.type == "Caption"]
        permises = {0, len(n.enfants) - 1} if derniere else {0}
        if len(places) > 1 or any(p not in permises for p in places):
            yield Constat(f"Légende mal placée, ou en double, dans {type_}.",
                          noeud=n, court="Légende mal placée")


@regle("LIS-01", "Les listes sont bien construites", wcag=("1.3.1",),
       matterhorn=("09-005",),
       verapdf=("7.2-17", "7.2-18", "7.2-19", "7.2-20", "7.2-40"),
       correction="Structure attendue : L, puis LI, puis Lbl et LBody. Menu "
                  "Structure : « Envelopper » ou « Transformer en liste ».")
def _listes(c):
    yield from _emboitement(c, "L", "LI", "LBody")
    yield from _legende(c, "L", False)


@regle("LIS-02", "Les tables des matières sont bien construites",
       wcag=("1.3.1",), matterhorn=("09-006",),
       verapdf=("7.2-26", "7.2-27", "7.2-28"), priorite=MINEUR,
       correction="Structure attendue : TOC, puis TOCI.")
def _sommaires(c):
    yield from _emboitement(c, "TOC", "TOCI")
    yield from _legende(c, "TOC", False)


@regle("TAB-01", "Chaque tableau a des en-têtes", wcag=("1.3.1",),
       matterhorn=("15-001", "15-002"), priorite=BLOQUANT,
       correction="Menu Corriger, « Corriger les tableaux ». S'il s'agit d'une "
                  "simple mise en page, ne pas utiliser Table.")
def _entetes(c):
    for n in c.exiger_type("Table"):
        if not _contient(n, "TH"):
            yield Constat(
                "Tableau sans aucune cellule d'en-tête (TH). Les données ne "
                "peuvent pas être rattachées à leurs intitulés.",
                noeud=n, court="Tableau sans cellule d'en-tête (TH)")


def _contient(noeud, type_) -> bool:
    return noeud.type == type_ or any(_contient(e, type_)
                                      for e in noeud.enfants)


@regle("TAB-02", "Les tableaux sont bien construits", wcag=("1.3.1",),
       matterhorn=("09-004",),
       verapdf=tuple(f"7.2-{n}" for n in (*range(3, 17), 36, 37, 38, 39)),
       correction="Structure attendue : Table, puis TR, puis TH ou TD.")
def _tableaux(c):
    yield from _emboitement(c, "Table", "THead", "TBody", "TFoot", "TR",
                            "TH", "TD")
    yield from _legende(c, "Table", True)
    for n in c.noeuds:
        if n.type == "Table":
            nb = Counter(e.type for e in n.enfants)
            if nb["THead"] > 1 or nb["TFoot"] > 1 or \
                    ((nb["THead"] or nb["TFoot"]) and not nb["TBody"]):
                yield Constat(
                    "Groupes de lignes incorrects : un seul THead, un seul "
                    "TFoot, et au moins un TBody.", noeud=n,
                    court="Groupes de lignes incorrects")


def _attribut_tableau(noeud, cle):
    """Attribut de tableau (Scope, Headers, RowSpan…), ou None."""
    if noeud._obj is None:
        return None
    attributs = noeud._obj.get("/A")
    if not isinstance(attributs, pikepdf.Array):
        attributs = [attributs]
    for a in attributs:
        if isinstance(a, pikepdf.Dictionary) and a.get(cle) is not None:
            return a[cle]
    # Attributs partagés, définis par une classe.
    classes = noeud._obj.get("/C")
    if classes is None or noeud._pdf is None:
        return None
    table = noeud._pdf.Root.StructTreeRoot.get("/ClassMap")
    if not isinstance(table, pikepdf.Dictionary):
        return None
    for classe in classes if isinstance(classes, pikepdf.Array) \
            else [classes]:
        a = table.get(str(classe)) if isinstance(classe, Name) else None
        for d in a if isinstance(a, pikepdf.Array) else [a]:
            if isinstance(d, pikepdf.Dictionary) and d.get(cle) is not None:
                return d[cle]
    return None


def _cellules(table):
    """Lignes d'un tableau, chacune étant la liste de ses cellules."""
    lignes = []
    for e in table.enfants:
        if e.type == "TR":
            lignes.append([x for x in e.enfants if x.type in ("TH", "TD")])
        elif e.type in ("THead", "TBody", "TFoot"):
            lignes += _cellules(e)
    return lignes


@regle("TAB-03", "Chaque en-tête indique ce qu'il gouverne", wcag=("1.3.1",),
       matterhorn=("15-003",), verapdf=("7.5-1", "7.5-2"),
       correction="Menu Corriger, « Corriger les tableaux » : choisir la portée.")
def _portees(c):
    tables = [n for n in c.exiger_type("Table") if _contient(n, "TH")]
    if not tables:
        raise NonApplicable("aucun en-tête de tableau")
    for table in tables:
        cellules = [x for ligne in _cellules(table) for x in ligne]
        donnees = [x for x in cellules if x.type == "TD"]
        if donnees and all(_attribut_tableau(x, "/Headers") is not None
                           for x in donnees):
            continue
        for x in cellules:
            if x.type == "TH" and contenu.nom(
                    _attribut_tableau(x, "/Scope")) \
                    not in ("Row", "Column", "Both"):
                yield Constat("En-tête de tableau sans portée (ligne, colonne "
                              "ou les deux).", noeud=x,
                              court="En-tête sans portée")


@regle("TAB-04", "Les en-têtes de tableau sont cohérents", wcag=("1.3.1",),
       matterhorn=("15-005",),
       correction="Menu Corriger, « Corriger les tableaux ».")
def _coherence(c):
    tables = [n for n in c.exiger_type("Table") if _contient(n, "TH")]
    if not tables:
        raise NonApplicable("aucun en-tête de tableau")
    for table in tables:
        if table._obj is None:
            continue
        # Un seul constat par tableau : le dialogue donne le détail.
        douteux = [a for a in tableaux.verifier_coherence(table._obj)
                   if a["niveau"] == "a_verifier"]
        if douteux:
            premier = douteux[0]
            suite = f" (et {len(douteux) - 1} autre(s) point(s))" \
                if len(douteux) > 1 else ""
            yield Constat(
                f"{premier['position']} : {premier['message']}{suite}",
                noeud=table, certain=False, court="En-têtes à vérifier")


@regle("TAB-05", "Les lignes d'un tableau ont le même nombre de colonnes",
       wcag=("1.3.1",), verapdf=("7.2-42", "7.2-43"),
       correction="Menu Corriger, « Corriger les tableaux » : indiquer les lignes "
                  "et colonnes occupées par une cellule fusionnée.")
def _regularite(c):
    for table in c.exiger_type("Table"):
        reports: dict = {}         # {colonne: lignes encore occupées}
        largeurs = []
        for ligne in _cellules(table):
            colonne = 0
            suivants = {k: v - 1 for k, v in reports.items() if v > 1}
            for x in ligne:
                while reports.get(colonne):
                    colonne += 1
                large = _entier(_attribut_tableau(x, "/ColSpan"))
                haut = _entier(_attribut_tableau(x, "/RowSpan"))
                for k in range(colonne, colonne + large):
                    if haut > 1:
                        suivants[k] = haut - 1
                colonne += large
            occupees = [k + 1 for k, v in reports.items() if v]
            largeurs.append(max([colonne, *occupees]))
            reports = suivants
        if len(set(largeurs)) > 1:
            yield Constat(
                f"Les lignes n'ont pas toutes le même nombre de colonnes "
                f"(de {min(largeurs)} à {max(largeurs)}).", noeud=table,
                court="Lignes de longueurs différentes")


def _entier(valeur) -> int:
    try:
        return min(max(int(valeur), 1), 1000)
    except (TypeError, ValueError):
        return 1


@regle("NOT-01", "Chaque note a un identifiant unique",
       matterhorn=("19-003", "19-004"), verapdf=("7.9-1", "7.9-2"),
       priorite=MINEUR,
       correction="À corriger dans le logiciel d'origine.")
def _notes(c):
    vus = set()
    for n in c.exiger_type("Note"):
        identifiant = _attribut(n, "/ID")
        if not identifiant or identifiant in vus:
            yield Constat("Note sans identifiant." if not identifiant else
                          "Deux notes ont le même identifiant.", noeud=n,
                          court="Identifiant de note à corriger")
        vus.add(identifiant)


# ============================================ liens, formulaires, annotations

@regle("LIE-01", "Chaque lien est balisé comme lien",
       wcag=("1.3.1", "4.1.2"), matterhorn=("28-011",),
       verapdf=("7.18.5-1",), priorite=BLOQUANT,
       correction="Menu Corriger, « Liens et champs de formulaire ».")
def _liens_balises(c):
    liens = c.annotations_de("Link")
    c.exiger_balisage()
    for i, a in liens:
        noeud = c.references.get(a.objgen)
        if noeud is None or not c.dans(noeud, "Link"):
            yield Constat(
                f"Page {i + 1} : lien non balisé{_vers(a)}. Un lecteur "
                "d'écran peut ne pas l'annoncer.", page=i, noeud=noeud,
                court="Lien hors d'un élément Link")


def _vers(annotation) -> str:
    action = annotation.get("/A")
    uri = _texte(action.get("/URI")) \
        if isinstance(action, pikepdf.Dictionary) else ""
    return f" vers {uri[:80]}" if uri else ""


@regle("LIE-02", "Chaque lien a une description", wcag=("2.4.4",),
       matterhorn=("28-012",), verapdf=("7.18.5-2", "7.18.1-2"),
       correction="Menu Corriger, « Liens et champs de formulaire » : relire la "
                  "description proposée.")
def _liens_decrits(c):
    for i, a in c.annotations_de("Link"):
        noeud = c.references.get(a.objgen)
        if not _texte(a.get("/Contents")) \
                and not (noeud is not None and _texte(noeud.alt)):
            yield Constat(f"Page {i + 1} : lien sans description"
                          f"{_vers(a)}.", page=i, noeud=noeud,
                          court="Lien sans description",
                          objet=a.objgen if a.is_indirect else None)


_LIEN_VAGUE = re.compile(
    r"(cliquez|cliquer|click)?\s*(ici|here|lien|link|plus|more|"
    r"en savoir plus|lire la suite|read more|learn more|voir|suite)[\s.…>»]*",
    re.IGNORECASE)


@regle("LIE-03", "Les intitulés de lien sont explicites", wcag=("2.4.4",),
       correction="Écrire où mène le lien.")
def _liens_vagues(c):
    liens = c.exiger_type("Link")
    c.pages_lues()
    c.controler_refus()
    for n in liens:
        texte = c.texte_de(n).strip()
        if not texte:
            raison = "n'a pas de texte lisible"
        elif _LIEN_VAGUE.fullmatch(texte):
            raison = "ne dit pas où il mène"
        elif re.fullmatch(r"(https?://|www\.)\S{40,}", texte):
            raison = "est une longue adresse, pénible à écouter"
        else:
            continue
        yield Constat(f"Le lien « {texte[:80]} » {raison}.", noeud=n,
                      certain=False, court="Intitulé de lien à vérifier")


@regle("FOR-01", "Chaque champ de formulaire a une étiquette",
       wcag=("1.3.1", "4.1.2"), matterhorn=("28-005",),
       verapdf=("7.18.1-3",), priorite=BLOQUANT,
       correction="Menu Corriger, « Liens et champs de formulaire » : relire "
                  "l'étiquette proposée.")
def _champs(c):
    for i, a in c.annotations_de("Widget"):
        noeud = c.references.get(a.objgen)
        if not _herite_champ(a, "/TU") \
                and not (noeud is not None and _texte(noeud.alt)):
            nom = _herite_champ(a, "/T")
            yield Constat(f"Page {i + 1} : champ « {nom or 'sans nom'} » sans "
                          "étiquette.", page=i, noeud=noeud,
                          court="Champ sans étiquette",
                          objet=a.objgen if a.is_indirect else None)


def _herite_champ(champ, cle) -> str:
    # Un bouton radio sans nom propre appartient au champ parent : c'est
    # l'étiquette de ce champ qui compte.
    if "/T" not in champ and isinstance(champ.get("/Parent"),
                                        pikepdf.Dictionary):
        champ = champ.Parent
    for _ in range(50):
        if not isinstance(champ, pikepdf.Dictionary):
            return ""
        if _texte(champ.get(cle)):
            return _texte(champ[cle])
        champ = champ.get("/Parent")
    return ""


def est_bouton(champ) -> bool:
    """Vrai pour un bouton à actionner, faux pour une case ou un choix."""
    for _ in range(50):
        if "/FT" in champ or not isinstance(champ.get("/Parent"),
                                            pikepdf.Dictionary):
            break
        champ = champ.Parent
    return champ.get("/FT") == Name.Btn \
        and bool(int(champ.get("/Ff") or 0) & (1 << 16))


@regle("FOR-02", "Chaque champ est balisé comme champ", wcag=("4.1.2",),
       matterhorn=("28-010",), verapdf=("7.18.4-1",), priorite=BLOQUANT,
       correction="Menu Corriger, « Liens et champs de formulaire ».")
def _champs_balises(c):
    champs = c.annotations_de("Widget")
    c.exiger_balisage()
    for i, a in champs:
        noeud = c.references.get(a.objgen)
        if noeud is None or not c.dans(noeud, "Form"):
            yield Constat(f"Page {i + 1} : champ "
                          f"« {_herite_champ(a, '/T') or 'sans nom'} » hors "
                          "d'un élément Form.", page=i, noeud=noeud,
                          court="Champ hors d'un élément Form")


@regle("ANN-01", "Les autres annotations sont balisées et décrites",
       wcag=("1.1.1",), matterhorn=("28-002", "28-004"),
       verapdf=("7.18.1-1", "7.18.1-2"),
       correction="Supprimer les commentaires de relecture avant diffusion, "
                  "ou les décrire.")
def _annotations(c):
    # Le balisage seul est demandé aux liens et champs, traités plus haut.
    autres = [(i, a) for i, a in c.annotations
              if contenu.nom(a.get("/Subtype")) not in
              ("Link", "Widget", "Popup", "PrinterMark", "TrapNet")]
    if not autres:
        raise NonApplicable("aucune autre annotation")
    c.exiger_balisage()
    for i, a in autres:
        noeud = c.references.get(a.objgen)
        genre = contenu.nom(a.get("/Subtype")) or "inconnue"
        if noeud is None or not c.dans(noeud, "Annot"):
            yield Constat(f"Page {i + 1} : annotation {genre} non balisée.",
                          page=i, noeud=noeud,
                          court="Annotation hors d'un élément Annot")
        elif not _texte(a.get("/Contents")) and not _texte(noeud.alt):
            yield Constat(f"Page {i + 1} : annotation {genre} sans "
                          "description.", page=i, noeud=noeud,
                          court="Annotation sans description")


@regle("ANN-02", "La tabulation suit la structure", wcag=("2.4.3",),
       matterhorn=("28-008", "28-009"), verapdf=("7.18.3-1",),
       correction="Menu Corriger, « Liens et champs de formulaire » : TagWright "
                  "règle la tabulation en même temps.")
def _tabulation(c):
    pages = sorted({i for i, _ in c.annotations})
    if not pages:
        raise NonApplicable("aucun lien, champ ou annotation")
    fautives = [i for i in pages
                if c.pdf.pages[i].obj.get("/Tabs") != Name.S]
    if fautives:
        numeros = ", ".join(str(i + 1) for i in fautives[:20])
        suite = "…" if len(fautives) > 20 else ""
        yield Constat(f"L'ordre de tabulation ne suit pas la structure, "
                      f"page(s) {numeros}{suite}.", page=fautives[0])
