"""
Génération d'un rapport d'audit d'accessibilité.

Produit un document lisible qui récapitule l'état d'accessibilité d'un PDF :
métadonnées, structure, problèmes détectés classés par critère, validations
de l'auditeur, et verdict veraPDF si disponible.

Deux formats sont proposés :
  - Markdown (.md) : léger, lisible tel quel, facile à relire et à modifier ;
  - HTML (.html) : présentation soignée, accessible, imprimable, et
    consultable dans un navigateur avec un lecteur d'écran.

Le rapport distingue toujours les « erreurs sûres » (constats que la machine
peut établir seule) des points « à vérifier » (jugement humain requis) —
la distinction qui structure tout le travail d'audit dans TagWright.
"""

import os
import html
from datetime import datetime
from collections import OrderedDict


def _horodatage() -> str:
    return datetime.now().strftime("%d/%m/%Y à %H:%M")


def _grouper_par_critere(problemes):
    """Regroupe les problèmes par critère, en conservant l'ordre d'apparition."""
    groupes = OrderedDict()
    for p in problemes:
        groupes.setdefault(p.critere, []).append(p)
    return groupes


def rassembler_donnees(document, rapport, rapport_verapdf=None,
                       validations=None, modifie=False) -> dict:
    """
    Rassemble les informations nécessaires au rapport.

    document : instance de core.document.Document (ouvert)
    rapport : RapportStructure issu de lire_structure()
    rapport_verapdf : RapportVeraPDF éventuel (peut être None)
    validations : gestionnaire de validations de l'auditeur (peut être None)
    modifie : vrai si des modifications ne sont pas enregistrées

    Un verdict veraPDF qui porte sur un autre fichier, ou sur une version
    antérieure de celui-ci, n'est JAMAIS repris : le rapport le signale.
    """
    from . import metadata, verapdf

    donnees = {
        "fichier": document.nom_fichier or "(sans nom)",
        "chemin": document.chemin or "",
        "date": _horodatage(),
        "est_balise": getattr(rapport, "est_balise", True),
        "inventaire": dict(getattr(rapport, "inventaire", {}) or {}),
        "erreurs": list(getattr(rapport, "erreurs", []) or []),
        "a_verifier": list(getattr(rapport, "a_verifier", []) or []),
        "a_traiter": list(getattr(rapport, "a_traiter", []) or []),
        "metadonnees": {},
        "marqueur_pdfua": 0,
        "verapdf": None,
        "verapdf_perime": False,
        "nb_validations": 0,
    }

    # Métadonnées du document.
    try:
        meta = metadata.lire_metadonnees(document._pdf)
        donnees["metadonnees"] = {
            "titre": getattr(meta, "titre", "") or "",
            "langue": getattr(meta, "langue", "") or "",
            "auteur": getattr(meta, "auteur", "") or "",
            "sujet": getattr(meta, "sujet", "") or "",
            "afficher_titre": bool(getattr(meta, "afficher_titre", False)),
        }
    except Exception:
        pass

    # Marqueur d'identification PDF/UA.
    try:
        donnees["marqueur_pdfua"] = metadata.lire_marqueur_pdfua(document._pdf)
    except Exception:
        pass

    # Nombre de points validés par l'auditeur.
    if validations is not None:
        try:
            donnees["nb_validations"] = len(getattr(validations, "_validees", []))
        except Exception:
            pass

    # Verdict veraPDF.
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
                {
                    "specification": r.specification,
                    "clause": r.clause,
                    "description": r.description,
                    "occurrences": r.nb_echecs,
                }
                for r in rapport_verapdf.regles
            ],
        }

    return donnees


_TITRE_PERIME = "Validation veraPDF : non incluse"
_TEXTE_PERIME = (
    "Une validation a été effectuée, mais elle ne porte pas sur la version "
    "actuelle de ce document. Son verdict n'est donc pas repris ici. "
    "Enregistrez le document et relancez la validation.")


# ------------------------------------------------------------------ Markdown

