"""Style commun : couleurs, icônes et contrôles."""
from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QCheckBox, QFrame, QLabel, QListWidget, QListWidgetItem, QPushButton, QStyle,
                               QStyledItemDelegate)

ACCENT, TEXTE, DOUX, LIGNE = "#4cc2e0", "#e9eff4", "#93a4b3", "#27333e"
VERT, AMBRE, ROUGE = "#5fd08a", "#f0b849", "#ff7b7b"

STYLE = f"""
* {{ font-family: 'Segoe UI', 'Inter'; font-size: 14px; }}
QDialog, #racine {{ background: #0f151b; }}
QCheckBox {{ color: {TEXTE}; }}
QToolTip {{ background: #1a242d; color: {TEXTE}; border: 1px solid #364552; padding: 6px; }}
#menu {{ background: #121920; border-right: 1px solid {LIGNE}; }}
#menu #navigation {{ border-right: none; }}
#fiche {{ background: #141c23; border-left: 1px solid {LIGNE}; }}
#patient {{ font-size: 22px; font-weight: 600; }}
#valeur {{ font-size: 16px; font-weight: 600; }}
#grand {{ font-size: 21px; font-weight: 600; }}
#bandeau {{ background: #8f2429; color: white; border-radius: 6px; padding: 12px 16px; font-size: 15px; font-weight: 600; }}
#homonyme {{ background: #33290f; color: {AMBRE}; border: 1px solid #6d5620; border-radius: 6px; padding: 10px 12px; font-weight: 600; }}
#entete_homonyme {{ background: #33290f; border-bottom: 1px solid #6d5620; }}
QPushButton#outil {{ text-align: left; background: transparent; border: 1px solid transparent; padding: 11px 14px; }}
QPushButton#outil:hover {{ background: #1a242d; }}
QPushButton#outil:focus {{ border-color: {ACCENT}; }}
QTableWidget {{ background: #161f27; color: {TEXTE}; border: 1px solid {LIGNE}; border-radius: 8px; outline: 0;
    selection-background-color: #1a3640; selection-color: {TEXTE}; }}
QTableWidget::item {{ padding: 0 12px; border-bottom: 1px solid {LIGNE}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: #161f27; color: {DOUX}; border: none; border-bottom: 1px solid #364552;
    padding: 12px; font-size: 13px; font-weight: 600; }}
QProgressBar {{ background: #22303a; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; margin: 0 14px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QLabel {{ background: transparent; color: {TEXTE}; }}
#entete {{ background: #141c23; border-bottom: 1px solid {LIGNE}; }}
#pied {{ background: #141c23; border-top: 1px solid {LIGNE}; }}
#produit {{ font-size: 18px; font-weight: 600; }}
#page_titre {{ font-size: 22px; font-weight: 600; }}
#section_titre {{ font-size: 15px; font-weight: 600; }}
#doux {{ color: {DOUX}; font-size: 13px; }}
#etiquette {{ font-size: 14px; font-weight: 600; }}
#section {{ background: #161f27; border: 1px solid {LIGNE}; border-radius: 8px; }}
#trait {{ background: {LIGNE}; border: none; }}
#navigation {{ background: #121920; border: none; border-right: 1px solid {LIGNE}; padding: 12px 0; outline: 0; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background: #0f151b; color: {TEXTE}; border: 1px solid #364552;
    border-radius: 6px; padding: 9px 11px; min-height: 20px; selection-background-color: #1f6f86; }}
QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover {{ border-color: #4d6070; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QPlainTextEdit {{ font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 13px; }}
QComboBox::drop-down {{ border: none; width: 34px; }}
QComboBox::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{ background: #1a242d; color: {TEXTE}; border: 1px solid #364552; padding: 4px;
    selection-background-color: #1d4654; outline: 0; }}
QPushButton {{ background: #1e2932; color: {TEXTE}; border: 1px solid #364552; border-radius: 6px;
    padding: 10px 18px; font-weight: 600; }}
QPushButton:hover {{ background: #263440; border-color: #4d6070; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #64727e; background: #182129; }}
QPushButton#valider {{ background: {ACCENT}; color: #06222b; border: 1px solid {ACCENT}; padding: 10px 26px; }}
QPushButton#valider:hover {{ background: #74d3ec; }}
QPushButton#valider:disabled {{ background: #1f3a44; color: #6d8792; border-color: #1f3a44; }}
QPushButton#pas {{ padding: 0; font-size: 18px; min-width: 40px; max-width: 40px; min-height: 38px; }}
QSpinBox {{ background: #0f151b; color: {TEXTE}; border: 1px solid #364552; border-radius: 6px; padding: 0;
    min-height: 38px; max-height: 38px; }}
QSpinBox:focus {{ border-color: {ACCENT}; }}
QPushButton#choix {{ background: #161f27; border: 1px solid {LIGNE}; border-radius: 8px; padding: 0; }}
QPushButton#choix:hover {{ border-color: #4d6070; }}
QPushButton#choix:focus {{ border-color: {ACCENT}; }}
QPushButton#choix:checked {{ background: #15303a; border: 2px solid {ACCENT}; }}
QScrollArea, #fond {{ background: transparent; border: none; }}
QSlider {{ min-height: 28px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #364552; border-radius: 3px; min-height: 36px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 6px; background: #2a3843; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {TEXTE}; width: 20px; height: 20px; margin: -7px 0; border-radius: 10px; }}
"""

