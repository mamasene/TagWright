"""
Rapport d'audit d'accessibilité.

Quatre formats, choisis d'après l'extension :
  - HTML (.html) : à lire et à transmettre, lui-même accessible ;
  - Markdown (.md) : à relire et à modifier ;
  - CSV (.csv) : une ligne par problème et par critère, pour un tableur ;
  - JSON (.json) : toutes les données, pour un autre logiciel.

Le rapport dit toujours ce qui n'a PAS été contrôlé, et distingue les défauts
certains du jugement humain.

Les versions HTML et Markdown viennent du même plan (voir _plan) : elles ne
peuvent pas se contredire.
"""

import csv
import html
import io
import json
import os
from collections import Counter, OrderedDict
from datetime import datetime
from urllib.parse import quote

from .. import __version__
from . import grille, metadata, regles, verapdf
from .structure import ERREUR


def rassembler_donnees(document, rapport, rapport_verapdf=None,
                       validations=None, modifie=False) -> dict:
    """
    Rassemble les informations du rapport.

    document : core.document.Document ouvert ; rapport : RapportStructure ;
    modifie : vrai si des modifications ne sont pas enregistrées.

    Un verdict veraPDF qui porte sur un autre fichier, ou sur une version
    antérieure de celui-ci, n'est JAMAIS repris : le rapport le signale.
    """
    lignes = grille.evaluer(rapport, validations)
    meta = metadata.lire_metadonnees(document._pdf)
    donnees = {
        "fichier": document.nom_fichier or "(sans nom)",
        "pages": document.nombre_pages,
        "empreinte": "",
        "modifie": modifie,
        "date": datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "date_iso": datetime.now().astimezone().isoformat(timespec="seconds"),
        "auditeur": getattr(validations, "auditeur", "") or "",
        "est_balise": rapport.est_balise,
        "inventaire": dict(rapport.inventaire),
        "erreurs": list(rapport.erreurs),
        "a_verifier": list(rapport.a_verifier),
        "resultats": list(rapport.resultats),
        "criteres": lignes,
        "couverture": grille.couverture(rapport, lignes),
        "taux": grille.taux(lignes),
        "historique": list(getattr(validations, "historique", [])),
        "metadonnees": {
            "titre": meta.titre, "langue": meta.langue, "auteur": meta.auteur,
            "sujet": meta.sujet, "afficher_titre": meta.afficher_titre,
        },
        "marqueur_pdfua": metadata.lire_marqueur_pdfua(document._pdf),
        "verapdf": None,
        "verapdf_perime": False,
    }
    if document.chemin:
        try:
            donnees["empreinte"] = verapdf.empreinte_fichier(document.chemin)
        except OSError:
            pass

    if rapport_verapdf is not None and not verapdf.verdict_a_jour(
            rapport_verapdf, document.chemin, modifie):
        donnees["verapdf_perime"] = True
    elif rapport_verapdf is not None:
        donnees["verapdf"] = {
            "conforme": rapport_verapdf.conforme,
            "profil": rapport_verapdf.profil,
            "version": rapport_verapdf.version_verapdf,
            "regles_passees": rapport_verapdf.regles_passees,
            "regles_echouees": rapport_verapdf.regles_echouees,
            "checks_echoues": rapport_verapdf.checks_echoues,
            "regles": [
                {"specification": r.specification, "clause": r.clause,
                 "description": r.description, "occurrences": r.nb_echecs}
                for r in rapport_verapdf.regles
            ],
        }
    return donnees


# -------------------------------------------------------------------- plan
#
# Le rapport est une suite de blocs : ("titre", niveau, texte),
# ("texte", texte), ("liste", [textes]), ("tableau", légende, en-têtes, lignes).

def _oui(valeur, sinon):
    return valeur or sinon


def _groupes(problemes):
    """Regroupe par règle, le plus grave d'abord."""
    groupes: dict = OrderedDict()
    for p in sorted(problemes, key=lambda p: p.priorite):
        groupes.setdefault((p.regle, p.critere, p.source), []).append(p)
    return groupes.values()