def generer_markdown(donnees: dict) -> str:
    """Produit le rapport au format Markdown."""
    L = []
    a = L.append

    a("# Rapport d'audit d'accessibilité")
    a("")
    a(f"**Document :** {donnees['fichier']}  ")
    a(f"**Date de l'audit :** {donnees['date']}  ")
    a("**Outil :** TagWright — référentiels WCAG 2.2 et PDF/UA (ISO 14289)")
    a("")

    # Synthèse
    nb_err = len(donnees["erreurs"])
    nb_ver = len(donnees["a_verifier"])
    a("## Synthèse")
    a("")
    if not donnees["est_balise"]:
        a("Le document **n'est pas balisé** : il ne possède aucune structure "
          "d'accessibilité. Un lecteur d'écran ne peut ni naviguer, ni "
          "restituer correctement son contenu.")
        a("")
    a(f"- Erreurs certaines : **{nb_err}**")
    a(f"- Points à vérifier (jugement humain) : **{nb_ver}**")
    if donnees["nb_validations"]:
        a(f"- Points validés par l'auditeur : {donnees['nb_validations']}")
    a(f"- Marqueur d'identification PDF/UA : "
      f"{'présent (PDF/UA-' + str(donnees['marqueur_pdfua']) + ')' if donnees['marqueur_pdfua'] else 'absent'}")
    a("")

    # Verdict veraPDF
    v = donnees.get("verapdf")
    if v:
        a("## Validation veraPDF (référence officielle)")
        a("")
        if v["conforme"]:
            a(f"**Conforme** au profil {v['profil']}. "
              f"{v['regles_passees']} règles vérifiées, aucune en échec.")
        else:
            a(f"**Non conforme** : {v['regles_echouees']} règle(s) non "
              f"respectée(s), {v['checks_echoues']} échec(s) au total.")
            a("")
            a("| Norme et clause | Règle | Occurrences |")
            a("| --- | --- | --- |")
            for r in v["regles"]:
                desc = r["description"].replace("|", "/")
                a(f"| {r['specification']} §{r['clause']} | {desc} | "
                  f"{r['occurrences']} |")
        a("")
        a(f"*veraPDF {v['version']}*")
        a("")
    elif donnees.get("verapdf_perime"):
        a(f"## {_TITRE_PERIME}")
        a("")
        a(_TEXTE_PERIME)
        a("")

    # Métadonnées
    m = donnees["metadonnees"]
    if m:
        a("## Métadonnées du document")
        a("")
        a(f"- Titre : {m.get('titre') or '**manquant**'}")
        a(f"- Langue : {m.get('langue') or '**manquante**'}")
        a(f"- Auteur : {m.get('auteur') or '(non renseigné)'}")
        a(f"- Affichage du titre dans la barre de titre : "
          f"{'activé' if m.get('afficher_titre') else '**désactivé**'}")
        a("")

    # Structure
    inv = donnees["inventaire"]
    if inv:
        a("## Structure du document")
        a("")
        a("| Type d'élément | Nombre |")
        a("| --- | --- |")
        for role, n in sorted(inv.items(), key=lambda x: -x[1]):
            a(f"| {role} | {n} |")
        a("")

    # Erreurs certaines
    a("## Erreurs certaines")
    a("")
    if not donnees["erreurs"]:
        a("Aucune erreur certaine détectée.")
        a("")
    else:
        for critere, liste in _grouper_par_critere(donnees["erreurs"]).items():
            a(f"### {critere} — {len(liste)} occurrence(s)")
            a("")
            a(f"{liste[0].description}")
            a("")
            exemples = [p for p in liste if p.texte][:5]
            if exemples:
                a("Exemples d'éléments concernés :")
                a("")
                for p in exemples:
                    a(f"- {p.role} : « {p.texte[:70]} »")
                a("")

    # Points à vérifier
    a("## Points à vérifier")
    a("")
    if not donnees["a_verifier"]:
        a("Aucun point en attente de vérification.")
        a("")
    else:
        a("Ces points demandent le jugement d'un auditeur : la machine "
          "signale une situation possible, mais seule une personne peut "
          "trancher.")
        a("")
        for critere, liste in _grouper_par_critere(
                donnees["a_verifier"]).items():
            a(f"### {critere} — {len(liste)} point(s)")
            a("")
            for p in liste[:10]:
                detail = f" ({p.role})" if p.role else ""
                a(f"- {p.description}{detail}")
            a("")

    # Méthode
    a("## Méthode et limites")
    a("")
    a("Cet audit combine deux sources :")
    a("")
    a("1. l'analyse de TagWright, qui examine la structure du document au "
      "regard des critères WCAG 2.2 et du Protocole Matterhorn (PDF/UA) ;")
    if v:
        a("2. la validation par veraPDF, le validateur de référence maintenu "
          "par les auteurs de la norme ISO 14289.")
    a("")
    a("Les vérifications automatiques ne couvrent pas tout. La pertinence "
      "d'un texte alternatif, la justesse d'une hiérarchie de titres ou "
      "l'ordre de lecture réel relèvent d'une appréciation humaine et "
      "doivent être contrôlés manuellement.")
    a("")

    return "\n".join(L)