ICONES = {
    "dicom": '<rect x="8.5" y="3" width="7" height="5.5" rx="1.2"/><rect x="2.5" y="15.5" width="7" height="5.5" rx="1.2"/><rect x="14.5" y="15.5" width="7" height="5.5" rx="1.2"/><path d="M12 8.5V12M6 15.5V12h12v3.5"/>',
    "attente": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.2 2"/>',
    "urgent": '<path d="M12 4L21 19.5H3z"/><path d="M12 10v4.5M12 17v.1"/>',
    "fait": '<circle cx="12" cy="12" r="8.5"/><path d="M8.3 12.2l2.6 2.6 4.8-5.2"/>',
    "tous": '<path d="M8.5 6.5H20M8.5 12H20M8.5 17.5H20M4 6.5h.1M4 12h.1M4 17.5h.1"/>',
    "historique": '<path d="M4 12a8 8 0 1 0 2.5-5.8L4 8.5"/><path d="M4 4v4.5h4.5M12 8v4.3l3 1.8"/>',
    "exporter": '<path d="M12 4v11M7.8 11L12 15.2 16.2 11M4.5 19.5h15"/>',
    "reglages": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "jour": '<rect x="4" y="5.5" width="16" height="14.5" rx="1.8"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
    "type": '<path d="M5 19.5V11M12 19.5V5M19 19.5v-6"/>',
    "cadenas": '<rect x="5" y="10.5" width="14" height="10" rx="1.8"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3M12 14.5v2.2"/>',
    "source": '<ellipse cx="12" cy="5.5" rx="7.5" ry="2.8"/><path d="M4.5 5.5v13c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8v-13"/><path d="M4.5 12c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8"/>',
    "colonnes": '<rect x="3.5" y="4.5" width="17" height="15" rx="1.8"/><path d="M3.5 9.5h17M9.2 9.5v10M14.8 9.5v10"/>',
    "poste": '<rect x="3" y="4" width="18" height="12.5" rx="1.8"/><path d="M8.5 20.5h7M12 16.5v4"/><path d="M6.5 10.5h3l1.5-3 2 5.5 1.5-2.5h3"/>',
    "alertes": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2H4.4z"/><path d="M10 21h4"/>',
    "securite": '<path d="M12 3l7.5 2.8v5.4c0 4.6-3.1 8.2-7.5 9.8-4.4-1.6-7.5-5.2-7.5-9.8V5.8z"/><path d="M8.8 12l2.3 2.3 4.2-4.4"/>',
    "csv": '<path d="M6 3h8l4.5 4.5V21H6z"/><path d="M14 3v4.5h4.5M9 12.5h6.5M9 16.5h6.5"/>',
    "api": '<path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5M13.5 5l-3 14"/>',
}


