from datetime import date
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QTextEdit, QDateEdit, QPushButton, QMessageBox, QFrame,
    QFileDialog, QWidget, QScrollArea, QApplication
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QCursor

from src.database.connection import get_db
from src.database.models import Client
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS
from src.utils.image_manager import (
    save_client_photo, remove_client_photo, load_pixmap_safe,
    create_rounded_pixmap, ImageViewerDialog, validate_image_file
)
from src.utils.whatsapp import open_whatsapp_chat


class ClientDialog(QDialog):
    def __init__(self, client_id: int = None, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.saved_client_id = client_id
        self.current_photo_path = None
        self.pending_photo_file = None
        self.photo_removed = False

        self.setWindowTitle("Editar Cliente" if client_id else "Novo Cliente")

        # Responsive height adjustment based on screen resolution
        screen = QApplication.primaryScreen()
        screen_height = screen.availableGeometry().height() if screen else 768
        self.setMaximumHeight(int(screen_height * 0.88))
        self.resize(680, min(720, int(screen_height * 0.85)))
        self.setMinimumWidth(580)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self._init_ui()
        if client_id:
            self._load_client()
        else:
            self._update_photo_preview(None)

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(20, 16, 20, 14)
        root_layout.setSpacing(10)

        title_lbl = QLabel("FICHA DE CADASTRO DO CLIENTE")
        title_lbl.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700; letter-spacing: 0.5px;")
        root_layout.addWidget(title_lbl)

        # Scroll Area for all form fields
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet(f"""
            QScrollArea {{
                background: transparent;
                border: none;
            }}
            QScrollBar:vertical {{
                background: {COLORS['bg_secondary']};
                width: 8px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {COLORS['border']};
                border-radius: 4px;
                min-height: 20px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {COLORS['primary']};
            }}
        """)

        form_widget = QWidget()
        layout = QVBoxLayout(form_widget)
        layout.setContentsMargins(4, 4, 10, 4)
        layout.setSpacing(12)

        # Profile Photo and Quick Actions Bar
        photo_box = QFrame()
        photo_box.setStyleSheet(f"background-color: {COLORS['card']}; border: 1px solid {COLORS['border']}; border-radius: 8px; padding: 10px;")
        p_layout = QHBoxLayout(photo_box)
        p_layout.setContentsMargins(10, 8, 10, 8)
        p_layout.setSpacing(16)

        # Photo Preview Avatar
        self.lbl_photo = QLabel()
        self.lbl_photo.setFixedSize(100, 100)
        self.lbl_photo.setAlignment(Qt.AlignCenter)
        self.lbl_photo.setCursor(QCursor(Qt.PointingHandCursor))
        self.lbl_photo.setToolTip("Clique para visualizar a fotografia ampliada")
        self.lbl_photo.mousePressEvent = self._on_photo_clicked
        p_layout.addWidget(self.lbl_photo)

        # Photo Action Buttons & Info
        p_info_layout = QVBoxLayout()
        p_info_layout.setSpacing(6)

        lbl_photo_title = QLabel("Fotografia de Perfil do Cliente")
        lbl_photo_title.setStyleSheet("font-weight: 700; font-size: 13px; color: #f1f5f9;")
        p_info_layout.addWidget(lbl_photo_title)

        lbl_photo_sub = QLabel("Formatos: JPG, JPEG, PNG, WEBP (Máx. 15MB). Salva com segurança na pasta do cliente.")
        lbl_photo_sub.setStyleSheet("font-size: 11px; color: #94a3b8;")
        p_info_layout.addWidget(lbl_photo_sub)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_select_photo = QPushButton("📷 Selecionar Foto")
        self.btn_select_photo.clicked.connect(self._select_photo)
        btn_row.addWidget(self.btn_select_photo)

        self.btn_remove_photo = QPushButton("🗑️ Remover")
        self.btn_remove_photo.clicked.connect(self._remove_photo)
        btn_row.addWidget(self.btn_remove_photo)

        self.btn_view_photo = QPushButton("🔍 Ampliar")
        self.btn_view_photo.clicked.connect(self._view_photo_enlarged)
        btn_row.addWidget(self.btn_view_photo)

        btn_row.addStretch()
        p_info_layout.addLayout(btn_row)
        p_layout.addLayout(p_info_layout)
        layout.addWidget(photo_box)

        # Main Details Form Grid
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        # Name
        grid.addWidget(QLabel("Nome Completo *:"), 0, 0)
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Nome do cliente")
        grid.addWidget(self.txt_name, 0, 1, 1, 3)

        # CPF & Birth Date
        grid.addWidget(QLabel("CPF:"), 1, 0)
        self.txt_cpf = QLineEdit()
        self.txt_cpf.setPlaceholderText("000.000.000-00")
        grid.addWidget(self.txt_cpf, 1, 1)

        grid.addWidget(QLabel("Nascimento:"), 1, 2)
        self.dt_birth = QDateEdit()
        self.dt_birth.setCalendarPopup(True)
        self.dt_birth.setDisplayFormat("dd/MM/yyyy")
        self.dt_birth.setDate(QDate.currentDate().addYears(-20))
        grid.addWidget(self.dt_birth, 1, 3)

        # Phone & WhatsApp + Direct WhatsApp Button
        grid.addWidget(QLabel("Telefone:"), 2, 0)
        self.txt_phone = QLineEdit()
        self.txt_phone.setPlaceholderText("(00) 0000-0000")
        grid.addWidget(self.txt_phone, 2, 1)

        grid.addWidget(QLabel("WhatsApp:"), 2, 2)
        wa_container = QHBoxLayout()
        wa_container.setSpacing(6)
        wa_container.setContentsMargins(0, 0, 0, 0)
        self.txt_whatsapp = QLineEdit()
        self.txt_whatsapp.setPlaceholderText("(00) 90000-0000")
        wa_container.addWidget(self.txt_whatsapp)

        self.btn_open_wa = QPushButton("💬 WhatsApp")
        self.btn_open_wa.setToolTip("Abrir conversa diretamente no WhatsApp Web / Desktop")
        self.btn_open_wa.setStyleSheet(f"background-color: #10b981; color: white; font-weight: 600; padding: 4px 10px; border-radius: 4px;")
        self.btn_open_wa.clicked.connect(self._open_whatsapp)
        wa_container.addWidget(self.btn_open_wa)

        grid.addLayout(wa_container, 2, 3)

        # Email
        grid.addWidget(QLabel("E-mail:"), 3, 0)
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("cliente@exemplo.com")
        grid.addWidget(self.txt_email, 3, 1, 1, 3)

        # Address
        grid.addWidget(QLabel("Endereço:"), 4, 0)
        self.txt_address = QLineEdit()
        self.txt_address.setPlaceholderText("Rua, Número, Bairro, Cidade - UF")
        grid.addWidget(self.txt_address, 4, 1, 1, 3)

        # Emergency Contact
        grid.addWidget(QLabel("Contato Emergência:"), 5, 0)
        self.txt_emergency = QLineEdit()
        self.txt_emergency.setPlaceholderText("Nome e Telefone de um familiar/responsável")
        grid.addWidget(self.txt_emergency, 5, 1, 1, 3)

        layout.addLayout(grid)

        # LGPD Sensitive info: Allergies & Health
        health_box = QFrame()
        health_box.setObjectName("card")
        health_box.setStyleSheet(f"QFrame#card {{ background-color: rgba(239, 68, 68, 0.08); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 6px; padding: 10px; }}")
        hb_layout = QVBoxLayout(health_box)
        hb_layout.setContentsMargins(10, 8, 10, 8)
        hb_layout.setSpacing(6)

        lbl_health_title = QLabel("⚠️ Informações de Saúde e Alergias (LGPD / Proteção à Vida):")
        lbl_health_title.setStyleSheet(f"color: {COLORS['danger']}; font-weight: 700; font-size: 12px;")
        hb_layout.addWidget(lbl_health_title)

        self.txt_allergies = QTextEdit()
        self.txt_allergies.setPlaceholderText("Alergias a látex, tintas, anestésicos, diabetes, hemofilia, queloides, gestação, etc.")
        self.txt_allergies.setMaximumHeight(60)
        hb_layout.addWidget(self.txt_allergies)
        layout.addWidget(health_box)

        # Notes
        layout.addWidget(QLabel("Observações do Atendimento / Preferências:"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setPlaceholderText("Notas sobre estilo desejado, histórico de cicatrização, etc.")
        self.txt_notes.setMaximumHeight(55)
        layout.addWidget(self.txt_notes)

        # Attach form widget into scroll area
        self.scroll_area.setWidget(form_widget)
        root_layout.addWidget(self.scroll_area, 1)

        # Fixed Footer Actions (Always visible outside scroll area)
        footer_frame = QFrame()
        footer_frame.setStyleSheet(f"border-top: 1px solid {COLORS['border']}; padding-top: 8px;")
        btn_layout = QHBoxLayout(footer_frame)
        btn_layout.setContentsMargins(0, 8, 0, 0)
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("💾 Salvar Cliente")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        root_layout.addWidget(footer_frame)

    def _update_photo_preview(self, path: str = None):
        pix = load_pixmap_safe(path, default_type="avatar", size=QSize(100, 100))
        rounded_pix = create_rounded_pixmap(pix, size=100, radius=50)
        self.lbl_photo.setPixmap(rounded_pix)

    def _on_photo_clicked(self, event):
        self._view_photo_enlarged()

    def _select_photo(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Fotografia do Cliente",
            "",
            "Imagens (*.jpg *.jpeg *.png *.webp);;Todos os Arquivos (*.*)"
        )
        if not file_path:
            return

        valid, err = validate_image_file(file_path)
        if not valid:
            QMessageBox.warning(self, "Imagem Inválida", err)
            return

        self.pending_photo_file = file_path
        self.photo_removed = False
        self._update_photo_preview(file_path)

    def _remove_photo(self):
        self.pending_photo_file = None
        self.photo_removed = True
        self._update_photo_preview(None)

    def _view_photo_enlarged(self):
        active_path = self.pending_photo_file or self.current_photo_path
        name = self.txt_name.text().strip() or "Cliente"
        dlg = ImageViewerDialog(f"Fotografia — {name}", active_path, self)
        dlg.exec()

    def _open_whatsapp(self):
        number = self.txt_whatsapp.text().strip() or self.txt_phone.text().strip()
        name = self.txt_name.text().strip() or "Cliente"
        open_whatsapp_chat(self, number, name)

    def _load_client(self):
        with get_db() as db:
            c = db.query(Client).filter_by(id=self.client_id).first()
            if not c:
                return
            self.txt_name.setText(c.name or "")
            self.txt_cpf.setText(c.cpf or "")
            if c.birth_date:
                self.dt_birth.setDate(QDate(c.birth_date.year, c.birth_date.month, c.birth_date.day))
            self.txt_phone.setText(c.phone or "")
            self.txt_whatsapp.setText(c.whatsapp or "")
            self.txt_email.setText(c.email or "")
            self.txt_address.setText(c.address or "")
            self.txt_emergency.setText(c.emergency_contact or "")
            self.txt_allergies.setPlainText(c.allergies_health_info or "")
            self.txt_notes.setPlainText(c.notes or "")
            self.current_photo_path = c.photo_path
            self._update_photo_preview(c.photo_path)
            self._initial_data = {
                "name": c.name or "",
                "cpf": c.cpf or "",
                "phone": c.phone or "",
                "whatsapp": c.whatsapp or "",
                "email": c.email or "",
                "address": c.address or "",
                "emergency": c.emergency_contact or "",
                "allergies": c.allergies_health_info or "",
                "notes": c.notes or "",
                "photo": c.photo_path
            }

    def _has_unsaved_changes(self) -> bool:
        if self.pending_photo_file or self.photo_removed:
            return True
        if hasattr(self, "_initial_data") and self._initial_data is not None:
            init = self._initial_data
            return (
                self.txt_name.text().strip() != init.get("name", "") or
                self.txt_cpf.text().strip() != init.get("cpf", "") or
                self.txt_phone.text().strip() != init.get("phone", "") or
                self.txt_whatsapp.text().strip() != init.get("whatsapp", "") or
                self.txt_email.text().strip() != init.get("email", "") or
                self.txt_address.text().strip() != init.get("address", "") or
                self.txt_emergency.text().strip() != init.get("emergency", "") or
                self.txt_allergies.toPlainText().strip() != init.get("allergies", "") or
                self.txt_notes.toPlainText().strip() != init.get("notes", "")
            )
        if not self.client_id:
            return bool(
                self.txt_name.text().strip() or
                self.txt_cpf.text().strip() or
                self.txt_phone.text().strip() or
                self.txt_whatsapp.text().strip() or
                self.txt_email.text().strip() or
                self.txt_emergency.text().strip() or
                self.txt_allergies.toPlainText().strip() or
                self.txt_notes.toPlainText().strip()
            )
        return False

    def reject(self):
        self.close()

    def closeEvent(self, event):
        if getattr(self, "_saved", False) or not self._has_unsaved_changes():
            event.accept()
            super().reject()
            return

        reply = QMessageBox.question(
            self,
            "Alterações não salvas",
            "Existem alterações não salvas. Deseja descartar e fechar?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            event.accept()
            super().reject()
        else:
            event.ignore()

    def _save(self):
        name = self.txt_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Atenção", "O nome do cliente é obrigatório.")
            self.txt_name.setFocus()
            return

        qdate = self.dt_birth.date()
        birth_d = date(qdate.year(), qdate.month(), qdate.day())

        raw_phone = self.txt_phone.text().strip()
        raw_wa = self.txt_whatsapp.text().strip()
        phone_to_save = raw_phone or raw_wa
        wa_to_save = raw_wa or raw_phone
        session = current_session()
        try:
            with get_db() as db:
                if self.client_id:
                    c = db.query(Client).filter_by(id=self.client_id).first()
                    if not c:
                        QMessageBox.warning(self, "Erro", "Cliente não encontrado no banco de dados.")
                        return
                    action = "CLIENT_UPDATED"
                else:
                    c = Client()
                    db.add(c)
                    action = "CLIENT_CREATED"

                c.name = name
                c.cpf = self.txt_cpf.text().strip()
                c.birth_date = birth_d
                c.phone = phone_to_save
                c.whatsapp = wa_to_save
                c.email = self.txt_email.text().strip()
                c.address = self.txt_address.text().strip()
                c.emergency_contact = self.txt_emergency.text().strip()
                c.allergies_health_info = self.txt_allergies.toPlainText().strip()
                c.notes = self.txt_notes.toPlainText().strip()

                db.flush()  # Generates c.id with valid non-null fields

                # Handle photo saving/removal
                if self.pending_photo_file:
                    try:
                        saved_path = save_client_photo(c.id, self.pending_photo_file)
                        c.photo_path = saved_path
                    except Exception as e:
                        QMessageBox.warning(self, "Aviso de Foto", f"Não foi possível salvar a fotografia: {e}")
                elif self.photo_removed:
                    remove_client_photo(c.id)
                    c.photo_path = None

                db.commit()
                client_id_saved = c.id
                client_photo_saved = c.photo_path

            self.client_id = client_id_saved
            self.saved_client_id = client_id_saved
            self._saved = True
            log_audit(action, f"Cliente '{name}' (ID: {client_id_saved}) salvo com sucesso.", session.user_id, session.username)

            # Keep text inputs in sync with saved values
            if not self.txt_phone.text().strip():
                self.txt_phone.setText(phone_to_save)
            if not self.txt_whatsapp.text().strip():
                self.txt_whatsapp.setText(wa_to_save)

            # Reset dirty state after successful save
            self.pending_photo_file = None
            self.photo_removed = False
            self._initial_data = {
                "name": name,
                "cpf": self.txt_cpf.text().strip(),
                "phone": self.txt_phone.text().strip(),
                "whatsapp": self.txt_whatsapp.text().strip(),
                "email": self.txt_email.text().strip(),
                "address": self.txt_address.text().strip(),
                "emergency": self.txt_emergency.text().strip(),
                "allergies": self.txt_allergies.toPlainText().strip(),
                "notes": self.txt_notes.toPlainText().strip(),
                "photo": client_photo_saved
            }

        except Exception as e:
            QMessageBox.warning(self, "Erro ao Salvar Cliente", f"Ocorreu um erro ao gravar os dados do cliente no banco:\n{str(e)}")
            return

        self.accept()
