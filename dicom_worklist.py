"""Serveur DICOM Modality Worklist (option) : les consoles interrogent ce poste et reçoivent la liste."""
import fnmatch
import hashlib
import logging
import socket
import threading
from datetime import date, datetime

try:
    from pydicom.dataset import Dataset
    from pydicom.uid import generate_uid
    from pynetdicom import AE, evt
    from pynetdicom.sop_class import ModalityWorklistInformationFind, Verification
    DISPONIBLE = True
    logging.getLogger("pynetdicom").setLevel(logging.WARNING)
except ImportError:
    DISPONIBLE = False

MANQUANT = "module manquant : python -m pip install pynetdicom"
MODALITES = [("CR", "CR, radiographie numérisée"), ("DX", "DX, radiographie numérique"), ("CT", "CT, scanner"),
             ("MR", "MR, IRM"), ("US", "US, échographie"), ("MG", "MG, mammographie"), ("RF", "RF, radioscopie"),
             ("XA", "XA, angiographie"), ("NM", "NM, médecine nucléaire"), ("PT", "PT, TEP")]
CARACTERES = [("ISO_IR 100", "Latin-1 (ISO_IR 100), le plus compatible"), ("ISO_IR 192", "UTF-8 (ISO_IR 192)")]


def adresses_locales():
    """Adresses IPv4 de ce poste, pour les déclarer dans la console."""
    adresses = set()
    try:
        adresses.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # aucun paquet n'est envoyé
            adresses.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(a for a in adresses if not a.startswith("127."))


def date_dicom(texte):
    for forme in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(texte)[:10], forme).strftime("%Y%m%d")
        except ValueError:
            continue
    return ""


def numero(p):
    """Numéro d'accession stable pour un examen (16 caractères au plus)."""
    return "W" + hashlib.sha1(f"{p['id']}|{p['examen']}".encode()).hexdigest()[:12].upper()


def fiche_dicom(p, config):
    jour = date.today().strftime("%Y%m%d")
    ds = Dataset()
    ds.SpecificCharacterSet = config["dicom_caracteres"]
    ds.PatientName = f"{p['nom']}^{p['prenom']}"
    ds.PatientID = p["id"]
    ds.PatientBirthDate = date_dicom(p["naissance"])
    ds.PatientSex = ""
    ds.AccessionNumber = numero(p)
    ds.RequestedProcedureID = numero(p)
    ds.RequestedProcedureDescription = p["examen"][:64]
    ds.RequestedProcedurePriority = "STAT" if p["urgent"] else "ROUTINE"
    ds.StudyInstanceUID = generate_uid(entropy_srcs=[p["id"], p["examen"], jour])  # identique à chaque demande
    etape = Dataset()
    etape.Modality = config["dicom_modalite"]
    etape.ScheduledStationAETitle = config["dicom_console_aet"]
    etape.ScheduledProcedureStepStartDate = jour
    etape.ScheduledProcedureStepStartTime = ""
    etape.ScheduledProcedureStepDescription = p["examen"][:64]
    etape.ScheduledProcedureStepID = numero(p)
    ds.ScheduledProcedureStepSequence = [etape]
    return ds


def _texte_correspond(filtre, valeur):
    filtre = str(filtre or "").strip()
    return not filtre or filtre == "*" or fnmatch.fnmatchcase(str(valeur).upper(), filtre.upper())


def _date_correspond(filtre, valeur):
    filtre = str(filtre or "").strip()
    if not filtre:
        return True
    if "-" in filtre:
        debut, fin = filtre.split("-", 1)
        return (not debut or valeur >= debut) and (not fin or valeur <= fin)
    return valeur == filtre


def correspond(requete, ds):
    for cle in ("PatientID", "AccessionNumber", "PatientName"):
        if cle in requete and not _texte_correspond(requete[cle].value, ds[cle].value):
            return False
    demande = requete.get("ScheduledProcedureStepSequence")
    if demande:
        etape, filtre = ds.ScheduledProcedureStepSequence[0], demande[0]
        for cle in ("Modality", "ScheduledStationAETitle"):
            if cle in filtre and etape[cle].value and not _texte_correspond(filtre[cle].value, etape[cle].value):
                return False
        if "ScheduledProcedureStepStartDate" in filtre and not _date_correspond(
                filtre.ScheduledProcedureStepStartDate, etape.ScheduledProcedureStepStartDate):
            return False
    return True


