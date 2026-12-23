"""Interface Qt de la liste de travail. La lecture des sources est dans worklist_patients.py."""
import csv
import json
import sys
import threading
import time
from datetime import date, datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressBar, QScrollArea,
                               QStackedWidget, QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

import dicom_worklist
import historique
import securite
import sons
import worklist_patients as base
from parametres import Parametres
from theme import (ACCENT, AMBRE, DOUX, LIGNE, ROUGE, STYLE, TEXTE, VERT, Interrupteur, bouton, bouton_icone, icone,
                   libelle, menu, rubrique, trait)

ATTENTE = "#b4c1cc"
FILTRES = (("attente", "En attente"), ("urgent", "Urgences"), ("fait", "Examens faits"), ("tous", "Tous"))


class Lignes(QStyledItemDelegate):
    """Lignes de la liste : nom et âge, urgence signalée à gauche, statut en couleur."""

    def paint(self, p, option, index):
        r = option.rect
        p.save()
        p.fillRect(r, QColor("#1a3640" if option.state & QStyle.State_Selected else "#161f27"))
        p.fillRect(r.left(), r.bottom(), r.width(), 1, QColor(LIGNE))
        contenu = index.data(Qt.DisplayRole) or ""
        couleur = index.data(Qt.ForegroundRole)
        couleur = couleur.color() if couleur else QColor(TEXTE)
        police = QFont(option.font)
        zone = r.adjusted(12, 0, -8, 0)
        if index.column() == 0:
            urgent, detail = index.data(Qt.UserRole)
            if urgent:
                p.fillRect(r.left(), r.top(), 4, r.height() - 1, QColor(ROUGE))
            zone = r.adjusted(16, 0, -8, 0)
            haut = r.center().y() - 20
            police.setPixelSize(15)
            police.setWeight(QFont.DemiBold)
            p.setFont(police)
            p.setPen(couleur)
            p.drawText(zone.left(), haut, zone.width(), 22, Qt.AlignVCenter,
                       p.fontMetrics().elidedText(contenu, Qt.ElideRight, zone.width()))
            police.setPixelSize(13)
            police.setWeight(QFont.Normal)
            p.setFont(police)
            p.setPen(QColor(DOUX))
            p.drawText(zone.left(), haut + 21, zone.width(), 19, Qt.AlignVCenter,
                       p.fontMetrics().elidedText(detail, Qt.ElideRight, zone.width()))
        else:
            if index.column() == 4:
                police.setWeight(QFont.DemiBold)
            p.setFont(police)
            p.setPen(couleur)
            p.drawText(zone, Qt.AlignVCenter, p.fontMetrics().elidedText(contenu, Qt.ElideRight, zone.width()))
        p.restore()

    def sizeHint(self, option, index):
        taille = super().sizeHint(option, index)
        if index.column() == 4:
            taille.setWidth(max(taille.width() + 12, 130))
        return taille


def pluriel(n, mot):
    return f"{n} {mot}" + ("s" if n > 1 else "")


def section():
    cadre = QFrame()
    cadre.setObjectName("section")
    return cadre


