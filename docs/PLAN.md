# Plan d'action de TagWright

Ce plan s'appuie sur [l'audit du 27 décembre 2026](AUDIT.md). Les codes C1 à C6 et M1 à M12 y renvoient. Les étapes sont ordonnées, sans dates : on passe à la suivante quand le critère de sortie est rempli.

## Cap

**TagWright est le poste de travail libre de l'auditeur PDF : il audite, aide à corriger et conserve la preuve, entièrement au clavier et au lecteur d'écran.**

Quatre règles valent pour toutes les versions :

1. Ne jamais modifier l'apparence ou le texte d'un document sans que l'auditeur l'ait demandé, mot pour mot. Chaque opération est vérifiée, puis annulée en cas d'écart.
2. Ne jamais annoncer « aucun problème » sans dire ce qui n'a pas été contrôlé.
3. L'automatisme propose, l'auditeur décide.
4. Les documents restent sur la machine de l'utilisateur. Seule exception, à sa demande et image par image : l'assistant Gemini.

Hors périmètre avant la version 1.0 : éditeur graphique de PDF, service en ligne, conversion depuis Word.

## Étape 0. Mettre le projet en sécurité (version 0.1)

- [x] Créer le dépôt Git avec un `.gitignore` (`.venv`, `__pycache__`, PDF privés).
- [x] Choisir la licence. Recommandation : Apache-2.0, permissive et avec clause de brevets.
- [x] Désactiver le balisage automatique et le marquage d'artefacts dans l'interface, avec une explication (C1, C2, C4).
- [x] Supprimer `shell=True` et tester des noms contenant `&`, `%`, `^`, apostrophe et accents (C3).
- [x] Lier chaque verdict veraPDF à l'empreinte SHA-256 du fichier. L'effacer à l'ouverture d'un autre document et le déclarer périmé après modification (C6).
- [x] Fiabiliser l'ouverture et l'enregistrement : ouvrir avant de fermer, écrire dans un fichier temporaire, le relire, garder une copie `.bak` (M10, M11).
- [x] Conserver la liste des auteurs (M9).
- [x] Demander la langue au lieu de supposer le français (M8). Fait à l'étape 1, avec le nouveau moteur.
- [x] Créer `pyproject.toml`, ajouter les dépendances de test, réparer les 6 tests en échec.
- [ ] Intégration continue sous Windows et Linux : tests, `ruff`, contrôle des types. Configuration écrite ; reste à la voir passer après publication sur GitHub.
- [x] Corriger les affirmations inexactes du README.

**Sortie :** tous les tests passent en intégration continue ; C3 et C6 sont corrigés avec un test chacun ; aucune fonction dangereuse n'est accessible.

## Étape 1. Un moteur qui ne casse rien (version 0.2)

C'est l'étape décisive.

- [x] Remplacer toutes les expressions régulières sur les flux par `pikepdf.parse_content_stream` et `unparse_content_stream`. Les chaînes de texte sont alors distinguées des opérateurs (C2, M1).
- [x] Suivre l'état graphique : matrices `cm` et `Tm`, position de ligne, police, `q`/`Q`. En tirer position et taille réelles (M2).
- [x] Insérer les marqueurs **à l'intérieur** des blocs `BT … ET`, sans les découper (C1).
- [x] Gérer les flux multiples, les Form XObjects et les calques optionnels (M1, M5). Un objet réutilisable est balisé d'un bloc ; s'il contient déjà un marquage, la page est refusée.
- [x] Lire le texte avec les polices (`ToUnicode`), grâce à pdfminer.six déjà présent, et l'afficher dans l'arbre et les tableaux (M7).
- [x] Créer de vrais artefacts : marquage dans la page, retrait de l'arbre, mise à jour du ParentTree (M3).
- [x] Ne plus jamais rendre une image décorative sans décision de l'utilisateur (C4).
- [x] Construire un **garde-fou de non-régression** : après chaque opération, comparer le texte, la position des caractères et l'image de la page (pypdfium2). Tout écart annule l'opération.
- [x] Rendre chaque modification annulable (Ctrl+Z), par instantanés du document.

