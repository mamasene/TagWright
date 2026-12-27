"""
Contrôle du moteur de balisage sur un dossier de PDF.

    python outils/controle_corpus.py DOSSIER [--sortie DOSSIER]

Chaque PDF passe par la même voie que dans l'application : balisage du texte,
décision sur les graphiques, élément rendu décoratif, annulation complète. Le
script échoue si une page change de texte ou d'apparence sans être refusée.
Les PDF du dossier ne sont jamais modifiés.
"""

import argparse
import logging
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tagwright.core import balisage, contenu, edition, garde_fou  # noqa: E402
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
            "refus": r["refus"], **q, "reste": reste, "décoratif": decoratif}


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
    with ProcessPoolExecutor(options.processus) as executeur:
        for nom, verdict, detail in executeur.map(
                controler, fichiers, [options.sortie] * len(fichiers),
                chunksize=4 if len(fichiers) > 100 else 1):
            bilan[verdict] += 1
            if verdict != "ok" or len(fichiers) < 50:
                print(f"{verdict} — {nom} — {detail}")
    print("\nBilan :", ", ".join(f"{n} {v}" for v, n in bilan.items()))
    return 1 if bilan["ÉCART"] or bilan["ERREUR"] else 0


if __name__ == "__main__":
    sys.exit(main())
