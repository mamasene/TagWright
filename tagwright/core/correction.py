"""
Corrections automatiques, pour la ligne de commande et les lots.

Sans option, on ne fait que ce qui ne demande aucun jugement. Les autres
opérations reposent sur une détection : l'appelant les choisit, et une personne
relit le résultat. Chacune passe par Document.executer, qui annule tout écart de
texte ou d'apparence. Le marqueur PDF/UA n'est jamais posé ici : il atteste une
conformité que seule une personne peut affirmer.
"""

from dataclasses import dataclass, replace

from . import balisage, contenu, garde_fou, interactifs, listes, signets
from .document import DocumentError, est_signe
from .structure import lire_arbre

BALISAGE, LISTES, LIENS, SIGNETS, TITRE = OPERATIONS = (
    "balisage", "listes", "liens", "signets", "titre")

FAIT, REFUSE = "fait", "refusé"
_REFUS = (balisage.BalisageError, garde_fou.RenduModifie,
          garde_fou.ControleImpossible, contenu.PageNonTraitable)


@dataclass
class Action:
    """Une correction tentée. a_relire : elle repose sur une détection."""
    operation: str
    etat: str
    detail: str
    a_relire: bool = False


def corriger(doc, operations=(), langue="", titre="") -> list:
    """
    Corrige un core.document.Document ouvert, en mémoire. Renvoie les Action.

    langue et titre ne servent que si le document n'en a pas.
    """
    inconnues = set(operations) - set(OPERATIONS)
    if inconnues:
        raise ValueError(f"Opération inconnue : {', '.join(inconnues)}")
    if est_signe(doc._pdf):
        raise DocumentError(
            "Ce document porte une signature électronique : le modifier la "
            "rendrait invalide.")
    actions: list = []

    def tenter(operation, travail):
        try:
            detail = travail()
        except _REFUS as e:
            actions.append(Action(operation, REFUSE, str(e)))
            return
        if detail:
            actions.append(Action(operation, FAIT, detail, True))

    if BALISAGE in operations:
        tenter(BALISAGE, lambda: _baliser(doc, langue))
    if balisage.est_balise(doc._pdf):
        for operation, travail in ((LISTES, _listes), (LIENS, _liens),
                                   (SIGNETS, _signets)):
            if operation in operations:
                tenter(operation, lambda t=travail: t(doc))
    else:
        actions += [Action(o, REFUSE, "Le document n'est pas balisé.")
                    for o in (LISTES, LIENS, SIGNETS) if o in operations]
    trouve = ""
    if TITRE in operations and not doc.lire_metadonnees().titre and not titre:
        titre = trouve = _premier_titre(doc)
        if not titre:
            actions.append(Action(TITRE, REFUSE, "Aucun titre de niveau 1 "
                                                 "dans le document."))
    return actions + _metadonnees(doc, langue, titre, bool(trouve))


def _metadonnees(doc, langue, titre, titre_detecte) -> list:
    avant = doc.lire_metadonnees()
    apres = replace(avant, langue=avant.langue or langue,
                    titre=avant.titre or titre)
    apres.afficher_titre = avant.afficher_titre or bool(apres.titre)
    if apres == avant:
        return []
    doc.appliquer_metadonnees(apres)
    details = []
    if apres.langue != avant.langue:
        details.append((f"Langue déclarée : {apres.langue}", False))
    if apres.titre != avant.titre:
        details.append((f"Titre du document : « {apres.titre} »",
                        titre_detecte))
    if apres.afficher_titre != avant.afficher_titre:
        details.append(("Le titre s'affiche à la place du nom de fichier",
                        False))
    return [Action("métadonnées", FAIT, *d) for d in details]


def _baliser(doc, langue) -> str:
    etat = balisage.etat_balisage(doc._pdf)
    if etat["contenu_balise"] \
            and etat["pages_marquees"] == etat["total_pages"]:
        if etat["nb_titres"]:
            return ""
        r = doc.executer("Détecter les titres", balisage.ameliorer_roles)
        return f"{r['modifies']} paragraphe(s) changé(s) en titres" \
            if r["modifies"] else ""

    def operation(pdf, exclues):
        balisage.creer_socle(pdf, langue or None)
        r = balisage.baliser_avec_titres(pdf, exclues)
        graphiques = balisage.graphiques_non_qualifies(pdf)
        return r, balisage.qualifier_graphiques(pdf, {
            i: "artefact" if g.decoratif_probable else "figure"
            for i, g in enumerate(graphiques)})
    r, g = doc.executer_par_page("Créer le balisage", operation)
    titres = sum(n for role, n in r["roles"].items() if role[0] == "H")
    detail = (f"{r['segments']} élément(s) créé(s), dont {titres} titre(s) ; "
              f"{g['figures']} image(s) à décrire, {g['artefacts']} "
              "élément(s) décoratif(s)")
    if r["refus"]:
        detail += " ; page(s) laissée(s) intacte(s) : " + ", ".join(
            f"{page} ({raison})" for page, raison in r["refus"])
    return detail


def _arbre(doc):
    return lire_arbre(doc._pdf, doc.textes())


def _listes(doc) -> str:
    trouvees = listes.detecter(_arbre(doc))
    if not trouvees:
        return ""

    def operation(pdf):
        listes.creer(pdf, trouvees, doc.analyse()[0])
    doc.executer("Créer les listes", operation)
    return f"{len(trouvees)} liste(s) ou table(s) des matières créée(s)"


def _liens(doc) -> str:
    presents = interactifs.lister(doc._pdf, doc.analyse()[0])
    if not presents:
        return ""
    descriptions = {(i.page, i.rang): i.description or i.proposition
                    for i in presents}
    r = doc.executer("Baliser les liens et champs", lambda pdf:
                     interactifs.baliser(pdf, doc.analyse()[0], descriptions))
    if not r["balises"] and not r["decrits"]:
        return ""
    return (f"{r['balises']} lien(s) ou champ(s) balisé(s), {r['decrits']} "
            "description(s) proposée(s)")


def _signets(doc) -> str:
    if signets.compter(doc._pdf):
        return ""
    arbre = _arbre(doc)
    if not signets.titres(arbre):
        return ""
    n = doc.executer("Créer les signets", lambda pdf: signets.creer(
        pdf, arbre, doc.analyse()[0]), pages_intactes=True)
    return f"{n} signet(s) créé(s)"


def _premier_titre(doc) -> str:
    pile = [_arbre(doc)]
    while pile:
        noeud = pile.pop()
        if noeud is None:
            continue
        if noeud.type == "H1" and noeud.texte.strip():
            return " ".join(noeud.texte.split())
        pile += reversed(noeud.enfants)
    return ""
