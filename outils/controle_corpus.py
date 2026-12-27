"""
Contrôle du moteur de balisage sur un dossier de PDF.

    python outils/controle_corpus.py DOSSIER [--sortie DOSSIER]

Chaque PDF passe par la même voie que dans l'application : balisage du texte,
décision sur les graphiques, liens et champs, tableaux, listes, signets,
retouches de l'arbre, élément rendu décoratif, annulation complète. Le
script échoue si une page change de texte ou d'apparence sans être refusée.
Les PDF du dossier ne sont jamais modifiés.
"""

import argparse
import ast
import logging
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tagwright.core import (  # noqa: E402
    arbre, balisage, contenu, detection_tableaux, edition, garde_fou,
    interactifs, lecture, listes, parcours, signets)
from tagwright.core.document import Document, DocumentError  # noqa: E402
from tagwright.core.structure import lire_structure  # noqa: E402


def controler(chemin: str, sortie: str | None) -> tuple:
    """Renvoie (fichier, verdict, détail)."""
    logging.disable(logging.CRITICAL)
    nom = os.path.basename(chemin)
    doc = Document()
    try:
        doc.ouvrir(chemin)
    except DocumentError as e:
        return nom, "non ouvert", str(e)[:100]
    try:
        initial = garde_fou.empreintes(contenu.octets(doc._pdf))
    except garde_fou.ControleImpossible as e:
        return nom, "contrôle impossible", str(e)[:100]
    try:
        detail = _operations(doc)
        final = contenu.octets(doc._pdf)
        differences = garde_fou.ecarts(initial, garde_fou.empreintes(final))
        if sortie:
            Path(sortie, nom).write_bytes(final)
        while doc.libelle_annuler:
            doc.annuler()
        differences += garde_fou.ecarts(
            initial, garde_fou.empreintes(contenu.octets(doc._pdf)))
    except Exception as e:
        return nom, "ERREUR", f"{type(e).__name__} : {e}"[:300]
    finally:
        doc.fermer()
    if differences:
        return nom, "ÉCART", str(differences)
    return nom, "page refusée" if detail["refus"] else "ok", str(detail)


def _operations(doc) -> dict:
    def baliser(pdf, exclues):
        balisage.creer_socle(pdf)
        return balisage.baliser_avec_titres(pdf, exclues)

    r = doc.executer_par_page("baliser", baliser)
    graphiques = balisage.graphiques_non_qualifies(doc._pdf)
    decisions = {i: "artefact" if g.decoratif_probable else "figure"
                 for i, g in enumerate(graphiques)}
    q = doc.executer("graphiques", lambda pdf: balisage.qualifier_graphiques(
        pdf, decisions))
    reste = len(balisage.graphiques_non_qualifies(doc._pdf))

    corrections = _corriger(doc)

    # Rendre décoratif le premier élément de contenu de l'arbre.
    decoratif = "aucun"
    pile = [lire_structure(doc._pdf).racine]
    while pile:
        noeud = pile.pop()
        if noeud._obj is not None and not noeud.enfants \
                and noeud._obj.get("/K") is not None:
            try:
                doc.executer("décoratif",
                             lambda pdf, n=noeud: edition.marquer_artefact(n))
                decoratif = noeud.role
            except edition.EditionError as e:
                decoratif = f"refusé : {e}"
            break
        pile += reversed(noeud.enfants)
    return {"éléments": r["segments"], "rôles": r["roles"],
            "refus": r["refus"], **q, "reste": reste, "décoratif": decoratif,
            **corrections}


