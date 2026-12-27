"""
TagWright en ligne de commande.

Codes de retour, stables :
  0    terminé ; pour audit, aucune erreur certaine n'a été trouvée
  1    audit : au moins une erreur certaine
  2    commande incorrecte, ou travail qui n'a pas pu commencer
  3    au moins un document n'a pas pu être traité
  130  interrompu par l'utilisateur
Le code 3 l'emporte sur le code 1.
"""

import argparse
import multiprocessing
import os
import sys

from . import __version__, lots
from .core import regles
from .core.correction import OPERATIONS

OK, ERREURS, USAGE, ECHEC, INTERROMPU = 0, 1, 2, 3, 130

CODES = """codes de retour :
  0  terminé ; pour « audit », aucune erreur certaine
  1  « audit » : au moins une erreur certaine
  2  commande incorrecte
  3  au moins un document n'a pas pu être traité"""


def _positif(texte) -> int:
    n = int(texte)
    if n < 1:
        raise ValueError
    return n


def _langue(texte) -> str:
    if texte and not regles.CODE_LANGUE.fullmatch(texte):
        raise ValueError
    return texte


_langue.__name__ = "code de langue"
_positif.__name__ = "nombre positif"


def analyseur() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tagwright", epilog="Sans commande, TagWright ouvre sa fenêtre."
        "\n\n" + CODES, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Audite et corrige l'accessibilité de documents PDF.")
    p.add_argument("--version", action="version",
                   version=f"TagWright {__version__}")
    commandes = p.add_subparsers(dest="commande", metavar="COMMANDE")

    def commande(nom, aide):
        c = commandes.add_parser(
            nom, help=aide, description=aide, epilog=CODES,
            formatter_class=argparse.RawDescriptionHelpFormatter)
        c.add_argument("cibles", nargs="+", metavar="FICHIER_OU_DOSSIER",
                       help="PDF, ou dossier parcouru en entier")
        c.add_argument("--processus", type=_positif, metavar="N",
                       help="documents traités en même temps (4 au plus par "
                            "défaut)")
        c.add_argument("--delai", type=_positif, metavar="SECONDES",
                       default=lots.DELAI, help="temps maximal par document "
                       f"({lots.DELAI} par défaut)")
        c.add_argument("--silencieux", action="store_true",
                       help="ne pas annoncer l'avancement")
        return c

    a = commande("audit", "Audite et affiche le résultat, sans rien écrire.")
    a.add_argument("--json", action="store_true",
                   help="résultat complet au format tagwright-lot-1")
    a.add_argument("--verapdf", action="store_true",
                   help="valider aussi avec veraPDF")

    f = commande("fix", "Écrit une copie corrigée. L'original ne change pas.")
    f.add_argument("-o", "--sortie", required=True,
                   help="dossier, ou fichier .pdf pour un seul document")
    f.add_argument("--langue", default="", metavar="CODE", type=_langue,
                   help="langue des documents qui n'en déclarent pas, "
                        "par exemple fr-FR")
    f.add_argument("--titre", default="",
                   help="titre du document, s'il n'en a pas")
    aides = {
        "balisage": "créer les paragraphes et les titres (expérimental)",
        "listes": "créer les listes et tables des matières",
        "liens": "baliser et décrire les liens et champs",
        "signets": "créer les signets à partir des titres",
        "titre": "reprendre le premier titre comme titre du document"}
    groupe = f.add_argument_group(
        "corrections à relire", "TagWright les propose d'après une détection. "
        "Relisez le résultat.")
    for operation in OPERATIONS:
        groupe.add_argument(
            "--titre-auto" if operation == "titre" else f"--{operation}",
            dest="operations", action="append_const", const=operation,
            help=aides[operation])
    groupe.add_argument("--tout", action="store_true",
                        help="toutes ces corrections")
    f.add_argument("--remplacer", action="store_true",
                   help="remplacer les copies existantes (gardées en .bak)")
    f.add_argument("--json", action="store_true",
                   help="résultat au format tagwright-correction-1")

    r = commande("report", "Écrit un rapport par document et un tableau de "
                           "bord.")
    r.add_argument("-o", "--sortie", required=True,
                   help="dossier des rapports")
    r.add_argument("--format", choices=["html", "md", "csv", "json"],
                   default="html", help="format des rapports (html par "
                                        "défaut)")
    r.add_argument("--verapdf", action="store_true",
                   help="valider aussi avec veraPDF")
    r.add_argument("--remplacer", action="store_true",
                   help="remplacer les rapports existants")
    return p


# --------------------------------------------------------------- affichage

