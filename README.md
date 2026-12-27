# TagWright

Éditeur de PDF accessible, pensé pour NVDA dès le départ.

**Version actuelle : 0.2.0, en développement.** Gardez toujours une copie de vos
documents.

> **Balisage automatique : expérimental.** TagWright compare le texte, sa
> position et l'image de chaque page avant et après, et annule tout écart. Ce
> contrôle protège l'apparence du document ; il ne dit pas si les titres et les
> paragraphes proposés sont justes. Relisez toujours l'arbre obtenu.

**Ce que l'audit couvre.** L'onglet Audit ne contrôle que quelques points :
présence du balisage, langue, titre du document, textes alternatifs manquants,
hiérarchie des titres, présence d'en-têtes de tableau et présence de liens.
« Aucun problème détecté » ne veut donc **pas** dire que le document est
accessible. Complétez par veraPDF et par une vérification humaine.

---

## Ce que TagWright sait faire maintenant

À l'ouverture d'un PDF (Ctrl+O), TagWright lit ses métadonnées ET sa
structure réelle, puis remplit trois onglets.

**Onglet Métadonnées** (Phase 1) — éditer et enregistrer :
titre, langue (`/Lang` sur le catalogue racine), auteur, sujet, mots-clés,
et l'option « afficher le titre plutôt que le nom de fichier ».

**Onglet Structure** (nouveau) — l'arbre de balises RÉEL du PDF :
- chaque nœud annonce son rôle (H1, P, Figure, Table…), son libellé,
  et, s'il pose problème, un signal « PROBLÈME : … » lu par NVDA ;
- les nœuds à problème sont aussi affichés en rouge ;
- le panneau de propriétés (lecture seule) montre le rôle, le libellé,
  le texte alternatif et la liste des problèmes du nœud sélectionné.

**Onglet Audit** (nouveau) — la liste de tous les problèmes détectés :
- résumé (nombre d'erreurs / d'avertissements) ;
- une ligne par problème : gravité, critère WCAG, description, élément ;
- **Entrée sur une ligne** bascule vers l'onglet Structure et sélectionne
  l'élément concerné dans l'arbre.

### Référentiel et catégories de constats

TagWright s'appuie sur **WCAG 2.2 niveau AA**, **PDF/UA (ISO 14289)** et le
**Protocole Matterhorn**, dont il ne contrôle encore qu'une petite partie.
C'est la cible actuelle : WCAG 2.2 est la recommandation W3C en vigueur
(et norme ISO/IEC 40500:2025). WCAG 3.0 n'est encore qu'un brouillon de
travail ; viser 2.2 AA prépare directement la future 3.0.

Les constats sont séparés en deux catégories, car un bon outil d'audit ne
prétend pas trancher ce qui relève de l'expertise humaine :

- **Erreurs sûres** : défauts certains, détectés sans ambiguïté.
  Exemples : document non balisé, figure sans aucun texte alternatif,
  langue ou titre absents, tableau sans cellule d'en-tête.
- **À vérifier** : points repérés qui demandent VOTRE jugement d'auditeur.
  Exemples : un texte alternatif existe mais est-il pertinent ? la
  hiérarchie des titres est-elle logique ? les intitulés de liens
  décrivent-ils leur destination ?

Cas important : un PDF **non balisé** (souvent issu d'une conversion
HTML/Word qui a perdu la sémantique) est signalé comme l'erreur la plus
grave. Visuellement il peut sembler structuré, mais pour un lecteur
d'écran c'est un mur de texte.

### Édition de la structure (nouveau)

Dans l'onglet Structure, le panneau de propriétés (à droite) est désormais
**éditable**. Chaque élément y est nommé par le texte qu'il affiche. Pour l'élément sélectionné, vous pouvez :
- modifier son **rôle** (liste déroulante : H1, P, Figure, Table…) ;
- saisir son **texte alternatif**, si c'est une image. Pour un titre, un
  paragraphe ou tout autre élément, ce champ n'apparaît pas ;
- le **marquer comme décoratif** (artefact) s'il ne porte pas d'information :
  il sort alors de l'arbre et son contenu est déclaré décoratif dans la page.

Cliquez « Appliquer les modifications » (ou utilisez le bouton artefact).
Le marqueur de problème et l'audit se mettent à jour aussitôt.