def _detail(p) -> str:
    """Où se trouve un problème : page, élément, extrait."""
    bouts = []
    if p.page is not None and not p.description.startswith("Page "):
        bouts.append(f"page {p.page + 1}")
    if p.role:
        bouts.append(p.role)
    if p.texte:
        bouts.append(f"« {p.texte[:70]} »")
    return ", ".join(bouts)


def _problemes(problemes):
    for groupe in _groupes(problemes):
        p = groupe[0]
        regle = regles.par_id(p.regle)
        titre = regle.titre if regle else f"veraPDF, règle {p.regle[3:]}"
        yield ("titre", 3, f"{p.regle} — {titre} : {len(groupe)} "
                           "occurrence(s)")
        yield ("texte", f"Priorité : {regles.PRIORITES[p.priorite]}. "
                        f"Références : {p.critere}. "
                        f"Source : {p.source}.")
        exemples = []
        for x in groupe[:10]:
            ou = _detail(x)
            exemples.append(x.description + (f" ({ou})" if ou else ""))
        yield ("liste", exemples)
        if len(groupe) > 10:
            yield ("texte", f"Et {len(groupe) - 10} autre(s). La liste "
                            "complète est dans l'export CSV ou JSON.")
        if p.correction:
            yield ("texte", f"Correction conseillée : {p.correction}")


def _plan(d: dict):
    c = d["couverture"]
    yield ("titre", 1, "Rapport d'audit d'accessibilité")
    yield ("liste", [
        f"Document : {d['fichier']}, {d['pages']} page(s)",
        f"Date de l'audit : {d['date']}",
        f"Auditeur : {_oui(d['auditeur'], 'non renseigné')}",
        "Outil : TagWright. Référentiels : RAPDF 1.1, WCAG 2.2 et PDF/UA-1 "
        "(ISO 14289-1)",
        f"Empreinte SHA-256 du fichier : {_oui(d['empreinte'], 'inconnue')}",
    ])
    if d["modifie"]:
        yield ("texte", "Attention : l'audit porte sur des modifications qui "
                        "ne sont pas encore enregistrées. L'empreinte est "
                        "celle de la dernière version enregistrée.")

    yield ("titre", 2, "Synthèse")
    if not d["est_balise"]:
        yield ("texte", "Le document n'est pas balisé : un lecteur d'écran ne "
                        "peut ni naviguer, ni restituer correctement son "
                        "contenu.")
    marqueur = d["marqueur_pdfua"]
    yield ("liste", [
        f"Erreurs certaines : {len(d['erreurs'])}",
        f"Points signalés, à vérifier : {len(d['a_verifier'])}",
        f"Critères qui attendent un jugement humain : {c.a_juger} sur "
        f"{c.criteres}",
        f"Contrôles automatiques : {c.controles} effectué(s), {c.sans_objet} "
        f"sans objet, {c.non_testes} non testé(s)",
        f"Taux de conformité : {d['taux']:.0f} % des critères applicables"
        if d["taux"] is not None else
        "Taux de conformité : non calculé tant que des critères restent à "
        "juger",
        "Marqueur PDF/UA : " + (f"présent (PDF/UA-{marqueur})" if marqueur
                                else "absent"),
    ])
    if c.a_juger or c.non_testes:
        yield ("texte", "Cet audit n'est pas terminé. Il ne permet pas "
                        "d'affirmer que le document est accessible.")

    yield from _plan_verapdf(d)

    yield ("titre", 2, "Erreurs certaines")
    if d["erreurs"]:
        yield from _problemes(d["erreurs"])
    else:
        yield ("texte", "Aucune erreur certaine détectée par les contrôles "
                        "effectués.")
    yield ("titre", 2, "Points à vérifier")
    if d["a_verifier"]:
        yield ("texte", "La machine signale une situation possible ; seule "
                        "une personne peut trancher.")
        yield from _problemes(d["a_verifier"])
    else:
        yield ("texte", "Aucun point en attente.")

    yield ("titre", 2, "Critères du RAPDF 1.1")
    par_etat = Counter(x.etat for x in d["criteres"])
    yield ("texte", ", ".join(f"{etat} : {par_etat[etat]}" for etat in (
        regles.CONFORME, regles.NON_CONFORME, regles.A_JUGER,
        regles.NON_APPLICABLE) if par_etat[etat]).capitalize() + ".")
    yield ("tableau", "État de chaque critère",
           ["Critère", "Niveau", "Intitulé", "État", "Justification"],
           [[x.id, x.niveau, x.texte, x.etat, _justification(x)]
            for x in d["criteres"]])

    yield ("titre", 2, "Contrôles automatiques")
    yield ("tableau", "Résultat de chaque contrôle",
           ["Règle", "Intitulé", "État", "Remarque"],
           [[r.regle.id, r.regle.titre, r.etat, r.raison or
             (f"{len(r.constats)} constat(s)" if r.constats else "")]
            for r in d["resultats"]])

    m = d["metadonnees"]
    yield ("titre", 2, "Le document")
    yield ("tableau", "Métadonnées", ["Élément", "Valeur"], [
        ["Titre", _oui(m["titre"], "manquant")],
        ["Langue", _oui(m["langue"], "manquante")],
        ["Auteur", _oui(m["auteur"], "non renseigné")],
        ["Affichage du titre dans la fenêtre",
         "activé" if m["afficher_titre"] else "désactivé"]])
    if d["inventaire"]:
        yield ("tableau", "Éléments de structure",
               ["Type d'élément", "Nombre"],
               [[role, n] for role, n in sorted(d["inventaire"].items(),
                                                key=lambda x: -x[1])])

    yield ("titre", 2, "Méthode et limites")
    yield ("liste", [
        "TagWright contrôle la structure, le contenu des pages, les liens et "
        "les champs. Le tableau des contrôles automatiques en donne la liste.",
        "veraPDF, s'il a été lancé, contrôle les exigences techniques de "
        "PDF/UA-1.",
        "La pertinence des textes alternatifs, l'ordre de lecture, la "
        "structure des titres et la langue des passages relèvent de "
        "l'auditeur.",
        "Les contrastes sont mesurés sur le texte des pages, au niveau AA. "
        "Le texte des images et des champs de formulaire ne l'est pas.",
    ])
    source = grille.referentiel()
    yield ("texte", f"Les intitulés des critères viennent du RAPDF 1.1, "
                    f"{source['editeur']}, licence {source['licence']} "
                    f"({source['source']}). Leur association aux contrôles "
                    "automatiques est propre à TagWright. Le critère T1 est "
                    "un complément de TagWright.")