def _suivi(faits, total, tache, resultat):
    """Une ligne par document : lisible au lecteur d'écran."""
    if resultat["etat"] == "échec":
        bilan = f"échec. {resultat['message']}"
    elif resultat["etat"] == "corrigé":
        bilan = "corrigé"
    else:
        bilan = f"{resultat['erreurs']} erreur(s) certaine(s)"
    print(f"{faits} sur {total} : {os.path.basename(tache['chemin'])}, "
          f"{bilan}", file=sys.stderr, flush=True)


def _afficher_audit(donnees):
    for d in donnees["documents"]:
        print(d["fichier"])
        if "pages" not in d:
            print(f"  Échec : {d['message']}")
            continue
        if d["message"]:
            print(f"  {d['message']}")
        print(f"  {d['erreurs']} erreur(s) certaine(s), dont "
              f"{d['bloquantes']} bloquante(s)")
        for identifiant, n in d["erreurs_par_regle"].items():
            regle = regles.par_id(identifiant)
            if regle:
                print(f"    {identifiant}, {regles.PRIORITES[regle.priorite]}"
                      f", {n} fois. Attendu : {regle.titre}")
            else:
                print(f"    {identifiant} (veraPDF), {n} fois")
        print(f"  {d['a_verifier']} point(s) à vérifier, "
              f"{d['criteres_a_juger']} critère(s) à juger par une personne")
        if d["controles_non_testes"]:
            print(f"  {d['controles_non_testes']} contrôle(s) impossible(s)")
        if d["verapdf"] is not None:
            print("  veraPDF : "
                  + ("conforme" if d["verapdf"] else "non conforme"))
    r = donnees["resume"]
    if r["documents"] > 1:
        print(f"Bilan : {r['documents']} documents, {r['avec_erreurs']} avec "
              f"des erreurs certaines, {r['echecs']} en échec.")


def _afficher_correction(donnees):
    for d in donnees["documents"]:
        print(d["fichier"])
        if d["etat"] == "échec":
            print(f"  Échec : {d['message']}")
            continue
        for a in d["actions"]:
            mot = "Refusé" if a["etat"] == "refusé" else \
                "Fait, à relire" if a["a_relire"] else "Fait"
            print(f"  {mot} : {a['detail']}")
        if not d["actions"]:
            print("  Rien à corriger avec ces options.")
        if d["message"]:
            print(f"  Attention : {d['message']}")
        print(f"  Erreurs certaines : {d['avant']['erreurs']} avant, "
              f"{d['apres']['erreurs']} après")
        if d["apres"]["controles_non_testes"]:
            print(f"  {d['apres']['controles_non_testes']} contrôle(s) "
                  "impossible(s) : ce document demande une vérification")
        print(f"  Copie : {d['sortie']}")


# --------------------------------------------------------------- commandes

def _executer(options) -> int:
    communes = {"processus": options.processus, "delai": options.delai,
                "suivi": None if options.silencieux else _suivi}
    if options.commande == "fix":
        donnees = lots.corriger(
            options.cibles, options.sortie,
            OPERATIONS if options.tout else options.operations or (),
            options.langue, options.titre, remplacer=options.remplacer,
            **communes)
        if options.json:
            print(lots.en_json(donnees, ascii=True))
        else:
            _afficher_correction(donnees)
    elif options.commande == "report":
        donnees = lots.auditer(
            options.cibles, options.sortie, options.format, options.verapdf,
            remplacer=options.remplacer, **communes)
        print("Tableau de bord : "
              + os.path.join(os.path.abspath(options.sortie), "index.html"))
    else:
        donnees = lots.auditer(options.cibles, verapdf=options.verapdf,
                               complet=options.json, **communes)
        if options.json:
            print(lots.en_json(donnees, ascii=True))
        else:
            _afficher_audit(donnees)
    if any(d["etat"] == "échec" for d in donnees["documents"]):
        return ECHEC
    if options.commande == "audit" and donnees["resume"]["avec_erreurs"]:
        return ERREURS
    return OK


def main(arguments=None) -> int:
    multiprocessing.freeze_support()
    arguments = sys.argv[1:] if arguments is None else arguments
    if not arguments:
        from .ui.app import main as fenetre
        fenetre()
        return OK
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            # Un nom de fichier exotique ne doit pas faire échouer l'affichage.
            flux.reconfigure(errors="replace")
    options = analyseur().parse_args(arguments)
    if not options.commande:
        analyseur().error("indiquez une commande : audit, fix ou report")
    try:
        return _executer(options)
    except (lots.LotError, OSError) as e:
        print(f"tagwright : {e}", file=sys.stderr)
        return USAGE
    except KeyboardInterrupt:
        print("Interrompu.", file=sys.stderr)
        return INTERROMPU


if __name__ == "__main__":
    sys.exit(main())