- [ ] Compléter le corpus de test (voir ci-dessous).

**Corpus de test.** Rassembler des PDF librement redistribuables : Word, LibreOffice, InDesign, LaTeX, navigateurs, scans, formulaires, langues de droite à gauche. Y ajouter le corpus public de veraPDF. Aucun document de client dans le dépôt.

**Sortie :** aucun écart de texte ni de rendu sur tout le corpus ; le balisage peut être réactivé, avec la mention « expérimental ».

**Fait le 27 décembre 2026.** Le moteur a été contrôlé avec `outils/controle_corpus.py` sur 2 710 PDF : aucun écart de texte ni de rendu, 10 documents avec une page refusée et signalée.

Ce chiffre demande une lecture prudente :

- 2 689 de ces PDF viennent du corpus veraPDF : de petits fichiers de test, qui se ressemblent beaucoup ;
- 21 sont proches de documents réels : Edge, Word, reportlab, et trois PDF déjà présents sur la machine ;
- manquent encore LibreOffice, InDesign, LaTeX, les pages numérisées et les gros documents.

**Reste ouvert, pour la suite :** reconnaître listes, tableaux et liens ; ordre de lecture des pages complexes ; sens du texte arabe et hébreu dans l'arbre ; vitesse sur les longs documents ; essai du parcours avec NVDA.

## Étape 2. Un audit digne d'un professionnel (version 0.3)

- [x] Créer un moteur de règles. Chaque règle a un identifiant, un critère, un type (automatique, assisté, humain), une explication, une correction et des tests.
- [x] Donner à chaque règle un des états suivants : conforme, non conforme, à vérifier, non applicable, **non testé** (C5).
- [x] Afficher la couverture : « 38 contrôles automatiques effectués, 12 contrôles humains restants ».
- [x] Suivre le RoleMap avant tout contrôle (M4).
- [x] Relier les constats veraPDF et TagWright dans une seule liste, sans doublons.
- [ ] Ajouter les contrôles manquants, dans cet ordre :
  1. contenu ni balisé ni artefact ;
  2. liens, champs de formulaire, annotations et ordre de tabulation (M6) ;
  3. listes et tableaux mal construits, en-têtes et portées ;
  4. textes alternatifs suspects (nom de fichier, « image ») ;
  5. ordre de lecture et langue des passages — **à faire** : aujourd'hui, critères jugés à la main ;
  6. polices sans correspondance Unicode, document scanné sans texte ;
  7. contrastes du texte, signets, paramètres de sécurité qui bloquent les lecteurs d'écran.
- [x] Intégrer RAPDF 1.1 comme grille d'audit en français, avec correspondances WCAG 2.2, EN 301 549 et Matterhorn. Citer la source, comme l'exige CC-BY.
- [x] Refaire les validations : empreinte du document, identité de l'auditeur, date, commentaire, historique (M12).
- [x] Refondre le rapport : synthèse, taux par critère, preuves, page, priorité, correction conseillée. Formats HTML, CSV et JSON.
- [x] N'autoriser le marqueur PDF/UA que si un verdict veraPDF à jour ne signale plus que ce point, et rappeler les contrôles humains restants.

**Sortie :** sur un jeu de PDF annotés à la main, chaque règle automatique a un taux de faux positifs mesuré et publié ; l'audit ne donne plus jamais « 0 problème » lorsque veraPDF en trouve.

**Fait le 27 décembre 2026, sauf un contrôle.** 37 règles automatiques, comparées à veraPDF sur 296 PDF de test et 29 documents proches du réel ; résultats dans [REGLES.md](REGLES.md).

**Reste ouvert :** mesurer aussi le contraste du texte des images, des champs et des éléments graphiques ; aider à juger l'ordre de lecture et la langue des passages ; annoter à la main de vrais documents, pour mesurer aussi les règles « à vérifier », que veraPDF ne peut pas arbitrer.

