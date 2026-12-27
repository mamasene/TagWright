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
import pikepdf

from . import metadata as meta_mod
from .validations import Validations


class DocumentError(Exception):
    """Erreur liée à l'ouverture ou la sauvegarde d'un PDF."""


class Document:
    """Représente le PDF actuellement ouvert."""

    def __init__(self):
        self._pdf = None
        self._chemin = None
        self._deja_sauvegardes = set()
        self.validations = Validations()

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
        """Enregistre uniquement le fichier compagnon de validations."""
        if self._chemin:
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

        try:
            self.validations.enregistrer(destination)
        except OSError as e:
            return [f"Le PDF est enregistré, mais pas vos validations : {e}"]
        return []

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
        self._deja_sauvegardes = set()

    # --------------------------------------------------------------- interne
    def _exiger_ouvert(self):
        if self._pdf is None:
            raise DocumentError("Aucun document ouvert.")


def _ouvrir_octets(donnees: bytes) -> pikepdf.Pdf:
    """
    Ouvre un PDF depuis la mémoire. Le fichier sur le disque n'est ainsi
    jamais verrouillé par TagWright, et le document ouvert n'en dépend plus.
    """
    return pikepdf.open(io.BytesIO(donnees))
