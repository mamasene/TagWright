"""Créer les signets d'un PDF à partir de ses titres."""

import re

from pikepdf import OutlineItem

from . import contenu, emplacement
from .balisage import BalisageError


def compter(pdf) -> int:
    """Nombre de signets déjà présents, tous niveaux confondus."""
    def total(items):
        return sum(1 + total(i.children) for i in items)
    if "/Outlines" not in pdf.Root:
        return 0
    with pdf.open_outline() as plan:
        return total(plan.root)


def titres(racine) -> list:
    """[(niveau, nœud)] des titres qui ont un texte."""
    resultat = []

    def parcourir(noeud):
        m = re.fullmatch("H([1-6]?)", noeud.type)
        if m and noeud.texte.strip():
            resultat.append((int(m.group(1) or 1), noeud))
        for e in noeud.enfants:
            parcourir(e)

    if racine is not None:
        parcourir(racine)
    return resultat


def creer(pdf, racine, pages) -> int:
    """Remplace les signets par le plan des titres. Renvoie leur nombre."""
    trouves = titres(racine)
    if not trouves:
        raise BalisageError("Ce document n'a aucun titre balisé.")
    with pdf.open_outline() as plan:
        plan.root.clear()
        pile: list = []                    # [(niveau, signet)]
        for niveau, noeud in trouves:
            signet = _signet(pdf, noeud, pages)
            while pile and pile[-1][0] >= niveau:
                pile.pop()
            (pile[-1][1].children if pile else plan.root).append(signet)
            pile.append((niveau, signet))
    return len(trouves)


def _signet(pdf, noeud, pages):
    boites = emplacement.localiser(pdf, noeud._obj, pages) if pages else {}
    p = next(iter(boites), None)
    if p is None:
        p = contenu.page_heritee(noeud._obj, contenu.index_des_pages(pdf)) or 0
    titre = " ".join(noeud.texte.split())[:200]
    page = pdf.pages[p]
    if p in boites and not int(contenu._herite(page, "/Rotate") or 0) % 360:
        haut = boites[p][3] + float(page.mediabox[1]) + 6
        return OutlineItem(titre, p, "XYZ", left=0, top=haut)
    return OutlineItem(titre, p, "Fit")