## Étape 3. Corriger vite et au clavier (version 0.4)

- [x] Éditer l'arbre : déplacer, fusionner, scinder, supprimer, envelopper, en gardant le ParentTree cohérent.
- [x] Baliser liens et champs de formulaire, avec leur description.
- [x] Transformer une zone détectée en vrai tableau ; gérer `RowSpan`, `ColSpan` et `Headers`.
- [x] Construire les listes, tables des matières et signets à partir des titres.
- [x] Ajouter une vue « ordre de lecture » : texte linéaire, tel qu'un lecteur d'écran le restitue.
- [x] Ajouter un aperçu de la page synchronisé avec l'arbre pour les auditeurs voyants, et une description textuelle équivalente (page, position, taille, couleur).
- [x] Proposer un parcours guidé : ouvrir, diagnostiquer, corriger par lots, vérifier, livrer.
- [ ] Évaluer OpenDataLoader PDF comme moteur de balisage **optionnel**, comparé au moteur interne sur le même corpus. Il est sous licence Apache 2.0 et demande Java. Non fait : il faut d'abord l'installer.
- [ ] Repérer les tableaux d'après leurs traits. La détection par le texte manque ceux dont les colonnes se touchent presque, fréquents dans Word.

**Accessibilité de TagWright lui-même**

- [x] Envoyer de vraies annonces au lecteur d'écran (notification UI Automation, ou client NVDA en option).
- [x] Corriger Ctrl+Shift+S.
- [x] Corriger les lettres d'accès en double.
- [x] Exécuter veraPDF en arrière-plan, avec progression et annulation.
- [ ] Pouvoir annuler aussi l'analyse et les corrections d'un très long document : elles montrent une attente, sans bouton d'arrêt.
- [ ] Tester chaque version avec NVDA, JAWS et Narrateur, sur la [grille écrite](TESTS_LECTEURS_ECRAN.md). Vérifier aussi zoom, contraste élevé et taille de police.

**Sortie :** au moins trois auditeurs, dont des utilisateurs de lecteur d'écran, corrigent un document de 20 pages jusqu'à la validation veraPDF sans aide ni autre logiciel.

## Étape 4. Ligne de commande, lots et distribution (version 0.5)

- [x] Commandes `tagwright audit`, `tagwright fix` et `tagwright report`, avec codes de retour stables.
- [x] Traitement d'un dossier complet et tableau de bord des résultats.
- [x] API Python documentée ; schéma JSON versionné.
- [x] Version portable pour Windows : `outils/compiler.py`.
- [x] Installateur Windows, avec Inno Setup.
- [ ] Le signer : voir [SIGNATURE.md](SIGNATURE.md). Demande un certificat au nom du responsable du projet.
- [ ] Paquet PyPI. Vérifier le nom avant publication.
- [x] Modifier le texte d'un élément (F2), avec contrôle du reste de la page.
- [x] Textes alternatifs proposés par Gemini : facultatifs, avec la clé de l'utilisateur, toujours relus.
- [ ] Installation de veraPDF avec contrôle de la somme de contrôle ou de la signature.
- [ ] Interface traduisible, en français et en anglais.
- [ ] Journal local consultable, sans contenu de document ni télémétrie.

**Sortie :** une personne non développeuse installe TagWright et veraPDF et obtient un premier rapport sans terminal.

## Refonte de l'interface

L'analyse, la nouvelle organisation et l'ordre de réalisation sont dans [INTERFACE.md](INTERFACE.md). À faire avant l'installateur et la traduction : ils porteraient sinon sur des écrans qui vont changer.

