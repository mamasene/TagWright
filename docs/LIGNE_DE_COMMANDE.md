# Ligne de commande et API Python

TagWright s'utilise aussi sans fenêtre, sur un document ou sur un dossier entier.
Les documents restent sur votre ordinateur, et l'original n'est jamais modifié.

Depuis le dossier du projet :

    .venv\Scripts\python.exe -m tagwright COMMANDE …

Une fois TagWright installé avec `pip`, `tagwright COMMANDE …` suffit. Sans
commande, la fenêtre s'ouvre.

## Auditer

    tagwright audit rapport.pdf
    tagwright audit dossier --verapdf
    tagwright audit dossier --json > resultats.json

Affiche les erreurs certaines, les points à vérifier et le nombre de critères qui
attendent une personne. N'écrit aucun fichier.

## Rapports et tableau de bord

    tagwright report dossier -o resultats --verapdf

Écrit dans `resultats` :

- `index.html`, le tableau de bord : documents en échec, puis documents du plus
  atteint au moins atteint, puis erreurs les plus répandues ;
- `resultats.csv` et `resultats.json`, les mêmes données ;
- `documents`, un rapport par PDF. `--format` choisit `html`, `md`, `csv` ou
  `json`.

## Corriger

    tagwright fix rapport.pdf -o corrige.pdf --langue fr-FR
    tagwright fix dossier -o corriges --langue fr-FR --tout

Sans autre option, seules les métadonnées sont complétées. `--langue` et `--titre`
ne remplacent jamais une valeur présente. `--titre` ne vaut que pour un seul
document.

Les options suivantes reposent sur une détection. **Relisez le résultat**, par
exemple avec F7 dans TagWright.

| Option | Effet |
| --- | --- |
| `--balisage` | Crée paragraphes et titres. Expérimental |
| `--listes` | Crée les listes et tables des matières |
| `--liens` | Balise les liens et champs, et propose une description |
| `--signets` | Crée les signets, si le document n'en a pas |
| `--titre-auto` | Reprend le premier titre comme titre du document |
| `--tout` | Toutes ces options |

TagWright ne crée pas de tableau et ne déclare jamais un document conforme à
PDF/UA sans vous : ces décisions se prennent dans la fenêtre. Un document signé
est refusé, car le modifier rendrait la signature invalide.

## Options communes

`-o` peut aussi s'écrire `--sortie`.
`tagwright --version` donne la version.

- `--processus N` : nombre de documents traités en même temps, 4 au plus par
  défaut ;
- `--delai SECONDES` : temps maximal par document, 600 par défaut. Le délai est
  doublé avec `--verapdf` ;
- `--silencieux` : ne pas annoncer l'avancement ;
- `--help` : l'aide de la commande ;
- `--remplacer` (`fix` et `report`) : autorise à remplacer des fichiers de sortie.
  Sans elle, TagWright s'arrête avant de commencer. Un PDF remplacé est gardé en
  `.bak`.

Chaque document passe dans un processus séparé. S'il bloque ou plante, il est
noté « échec » et le lot continue.

## Codes de retour

| Code | Sens |
| --- | --- |
| 0 | Terminé. Pour `audit` : aucune erreur certaine |
| 1 | `audit` : au moins une erreur certaine |
| 2 | Commande incorrecte, ou travail qui n'a pas pu commencer |
| 3 | Au moins un document n'a pas pu être traité |
| 130 | Interrompu |

Le code 3 l'emporte sur le code 1. **Le code 0 ne veut pas dire « accessible » :**
la plupart des critères demandent un jugement humain.

## Formats JSON

Trois formats, décrits par des schémas JSON dans `tagwright/schemas` :

- `tagwright-audit-1` : l'audit d'un document ;
- `tagwright-lot-1` : l'audit d'un lot. Avec `audit --json`, chaque document
  contient aussi son audit entier ;
- `tagwright-correction-1` : le résultat de `fix --json`.

Des champs peuvent s'ajouter sans prévenir : ignorez ceux que vous ne connaissez
pas. Un champ retiré ou changé de sens donnera un format numéroté 2. Ces formats
ne seront gelés qu'à la version 1.0.

## API Python

    from tagwright import api

    audit = api.auditer("rapport.pdf", verapdf=True)
    print(len(audit.erreurs), len(audit.a_verifier))
    print(audit.donnees["couverture"].phrase)
    audit.enregistrer("rapport.html")

    r = api.corriger("rapport.pdf", "corrige.pdf", langue="fr-FR",
                     operations=["balisage", "liens"])
    for action in r.actions:
        print(action.etat, action.detail, action.a_relire)

- `api.auditer(chemin, verapdf=False, delai=600)` renvoie un `Audit` : `erreurs`,
  `a_verifier`, `donnees`, `verapdf_erreur`, `en_dict()` et `enregistrer(chemin)`.
- `api.corriger(chemin, sortie, operations=(), langue="", titre="",
  remplacer=False)` renvoie une `Correction` : `actions`, `avant`, `apres` et
  `avertissements`. `api.OPERATIONS` liste les opérations.
- `api.traiter_dossier(dossier, sortie, …)` fait comme `report`. Sous Windows,
  appelez-la depuis un bloc `if __name__ == "__main__":`, car elle lance d'autres
  processus.

`api.DocumentError` signale un document illisible, protégé, signé ou impossible à
écrire.
