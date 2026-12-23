"""Page de configuration du poste."""
import sys
import threading

from PySide6.QtCore import QRegularExpression, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIntValidator, QPainter, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

import dicom_worklist as dicom
import securite
import sons
import worklist_patients as base
from theme import (ACCENT, AMBRE, DOUX, ROUGE, VERT, Interrupteur, bouton, icone, libelle, menu, rubrique,
                   trait)

class Liste(QComboBox):
    """Liste (valeur, libellé). La molette ne change pas une valeur par accident."""

    def __init__(self, choix, valeur):
        super().__init__()
        if valeur not in [v for v, _ in choix]:
            choix = [*choix, (valeur, valeur)]
        for v, titre in choix:
            self.addItem(titre, v)
        self.setCurrentIndex(self.findData(valeur))

    def wheelEvent(self, e):
        e.ignore()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(DOUX), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 19, self.height() / 2
        p.drawLine(int(x - 5), int(y - 2), int(x), int(y + 3))
        p.drawLine(int(x), int(y + 3), int(x + 5), int(y - 2))


class Nombre(QWidget):
    """Valeur avec boutons − et +, utilisable sur écran tactile."""
    change = Signal()

    def __init__(self, valeur, mini, maxi, unite):
        super().__init__()
        self.champ = QSpinBox()
        self.champ.setRange(mini, maxi)
        self.champ.setValue(valeur)
        self.champ.setSuffix(unite)
        self.champ.setButtonSymbols(QSpinBox.NoButtons)
        self.champ.setAlignment(Qt.AlignCenter)
        self.champ.setFixedWidth(110)
        self.champ.wheelEvent = lambda e: e.ignore()
        self.champ.valueChanged.connect(lambda *_: self.change.emit())
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(bouton("−", self.champ.stepDown, "pas"))
        h.addWidget(self.champ)
        h.addWidget(bouton("+", self.champ.stepUp, "pas"))
        h.addStretch()


class Choix(QPushButton):
    """Carte de choix de la source."""

    def __init__(self, nom_icone, titre, detail):
        super().__init__()
        self.setObjectName("choix")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(104)
        self.setAccessibleName(titre)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(4)
        self.nom_icone, self.image = nom_icone, QLabel()
        for w in (self.image, libelle(titre, "etiquette"), libelle(detail, "doux")):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            v.addWidget(w)
        v.addStretch()
        self.toggled.connect(self.colorer)
        self.colorer(False)

    def colorer(self, actif):
        self.image.setPixmap(icone(self.nom_icone, ACCENT if actif else DOUX, 26))