def _justification(ligne) -> str:
    j = ligne.jugement
    texte = ligne.raison
    if ligne.raison == "jugé par l'auditeur" and j:
        qui = j.get("auditeur") or "auditeur non nommé"
        texte = f"jugé par {qui}, le {_jour(j.get('date', ''))}"
        if j.get("commentaire"):
            texte += f" : {j['commentaire']}"
    return texte


def _jour(date_iso: str) -> str:
    try:
        return datetime.fromisoformat(date_iso).strftime("%d/%m/%Y")
    except ValueError:
        return "date inconnue"


def _plan_verapdf(d):
    v = d["verapdf"]
    if v:
        yield ("titre", 2, "Validation veraPDF")
        if v["conforme"]:
            yield ("texte", f"Conforme au profil {v['profil']} : "
                            f"{v['regles_passees']} règles vérifiées, aucune "
                            "en échec. Cela ne couvre que les exigences "
                            "vérifiables par une machine.")
        else:
            yield ("texte", f"Non conforme : {v['regles_echouees']} règle(s) "
                            f"non respectée(s), {v['checks_echoues']} "
                            "échec(s) au total.")
            yield ("tableau", "Règles PDF/UA non respectées",
                   ["Norme et clause", "Règle, en anglais", "Occurrences"],
                   [[f"{r['specification']} §{r['clause']}",
                     r["description"], r["occurrences"]]
                    for r in v["regles"]])
        yield ("texte", f"veraPDF {v['version']}.")
    elif d["verapdf_perime"]:
        yield ("titre", 2, "Validation veraPDF : non incluse")
        yield ("texte", "Une validation a été effectuée, mais elle ne porte "
                        "pas sur la version actuelle de ce document. "
                        "Enregistrez le document et relancez la validation.")
    else:
        yield ("titre", 2, "Validation veraPDF : non effectuée")
        yield ("texte", "Les exigences techniques de PDF/UA n'ont pas toutes "
                        "été contrôlées.")


