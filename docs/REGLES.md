# Règles automatiques de l'audit

Les références Matterhorn renvoient au Protocole Matterhorn 1.1, et les tests
veraPDF au profil PDF/UA-1.

Quand un défaut n'est pas certain, la règle le dit « à vérifier » : à l'auditeur
de trancher. Un contrôle impossible est « non testé », jamais « conforme ».

## Liste

37 règles.

| Règle | Ce qui est contrôlé | Références | Tests veraPDF équivalents | Priorité |
| --- | --- | --- | --- | --- |
| DOC-01 | Le document est balisé | WCAG 1.3.1 ; PDF/UA | 7.1-11, 6.2-1 | bloquant |
| DOC-02 | La langue du document est déclarée | WCAG 3.1.1 ; PDF/UA Matterhorn 11-001, 11-006 | 7.2-2, 7.2-21, 7.2-22, 7.2-23, 7.2-24, 7.2-25, 7.2-30, 7.2-31, 7.2-32, 7.2-33, 7.2-34 | majeur |
| DOC-03 | Les codes de langue sont valides | WCAG 3.1.1, 3.1.2 ; PDF/UA | 7.2-29 | majeur |
| DOC-04 | Le document a un titre | WCAG 2.4.2 ; PDF/UA Matterhorn 06-001, 06-003 | 7.1-8, 7.1-9 | majeur |
| DOC-05 | Le titre s'affiche à la place du nom de fichier | WCAG 2.4.2 ; PDF/UA Matterhorn 07-001, 07-002 | 7.1-10 | mineur |
| DOC-06 | Le balisage n'est pas déclaré douteux | PDF/UA Matterhorn 08-003 | 7.1-4 | mineur |
| DOC-07 | La protection n'empêche pas les technologies d'assistance | PDF/UA Matterhorn 26-001, 26-002 | 7.16-1 | bloquant |
| DOC-08 | Le document n'est pas un formulaire XFA dynamique | PDF/UA Matterhorn 25-001 | 7.15-1 | bloquant |
| DOC-09 | Un long document a des signets | WCAG 2.4.5 | aucun | mineur |
| CON-01 | Tout contenu est balisé ou déclaré décoratif | WCAG 1.3.1 ; PDF/UA Matterhorn 01-005 | 7.1-3 | bloquant |
| CON-02 | Aucune page n'est une simple image de texte | WCAG 1.1.1, 1.4.5 | aucun | bloquant |
| CTR-01 | Le texte est assez contrasté | WCAG 1.4.3 | aucun | majeur |
| CON-03 | Le texte affiché correspond à de vrais caractères | WCAG 1.3.1 ; PDF/UA Matterhorn 10-001 | 7.21.7-1, 7.21.7-2 | bloquant |
| STR-01 | Les types d'éléments sont standard ou reliés à un standard | WCAG 1.3.1 ; PDF/UA Matterhorn 02-001, 02-003 | 7.1-5, 7.1-6 | majeur |
| STR-02 | Les types standard ne sont pas détournés | PDF/UA Matterhorn 02-004 | 7.1-7 | majeur |
| IMG-01 | Chaque image a un texte alternatif | WCAG 1.1.1 ; PDF/UA Matterhorn 13-004 | 7.3-1 | bloquant |
| IMG-02 | Les textes alternatifs décrivent vraiment l'image | WCAG 1.1.1 ; PDF/UA Matterhorn 13-004 | aucun | majeur |
| IMG-03 | Chaque formule a une alternative | WCAG 1.1.1 ; PDF/UA Matterhorn 17-002 | 7.7-1 | majeur |
| TIT-01 | Les niveaux de titre se suivent | WCAG 1.3.1 ; PDF/UA Matterhorn 14-002, 14-003 | 7.4.2-1 | majeur |
| TIT-02 | Le document contient des titres | WCAG 1.3.1, 2.4.6 | aucun | majeur |
| TIT-03 | Aucun titre n'est vide | WCAG 2.4.6 | aucun | majeur |
| TIT-04 | Un seul système de titres est utilisé | PDF/UA Matterhorn 14-006, 14-007 | 7.4.4-1, 7.4.4-2, 7.4.4-3 | majeur |
| LIS-01 | Les listes sont bien construites | WCAG 1.3.1 ; PDF/UA Matterhorn 09-005 | 7.2-17, 7.2-18, 7.2-19, 7.2-20, 7.2-40 | majeur |
| LIS-02 | Les tables des matières sont bien construites | WCAG 1.3.1 ; PDF/UA Matterhorn 09-006 | 7.2-26, 7.2-27, 7.2-28 | mineur |
| TAB-01 | Chaque tableau a des en-têtes | WCAG 1.3.1 ; PDF/UA Matterhorn 15-001, 15-002 | aucun | bloquant |
| TAB-02 | Les tableaux sont bien construits | WCAG 1.3.1 ; PDF/UA Matterhorn 09-004 | 7.2-3, 7.2-4, 7.2-5, 7.2-6, 7.2-7, 7.2-8, 7.2-9, 7.2-10, 7.2-11, 7.2-12, 7.2-13, 7.2-14, 7.2-15, 7.2-16, 7.2-36, 7.2-37, 7.2-38, 7.2-39 | majeur |
| TAB-03 | Chaque en-tête indique ce qu'il gouverne | WCAG 1.3.1 ; PDF/UA Matterhorn 15-003 | 7.5-1, 7.5-2 | majeur |
| TAB-04 | Les en-têtes de tableau sont cohérents | WCAG 1.3.1 ; PDF/UA Matterhorn 15-005 | aucun | majeur |
| TAB-05 | Les lignes d'un tableau ont le même nombre de colonnes | WCAG 1.3.1 ; PDF/UA | 7.2-42, 7.2-43 | majeur |
| NOT-01 | Chaque note a un identifiant unique | PDF/UA Matterhorn 19-003, 19-004 | 7.9-1, 7.9-2 | mineur |
| LIE-01 | Chaque lien est balisé comme lien | WCAG 1.3.1, 4.1.2 ; PDF/UA Matterhorn 28-011 | 7.18.5-1 | bloquant |
| LIE-02 | Chaque lien a une description | WCAG 2.4.4 ; PDF/UA Matterhorn 28-012 | 7.18.5-2, 7.18.1-2 | majeur |
| LIE-03 | Les intitulés de lien sont explicites | WCAG 2.4.4 | aucun | majeur |
| FOR-01 | Chaque champ de formulaire a une étiquette | WCAG 1.3.1, 4.1.2 ; PDF/UA Matterhorn 28-005 | 7.18.1-3 | bloquant |
| FOR-02 | Chaque champ est balisé comme champ | WCAG 4.1.2 ; PDF/UA Matterhorn 28-010 | 7.18.4-1 | bloquant |
| ANN-01 | Les autres annotations sont balisées et décrites | WCAG 1.1.1 ; PDF/UA Matterhorn 28-002, 28-004 | 7.18.1-1, 7.18.1-2 | majeur |
| ANN-02 | La tabulation suit la structure | WCAG 2.4.3 ; PDF/UA Matterhorn 28-008, 28-009 | 7.18.3-1 | majeur |

