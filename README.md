# TagWright

Éditeur de PDF accessible, pensé pour NVDA dès le départ.

**Version actuelle : 0.5.0b2, version de test.** Gardez toujours une copie de vos
documents.

> **Balisage automatique : expérimental.** TagWright compare le texte, sa
> position et l'image de chaque page avant et après, et annule tout écart. Ce
> contrôle protège l'apparence du document ; il ne dit pas si les titres et les
> paragraphes proposés sont justes. Relisez toujours l'arbre obtenu.

**Ce que l'audit couvre.** TagWright applique 37 contrôles automatiques et
présente les 46 critères du référentiel RAPDF 1.1, dont la plupart demandent
votre jugement. Il dit toujours ce qui n'a pas été contrôlé. Il mesure
le contraste du texte des pages, pas celui du texte des images ni des champs. Il
ne juge pas l'ordre de lecture : il vous le montre (F7). La liste des règles et
leur fiabilité mesurée sont dans [docs/REGLES.md](docs/REGLES.md).

---

## Ce que TagWright sait faire maintenant

À l'ouverture d'un PDF (Ctrl+O), TagWright lit ses métadonnées ET sa
structure réelle, puis montre sept vues. Chaque vue a son onglet :
Ctrl+Tab et Ctrl+Maj+Tab passent de l'un à l'autre, comme les flèches quand on est
sur un onglet ; Tab ou Entrée va dans la vue. Ctrl+1 à Ctrl+7 y vont
directement. F6 passe d'une zone à l'autre. Chaque vue dit ce qu'il y reste à
faire, par exemple « À corriger, 12 ».

**Sans document**, l'accueil propose d'ouvrir un PDF, de reprendre un document
récent, d'auditer un dossier ou de comparer deux couleurs. La liste des documents
récents reste sur votre ordinateur, et un bouton l'efface.

**Vue Document** (Ctrl+1) — l'action conseillée, l'état du document, puis ses
informations : titre, langue (`/Lang` sur le catalogue racine), auteur, sujet,
mots-clés, et l'option « afficher le titre plutôt que le nom de fichier ».

**Par où commencer : F4.** Le parcours guidé liste les étapes, de l'ouverture à la
validation, dit où en est chacune et ouvre celle que vous choisissez.

**Vue À corriger** (Ctrl+2 ou F3) — un problème, son emplacement et sa correction
ensemble. Flèches pour choisir un problème, Entrée pour aller au champ ou au
bouton qui le corrige, Entrée encore pour appliquer : TagWright dit ce qui reste
et passe au suivant. Échap revient à la liste. Ctrl+Z annule et revient au
problème. Quand un point ne se corrige pas dans TagWright, la vue le dit.

**Vue Couleurs** (Ctrl+6) : chaque association de texte et de fond
du document, de la moins à la plus contrastée, avec les textes concernés. On peut
y essayer deux couleurs et demander une couleur plus contrastée, même sans
document ouvert.

**Vue Structure** (Ctrl+4) — l'arbre de balises RÉEL du PDF :
- chaque nœud annonce son rôle (H1, P, Figure, Table…), son libellé,
  et, s'il pose problème, un signal « PROBLÈME : … » lu par NVDA ;
- les nœuds à problème sont aussi affichés en rouge ;
- le panneau de propriétés montre le rôle, le libellé, l'emplacement, le texte
  alternatif et les problèmes de l'élément sélectionné.

**Modifier un texte** (F2, dans la vue Structure) : corrige un paragraphe, un
titre ou une cellule. La police, la taille et la couleur sont gardées et les mots
repassent à la ligne. C'est la seule opération qui change ce qu'on voit :
TagWright contrôle que tout le reste de la page est identique, et refuse un texte
qui n'a pas la place. Si une lettre manque à la police du PDF, une police proche
de Windows écrit le mot. Pas encore pris en charge : l'écriture de droite à
gauche et le texte partagé entre plusieurs pages.