# ---------------------------------------------------------------- formats

def _md(texte) -> str:
    """Empêche un texte du document d'être pris pour de la mise en forme."""
    texte = " ".join(str(texte).split())
    for signe in "\\`*_[]<>|":
        texte = texte.replace(signe, "\\" + signe)
    return texte


def generer_markdown(donnees: dict) -> str:
    sortie = []
    for genre, *bloc in _plan(donnees):
        if genre == "titre":
            sortie.append("#" * bloc[0] + " " + _md(bloc[1]))
        elif genre == "texte":
            sortie.append(_md(bloc[0]))
        elif genre == "liste":
            sortie.append("\n".join(f"- {_md(x)}" for x in bloc[0]))
        else:
            legende, entetes, lignes = bloc
            sortie.append(f"{_md(legende)} :")
            sortie.append("\n".join(
                "| " + " | ".join(_md(x) for x in ligne) + " |"
                for ligne in [entetes, ["---"] * len(entetes), *lignes]))
    return "\n\n".join(sortie) + "\n"


_STYLE = """
body { font-family: system-ui, "Segoe UI", sans-serif; line-height: 1.6;
       max-width: 70rem; margin: 2rem auto; padding: 0 1.5rem;
       color: #1a1a1a; background: #fff; }
h1, h2 { color: #1F3864; }
h1 { border-bottom: 3px solid #1F3864; padding-bottom: .4rem; }
h2 { margin-top: 2.2rem; }
h3 { margin-top: 1.4rem; font-size: 1.05rem; }
.defile { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; }
th, td { border: 1px solid #767676; padding: .5rem .7rem; text-align: left;
         vertical-align: top; overflow-wrap: anywhere; }
thead th { background: #1F3864; color: #fff; }
caption { text-align: left; font-weight: bold; padding-bottom: .4rem; }
"""


class Lien(str):
    """Texte d'une cellule qui mène à un autre fichier du même dossier."""

    href: str

    def __new__(cls, texte, chemin):
        lien = super().__new__(cls, texte)
        lien.href = "./" + quote(chemin)
        return lien


def _en_html(valeur) -> str:
    texte = html.escape(str(valeur))
    if isinstance(valeur, Lien):
        return f'<a href="{html.escape(valeur.href)}">{texte}</a>'
    return texte


def generer_html(donnees: dict) -> str:
    return page_html(f"Rapport d'audit : {donnees['fichier']}",
                     _plan(donnees))


def page_html(titre: str, plan) -> str:
    """Le document produit est lui-même accessible."""
    e = html.escape
    corps = []
    for genre, *bloc in plan:
        if genre == "titre":
            corps.append(f"<h{bloc[0]}>{e(bloc[1])}</h{bloc[0]}>")
        elif genre == "texte":
            corps.append(f"<p>{e(bloc[0])}</p>")
        elif genre == "liste":
            corps.append("<ul>" + "".join(
                f"<li>{e(x)}</li>" for x in bloc[0]) + "</ul>")
        else:
            legende, entetes, lignes = bloc
            corps.append(
                f'<table><caption>{e(legende)}</caption><thead><tr>'
                + "".join(f'<th scope="col">{e(x)}</th>' for x in entetes)
                + "</tr></thead><tbody>"
                + "\n".join(
                    f'<tr><th scope="row">{_en_html(ligne[0])}</th>'
                    + "".join(f"<td>{_en_html(x)}</td>" for x in ligne[1:])
                    + "</tr>" for ligne in lignes)
                + "</tbody></table>")
    return ('<!DOCTYPE html>\n<html lang="fr">\n<head>\n'
            '<meta charset="utf-8">\n<meta name="viewport" '
            'content="width=device-width, initial-scale=1">\n'
            f"<title>{e(titre)}</title>\n<style>{_STYLE}</style>\n</head>\n"
            "<body>\n<main>\n" + "\n".join(corps)
            + "\n</main>\n</body>\n</html>\n")