## Fiabilité mesurée

Mesure du 27 décembre 2026, avec veraPDF 1.30.2 comme arbitre et
`outils/mesurer_regles.py`.

**296 petits PDF de test** du corpus veraPDF (PDF/UA-1), qui ont chacun un défaut
précis ou aucun :

- 24 règles sur les 28 qui ont un équivalent veraPDF ne donnent aucune alerte en
  trop ;
- DOC-02 donne 18 alertes en trop. Elles sont voulues : la langue y est déclarée
  sur chaque élément mais pas sur le document, ce que WCAG 3.1.1 demande ;
- IMG-01 et IMG-03 en donnent une chacune : le texte de remplacement existe, mais
  il est vide ;
- TAB-03 en donne une : des en-têtes sans portée, dans un tableau dont veraPDF ne
  signale que l'irrégularité ;
- DOC-03 oublie 4 fichiers et CON-03 un fichier. L'audit les signale après une
  validation veraPDF ;
- les autres « oublis » affichés pour LIE-02 et ANN-01 viennent d'un test veraPDF
  partagé par les deux règles : l'une des deux signale le défaut ;
- CON-01 et CON-03 sont « non testées » sur 2 fichiers, que TagWright ne sait
  pas lire.

**29 documents proches du réel** (Edge, Word, reportlab, essais ciblés) : une
seule alerte en trop, un document sans aucun texte dont la langue n'est pas
déclarée.

## Limites

- Chaque défaut n'apparaît souvent que dans un ou deux fichiers de test : ces
  chiffres montrent que les règles fonctionnent, pas leur taux d'erreur sur des
  documents variés.
- Les réglages ont été affinés sur ces mêmes fichiers.
- Les règles sans équivalent veraPDF (descriptions douteuses, liens vagues, pages
  numérisées…) n'ont pas d'arbitre : elles restent à mesurer sur des documents
  annotés à la main.

## Comment les contrastes sont mesurés

TagWright dessine chaque page deux fois, avec et sans son texte. Les points qui
changent donnent la couleur du texte ; l'image sans texte donne le fond, juste
derrière. Images, dégradés et transparence sont donc pris en compte. Un texte
proche du seuil est mesuré de nouveau, agrandi.

- Minimum : 4,5 pour 1 ; 3 pour 1 à partir de 18 points, ou de 14 en gras.
- Erreur certaine : fond uni, texte ni décoratif ni placé dans une Figure.
- À vérifier : fond varié (la zone la moins contrastée compte), texte décoratif
  ou dans une Figure.
- Non mesuré : texte des images, champs de formulaire, éléments graphiques
  (WCAG 1.4.11). Une page que TagWright ne sait pas lire rend la règle « non
  testée ».

Essai sur les 2 689 PDF du corpus veraPDF : aucune panne, 24 documents en
erreur, 4 à vérifier. veraPDF ne contrôle pas les contrastes : il n'y a donc pas
de verdict extérieur auquel comparer. La justesse est vérifiée par des tests sur
des couleurs connues, dont les deux gris qui encadrent le seuil.
