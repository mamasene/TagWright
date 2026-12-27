"""
L'ordre de lecture : le document tel qu'un lecteur d'écran le restitue.

Suit l'arbre, jamais la page. Dit le rôle de chaque élément, remplace les images
par leur description, et signale ce que l'arbre ne contient pas : un texte oublié
est un texte que le lecteur d'écran ne dira pas.
"""

import re

from pikepdf import Dictionary

from . import contenu, tableaux


def lire(pdf, racine, textes, pages=None) -> list:
    """[(ligne de texte, NoeudStructure ou None)]"""
    if racine is None:
        return [("Ce document n'est pas balisé : aucun ordre de lecture.",
                 None)]
    lecteur = _Lecteur(pdf, textes or {})
    for e in racine.enfants:
        lecteur.element(e, contenu.page_heritee(e._obj, lecteur.index))
    lignes = lecteur.lignes or [("L'arbre ne contient aucun contenu.", None)]
    for page in pages or ():
        if page is None:
            continue
        oublis = [e.affichage for e in page.elements
                  if e.genre == "texte" and not e.affichage.vide
                  and not e.artefact
                  and (page.index, e.mcid) not in lecteur.lus]
        if oublis:
            lignes.append((
                f"ATTENTION, page {page.index + 1} : ce texte n'est pas relié "
                f"à l'arbre et ne sera pas lu : "
                f"« {contenu.assembler(oublis)[:200]} »", None))
    return lignes