def _corriger(doc) -> dict:
    """Les corrections de l'étape 3, chacune avec contrôle de l'arbre."""
    bilan: Counter = Counter()
    defauts = Counter(arbre.incoherences(doc._pdf))

    def faire(nom, operation, **options):
        nonlocal defauts
        try:
            doc.executer(nom, operation, **options)
            bilan[nom] += 1
        except balisage.BalisageError as e:
            bilan[f"{nom} refusé"] += 1
            bilan[f"  {str(e)[:60]}"] += 1
        apres = Counter(arbre.incoherences(doc._pdf))
        if apres - defauts:
            raise AssertionError(f"{nom} : {list(apres - defauts)[:3]}")
        defauts = apres

    def lire():
        return lire_structure(doc._pdf, textes=doc.textes(),
                              analyse=doc.analyse())

    for _ in range(3):
        grilles = [(p, g) for p, gs in detection_tableaux.detecter(
            doc._pdf, doc.analyse()[0]).items() for g in gs]
        if not grilles:
            break
        p, g = grilles[0]
        faire("tableau", lambda pdf, p=p, g=g: detection_tableaux.convertir(
            pdf, doc.analyse()[0], p, g["cellules"]))
    for proposition in listes.detecter(lire().racine)[:3]:
        faire("liste", lambda pdf, q=proposition: listes.creer_liste(
            pdf, [pdf.get_object(n._objgen) for n in q.noeuds],
            q.numerotation, doc.analyse()[0]))
    presents = interactifs.lister(doc._pdf, doc.analyse()[0])
    if presents:
        faire("interactifs", lambda pdf: interactifs.baliser(
            pdf, doc.analyse()[0], {
                (i.page, i.rang): i.description or i.proposition or "x"
                for i in presents}))
        reste = [i for i in interactifs.lister(doc._pdf, doc.analyse()[0])
                 if not i.balise]
        if reste:
            raise AssertionError(f"non balisés : {reste[:2]}")
    if signets.titres(lire().racine):
        faire("signets", lambda pdf: signets.creer(
            pdf, lire().racine, doc.analyse()[0]), pages_intactes=True)

    # Une retouche de chaque sorte, là où l'arbre s'y prête.
    def premier(condition):
        pile = [lire().racine]
        while pile:
            n = pile.pop()
            if n is not None:
                if n._objgen and condition(n):
                    return doc._pdf.get_object(n._objgen)
                pile += reversed(n.enfants)
        return None

    def scindable(n):
        return bool(arbre.points_de_coupe(
            doc._pdf, n._obj, doc.analyse()[0])) and n.type == "P"

    def a_la_suite(n):
        return n.type == "P" and len(arbre.suivants(doc._pdf, n._obj)) > 1

    for nom, condition, operation, intactes in (
            ("scinder", scindable, lambda pdf, e: arbre.scinder(
                pdf, e, arbre.points_de_coupe(
                    pdf, e, doc.analyse()[0])[-1][1],
                doc.analyse()[0]), False),
            ("descendre", a_la_suite,
             lambda pdf, e: arbre.deplacer(pdf, e, False), True),
            ("fusionner", a_la_suite,
             lambda pdf, e: arbre.fusionner(pdf, e, 2), True),
            ("envelopper", a_la_suite,
             lambda pdf, e: arbre.envelopper(pdf, e, 2, "Sect"), True),
            ("entrer", a_la_suite, lambda pdf, e: arbre.entrer(
                pdf, arbre.suivants(pdf, e)[1]), True),
            ("sortir", lambda n: n.type == "P" and "/" in n._chemin[2:],
             lambda pdf, e: arbre.sortir(pdf, e), True),
            ("retirer", lambda n: n.type == "Sect",
             lambda pdf, e: arbre.retirer_niveau(pdf, e), True)):
        cible = premier(condition)
        if cible is not None:
            faire(nom, lambda pdf, o=operation, c=cible: o(pdf, c),
                  pages_intactes=intactes)
    rapport = lire()
    lecture.lire(doc._pdf, rapport.racine, doc.textes(), doc.analyse()[0])
    parcours.etapes(doc._pdf, rapport, doc.analyse())
    return dict(bilan)


def main() -> int:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("dossier")
    options.add_argument("--sortie", help="où écrire les PDF balisés")
    options.add_argument("--processus", type=int, default=6)
    options = options.parse_args()

    fichiers = sorted(str(p) for p in Path(options.dossier).rglob("*.pdf"))
    if not fichiers:
        print("Aucun PDF dans ce dossier.")
        return 2
    if options.sortie:
        Path(options.sortie).mkdir(parents=True, exist_ok=True)
    bilan: Counter = Counter()
    operations: Counter = Counter()
    with ProcessPoolExecutor(options.processus) as executeur:
        for nom, verdict, detail in executeur.map(
                controler, fichiers, [options.sortie] * len(fichiers),
                chunksize=4 if len(fichiers) > 100 else 1):
            bilan[verdict] += 1
            if detail.startswith("{"):
                operations.update({
                    k: v for k, v in ast.literal_eval(detail).items()
                    if isinstance(v, int)})
            if verdict != "ok" or len(fichiers) < 50:
                print(f"{verdict} — {nom} — {detail}")
    print("\nBilan :", ", ".join(f"{n} {v}" for v, n in bilan.items()))
    print("Opérations :", ", ".join(
        f"{n} {v.strip()}" for v, n in sorted(operations.items())))
    return 1 if bilan["ÉCART"] or bilan["ERREUR"] else 0


if __name__ == "__main__":
    sys.exit(main())