def icone(nom, couleur, taille=24):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{couleur}" '
           f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{ICONES[nom]}</svg>')
    image = QPixmap(taille * 2, taille * 2)
    image.fill(Qt.transparent)
    p = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    image.setDevicePixelRatio(2)
    return image


def libelle(contenu="", nom="", retour=True):
    w = QLabel(contenu)
    w.setObjectName(nom)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(retour)
    return w


def bouton(titre, action, nom=""):
    b = QPushButton(titre)
    b.setObjectName(nom)
    b.setAutoDefault(False)
    b.clicked.connect(lambda *_: action())
    return b


def trait():
    w = QFrame()
    w.setObjectName("trait")
    w.setFixedHeight(1)
    return w


def menu(largeur=240):
    w = QListWidget()
    w.setObjectName("navigation")
    w.setFixedWidth(largeur)
    w.setMouseTracking(True)
    w.setItemDelegate(Rubriques(w))
    return w


def rubrique(liste, *donnees):
    """Ajoute (icône, titre, résumé[, nombre, couleur]) au menu."""
    element = QListWidgetItem()
    element.setData(Qt.UserRole, donnees)
    element.setData(Qt.AccessibleTextRole, donnees[1])
    liste.addItem(element)


def bouton_icone(nom, titre, action):
    b = bouton("  " + titre, action, "outil")
    b.setIcon(QIcon(icone(nom, DOUX)))
    b.setIconSize(QSize(22, 22))
    return b


class Interrupteur(QCheckBox):
    def __init__(self, actif):
        super().__init__()
        self.setChecked(actif)
        self.setFixedSize(52, 30)
        self.setCursor(Qt.PointingHandCursor)

    def hitButton(self, _):
        return True

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(TEXTE if self.hasFocus() else ACCENT if self.isChecked() else "#5a6b79"), 1.4))
        p.setBrush(QColor(ACCENT if self.isChecked() else "#22303a"))
        p.drawRoundedRect(QRectF(1, 2, 50, 26), 13, 13)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#06222b" if self.isChecked() else "#b4c1cc"))
        p.drawEllipse(QRectF(28 if self.isChecked() else 6, 6, 18, 18))


class Rubriques(QStyledItemDelegate):
    """Menu : icône, titre et réglage actuel."""

    def sizeHint(self, *_):
        return QSize(230, 64)

    def paint(self, p, option, index):
        r, actif = option.rect, bool(option.state & QStyle.State_Selected)
        nom, titre, resume, *compteur = index.data(Qt.UserRole)
        p.save()
        if actif or option.state & QStyle.State_MouseOver:
            p.fillRect(r, QColor("#1a2a34" if actif else "#17212a"))
        if actif:
            p.fillRect(r.left(), r.top(), 3, r.height(), QColor(ACCENT))
        p.drawPixmap(r.left() + 20, r.center().y() - 11, icone(nom, ACCENT if actif else DOUX, 24))
        police = QFont(option.font)
        police.setPixelSize(14)
        police.setWeight(QFont.DemiBold)
        p.setFont(police)
        p.setPen(QColor(TEXTE if actif else "#c4d0da"))
        p.drawText(r.left() + 58, r.top() + (11 if resume else 21), r.width() - 68, 22, Qt.AlignVCenter, titre)
        if compteur:
            nombre, couleur = compteur
            police.setPixelSize(20)
            p.setFont(police)
            p.setPen(QColor(couleur))
            p.drawText(r.adjusted(0, 0, -18, 0), Qt.AlignVCenter | Qt.AlignRight, str(nombre))
        police.setPixelSize(12)
        police.setWeight(QFont.Normal)
        p.setFont(police)
        p.setPen(QColor(DOUX))
        p.drawText(r.left() + 58, r.top() + 32, r.width() - 68, 20, Qt.AlignVCenter,
                   p.fontMetrics().elidedText(resume, Qt.ElideRight, r.width() - 68))
        p.restore()