**Assistant Gemini** (menu Édition, facultatif) : avec votre propre clé, Gemini
propose le texte alternatif d'une image ; vous le relisez avant de l'appliquer.
TagWright n'envoie que l'image choisie et, si vous l'acceptez, le texte voisin,
après votre accord pour chaque document. Il demande à Google de ne rien
conserver. Votre clé est chiffrée par Windows. Avec une clé gratuite, Google peut
utiliser et relire ce qu'il reçoit : pour des documents confidentiels, prenez une
clé payante, ou n'utilisez pas l'assistant.

**Vue À juger** (Ctrl+3) : une liste, et deux contenus au choix dans « Afficher » :
- **Critères à juger** : les critères du RAPDF 1.1. Entrée va aux
  verdicts : « Conforme », « Non conforme », « Non applicable ». En choisir un
  l'enregistre et passe au critère suivant ; Échap revient à la liste. Juste
  avant, deux champs : un commentaire et, si vous voulez, votre nom ;
- **Tous les contrôles automatiques**, avec leur état : conforme, non conforme,
  à vérifier, non applicable ou non testé.

Sous la liste, le champ « Détail » donne l'explication et la correction
conseillée. En haut, une phrase dit combien de contrôles ont été faits et
combien de critères attendent votre jugement.

**Vue Livrer** (Ctrl+7) : enregistrer, exporter le rapport et valider avec veraPDF
(voir plus bas). Les échecs de veraPDF rejoignent la vue À corriger, sans répéter ce
que TagWright a déjà signalé.

**Vue Lecture** (Ctrl+5 ou F7) : le document en texte continu, dans l'ordre que
suit un lecteur d'écran. Entrée va à l'élément. TagWright y signale le texte
absent de l'arbre et les retours en arrière dans la page.

### Référentiel et catégories de constats

TagWright s'appuie sur **WCAG 2.2 niveau AA**, **PDF/UA (ISO 14289)** et le
**Protocole Matterhorn 1.1**, dont il ne contrôle qu'une partie.
C'est la cible actuelle : WCAG 2.2 est la recommandation W3C en vigueur
(et norme ISO/IEC 40500:2025). WCAG 3.0 n'est encore qu'un brouillon de
travail ; viser 2.2 AA prépare directement la future 3.0.

Les constats sont séparés en deux catégories, car un bon outil d'audit ne
prétend pas trancher ce qui relève de l'expertise humaine :

- **Erreurs sûres** : défauts certains, détectés sans ambiguïté.
  Exemples : document non balisé, figure sans aucun texte alternatif,
  langue ou titre absents, saut de niveau de titre, lien non balisé.
- **À vérifier** : points repérés qui demandent VOTRE jugement d'auditeur.
  Exemples : un texte alternatif qui ressemble à un nom de fichier, un lien
  « cliquez ici », une page qui semble numérisée.

Cas important : un PDF **non balisé** (souvent issu d'une conversion
HTML/Word qui a perdu la sémantique) est signalé comme l'erreur la plus
grave. Visuellement il peut sembler structuré, mais pour un lecteur
d'écran c'est un mur de texte.

### Édition de la structure (nouveau)

Dans la vue Structure, le panneau de propriétés (à droite) est désormais
**éditable**. Chaque élément y est nommé par le texte qu'il affiche. Pour l'élément sélectionné, vous pouvez :
- modifier son **rôle** (liste déroulante : H1, P, Figure, Table…) ;
- saisir son **texte alternatif**, si c'est une image. Pour un titre, un
  paragraphe ou tout autre élément, ce champ n'apparaît pas ;
- le **rendre décoratif** (artefact) s'il ne porte pas d'information :
  il sort alors de l'arbre et son contenu est déclaré décoratif dans la page.

Cliquez « Appliquer » (ou utilisez le bouton artefact).
Le marqueur de problème et l'audit se mettent à jour aussitôt.

**Annuler et rétablir** : Ctrl+Z et Ctrl+Y, ou le menu Édition. Dans un champ de
saisie, ces touches agissent sur votre frappe. Les champs de la vue
Document ne font pas partie de cet historique.