- [x] Corriger un problème sur place, puis passer au suivant (vue « À corriger », F3). Reste à l'essayer avec un lecteur d'écran.
- [x] Une vue par moment du travail, accueil et documents récents. La liste de vues a été essayée avec NVDA, puis remplacée par des onglets redessinés, plus confortables.
- [x] Juger les critères un par un (verdicts sous la liste) ; une seule vue pour livrer.
- [x] Nouvel aspect, avec prise en charge du contraste élevé (lu au démarrage). Reste le thème sombre.
- [x] Ranger les menus : « Corriger » et « Vérifier » remplacent « Outils ».
- [x] Un aspect propre à TagWright : le fil de lecture, montré sur la vraie page.
- [ ] Faire essayer par trois auditeurs.

## Ce qui manque encore pour un auditeur professionnel

Par ordre d'utilité, d'après l'état de la version 0.5.0b2.

1. **Rechercher dans le document** (Ctrl+F) : aller à un mot, un rôle ou un problème. Indispensable au-delà de vingt pages.
2. **Suivi de l'audit** : comparer deux versions d'un document, pour montrer ce qui est corrigé, ce qui reste et ce qui est nouveau.
3. **Rapport à remettre au client** : nom du client, périmètre, échantillon, déclaration et taux de conformité, export Word et tableur.
4. **Documents numérisés** : reconnaissance du texte. Aujourd'hui TagWright les signale, sans pouvoir les corriger.
5. **Ouvrir un PDF protégé** quand on en connaît le mot de passe.
6. **Langue des passages et ordre de lecture** : aider à les juger, au lieu de seulement les montrer.
7. **Décrire toutes les images à la suite** avec l'assistant, en validant chacune.
8. **Texte** : rechercher et remplacer, écriture de droite à gauche, texte sur deux pages.
9. **Tableaux repérés par leurs traits**, et formulaires à créer.
10. **Programme signé, mises à jour signalées, interface en anglais.**

## Étape 5. Version 1.0 et vie du projet

- [ ] `CONTRIBUTING`, code de conduite, `SECURITY`, modèles de tickets, journal des versions.
- [ ] Site de documentation accessible : guide de l'auditeur, référence des règles, guide du développeur.
- [ ] Revue de sécurité : PDF malformés ou piégés, limites de mémoire et de temps, dépendances.
- [ ] Déclaration d'accessibilité honnête de TagWright.
- [ ] Bêta publique, puis gel du format JSON et des identifiants de règles.
- [ ] Modèle économique éventuel : formation, support et audits, le logiciel restant libre.

**Sortie :** aucun défaut critique ouvert, corpus sans régression, documentation complète, retours de bêta traités.

## Après la 1.0

- Profil PDF/UA-2, puis protocole Matterhorn 2.0 lorsqu'il sera publié.
- OCR des documents scannés avec OCRmyPDF.
- Textes alternatifs par un modèle local, sans rien envoyer sur Internet.
- Versions macOS et Linux testées avec VoiceOver et Orca.

## Architecture cible

    tagwright/
      pdf/        lecture et écriture : flux, texte, structure, enregistrement
      rules/      moteur de règles et référentiels
      fixes/      corrections annulables et garde-fou de rendu
      engines/    veraPDF, balisage optionnel, OCR
      report/     HTML, CSV, JSON
      cli/        ligne de commande
      ui/         interface wxPython

wxPython reste un bon choix : ses contrôles Windows natifs servent bien NVDA. La migration se fait module par module, sans réécriture générale.

## Risques à surveiller

- **Diversité des PDF.** Réponse : corpus varié et garde-fou qui annule en cas de doute.
- **Fausse assurance de conformité.** Réponse : état « non testé » et distinction machine / humain partout.
- **Projet porté par une seule personne.** Réponse : tests, documentation et petites tâches ouvertes dès l'étape 0.
- **Évolution des normes.** Réponse : référentiels séparés du code et versionnés.

## Par où commencer

1. Dépôt Git et licence.
2. Faille `shell=True` et verdict périmé.
3. Désactivation des fonctions dangereuses.
4. Test de position du texte, qui échoue aujourd'hui : il servira de boussole à l'étape 1.
