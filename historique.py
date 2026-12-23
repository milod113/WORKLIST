"""Historique des actions (SQLite local, à côté de l'application)."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime

import worklist_patients as base

FICHIER = os.path.join(base.DOSSIER, "historique.db")


def _ouvrir():
    c = sqlite3.connect(FICHIER, timeout=5)
    c.execute("CREATE TABLE IF NOT EXISTS actions (quand TEXT, id TEXT, patient TEXT, examen TEXT,"
              " salle TEXT, action TEXT)")
    return c


def noter(p, action):
    with closing(_ouvrir()) as c, c:
        c.execute("INSERT INTO actions VALUES (?,?,?,?,?,?)",
                  (datetime.now().isoformat(" ", "seconds"), p["id"], f"{p['nom']} {p['prenom']}",
                   p["examen"], p.get("salle", ""), action))


def du_jour(jour):
    with closing(_ouvrir()) as c:
        return c.execute("SELECT substr(quand, 12), id, patient, examen, salle, action FROM actions"
                         " WHERE quand LIKE ? ORDER BY quand DESC", (jour + "%",)).fetchall()


def statistiques():
    """Examens faits par jour et par type : seule la dernière action de chaque examen compte."""
    with closing(_ouvrir()) as c:
        return c.execute(
            "SELECT substr(quand, 1, 10) AS jour, examen, COUNT(*) FROM actions WHERE rowid IN"
            " (SELECT MAX(rowid) FROM actions GROUP BY substr(quand, 1, 10), id, examen)"
            " AND action = 'Fait' GROUP BY jour, examen ORDER BY jour DESC, examen").fetchall()
