"""
Cycle de vie d'un document PDF dans TagWright.

Encapsule pikepdf pour : ouvrir, savoir si on a un document, enregistrer
(sous un nouveau nom OU écraser l'original), fermer proprement.

Ne connaît rien de l'interface. Testable seul.
"""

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
            # On ferme un éventuel document déjà ouvert avant d'en ouvrir un autre.
            self.fermer()
            self._pdf = pikepdf.open(chemin)
            self._chemin = chemin
            # Charger les validations de l'auditeur depuis le fichier compagnon.
            self.validations.charger(chemin)
        except pikepdf.PasswordError:
            raise DocumentError(
                "Ce PDF est protégé par un mot de passe. "
                "L'ouverture des PDF chiffrés arrivera plus tard."
            )
        except Exception as e:
            raise DocumentError(f"Impossible d'ouvrir le PDF : {e}")

    # --------------------------------------------------------- métadonnées
    def lire_metadonnees(self) -> meta_mod.Metadonnees:
        self._exiger_ouvert()
        return meta_mod.lire_metadonnees(self._pdf)

    def appliquer_metadonnees(self, meta: meta_mod.Metadonnees) -> None:
        """Applique les métadonnées en mémoire (sans sauvegarder le fichier)."""
        self._exiger_ouvert()
        meta_mod.ecrire_metadonnees(self._pdf, meta)

    # ------------------------------------------------------------ sauvegarde
    def enregistrer_sous(self, chemin_sortie: str) -> None:
        """
        Enregistre vers un NOUVEAU fichier, qui devient le fichier courant.

        Comme dans tout éditeur, après « Enregistrer sous » on travaille
        désormais sur le nouveau fichier : le chemin courant est mis à jour,
        et le PDF est rouvert depuis ce nouveau fichier. C'est essentiel pour
        que la validation veraPDF (qui lit le fichier sur disque via le chemin
        courant) porte bien sur la version qu'on vient d'enregistrer.
        L'original, lui, reste intact sur le disque.
        """
        self._exiger_ouvert()
        try:
            self._pdf.save(chemin_sortie)
            self.validations.enregistrer(chemin_sortie)
            # Adopter le nouveau fichier comme fichier courant.
            self._pdf.close()
            self._chemin = chemin_sortie
            self._pdf = pikepdf.open(chemin_sortie)
        except Exception as e:
            raise DocumentError(f"Échec de l'enregistrement : {e}")

    def enregistrer_validations(self) -> None:
        """Enregistre uniquement le fichier compagnon de validations."""
        if self._chemin:
            self.validations.enregistrer(self._chemin)

    def ecraser_original(self) -> None:
        """
        Écrase le fichier d'origine.

        pikepdf interdit d'écrire sur le fichier en cours de lecture. On passe
        donc par un fichier temporaire, puis on le déplace par-dessus l'original.
        """
        self._exiger_ouvert()
        if not self._chemin:
            raise DocumentError("Aucun chemin d'origine connu.")
        dossier = os.path.dirname(os.path.abspath(self._chemin))
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=dossier)
        os.close(fd)
        try:
            self._pdf.save(tmp)
            # On ferme le handle pikepdf avant de remplacer le fichier source.
            self._pdf.close()
            shutil.move(tmp, self._chemin)
            # On rouvre le fichier fraîchement écrit pour continuer à travailler.
            self._pdf = pikepdf.open(self._chemin)
            # Enregistrer les validations à côté.
            self.validations.enregistrer(self._chemin)
        except Exception as e:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise DocumentError(f"Échec de l'écrasement : {e}")

    # ---------------------------------------------------------------- fermer
    def fermer(self) -> None:
        if self._pdf is not None:
            try:
                self._pdf.close()
            except Exception:
                pass
        self._pdf = None
        self._chemin = None

    # --------------------------------------------------------------- interne
    def _exiger_ouvert(self):
        if self._pdf is None:
            raise DocumentError("Aucun document ouvert.")
