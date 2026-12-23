"""Liste de travail patients, à côté de la console (ce n'est pas une worklist DICOM).

Source réglable dans Paramètres : fichier CSV, API JSON ou base de données (lecture seule).
"""
import csv
import json
import os
import sys
import threading
import tkinter as tk
import urllib.request
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

import securite

DOSSIER = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
CONFIG = os.path.join(DOSSIER, "config.json")
ETAT = os.path.join(DOSSIER, "etat.json")
CHAMPS = ("id", "nom", "prenom", "naissance", "examen")


PAQUETS = {"mysql": "pymysql", "postgresql": "psycopg2-binary", "sqlserver": "pyodbc"}
DEFAUTS = {
    "service": "Radiologie", "source": "csv", "fichier": "patients.csv", "separateur": ";",
    "url": "", "jeton": "", "colonne_urgence": "urgence", "colonne_salle": "salle", "salle": "", "mot_de_passe_parametres": "",
    "son_normal": "Carillon", "son_urgent": "Alarme", "fichier_son_normal": "", "fichier_son_urgent": "",
    "volume": 80, "repetitions_urgence": 3,
    "bd_type": "mysql", "bd_serveur": "", "bd_port": "", "bd_nom": "", "bd_utilisateur": "",
    "bd_mot_de_passe": "",
    "bd_requete": "SELECT id, nom, prenom, naissance, examen FROM ma_vue_worklist", "intervalle": 5, "notifications": True, "son": True, "duree": 10,
    "format_nom": "{nom} {prenom}", "toujours_devant": False,
    "dicom_actif": False, "dicom_aet": "WORKLIST", "dicom_ip": "0.0.0.0", "dicom_port": "104",
    "dicom_modalite": "CR", "dicom_caracteres": "ISO_IR 100", "dicom_console_aet": "", "dicom_console_ip": "",
    "dicom_console_port": "104", "dicom_restreindre": False,
    "colonnes": {c: c for c in CHAMPS},
}


def charger_config():
    config = json.loads(json.dumps(DEFAUTS))
    try:
        with open(CONFIG, encoding="utf-8") as f:
            lu = json.load(f)
        config["colonnes"].update(lu.pop("colonnes", {}))
        config.update(lu)
    except FileNotFoundError:
        pass
    for cle in ("jeton", "bd_mot_de_passe"):
        config[cle] = securite.dechiffrer(config[cle])
    return config


def lire_base(config):
    requete = config["bd_requete"].strip().rstrip(";")
    if not requete.lower().startswith("select") or ";" in requete:
        raise ValueError("seule une requête SELECT est autorisée")
    genre, serveur, port = config["bd_type"], config["bd_serveur"], config["bd_port"].strip()
    commun = {"user": config["bd_utilisateur"], "password": config["bd_mot_de_passe"]}
    try:
        if genre == "mysql":
            import pymysql
            connexion = pymysql.connect(host=serveur, port=int(port or 3306), database=config["bd_nom"],
                                        charset="utf8mb4", connect_timeout=8, read_timeout=15, **commun)
        elif genre == "postgresql":
            import psycopg2
            connexion = psycopg2.connect(host=serveur, port=int(port or 5432), dbname=config["bd_nom"],
                                         connect_timeout=8, **commun)
        else:
            import pyodbc

            def proteger(x):
                return "{" + str(x).replace("}", "}}") + "}"

            connexion = pyodbc.connect(
                "DRIVER={ODBC Driver 17 for SQL Server};"
                f"SERVER={proteger(serveur + ',' + (port or '1433'))};DATABASE={proteger(config['bd_nom'])};"
                f"UID={proteger(commun['user'])};PWD={proteger(commun['password'])}", timeout=8)
    except ImportError as erreur:
        raise ValueError(f"module manquant : pip install {PAQUETS[genre]}") from erreur
    try:
        curseur = connexion.cursor()
        curseur.execute(requete)
        noms = [d[0] for d in curseur.description]
        return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]
    finally:
        connexion.close()


