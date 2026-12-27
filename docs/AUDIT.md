# Audit de TagWright

Date : 27 décembre 2026. Version examinée : 0.0.1 (« Phase 4 »).

> **Suite donnée.** Cet audit décrit l'état de départ. Les étapes 0 et 1 du [plan](PLAN.md) ont depuis corrigé les défauts critiques C1, C2, C3, C4 et C6, et les constats M1, M2, M3, M5 et M7 à M11. C5 (un audit trop rassurant) relève de l'étape 2.

## Conclusion

TagWright a de bonnes fondations : le noyau est séparé de l'interface, l'outil distingue erreurs certaines et jugement humain, et il s'appuie sur veraPDF. **Il ne doit pas encore être diffusé ni utilisé sur des documents réels en mode « créer le balisage »** : cette fonction déplace ou altère du texte, et l'audit peut ensuite annoncer zéro problème.

Trois priorités :

1. remplacer la modification du contenu par expressions régulières par un vrai analyseur de flux PDF ;
2. fermer la faille d'exécution de commande par nom de fichier ;
3. rendre l'audit honnête sur ce qu'il n'a pas contrôlé.

## Méthode

- Lecture du noyau et de la majeure partie de l'interface.
- Exécution des 76 tests existants.
- Reproduction des défauts sur des PDF fabriqués pour l'occasion.
- Chaîne complète (balisage, artefacts, métadonnées, marqueur) sur un PDF d'une page imprimé par Microsoft Edge, validée avec veraPDF 1.30.2.
- Création de la fenêtre principale par script, sans l'afficher.

Non couvert : essai avec NVDA, PDF de production (Word, InDesign, scans), gros documents, Linux et macOS. Aucun code n'a été modifié.

## Ce qui est solide

- `core` n'importe jamais l'interface : une ligne de commande et une API sont possibles sans réécriture.
- Les catégories « erreur sûre » et « à vérifier » conviennent à un outil professionnel.
- L'appel à veraPDF et la lecture de son rapport fonctionnent, y compris avec des espaces, des accents et une apostrophe dans le chemin. Le saut du constat à l'élément est une vraie valeur ajoutée.
- L'édition des textes alternatifs, des rôles et des portées d'en-tête est testée et persiste après enregistrement.
- Le module des tableaux refuse d'agir quand la grille est irrégulière, ce qui est le bon réflexe.
- Le code est lisible et bien commenté.

## Défauts critiques

### C1. Le balisage automatique déplace du texte

`marquer_page_avec_titres` ([balisage.py:465](../tagwright/core/balisage.py)) découpe un bloc de texte en plusieurs blocs `BT … ET`. Or `BT` remet la position à zéro : toute ligne placée relativement à la précédente (`Td`, `TD`, `T*`) part au mauvais endroit.

- Essai simple : trois lignes en (72, 698), (72, 678), (72, 658). Après balisage, les deux dernières sont en (0, -22), donc hors de la page.
- Essai sur le PDF d'Edge : 19 caractères sur 263 ne sont plus à leur place.

Le README et les messages de l'application affirment que le rendu n'est jamais modifié. C'est faux aujourd'hui.

### C2. Le balisage automatique altère le texte

Les mots « BT » et « ET » sont cherchés partout, y compris dans les phrases. « Le taux BT et ET monte » devient « Le taux  et », suivi d'opérateurs PDF insérés dans la phrase. Tout document en capitales contenant « ET » est exposé.

### C3. Exécution de commande par nom de fichier

`valider` ([verapdf.py:265](../tagwright/core/verapdf.py)) lance veraPDF avec `shell=True`. Un PDF nommé `x&echo.INJECTE&rem.pdf` a fait exécuter la commande `echo`. Un fichier reçu par courriel, avec un nom piégé, pourrait donc lancer un programme lors de la validation.

Correction : appeler `java` directement avec une liste d'arguments, sans passer par le `.bat`, ou valider une copie temporaire au nom neutre.

### C4. Des images informatives sont déclarées décoratives