class Parametres(QDialog):
    teste = Signal(int, object, object)  # numéro du test, résultat, erreur
    echo_fini = Signal(object, str, bool)  # étiquette, message, réussi

    def __init__(self, fenetre):
        super().__init__(fenetre)
        self.fenetre, self.config = fenetre, fenetre.config_app
        self.champs, self.colonnes, self.numero_test = {}, {}, 0
        self.config_testee = None
        self.setWindowTitle("Configuration du poste")
        ecran = fenetre.screen().availableGeometry()
        self.resize(min(1080, ecran.width() - 40), min(760, ecran.height() - 60))

        self.navigation = menu()
        self.pages = QStackedWidget()
        self.page_source()
        self.page_colonnes()
        self.page_poste()
        self.page_dicom()
        self.page_alertes()
        self.page_securite()
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.navigation.setCurrentRow(0)

        tout = QVBoxLayout(self)
        tout.setContentsMargins(0, 0, 0, 0)
        tout.setSpacing(0)
        tout.addWidget(self.entete())
        corps = QHBoxLayout()
        corps.setSpacing(0)
        corps.addWidget(self.navigation)
        corps.addWidget(self.pages, 1)
        tout.addLayout(corps, 1)
        tout.addWidget(self.pied())

        self.teste.connect(self.montrer_test)
        self.echo_fini.connect(self.montrer_echo)
        self.initial = self.saisie()
        self.verifier()
        horloge = QTimer(self, timeout=self.montrer_etat)
        horloge.start(1000)
        self.montrer_etat()

    # ---- structure -------------------------------------------------------
    def entete(self):
        cadre = QFrame()
        cadre.setObjectName("entete")
        h = QHBoxLayout(cadre)
        h.setContentsMargins(22, 14, 22, 14)
        h.addWidget(libelle("Configuration du poste", "produit", False))
        h.addStretch()
        self.etat = libelle("", "", False)
        h.addWidget(self.etat)
        return cadre

    def pied(self):
        cadre = QFrame()
        cadre.setObjectName("pied")
        h = QHBoxLayout(cadre)
        h.setContentsMargins(22, 14, 22, 14)
        h.setSpacing(10)
        self.avis = libelle()
        h.addWidget(self.avis, 1)
        h.addWidget(bouton("Annuler", self.reject))
        h.addWidget(bouton("Enregistrer", self.enregistrer, "valider"))
        return cadre

    def page(self, nom_icone, titre, detail):
        contenu = QWidget()
        contenu.setObjectName("fond")
        v = QVBoxLayout(contenu)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(12)
        v.addWidget(libelle(titre, "page_titre"))
        v.addWidget(libelle(detail, "doux"))
        v.addSpacing(6)
        defile = QScrollArea()
        defile.setWidgetResizable(True)
        defile.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        defile.setWidget(contenu)
        self.pages.addWidget(defile)
        rubrique(self.navigation, nom_icone, titre, "")
        return v

    def section(self, titre=""):
        cadre = QFrame()
        cadre.setObjectName("section")
        v = QVBoxLayout(cadre)
        v.setContentsMargins(20, 6, 20, 6)
        v.setSpacing(0)
        if titre:
            t = libelle(titre, "section_titre")
            t.setContentsMargins(0, 12, 0, 8)
            v.addWidget(t)
        return cadre, v

    def ligne(self, v, titre, controle, detail=""):
        """Une ligne de réglage : nom et explication à gauche, contrôle à droite."""
        if v.count():
            v.addWidget(trait())
        cadre = QWidget()
        cadre.setObjectName("fond")
        h = QHBoxLayout(cadre)
        h.setContentsMargins(0, 12, 0, 12)
        h.setSpacing(24)
        textes = QVBoxLayout()
        textes.setSpacing(2)
        textes.addStretch()
        textes.addWidget(libelle(titre, "etiquette"))
        if detail:
            textes.addWidget(libelle(detail, "doux"))
        textes.addStretch()
        h.addLayout(textes, 5)
        if isinstance(controle, Interrupteur):
            h.addWidget(controle, 0, Qt.AlignRight | Qt.AlignVCenter)
        else:
            controle.setAccessibleName(titre)
            h.addWidget(controle, 7)
        v.addWidget(cadre)

    def champ(self, cle, w):
        """Enregistre un contrôle et surveille ses changements."""
        self.champs[cle] = w
        for signal in ("change", "textChanged", "currentIndexChanged", "toggled", "valueChanged"):
            if hasattr(w, signal):
                getattr(w, signal).connect(lambda *_: self.verifier())
                break
        return w

    def saisie_texte(self, cle, exemple="", secret=False):
        w = QLineEdit(self.config[cle], placeholderText=exemple)
        if secret:
            w.setEchoMode(QLineEdit.Password)
        return self.champ(cle, w)

    @staticmethod
    def avec_boutons(principal, *boutons):
        w = QWidget()
        w.setObjectName("fond")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(principal, 1)
        for b in boutons:
            h.addWidget(b)
        return w

    # ---- pages -----------------------------------------------------------
    def page_source(self):
        c = self.config
        v = self.page("source", "Source des patients", "D'où l'application reçoit la liste des examens demandés.")
        cartes = QHBoxLayout()
        cartes.setSpacing(12)
        self.choix = {}
        groupe = QButtonGroup(self)
        for cle, nom, titre, detail in (
                ("base", "source", "Base de données", "Lecture directe du dossier médical"),
                ("csv", "csv", "Fichier CSV", "Export local ou dossier partagé"),
                ("api", "api", "API web", "Service JSON du dossier médical")):
            carte = self.choix[cle] = Choix(nom, titre, detail)
            carte.setChecked(c["source"] == cle)
            groupe.addButton(carte)
            carte.toggled.connect(lambda actif, k=cle: actif and self.changer_source(k))
            cartes.addWidget(carte, 1)
        v.addLayout(cartes)

        self.reglages = {}
        cadre, s = self.section("Serveur de base de données")
        types = [("mysql", "MySQL / MariaDB"), ("postgresql", "PostgreSQL"), ("sqlserver", "SQL Server")]
        self.ligne(s, "Type de base", self.champ("bd_type", Liste(types, c["bd_type"])))
        port = self.saisie_texte("bd_port", "Par défaut")
        port.setValidator(QIntValidator(1, 65535, port))
        port.setFixedWidth(110)
        self.ligne(s, "Serveur et port", self.avec_boutons(self.saisie_texte("bd_serveur", "192.168.1.10"), port))
        self.ligne(s, "Nom de la base", self.saisie_texte("bd_nom"))
        self.ligne(s, "Utilisateur", self.saisie_texte("bd_utilisateur"), "Compte en lecture seule recommandé")
        self.ligne(s, "Mot de passe", self.saisie_texte("bd_mot_de_passe", secret=True))
        requete = QPlainTextEdit(c["bd_requete"])
        requete.setFixedHeight(92)
        requete.setTabChangesFocus(True)
        self.ligne(s, "Requête", self.champ("bd_requete", requete), "SELECT uniquement")
        self.reglages["base"] = cadre
        cadre, s = self.section("Fichier")
        fichier = self.saisie_texte("fichier", "patients.csv")
        self.ligne(s, "Emplacement", self.avec_boutons(fichier, bouton(
            "Parcourir", lambda: self.parcourir(fichier, "Fichier CSV (*.csv)"))))
        self.ligne(s, "Séparateur", self.champ("separateur", Liste(
            [(";", "Point-virgule  ;"), (",", "Virgule  ,")], c["separateur"])))
        self.reglages["csv"] = cadre
        cadre, s = self.section("Service web")
        self.ligne(s, "Adresse", self.saisie_texte("url", "https://serveur/api/worklist"))
        self.ligne(s, "Jeton d'accès", self.saisie_texte("jeton", secret=True), "Laisser vide si non demandé")
        self.reglages["api"] = cadre
        cadre, s = self.section()
        s.setContentsMargins(20, 14, 20, 14)
        h = QHBoxLayout()
        self.resultat = libelle("Vérifiez la connexion avant d'enregistrer.", "doux")
        h.addWidget(self.resultat, 1)
        self.bouton_test = bouton("Tester la connexion", self.tester)
        h.addWidget(self.bouton_test, 0, Qt.AlignVCenter)
        s.addLayout(h)
        self.apercu = QWidget()
        self.apercu.setObjectName("fond")
        self.grille = QGridLayout(self.apercu)
        self.grille.setContentsMargins(0, 14, 0, 0)
        self.grille.setHorizontalSpacing(22)
        self.grille.setVerticalSpacing(8)
        self.apercu.hide()
        s.addWidget(self.apercu)
        v.addWidget(cadre)
        for cadre in self.reglages.values():
            v.addWidget(cadre)

        cadre, s = self.section()
        self.ligne(s, "Actualisation", self.champ("intervalle", Nombre(int(c["intervalle"]), 2, 3600, " s")),
                   "Délai entre deux lectures de la liste")
        v.addWidget(cadre)
        v.addStretch()
        self.changer_source(c["source"])

    def page_colonnes(self):
        v = self.page("colonnes", "Correspondance", "Nom de chaque information dans votre source.")
        cadre, s = self.section("Obligatoires")
        for cle, titre in (("id", "Identifiant patient"), ("nom", "Nom"), ("prenom", "Prénom")):
            self.colonne(s, cle, titre)
        v.addWidget(cadre)
        cadre, s = self.section("Facultatives")
        self.colonne(s, "naissance", "Date de naissance", "Utile pour distinguer les homonymes")
        self.colonne(s, "examen", "Examen demandé")
        self.ligne(s, "Urgence", self.saisie_texte("colonne_urgence"), "Valeurs reconnues : oui, 1, urgent")
        self.ligne(s, "Salle ou modalité", self.saisie_texte("colonne_salle"))
        v.addWidget(cadre)
        v.addStretch()

    def colonne(self, s, cle, titre, detail=""):
        w = self.colonnes[cle] = QLineEdit(self.config["colonnes"][cle])
        w.textChanged.connect(lambda *_: self.verifier())
        self.ligne(s, titre, w, detail)

    def page_poste(self):
        c = self.config
        v = self.page("poste", "Poste de travail", "Identité du poste et utilisation à côté de la console.")
        cadre, s = self.section("Identité")
        self.ligne(s, "Service", self.saisie_texte("service"))
        self.ligne(s, "Salle ou modalité", self.saisie_texte("salle", "Toutes les salles"),
                   "Le poste n'affiche que les examens de cette salle")
        v.addWidget(cadre)
        cadre, s = self.section("Utilisation avec la console")
        formats = [(f, f.format(nom="BENALI", prenom="Yacine"))
                   for f in ("{nom} {prenom}", "{nom}^{prenom}", "{prenom} {nom}", "{nom}")]
        self.ligne(s, "Format du nom copié", self.champ("format_nom", Liste(formats, c["format_nom"])),
                   "Tel qu'il sera collé dans la console")
        self.ligne(s, "Toujours au premier plan", self.champ("toujours_devant", Interrupteur(bool(c["toujours_devant"]))),
                   "Garde la liste visible devant la console")
        v.addWidget(cadre)
        v.addStretch()

    def port(self, cle):
        w = self.saisie_texte(cle, "104")
        w.setValidator(QIntValidator(1, 65535, w))
        w.setFixedWidth(110)
        return w

    def aet(self, cle, exemple=""):
        w = self.saisie_texte(cle, exemple)
        w.setValidator(QRegularExpressionValidator(QRegularExpression(r"[A-Za-z0-9 _.\-]{0,16}"), w))
        w.textEdited.connect(lambda texte, x=w: x.setText(texte.upper()))
        return w

    def page_dicom(self):
        c = self.config
        v = self.page("dicom", "DICOM", "Option : la console interroge ce poste et reçoit directement la liste des patients.")
        cadre, s = self.section("Serveur worklist de ce poste")
        self.ligne(s, "Activer le serveur worklist", self.champ("dicom_actif", Interrupteur(bool(c["dicom_actif"]))),
                   "Modality Worklist (C-FIND). Désactivé, l'application fonctionne comme avant.")
        self.ligne(s, "AE Title", self.aet("dicom_aet", "WORKLIST"), "16 caractères au plus, en majuscules")
        ip = [("0.0.0.0", "Toutes les cartes réseau")] + [(a, a) for a in dicom.adresses_locales()]
        self.ligne(s, "Adresse IP d'écoute", self.champ("dicom_ip", Liste(ip, c["dicom_ip"])))
        self.ligne(s, "Port", self.port("dicom_port"), "104 est le port DICOM habituel")
        self.ligne(s, "Modalité", self.champ("dicom_modalite", Liste(dicom.MODALITES, c["dicom_modalite"])),
                   "Envoyée dans chaque examen de la liste")
        self.ligne(s, "Jeu de caractères", self.champ("dicom_caracteres", Liste(dicom.CARACTERES, c["dicom_caracteres"])))
        v.addWidget(cadre)

        cadre, s = self.section("À déclarer dans la console")
        s.setContentsMargins(20, 6, 20, 16)
        self.declaration = QGridLayout()
        self.declaration.setHorizontalSpacing(28)
        self.declaration.setVerticalSpacing(4)
        self.valeurs_declaration = []
        for j, titre in enumerate(("AE Title", "Adresse IP", "Port")):
            self.declaration.addWidget(libelle(titre, "doux", False), 0, j)
            valeur = libelle("", "grand")
            self.valeurs_declaration.append(valeur)
            self.declaration.addWidget(valeur, 1, j)
        self.declaration.setColumnStretch(3, 1)
        s.addLayout(self.declaration)
        s.addSpacing(10)
        h = QHBoxLayout()
        self.etat_dicom = libelle("", "doux")
        h.addWidget(self.etat_dicom, 1)
        self.bouton_poste = bouton("Tester ce poste", self.tester_poste)
        h.addWidget(self.bouton_poste, 0, Qt.AlignVCenter)
        s.addLayout(h)
        v.addWidget(cadre)

        cadre, s = self.section("Console d'imagerie")
        self.ligne(s, "AE Title de la console", self.aet("dicom_console_aet", "FUJI_CR"))
        self.ligne(s, "Adresse IP et port", self.avec_boutons(self.saisie_texte("dicom_console_ip", "192.168.1.20"),
                                                               self.port("dicom_console_port")))
        self.ligne(s, "Accepter uniquement cette console", self.champ("dicom_restreindre",
                   Interrupteur(bool(c["dicom_restreindre"]))), "Refuse les autres appareils (AE Title et IP)")
        h = QHBoxLayout()
        h.setContentsMargins(0, 4, 0, 14)
        self.resultat_console = libelle("Vérifiez que la console répond (C-ECHO).", "doux")
        h.addWidget(self.resultat_console, 1)
        self.bouton_console = bouton("Tester la console", self.tester_console)
        h.addWidget(self.bouton_console, 0, Qt.AlignVCenter)
        s.addLayout(h)
        v.addWidget(cadre)
        v.addStretch()

    def tester_console(self):
        n = self.saisie()
        if not n["dicom_console_ip"] or not n["dicom_console_port"]:
            self.montrer_echo(self.resultat_console, "Indiquez l'adresse IP et le port de la console.", False)
            return
        self.lancer_echo(self.resultat_console, self.bouton_console, n["dicom_aet"], n["dicom_console_aet"],
                         n["dicom_console_ip"], n["dicom_console_port"])

    def tester_poste(self):
        serveur = self.fenetre.dicom
        if not serveur.actif:
            self.montrer_echo(self.etat_dicom, "Le serveur n'est pas démarré : activez-le puis enregistrez.", False)
            return
        c = serveur.config
        ip = "127.0.0.1" if c["dicom_ip"] == "0.0.0.0" else c["dicom_ip"]
        self.lancer_echo(self.etat_dicom, self.bouton_poste, c["dicom_console_aet"] or "TEST", c["dicom_aet"], ip,
                         c["dicom_port"])

    def lancer_echo(self, etiquette, bouton_test, local, distant, ip, port):
        bouton_test.setEnabled(False)
        etiquette.setStyleSheet("")
        etiquette.setText("Test en cours…")

        def faire():
            try:
                dicom.echo(local, distant, ip, port)
                message, ok = f"{distant or ip} répond correctement ({ip}:{port}).", True
            except Exception as erreur:  # affichée dans la page
                message, ok = f"Échec : {erreur}", False
            try:
                self.echo_fini.emit((etiquette, bouton_test), message, ok)
            except RuntimeError:
                pass  # fenêtre fermée pendant le test

        threading.Thread(target=faire, daemon=True).start()

    def montrer_echo(self, cible, message, ok):
        etiquette, bouton_test = cible if isinstance(cible, tuple) else (cible, None)
        if bouton_test is not None:
            bouton_test.setEnabled(True)
        etiquette.setStyleSheet(f"color: {VERT if ok else ROUGE}; font-weight: 600;")
        etiquette.setText(message)
        if etiquette is self.etat_dicom:
            self.pause_etat = 8  # laisse le résultat visible quelques secondes

    def montrer_dicom(self):
        n = self.saisie()
        ip = n["dicom_ip"] if n["dicom_ip"] != "0.0.0.0" else (", ".join(dicom.adresses_locales()) or "IP de ce poste")
        for label, valeur in zip(self.valeurs_declaration, (n["dicom_aet"] or "–", ip, n["dicom_port"] or "–")):
            label.setText(valeur)
        if getattr(self, "pause_etat", 0) > 0:
            self.pause_etat -= 1
            return
        serveur = self.fenetre.dicom
        if serveur.erreur:
            texte, couleur = f"Serveur arrêté : {serveur.erreur}", ROUGE
        elif serveur.actif:
            texte, couleur = f"Serveur actif, {len(serveur.patients)} examens proposés.", VERT
            if serveur.derniere:
                heure, aet, adresse, nombre = serveur.derniere
                texte += f"\nDernière interrogation à {heure} par {aet} ({adresse}) : {nombre} envoyés."
        else:
            texte, couleur = "Serveur désactivé.", DOUX
        self.etat_dicom.setStyleSheet(f"color: {couleur};")
        self.etat_dicom.setText(texte)

    def page_alertes(self):
        c = self.config
        v = self.page("alertes", "Alertes", "Signalement des nouveaux patients et des urgences.")
        cadre, s = self.section("À l'écran")
        self.ligne(s, "Afficher les nouveaux patients",
                   self.champ("notifications", Interrupteur(bool(c["notifications"]))))
        self.ligne(s, "Durée d'affichage", self.champ("duree", Nombre(int(c["duree"]), 1, 600, " s")))
        v.addWidget(cadre)
        cadre, s = self.section("Son")
        self.ligne(s, "Activer le son", self.champ("son", Interrupteur(bool(c["son"]))))
        volume = QSlider(Qt.Horizontal)
        volume.setRange(0, 100)
        volume.setValue(int(c["volume"]))
        volume.wheelEvent = lambda e: e.ignore()
        self.niveau = libelle("", "etiquette", False)
        self.niveau.setFixedWidth(48)
        self.niveau.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.ligne(s, "Volume", self.avec_boutons(self.champ("volume", volume), self.niveau))
        self.alerte_volume = libelle()
        self.alerte_volume.setStyleSheet(f"color: {AMBRE}; padding-bottom: 10px;")
        s.addWidget(self.alerte_volume)
        for genre, titre in (("normal", "Nouveau patient"), ("urgent", "Urgence")):
            liste = self.champ("son_" + genre, Liste([(x, x) for x in sons.CHOIX], c["son_" + genre]))
            self.ligne(s, titre, self.avec_boutons(liste, bouton("Écouter", lambda g=genre: self.ecouter(g))))
            fichier = self.saisie_texte("fichier_son_" + genre, "Choisir un fichier .wav")
            zone = self.avec_boutons(fichier, bouton(
                "Parcourir", lambda f=fichier: self.parcourir(f, "Son WAV (*.wav)")))
            zone.setContentsMargins(0, 0, 0, 12)
            s.addWidget(zone)

            def montrer(*_, z=zone, x=liste):
                z.setVisible(x.currentData() == sons.PERSONNEL)
            liste.currentIndexChanged.connect(montrer)
            montrer()
        self.ligne(s, "Répétitions pour une urgence",
                   self.champ("repetitions_urgence", Nombre(int(c["repetitions_urgence"]), 1, 20, " fois")))
        self.erreur_son = libelle()
        self.erreur_son.setStyleSheet(f"color: {ROUGE};")
        self.erreur_son.hide()
        s.addWidget(self.erreur_son)
        v.addWidget(cadre)
        v.addStretch()

    def page_securite(self):
        v = self.page("securite", "Sécurité", "Accès à cette configuration et protection des mots de passe.")
        existe = bool(self.config["mot_de_passe_parametres"])
        cadre, s = self.section("Accès à la configuration")
        self.protege = Interrupteur(existe)
        self.ligne(s, "Demander un mot de passe", self.protege, "Évite les modifications par erreur")
        self.zone_mdp, z = QWidget(), None
        self.zone_mdp.setObjectName("fond")
        z = QVBoxLayout(self.zone_mdp)
        z.setContentsMargins(0, 0, 0, 0)
        z.setSpacing(0)
        self.mdp, self.mdp2 = (QLineEdit(echoMode=QLineEdit.Password) for _ in range(2))
        if existe:
            self.mdp.setPlaceholderText("Vide : garder l'actuel")
        self.ligne(z, "Nouveau mot de passe", self.mdp)
        self.ligne(z, "Confirmer", self.mdp2)
        s.addWidget(self.zone_mdp)
        self.zone_mdp.setVisible(existe)
        self.protege.toggled.connect(self.zone_mdp.setVisible)
        for w in (self.mdp, self.mdp2):
            w.textChanged.connect(lambda *_: self.verifier())
        self.protege.toggled.connect(lambda *_: self.verifier())
        v.addWidget(cadre)
        cadre, s = self.section("Mots de passe enregistrés")
        s.setContentsMargins(20, 6, 20, 16)
        s.addWidget(libelle(
            "Le mot de passe de la base et le jeton sont chiffrés avec votre compte Windows. Sur un autre compte "
            "ou un autre ordinateur, il faudra les saisir à nouveau." if sys.platform == "win32" else
            "Le chiffrement n'est disponible que sous Windows.", "doux"))
        v.addWidget(cadre)
        v.addStretch()

    # ---- comportement ----------------------------------------------------
    def changer_source(self, cle):
        for nom, cadre in self.reglages.items():
            cadre.setVisible(nom == cle)
        self.verifier()

    def parcourir(self, champ, filtre):
        chemin, _ = QFileDialog.getOpenFileName(self, "Choisir un fichier", "", filtre)
        if chemin:
            champ.setText(chemin)

    def saisie(self):
        nouveau = dict(self.config)
        for cle, w in self.champs.items():
            if isinstance(w, Liste):
                nouveau[cle] = w.currentData()
            elif isinstance(w, Interrupteur):
                nouveau[cle] = w.isChecked()
            elif isinstance(w, Nombre):
                nouveau[cle] = w.champ.value()
            elif isinstance(w, QSlider):
                nouveau[cle] = w.value()
            elif isinstance(w, QPlainTextEdit):
                nouveau[cle] = w.toPlainText()
            else:
                nouveau[cle] = w.text()
        nouveau["source"] = next((k for k, w in self.choix.items() if w.isChecked()), self.config["source"])
        nouveau["colonnes"] = {k: w.text().strip() for k, w in self.colonnes.items()}
        for cle in ("dicom_aet", "dicom_console_aet", "dicom_console_ip"):
            nouveau[cle] = nouveau[cle].strip().upper()
        return nouveau

    def verifier(self):
        """Met à jour les résumés du menu et signale les changements non enregistrés."""
        if not hasattr(self, "initial"):
            return
        n = self.saisie()
        if self.config_testee is not None and self.reglages_source(n) != self.config_testee:
            self.oublier_test()
        serveur = {"mysql": "MySQL", "postgresql": "PostgreSQL", "sqlserver": "SQL Server"}.get(n["bd_type"], "Base")
        source = {"base": f"{serveur}, {n['bd_serveur'] or 'serveur à définir'}", "csv": n["fichier"] or "Fichier à définir",
                  "api": n["url"] or "Adresse à définir"}[n["source"]]
        absentes = sum(not n["colonnes"][x] for x in ("id", "nom", "prenom"))
        ecran, son = n["notifications"], n["son"]
        resumes = (source, f"{absentes} à compléter" if absentes else "Complète",
                   f"{n['service'] or 'Service'}, {n['salle'].strip() or 'toutes les salles'}",
                   f"{n['dicom_aet'] or 'AE Title à définir'}, port {n['dicom_port'] or '?'}" if n["dicom_actif"]
                   else "Désactivé",
                   "Écran et son" if ecran and son else "Écran seul" if ecran else "Désactivées",
                   "Protégé" if self.protege.isChecked() else "Sans mot de passe")
        for i, resume in enumerate(resumes):
            element = self.navigation.item(i)
            nom, titre, _ = element.data(Qt.UserRole)
            element.setData(Qt.UserRole, (nom, titre, resume))
        self.niveau.setText(f"{n['volume']} %")
        faible = son and n["volume"] < 20
        self.alerte_volume.setText("Volume très faible : une urgence peut passer inaperçue." if faible else "")
        self.alerte_volume.setVisible(faible)
        modifie = (n != self.initial or bool(self.mdp.text())
                   or self.protege.isChecked() != bool(self.config["mot_de_passe_parametres"]))
        self.avertir("Modifications non enregistrées" if modifie else "", AMBRE)

    @staticmethod
    def reglages_source(n):
        cles = ("source", "fichier", "separateur", "url", "jeton", "colonnes", "salle", "colonne_salle")
        return {k: v for k, v in n.items() if k in cles or k.startswith("bd_")}

    def oublier_test(self):
        """Un résultat de test ne vaut que pour les réglages testés."""
        self.config_testee = None
        self.numero_test += 1
        self.bouton_test.setEnabled(True)
        self.apercu.hide()
        self.resultat.setStyleSheet("")
        self.resultat.setText("Réglages modifiés : testez à nouveau la connexion.")

    def avertir(self, message, couleur):
        self.avis.setStyleSheet(f"color: {couleur}; font-weight: 600;")
        self.avis.setText(message)

    def montrer_etat(self):
        self.montrer_dicom()
        message, couleur = self.fenetre.etat_connexion()
        self.etat.setStyleSheet(f"color: {couleur}; font-weight: 600;")
        self.etat.setText(message)

    def ecouter(self, genre):
        n = self.saisie()
        erreur = sons.jouer(n["son_" + genre], n["fichier_son_" + genre], n["volume"])
        self.erreur_son.setText(f"Son impossible à lire : {erreur}" if erreur else "")
        self.erreur_son.setVisible(bool(erreur))

    def tester(self):
        self.numero_test += 1
        numero, config = self.numero_test, self.saisie()
        self.config_testee = self.reglages_source(config)
        self.bouton_test.setEnabled(False)
        self.apercu.hide()
        self.resultat.setStyleSheet("")
        self.resultat.setText("Connexion en cours…")

        def lire():
            resultat, erreur = None, None
            try:
                lignes = base.lire_lignes(config)
                presentes = list(lignes[0]) if lignes else []
                manque = [config["colonnes"][x] for x in ("id", "nom", "prenom")
                          if lignes and config["colonnes"][x] not in presentes]
                if manque:
                    raise ValueError(f"colonnes introuvables : {', '.join(manque)}.\n"
                                     f"Colonnes reçues : {', '.join(map(str, presentes))}")
                sans_salle = bool(lignes and config["salle"].strip() and config["colonne_salle"] not in presentes)
                resultat = (list(base.lire_patients(config).values()), sans_salle)
            except Exception as e:  # affichée dans la page
                erreur = e
            try:
                self.teste.emit(numero, resultat, erreur)
            except RuntimeError:
                pass  # fenêtre fermée pendant le test

        threading.Thread(target=lire, daemon=True).start()

    def montrer_test(self, numero, resultat, erreur):
        if numero != self.numero_test:
            return
        self.bouton_test.setEnabled(True)
        if erreur is not None:
            self.resultat.setStyleSheet(f"color: {ROUGE}; font-size: 14px;")
            self.resultat.setText(f"Échec de la connexion\n{erreur}")
            return
        patients, sans_salle = resultat
        self.resultat.setStyleSheet(f"color: {AMBRE if sans_salle or not patients else VERT}; font-size: 14px; font-weight: 600;")
        self.resultat.setText(
            "Connexion réussie, mais la colonne de la salle est absente : ce poste n'affichera aucun patient."
            if sans_salle else f"Connexion réussie, {len(patients)} examens reçus" if patients
            else "Connexion réussie, mais la liste est vide")
        while self.grille.count():
            self.grille.takeAt(0).widget().deleteLater()
        for j, titre in enumerate(("Identifiant", "Nom", "Prénom", "Naissance", "Examen")):
            self.grille.addWidget(libelle(titre, "doux", False), 0, j)
            for i, p in enumerate(patients[:3]):
                self.grille.addWidget(libelle(p[base.CHAMPS[j]] or "–", "", False), i + 1, j)
        self.apercu.setVisible(bool(patients))

    def enregistrer(self):
        n = self.saisie()
        if not self.protege.isChecked():
            n["mot_de_passe_parametres"] = ""
        elif self.mdp.text() or self.mdp2.text() or not self.config["mot_de_passe_parametres"]:
            if not self.mdp.text() or self.mdp.text() != self.mdp2.text():
                self.navigation.setCurrentRow(5)
                self.avertir("Saisissez un mot de passe" if not self.mdp.text()
                             else "Les deux mots de passe sont différents", ROUGE)
                return
            n["mot_de_passe_parametres"] = securite.hacher(self.mdp.text())
        if n["dicom_actif"]:
            probleme = ("Indiquez l'AE Title du serveur" if not n["dicom_aet"]
                        else "Indiquez le port du serveur" if not n["dicom_port"]
                        else "Indiquez l'AE Title ou l'IP de la console à accepter"
                        if n["dicom_restreindre"] and not (n["dicom_console_aet"] or n["dicom_console_ip"]) else "")
            if probleme:
                self.navigation.setCurrentRow(3)
                self.avertir(probleme, ROUGE)
                return
        if not all(n["colonnes"][x] for x in ("id", "nom", "prenom")):
            self.navigation.setCurrentRow(1)
            self.avertir("Complétez les colonnes obligatoires", ROUGE)
            return
        try:
            self.fenetre.changer_config(n)
        except OSError as erreur:
            self.avertir(f"Enregistrement impossible : {erreur}", ROUGE)
            return
        self.accept()