**Annuler et rétablir** : Ctrl+Z et Ctrl+Y, ou le menu Édition. Dans un champ de
saisie, ces touches agissent sur votre frappe. Les champs de l'onglet
Métadonnées ne font pas partie de cet historique.

**Aide pour les images en série** : « Outils > Figure suivante sans texte
alternatif » (Ctrl+G) saute directement à la prochaine image non décrite ;
Ctrl+E place le focus sur le champ texte alternatif. Pour un document comme
un catalogue plein d'images, on enchaîne ainsi Ctrl+G, saisie, Appliquer,
Ctrl+G… très vite.

### Valider un point comme auditeur (nouveau)

**Compteur unique** : en haut de l'arbre et dans l'audit, TagWright affiche
« X problèmes à traiter » — un seul chiffre qui regroupe les erreurs sûres
et les points à vérifier non encore validés. Il descend au fur et à mesure
de votre travail.

**Description directe des images** : quand vous ajoutez un texte alternatif
à une figure et cliquez « Appliquer », elle disparaît immédiatement des
problèmes (plus d'étape « à vérifier » intermédiaire). Image sans alt =
problème ; image décrite = réglé.

**La case « validé par l'auditeur »** n'apparaît que lorsque l'élément
sélectionné porte un point « à vérifier » (hiérarchie de titres, liens,
tableaux). Pour ces cas, vous n'éditez rien : vous confirmez simplement
« j'ai vérifié, c'est correct », et le point sort du compteur. La case
agit immédiatement (pas besoin d'Appliquer) et ne masque JAMAIS une erreur
sûre. Pour les images, elle est inutile : décrire une figure la règle
directement, donc la case reste masquée.

**Persistance** : vos validations sont enregistrées dans un fichier
compagnon à côté du PDF (`mondocument.tagwright.json`). Le PDF lui-même
reste propre, sans note d'audit dedans. En rouvrant le document, TagWright
recharge automatiquement vos validations. Vous pouvez archiver ou partager
ce fichier compagnon comme trace de votre audit.

**Sécurité** : toutes les modifications se font EN MÉMOIRE. Le fichier
d'origine n'est jamais touché tant que vous n'enregistrez pas. Utilisez
« Enregistrer sous » (Ctrl+Maj+S) pour produire un nouveau fichier corrigé
et garder l'original intact. Si vous remplacez un fichier existant, sa version
d'avant la session est conservée à côté, avec l'extension `.bak`. Un nouveau
remplacement lors d'une session suivante met ce `.bak` à jour.

**Auteurs** : séparez plusieurs auteurs par des points-virgules
(« Diop, Awa; Jean Martin »).

---

## Installation (une seule fois)

Dans un terminal ouvert dans le dossier `TagWright` :

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

Python 3.11 ou plus récent est requis. Sous Linux, wxPython s'installe par la
distribution ; l'interface n'y a pas encore été testée.

## Lancer

    python main.py

---

## Validation PDF/UA avec veraPDF (nouveau)

TagWright donne SON audit (onglet Audit). L'onglet **Validation PDF/UA**
permet de croiser cet audit avec **veraPDF**, le validateur de référence
officiel pour la norme PDF/UA (ISO 14289), maintenu par les auteurs mêmes
de la norme (Open Preservation Foundation et PDF Association).

Le principe : vous corrigez votre document dans TagWright, vous l'enregistrez,
puis vous lancez veraPDF (F9). TagWright affiche le verdict officiel —
« conforme PDF/UA » ou la liste des règles ISO non respectées, avec leur
clause et le nombre d'occurrences. C'est le tampon de la norme, pas seulement
l'avis de l'outil.

**Prérequis** : veraPDF doit être installé sur votre ordinateur (il est
gratuit et open source, depuis verapdf.org) et nécessite Java. Si TagWright
ne le trouve pas automatiquement, indiquez son emplacement via la variable
d'environnement VERAPDF_PATH. Sans veraPDF installé, le reste de TagWright
fonctionne normalement ; seul cet onglet affiche un message d'aide.

**Important** : veraPDF lit un fichier sur le disque. Enregistrez vos
modifications (Ctrl+Maj+S) avant de valider, sinon le verdict portera sur
l'ancienne version. Un verdict devient « périmé » dès que le document change, et
un verdict périmé n'est jamais repris dans le rapport d'audit. Comme veraPDF fait les vérifications « machine » du
Protocole Matterhorn, il ne juge pas la PERTINENCE de vos textes alternatifs
(ça reste votre travail d'auditeur) — il vérifie qu'ils existent et que la
structure est techniquement conforme.

## Marqueur d'identification PDF/UA

Dans l'onglet Validation PDF/UA, le bouton « Déclarer la conformité PDF/UA »
ajoute au document le marqueur de métadonnées (pdfuaid:part) qui DÉCLARE sa
conformité à la norme ISO 14289. Les validateurs comme veraPDF cherchent ce
marqueur avant de lancer leurs tests : sans lui, un document parfaitement
balisé reste « non conforme ».

**Déontologie** : ce marqueur ATTESTE la conformité. Il ne doit être posé
qu'en DERNIÈRE étape, une fois tous les autres problèmes corrigés. TagWright
le rappelle avant de l'ajouter. Le bon réflexe : corriger, valider, et
n'ajouter le marqueur que lorsqu'il ne reste que la clause 5 (le marqueur
lui-même) dans le rapport veraPDF.

## Aller de veraPDF à l'élément à corriger

Dans l'onglet Validation PDF/UA, après avoir sélectionné une règle non
respectée, la liste « Localisations » affiche chaque endroit où le problème
se trouve. Sélectionnez une localisation et appuyez sur Entrée (ou
double-cliquez) : TagWright bascule sur l'onglet Structure et place le curseur
directement sur l'élément fautif, prêt à être corrigé (par exemple pour
ajouter un texte alternatif à une figure).

Ce pont s'appuie sur le numéro d'objet PDF que veraPDF indique dans chaque
localisation, ce qui permet de retrouver l'élément de façon fiable. Si le
document a été modifié depuis la dernière validation, relancez la validation
pour rafraîchir les localisations.

## Corriger les types de structure non standard (clause 7.1)

Menu Outils → « Corriger les types non standard (rôles) ». Ce dialogue liste
les types de structure non standard utilisés dans le document qui ne sont pas
reliés à un type standard (ce que veraPDF signale sous la clause 7.1). Pour
chacun, vous choisissez le type standard correspondant ; TagWright l'inscrit
dans le RoleMap du document (le dictionnaire de correspondance des rôles, à la
racine de l'arbre de structure).

Le choix de la correspondance relève de votre jugement d'auditeur : le
dialogue propose une suggestion (par exemple « P » par défaut), mais c'est
vous qui décidez du type standard le plus approprié au contenu réel de
l'élément. Après application, enregistrez puis relancez la validation veraPDF
pour confirmer.

## Créer le balisage d'un PDF non balisé (expérimental)

Menu Outils → « Créer le balisage (expérimental) ».

1. TagWright demande la **langue** si les métadonnées ne l'indiquent pas. Il ne
   la suppose jamais.
2. Il regroupe le texte en **paragraphes** et propose des **titres**, d'après la
   taille réelle des caractères : la taille la plus courante est celle du corps,
   les textes courts nettement plus grands deviennent H1, H2, etc.
3. Il vous fait décider du sort des **images et tracés** (voir plus bas).

**Ce qui est contrôlé.** Avant et après l'opération, TagWright compare chaque
page : texte, position de chaque caractère et image au pixel près. Si une page
diffère, elle est laissée intacte et signalée. Une page que TagWright ne sait
pas lire avec certitude est refusée, avec la raison. Ctrl+Z annule chaque étape.

**Ce qui n'est pas encore reconnu.** Listes, tableaux et liens deviennent de
simples paragraphes. L'ordre de lecture est celui dans lequel la page a été
écrite, ce qui peut différer de l'ordre visuel. Le texte arabe ou hébreu peut
s'afficher à l'envers dans l'arbre, selon le logiciel d'origine. Une page
numérisée, sans texte, demande une reconnaissance de caractères.

La détection des titres est une **aide, pas une vérité** : une grande police
peut servir à autre chose. C'est là que votre jugement d'auditeur intervient.

Selon l'état du document :
- **des pages ne sont pas balisées** → TagWright balise ces pages-là, sans
  toucher aux autres ;
- **balisé mais sans aucun titre** → il propose de transformer en titres les
  paragraphes écrits en plus grand. Seuls des rôles changent ;
- **déjà balisé avec des titres** → rien à créer ; utilisez l'onglet Structure.

## Décider des images et des éléments décoratifs

Menu Outils → « Images et éléments décoratifs ». Ce dialogue s'ouvre aussi à la
fin du balisage.

La norme PDF/UA (clause 7.1) exige que **tout** le contenu d'une page soit
balisé ou déclaré décoratif. La liste présente chaque image, dessin, filet ou
fond qui n'a pas de statut, avec sa taille, sa place dans la page et le texte
qui le précède. La première colonne donne la décision :
- **Figure à décrire** : une Figure est ajoutée à l'arbre, au bon endroit. Elle
  reste signalée en erreur tant qu'elle n'a pas de texte alternatif ;
- **Décoratif** : les lecteurs d'écran l'ignoreront.

Espace change la décision, et le lecteur d'écran annonce la nouvelle (Windows 10
version 1709 ou plus récent). Seuls les filets, cadres, puces et fonds de texte
sont proposés comme décoratifs ; une image ne l'est jamais d'office.

## Exporter un rapport d'audit

Menu Fichier → « Exporter le rapport d'audit ». TagWright produit un document
récapitulant l'état d'accessibilité du PDF : synthèse, métadonnées, inventaire
de la structure, erreurs certaines et points à vérifier classés par critère
WCAG / Matterhorn, et le verdict veraPDF si une validation a été lancée
auparavant.

Deux formats sont proposés :
- **HTML** : présentation soignée, consultable dans un navigateur, imprimable.
  Le rapport est lui-même accessible (langue déclarée, structure de titres
  cohérente, tableaux avec en-têtes et légendes) — vous pouvez le relire au
  lecteur d'écran ou le transmettre tel quel ;
- **Markdown** : format texte léger, lisible directement et facile à reprendre.

Le rapport conserve la distinction fondamentale entre les **erreurs
certaines** (ce que la machine établit seule) et les **points à vérifier**
(ce qui demande le jugement d'un auditeur), et rappelle en conclusion les
limites des vérifications automatiques.

## Corriger les tableaux

Menu Outils → « Corriger les tableaux ».

Un tableau accessible suppose que chaque cellule de données puisse être
rattachée à ses en-têtes. Cela demande que les cellules d'en-tête soient
déclarées comme TH (et non TD), et qu'elles portent un attribut **Scope**
indiquant si l'en-tête vaut pour sa colonne (Column), sa ligne (Row) ou les
deux (Both). PDF/UA rend cet attribut obligatoire sur les TH.

Le dialogue présente la grille sous forme de liste navigable au clavier : une
entrée par cellule, avec sa position, son rôle et sa portée. Les en-têtes sans
portée sont signalés. Vous pouvez corriger cellule par cellule, ou lancer une
**correction automatique** sur les tableaux réguliers, qui applique la
convention usuelle : première ligne en en-têtes de colonne, première colonne
en en-têtes de ligne, cellule d'angle en « Both ».

**Vérifier la cohérence.** Le bouton « Vérifier la cohérence » signale les
incohérences sans rien modifier : en-tête sans portée, portée sur une cellule
de données, en-tête isolé au milieu du tableau, cellule d'angle qui devrait
gouverner les deux directions, ou colonne ayant deux en-têtes concurrents.

Ce garde-fou existe parce que corriger un tableau cellule par cellule fait
perdre la vue d'ensemble : une erreur qui saute aux yeux sur une grille passe
facilement inaperçue quand on parcourt une liste au lecteur d'écran. TagWright
signale, mais ne corrige pas de lui-même : la décision reste la vôtre.

**Limite assumée** : quand les lignes n'ont pas toutes le même nombre de
cellules, le tableau comporte probablement des fusions. TagWright refuse alors
la correction automatique plutôt que de risquer d'associer les mauvaises
cellules — ces tableaux se corrigent cellule par cellule. Les tableaux
complexes peuvent en outre nécessiter l'attribut Headers, qui relève d'un
travail manuel plus fin.

À noter : poser une portée sur une cellule de données la requalifie
automatiquement en en-tête, puisque le Scope n'a de sens que sur un TH. Cela
ne pose aucun problème : la distinction visuelle entre TD et TH n'a pas de
signification pour un lecteur d'écran.

## Détecter les tableaux non balisés

Menu Outils → « Détecter les tableaux non balisés ».

Beaucoup de documents comportent des tableaux à l'écran — des données
alignées en lignes et colonnes — sans qu'aucune structure Table ne les
décrive. Un lecteur d'écran lit alors les cellules à la suite, comme du texte
ordinaire : la relation entre une valeur et son en-tête est perdue, et le
problème est invisible dans l'arbre de structure.

TagWright analyse la position du texte sur chaque page et repère les
alignements réguliers qui trahissent une grille. Il présente les zones
trouvées avec leurs dimensions, leur contenu et un indice de fiabilité.

**Ce que fait cette fonction, et ce qu'elle ne fait pas.** Elle *signale* :
elle ne transforme pas encore ces zones en tableaux balisés. C'est déjà utile
— on ne peut pas corriger ce qu'on ne voit pas — et cela permet de documenter
le défaut dans un audit, ou de demander une correction à la source.

**Limites.** La détection repose sur l'alignement du texte. Elle peut manquer
un tableau à la mise en page irrégulière, ne traite qu'une grille par page, et
peut se tromper sur du texte aligné qui n'est pas un tableau (une mise en page
en colonnes, par exemple). L'indice de fiabilité et l'aperçu du contenu vous
permettent de juger.

Cette fonction nécessite la bibliothèque pdfminer.six, qui calcule les
positions réelles du texte.

## Raccourcis clavier

- **Ctrl+O** : ouvrir un PDF
- **Ctrl+R** : (ré)analyser l'accessibilité
- **Ctrl+G** : aller à la figure suivante sans texte alternatif
- **Ctrl+E** : éditer le texte alternatif de l'élément sélectionné
- **Ctrl+S** : remplacer le fichier d'origine (confirmation, copie `.bak`)
- **Ctrl+Maj+S** : enregistrer sous un nouveau fichier
- **F5** : onglet Métadonnées
- **F6** : onglet Structure (arbre)
- **F8** : onglet Audit
- **F9** : onglet Validation PDF/UA (veraPDF)
- **Ctrl+Q** : quitter

Dans l'arbre : flèches pour naviguer, flèche droite/gauche pour
déplier/replier. Dans l'audit : flèches pour parcourir, Entrée pour aller
à l'élément.

---

## NVDA ne lit pas le texte des boîtes de dialogue ?

NVDA lit ce texte comme la « description » de la boîte. Vérifiez que cette
lecture est activée : NVDA+N, Préférences, Paramètres, catégorie « Présentation
des objets », case « **Annonce de la description des objets** ». Ce réglage vaut pour
toutes les applications, pas seulement TagWright.

## À tester avec NVDA

Ouvrez un vrai PDF de votre travail :

1. À l'ouverture, l'onglet Structure s'affiche et l'arbre est rempli.
   NVDA annonce-t-il, pour chaque nœud, le rôle puis le libellé, et pour
   les nœuds en problème la mention « PROBLÈME » ?
2. Le résumé en haut de l'arbre indique le nombre de problèmes.
3. Onglet Audit (F8) : la liste est-elle bien lue par NVDA (colonnes,
   lignes) ? Sélectionnez un problème, appuyez sur Entrée : bascule-t-on
   sur l'arbre avec le bon élément sélectionné ?
4. Le panneau de propriétés (à droite de l'arbre) reflète-t-il bien le
   nœud sélectionné, y compris « texte alternatif : (aucun) » pour les
   figures non décrites ?

Comparez le nombre de figures sans alt et les soucis de titres avec ce que
vous voyez dans votre chaîne d'audit habituelle : les chiffres devraient
concorder.

---

## Structure du projet

    TagWright/
    ├── main.py               Lanceur
    ├── pyproject.toml        Dépendances et réglages des outils
    ├── docs/                 Audit et plan d'action
    ├── outils/               Contrôle du moteur sur un dossier de PDF
    ├── script/               Installation de veraPDF
    ├── tests/
    └── tagwright/
        ├── core/             Moteur, sans aucune dépendance à l'interface
        └── ui/               Interface wxPython

---

## Développer et tester

    pip install -e ".[dev]"
    python -m pytest
    python -m ruff check .
    python -m mypy

Pour éprouver le moteur de balisage sur un dossier de PDF, sans les modifier :

    python outils/controle_corpus.py DOSSIER

Le script échoue si une page change de texte ou d'apparence sans être refusée.

N'ajoutez jamais de document privé ou de client au dépôt.

---

## Licence

[Apache 2.0](LICENSE). veraPDF est un logiciel séparé, sous GPLv3+ ou MPLv2+,
que TagWright appelle sans l'inclure.
