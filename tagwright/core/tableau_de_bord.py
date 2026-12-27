"""Le tableau de bord d'un lot : page HTML accessible, CSV et JSON."""

import csv
import io
import json
import os
from collections import Counter
from datetime import datetime

from . import rapport_audit, regles

FICHIERS = ("index.html", "resultats.csv", "resultats.json")


def _verapdf(document) -> str:
    return {True: "conforme", False: "non conforme"}.get(
        document.get("verapdf"), "non effectuée")


def _gravite(document) -> tuple:
    """Les échecs d'abord, puis les documents les plus atteints."""
    return (document["etat"] != "échec", -document.get("bloquantes", 0),
            -document.get("erreurs", 0), document["fichier"])


def plan(donnees: dict):
    r = donnees["resume"]
    documents = sorted(donnees["documents"], key=_gravite)
    yield ("titre", 1, "Tableau de bord de l'audit d'accessibilité")
    yield ("liste", [
        f"Documents : {r['documents']}, soit {r['pages']} page(s) lue(s)",
        "Date : " + datetime.fromisoformat(donnees["date_iso"]).strftime(
            "%d/%m/%Y à %H:%M"),
        f"Documents avec des erreurs certaines : {r['avec_erreurs']}",
        f"Documents non balisés : {r['non_balises']}",
        f"Documents en échec : {r['echecs']}",
        f"Erreurs certaines : {r['erreurs']}. Points à vérifier : "
        f"{r['a_verifier']}"])
    yield ("texte", "Un document sans erreur certaine n'est pas forcément "
                    "accessible : des critères demandent un jugement humain.")

    echecs = [d for d in documents if d["etat"] == "échec"]
    if echecs:
        yield ("titre", 2, "Documents en échec")
        yield ("tableau", "Documents qui n'ont pas pu être contrôlés en "
                          "entier", ["Document", "Raison"],
               [[d["fichier"], d["message"]] for d in echecs])

    yield ("titre", 2, "Documents")
    yield ("tableau", "Résultats, du plus atteint au moins atteint",
           ["Document", "Pages", "Balisé", "Erreurs bloquantes",
            "Erreurs certaines", "À vérifier", "Critères à juger",
            "Validation veraPDF"],
           [[rapport_audit.Lien(d["fichier"], d["rapport"]) if d["rapport"]
             else d["fichier"], d["pages"],
             "oui" if d["est_balise"] else "non", d["bloquantes"],
             d["erreurs"], d["a_verifier"], d["criteres_a_juger"],
             _verapdf(d)] for d in documents if "pages" in d])

    touches: Counter = Counter()
    occurrences: Counter = Counter()
    for d in documents:
        touches.update(d.get("erreurs_par_regle", {}).keys())
        occurrences.update(d.get("erreurs_par_regle", {}))
    non_testes = sum(d.get("controles_non_testes", 0) > 0 for d in documents)
    if non_testes:
        yield ("texte", f"Dans {non_testes} document(s), des contrôles n'ont "
                        "pas pu être faits. Le rapport du document dit "
                        "lesquels.")
    if touches:
        yield ("titre", 2, "Erreurs les plus répandues")
        lignes = []
        for identifiant, n in touches.most_common():
            regle = regles.par_id(identifiant)
            lignes.append([
                identifiant, regle.titre if regle else "règle de veraPDF", n,
                occurrences[identifiant],
                regle.correction if regle else "Voir le rapport du document."])
        yield ("tableau", "Règles non respectées",
               ["Règle", "Intitulé", "Documents", "Occurrences",
                "Correction conseillée"], lignes)


def generer_csv(donnees: dict) -> str:
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow(["Document", "État", "Message", "Pages", "Balisé",
                       "Erreurs bloquantes", "Erreurs certaines",
                       "À vérifier", "Critères à juger", "veraPDF"])
    for d in donnees["documents"]:
        lu = "pages" in d
        ecrivain.writerow([rapport_audit._cellule(x) for x in (
            d["fichier"], d["etat"], d["message"], d.get("pages", ""),
            ("oui" if d["est_balise"] else "non") if lu else "",
            d.get("bloquantes", ""), d.get("erreurs", ""),
            d.get("a_verifier", ""), d.get("criteres_a_juger", ""),
            _verapdf(d))])
    return tampon.getvalue()


def enregistrer(donnees: dict, dossier: str) -> None:
    contenus = (
        rapport_audit.page_html("Tableau de bord TagWright", plan(donnees)),
        generer_csv(donnees),
        json.dumps(donnees, ensure_ascii=False, indent=2))
    for nom, texte in zip(FICHIERS, contenus, strict=True):
        with open(os.path.join(dossier, nom), "w", newline="", encoding=(
                "utf-8-sig" if nom.endswith(".csv") else "utf-8")) as f:
            f.write(texte)