**Aide pour les images en série** : « Corriger > Figure suivante sans texte
alternatif » (Ctrl+G) saute directement à la prochaine image non décrite ;
Ctrl+E place le focus sur le champ texte alternatif. Pour un document comme
un rapport très illustré, on enchaîne ainsi Ctrl+G, saisie, Appliquer,
Ctrl+G… très vite.

### Modifier l'arbre

Choisissez un élément dans l'arbre, puis le menu Structure, ou la touche
Applications :
- **Monter, descendre** : Alt+Maj+Haut et Alt+Maj+Bas ;
- **Sortir d'un niveau, placer dans le précédent** : Alt+Maj+Gauche et
  Alt+Maj+Droite ;
- **Envelopper** plusieurs éléments qui se suivent, par exemple dans une section ;
- **Fusionner** avec les suivants, quand un paragraphe a été coupé ;
- **Scinder** un élément à une ligne de votre choix ;
- **Supprimer un niveau** en gardant son contenu ;
- **Transformer en liste** ou en table des matières.

Déplacer un élément change l'ordre de lecture, jamais l'apparence de la page.

### Savoir où est un élément

Le champ « Emplacement et apparence » donne en toutes lettres la page, la
position, la taille et la couleur. Pour qui voit l'écran, « Affichage > Afficher
l'aperçu de la page » montre la page avec l'élément encadré.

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
sélectionné porte un point « à vérifier » (description douteuse, lien vague,
en-têtes de tableau). Pour ces cas, vous n'éditez rien : vous confirmez simplement
« j'ai vérifié, c'est correct », et le point sort du compteur. La case
agit immédiatement (pas besoin d'Appliquer) et ne masque JAMAIS une erreur
sûre. Pour les images, elle est inutile : décrire une figure la règle
directement, donc la case reste masquée.

**Persistance** : vos jugements sont enregistrés, avec leur date et leur
historique, dans un fichier compagnon à côté du PDF
(`mondocument.tagwright.json`). Le PDF lui-même reste propre. Si le PDF change
dans un autre logiciel, ou si le balisage est refait, vos jugements sont gardés
mais marqués « à revoir » : ils ne comptent plus tant que vous ne les avez pas
confirmés. Ce fichier contient votre nom si vous l'avez indiqué.

**Sécurité** : toutes les modifications se font EN MÉMOIRE. Le fichier
d'origine n'est jamais touché tant que vous n'enregistrez pas. Utilisez
« Enregistrer sous » (Ctrl+Maj+S) pour produire un nouveau fichier corrigé
et garder l'original intact. Si vous remplacez un fichier existant, sa version
d'avant la session est conservée à côté, avec l'extension `.bak`. Un nouveau
remplacement lors d'une session suivante met ce `.bak` à jour.

**Auteurs** : séparez plusieurs auteurs par des points-virgules
(« Diop, Awa; Jean Martin »).

---

## Installer sous Windows

Téléchargez `TagWright-…-installation.exe` depuis la
[page des versions](https://github.com/mamasene/TagWright/releases), puis
ouvrez-le. Python n'est pas nécessaire. Le `.zip` contient la même chose, sans
installation.

Le programme n'est pas encore signé : Windows affiche « Windows a protégé votre
ordinateur ». Choisissez « Informations complémentaires », puis « Exécuter quand
même ». L'empreinte de chaque fichier est publiée avec lui.

## Installer depuis le code source

Dans un terminal ouvert dans le dossier `TagWright` :

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

Python 3.11 ou plus récent est requis. Sous Linux, wxPython s'installe par la
distribution ; l'interface n'y a pas encore été testée.

## Lancer

    python main.py

---

## Ligne de commande et dossiers entiers

    python -m tagwright audit rapport.pdf
    python -m tagwright report dossier -o resultats
    python -m tagwright fix dossier -o corriges --langue fr-FR

`report` écrit un rapport par document et un tableau de bord. `fix` écrit des
copies corrigées, sans toucher aux originaux. Options, codes de retour, formats
JSON et API Python : [docs/LIGNE_DE_COMMANDE.md](docs/LIGNE_DE_COMMANDE.md).

---

## Validation PDF/UA avec veraPDF (nouveau)

TagWright donne SON audit (vue À corriger). La vue **Livrer**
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
fonctionne normalement ; seule cette vue affiche un message d'aide.

La validation se fait en arrière-plan : vous pouvez continuer à travailler, ou
l'annuler avec le même bouton.

**Important** : veraPDF lit un fichier sur le disque. Enregistrez vos
modifications (Ctrl+Maj+S) avant de valider, sinon le verdict portera sur
l'ancienne version. Un verdict devient « périmé » dès que le document change, et
un verdict périmé n'est jamais repris dans le rapport d'audit. Comme veraPDF fait les vérifications « machine » du
Protocole Matterhorn, il ne juge pas la PERTINENCE de vos textes alternatifs
(ça reste votre travail d'auditeur) — il vérifie qu'ils existent et que la
structure est techniquement conforme.

## Marqueur d'identification PDF/UA

Dans la vue Livrer, le bouton « Déclarer la conformité PDF/UA »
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

Dans la vue Livrer, après avoir sélectionné une règle non
respectée, la liste « Localisations » affiche chaque endroit où le problème
se trouve. Sélectionnez une localisation et appuyez sur Entrée (ou
double-cliquez) : TagWright bascule sur la vue Structure et place le curseur
directement sur l'élément fautif, prêt à être corrigé (par exemple pour
ajouter un texte alternatif à une figure).

Ce pont s'appuie sur le numéro d'objet PDF que veraPDF indique dans chaque
localisation, ce qui permet de retrouver l'élément de façon fiable. Si le
document a été modifié depuis la dernière validation, relancez la validation
pour rafraîchir les localisations.

## Corriger les types de structure non standard (clause 7.1)

Menu Corriger → « Corriger les types non standard (rôles) ». Ce dialogue liste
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

Menu Corriger → « Créer le balisage (expérimental) ».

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

**Ce qu'il reste à faire ensuite.** Listes, tableaux et liens deviennent d'abord
de simples paragraphes ; le parcours guidé (F4) propose de les créer. L'ordre de lecture est celui dans lequel la page a été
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
- **déjà balisé avec des titres** → rien à créer ; utilisez la vue Structure.

## Créer les listes, les liens et les signets

Trois commandes du menu Corriger, à utiliser une fois le document balisé :

- **Créer les listes et sommaires** : TagWright propose les suites de paragraphes
  qui commencent par une puce ou un numéro. Espace accepte ou refuse chacune.
- **Liens et champs de formulaire** : chaque lien et chaque champ reçoit sa balise
  et une description. TagWright en propose une d'après le texte de la page ;
  corrigez celles qui ne disent pas où mène le lien ou quoi saisir. Si le texte
  d'un lien est dessiné d'un seul bloc avec ce qui l'entoure, le lien est annoncé
  juste après ce texte.
- **Créer les signets** : un signet par titre. Les signets existants sont
  remplacés, après confirmation.

## Décider des images et des éléments décoratifs

Menu Corriger → « Images et éléments décoratifs ». Ce dialogue s'ouvre aussi à la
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

Quatre formats sont proposés :
- **HTML** : à lire et à transmettre, lui-même accessible ;
- **Markdown** : à relire et à modifier ;
- **CSV** : une ligne par problème et par critère, pour un tableur ;
- **JSON** : toutes les données, pour un autre logiciel.

Pour chaque problème, le rapport donne la priorité, la page, les références et la
correction conseillée. Il liste l'état de chaque critère et de chaque contrôle.
Le taux de conformité n'est calculé que lorsque tous les critères sont jugés.

## Corriger les tableaux

Menu Corriger → « Corriger les tableaux ».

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

**Cellules fusionnées.** Quand les lignes n'ont pas le même nombre de cellules,
la correction automatique refuse, plutôt que d'associer les mauvaises cellules.
Indiquez alors, pour chaque cellule fusionnée, les lignes et les colonnes qu'elle
occupe.

**Tableaux complexes.** « Relier aux en-têtes » écrit sur chaque donnée la liste
de ses en-têtes (attribut Headers), d'après les portées et les fusions.

À noter : poser une portée sur une cellule de données la requalifie
automatiquement en en-tête, puisque le Scope n'a de sens que sur un TH. Cela
ne pose aucun problème : la distinction visuelle entre TD et TH n'a pas de
signification pour un lecteur d'écran.

## Créer les tableaux non balisés

Menu Corriger → « Créer les tableaux non balisés ».

Beaucoup de documents comportent des tableaux à l'écran — des données
alignées en lignes et colonnes — sans qu'aucune structure Table ne les
décrive. Un lecteur d'écran lit alors les cellules à la suite, comme du texte
ordinaire : la relation entre une valeur et son en-tête est perdue, et le
problème est invisible dans l'arbre de structure.

TagWright analyse la position du texte sur chaque page et repère les
alignements réguliers qui trahissent une grille. Il présente les zones
trouvées avec leurs dimensions, leur contenu et un indice de fiabilité.

Choisissez une zone, dites si sa première ligne ou sa première colonne contient
des en-têtes, puis « Créer ce tableau ». La page garde la même apparence.

**Limites.** La détection repose sur l'alignement du texte. Elle peut manquer un
tableau irrégulier, ou dont les colonnes se touchent presque. Elle peut aussi
prendre une mise en page en colonnes pour un tableau : lisez l'aperçu du contenu
avant de créer. Si la zone contient déjà un lien balisé, créez le tableau d'abord.

## Raccourcis clavier

- **Ctrl+O** : ouvrir un PDF
- **Ctrl+R** : (ré)analyser l'accessibilité
- **F2** : modifier le texte de l'élément choisi dans l'arbre
- **Ctrl+Maj+G** : demander à Gemini un texte alternatif pour l'image choisie
- **Ctrl+G** : aller à la figure suivante sans texte alternatif
- **Ctrl+E** : éditer le texte alternatif de l'élément sélectionné
- **Ctrl+S** : remplacer le fichier d'origine (confirmation, copie `.bak`)
- **Ctrl+Maj+S** : enregistrer sous un nouveau fichier
- **Ctrl+Z**, **Ctrl+Y** : annuler, rétablir
- **Alt+Maj+flèches** : déplacer l'élément choisi dans l'arbre
- **F4** : parcours guidé
- **Ctrl+1** à **Ctrl+7** : Document, À corriger, À juger, Structure, Lecture,
  Couleurs, Livrer
- **F6**, **Maj+F6** : zone suivante, zone précédente
- **F3**, **F5**, **F7**, **F8**, **F9** : À corriger, Document, Lecture, À juger,
  Livrer
- **Ctrl+Q** : quitter

Dans l'arbre : flèches pour naviguer, flèche droite/gauche pour
déplier/replier.

---

## NVDA ne lit pas le texte des boîtes de dialogue ?

NVDA lit ce texte comme la « description » de la boîte. Vérifiez que cette
lecture est activée : NVDA+N, Préférences, Paramètres, catégorie « Présentation
des objets », case « **Annonce de la description des objets** ». Ce réglage vaut pour
toutes les applications, pas seulement TagWright.

## Tester au lecteur d'écran

La [grille de test](docs/TESTS_LECTEURS_ECRAN.md) dit quoi faire et ce que l'on
doit entendre. Vos retours avec NVDA, JAWS ou le Narrateur sont précieux.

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
        ├── cli.py            Ligne de commande
        ├── api.py            Utilisation depuis Python
        ├── lots.py           Traitement de plusieurs documents
        ├── schemas/          Formats JSON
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

Le script échoue si une page change de texte ou d'apparence sans être refusée, ou
si une correction rend l'arbre incohérent.

Pour mesurer les règles d'audit contre veraPDF, voir `outils/mesurer_regles.py`
et [docs/REGLES.md](docs/REGLES.md).

N'ajoutez jamais de document privé ou de client au dépôt.

---

## Licence

[Apache 2.0](LICENSE). veraPDF est un logiciel séparé, sous GPLv3+ ou MPLv2+,
que TagWright appelle sans l'inclure.