class Fenetre(QWidget):
    lu = Signal(int, object, object)  # génération, patients, erreur

    def __init__(self):
        super().__init__()
        self.setObjectName("racine")
        self.resize(1280, 760)
        self.config_app = base.charger_config()
        self.patients, self.connus, self.generation = {}, None, 0
        self.dernier_succes, self.heure_succes, self.perdue = time.monotonic(), None, False
        self.faits, self.en_cours = self.charger_etat()
        self.filtre = "attente"
        self.dicom = dicom_worklist.Serveur()
        self.construire()
        self.lu.connect(self.recevoir)
        self.dicom.demarrer(self.config_app)
        self.minuterie = QTimer(self, singleShot=True, timeout=self.surveiller)
        horloge = QTimer(self, timeout=self.battre)
        horloge.start(1000)
        self.battre()
        self.appliquer()
        self.afficher()
        self.surveiller()
        self.chiffrer_secrets()

    def charger_etat(self):
        try:
            with open(base.ETAT, encoding="utf-8") as f:
                etat = json.load(f)
            if etat["jour"] == date.today().isoformat():
                return set(etat["faits"]), set(etat.get("en_cours", []))
        except (OSError, ValueError, KeyError):
            pass
        return set(), set()

    def sauver_etat(self):
        with open(base.ETAT, "w", encoding="utf-8") as f:
            json.dump({"jour": date.today().isoformat(), "faits": sorted(self.faits),
                       "en_cours": sorted(self.en_cours)}, f)

    def ecrire_config(self, config):
        copie = dict(config)
        for cle in ("jeton", "bd_mot_de_passe"):
            copie[cle] = securite.chiffrer(copie[cle])
        with open(base.CONFIG, "w", encoding="utf-8") as f:
            json.dump(copie, f, ensure_ascii=False, indent=2)

    def chiffrer_secrets(self):
        """Chiffre les mots de passe encore écrits en clair dans config.json."""
        try:
            with open(base.CONFIG, encoding="utf-8") as f:
                brut = json.load(f)
            if any(brut.get(c) and not brut[c].startswith(securite.PREFIXE) for c in ("jeton", "bd_mot_de_passe")):
                self.ecrire_config(self.config_app)
        except Exception as erreur:  # ne doit pas empêcher de démarrer
            print("Chiffrement impossible :", erreur)

    def noter(self, p, action):
        try:
            historique.noter(p, action)
        except Exception as erreur:  # l'historique ne doit pas bloquer l'examen
            QMessageBox.warning(self, "Historique non enregistré", str(erreur))

    def salle_ok(self, p):
        salle = self.config_app["salle"].strip().lower()
        return not salle or p.get("salle", "").lower() == salle

    def visibles(self):
        return {k: p for k, p in self.patients.items() if self.salle_ok(p)}

    def homonymes(self, p):
        """Autres patients non terminés (toutes salles) portant le même nom et prénom."""
        def nom(x):
            return " ".join(f"{x['nom']} {x['prenom']}".split()).casefold()
        return sorted({x["id"] for k, x in self.patients.items()
                       if k not in self.faits and x["id"] != p["id"] and nom(x) == nom(p)})

    def construire(self):
        tout = QVBoxLayout(self)
        tout.setContentsMargins(0, 0, 0, 0)
        tout.setSpacing(0)
        entete = self.entete = QFrame()
        entete.setObjectName("entete")
        haut = QHBoxLayout(entete)
        haut.setContentsMargins(20, 12, 20, 12)
        haut.setSpacing(16)
        self.titre = libelle("Liste de travail", "produit", False)
        self.service = libelle("", "doux", False)
        self.etat = libelle("", "", False)
        self.horloge = libelle("", "etiquette", False)
        self.bouton_mode = bouton("Mode compact   F8", self.basculer_mode)
        haut.addWidget(self.titre)
        haut.addWidget(self.service)
        haut.addStretch()
        self.etat_dicom = libelle("", "", False)
        haut.addWidget(self.etat_dicom)
        haut.addWidget(self.etat)
        haut.addWidget(self.horloge)
        haut.addWidget(self.bouton_mode)
        tout.addWidget(entete)
        corps = self.corps = QHBoxLayout()
        corps.setSpacing(0)
        tout.addLayout(corps, 1)

        self.menu = QFrame()
        self.menu.setObjectName("menu")
        self.menu.setFixedWidth(240)
        m = QVBoxLayout(self.menu)
        m.setContentsMargins(0, 0, 0, 14)
        m.setSpacing(2)
        self.navigation = menu(239)
        for cle, titre in FILTRES:
            rubrique(self.navigation, cle, titre, "", 0, DOUX)
        self.navigation.setCurrentRow(0)
        self.navigation.currentRowChanged.connect(lambda i: self.choisir_filtre(FILTRES[i][0]))
        m.addWidget(self.navigation, 1)
        for nom, titre, action in (("historique", "Historique", lambda: self.dialogue_historique().exec()),
                                   ("exporter", "Exporter la liste", self.exporter),
                                   ("reglages", "Configuration", self.parametres)):
            ligne = QHBoxLayout()
            ligne.setContentsMargins(6, 0, 6, 0)
            ligne.addWidget(bouton_icone(nom, titre, action))
            m.addLayout(ligne)
        corps.addWidget(self.menu)

        centre = self.centre = QVBoxLayout()
        centre.setContentsMargins(20, 18, 20, 12)
        centre.setSpacing(12)
        self.bandeau = libelle("", "bandeau")
        self.bandeau.hide()
        centre.addWidget(self.bandeau)
        self.recherche = QLineEdit(placeholderText="Rechercher un nom, un ID, un examen (Ctrl+F)")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.textChanged.connect(lambda *_: self.afficher())
        centre.addWidget(self.recherche)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Patient", "Identifiant", "Naissance", "Examen", "Statut", ""])
        self.table.setColumnHidden(5, True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(58)
        self.table.setItemDelegate(Lignes(self.table))
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        colonnes = self.table.horizontalHeader()
        colonnes.setHighlightSections(False)
        colonnes.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        colonnes.setSectionResizeMode(QHeaderView.ResizeToContents)
        colonnes.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.montrer_fiche)
        self.table.cellDoubleClicked.connect(lambda *_: self.copier("nom"))
        centre.addWidget(self.table, 1)

        self.mini = section()
        mn = QVBoxLayout(self.mini)
        mn.setContentsMargins(14, 12, 14, 14)
        mn.setSpacing(8)
        self.mini_nom = libelle("", "grand")
        self.mini_infos = libelle()
        self.mini_alerte = libelle("", "homonyme")
        mn.addWidget(self.mini_nom)
        mn.addWidget(self.mini_infos)
        mn.addWidget(self.mini_alerte)
        self.mini_actions = [bouton("Copier + En cours   F5", self.copier_en_cours, "valider"),
                             bouton("ID   F3", lambda: self.copier("id")),
                             bouton("Fait   F4", self.basculer)]
        mn.addWidget(self.mini_actions[0])
        ligne_mini = QHBoxLayout()
        ligne_mini.addWidget(self.mini_actions[1])
        ligne_mini.addWidget(self.mini_actions[2])
        mn.addLayout(ligne_mini)
        self.mini.hide()
        centre.addWidget(self.mini)
        self.message = libelle("", "doux")
        self.message.setMinimumHeight(20)
        centre.addWidget(self.message)
        corps.addLayout(centre, 1)

        self.fiche = QFrame()
        self.fiche.setObjectName("fiche")
        self.fiche.setFixedWidth(330)
        f = QVBoxLayout(self.fiche)
        f.setContentsMargins(20, 18, 20, 18)
        f.setSpacing(8)
        contenu = QWidget()
        contenu.setObjectName("fond")
        v = QVBoxLayout(contenu)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(libelle("Patient sélectionné", "doux"))
        self.nom = libelle("", "patient")
        v.addWidget(self.nom)
        self.badge = libelle("", "badge")
        v.addWidget(self.badge)
        self.alerte = libelle("", "homonyme")
        v.addWidget(self.alerte)
        self.champs_fiche = {}
        details = QVBoxLayout()
        details.setSpacing(0)
        for cle, titre in (("id", "Identifiant"), ("naissance", "Date de naissance"), ("examen", "Examen"),
                           ("salle", "Salle")):
            bloc = QWidget()
            bloc.setObjectName("fond")
            contenu_bloc = QVBoxLayout(bloc)
            contenu_bloc.setContentsMargins(0, 0, 0, 10)
            contenu_bloc.setSpacing(2)
            contenu_bloc.addWidget(trait())
            contenu_bloc.addSpacing(8)
            contenu_bloc.addWidget(libelle(titre, "doux"))
            valeur = libelle("", "valeur")
            contenu_bloc.addWidget(valeur)
            self.champs_fiche[cle] = (bloc, valeur)
            details.addWidget(bloc)
        v.addLayout(details)
        v.addStretch()
        defile = QScrollArea()
        defile.setWidgetResizable(True)
        defile.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        defile.setWidget(contenu)
        f.addWidget(defile, 1)
        self.actions = [bouton("Copier + En cours   F5", self.copier_en_cours, "valider"),
                        bouton("Nom   F2", lambda: self.copier("nom")),
                        bouton("ID   F3", lambda: self.copier("id")),
                        bouton("Fait / En attente   F4", self.basculer)]
        self.actions[0].setMinimumHeight(48)
        f.addWidget(self.actions[0])
        copies = QHBoxLayout()
        copies.addWidget(self.actions[1])
        copies.addWidget(self.actions[2])
        f.addLayout(copies)
        f.addWidget(self.actions[3])
        corps.addWidget(self.fiche)

        for touche, action in (("F2", lambda: self.copier("nom")), ("F3", lambda: self.copier("id")),
                               ("F4", self.basculer), ("F5", self.copier_en_cours), ("Ctrl+F", self.recherche.setFocus), ("F8", self.basculer_mode)):
            QShortcut(QKeySequence(touche), self, activated=action)

    def appliquer(self):
        self.setWindowTitle(f"Liste de travail - {self.config_app['service']}")
        salle = self.config_app["salle"].strip()
        self.service.setText(self.config_app["service"] + (f", {salle}" if salle else ""))
        visible = self.isVisible()
        devant = bool(self.config_app["toujours_devant"] or self.config_app.get("compact", False))
        self.setWindowFlag(Qt.WindowStaysOnTopHint, devant)
        self.disposer()
        if visible:
            self.show()

    def basculer_mode(self):
        self.config_app["compact"] = not self.config_app.get("compact", False)
        self.appliquer()
        self.afficher()
        try:
            self.ecrire_config(self.config_app)
        except OSError as erreur:
            self.message.setText(f"Mode non enregistré : {erreur}")

    def disposer(self):
        """Mode compact : colonne étroite à droite de l'écran, à côté de la console."""
        compact = bool(self.config_app.get("compact", False))
        for widget in (self.menu, self.fiche, self.titre, self.service, self.horloge):
            widget.setVisible(not compact)
        self.mini.setVisible(compact)
        for colonne in (1, 2, 3):
            self.table.setColumnHidden(colonne, compact)
        self.bouton_mode.setText("Agrandir   F8" if compact else "Mode compact   F8")
        if compact == getattr(self, "est_compact", False):
            return
        self.est_compact = compact
        self.montrer_etat()
        self.entete.layout().activate()
        self.centre.activate()
        self.corps.activate()
        self.layout().activate()
        if compact:
            self.taille_normale = self.geometry()
            ecran = (self.screen() or QApplication.primaryScreen()).availableGeometry()
            self.resize(390, ecran.height() - 40)
            self.move(ecran.right() - 389, ecran.top())
        elif getattr(self, "taille_normale", None) is not None:
            self.setGeometry(self.taille_normale)

    def signaler_perte(self, raison):
        """Bandeau rouge tant que la liste n'est plus actualisée ; un seul son au moment de la perte."""
        depuis = (f"Liste affichée : celle de {self.heure_succes}" if self.heure_succes
                  else "Aucune liste reçue")
        self.bandeau.setText(f"Connexion perdue\n{depuis}. Vérifiez le patient dans le dossier médical.")
        self.bandeau.setToolTip(raison)
        self.bandeau.show()
        self.message.setStyleSheet(f"color: {ROUGE};")
        self.message.setText(f"ATTENTION, liste non actualisée : {raison}")
        if not self.perdue:
            self.perdue = True
            self.montrer_etat()
            c = self.config_app
            if c["son"]:
                sons.jouer(c["son_urgent"], c["fichier_son_urgent"], c["volume"])

    def connexion_retablie(self):
        self.dernier_succes, self.heure_succes = time.monotonic(), datetime.now().strftime("%H:%M:%S")
        if self.perdue:
            self.message.setStyleSheet("")
            self.message.setText("Connexion rétablie")
        self.perdue = False
        self.bandeau.hide()

    def etat_connexion(self):
        if self.perdue:
            return "●  Connexion perdue", ROUGE
        if self.heure_succes:
            return f"●  Connecté, {pluriel(len(self.patients), 'examen')}, {self.heure_succes}", VERT
        return "●  Connexion en cours", AMBRE

    def closeEvent(self, event):
        self.dicom.arreter()
        super().closeEvent(event)

    def montrer_etat(self):
        compact = self.config_app.get("compact", False)
        actif = self.config_app.get("dicom_actif", False)
        self.etat_dicom.setVisible(bool(actif and not compact))
        if actif:
            erreur = self.dicom.erreur
            self.etat_dicom.setStyleSheet(f"color: {ROUGE if erreur else DOUX}; font-weight: 600;")
            self.etat_dicom.setText("DICOM arrêté" if erreur else f"DICOM {self.config_app['dicom_aet']}:{self.config_app['dicom_port']}")
            self.etat_dicom.setToolTip(erreur or "Serveur worklist DICOM actif")
        message, couleur = self.etat_connexion()
        if self.config_app.get("compact", False):
            message = message.split(",")[0]
        self.etat.setStyleSheet(f"color: {couleur}; font-weight: 600;")
        self.etat.setText(message)

    def battre(self):
        # une lecture bloquée (réseau, serveur figé) ne renvoie pas d'erreur
        delai = max(3 * self.config_app["intervalle"], 30)
        if not self.perdue and time.monotonic() - self.dernier_succes > delai:
            self.signaler_perte("le serveur ne répond pas")
        self.montrer_etat()
        self.horloge.setText(datetime.now().strftime("%d/%m/%Y    %H:%M"))

    def surveiller(self):
        self.generation += 1
        config, generation = self.config_app, self.generation

        def lire():
            try:
                resultat = (base.lire_patients(config), None)
            except Exception as erreur:  # affichée à l'utilisateur
                resultat = (None, erreur)
            try:
                self.lu.emit(generation, *resultat)
            except (RuntimeError, TypeError):
                pass  # fenêtre fermée pendant la lecture

        threading.Thread(target=lire, daemon=True).start()

    def recevoir(self, generation, patients, erreur):
        if generation != self.generation:
            return
        if erreur is not None:
            self.signaler_perte(str(erreur))
        else:
            self.connexion_retablie()
            nouveaux = [] if self.connus is None else [p for k, p in patients.items()
                                                       if k not in self.connus and self.salle_ok(p)]
            change = patients != self.patients
            self.connus = set(patients) | (self.connus or set())
            self.patients = patients
            if change:
                self.afficher()
            if nouveaux and self.config_app["notifications"]:
                self.notifier(nouveaux)
        self.minuterie.start(self.config_app["intervalle"] * 1000)

    def choisir_filtre(self, cle):
        self.filtre = cle
        self.afficher()

    def cle_choisie(self):
        lignes = self.table.selectionModel().selectedRows()
        return self.table.item(lignes[0].row(), 5).text() if lignes else None

    def statut(self, cle, p):
        if cle in self.faits:
            return "Fait", VERT
        if cle in self.en_cours:
            return "En cours", AMBRE
        return ("Urgent", ROUGE) if p["urgent"] else ("En attente", ATTENTE)

    def afficher(self):
        avant = self.cle_choisie()
        cherche = self.recherche.text().lower()
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for cle, p in sorted(self.visibles().items(), key=lambda x: not x[1]["urgent"]):
            fait = cle in self.faits
            garder = {"attente": not fait, "urgent": p["urgent"] and not fait, "fait": fait, "tous": True}[self.filtre]
            if not garder or cherche not in " ".join(p[c] for c in base.CHAMPS).lower():
                continue
            statut, couleur = self.statut(cle, p)
            double = not fait and bool(self.homonymes(p))
            ligne = self.table.rowCount()
            self.table.insertRow(ligne)
            for colonne, valeur in enumerate((("⚠ " if double else "") + f"{p['nom']} {p['prenom']}", p["id"], p["naissance"],
                                              p["examen"], statut, cle)):
                case = QTableWidgetItem(valeur)
                if colonne == 4:
                    case.setForeground(QColor(couleur))
                elif colonne == 0 and double:
                    case.setForeground(QColor(AMBRE))
                    case.setToolTip("Homonyme : vérifiez l'ID et la date de naissance")
                if colonne == 0:
                    detail = base.age(p["naissance"]).strip(" ()")
                    if self.config_app.get("compact", False):
                        detail = ", ".join(x for x in (detail, p["examen"]) if x)
                    case.setData(Qt.UserRole, (bool(p["urgent"] and not fait), detail or f"ID {p['id']}"))
                self.table.setItem(ligne, colonne, case)
            if cle == avant:
                self.table.selectRow(ligne)
        self.table.blockSignals(False)
        visibles = self.visibles()
        faits = sum(k in self.faits for k in visibles)
        urgents = sum(p["urgent"] and k not in self.faits for k, p in visibles.items())
        nombres = {"attente": (len(visibles) - faits, TEXTE), "urgent": (urgents, ROUGE if urgents else DOUX),
                   "fait": (faits, VERT if faits else DOUX), "tous": (len(visibles), DOUX)}
        for i, (cle, titre) in enumerate(FILTRES):
            self.navigation.item(i).setData(Qt.UserRole, (cle, titre, "", *nombres[cle]))
        # la console ne reçoit que les examens non terminés de ce poste
        self.dicom.patients = [p for k, p in visibles.items() if k not in self.faits]
        self.montrer_fiche()

    def montrer_fiche(self):
        p = self.patients.get(self.cle_choisie())
        for b in self.actions + self.mini_actions:
            b.setEnabled(bool(p))
        autres = self.homonymes(p) if p else []
        for alerte in (self.alerte, self.mini_alerte):
            alerte.setText(f"⚠  Homonyme : ID {', '.join(autres)}\nVérifiez la date de naissance.")
            alerte.setVisible(bool(autres))
        self.badge.setVisible(bool(p))
        for bloc, _ in self.champs_fiche.values():
            bloc.setVisible(False)
        if not p:
            self.nom.setText("Aucun")
            self.mini_nom.setText("Aucun patient sélectionné")
            self.mini_infos.setText("Choisissez une ligne de la liste.")
            return
        cle = self.cle_choisie()
        statut, couleur = self.statut(cle, p)
        if p["urgent"] and statut == "En cours":
            statut += ", urgent"
        self.nom.setText(f"{p['nom']}\n{p['prenom']}")
        self.badge.setText(f"●  {statut}")
        self.badge.setStyleSheet(f"color: {couleur}; font-size: 15px; font-weight: 600;")
        self.mini_nom.setText(f"{p['nom']} {p['prenom']}")
        self.mini_infos.setText(f"ID {p['id']}\nNé(e) le {p['naissance']}{base.age(p['naissance'])}\n{p['examen']}"
                                + (", urgent" if p["urgent"] else ""))
        valeurs = {"id": p["id"], "naissance": p["naissance"] + base.age(p["naissance"]),
                   "examen": p["examen"], "salle": p.get("salle", "")}
        for nom, (bloc, label) in self.champs_fiche.items():
            label.setText(valeurs[nom])
            bloc.setVisible(bool(valeurs[nom].strip()))

    def dialogue_homonyme(self, p):
        """Compare le patient choisi avec ceux du même nom. « Annuler » est le choix par défaut."""
        ids = self.homonymes(p)
        autres = [next(x for x in self.patients.values() if x["id"] == i) for i in ids]
        d = QDialog(self, Qt.Dialog | Qt.WindowStaysOnTopHint)
        d.setWindowTitle("Homonyme : vérifiez l'identité")
        v = QVBoxLayout(d)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        entete = QFrame()
        entete.setObjectName("entete_homonyme")
        h = QHBoxLayout(entete)
        h.setContentsMargins(24, 16, 24, 16)
        h.setSpacing(16)
        signe = QLabel()
        signe.setPixmap(icone("urgent", AMBRE, 34))
        h.addWidget(signe)
        textes = QVBoxLayout()
        textes.setSpacing(2)
        titre = libelle("Homonyme : vérifiez l'identité", "produit")
        titre.setStyleSheet(f"color: {AMBRE};")
        textes.addWidget(titre)
        textes.addWidget(libelle(f"{len(autres) + 1} patients s'appellent {p['nom']} {p['prenom']}"))
        h.addLayout(textes, 1)
        v.addWidget(entete)

        ligne = QHBoxLayout()
        ligne.setContentsMargins(24, 20, 24, 10)
        ligne.setSpacing(14)
        for i, x in enumerate([p] + autres[:2]):
            c = section()
            c.setMinimumWidth(300)
            if i == 0:
                c.setStyleSheet(f"QFrame#section {{ background: #15303a; border: 2px solid {ACCENT}; }}")
            f = QVBoxLayout(c)
            f.setContentsMargins(20, 16, 20, 18)
            f.setSpacing(3)
            etiquette = libelle("Patient choisi" if i == 0 else "Autre patient", "etiquette")
            etiquette.setStyleSheet(f"color: {ACCENT if i == 0 else DOUX};")
            f.addWidget(etiquette)
            f.addWidget(libelle(f"{x['nom']} {x['prenom']}", "patient"))
            for nom, valeur, grand in (("Date de naissance", x["naissance"] + base.age(x["naissance"]), True),
                                       ("Identifiant", x["id"], True), ("Examen", x["examen"], False),
                                       ("Salle", x.get("salle", ""), False)):
                if valeur.strip():
                    f.addSpacing(8)
                    f.addWidget(trait())
                    f.addSpacing(6)
                    f.addWidget(libelle(nom, "doux"))
                    f.addWidget(libelle(valeur, "grand" if grand else "valeur"))
            f.addStretch()
            ligne.addWidget(c, 1)
        v.addLayout(ligne)
        if len(autres) > 2:
            reste = libelle(f"Autres homonymes non affichés : ID {', '.join(ids[2:])}", "homonyme")
            reste.setContentsMargins(24, 0, 24, 0)
            v.addWidget(reste)
        question = libelle("Demandez au patient sa date de naissance. Est-ce bien le patient choisi ?", "valeur")
        question.setContentsMargins(24, 6, 24, 6)
        v.addWidget(question)

        boutons = QHBoxLayout()
        boutons.setContentsMargins(24, 10, 24, 20)
        boutons.setSpacing(10)
        non = bouton("Annuler", d.reject)
        oui = bouton("Identité vérifiée, copier", d.accept, "valider")
        oui.setAutoDefault(False)
        non.setDefault(True)
        boutons.addWidget(non, 1)
        boutons.addWidget(oui, 1)
        v.addLayout(boutons)
        non.setFocus()
        return d

    def copier(self, champ):
        p = self.patients.get(self.cle_choisie())
        if p and self.homonymes(p) and not self.dialogue_homonyme(p).exec():
            return False
        if p:
            valeur = p["id"] if champ == "id" else self.config_app["format_nom"].format(**p)
            QApplication.clipboard().setText(valeur)
            self.message.setText(f"Copié : {valeur}  (ID {p['id']}, né(e) le {p['naissance']})")
            return True
        return False

    def copier_en_cours(self):
        cle = self.cle_choisie()
        if cle and cle not in self.faits and self.copier("nom") and cle not in self.en_cours:
            self.en_cours.add(cle)
            self.sauver_etat()
            self.noter(self.patients[cle], "En cours")
            self.afficher()

    def basculer(self):
        cle = self.cle_choisie()
        if cle:
            self.faits ^= {cle}
            self.en_cours.discard(cle)
            self.sauver_etat()
            self.noter(self.patients[cle], "Fait" if cle in self.faits else "Remis en attente")
            self.afficher()

    def notifier(self, nouveaux):
        urgent = any(p["urgent"] for p in nouveaux)
        c = self.config_app
        if c["son"]:
            genre = "urgent" if urgent else "normal"
            sons.jouer(c["son_" + genre], c["fichier_son_" + genre], c["volume"],
                       c["repetitions_urgence"] if urgent else 1)
        noms = "\n".join(f"{p['nom']} {p['prenom']}, {p['examen']}" + (" (urgent)" if p["urgent"] else "")
                         for p in sorted(nouveaux, key=lambda x: not x["urgent"])[:3])
        if len(nouveaux) > 3:
            noms += f"\n… et {len(nouveaux) - 3} autre(s)"
        avis = QFrame(self, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        avis.setObjectName("avis")
        fond, bord = ("#8f2429", "#ff9c9c") if urgent else ("#1a242d", ACCENT)
        avis.setStyleSheet(f"QFrame#avis {{ background: {fond}; border: 1px solid {bord}; border-left: 6px solid {bord}; }}")
        h = QHBoxLayout(avis)
        h.setContentsMargins(18, 16, 22, 16)
        h.setSpacing(16)
        signe = QLabel()
        signe.setPixmap(icone("urgent" if urgent else "alertes", "#ffffff" if urgent else ACCENT, 34))
        h.addWidget(signe, 0, Qt.AlignTop)
        textes = QVBoxLayout()
        textes.setSpacing(4)
        titre = "Urgence" if urgent else "Nouveau patient" if len(nouveaux) == 1 else f"{len(nouveaux)} nouveaux patients"
        textes.addWidget(libelle(titre, "produit", False))
        textes.addWidget(libelle(noms, "", False))
        h.addLayout(textes, 1)
        avis.setMinimumWidth(360)
        avis.adjustSize()
        ecran = QApplication.primaryScreen().availableGeometry()
        haut_ecran = self.config_app.get("compact", False)  # ne pas cacher les boutons
        y = ecran.top() + 60 if haut_ecran else ecran.bottom() - avis.height() - 20
        avis.move(ecran.right() - avis.width() - 20, y)
        avis.show()
        QTimer.singleShot(self.config_app["duree"] * 1000, avis.deleteLater)

    def exporter(self):
        chemin, _ = QFileDialog.getSaveFileName(self, "Exporter", f"liste_{date.today()}.csv", "CSV (*.csv)")
        if not chemin:
            return
        try:
            with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
                sortie = csv.writer(f, delimiter=";")
                sortie.writerow(base.CHAMPS + ("statut",))
                for cle, p in self.visibles().items():
                    sortie.writerow([p[c] for c in base.CHAMPS] + ["Fait" if cle in self.faits else "En attente"])
        except OSError as erreur:
            QMessageBox.critical(self, "Export impossible", str(erreur))

    def dialogue_parametres(self):
        return Parametres(self)

    def changer_config(self, nouveau):
        self.ecrire_config(nouveau)
        cles = [k for k in nouveau if k.startswith("dicom_")]
        if any(nouveau[k] != self.config_app.get(k) for k in cles) or not self.dicom.actif:
            self.dicom.demarrer(nouveau)
        self.config_app, self.connus, self.patients = nouveau, None, {}
        self.connexion_retablie()
        self.heure_succes = None
        self.appliquer()
        self.afficher()
        self.minuterie.stop()
        self.surveiller()
        self.montrer_etat()

    def parametres(self):
        empreinte = self.config_app["mot_de_passe_parametres"]
        if empreinte and not self.dialogue_mot_de_passe(empreinte).exec():
            return
        d = self.dialogue_parametres()
        d.exec()
        d.deleteLater()

    def dialogue_mot_de_passe(self, empreinte):
        d = QDialog(self, Qt.Dialog | Qt.WindowStaysOnTopHint)
        d.setWindowTitle("Configuration protégée")
        d.setFixedWidth(430)
        v = QVBoxLayout(d)
        v.setContentsMargins(34, 30, 34, 28)
        v.setSpacing(12)
        tete = QHBoxLayout()
        tete.setSpacing(16)
        signe = QLabel()
        signe.setPixmap(icone("cadenas", ACCENT, 38))
        tete.addWidget(signe)
        textes = QVBoxLayout()
        textes.setSpacing(2)
        textes.addWidget(libelle("Configuration protégée", "produit"))
        textes.addWidget(libelle("Saisissez le mot de passe puis Entrée", "doux"))
        tete.addLayout(textes, 1)
        v.addLayout(tete)
        v.addSpacing(10)
        champ = QLineEdit(echoMode=QLineEdit.Password, placeholderText="Mot de passe")
        champ.setMinimumHeight(46)
        v.addWidget(champ)
        voir = Interrupteur(False)
        voir.setAccessibleName("Afficher le mot de passe")
        voir.toggled.connect(lambda oui: champ.setEchoMode(QLineEdit.Normal if oui else QLineEdit.Password))
        ligne = QHBoxLayout()
        ligne.addWidget(libelle("Afficher le mot de passe"), 1)
        ligne.addWidget(voir)
        v.addLayout(ligne)
        erreur = libelle("", "etiquette")
        erreur.setStyleSheet(f"color: {ROUGE};")
        erreur.setMinimumHeight(22)
        v.addWidget(erreur)

        def valider():
            if securite.verifier(champ.text(), empreinte):
                d.accept()
            else:
                erreur.setText("Mot de passe incorrect")
                champ.selectAll()
                champ.setFocus()

        champ.textEdited.connect(lambda *_: erreur.setText(""))
        boutons = QHBoxLayout()
        annuler = bouton("Annuler", d.reject)
        ok = bouton("Déverrouiller", valider, "valider")
        annuler.setAutoDefault(False)
        ok.setDefault(True)  # Entrée valide
        boutons.addWidget(annuler, 1)
        boutons.addWidget(ok, 1)
        v.addLayout(boutons)
        champ.setFocus()
        return d

    def dialogue_historique(self):
        d = QDialog(self)
        d.setWindowTitle("Historique et statistiques")
        d.resize(1040, 640)
        try:
            actions = historique.du_jour(date.today().isoformat())
            stats = historique.statistiques()
        except Exception as erreur:
            actions, stats = [], []
            QMessageBox.warning(self, "Historique illisible", str(erreur))
        par_jour, par_type = {}, {}
        for jour, examen, nombre in stats:
            par_jour[jour] = par_jour.get(jour, 0) + nombre
            par_type[examen] = par_type.get(examen, 0) + nombre

        def date_fr(jour):
            return "/".join(reversed(jour.split("-")))

        def tableau(titres, lignes, vide, extensible=0, barres=False):
            if not lignes:
                message = libelle(vide, "doux")
                message.setAlignment(Qt.AlignCenter)
                return message
            t = QTableWidget(len(lignes), len(titres) + barres)
            t.setHorizontalHeaderLabels(titres + [""] * barres)
            t.verticalHeader().hide()
            t.verticalHeader().setDefaultSectionSize(46)
            t.setShowGrid(False)
            t.setFocusPolicy(Qt.NoFocus)
            t.setEditTriggers(QAbstractItemView.NoEditTriggers)
            t.setSelectionMode(QAbstractItemView.NoSelection)
            entete = t.horizontalHeader()
            entete.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            entete.setSectionResizeMode(QHeaderView.ResizeToContents)
            entete.setSectionResizeMode(len(titres) if barres else extensible, QHeaderView.Stretch)
            couleurs = {"Fait": VERT, "En cours": AMBRE, "Remis en attente": ATTENTE}
            maximum = max(ligne[-1] for ligne in lignes) if barres else 0
            for i, ligne in enumerate(lignes):
                for j, valeur in enumerate(ligne):
                    case = QTableWidgetItem(str(valeur))
                    if titres[j] == "Action":
                        case.setForeground(QColor(couleurs.get(valeur, TEXTE)))
                    t.setItem(i, j, case)
                if barres:
                    jauge = QProgressBar()
                    jauge.setRange(0, maximum)
                    jauge.setValue(ligne[-1])
                    jauge.setTextVisible(False)
                    cadre = QWidget()
                    cadre.setObjectName("fond")
                    h = QHBoxLayout(cadre)
                    h.setContentsMargins(0, 0, 0, 0)
                    h.addWidget(jauge)
                    t.setCellWidget(i, len(titres), cadre)
            return t

        faits = par_jour.get(date.today().isoformat(), 0)
        total = sum(par_jour.values())
        racine = QVBoxLayout(d)
        racine.setContentsMargins(0, 0, 0, 0)
        racine.setSpacing(0)
        tete = QFrame()
        tete.setObjectName("entete")
        h = QHBoxLayout(tete)
        h.setContentsMargins(22, 14, 22, 14)
        h.addWidget(libelle("Historique", "produit", False))
        h.addStretch()
        compte = libelle(f"{faits} faits aujourd'hui, {total} au total", "etiquette", False)
        h.addWidget(compte)
        racine.addWidget(tete)

        navigation, pages = menu(), QStackedWidget()
        for nom, titre, resume, detail, page in (
            ("attente", "Aujourd'hui", pluriel(len(actions), "action"), "Toutes les actions de la journée sur ce poste.",
             tableau(["Heure", "Identifiant", "Patient", "Examen", "Salle", "Action"], actions,
                     "Aucune action aujourd'hui.", extensible=2)),
            ("jour", "Par jour", pluriel(len(par_jour), "jour"), "Nombre d'examens faits chaque jour.",
             tableau(["Jour", "Examens faits"], [(date_fr(j), n) for j, n in par_jour.items()],
                     "Aucun examen terminé.", barres=True)),
            ("type", "Par type d'examen", pluriel(len(par_type), "type"), "Répartition des examens faits, tous jours confondus.",
             tableau(["Examen", "Examens faits"], sorted(par_type.items(), key=lambda x: -x[1]),
                     "Aucun examen terminé.", barres=True)),
        ):
            rubrique(navigation, nom, titre, resume)
            contenu = QWidget()
            contenu.setObjectName("fond")
            v = QVBoxLayout(contenu)
            v.setContentsMargins(28, 24, 28, 24)
            v.setSpacing(12)
            v.addWidget(libelle(titre, "page_titre"))
            v.addWidget(libelle(detail, "doux"))
            v.addWidget(page, 1)
            pages.addWidget(contenu)
        navigation.currentRowChanged.connect(pages.setCurrentIndex)
        navigation.setCurrentRow(0)
        corps = QHBoxLayout()
        corps.setSpacing(0)
        corps.addWidget(navigation)
        corps.addWidget(pages, 1)
        racine.addLayout(corps, 1)
        pied = QFrame()
        pied.setObjectName("pied")
        bas = QHBoxLayout(pied)
        bas.setContentsMargins(22, 14, 22, 14)
        bas.addStretch()
        bas.addWidget(bouton("Fermer", d.accept, "valider"))
        racine.addWidget(pied)
        return d


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    fenetre = Fenetre()
    fenetre.show()
    sys.exit(app.exec())
