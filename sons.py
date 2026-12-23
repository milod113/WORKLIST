"""Sons de notification : quelques sons intégrés (créés au besoin) ou un fichier WAV choisi."""
import math
import os
import struct
import wave

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication

import worklist_patients as base

PERSONNEL = "Fichier WAV"
# (fréquence en Hz, durée en secondes) ; 0 Hz = silence
NOTES = {
    "Carillon": [(988, .18), (1319, .35)],
    "Double bip": [(880, .12), (0, .08), (880, .12)],
    "Alarme": [(1400, .18), (900, .18), (1400, .18), (900, .18)],
    "Doux": [(523, .2), (659, .2), (784, .35)],
}
CHOIX = list(NOTES) + [PERSONNEL]
_lecteur = None


def _integre(nom):
    dossier = os.path.join(base.DOSSIER, "sons")
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, nom.lower().replace(" ", "_") + ".wav")
    if not os.path.exists(chemin):
        taux, trames = 44100, bytearray()
        for frequence, duree in NOTES[nom]:
            total = int(taux * duree)
            for i in range(total):
                fondu = min(1, i / 400, (total - i) / 400)  # évite les claquements
                trames += struct.pack("<h", int(26000 * fondu * math.sin(2 * math.pi * frequence * i / taux)))
        with wave.open(chemin, "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(taux)
            f.writeframes(bytes(trames))
    return chemin


def chemin_du_son(choix, fichier):
    if choix == PERSONNEL:
        if not os.path.isfile(fichier):
            raise ValueError("fichier WAV introuvable : " + (fichier or "(vide)"))
        return fichier
    return _integre(choix if choix in NOTES else "Carillon")


def jouer(choix, fichier="", volume=80, repetitions=1):
    """Joue le son. En cas de problème, bip du système et retour du message d'erreur."""
    global _lecteur
    try:
        from PySide6.QtMultimedia import QSoundEffect
        source = chemin_du_son(choix, fichier)
        if _lecteur is not None:
            _lecteur.stop()
        _lecteur = QSoundEffect()
        _lecteur.setSource(QUrl.fromLocalFile(source))
        _lecteur.setVolume(volume / 100)
        _lecteur.setLoopCount(repetitions)
        _lecteur.play()
    except Exception as erreur:
        QApplication.beep()
        return str(erreur)
    return None
