# Interface : analyse et proposition de refonte

Analyse faite le 27 décembre 2026 sur la version en développement. Chaque écran a été ouvert avec un document d'essai, et le parcours au clavier relevé. Il manque l'essentiel, que seul un essai peut donner : l'avis d'auditeurs, voyants ou non.

**Fait le 27 décembre 2026** : les étapes 1, 2 et 4, et la vue « Livrer » de l'étape 3. La suite décrit la proposition ; ce qui a changé en route :

- « Livrer » est une septième vue (Ctrl+7), pas une boîte : on y revient sans rien rouvrir.
- La vue « À juger » garde la liste des critères et la boîte de jugement.
- Les menus n'ont pas encore été rangés.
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

1. **La liste des vues**, à gauche, remplace les onglets. Flèches pour choisir, Ctrl+1 à Ctrl+7 pour y aller directement. Chaque vue dit ce qu'il y reste à faire, par exemple « À corriger, 12 ».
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

L'outil vient de l'atelier de correction : une page, une marge, un trait de couleur pour ce qui est à revoir. La page du PDF est la seule chose très visible ; le reste s'efface.

- **Texte** : la police du système, en trois tailles seulement. Titre de vue 16 points, contenu 10 points, précision 9 points. La taille choisie dans Windows est respectée.
- **Alignement** : à gauche, partout. Aucune description coupée : elle passe à la ligne dans la zone de droite.
- **Espacement** : 8 pixels dans un groupe, 24 entre deux groupes.
- **Un seul élément marquant** : le trait de marge. L'élément choisi porte le même trait dans la liste, dans l'aperçu et à côté de sa correction.

| Rôle | Couleur | Contraste sur blanc | Sur le fond de marge |
| --- | --- | --- | --- |
| Encre, texte | #14262B | 15,64 pour 1 | 13,84 pour 1 |
| Canard, sélection et bouton principal | #0A5A61 | 7,93 pour 1 | 7,01 pour 1 |
| Rouge de correction, erreur certaine | #A8231B | 7,18 pour 1 | 6,36 pour 1 |
| Ocre, à vérifier | #755000 | 7,23 pour 1 | 6,39 pour 1 |
| Vert, conforme | #1F6B3A | 6,51 pour 1 | 5,76 pour 1 |
| Fond de marge | #EDF2F2 | sans objet | sans objet |

Un état s'écrit toujours en toutes lettres ; la couleur ne fait que le confirmer. En contraste élevé, TagWright abandonne sa palette et prend celle de Windows. Un thème sombre viendra ensuite.

## Ce qu'on ne fera pas

- Pas de contrôle dessiné à la main là où Windows en a un : il deviendrait muet pour un lecteur d'écran.
- Pas de bouton réduit à une icône.
- Pas de changement des touches connues (Ctrl+O, Ctrl+Z, F5 à F9), sauf F6. Elle deviendrait « zone suivante », comme dans Windows. L'arbre passerait à Ctrl+4.

## Ordre de réalisation

Chaque étape laisse une application utilisable, et se termine par un essai avec NVDA.

1. **Corriger sur place (fait).** La vue « À corriger », avec le contrôle de correction à droite et le passage au problème suivant. C'est le plus grand gain.
2. **La nouvelle navigation (fait).** La liste des vues remplace les onglets ; accueil et documents récents.
3. **À juger et Livrer (Livrer fait).** Les critères un par un, puis la boîte unique de fin.
4. **L'aspect (fait, sauf le thème sombre).** Palette, tailles, aperçu visible au départ, contraste élevé.
5. **Rangement des menus**, puis essai par trois auditeurs, dont au moins un utilisateur de lecteur d'écran.
