# Interface : analyse et proposition de refonte

Analyse faite le 27 décembre 2026 sur la version en développement. Chaque écran a été ouvert avec un document d'essai, et le parcours au clavier relevé. Il manque l'essentiel, que seul un essai peut donner : l'avis d'auditeurs, voyants ou non.

**Fait** : toutes les étapes sauf le thème sombre et l'essai par trois auditeurs. La suite décrit la proposition ; ce qui a changé en route :

- « Livrer » est une septième vue (Ctrl+7), pas une boîte : on y revient sans rien rouvrir.
- **À juger** (28 décembre) : Entrée va aux verdicts « Conforme », « Non conforme », « Non applicable ». En donner un l'enregistre et passe au critère suivant ; Échap revient à la liste.
- **Les menus** (28 décembre) : « Outils » est remplacé par « Corriger » (créer ce qui manque, puis corriger ce qui existe) et « Vérifier » (parcours guidé, analyse, contrastes).
- **L'aspect** (28 décembre) : voir « Le fil de lecture » plus bas.
- **Les onglets sont revenus** (28 décembre). Une liste de vues, à gauche, les avait remplacés. À l'essai avec NVDA, les onglets se sont montrés plus confortables : Ctrl+Tab de partout, flèches sur l'onglet, « 2 sur 7 » dit par Windows. Le bandeau prend aussi moins de place : la page du PDF est plus grande.
- **Livrer** commence par « Avant de livrer » : ce qui reste à corriger, à juger, à enregistrer et à valider. Entrée, sur les deux premières lignes, va à la vue concernée.
- **Réactivité** (28 décembre) : pendant une flèche dans une liste, TagWright ne fait plus rien d'autre. La fiche et l'aperçu suivent quand le curseur s'arrête (`repos.py`), et la page est dessinée à part. Temps avant que le texte d'une ligne soit prêt pour NVDA, sur un document de 60 pages et 307 problèmes : « À corriger » 54 ms avant, 6 ms après ; « À juger » 49 puis 11 ; Structure 25 puis 4.
- **Finition** (28 décembre) : un grand titre par vue, l'arbre et les boîtes de dialogue ont le même aspect que le reste, et les textes s'accordent (« 1 image », jamais « 1 image(s) »).
- Le contraste élevé de Windows est lu au démarrage de TagWright.

## Ce qui marche, et qu'il faut garder

- Les contrôles sont ceux de Windows : NVDA, JAWS et le Narrateur les connaissent déjà.
- Chaque champ a un nom, chaque onglet une touche.
- Un problème est toujours dit avec des mots, jamais par la seule couleur.
- Tout ce que montre l'aperçu est aussi écrit.

## Ce qui gêne

1. **Les onglets suivent les données, pas le travail.** Un auditeur ouvre, corrige, juge, vérifie, livre. Il trouve « Métadonnées, Structure, Audit, Validation, Ordre de lecture ».
2. **Le problème et sa correction sont séparés.** L'audit dit « Onglet Structure, champ Texte alternatif ». Il faut changer d'onglet, corriger, revenir, retrouver sa ligne. Pour 100 images, on le fait 100 fois.
3. **L'accueil est une impasse.** Au démarrage, on voit des champs grisés. Rien ne dit quoi faire, sauf la barre d'état. Il n'y a pas de documents récents.
4. **Le menu Outils mélange tout.** Il a 13 entrées : analyses, créations, corrections. On ne sait pas laquelle concerne le document ouvert.
5. **Il y a deux endroits pour les erreurs.** La validation veraPDF a son onglet, avec sa liste, alors que ses échecs rejoignent déjà l'audit.
6. **La priorité est cachée.** « Bloquant » n'apparaît que dans le détail. Des descriptions sont coupées à l'écran.
7. **L'avancement ne se voit pas.** Rien ne dit en permanence combien il reste à corriger, ni si le document est enregistré.
8. **L'aspect est neutre.** Tout a la même importance : même gris, même taille, même espacement. L'aperçu, utile aux voyants, est désactivé au départ.

## L'idée directrice

**Le problème, sa correction et son emplacement sont au même endroit.** On choisit un problème, on le corrige sur place, et TagWright passe au suivant.

Avec NVDA, corriger dix images sans description donnerait ceci :

1. Flèche bas dans la liste : « Image sans texte alternatif, page 3, bloquant, 1 sur 10 ».
2. Entrée : le focus va dans le champ « Texte alternatif » de cette image.
3. On écrit, puis Entrée : « Appliqué. Reste 9. Image suivante, page 4 ».

## La nouvelle fenêtre

Trois zones, dans cet ordre au clavier. F6 passe de l'une à l'autre.

1. **Les onglets**, en haut, un par vue. Ctrl+Tab ou flèches pour choisir, Ctrl+1 à Ctrl+7 pour y aller directement. Chaque onglet dit ce qu'il y reste à faire, par exemple « À corriger, 12 ».
2. **La liste de travail**, au centre : problèmes, critères, arbre ou lecture, selon la vue.
3. **L'élément choisi**, à droite : de quoi il s'agit, où il est, l'aperçu, et le contrôle qui sert à le corriger. Jamais un renvoi vers un autre écran.

