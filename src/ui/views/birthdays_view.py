from datetime import date, datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame, QGridLayout, QMessageBox, QLineEdit
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QColor, QFont

from src.database.connection import get_db
from src.database.models import Client
from src.ui.dialogs.client_dialog import ClientDialog
from src.ui.theme import COLORS
from src.utils.image_manager import load_pixmap_safe, create_rounded_pixmap, ImageViewerDialog
from src.utils.whatsapp import open_whatsapp_chat, open_whatsapp_birthday_message

MONTH_NAMES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
]


class BirthdaysView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self.load_birthdays()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(14)

        # Header Title
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("PAINEL DE ANIVERSARIANTES")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Fidelização e relacionamento: acompanhe os aniversários e envie mensagens com um clique via WhatsApp")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        btn_refresh = QPushButton("🔄 Atualizar")
        btn_refresh.clicked.connect(self.load_birthdays)
        header.addWidget(btn_refresh)
        main_layout.addLayout(header)

        # 3 Top Indicator KPI Cards
        kpi_layout = QHBoxLayout()
        kpi_layout.setSpacing(12)

        self.card_total = self._create_kpi_card("TOTAL NO MÊS", "0", "Clientes comemorando neste mês", COLORS['primary_hover'])
        self.card_today = self._create_kpi_card("ANIVERSARIANTES DE HOJE", "0", "Comemorando aniversário hoje", "#10b981")
        self.card_next = self._create_kpi_card("PRÓXIMO ANIVERSÁRIO", "—", "Mais próximo cronologicamente", COLORS['accent_cyan'])

        kpi_layout.addWidget(self.card_total)
        kpi_layout.addWidget(self.card_today)
        kpi_layout.addWidget(self.card_next)
        main_layout.addLayout(kpi_layout)

        # Filters Bar
        f_box = QFrame()
        f_box.setObjectName("card")
        f_box.setStyleSheet(f"background-color: {COLORS['card']}; border: 1px solid {COLORS['border']}; border-radius: 8px; padding: 10px;")
        f_layout = QHBoxLayout(f_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(12)

        f_layout.addWidget(QLabel("Mês de Consulta:"))
        self.cb_month = QComboBox()
        for idx, m_name in enumerate(MONTH_NAMES, start=1):
            self.cb_month.addItem(f"{idx:02d} - {m_name}", idx)
        
        # Default to current month
        cur_month = datetime.now().month
        self.cb_month.setCurrentIndex(cur_month - 1)
        self.cb_month.currentIndexChanged.connect(self.load_birthdays)
        f_layout.addWidget(self.cb_month)

        btn_today_month = QPushButton("📅 Mês Atual")
        btn_today_month.clicked.connect(lambda: self.cb_month.setCurrentIndex(datetime.now().month - 1))
        f_layout.addWidget(btn_today_month)

        f_layout.addWidget(QLabel("Filtrar Nome:"))
        self.txt_filter_name = QLineEdit()
        self.txt_filter_name.setPlaceholderText("Buscar aniversariante...")
        self.txt_filter_name.textChanged.connect(self.load_birthdays)
        f_layout.addWidget(self.txt_filter_name)

        f_layout.addStretch()
        main_layout.addWidget(f_box)

        # Birthday Table
        self.tbl_birthdays = QTableWidget(0, 7)
        self.tbl_birthdays.setHorizontalHeaderLabels([
            "Foto", "Dia", "Cliente", "Idade que Completará", "Telefone / WhatsApp", "Ações WhatsApp", "Cadastro"
        ])
        self.tbl_birthdays.setIconSize(QSize(42, 42))
        self.tbl_birthdays.setColumnWidth(0, 56)
        self.tbl_birthdays.setColumnWidth(1, 120)
        self.tbl_birthdays.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_birthdays.setColumnWidth(3, 140)
        self.tbl_birthdays.setColumnWidth(4, 150)
        self.tbl_birthdays.setColumnWidth(5, 230)
        self.tbl_birthdays.setColumnWidth(6, 110)
        self.tbl_birthdays.cellDoubleClicked.connect(self._on_cell_double_clicked)
        main_layout.addWidget(self.tbl_birthdays)

    def _create_kpi_card(self, title: str, value: str, sub: str, accent_color: str) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setStyleSheet(f"""
            QFrame#card {{
                background-color: {COLORS['card']};
                border: 1px solid {COLORS['border']};
                border-left: 4px solid {accent_color};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        l = QVBoxLayout(card)
        l.setContentsMargins(12, 10, 12, 10)
        l.setSpacing(4)

        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8; letter-spacing: 0.5px;")
        l.addWidget(lbl_t)

        lbl_v = QLabel(value)
        lbl_v.setObjectName("kpi_value")
        lbl_v.setStyleSheet(f"font-size: 22px; font-weight: 800; color: {accent_color};")
        l.addWidget(lbl_v)

        lbl_s = QLabel(sub)
        lbl_s.setStyleSheet("font-size: 11px; color: #64748b;")
        l.addWidget(lbl_s)
        return card

    def _update_kpi(self, card: QFrame, value: str, sub: str = None):
        lbl_v = card.findChild(QLabel, "kpi_value")
        if lbl_v:
            lbl_v.setText(str(value))

    def load_birthdays(self):
        target_month = self.cb_month.currentData()
        name_filter = self.txt_filter_name.text().strip().lower()
        today = date.today()

        self.tbl_birthdays.setRowCount(0)

        with get_db() as db:
            # Query all active clients who have a valid birth_date
            clients = db.query(Client).filter(
                Client.active == True,
                Client.birth_date != None
            ).all()

            # Filter by matching birth month
            month_clients = [c for c in clients if c.birth_date and c.birth_date.month == target_month]

            # If name filter
            if name_filter:
                month_clients = [c for c in month_clients if name_filter in c.name.lower()]

            # Sort by birthday day
            month_clients.sort(key=lambda c: c.birth_date.day)

            total_in_month = len(month_clients)
            today_count = 0
            next_bday_str = "Nenhum"

            # Check next upcoming birthday in the month
            upcoming = [c for c in month_clients if c.birth_date.day >= today.day] if target_month == today.month else month_clients
            if upcoming:
                closest = upcoming[0]
                next_bday_str = f"{closest.name.split()[0]} (Dia {closest.birth_date.day:02d})"
            elif month_clients:
                closest = month_clients[0]
                next_bday_str = f"{closest.name.split()[0]} (Dia {closest.birth_date.day:02d})"

            for c in month_clients:
                b_day = c.birth_date.day
                is_today = (target_month == today.month and b_day == today.day)
                if is_today:
                    today_count += 1

                # Calculate age turning in this year
                age_turning = today.year - c.birth_date.year
                if age_turning < 0:
                    age_turning = 0

                r = self.tbl_birthdays.rowCount()
                self.tbl_birthdays.insertRow(r)
                self.tbl_birthdays.setRowHeight(r, 52)

                # Col 0: Photo
                raw_pix = load_pixmap_safe(c.photo_path, default_type="avatar", size=QSize(42, 42))
                rounded = create_rounded_pixmap(raw_pix, size=42, radius=21)
                it_photo = QTableWidgetItem()
                it_photo.setIcon(QIcon(rounded))
                it_photo.setData(Qt.UserRole, c.photo_path)
                it_photo.setData(Qt.UserRole + 1, c.name)
                self.tbl_birthdays.setItem(r, 0, it_photo)

                # Col 1: Day with TODAY highlight
                if is_today:
                    day_str = f"🎉 HOJE ({b_day:02d}/{target_month:02d})"
                    it_day = QTableWidgetItem(day_str)
                    it_day.setForeground(QColor("#10b981"))
                    font = QFont()
                    font.setBold(True)
                    it_day.setFont(font)
                else:
                    day_str = f"Dia {b_day:02d}/{target_month:02d}"
                    it_day = QTableWidgetItem(day_str)
                self.tbl_birthdays.setItem(r, 1, it_day)

                # Col 2: Name
                it_name = QTableWidgetItem(c.name)
                if is_today:
                    font = QFont()
                    font.setBold(True)
                    it_name.setFont(font)
                    it_name.setForeground(QColor("#38bdf8"))
                self.tbl_birthdays.setItem(r, 2, it_name)

                # Col 3: Age turning
                it_age = QTableWidgetItem(f"{age_turning} anos")
                self.tbl_birthdays.setItem(r, 3, it_age)

                # Col 4: Phone
                phone_num = c.whatsapp or c.phone or "—"
                self.tbl_birthdays.setItem(r, 4, QTableWidgetItem(phone_num))

                # Col 5: WhatsApp Action Buttons container
                wa_widget = QWidget()
                wa_layout = QHBoxLayout(wa_widget)
                wa_layout.setContentsMargins(4, 4, 4, 4)
                wa_layout.setSpacing(6)

                btn_bday_msg = QPushButton("🎂 Parabenizar")
                btn_bday_msg.setToolTip("Enviar mensagem de Feliz Aniversário pré-formatada")
                btn_bday_msg.setStyleSheet("background-color: #f59e0b; color: #000; font-weight: 700; padding: 4px 8px; border-radius: 4px;")
                btn_bday_msg.clicked.connect(lambda checked, num=phone_num, nm=c.name: open_whatsapp_birthday_message(self, num, nm))
                wa_layout.addWidget(btn_bday_msg)

                btn_chat = QPushButton("💬 Chat")
                btn_chat.setToolTip("Abrir conversa normal no WhatsApp")
                btn_chat.setStyleSheet("background-color: #10b981; color: white; font-weight: 600; padding: 4px 8px; border-radius: 4px;")
                btn_chat.clicked.connect(lambda checked, num=phone_num, nm=c.name: open_whatsapp_chat(self, num, nm))
                wa_layout.addWidget(btn_chat)

                self.tbl_birthdays.setCellWidget(r, 5, wa_widget)

                # Col 6: Open Full Profile button
                btn_profile = QPushButton("👤 Cadastro")
                btn_profile.setStyleSheet("padding: 4px 8px; font-size: 11px;")
                btn_profile.clicked.connect(lambda checked, cid=c.id: self._open_client_profile(cid))
                self.tbl_birthdays.setCellWidget(r, 6, btn_profile)

            # Update KPI Cards
            self._update_kpi(self.card_total, str(total_in_month))
            self._update_kpi(self.card_today, str(today_count))
            self._update_kpi(self.card_next, next_bday_str)

    def _on_cell_double_clicked(self, row, col):
        if col == 0:
            it = self.tbl_birthdays.item(row, 0)
            if it:
                p_path = it.data(Qt.UserRole)
                c_name = it.data(Qt.UserRole + 1)
                dlg = ImageViewerDialog(f"Fotografia — {c_name}", p_path, self)
                dlg.exec()

    def _open_client_profile(self, client_id: int):
        dlg = ClientDialog(client_id=client_id, parent=self)
        if dlg.exec():
            self.load_birthdays()

