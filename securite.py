"""Protection des secrets : mot de passe des Paramètres et chiffrement Windows (DPAPI)."""
import base64
import ctypes
import hashlib
import hmac
import os
import sys

PREFIXE = "dpapi:"


def _dpapi(donnees, chiffrer):
    from ctypes import wintypes

    class Bloc(ctypes.Structure):
        _fields_ = [("taille", wintypes.DWORD), ("donnees", ctypes.POINTER(ctypes.c_char))]

    tampon = ctypes.create_string_buffer(donnees, len(donnees))
    entree = Bloc(len(donnees), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)))
    sortie = Bloc()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    fonction = crypt.CryptProtectData if chiffrer else crypt.CryptUnprotectData
    if not fonction(ctypes.byref(entree), None, None, None, None, 0, ctypes.byref(sortie)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(sortie.donnees, sortie.taille)
    finally:
        liberer = ctypes.WinDLL("kernel32").LocalFree
        liberer.argtypes = [ctypes.c_void_p]
        liberer(sortie.donnees)


def chiffrer(texte):
    """Sous Windows, seul le même compte Windows pourra relire la valeur."""
    if not texte or sys.platform != "win32":
        return texte
    return PREFIXE + base64.b64encode(_dpapi(texte.encode(), True)).decode()


def dechiffrer(valeur):
    if not valeur.startswith(PREFIXE):
        return valeur
    try:
        return _dpapi(base64.b64decode(valeur[len(PREFIXE):]), False).decode()
    except (OSError, ValueError, AttributeError):
        return ""  # autre compte Windows : il faut ressaisir le mot de passe


def hacher(mot_de_passe):
    sel = os.urandom(16)
    return sel.hex() + ":" + hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, 200_000).hex()


def verifier(mot_de_passe, empreinte):
    sel, attendu = empreinte.split(":")
    calcule = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), bytes.fromhex(sel), 200_000).hex()
    return hmac.compare_digest(calcule, attendu)
