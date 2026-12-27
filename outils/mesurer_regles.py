"""
Mesure les règles de TagWright contre les verdicts de veraPDF.

    python outils/mesurer_regles.py DOSSIER VERDICTS.json

VERDICTS.json : {"fichier.pdf": ["7.1-3", …]}, les tests PDF/UA en échec selon
veraPDF. Pour chaque règle qui a un équivalent veraPDF, on compte les alertes
en trop et les oublis. Les pages ne sont que lues, jamais modifiées.
"""

import json
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import pikepdf

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tagwright.core import contenu, regles            # noqa: E402
from tagwright.core.structure import lire_structure   # noqa: E402


def auditer(chemin):
    try:
        with pikepdf.open(chemin) as pdf:
            rapport = lire_structure(pdf, analyse=contenu.analyser(pdf))
            return chemin, {r.regle.id: (r.etat, r.raison)
                            for r in rapport.resultats}, ""
    except Exception as e:
        return chemin, {}, f"{type(e).__name__} : {e}"


def main():
    dossier, verdicts = sys.argv[1], json.load(open(sys.argv[2]))
    chemins = [os.path.join(dossier, n) for n in sorted(verdicts)]
    justes, trop, oublis, muets = (defaultdict(list) for _ in range(4))
    pannes = []
    with ProcessPoolExecutor(max_workers=4) as executeur:
        for chemin, etats, erreur in executeur.map(auditer, chemins,
                                                   chunksize=8):
            nom = os.path.basename(chemin)
            if erreur:
                pannes.append((nom, erreur))
                continue
            for r in regles.REGLES:
                etat, raison = etats[r.id]
                if raison.startswith("structure inattendue"):
                    pannes.append((nom, f"{r.id} {raison}"))
                attendu = sorted(set(r.verapdf) & set(verdicts[nom]))
                if etat == regles.NON_TESTE:
                    muets[r.id].append(nom)
                elif etat == regles.NON_CONFORME:
                    (justes if attendu else trop)[r.id].append(nom)
                elif attendu:
                    oublis[r.id].append(f"{nom} {attendu} {etat}")
    print(f"{len(chemins)} fichiers, {len(pannes)} panne(s)")
    print("règle    justes  en trop  oublis  non testé")
    for r in regles.REGLES:
        if r.verapdf:
            print(f"{r.id:8} {len(justes[r.id]):6} {len(trop[r.id]):8} "
                  f"{len(oublis[r.id]):7} {len(muets[r.id]):10}")
            for nom in trop[r.id][:4]:
                print(f"    en trop : {nom} {verdicts[nom]}")
            for nom in oublis[r.id][:4]:
                print(f"    oubli : {nom}")
    for panne in pannes[:12]:
        print("panne", *panne)


if __name__ == "__main__":
    main()