def reponse(requete, ds):
    """Ne renvoie que les attributs demandés par la console."""
    r = Dataset()
    r.SpecificCharacterSet = ds.SpecificCharacterSet
    for element in requete:
        if element.keyword == "SpecificCharacterSet":
            continue
        if element.keyword == "ScheduledProcedureStepSequence":
            source = ds.ScheduledProcedureStepSequence[0]
            demande = element.value[0] if element.value else Dataset()
            etape = Dataset()
            for sous in (demande if len(demande) else source):
                if sous.tag in source:
                    etape.add(source[sous.tag])
                else:
                    etape.add_new(sous.tag, sous.VR, [] if sous.VR == "SQ" else None)
            r.ScheduledProcedureStepSequence = [etape]
        elif element.tag in ds:
            r.add(ds[element.tag])
        else:
            r.add_new(element.tag, element.VR, [] if element.VR == "SQ" else None)
    return r


class Serveur:
    """Serveur worklist en arrière-plan. `patients` est remplacé par l'interface à chaque mise à jour."""

    def __init__(self):
        self.serveur, self.config, self.patients = None, None, []
        self.erreur, self.derniere = None, None
        self.verrou = threading.Lock()

    @property
    def actif(self):
        return self.serveur is not None

    def demarrer(self, config):
        self.arreter()
        self.config, self.erreur, self.derniere = dict(config), None, None
        if not config["dicom_actif"]:
            return
        if not DISPONIBLE:
            self.erreur = MANQUANT
            return
        ae = AE(ae_title=config["dicom_aet"])
        ae.add_supported_context(ModalityWorklistInformationFind)
        ae.add_supported_context(Verification)
        if config["dicom_restreindre"] and config["dicom_console_aet"]:
            ae.require_calling_aet = [config["dicom_console_aet"]]
        gestion = [(evt.EVT_C_FIND, self.chercher), (evt.EVT_C_ECHO, self.repondre_echo)]
        try:
            self.serveur = ae.start_server((config["dicom_ip"], int(config["dicom_port"])), block=False,
                                           evt_handlers=gestion)
        except (OSError, ValueError) as erreur:
            self.erreur = f"port {config['dicom_port']} indisponible : {erreur}"

    def arreter(self):
        if self.serveur is not None:
            self.serveur.shutdown()
            self.serveur = None

    def autorise(self, event):
        c = self.config
        adresse = event.assoc.requestor.address
        return (not (c["dicom_restreindre"] and c["dicom_console_ip"]) or adresse == c["dicom_console_ip"]
                or adresse in ("127.0.0.1", "::1"))  # ce poste peut toujours se tester

    def repondre_echo(self, event):
        return 0x0000 if self.autorise(event) else 0x0122

    def chercher(self, event):
        demandeur = event.assoc.requestor
        if not self.autorise(event):
            yield 0xC000, None
            return
        requete, envoyes = event.identifier, 0
        for p in list(self.patients):
            if event.is_cancelled:
                yield 0xFE00, None
                return
            ds = fiche_dicom(p, self.config)
            if correspond(requete, ds):
                envoyes += 1
                yield 0xFF00, reponse(requete, ds)
        with self.verrou:
            self.derniere = (datetime.now().strftime("%H:%M:%S"), demandeur.ae_title, demandeur.address, envoyes)


def echo(aet_local, aet_distant, ip, port, delai=8):
    """Vérifie qu'un appareil DICOM répond (C-ECHO). Lève ValueError sinon."""
    if not DISPONIBLE:
        raise ValueError(MANQUANT)
    ae = AE(ae_title=aet_local or "WORKLIST")
    ae.add_requested_context(Verification)
    ae.acse_timeout = ae.network_timeout = ae.connection_timeout = delai
    assoc = ae.associate(ip, int(port), ae_title=aet_distant or "ANY-SCP")
    if not assoc.is_established:
        raise ValueError("pas de réponse ou association refusée (vérifiez IP, port et AE Title)")
    try:
        statut = assoc.send_c_echo()
    finally:
        assoc.release()
    if not statut or statut.Status != 0:
        raise ValueError("l'appareil a refusé le test")