def lire_lignes(config):
    if config["source"] == "base":
        return lire_base(config)
    if config["source"] == "api":
        requete = urllib.request.Request(config["url"], headers={"Accept": "application/json"})
        if config["jeton"]:
            requete.add_header("Authorization", "Bearer " + config["jeton"])
        with urllib.request.urlopen(requete, timeout=10) as reponse:
            lignes = json.load(reponse)
        if not isinstance(lignes, list) or not all(isinstance(x, dict) for x in lignes):
            raise ValueError("l'API doit renvoyer une liste JSON de patients")
        return lignes
    chemin = os.path.join(DOSSIER, config["fichier"])
    for encodage in ("utf-8-sig", "cp1256"):
        try:
            with open(chemin, encoding=encodage, newline="") as f:
                return list(csv.DictReader(f, delimiter=config["separateur"]))
        except UnicodeDecodeError:
            continue
    raise ValueError("encodage du fichier non reconnu")


def lire_patients(config):
    """Retourne {clé: patient}. La clé distingue deux examens du même patient."""
    lignes = lire_lignes(config)
    colonnes = config["colonnes"]
    if lignes and not all(colonnes[c] in lignes[0] for c in ("id", "nom", "prenom")):
        raise ValueError("colonnes introuvables, vérifiez Paramètres")
    patients = {}
    for ligne in lignes:
        p = {c: str(ligne.get(colonnes[c]) or "").strip() for c in CHAMPS}
        if p["id"]:
            valeur = str(ligne.get(config["colonne_urgence"]) or "").strip().lower()
            p["urgent"] = valeur in ("1", "oui", "true", "urgent", "urgence")
            p["salle"] = str(ligne.get(config["colonne_salle"]) or "").strip()
            patients[f"{p['id']}|{p['examen']}"] = p
    return patients


FOND, PANNEAU, CHAMP, TEXTE = "#0f141a", "#1a222c", "#0b0f14", "#e6edf3"
GRIS, BLEU, VERT, ROUGE = "#8b98a5", "#1f6feb", "#3fb950", "#ff6b6b"
POLICE = "Segoe UI"


def appliquer_style(racine):
    racine.configure(background=FOND)
    st = ttk.Style(racine)
    st.theme_use("clam")
    st.configure(".", background=FOND, foreground=TEXTE, fieldbackground=CHAMP, font=(POLICE, 11),
                 bordercolor="#2d3845", lightcolor=PANNEAU, darkcolor=PANNEAU, insertcolor=TEXTE,
                 troughcolor=CHAMP, arrowcolor=TEXTE)
    for nom in ("Barre.TFrame", "Carte.TFrame"):
        st.configure(nom, background=PANNEAU)
    for nom, couleur, taille, graisse in (("Titre", TEXTE, 18, "bold"), ("Nom", TEXTE, 20, "bold"),
                                          ("Info", TEXTE, 13, "normal"), ("Leger", GRIS, 10, "normal")):
        st.configure(nom + ".TLabel", background=PANNEAU, foreground=couleur, font=(POLICE, taille, graisse))
    st.configure("TButton", background="#2b3644", padding=(16, 10), borderwidth=0, font=(POLICE, 11, "bold"))
    st.map("TButton", background=[("active", "#3a4758")])
    st.configure("Bleu.TButton", background=BLEU, foreground="white")
    st.map("Bleu.TButton", background=[("active", "#388bfd")])
    st.configure("Treeview", background=PANNEAU, fieldbackground=PANNEAU, foreground=TEXTE,
                 rowheight=38, borderwidth=0, font=(POLICE, 12))
    st.map("Treeview", background=[("selected", BLEU)], foreground=[("selected", "white")])
    st.configure("Treeview.Heading", background=CHAMP, foreground=GRIS, padding=8, relief="flat",
                 font=(POLICE, 10, "bold"))
    st.map("Treeview.Heading", background=[("active", CHAMP)])
    st.configure("Barre.TCheckbutton", background=PANNEAU)
    st.map("TCheckbutton", background=[("active", PANNEAU)])
    st.configure("TNotebook.Tab", background=PANNEAU, foreground=GRIS, padding=(16, 8))
    st.map("TNotebook.Tab", background=[("selected", BLEU)], foreground=[("selected", "white")])
    st.map("TCombobox", fieldbackground=[("readonly", CHAMP)], foreground=[("readonly", TEXTE)])
    racine.option_add("*TCombobox*Listbox.background", CHAMP)
    racine.option_add("*TCombobox*Listbox.foreground", TEXTE)


