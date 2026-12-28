"""Accorder un texte avec ses nombres."""

import re

_MARQUES = re.compile(r"\d+|\((s|S)\)")


def accorder(texte: str) -> str:
    """
    « 1 image(s) » -> « 1 image », « 3 image(s) » -> « 3 images ». Un lecteur
    d'écran dirait sinon les parenthèses. Chaque mot suit le nombre placé avant
    lui ; sans nombre, il reste tel quel.
    """
    nombre = None

    def remplacer(m):
        nonlocal nombre
        if m[1] is None:
            nombre = int(m[0])
            return m[0]
        if nombre is None:
            return m[0]
        return m[1] if nombre > 1 else ""
    return _MARQUES.sub(remplacer, texte)
