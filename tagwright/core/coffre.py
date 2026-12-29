"""
Garder une clé secrète sans l'écrire en clair.

Sous Windows, elle va dans le Gestionnaire d'identification, chiffrée pour le
compte de l'utilisateur. Ailleurs, TagWright ne garde rien : la clé se lit dans
une variable d'environnement. Elle n'est jamais mise dans reglages.json, ni dans
un message d'erreur.
"""

import ctypes
import os
import sys
from ctypes import wintypes

_GENERIQUE, _SUR_CET_ORDINATEUR, _INTROUVABLE = 1, 2, 1168


class CoffreError(Exception):
    """La clé n'a pas pu être enregistrée."""


class _Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
        ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR)]


def disponible() -> bool:
    return sys.platform == "win32"


def _api():
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.CredReadW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.POINTER(_Credential))]
    api.CredWriteW.argtypes = [ctypes.POINTER(_Credential), wintypes.DWORD]
    api.CredDeleteW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    api.CredFree.argtypes = [ctypes.c_void_p]
    return api


def lire(nom: str, variable: str = "") -> str:
    """La clé enregistrée, sinon celle de la variable d'environnement."""
    if disponible():
        api, trouve = _api(), ctypes.POINTER(_Credential)()
        if api.CredReadW(nom, _GENERIQUE, 0, ctypes.byref(trouve)):
            try:
                c = trouve.contents
                return ctypes.string_at(
                    c.CredentialBlob, c.CredentialBlobSize
                ).decode("utf-16-le")
            finally:
                api.CredFree(trouve)
    return os.environ.get(variable, "").strip() if variable else ""


def ecrire(nom: str, secret: str) -> None:
    if sys.platform != "win32":
        raise CoffreError("TagWright ne sait garder une clé que sous Windows.")
    octets = secret.encode("utf-16-le")
    tampon = ctypes.create_string_buffer(octets, len(octets))
    c = _Credential(
        Type=_GENERIQUE, TargetName=nom, UserName="TagWright",
        CredentialBlobSize=len(octets),
        CredentialBlob=ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)),
        Persist=_SUR_CET_ORDINATEUR)
    if not _api().CredWriteW(ctypes.byref(c), 0):
        raise CoffreError(
            "Windows a refusé d'enregistrer la clé (erreur "
            f"{ctypes.get_last_error()}).")


def effacer(nom: str) -> None:
    if sys.platform == "win32" and not _api().CredDeleteW(nom, _GENERIQUE, 0):
        erreur = ctypes.get_last_error()
        if erreur != _INTROUVABLE:
            raise CoffreError(
                f"Windows a refusé d'effacer la clé (erreur {erreur}).")
