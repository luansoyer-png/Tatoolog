from pathlib import Path
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QSplitter, QTextEdit, QListWidget, QFrame
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QCursor

from src.database.connection import get_db
from src.database.models import Client, ServiceRecord, Appointment, ConsentDocument
from src.ui.dialogs.client_dialog import ClientDialog
from src.ui.dialogs.service_record_dialog import ServiceRecordDialog
from src.ui.dialogs.consent_document_dialog import ConsentDocumentDialog
from src.auth.session import current_session
from src.ui.theme import COLORS
from src.utils.image_manager import load_pixmap_safe, create_rounded_pixmap, ImageViewerDialog
from src.utils.whatsapp import open_whatsapp_chat


class ClientsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_client_id = None
        self._current_photo_path = None
        self._current_client_name = ""
        self._current_client_phone = ""
        self._init_ui()
        self.load_clients()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title & Action Buttons
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("GESTÃO DE CLIENTES")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Fichas cadastrais, dados médicos LGPD e linha do tempo de atendimentos")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_new_client = QPushButton("+ Novo Cliente")
        self.btn_new_client.setObjectName("primary")
        self.btn_new_client.clicked.connect(self._create_client)
        header.addWidget(self.btn_new_client)

        main_layout.addLayout(header)

        # Search Bar
        search_layout = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Pesquisar por nome, telefone ou CPF...")
        self.txt_search.textChanged.connect(self.load_clients)
        search_layout.addWidget(self.txt_search)

        btn_clear = QPushButton("Limpar")
        btn_clear.clicked.connect(lambda: self.txt_search.clear())
        search_layout.addWidget(btn_clear)
        main_layout.addLayout(search_layout)

        # Splitter: Left Table | Right Client Dossier (Ficha Completa)
        splitter = QSplitter(Qt.Horizontal)

        # Left Table Frame
        left_frame = QFrame()
        left_layout = QVBoxLayout(left_frame)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        self.tbl_clients = QTableWidget(0, 6)
        self.tbl_clients.setHorizontalHeaderLabels(["Foto", "ID", "Nome do Cliente", "Telefone/WhatsApp", "CPF", "Nascimento"])
        self.tbl_clients.setIconSize(QSize(40, 40))
        self.tbl_clients.setColumnWidth(0, 56)
        self.tbl_clients.setColumnWidth(1, 46)
        self.tbl_clients.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_clients.itemSelectionChanged.connect(self._on_client_selected)
        self.tbl_clients.cellDoubleClicked.connect(self._on_cell_double_clicked)
        left_layout.addWidget(self.tbl_clients)

        # Actions below table
        btn_box = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Editar Cadastro")
        self.btn_edit.clicked.connect(self._edit_client)
        btn_box.addWidget(self.btn_edit)

        self.btn_table_wa = QPushButton("💬 Abrir WhatsApp")
        self.btn_table_wa.setStyleSheet("background-color: #10b981; color: white; font-weight: 600; padding: 4px 12px; border-radius: 4px;")
        self.btn_table_wa.clicked.connect(self._open_whatsapp_selected)
        btn_box.addWidget(self.btn_table_wa)

        self.btn_disable = QPushButton("🚫 Desativar")
        self.btn_disable.setObjectName("danger")
        self.btn_disable.clicked.connect(self._disable_client)
        btn_box.addWidget(self.btn_disable)
        btn_box.addStretch()
        left_layout.addLayout(btn_box)

        splitter.addWidget(left_frame)

        # Right Panel: Dossier / Timeline
        self.right_frame = QFrame()
        self.right_frame.setObjectName("card")
        r_layout = QVBoxLayout(self.right_frame)
        r_layout.setContentsMargins(14, 14, 14, 14)
        r_layout.setSpacing(10)

        # Profile Header with Avatar + Name + WhatsApp Button
        profile_header = QHBoxLayout()
        profile_header.setSpacing(12)

        self.lbl_profile_photo = QLabel()
        self.lbl_profile_photo.setFixedSize(70, 70)
        self.lbl_profile_photo.setAlignment(Qt.AlignCenter)
        self.lbl_profile_photo.setCursor(QCursor(Qt.PointingHandCursor))
        self.lbl_profile_photo.setToolTip("Clique para visualizar a fotografia ampliada")
        self.lbl_profile_photo.mousePressEvent = self._on_dossier_photo_clicked
        profile_header.addWidget(self.lbl_profile_photo)

        v_head_info = QVBoxLayout()
        v_head_info.setSpacing(4)
        self.lbl_client_name = QLabel("Selecione um cliente para exibir o histórico")
        self.lbl_client_name.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {COLORS['primary_hover']};")
        v_head_info.addWidget(self.lbl_client_name)

        self.btn_dossier_wa = QPushButton("💬 Conversar no WhatsApp")
        self.btn_dossier_wa.setToolTip("Iniciar atendimento pelo WhatsApp Web/Desktop")
        self.btn_dossier_wa.setStyleSheet("background-color: #10b981; color: white; font-weight: 600; padding: 4px 10px; border-radius: 4px; max-width: 190px;")
        self.btn_dossier_wa.clicked.connect(self._open_whatsapp_selected)
        v_head_info.addWidget(self.btn_dossier_wa)
        profile_header.addLayout(v_head_info)
        profile_header.addStretch()

        r_layout.addLayout(profile_header)

        # Client info summary
        self.lbl_client_info = QLabel("")
        self.lbl_client_info.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        r_layout.addWidget(self.lbl_client_info)

        # Allergies Alert Box
        self.lbl_allergies = QLabel("Informações Médicas / Alergias: Nenhuma declarada.")
        self.lbl_allergies.setStyleSheet(f"background-color: rgba(239, 68, 68, 0.12); color: {COLORS['danger']}; padding: 6px; border-radius: 4px; font-weight: 600;")
        self.lbl_allergies.setWordWrap(True)
        r_layout.addWidget(self.lbl_allergies)

        # Quick Actions for this client
        client_actions = QHBoxLayout()
        self.btn_new_service = QPushButton("💉 Novo Procedimento")
        self.btn_new_service.setObjectName("primary")
        self.btn_new_service.clicked.connect(self._add_service_to_client)
        client_actions.addWidget(self.btn_new_service)

        self.btn_new_term = QPushButton("📄 Emitir Termo LGPD")
        self.btn_new_term.clicked.connect(self._add_term_to_client)
        client_actions.addWidget(self.btn_new_term)
        client_actions.addStretch()
        r_layout.addLayout(client_actions)

        # Timeline / Service History
        lbl_timeline = QLabel("LINHA DO TEMPO DE SERVIÇOS & PAGAMENTOS:")
        lbl_timeline.setStyleSheet(f"font-weight: 700; color: {COLORS['accent_cyan']}; font-size: 11px;")
        r_layout.addWidget(lbl_timeline)

        self.list_timeline = QListWidget()
        r_layout.addWidget(self.list_timeline)

        splitter.addWidget(self.right_frame)
        splitter.setSizes([520, 480])
        main_layout.addWidget(splitter)

    def load_clients(self):
        query_text = self.txt_search.text().strip().lower()
        self.tbl_clients.setRowCount(0)

        with get_db() as db:
            q = db.query(Client).filter_by(active=True)
            if query_text:
                q = q.filter(
                    Client.name.ilike(f"%{query_text}%") |
                    Client.phone.ilike(f"%{query_text}%") |
                    Client.whatsapp.ilike(f"%{query_text}%") |
                    Client.cpf.ilike(f"%{query_text}%")
                )
            clients = q.order_by(Client.name).all()

            for c in clients:
                r = self.tbl_clients.rowCount()
                self.tbl_clients.insertRow(r)
                self.tbl_clients.setRowHeight(r, 48)

                # Photo Thumbnail
                raw_pix = load_pixmap_safe(c.photo_path, default_type="avatar", size=QSize(40, 40))
                rounded = create_rounded_pixmap(raw_pix, size=40, radius=20)
                it_photo = QTableWidgetItem()
                it_photo.setIcon(QIcon(rounded))
                it_photo.setData(Qt.UserRole, c.photo_path)
                self.tbl_clients.setItem(r, 0, it_photo)

                it_id = QTableWidgetItem(str(c.id))
                it_id.setData(Qt.UserRole, c.id)
                self.tbl_clients.setItem(r, 1, it_id)
                self.tbl_clients.setItem(r, 2, QTableWidgetItem(c.name))
                self.tbl_clients.setItem(r, 3, QTableWidgetItem(c.whatsapp or c.phone or "—"))
                self.tbl_clients.setItem(r, 4, QTableWidgetItem(c.cpf or "—"))
                birth_str = c.birth_date.strftime("%d/%m/%Y") if c.birth_date else "—"
                self.tbl_clients.setItem(r, 5, QTableWidgetItem(birth_str))

        if self.tbl_clients.rowCount() > 0:
            self.tbl_clients.selectRow(0)

    def _on_client_selected(self):
        rows = self.tbl_clients.selectedItems()
        if not rows:
            return
        cid = self.tbl_clients.item(self.tbl_clients.currentRow(), 1).data(Qt.UserRole)
        self.selected_client_id = cid
        self._load_client_dossier(cid)

    def _on_cell_double_clicked(self, row, col):
        if col == 0:
            self._on_dossier_photo_clicked(None)
        else:
            self._edit_client()

    def _on_dossier_photo_clicked(self, event):
        if self.selected_client_id:
            dlg = ImageViewerDialog(f"Fotografia — {self._current_client_name}", self._current_photo_path, self)
            dlg.exec()

    def _open_whatsapp_selected(self):
        if not self.selected_client_id:
            QMessageBox.warning(self, "Atenção", "Selecione um cliente para abrir o WhatsApp.")
            return
        open_whatsapp_chat(self, self._current_client_phone, self._current_client_name)

    def _load_client_dossier(self, cid: int):
        with get_db() as db:
            c = db.query(Client).filter_by(id=cid).first()
            if not c:
                return

            self._current_client_name = c.name
            self._current_client_phone = c.whatsapp or c.phone or ""
            self._current_photo_path = c.photo_path

            # Update Profile Avatar
            raw_pix = load_pixmap_safe(c.photo_path, default_type="avatar", size=QSize(70, 70))
            self.lbl_profile_photo.setPixmap(create_rounded_pixmap(raw_pix, size=70, radius=35))

            self.lbl_client_name.setText(c.name.upper())
            birth_str = c.birth_date.strftime("%d/%m/%Y") if c.birth_date else "Não informada"
            contact = f"Tel/Whats: {c.whatsapp or c.phone or 'N/I'}  •  E-mail: {c.email or 'N/I'}"
            addr = f"Endereço: {c.address or 'N/I'}  •  Emergência: {c.emergency_contact or 'N/I'}"
            self.lbl_client_info.setText(f"{contact}\n{addr}\nData de Nascimento: {birth_str} (CPF: {c.cpf or 'N/I'})")

            # Allergies
            if c.allergies_health_info:
                self.lbl_allergies.setText(f"⚠️ Alertas de Saúde / Alergias: {c.allergies_health_info}")
                self.lbl_allergies.setVisible(True)
            else:
                self.lbl_allergies.setText("Saúde: Nenhuma alergia ou contraindicação declarada.")
                self.lbl_allergies.setVisible(True)

            # Timeline
            self.list_timeline.clear()
            total_spent = sum(s.charged_value for s in c.services)

            self.list_timeline.addItem(f"💰 Total Investido em Serviços no Estúdio: R$ {total_spent:,.2f}")
            self.list_timeline.addItem("───────────────────────────────────────────────────")

            if not c.services:
                self.list_timeline.addItem("Nenhum procedimento registrado ainda para este cliente.")
            else:
                for s in sorted(c.services, key=lambda x: x.date, reverse=True):
                    dt_str = s.date.strftime("%d/%m/%Y %H:%M")
                    emp_name = s.employee.name if s.employee else "Artista"
                    line = f"💉 [{dt_str}] {s.service_type}: {s.description}\n    Profissional: {emp_name} | Valor: R$ {s.charged_value:.2f} ({s.payment_method})"
                    if s.observations:
                        line += f"\n    Obs: {s.observations}"
                    self.list_timeline.addItem(line)

            # Documents & Terms
            if c.documents:
                self.list_timeline.addItem("───────────────────────────────────────────────────")
                self.list_timeline.addItem(f"📄 Termos de Consentimento Assinados ({len(c.documents)}):")
                for d in c.documents:
                    sign_date = d.signed_date.strftime("%d/%m/%Y") if d.signed_date else ""
                    self.list_timeline.addItem(f"  • {d.title} (Em {sign_date})")

    def _create_client(self):
        dlg = ClientDialog(parent=self)
        if dlg.exec():
            self.load_clients()
            if hasattr(dlg, "saved_client_id") and dlg.saved_client_id:
                for r in range(self.tbl_clients.rowCount()):
                    item = self.tbl_clients.item(r, 1)
                    if item and item.data(Qt.UserRole) == dlg.saved_client_id:
                        self.tbl_clients.selectRow(r)
                        break

    def _edit_client(self):
        if not self.selected_client_id:
            QMessageBox.warning(self, "Atenção", "Selecione um cliente para editar.")
            return
        dlg = ClientDialog(client_id=self.selected_client_id, parent=self)
        if dlg.exec():
            self.load_clients()
            self._load_client_dossier(self.selected_client_id)

    def _disable_client(self):
        if not self.selected_client_id:
            return
        reply = QMessageBox.question(self, "Desativar Cliente", "Tem certeza que deseja desativar este cliente do sistema?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                c = db.query(Client).filter_by(id=self.selected_client_id).first()
                if c:
                    c.active = False
                    db.commit()
            self.load_clients()

    def _add_service_to_client(self):
        if not self.selected_client_id:
            return
        dlg = ServiceRecordDialog(client_id=self.selected_client_id, parent=self)
        if dlg.exec():
            self._load_client_dossier(self.selected_client_id)

    def _add_term_to_client(self):
        if not self.selected_client_id:
            return
        dlg = ConsentDocumentDialog(client_id=self.selected_client_id, parent=self)
        if dlg.exec():
            self._load_client_dossier(self.selected_client_id)