# ---------------------------------------------------------------------- HTML

def generer_html(donnees: dict) -> str:
    """
    Produit le rapport au format HTML.

    Le document produit est lui-même accessible : structure de titres
    cohérente, tableaux avec en-têtes, langue déclarée, contrastes suffisants.
    """
    e = html.escape

    def tableau(entetes, lignes, legende=""):
        out = ['<table>']
        if legende:
            out.append(f'<caption>{e(legende)}</caption>')
        out.append('<thead><tr>')
        for h in entetes:
            out.append(f'<th scope="col">{e(h)}</th>')
        out.append('</tr></thead><tbody>')
        for ligne in lignes:
            out.append('<tr>' + ''.join(
                f'<td>{e(str(c))}</td>' for c in ligne) + '</tr>')
        out.append('</tbody></table>')
        return "\n".join(out)

    p = []
    a = p.append

    a('<!DOCTYPE html>')
    a('<html lang="fr">')
    a('<head>')
    a('<meta charset="utf-8">')
    a('<meta name="viewport" content="width=device-width, initial-scale=1">')
    a(f'<title>Rapport d\'audit — {e(donnees["fichier"])}</title>')
    a('<style>')
    a('''
body { font-family: system-ui, "Segoe UI", sans-serif; line-height: 1.6;
       max-width: 60rem; margin: 2rem auto; padding: 0 1.5rem; color: #1a1a1a; }
h1 { color: #1F3864; border-bottom: 3px solid #1F3864; padding-bottom: .4rem; }
h2 { color: #1F3864; margin-top: 2.2rem; }
h3 { color: #333; margin-top: 1.4rem; font-size: 1.05rem; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; }
th, td { border: 1px solid #999; padding: .5rem .7rem; text-align: left; }
th { background: #1F3864; color: #fff; }
caption { text-align: left; font-weight: bold; padding-bottom: .4rem; }
.resume { background: #f2f5fa; border-left: 5px solid #1F3864;
          padding: 1rem 1.2rem; margin: 1.2rem 0; }
.erreur { color: #a10000; font-weight: bold; }
.ok { color: #0a6b0a; font-weight: bold; }
.note { font-size: .93rem; color: #444; }
ul { margin: .5rem 0; }
''')
    a('</style>')
    a('</head>')
    a('<body>')

    a("<h1>Rapport d'audit d'accessibilité</h1>")
    a('<p class="note">')
    a(f'<strong>Document :</strong> {e(donnees["fichier"])}<br>')
    a(f'<strong>Date de l\'audit :</strong> {e(donnees["date"])}<br>')
    a('<strong>Outil :</strong> TagWright — référentiels WCAG 2.2 et '
      'PDF/UA (ISO 14289)')
    a('</p>')

    # Synthèse
    nb_err = len(donnees["erreurs"])
    nb_ver = len(donnees["a_verifier"])
    a('<h2>Synthèse</h2>')
    a('<div class="resume">')
    if not donnees["est_balise"]:
        a('<p><span class="erreur">Le document n\'est pas balisé.</span> '
          'Il ne possède aucune structure d\'accessibilité : un lecteur '
          'd\'écran ne peut ni naviguer, ni restituer correctement son '
          'contenu.</p>')
    a('<ul>')
    classe_err = "erreur" if nb_err else "ok"
    a(f'<li>Erreurs certaines : <span class="{classe_err}">{nb_err}</span></li>')
    a(f'<li>Points à vérifier (jugement humain) : <strong>{nb_ver}</strong></li>')
    if donnees["nb_validations"]:
        a(f'<li>Points validés par l\'auditeur : {donnees["nb_validations"]}</li>')
    marq = donnees["marqueur_pdfua"]
    a('<li>Marqueur d\'identification PDF/UA : '
      + (f'<span class="ok">présent (PDF/UA-{marq})</span>' if marq
         else '<span class="erreur">absent</span>') + '</li>')
    a('</ul>')
    a('</div>')

    # veraPDF
    v = donnees.get("verapdf")
    if v:
        a('<h2>Validation veraPDF (référence officielle)</h2>')
        if v["conforme"]:
            a(f'<p><span class="ok">Document conforme</span> au profil '
              f'{e(v["profil"])}. {v["regles_passees"]} règles vérifiées, '
              f'aucune en échec.</p>')
        else:
            a(f'<p><span class="erreur">Document non conforme</span> : '
              f'{v["regles_echouees"]} règle(s) non respectée(s), '
              f'{v["checks_echoues"]} échec(s) au total.</p>')
            lignes = [
                (f'{r["specification"]} §{r["clause"]}', r["description"],
                 r["occurrences"])
                for r in v["regles"]
            ]
            a(tableau(["Norme et clause", "Règle", "Occurrences"], lignes,
                      "Règles PDF/UA non respectées"))
        a(f'<p class="note">veraPDF {e(v["version"])}</p>')
    elif donnees.get("verapdf_perime"):
        a(f'<h2>{e(_TITRE_PERIME)}</h2>')
        a(f'<p>{e(_TEXTE_PERIME)}</p>')

    # Métadonnées
    m = donnees["metadonnees"]
    if m:
        a('<h2>Métadonnées du document</h2>')
        proprietes = [
            ("Titre", m.get("titre") or "manquant"),
            ("Langue", m.get("langue") or "manquante"),
            ("Auteur", m.get("auteur") or "non renseigné"),
            ("Affichage du titre dans la barre de titre",
             "activé" if m.get("afficher_titre") else "désactivé"),
        ]
        a(tableau(["Élément", "Valeur"], proprietes, "Métadonnées"))

    # Structure
    inv = donnees["inventaire"]
    if inv:
        a('<h2>Structure du document</h2>')
        lignes = sorted(inv.items(), key=lambda x: -x[1])
        a(tableau(["Type d'élément", "Nombre"], lignes,
                  "Inventaire des éléments de structure"))

    # Erreurs
    a('<h2>Erreurs certaines</h2>')
    if not donnees["erreurs"]:
        a('<p class="ok">Aucune erreur certaine détectée.</p>')
    else:
        for critere, liste in _grouper_par_critere(donnees["erreurs"]).items():
            a(f'<h3>{e(critere)} — {len(liste)} occurrence(s)</h3>')
            a(f'<p>{e(liste[0].description)}</p>')
            exemples = [x for x in liste if x.texte][:5]
            if exemples:
                a('<p>Exemples d\'éléments concernés :</p><ul>')
                for x in exemples:
                    a(f'<li>{e(x.role)} : « {e(x.texte[:70])} »</li>')
                a('</ul>')

    # À vérifier
    a('<h2>Points à vérifier</h2>')
    if not donnees["a_verifier"]:
        a('<p>Aucun point en attente de vérification.</p>')
    else:
        a('<p>Ces points demandent le jugement d\'un auditeur : la machine '
          'signale une situation possible, mais seule une personne peut '
          'trancher.</p>')
        for critere, liste in _grouper_par_critere(
                donnees["a_verifier"]).items():
            a(f'<h3>{e(critere)} — {len(liste)} point(s)</h3>')
            a('<ul>')
            for x in liste[:10]:
                detail = f" ({e(x.role)})" if x.role else ""
                a(f'<li>{e(x.description)}{detail}</li>')
            a('</ul>')

    # Méthode
    a('<h2>Méthode et limites</h2>')
    a('<p>Cet audit combine deux sources :</p><ol>')
    a('<li>l\'analyse de TagWright, qui examine la structure du document au '
      'regard des critères WCAG 2.2 et du Protocole Matterhorn (PDF/UA) ;</li>')
    if v:
        a('<li>la validation par veraPDF, le validateur de référence maintenu '
          'par les auteurs de la norme ISO 14289.</li>')
    a('</ol>')
    a('<p>Les vérifications automatiques ne couvrent pas tout. La pertinence '
      'd\'un texte alternatif, la justesse d\'une hiérarchie de titres ou '
      'l\'ordre de lecture réel relèvent d\'une appréciation humaine et '
      'doivent être contrôlés manuellement.</p>')

    a('</body>')
    a('</html>')
    return "\n".join(p)


def enregistrer(donnees: dict, chemin: str) -> str:
    """
    Écrit le rapport à l'emplacement voulu. Le format est déduit de
    l'extension (.md ou .html). Renvoie le chemin écrit.
    """
    ext = os.path.splitext(chemin)[1].lower()
    contenu = generer_html(donnees) if ext in (".html", ".htm") \
        else generer_markdown(donnees)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(contenu)
    return chemin
