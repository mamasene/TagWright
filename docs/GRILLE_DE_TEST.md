# Grille de test de la version 0.5.0b2

Pour chaque ligne, notez : **oui**, **non**, ou ce que vous avez entendu. Un
« non » avec le nom du document et la phrase entendue suffit pour corriger.

Version de Windows : …  Lecteur d'écran et version : …  Date : …

Les documents cités sont dans le dossier `essais` du projet. Gardez-en une copie.

## 1. Installation

| N° | Ce que vous faites | Résultat attendu | Votre résultat |
| --- | --- | --- | --- |
| 1 | Lancer `TagWright-0.5.0b2-installation.exe` | Windows avertit que l'éditeur est inconnu : c'est normal sans signature | … |
| 2 | Suivre les écrans au clavier | Chaque écran, chaque case et chaque bouton est lu | … |
| 3 | Terminer avec « Ouvrir TagWright » coché | « Ouvrir un PDF, bouton » | … |
| 4 | Menu Démarrer, taper TagWright | Le programme est trouvé | … |
| 5 | Dans l'Explorateur, menu « Ouvrir avec » d'un PDF | TagWright est proposé ; votre lecteur habituel n'a pas changé | … |
| 6 | Relancer l'installation par-dessus | Pas d'erreur ; réglages et documents récents gardés | … |

## 2. Auditer

| N° | Ce que vous faites | Résultat attendu | Votre résultat |
| --- | --- | --- | --- |
| 7 | Ouvrir `3-balise-avec-erreurs.pdf` | 4 problèmes à traiter | … |
| 8 | Ctrl+2, puis flèches dans la liste | Chaque ligne est dite aussitôt, sans attente | … |
| 9 | Ctrl+3, juger trois critères avec un commentaire | Les verdicts restent après fermeture et réouverture | … |
| 10 | Ctrl+6 avec `9-contrastes.pdf` | Le texte peu contrasté est en tête, avec son rapport | … |
| 11 | Fichier, Exporter le rapport d'audit | Le rapport se lit par titres et par tableaux | … |
| 12 | Fichier, Auditer un dossier, sur `essais` | Un rapport par document et un tableau de bord | … |
| 13 | Ouvrir `5-page-numerisee.pdf` | TagWright dit que la page n'a pas de texte | … |

## 3. Corriger

| N° | Ce que vous faites | Résultat attendu | Votre résultat |
| --- | --- | --- | --- |
| 14 | `10-trois-images.pdf` : décrire les trois images à la suite | Le focus passe seul à l'image suivante | … |
| 15 | Ctrl+Z trois fois | Chaque description est retirée et annoncée | … |
| 16 | `1-titres-et-paragraphes.pdf` : Corriger, Créer le balisage | Titres et paragraphes justes | … |
| 17 | `8-listes-tableau-lien.pdf` : listes, tableau, liens, signets | Le parcours guidé (F4) marque chaque étape | … |
| 18 | Enregistrer sous, rouvrir dans Acrobat ou Edge | Même apparence ; NVDA lit titres, listes et tableaux | … |
| 19 | Ctrl+7, valider avec veraPDF | Le verdict est dit, et ses erreurs rejoignent la liste | … |

## 4. Modifier le texte (nouveau)

| N° | Ce que vous faites | Résultat attendu | Votre résultat |
| --- | --- | --- | --- |
| 20 | Ctrl+4, choisir un paragraphe, F2 | « Modifier le texte », l'explication, puis le texte | … |
| 21 | Changer un mot, Entrée | « Texte modifié » ; l'arbre et l'aperçu montrent le nouveau texte | … |
| 22 | Écrire un mot avec « œ » ou une majuscule accentuée | Le mot est écrit ; TagWright dit s'il a changé de police | … |
| 23 | Coller un texte beaucoup trop long | Refus expliqué ; votre saisie n'est pas perdue | … |
| 24 | Ctrl+Z | « Annulé : Modifier un texte » | … |
| 25 | Essayer sur un vrai document Word, puis InDesign | Le résultat est propre, ou le refus est clair | … |

## 5. Gemini (nouveau)

| N° | Ce que vous faites | Résultat attendu | Votre résultat |
| --- | --- | --- | --- |
| 26 | Édition, Assistant Gemini, coller une fausse clé | « Google refuse cette clé » | … |
| 27 | Même chose avec votre clé | « Assistant Gemini prêt » | … |
| 28 | Une image sans description, « Proposer avec Gemini » | L'accord est demandé une fois par document | … |
| 29 | Accepter | La proposition est lue, dans le champ ; rien n'est encore appliqué | … |
| 30 | Un graphique, un logo, une photo, une capture d'écran | Descriptions justes, sans chiffre inventé | … |
| 31 | Couper Internet, puis demander | Un message clair, sans blocage | … |

## 6. Désinstaller

| N° | Ce que vous faites | Résultat attendu | Votre résultat |
| --- | --- | --- | --- |
| 32 | Paramètres, Applications, TagWright, Désinstaller | Le programme disparaît du menu Démarrer | … |
| 33 | Réinstaller, puis Assistant Gemini | La clé a bien été effacée | … |

La grille détaillée pour les lecteurs d'écran est dans
[TESTS_LECTEURS_ECRAN.md](TESTS_LECTEURS_ECRAN.md).