class _Lecteur:

    def __init__(self, pdf, textes):
        self.pdf = pdf
        self.textes = textes
        self.index = contenu.index_des_pages(pdf)
        self.lignes: list = []
        self.lus: set = set()
        self.page = None

    def dire(self, texte, noeud, page=None):
        if page is not None and page != self.page:
            retour = self.page is not None and page < self.page
            self.lignes.append((
                f"— Page {page + 1}{' (retour en arrière)' if retour else ''}"
                " —", None))
            self.page = page
        if texte:
            self.lignes.append((texte, noeud))

    # ------------------------------------------------------ texte continu
    def en_ligne(self, noeud, page) -> str:
        """Le texte d'un élément et de ses descendants, dans l'ordre."""
        obj = noeud._obj
        if obj.get("/Pg") is not None:
            page = self.index.get(obj.Pg.objgen, page)
        remplace = obj.get("/ActualText")
        if remplace is None and obj.get("/Alt") is not None:
            remplace = obj.Alt
        enfants = {e._objgen: e for e in noeud.enfants if e._objgen}
        directs = iter([e for e in noeud.enfants if not e._objgen])
        bouts = []
        for k in contenu.enfants_structure(obj):
            if isinstance(k, int):
                bouts.append(self._contenu(page, k))
            elif not isinstance(k, Dictionary):
                continue
            elif "/S" in k:
                e = enfants.get(k.objgen) if k.is_indirect \
                    else next(directs, None)
                if e is not None:
                    bouts.append(self.en_ligne(e, page))
            elif "/MCID" in k and "/Stm" not in k:
                p = self.index.get(k.Pg.objgen) if "/Pg" in k else page
                bouts.append(self._contenu(p, int(k.MCID)))
        texte = " ".join(" ".join(bouts).split())
        if remplace is not None:
            texte = str(remplace).strip()
        return self._habiller(noeud, texte)

    def _contenu(self, page, mcid) -> str:
        self.lus.add((page, mcid))
        return self.textes.get((page, mcid), "")

    def _habiller(self, noeud, texte) -> str:
        if noeud.type == "Figure":
            return f"[image : {noeud.alt}]" if noeud.alt \
                else "[image sans description]"
        if noeud.type == "Formula":
            return f"[formule : {texte}]"
        if noeud.type == "Link":
            return f"[lien : {texte or self._annotation(noeud)}]"
        if noeud.type == "Form":
            return f"[champ : {self._annotation(noeud) or texte}]"
        if noeud.type == "Note":
            return f"[note : {texte}]"
        return texte

    @staticmethod
    def _annotation(noeud) -> str:
        from .regles import _herite_champ
        for k in contenu.enfants_structure(noeud._obj):
            if isinstance(k, Dictionary) and isinstance(k.get("/Obj"),
                                                        Dictionary):
                texte = _herite_champ(k.Obj, "/TU") \
                    if noeud.type == "Form" else str(
                        k.Obj.get("/Contents") or "")
                return texte or "sans description"
        return "sans description"

    # ------------------------------------------------------------- blocs
    def element(self, noeud, page):
        obj = noeud._obj
        if obj.get("/Pg") is not None:
            page = self.index.get(obj.Pg.objgen, page)
        type_ = noeud.type
        if type_ in ("Document", "Part", "Sect", "Div", "Art", "NonStruct",
                     "THead", "TBody", "TFoot"):
            for e in noeud.enfants:
                self.element(e, page)
        elif type_ == "L":
            n = sum(e.type == "LI" for e in noeud.enfants)
            self.dire(f"Liste de {n} élément{'s' if n > 1 else ''}", noeud,
                      self._page(noeud, page))
            for e in noeud.enfants:
                self.element(e, page)
            self.dire("Fin de liste", noeud)
        elif type_ == "LI":
            self._element_de_liste(noeud, page)
        elif type_ == "Table":
            self._tableau(noeud, page)
        elif type_ == "TOC":
            self.dire("Table des matières", noeud, self._page(noeud, page))
            for e in noeud.enfants:
                self.element(e, page)
            self.dire("Fin de la table des matières", noeud)
        else:
            texte = self.en_ligne(noeud, page)
            m = re.fullmatch("H([1-6]?)", type_)
            if m:
                niveau = f" niveau {m.group(1)}" if m.group(1) else ""
                texte = f"Titre{niveau} : {texte or '(vide)'}"
            elif type_ == "BlockQuote":
                texte = f"Citation : {texte}"
            elif type_ == "Caption":
                texte = f"Légende : {texte}"
            self.dire(texte or f"({type_} vide)", noeud,
                      self._page(noeud, page))

    def _page(self, noeud, page):
        """Page du premier contenu de l'élément."""
        for genre, p, _ in contenu.contenu_structure(
                noeud._obj, self.index, page):
            if genre == "mcid" and p is not None:
                return p
        return page

    def _element_de_liste(self, noeud, page):
        blocs = {"L", "Table"}
        texte = []
        for e in noeud.enfants:
            dedans = [x for x in e.enfants if x.type in blocs]
            if dedans:
                direct = " ".join(
                    self._contenu(page, k) for k
                    in contenu.enfants_structure(e._obj)
                    if isinstance(k, int))
                texte += [direct] + [self.en_ligne(x, page) for x in e.enfants
                                     if x.type not in blocs]
                self.dire("Élément : " + " ".join(" ".join(texte).split()),
                          noeud, self._page(noeud, page))
                texte = []
                for x in dedans:
                    self.element(x, page)
            else:
                texte.append(self.en_ligne(e, page))
        if not noeud.enfants:
            texte = [self.en_ligne(noeud, page)]
        if texte:
            self.dire("Élément : " + " ".join(" ".join(texte).split()), noeud,
                      self._page(noeud, page))

    def _tableau(self, noeud, page):
        infos = tableaux.decrire_tableau(noeud._obj)
        self.dire(f"Tableau de {infos['lignes']} lignes et "
                  f"{infos['colonnes']} colonnes", noeud,
                  self._page(noeud, page))
        numero = 0

        def lignes(n):
            nonlocal numero
            for e in n.enfants:
                if e.type == "TR":
                    numero += 1
                    cellules = [
                        ("en-tête « {} »" if c.type == "TH" else "« {} »")
                        .format(self.en_ligne(c, page) or "vide")
                        for c in e.enfants]
                    self.dire(f"Ligne {numero} : " + " ; ".join(cellules), e,
                              self._page(e, page))
                elif e.type in ("THead", "TBody", "TFoot"):
                    lignes(e)
                else:
                    self.element(e, page)
        lignes(noeud)
        self.dire("Fin du tableau", noeud)
