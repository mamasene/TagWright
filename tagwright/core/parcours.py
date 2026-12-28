"""
Le parcours guidé : les étapes d'une correction complète, et où on en est.

L'état se déduit de l'audit ; rien n'est coché à la main. Une étape qui relève
du jugement humain n'est jamais dite « faite » par la machine.
"""

from dataclasses import dataclass

from . import balisage, interactifs, listes, regles, signets
from .mots import accorder

FAIT, A_FAIRE, SANS_OBJET, A_VOUS = (
    "Fait", "À faire", "Sans objet", "À vérifier par vous")


@dataclass
class Etape:
    id: str
    titre: str
    etat: str
    detail: str


def etapes(pdf, rapport, analyse, verdict=None, modifie=False) -> list:
    """analyse : contenu.analyser(), ou None. verdict : veraPDF à jour."""
    pages = analyse[0] if analyse else None
    etats = {r.regle.id: r for r in rapport.resultats}
    liste = []

    def ajouter(identifiant, titre, etat, detail):
        liste.append(Etape(identifiant, titre, etat, accorder(detail)))

    def selon(ids):
        fautes = [i for i in ids if etats[i].etat == regles.NON_CONFORME]
        return A_FAIRE if fautes else FAIT

    metadonnees = selon(["DOC-02", "DOC-04", "DOC-05"])
    ajouter("metadonnees", "Titre et langue du document", metadonnees,
            "Le titre, la langue et l'affichage du titre sont renseignés."
            if metadonnees == FAIT else
            "Renseigner le titre, la langue, et l'affichage du titre.")

    etat = balisage.etat_balisage(pdf)
    reste = etat["total_pages"] - etat["pages_marquees"]
    if not etat["contenu_balise"]:
        ajouter("balisage", "Créer le balisage", A_FAIRE,
                "Le document n'est pas balisé : c'est le plus urgent.")
        balise = False
    else:
        balise = True
        ajouter("balisage", "Créer le balisage",
                A_FAIRE if etats["CON-01"].etat == regles.NON_CONFORME
                and reste else FAIT,
                f"{etat['nb_elements']} éléments, dont {etat['nb_titres']} "
                f"titres. {reste} page(s) sans contenu balisé.")

    if not balise:
        attente = "Possible une fois le document balisé."
        for identifiant, titre in (
                ("tableaux", "Tableaux"),
                ("listes", "Listes et tables des matières"),
                ("images", "Images"),
                ("liens", "Liens et champs de formulaire"),
                ("titres", "Titres"), ("signets", "Signets"),
                ("lecture", "Ordre de lecture")):
            ajouter(identifiant, titre, A_FAIRE, attente)
    else:
        from . import detection_tableaux
        grilles = sum(len(g) for g in detection_tableaux.detecter(
            pdf, pages).values()) if pages else 0
        defauts = selon(["TAB-01", "TAB-02", "TAB-03", "TAB-05"])
        applicable = etats["TAB-01"].etat != regles.NON_APPLICABLE
        ajouter("tableaux", "Tableaux",
                A_FAIRE if defauts == A_FAIRE else
                A_VOUS if grilles else FAIT if applicable else SANS_OBJET,
                "Des tableaux balisés ont des défauts." if defauts == A_FAIRE
                else f"{grilles} zone(s) ressemblent à des tableaux non "
                "balisés." if grilles else "Aucun défaut repéré.")

        trouvees = listes.detecter(rapport.racine)
        ajouter("listes", "Listes et tables des matières",
                A_VOUS if trouvees else FAIT
                if etats["LIS-01"].etat != regles.NON_APPLICABLE
                else SANS_OBJET,
                f"{len(trouvees)} suite(s) de paragraphes ressemblent à des "
                "listes." if trouvees else "Aucune liste oubliée repérée.")

        a_decider = len(balisage._graphiques(pages)) if pages else 0
        sans_alt = len(etats["IMG-01"].constats)
        images = etats["IMG-01"].etat != regles.NON_APPLICABLE
        ajouter("images", "Images",
                A_FAIRE if a_decider or sans_alt else
                A_VOUS if images else SANS_OBJET,
                f"{a_decider} image(s) ou tracé(s) à qualifier, {sans_alt} "
                "figure(s) à décrire." if a_decider or sans_alt else
                "Relire la pertinence des descriptions." if images else
                "Aucune image.")

        presents = interactifs.lister(pdf, pages)
        manquants = [i for i in presents
                     if not i.balise or not i.description]
        ajouter("liens", "Liens et champs de formulaire",
                SANS_OBJET if not presents else
                A_FAIRE if manquants else FAIT,
                f"{len(manquants)} sur {len(presents)} à baliser ou à décrire."
                if presents else "Ni lien ni champ.")

        nb = etat["nb_titres"]
        hierarchie = selon(["TIT-01", "TIT-04"])
        ajouter("titres", "Titres",
                A_FAIRE if hierarchie == A_FAIRE or not nb else A_VOUS,
                "La hiérarchie des titres a un défaut : voir l'audit."
                if hierarchie == A_FAIRE else
                f"{nb} titres. Vérifier qu'ils correspondent au plan réel."
                if nb else "Aucun titre.")

        nb_signets = signets.compter(pdf)
        ajouter("signets", "Signets",
                FAIT if nb_signets else
                A_FAIRE if etats["DOC-09"].etat == regles.A_JUGER else A_VOUS
                if nb else SANS_OBJET,
                f"{nb_signets} signet(s)." if nb_signets else
                "Aucun signet. Utiles dès que le document est long.")
        ajouter("lecture", "Ordre de lecture", A_VOUS,
                "Lire le document tel qu'un lecteur d'écran le restitue.")

    ajouter("enregistrer", "Enregistrer le document corrigé",
            A_FAIRE if modifie else FAIT,
            "Des modifications ne sont pas enregistrées." if modifie
            else "Le fichier est à jour.")
    if verdict is None:
        vera = A_FAIRE, "Pas de verdict veraPDF pour la version actuelle."
    elif verdict.conforme:
        vera = FAIT, "Conforme à PDF/UA-1 selon veraPDF."
    else:
        vera = A_FAIRE, f"{len(verdict.regles)} règle(s) non respectée(s)."
    ajouter("verapdf", "Validation veraPDF", *vera)
    ajouter("criteres", "Critères à juger, puis rapport", A_VOUS,
            "Donner votre jugement, puis exporter le rapport.")
    return liste
