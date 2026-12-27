"""
Réglages persistants de TagWright.

Stocke les préférences durables de l'utilisateur (par exemple l'emplacement
de veraPDF) dans un petit fichier JSON, dans le dossier de configuration de
l'utilisateur. Cela évite d'avoir à manipuler les variables d'environnement
du système, peu commode au clavier avec un lecteur d'écran.
"""

import os
import json


def _dossier_config() -> str:
    """Renvoie le dossier de configuration de TagWright, le crée si besoin."""
    base = os.environ.get("APPDATA")  # Windows
    if not base:
        base = os.path.expanduser("~/.config")  # Linux / Mac
    dossier = os.path.join(base, "TagWright")
    try:
        os.makedirs(dossier, exist_ok=True)
    except Exception:
        pass
    return dossier


def _fichier_config() -> str:
    return os.path.join(_dossier_config(), "reglages.json")


def charger() -> dict:
    """Charge tous les réglages. Renvoie un dict (vide si rien)."""
    chemin = _fichier_config()
    if not os.path.isfile(chemin):
        return {}
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def enregistrer(reglages: dict) -> None:
    """Écrit tous les réglages."""
    try:
        with open(_fichier_config(), "w", encoding="utf-8") as f:
            json.dump(reglages, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def lire(cle: str, defaut=None):
    return charger().get(cle, defaut)


def ecrire(cle: str, valeur) -> None:
    r = charger()
    r[cle] = valeur
    enregistrer(r)