`marquer_artefacts` traite `Do` (affichage d'une image) comme un tracé décoratif. Une image non balisée devient un artefact, sans question ni avertissement. L'application lance cette étape automatiquement après le balisage. L'information disparaît alors pour l'utilisateur de lecteur d'écran, et l'audit ne la mentionne pas.

### C5. L'audit rassure à tort

Sur le PDF d'Edge traité par TagWright, l'onglet Audit donne **0 erreur et 0 point à vérifier**. Pourtant :

- veraPDF relève 4 règles en échec, dont le lien non balisé ;
- le tableau et la liste ont été balisés en simples paragraphes et titres (9 « H2 » détectés, pour un seul réel) ;
- l'image est perdue.

L'audit interne couvre environ sept contrôles : balisage, langue, titre, figures, hiérarchie des titres, présence d'en-têtes, présence de liens. Le protocole Matterhorn 1.1 compte 136 conditions d'échec. L'outil doit dire ce qu'il n'a pas vérifié.

### C6. Le rapport peut contenir le verdict d'un autre document

Le dernier rapport veraPDF n'est pas effacé à l'ouverture d'un autre PDF ([main_frame.py:291](../tagwright/ui/main_frame.py)). Un rapport exporté pour B peut afficher « conforme » d'après la validation de A. Il en va de même si le document a été modifié depuis. Constat établi par lecture du code.

## Défauts majeurs

- **M1. Contenu en plusieurs flux.** Quand `/Contents` est un tableau, cas courant, le balisage échoue avec une erreur. Le socle est alors déjà posé : le document reste à moitié traité.
- **M2. Tailles de police mal lues.** La taille réelle dépend aussi de la matrice `Tm`. Un titre de 24 points et un corps de 11 points écrits de cette façon sont tous deux vus à 1 point : aucun titre détecté.
- **M3. Faux artefact.** « Marquer comme décoratif » écrit le rôle `/Artifact` dans l'arbre et y laisse l'élément. Un artefact doit être marqué dans le contenu de la page et retiré de l'arbre. `Artifact` n'est pas non plus un type standard de PDF 1.7.
- **M4. Rôles personnalisés ignorés.** L'audit ne suit pas le RoleMap. Une « Illustration » reliée à `Figure` et sans texte alternatif n'est pas signalée.
- **M5. Pages ignorées en silence.** Une page contenant le moindre `BDC`, par exemple un calque, est considérée comme déjà balisée.
- **M6. Liens, champs et annotations.** Aucun balisage ni contrôle. L'ordre de tabulation (`/Tabs`) n'est pas posé.
- **M7. Texte des cellules et des éléments.** Les chaînes sont lues sans la table de la police : avec les polices incorporées, fréquentes, le texte manque ou est faux. Les paragraphes et titres apparaissent sans contenu dans l'arbre, ce qui rend la correction très difficile, surtout au lecteur d'écran.
- **M8. Langue supposée.** Le socle pose `fr-FR` sans demander, même sur un document anglais. L'erreur « langue absente » disparaît alors, remplacée par une langue fausse.
- **M9. Auteurs fusionnés.** Enregistrer transforme deux auteurs « Awa Diop » et « Jean Martin » en un seul « Awa Diop, Jean Martin ».
- **M10. Ouverture ratée.** Le document courant est fermé avant de savoir si le nouveau est lisible. En cas d'échec, l'écran montre encore l'ancien document, qui n'est plus ouvert.
- **M11. Enregistrement.** « Enregistrer sous » vers le même fichier échoue. Si le fichier est verrouillé lors d'un écrasement, TagWright ferme son accès au PDF avant de savoir si le remplacement réussit. Il n'y a ni sauvegarde de secours, ni annulation, ni avertissement pour un PDF signé ou protégé.
- **M12. Validations fragiles.** Elles sont liées à la position dans l'arbre, sans empreinte du document : si la structure change, une validation peut s'appliquer à un autre élément. Il manque aussi l'auteur, la date et le motif, indispensables à une trace d'audit.

## Accessibilité de l'application

À confirmer avec NVDA :

- `announce` écrit seulement dans la barre d'état ([a11y.py:15](../tagwright/ui/a11y.py)). NVDA ne lit normalement pas ces changements tout seul : la plupart des annonces sont probablement muettes.
- « Ctrl+Maj+S » n'est pas compris par wxPython, qui attend « Shift ». Les menus « Enregistrer sous » et « Écraser » sont tous deux enregistrés avec Ctrl+S.
- Des lettres d'accès sont en double : A, T et B dans Outils ; A dans Affichage.
- La validation et les analyses bloquent la fenêtre. Il n'y a ni progression ni bouton Annuler.
- Les textes affichés sont figés dans le code : pas de traduction possible.

## Qualité et projet open source

- **Tests : 70 réussis, 6 en échec.** Quatre demandent `pypdf`, absent des dépendances. Deux cherchent `FAUX_ARBRE`, supprimé depuis. Les tests ne comparent pas la position du texte avant et après, et aucun ne valide avec le vrai veraPDF : c'est pourquoi C1 est passé inaperçu.
- **Absents :** dépôt Git, licence, `pyproject.toml`, intégration continue, journalisation, guide de contribution, politique de sécurité, installateur, journal des versions.
- **Erreurs masquées :** de nombreux `except Exception: pass` cachent les pannes.
- **README :** 432 lignes qui mêlent guide, historique et promesses. Certaines sont inexactes et la description du projet est dépassée.
- **Installation de veraPDF :** le script télécharge un exécutable sans contrôler sa somme de contrôle ou sa signature.
- **Sauvegarde du projet :** des copies ZIP tiennent lieu d'historique, et `.venv` est dans OneDrive.

## Contexte

- **Normes.** EN 301 549 v4.1.1 est parue en septembre 2026 et s'aligne sur WCAG 2.2 ; la v3.2.1 reste la référence juridique tant que la nouvelle n'est pas citée au Journal officiel de l'UE ([Deque](https://www.deque.com/blog/en-301-549-v4-1-1-is-final-what-changed-what-it-means-and-what-you-should-do/)). PDF/UA-2 existe depuis 2024, et un protocole Matterhorn 2.0 est en préparation ([PDF Association](https://pdfa.org/community/pdf-ua-technical-working-group/)).
- **RAPDF 1.1.** Ce référentiel luxembourgeois d'évaluation des PDF contient 46 critères, sous licence CC-BY ([site officiel](https://accessibilite.public.lu/en/rapdf1.1/index.html)). C'est une excellente base pour un audit professionnel.
- **Balisage automatique.** [OpenDataLoader PDF](https://pypi.org/project/opendataloader-pdf/) et son projet Accessure proposent un balisage automatique libre, annoncé sous Apache 2.0. [pdf-a11y](https://pypi.org/project/pdf-a11y/) s'en sert déjà. Je n'ai pas évalué leur qualité.
- **Nom.** Une recherche web simple n'a trouvé aucun autre logiciel « TagWright ». Ce n'est pas une recherche de marque.

La place à prendre n'est donc pas « un baliseur automatique de plus », mais **un poste de travail d'audit et de correction, entièrement utilisable au lecteur d'écran, où l'expert garde la décision et la preuve**.
