"""
Cycle de vie d'un document PDF dans TagWright.

Encapsule pikepdf pour : ouvrir, savoir si on a un document, enregistrer
(sous un nouveau nom OU écraser l'original), fermer proprement.

Ne connaît rien de l'interface. Testable seul.
"""

import io
import os
import shutil
import tempfile
from dataclasses import dataclass

import pikepdf

from . import contenu, contraste, edition_texte, garde_fou
from . import metadata as meta_mod
from .structure import lire_arbre
from .validations import Validations

# Mémoire réservée aux états qu'on peut annuler.
BUDGET_HISTORIQUE = 200 * 1024 * 1024


class DocumentError(Exception):
    """Erreur liée à l'ouverture ou la sauvegarde d'un PDF."""


@dataclass
class Etat:
    """Le document à un instant donné, avec les validations de l'auditeur."""
    donnees: bytes
    validations: dict
    libelle: str = ""


class Document:
    """Représente le PDF actuellement ouvert."""

    def __init__(self):
        self._pdf = None
        self._chemin = None
        self._contrastes = None
        self._deja_sauvegardes = set()
        self._reinitialiser_historique()
        self.validations = Validations()

    def _reinitialiser_historique(self):
        self._annulables: list = []
        self._retablissables: list = []
        self._analyse = None
        # Faux après une annulation : les numéros d'objets en mémoire ne sont
        # alors plus ceux du fichier sur le disque.
        self.numeros_du_disque = True
        self._structure_modifiee = False
        # Vrai dès qu'un texte a changé : le fichier du disque ne montre alors
        # plus ce que montre le document ouvert.
        self.aspect_modifie = False

    # --------------------------------------------------------------- état
    @property
    def est_ouvert(self) -> bool:
        return self._pdf is not None

    @property
    def chemin(self):
        return self._chemin

    @property
    def nom_fichier(self):
        return os.path.basename(self._chemin) if self._chemin else None

    @property
    def nombre_pages(self) -> int:
        return len(self._pdf.pages) if self._pdf else 0

    # ------------------------------------------------------------ ouverture
    def ouvrir(self, chemin: str) -> None:
        """Ouvre un PDF. Lève DocumentError en cas de problème."""
        if not os.path.isfile(chemin):
            raise DocumentError(f"Fichier introuvable : {chemin}")
        try:
            with open(chemin, "rb") as f:
                nouveau = _ouvrir_octets(f.read())
        except pikepdf.PasswordError as e:
            raise DocumentError(
                "Ce PDF est protégé par un mot de passe. "
                "L'ouverture des PDF chiffrés arrivera plus tard."
            ) from e
        except Exception as e:
            raise DocumentError(f"Impossible d'ouvrir le PDF : {e}") from e

        # Le nouveau document est lisible : on peut fermer le précédent.
        self.fermer()
        self._pdf = nouveau
        self._chemin = chemin
        self.validations.charger(chemin)

    # --------------------------------------------------------- métadonnées
    def lire_metadonnees(self) -> meta_mod.Metadonnees:
        self._exiger_ouvert()
        return meta_mod.lire_metadonnees(self._pdf)

    def appliquer_metadonnees(self, meta: meta_mod.Metadonnees) -> None:
        """Applique les métadonnées en mémoire (sans sauvegarder le fichier)."""
        self._exiger_ouvert()
        meta_mod.ecrire_metadonnees(self._pdf, meta)

    # --------------------------------------------------- texte des éléments
    def analyse(self) -> tuple:
        """contenu.analyser(), gardé tant que les pages ne changent pas."""
        self._exiger_ouvert()
        if self._analyse is None:
            self._analyse = contenu.analyser(self._pdf)
        return self._analyse

    def contrastes(self) -> contraste.Contrastes:
        """
        contraste.mesurer(), gardé tant qu'aucun texte ne change : c'est la
        seule opération qui touche à l'apparence des pages.
        """
        pages = self.analyse()[0]
        if self._contrastes is None:
            self._contrastes = contraste.mesurer(
                contenu.octets(self._pdf), pages)
        return self._contrastes

    def textes(self) -> dict:
        """{(page, mcid): texte}"""
        return {cle: c.texte for cle, c
                in contenu.contenus_marques(self.analyse()[0]).items()}

    # ------------------------------------------- opérations et annulation
    def capturer(self) -> Etat:
        """L'état actuel, à passer à memoriser() si une modification suit."""
        self._exiger_ouvert()
        return Etat(contenu.octets(self._pdf), self.validations.copie())

    def memoriser(self, etat: Etat, libelle: str) -> None:
        """Rend annulable la modification faite depuis cet état."""
        etat.libelle = libelle
        self._annulables.append(etat)
        self._retablissables = []
        while len(self._annulables) > 1 and \
                sum(len(e.donnees) for e in self._annulables) \
                > BUDGET_HISTORIQUE:
            self._annulables.pop(0)

    def executer(self, libelle: str, operation, pages_intactes=False):
        """
        Exécute operation(pdf) sous contrôle : si elle échoue, ou si elle
        change le texte ou l'apparence d'une page, le document revient à son
        état précédent et l'exception est transmise.

        L'arbre affiché doit être relu ensuite, dans tous les cas.

        pages_intactes : l'opération ne touche qu'à l'arbre. On vérifie alors
        que le contenu des pages n'a pas bougé d'un octet, sans les redessiner.
        """
        avant = self.capturer()
        if pages_intactes:
            return self._executer_sur_arbre(libelle, operation, avant)
        reference = garde_fou.empreintes(avant.donnees)
        valides = self._objets_valides()
        try:
            resultat = operation(self._pdf)
            differences = garde_fou.ecarts(
                reference, garde_fou.empreintes(contenu.octets(self._pdf)))
            if differences:
                raise garde_fou.RenduModifie(differences)
        except Exception:
            self._restaurer(avant)
            raise
        self._analyse = None
        self._structure_modifiee = True
        self._suivre_validations(valides)
        self.memoriser(avant, libelle)
        return resultat

    def _executer_sur_arbre(self, libelle, operation, avant):
        analyse = self._analyse
        reference = [_flux(p) for p in self._pdf.pages]
        valides = self._objets_valides()
        try:
            resultat = operation(self._pdf)
            if [_flux(p) for p in self._pdf.pages] != reference:
                raise DocumentError("Le contenu d'une page a changé.")
        except Exception:
            self._restaurer(avant)
            raise
        self._analyse = analyse
        self._structure_modifiee = True
        self._suivre_validations(valides)
        self.memoriser(avant, libelle)
        return resultat

    def texte_modifiable(self, element) -> str:
        """Le texte d'un élément ; lève TexteNonModifiable si on ne peut pas
        le changer."""
        self._exiger_ouvert()
        return edition_texte.lire(self._pdf, contenu.octets(self._pdf),
                                  element, self.analyse()[0]).texte

    def modifier_texte(self, element, nouveau: str) -> dict:
        """
        Change le texte d'un élément. Seule opération qui modifie ce qu'on
        voit : le reste de la page, et les autres pages, sont contrôlés.
        """
        avant = self.capturer()
        valides = self._objets_valides()
        pages = self.analyse()[0]
        try:
            fait = edition_texte.modifier(
                self._pdf, avant.donnees, element, pages, nouveau)
            edition_texte.controler(
                avant.donnees, contenu.octets(self._pdf), fait)
        except Exception:
            self._restaurer(avant)
            raise
        self._analyse = self._contrastes = None
        self._structure_modifiee = self.aspect_modifie = True
        self._suivre_validations(valides)
        self.memoriser(avant, "Modifier un texte")
        return fait

    def executer_par_page(self, libelle: str, operation):
        """
        Comme executer(), avec operation(pdf, pages exclues) : si des pages
        sont en écart, on recommence une fois en les laissant de côté.
        """
        try:
            return self.executer(libelle, lambda pdf: operation(pdf, set()))
        except garde_fou.RenduModifie as e:
            exclues = e.pages
        return self.executer(libelle, lambda pdf: operation(pdf, exclues))

    @property
    def libelle_annuler(self):
        return self._annulables[-1].libelle if self._annulables else None

    @property
    def libelle_retablir(self):
        return self._retablissables[-1].libelle \
            if self._retablissables else None

    def annuler(self) -> str:
        """Revient avant la dernière modification. Renvoie son libellé."""
        return self._echanger(self._annulables, self._retablissables)

    def retablir(self) -> str:
        return self._echanger(self._retablissables, self._annulables)

    def _echanger(self, source, destination) -> str:
        if not source:
            raise DocumentError("Rien à annuler ou à rétablir.")
        actuel = self.capturer()
        etat = source[-1]
        self._restaurer(etat)
        source.pop()
        actuel.libelle = etat.libelle
        destination.append(actuel)
        return etat.libelle

    def _restaurer(self, etat: Etat) -> None:
        nouveau = _ouvrir_octets(etat.donnees)
        self._pdf.close()
        self._pdf = nouveau
        self._analyse = None
        if self.aspect_modifie:
            self._contrastes = None
        self.numeros_du_disque = False
        self._structure_modifiee = True
        self.validations.remplacer(etat.validations)

    def _objets_valides(self) -> dict:
        """
        {numéro d'objet: place} des éléments validés. Le numéro survit à un
        déplacement dans l'arbre, la place non.
        """
        return {n._objgen: n._chemin for n in self._noeuds()
                if n._objgen and self.validations.est_valide(n)}

    def _suivre_validations(self, valides: dict) -> None:
        self.validations.deplacer({
            valides[n._objgen]: n._chemin for n in self._noeuds()
            if n._objgen in valides})

    def _noeuds(self):
        pile = [lire_arbre(self._pdf)]
        while pile:
            noeud = pile.pop()
            if noeud is not None:
                yield noeud
                pile += noeud.enfants

    # ------------------------------------------------------------ sauvegarde
    def enregistrer_sous(self, chemin_sortie: str) -> list:
        """
        Enregistre vers un fichier, qui devient le fichier courant.

        Comme dans tout éditeur, on travaille ensuite sur ce fichier. C'est
        essentiel pour que la validation veraPDF, qui lit le disque, porte sur
        la version qu'on vient d'enregistrer.

        Renvoie la liste des avertissements non bloquants (souvent vide).
        """
        self._exiger_ouvert()
        return self._enregistrer_vers(chemin_sortie)

    def enregistrer_validations(self) -> None:
        """
        Enregistre uniquement le fichier compagnon de validations.

        Les validations sont repérées par leur place dans l'arbre : si l'arbre
        a changé, elles attendent l'enregistrement du PDF.
        """
        if self._chemin and not self._structure_modifiee:
            self.validations.enregistrer(self._chemin)

    def ecraser_original(self) -> list:
        """Écrase le fichier courant, en gardant l'ancienne version en .bak."""
        self._exiger_ouvert()
        if not self._chemin:
            raise DocumentError("Aucun chemin d'origine connu.")
        return self._enregistrer_vers(self._chemin)

    def _enregistrer_vers(self, destination: str) -> list:
        """
        Enregistrement sûr. Tant que la dernière étape n'a pas réussi, ni le
        fichier de destination ni le document en mémoire ne sont touchés :

          1. écrire dans un fichier temporaire, dans le même dossier ;
          2. le relire et contrôler qu'il est complet ;
          3. copier la version précédente en « .bak » ;
          4. remplacer la destination d'un seul coup.
        """
        destination = os.path.abspath(destination)
        tmp = None
        nouveau = None
        try:
            fd, tmp = tempfile.mkstemp(
                prefix=".tagwright-", suffix=".tmp",
                dir=os.path.dirname(destination))
            os.close(fd)
            self._pdf.save(tmp)
            with open(tmp, "rb") as f:
                nouveau = _ouvrir_octets(f.read())
            if len(nouveau.pages) != len(self._pdf.pages):
                raise DocumentError(
                    "le fichier écrit ne contient pas toutes les pages")
            if os.path.exists(destination):
                self._sauvegarder_version_precedente(destination)
                shutil.copymode(destination, tmp)
            elif os.name != "nt":
                # mkstemp réserve le fichier à son propriétaire.
                masque = os.umask(0)
                os.umask(masque)
                os.chmod(tmp, 0o666 & ~masque)
            os.replace(tmp, destination)
        except Exception as e:
            if nouveau is not None:
                nouveau.close()
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
            raise DocumentError(
                f"Échec de l'enregistrement : {e}\n\nLe fichier sur le disque "
                "n'a pas été modifié et votre travail reste ouvert. Si le PDF "
                "est ouvert dans un autre logiciel, fermez-le, ou enregistrez "
                "sous un autre nom."
            ) from e

        self._pdf.close()
        self._pdf = nouveau
        self._chemin = destination
        self.numeros_du_disque = True
        self._structure_modifiee = False

        avertissements = []
        if est_signe(nouveau):
            avertissements.append(
                "Ce document portait une signature électronique. Elle n'est "
                "plus valable dans cette version : faites-le signer à "
                "nouveau.")
        try:
            self.validations.enregistrer(destination)
        except OSError as e:
            avertissements.append(
                f"Le PDF est enregistré, mais pas vos validations : {e}")
        return avertissements

    def _sauvegarder_version_precedente(self, chemin: str) -> None:
        """
        Copie le fichier en « .bak » avant sa première réécriture depuis son
        ouverture. Les suivantes n'y touchent pas : le .bak garde ainsi
        l'état d'avant la session, et non l'avant-dernier enregistrement.
        """
        if chemin in self._deja_sauvegardes:
            return
        shutil.copy2(chemin, chemin + ".bak")
        self._deja_sauvegardes.add(chemin)

    # ---------------------------------------------------------------- fermer
    def fermer(self) -> None:
        if self._pdf is not None:
            try:
                self._pdf.close()
            except Exception:
                pass
        self._pdf = None
        self._chemin = None
        self._contrastes = None
        self._deja_sauvegardes = set()
        self._reinitialiser_historique()

    # --------------------------------------------------------------- interne
    def _exiger_ouvert(self):
        if self._pdf is None:
            raise DocumentError("Aucun document ouvert.")


def est_signe(pdf) -> bool:
    """Le document porte-t-il une signature électronique ?"""
    formulaire = pdf.Root.get("/AcroForm")
    pile = list(formulaire.get("/Fields", [])) \
        if isinstance(formulaire, pikepdf.Dictionary) else []
    vus = 0
    while pile and vus < 100_000:
        champ = pile.pop()
        vus += 1
        if not isinstance(champ, pikepdf.Dictionary):
            continue
        if champ.get("/FT") == "/Sig" and "/V" in champ:
            return True
        pile += list(champ.get("/Kids", []))
    return False


def _flux(page) -> bytes:
    if "/Contents" not in page.obj:
        return b""
    flux = page.obj.Contents
    if isinstance(flux, pikepdf.Array):
        return b"\n".join(f.read_raw_bytes() for f in flux)
    return flux.read_raw_bytes()


def _ouvrir_octets(donnees: bytes) -> pikepdf.Pdf:
    """
    Ouvre un PDF depuis la mémoire. Le fichier sur le disque n'est ainsi
    jamais verrouillé par TagWright, et le document ouvert n'en dépend plus.
    """
    return pikepdf.open(io.BytesIO(donnees))