Les six vues :

| Vue | Contenu | Remplace |
| --- | --- | --- |
| Document | État général, titre, langue, prochaine action conseillée | Métadonnées, parcours guidé |
| À corriger | Tous les problèmes, TagWright et veraPDF, par priorité | Audit, liste veraPDF |
| À juger | Les critères humains, un par un, avec ce qu'il faut regarder | Une vue de l'audit |
| Structure | L'arbre et les propriétés | Structure |
| Lecture | Ce que dit un lecteur d'écran | Ordre de lecture |
| Couleurs | Les contrastes et l'évaluateur | Boîte « Contrastes des couleurs » |

**Sans document**, la fenêtre propose trois actions : ouvrir un PDF, reprendre un document récent, auditer un dossier.

**Livrer** devient une seule boîte : enregistrer, valider avec veraPDF, exporter le rapport.

**Les menus restent complets**, rangés par moment du travail : Fichier, Édition, Structure, Détecter, Vérifier, Affichage, Aide.

## Aspect

**Le fil de lecture** est l'élément marquant. La vraie page du PDF est montrée en grand ; dans sa marge, ses balises sont numérotées dans l'ordre où un lecteur d'écran les dit, et reliées à leur place. Ce qui est à corriger est en rouge et en gras. C'est aussi le dessin de l'écran d'accueil et l'idée de l'icône. Une personne voyante comprend ainsi d'un regard ce que TagWright répare. Rien n'y est caché aux autres : la vue Lecture dit la même chose, dans le même ordre.

Tout le reste s'efface :

- **Couleur** : le bandeau est bleu pétrole. Les onglets y sont les intercalaires d'un dossier : celui qui est ouvert est blanc et se fond dans la page. L'ambre marque ce qui reste à corriger, et ne sert que sur ce fond sombre.
- **Titres** : Bahnschrift, le dessin des panneaux routiers, fait pour être lu de loin ; elle est dans Windows. Le texte garde la police du système, un dixième plus grande que le réglage de Windows.
- **Focus** : un anneau épais de deux pixels, détaché du bouton.
- **Alignement** : à gauche, partout. Aucune description coupée : elle passe à la ligne.
- **Petite fenêtre** (800 sur 600, ou zoom de Windows) : l'image de la page disparaît la première, puis la vue défile. Aucun champ n'est écrasé.

| Rôle | Couleur | Contraste sur blanc | Sur le fond de marge |
| --- | --- | --- | --- |
| Encre, texte | #14262B | 15,64 pour 1 | 13,84 pour 1 |
| Canard, sélection et bouton principal | #0A5A61 | 7,93 pour 1 | 7,01 pour 1 |
| Rouge de correction, erreur certaine | #A8231B | 7,18 pour 1 | 6,36 pour 1 |
| Ocre, à vérifier | #755000 | 7,23 pour 1 | 6,39 pour 1 |
| Vert, conforme | #1F6B3A | 6,51 pour 1 | 5,76 pour 1 |
| Gris, contours et boutons inactifs | #526A6F | 5,75 pour 1 | 5,09 pour 1 |
| Fond de marge | #EDF2F2 | sans objet | sans objet |

Sur le bandeau (#0B2E35, onglet survolé #1D5059), le blanc et l'ambre (#FFC24B) dépassent 4,5 pour 1.

Un état s'écrit toujours en toutes lettres ; la couleur ne fait que le confirmer. En contraste élevé, TagWright abandonne sa palette et prend celle de Windows. Le thème sombre attend la version de wxPython qui sait mettre en sombre les menus et les listes de Windows : le faire à moitié donnerait une fenêtre à deux couleurs.

## Ce qu'on ne fera pas

- Pas de contrôle fabriqué à la main là où Windows en a un : il deviendrait muet pour un lecteur d'écran. TagWright peint les boutons et les onglets, mais ce sont ceux de Windows (`tagwright/ui/dessin.py`, `tagwright/ui/vues.py`).
- Pas de bouton réduit à une icône.
- Pas de changement des touches connues (Ctrl+O, Ctrl+Z, F5 à F9), sauf F6. Elle deviendrait « zone suivante », comme dans Windows. L'arbre passerait à Ctrl+4.

## Ordre de réalisation

Chaque étape laisse une application utilisable, et se termine par un essai avec NVDA.

1. **Corriger sur place (fait).** La vue « À corriger », avec le contrôle de correction à droite et le passage au problème suivant. C'est le plus grand gain.
2. **La nouvelle navigation (fait).** Une liste de vues, puis des onglets redessinés ; accueil et documents récents.
3. **À juger et Livrer (fait).** Les critères un par un, puis la vue de fin.
4. **L'aspect (fait, sauf le thème sombre).** Palette, tailles, page visible au départ, contraste élevé, fil de lecture.
5. **Rangement des menus (fait)**, puis essai par trois auditeurs, dont au moins un utilisateur de lecteur d'écran.