def age(naissance):
    for forme in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            n = datetime.strptime(naissance[:10], forme).date()
        except ValueError:
            continue
        a = date.today()
        return f" ({a.year - n.year - ((a.month, a.day) < (n.month, n.day))} ans)"
    return ""


class Application(tk.Tk):
    def __init__(self):
        super().__init__()
        self.config_app = charger_config()
        self.tache = None
        self.generation = 0
        self.geometry("1100x680")
        self.minsize(960, 560)
        appliquer_style(self)
        self.patients = {}
        self.connus = None  # None = premier chargement, pas de notification
        self.faits = self.charger_etat()
        self.appliquer()

        haut = ttk.Frame(self, padding=(16, 10), style="Barre.TFrame")
        haut.pack(fill="x")
        self.titre = ttk.Label(haut, style="Titre.TLabel", text=f"LISTE DE TRAVAIL  |  {self.config_app['service']}")
        self.titre.pack(side="left")
        ttk.Button(haut, text="Paramètres", command=self.parametres).pack(side="right")
        self.horloge = ttk.Label(haut, style="Info.TLabel")
        self.horloge.pack(side="right", padx=20)

        filtre = ttk.Frame(self, padding=(16, 10))
        filtre.pack(fill="x")
        ttk.Label(filtre, text="Rechercher").pack(side="left")
        self.recherche = tk.StringVar()
        self.recherche.trace_add("write", lambda *_: self.afficher())
        champ_recherche = ttk.Entry(filtre, textvariable=self.recherche, font=(POLICE, 13))
        champ_recherche.pack(side="left", fill="x", expand=True, padx=12, ipady=4)
        ttk.Button(filtre, text="Exporter", command=self.exporter).pack(side="right", padx=(12, 0))
        self.bind("<Control-f>", lambda e: champ_recherche.focus_set())
        self.bind("<F2>", lambda e: self.copier("nom"))
        self.bind("<F3>", lambda e: self.copier("id"))
        self.bind("<F4>", lambda e: self.basculer())
        self.voir_faits = tk.BooleanVar()
        ttk.Checkbutton(filtre, text="Voir les examens faits", variable=self.voir_faits,
                        command=self.afficher).pack(side="left")

        pied = ttk.Frame(self)
        pied.pack(side="bottom", fill="x")
        self.compteurs = ttk.Label(pied, padding=(16, 6), font=(POLICE, 12, "bold"))
        self.compteurs.pack(side="right")
        self.message = ttk.Label(pied, text="", padding=(16, 6), foreground=GRIS)
        self.message.pack(side="left")

        carte = ttk.Frame(self, padding=18, style="Carte.TFrame", width=300)
        carte.pack(side="right", fill="y", padx=(0, 16))
        carte.pack_propagate(False)
        ttk.Label(carte, text="PATIENT SÉLECTIONNÉ", style="Leger.TLabel").pack(anchor="w")
        self.fiche_nom = ttk.Label(carte, style="Nom.TLabel", wraplength=260)
        self.fiche_nom.pack(anchor="w", pady=(8, 12))
        self.fiche = ttk.Label(carte, style="Info.TLabel", wraplength=260, justify="left")
        self.fiche.pack(anchor="w")
        ttk.Button(carte, text="Fait / En attente  (F4)", command=self.basculer).pack(side="bottom", fill="x")
        ttk.Button(carte, text="Copier l'ID  (F3)", command=lambda: self.copier("id")).pack(side="bottom", fill="x", pady=8)
        ttk.Button(carte, text="COPIER LE NOM  (F2)", style="Bleu.TButton",
                   command=lambda: self.copier("nom")).pack(side="bottom", fill="x")

        colonnes = CHAMPS + ("statut",)
        self.table = ttk.Treeview(self, columns=colonnes, show="headings", selectmode="browse")
        for c, titre, largeur in zip(colonnes, ("ID", "NOM", "PRÉNOM", "NÉ(E) LE", "EXAMEN", "STATUT"),
                                     (90, 130, 120, 100, 160, 100)):
            self.table.heading(c, text=titre, anchor="w")
            self.table.column(c, width=largeur, minwidth=70)
        self.table.tag_configure("fait", foreground=VERT)
        self.table.tag_configure("urgent", foreground=ROUGE)
        self.table.pack(side="left", fill="both", expand=True, padx=(16, 10))
        self.table.bind("<Double-1>", lambda e: self.copier("nom"))
        self.table.bind("<<TreeviewSelect>>", lambda e: self.montrer_fiche())

        self.battre()
        self.montrer_fiche()
        self.surveiller()

    def battre(self):
        self.horloge.config(text=datetime.now().strftime("%d/%m/%Y   %H:%M"))
        self.after(1000, self.battre)

    def montrer_fiche(self):
        selection = self.table.selection()
        p = self.patients.get(selection[0]) if selection else None
        if p:
            self.fiche_nom.config(text=f"{p['nom']}\n{p['prenom']}")
            self.fiche.config(text=f"ID : {p['id']}\n\nNé(e) le : {p['naissance']}{age(p['naissance'])}\n\nExamen : {p['examen']}"
                              + ("\n\nURGENT" if p["urgent"] else ""))
        else:
            self.fiche_nom.config(text="Aucun")
            self.fiche.config(text="Cliquez sur une ligne de la liste.")

    def charger_etat(self):
        try:
            with open(ETAT, encoding="utf-8") as f:
                etat = json.load(f)
            return set(etat["faits"]) if etat["jour"] == date.today().isoformat() else set()
        except (OSError, ValueError, KeyError):
            return set()

    def sauver_etat(self):
        with open(ETAT, "w", encoding="utf-8") as f:
            json.dump({"jour": date.today().isoformat(), "faits": sorted(self.faits)}, f)

    def appliquer(self):
        self.title(f"Liste de travail - {self.config_app['service']}")
        if hasattr(self, "titre"):
            self.titre.config(text=f"LISTE DE TRAVAIL  |  {self.config_app['service']}")
        self.attributes("-topmost", self.config_app["toujours_devant"])

    def surveiller(self):
        """Lit la source en arrière-plan pour que la fenêtre ne se fige pas."""
        self.generation += 1
        config, resultat = self.config_app, {}

        def lire():
            try:
                resultat["patients"] = lire_patients(config)
            except Exception as erreur:  # affichée à l'utilisateur
                resultat["erreur"] = erreur

        fil = threading.Thread(target=lire, daemon=True)
        fil.start()
        self.attendre(fil, resultat, self.generation)

    def attendre(self, fil, resultat, generation):
        if generation != self.generation:
            return  # lecture périmée : les paramètres ont changé
        if fil.is_alive():
            self.tache = self.after(100, self.attendre, fil, resultat, generation)
            return
        if "erreur" in resultat:
            self.message.config(text=f"ATTENTION, liste non actualisée : {resultat['erreur']}",
                                foreground=ROUGE)
        else:
            self.recevoir(resultat["patients"])
        self.tache = self.after(self.config_app["intervalle"] * 1000, self.surveiller)

    def recevoir(self, patients):
        nouveaux = [] if self.connus is None else [p for k, p in patients.items() if k not in self.connus]
        change = patients != self.patients
        self.connus = set(patients) | (self.connus or set())
        self.patients = patients
        if change or str(self.message.cget("foreground")) == ROUGE:
            self.message.config(text=f"{len(patients)} examen(s) dans la liste", foreground=GRIS)
            self.afficher()
        if nouveaux and self.config_app["notifications"]:
            self.notifier(nouveaux)

    def parametres(self):
        c = self.config_app
        fenetre = tk.Toplevel(self)
        fenetre.title("Paramètres")
        fenetre.configure(background=FOND)
        fenetre.transient(self)
        fenetre.grab_set()
        onglets = ttk.Notebook(fenetre)
        onglets.pack(fill="both", expand=True, padx=8, pady=8)
        cadre, serveur, general = (ttk.Frame(onglets, padding=12) for _ in range(3))
        for page, titre in ((cadre, "Source"), (serveur, "Serveur base de données"), (general, "Affichage")):
            onglets.add(page, text=titre)
        v = {}

        def champ(cle, titre, valeur, page=None, **options):
            cadre_ = page or cadre
            ligne = cadre_.grid_size()[1]
            ttk.Label(cadre_, text=titre).grid(row=ligne, column=0, sticky="w", pady=2)
            if isinstance(valeur, bool):
                v[cle] = tk.BooleanVar(value=valeur)
                widget = ttk.Checkbutton(cadre_, variable=v[cle])
            else:
                v[cle] = tk.StringVar(value=str(valeur))
                if "values" in options:
                    widget = ttk.Combobox(cadre_, textvariable=v[cle], state="readonly", **options)
                else:
                    widget = ttk.Entry(cadre_, textvariable=v[cle], width=42, **options)
            widget.grid(row=ligne, column=1, sticky="w", pady=2)

        champ("service", "Nom du service", c["service"])
        champ("source", "Source (csv, api ou base)", c["source"], values=("csv", "api", "base"))
        champ("fichier", "Fichier CSV", c["fichier"])

        def parcourir():
            chemin = filedialog.askopenfilename(parent=fenetre, filetypes=[("CSV", "*.csv")])
            if chemin:
                v["fichier"].set(chemin)

        ttk.Button(cadre, text="Parcourir", command=parcourir).grid(row=2, column=2, padx=4)
        champ("separateur", "Séparateur", c["separateur"], values=(";", ","))
        champ("url", "Adresse de l'API", c["url"])
        champ("jeton", "Jeton de l'API", c["jeton"], show="*")
        for nom, titre in zip(CHAMPS, ("ID", "Nom", "Prénom", "Naissance", "Examen")):
            champ("col_" + nom, f"Colonne « {titre} »", c["colonnes"][nom])
        champ("bd_type", "Type de base", c["bd_type"], serveur, values=("mysql", "postgresql", "sqlserver"))
        champ("bd_serveur", "Adresse IP du serveur", c["bd_serveur"], serveur)
        champ("bd_port", "Port (vide = par défaut)", c["bd_port"], serveur)
        champ("bd_nom", "Nom de la base", c["bd_nom"], serveur)
        champ("bd_utilisateur", "Utilisateur (lecture seule)", c["bd_utilisateur"], serveur)
        champ("bd_mot_de_passe", "Mot de passe", c["bd_mot_de_passe"], serveur, show="*")
        champ("bd_requete", "Requête SELECT", c["bd_requete"], serveur)
        champ("colonne_urgence", "Colonne « Urgence »", c["colonne_urgence"])
        champ("intervalle", "Actualiser toutes les (s)", c["intervalle"], general)
        champ("notifications", "Notifications", c["notifications"], general)
        champ("son", "Son", c["son"], general)
        champ("duree", "Durée de la notification (s)", c["duree"], general)
        champ("format_nom", "Format du nom copié", c["format_nom"], values=("{nom} {prenom}", "{nom}^{prenom}", "{prenom} {nom}", "{nom}"), page=general)
        champ("toujours_devant", "Toujours au premier plan", c["toujours_devant"], general)

        def saisie():
            nouveau = {k: x.get() for k, x in v.items() if not k.startswith("col_")}
            nouveau["colonnes"] = {n: v["col_" + n].get().strip() for n in CHAMPS}
            nouveau["intervalle"] = max(2, int(nouveau["intervalle"]))
            nouveau["duree"] = max(1, int(nouveau["duree"]))
            return nouveau

        def tester():
            try:
                nombre = len(lire_patients(saisie()))
                messagebox.showinfo("Test réussi", f"{nombre} examen(s) lu(s).", parent=fenetre)
            except Exception as erreur:
                messagebox.showerror("Échec", str(erreur), parent=fenetre)

        def enregistrer():
            try:
                nouveau = saisie()
                with open(CONFIG, "w", encoding="utf-8") as f:
                    json.dump(nouveau, f, ensure_ascii=False, indent=2)
            except (ValueError, OSError) as erreur:
                messagebox.showerror("Paramètres invalides", str(erreur), parent=fenetre)
                return
            source = ("colonne_urgence", "source", "fichier", "url", "colonnes", "separateur", "bd_type", "bd_serveur",
                      "bd_port", "bd_nom", "bd_requete")
            if any(nouveau[k] != self.config_app[k] for k in source):
                self.connus, self.patients = None, {}
                self.afficher()
            self.config_app = nouveau
            self.appliquer()
            self.message.config(text="Paramètres enregistrés", foreground=GRIS)
            if self.tache:
                self.after_cancel(self.tache)
            self.message.config(foreground=ROUGE)  # force le rafraîchissement
            self.surveiller()
            fenetre.destroy()

        boutons = ttk.Frame(fenetre, padding=8)
        boutons.pack(anchor="e")
        ttk.Button(boutons, text="Tester la source", command=tester).pack(side="left")
        ttk.Button(boutons, text="Enregistrer", command=enregistrer).pack(side="left", padx=6)
        ttk.Button(boutons, text="Annuler", command=fenetre.destroy).pack(side="left")
        return fenetre

    def afficher(self):
        selection = self.table.selection()
        self.table.delete(*self.table.get_children())
        texte = self.recherche.get().lower()
        for cle, p in sorted(self.patients.items(), key=lambda x: not x[1]["urgent"]):
            fait = cle in self.faits
            if fait and not self.voir_faits.get():
                continue
            valeurs = [p[c] for c in CHAMPS]
            if texte and texte not in " ".join(valeurs).lower():
                continue
            statut, marque = ("Fait", ("fait",)) if fait else (
                ("URGENT", ("urgent",)) if p["urgent"] else ("En attente", ()))
            self.table.insert("", "end", iid=cle, values=(*valeurs, statut), tags=marque)
        faits = sum(k in self.faits for k in self.patients)
        urgents = sum(p["urgent"] and k not in self.faits for k, p in self.patients.items())
        self.compteurs.config(text=f"En attente : {len(self.patients) - faits}     Urgents : {urgents}     Faits : {faits}")
        if selection and self.table.exists(selection[0]):
            self.table.selection_set(selection[0])
        self.montrer_fiche()

    def exporter(self):
        chemin = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                              initialfile=f"liste_{date.today().isoformat()}.csv")
        if not chemin:
            return
        try:
            with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
                sortie = csv.writer(f, delimiter=";")
                sortie.writerow(CHAMPS + ("statut",))
                for cle, p in self.patients.items():
                    sortie.writerow([p[c] for c in CHAMPS] + ["Fait" if cle in self.faits else "En attente"])
        except OSError as erreur:
            messagebox.showerror("Export impossible", str(erreur), parent=self)
        else:
            self.message.config(text=f"Liste exportée : {chemin}", foreground=GRIS)

    def choisi(self):
        selection = self.table.selection()
        if not selection:
            messagebox.showinfo("Aucun patient", "Sélectionnez d'abord un patient.")
            return None
        return selection[0]

    def copier(self, champ):
        cle = self.choisi()
        if cle:
            p = self.patients[cle]
            valeur = p["id"] if champ == "id" else self.config_app["format_nom"].format(**p)
            self.clipboard_clear()
            self.clipboard_append(valeur)
            self.message.config(text=f"Copié : {valeur} (ID {p['id']}, né(e) le {p['naissance']})",
                                foreground=GRIS)

    def basculer(self):
        cle = self.choisi()
        if cle:
            self.faits ^= {cle}
            self.sauver_etat()
            self.afficher()

    def notifier(self, nouveaux):
        if self.config_app["son"]:
            self.bell()
        fenetre = tk.Toplevel(self)
        fenetre.title("Nouveau patient")
        fenetre.configure(background=BLEU)
        fenetre.attributes("-topmost", True)
        x, y = self.winfo_screenwidth() - 400, self.winfo_screenheight() - 240
        fenetre.geometry(f"380x150+{x}+{y}")
        noms = "\n".join(("URGENT - " if p["urgent"] else "") + f"{p['nom']} {p['prenom']} - {p['examen']}" for p in nouveaux[:3])
        if len(nouveaux) > 3:
            noms += f"\n... et {len(nouveaux) - 3} autre(s)"
        tk.Label(fenetre, text="NOUVEAU PATIENT\n\n" + noms, background=BLEU, foreground="white",
                 font=(POLICE, 12, "bold"), wraplength=350).pack(expand=True, fill="both")
        fenetre.after(self.config_app["duree"] * 1000, fenetre.destroy)


if __name__ == "__main__":
    Application().mainloop()