def _cellule(valeur) -> str:
    """Un tableur exécuterait un texte qui commence comme une formule."""
    texte = " ".join(str(valeur).split())
    return "'" + texte if texte[:1] in ("=", "+", "-", "@") else texte


def generer_csv(donnees: dict) -> str:
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow(["Genre", "Identifiant", "État", "Priorité",
                       "Références", "Page", "Élément", "Description",
                       "Correction ou justification", "Source"])
    for p in donnees["erreurs"] + donnees["a_verifier"]:
        ecrivain.writerow([_cellule(x) for x in (
            "Problème", p.regle,
            regles.NON_CONFORME if p.categorie == ERREUR
            else regles.A_JUGER,
            regles.PRIORITES[p.priorite], p.critere,
            "" if p.page is None else p.page + 1,
            f"{p.role} {p.texte}".strip(), p.description, p.correction,
            p.source)])
    for x in donnees["criteres"]:
        ecrivain.writerow([_cellule(v) for v in (
            "Critère", x.id, x.etat, "", x.references, "", "", x.texte,
            _justification(x),
            "Auditeur" if x.raison == "jugé par l'auditeur"
            else "TagWright")])
    return tampon.getvalue()


def generer_json(donnees: dict) -> str:
    def probleme(p):
        return {"regle": p.regle, "priorite": regles.PRIORITES[p.priorite],
                "references": p.critere, "description": p.description,
                "page": None if p.page is None else p.page + 1,
                "element": p.role, "texte": p.texte,
                "correction": p.correction, "source": p.source}

    sortie = {k: donnees[k] for k in (
        "fichier", "pages", "empreinte", "modifie", "date", "date_iso",
        "auditeur",
        "est_balise", "inventaire", "metadonnees", "marqueur_pdfua", "taux",
        "verapdf", "verapdf_perime", "historique")}
    sortie = {"format": "tagwright-audit-1", "version": __version__, **sortie}
    sortie["couverture"] = vars(donnees["couverture"])
    sortie["erreurs"] = [probleme(p) for p in donnees["erreurs"]]
    sortie["a_verifier"] = [probleme(p) for p in donnees["a_verifier"]]
    sortie["controles"] = [
        {"regle": r.regle.id, "titre": r.regle.titre, "etat": r.etat,
         "raison": r.raison, "wcag": r.regle.wcag,
         "matterhorn": r.regle.matterhorn} for r in donnees["resultats"]]
    sortie["criteres"] = [
        {"id": x.id, "niveau": x.niveau, "texte": x.texte, "wcag": x.wcag,
         "en301549": x.en301549, "etat": x.etat, "raison": x.raison,
         "jugement": x.jugement or None} for x in donnees["criteres"]]
    source = grille.referentiel()
    sortie["referentiel"] = {k: source[k] for k in (
        "titre", "editeur", "licence", "source")}
    return json.dumps(sortie, ensure_ascii=False, indent=2)


def enregistrer(donnees: dict, chemin: str) -> str:
    """Écrit le rapport. Le format est déduit de l'extension."""
    ext = os.path.splitext(chemin)[1].lower()
    generer = {".html": generer_html, ".htm": generer_html,
               ".csv": generer_csv, ".json": generer_json,
               }.get(ext, generer_markdown)
    # La marque d'ordre des octets fait reconnaître les accents par Excel.
    with open(chemin, "w", encoding="utf-8-sig" if ext == ".csv" else "utf-8",
              newline="") as f:
        f.write(generer(donnees))
    return chemin
