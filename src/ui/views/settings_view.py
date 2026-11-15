from pathlib import Path
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QSpinBox, QPushButton, QMessageBox, QFileDialog,
    QFrame, QListWidget, QComboBox, QScrollArea, QInputDialog
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import SystemSetting
from src.backup.backup_manager import BackupManager
from src.auth.security import log_audit
from src.auth.session import current_session
from src.utils.email_sender import test_smtp_settings, get_smtp_config
from src.ui.dialogs.mobile_sync_dialog import MobileSyncDialog
from src.ui.dialogs.device_pairing_dialog import DevicePairingDialog
from src.ui.theme import COLORS


class SettingsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self.load_settings()
        self.load_backups_list()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(14)

        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("CONFIGURAÇÕES DO ESTÚDIO & SEGURANÇA")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Dados cadastrais, e-mail SMTP para recuperação de senhas, segurança e backups locais")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()
        main_layout.addLayout(header)

        # Scroll area for clean view on all screen resolutions
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll_content = QWidget()
        s_content_layout = QVBoxLayout(scroll_content)
        s_content_layout.setSpacing(14)
        s_content_layout.setContentsMargins(0, 0, 0, 0)

        # 1. Studio Information Card
        studio_card = QFrame()
        studio_card.setObjectName("card")
        s_layout = QVBoxLayout(studio_card)
        s_layout.setContentsMargins(16, 16, 16, 16)
        s_layout.setSpacing(10)

        lbl_s_title = QLabel("DADOS CADASTRAIS DO ESTÚDIO:")
        lbl_s_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-weight: 700; font-size: 13px;")
        s_layout.addWidget(lbl_s_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        grid.addWidget(QLabel("Nome do Estúdio:"), 0, 0)
        self.txt_studio_name = QLineEdit()
        grid.addWidget(self.txt_studio_name, 0, 1)

        grid.addWidget(QLabel("CNPJ:"), 0, 2)
        self.txt_studio_cnpj = QLineEdit()
        grid.addWidget(self.txt_studio_cnpj, 0, 3)

        grid.addWidget(QLabel("Telefone / WhatsApp:"), 1, 0)
        self.txt_studio_phone = QLineEdit()
        grid.addWidget(self.txt_studio_phone, 1, 1)

        grid.addWidget(QLabel("E-mail de Contato:"), 1, 2)
        self.txt_studio_email = QLineEdit()
        grid.addWidget(self.txt_studio_email, 1, 3)

        grid.addWidget(QLabel("Endereço Completo:"), 2, 0)
        self.txt_studio_address = QLineEdit()
        grid.addWidget(self.txt_studio_address, 2, 1, 1, 3)

        s_layout.addLayout(grid)

        btn_save_studio = QPushButton("💾 Salvar Dados do Estúdio")
        btn_save_studio.setObjectName("primary")
        btn_save_studio.clicked.connect(self._save_studio_info)
        s_layout.addWidget(btn_save_studio, alignment=Qt.AlignRight)

        s_content_layout.addWidget(studio_card)

        # 2. Security and Brute Force Lockout
        sec_card = QFrame()
        sec_card.setObjectName("card")
        sec_layout = QVBoxLayout(sec_card)
        sec_layout.setContentsMargins(16, 16, 16, 16)
        sec_layout.setSpacing(10)

        lbl_sec_title = QLabel("POLÍTICA DE SEGURANÇA & BLOQUEIO TEMPORÁRIO:")
        lbl_sec_title.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-weight: 700; font-size: 13px;")
        sec_layout.addWidget(lbl_sec_title)

        sec_grid = QGridLayout()
        sec_grid.addWidget(QLabel("Máximo de Tentativas Incorretas de Senha:"), 0, 0)
        self.sp_max_attempts = QSpinBox()
        self.sp_max_attempts.setRange(3, 20)
        self.sp_max_attempts.setValue(5)
        sec_grid.addWidget(self.sp_max_attempts, 0, 1)

        sec_grid.addWidget(QLabel("Tempo de Bloqueio da Conta (minutos):"), 0, 2)
        self.sp_lockout_min = QSpinBox()
        self.sp_lockout_min.setRange(5, 120)
        self.sp_lockout_min.setValue(15)
        sec_grid.addWidget(self.sp_lockout_min, 0, 3)

        sec_layout.addLayout(sec_grid)

        btn_save_sec = QPushButton("Salvar Configurações de Segurança")
        btn_save_sec.clicked.connect(self._save_security_info)
        sec_layout.addWidget(btn_save_sec, alignment=Qt.AlignRight)

        s_content_layout.addWidget(sec_card)

        # 3. SMTP Email Configuration Card (Section 1)
        smtp_card = QFrame()
        smtp_card.setObjectName("card")
        smtp_layout = QVBoxLayout(smtp_card)
        smtp_layout.setContentsMargins(16, 16, 16, 16)
        smtp_layout.setSpacing(10)

        lbl_smtp_title = QLabel("CONFIGURAÇÃO DE E-MAIL (SMTP) & RECUPERAÇÃO DE SENHA:")
        lbl_smtp_title.setStyleSheet(f"color: {COLORS['accent_gold']}; font-weight: 700; font-size: 13px;")
        smtp_layout.addWidget(lbl_smtp_title)

        lbl_smtp_sub = QLabel(
            "Configure o servidor SMTP para envio dos códigos de verificação de 6 dígitos "
            "aos usuários que solicitarem recuperação de senha."
        )
        lbl_smtp_sub.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px;")
        lbl_smtp_sub.setWordWrap(True)
        smtp_layout.addWidget(lbl_smtp_sub)

        smtp_grid = QGridLayout()
        smtp_grid.setHorizontalSpacing(14)
        smtp_grid.setVerticalSpacing(8)

        smtp_grid.addWidget(QLabel("Servidor SMTP *:"), 0, 0)
        self.txt_smtp_server = QLineEdit()
        self.txt_smtp_server.setPlaceholderText("Ex: smtp.gmail.com ou smtp.office365.com")
        smtp_grid.addWidget(self.txt_smtp_server, 0, 1)

        smtp_grid.addWidget(QLabel("Porta *:"), 0, 2)
        self.sp_smtp_port = QSpinBox()
        self.sp_smtp_port.setRange(1, 65535)
        self.sp_smtp_port.setValue(587)
        smtp_grid.addWidget(self.sp_smtp_port, 0, 3)

        smtp_grid.addWidget(QLabel("E-mail Remetente *:"), 1, 0)
        self.txt_smtp_from = QLineEdit()
        self.txt_smtp_from.setPlaceholderText("notificacoes@estudio.com.br")
        smtp_grid.addWidget(self.txt_smtp_from, 1, 1)

        smtp_grid.addWidget(QLabel("Tipo de Segurança:"), 1, 2)
        self.cb_smtp_security = QComboBox()
        self.cb_smtp_security.addItems(["STARTTLS (Porta 587 - Recomendado)", "SSL / TLS Direto (Porta 465)", "Nenhuma / Simples (Porta 25/587)"])
        smtp_grid.addWidget(self.cb_smtp_security, 1, 3)

        smtp_grid.addWidget(QLabel("Usuário / Login SMTP:"), 2, 0)
        self.txt_smtp_user = QLineEdit()
        self.txt_smtp_user.setPlaceholderText("Geralmente o mesmo e-mail remetente")
        smtp_grid.addWidget(self.txt_smtp_user, 2, 1)

        smtp_grid.addWidget(QLabel("Senha de Aplicativo *:"), 2, 2)
        self.txt_smtp_pwd = QLineEdit()
        self.txt_smtp_pwd.setEchoMode(QLineEdit.Password)
        self.txt_smtp_pwd.setPlaceholderText("Senha ou token de aplicativo")
        smtp_grid.addWidget(self.txt_smtp_pwd, 2, 3)

        smtp_layout.addLayout(smtp_grid)

        smtp_btn_box = QHBoxLayout()
        self.btn_test_smtp = QPushButton("✉️ Testar Envio de E-mail")
        self.btn_test_smtp.setStyleSheet("background-color: #3b82f6; color: white; font-weight: 600; padding: 6px 14px; border-radius: 4px;")
        self.btn_test_smtp.clicked.connect(self._test_smtp)
        smtp_btn_box.addWidget(self.btn_test_smtp)
        smtp_btn_box.addStretch()

        self.btn_save_smtp = QPushButton("💾 Salvar Configurações SMTP")
        self.btn_save_smtp.setObjectName("primary")
        self.btn_save_smtp.clicked.connect(self._save_smtp_info)
        smtp_btn_box.addWidget(self.btn_save_smtp)
        smtp_layout.addLayout(smtp_btn_box)

        s_content_layout.addWidget(smtp_card)

        # 4. Registration Requests Card (Solicitações de Cadastro)
        req_card = QFrame()
        req_card.setObjectName("card")
        r_layout = QHBoxLayout(req_card)
        r_layout.setContentsMargins(16, 14, 16, 14)
        v_req = QVBoxLayout()
        lbl_r_title = QLabel("SOLICITAÇÕES DE CADASTRO DE FUNCIONÁRIOS:")
        lbl_r_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-weight: 700; font-size: 13px;")
        lbl_r_sub = QLabel("Analise, aprove ou rejeite solicitações de novas contas criadas na tela de login.")
        lbl_r_sub.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px;")
        v_req.addWidget(lbl_r_title)
        v_req.addWidget(lbl_r_sub)
        r_layout.addLayout(v_req)
        r_layout.addStretch()

        btn_open_req = QPushButton("📋 Abrir Solicitações de Cadastro")
        btn_open_req.setObjectName("primary")
        btn_open_req.clicked.connect(self._open_registration_requests)
        r_layout.addWidget(btn_open_req)
        s_content_layout.addWidget(req_card)

        # 4.1. Mobile Synchronization & Local Network Card
        sync_card = QFrame()
        sync_card.setObjectName("card")
        sync_layout = QHBoxLayout(sync_card)
        sync_layout.setContentsMargins(16, 14, 16, 14)
        v_sync = QVBoxLayout()
        lbl_sync_title = QLabel("SINCRONIZAÇÃO MOBILE ANDROID (REDE WI-FI):")
        lbl_sync_title.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-weight: 700; font-size: 13px;")
        lbl_sync_sub = QLabel("Servidor local HTTP (0.0.0.0:8090) para sincronização em tempo real com o app StudioManagerMobile.apk.")
        lbl_sync_sub.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px;")
        v_sync.addWidget(lbl_sync_title)
        v_sync.addWidget(lbl_sync_sub)
        sync_layout.addLayout(v_sync)
        sync_layout.addStretch()

        btn_open_sync = QPushButton("📱 Abrir QR Code & Pareamento")
        btn_open_sync.setObjectName("primary")
        btn_open_sync.clicked.connect(self._open_mobile_sync_dialog)
        sync_layout.addWidget(btn_open_sync)
        s_content_layout.addWidget(sync_card)

        # 5. Backup and Restore Card
        bkp_card = QFrame()
        bkp_card.setObjectName("card")
        b_layout = QVBoxLayout(bkp_card)
        b_layout.setContentsMargins(16, 16, 16, 16)
        b_layout.setSpacing(10)

        lbl_b_title = QLabel("BACKUP E RESTAURAÇÃO DE DADOS:")
        lbl_b_title.setStyleSheet(f"color: {COLORS['success']}; font-weight: 700; font-size: 13px;")
        b_layout.addWidget(lbl_b_title)

        b_actions = QHBoxLayout()
        self.btn_backup_now = QPushButton("📦 Fazer Backup Completo Agora")
        self.btn_backup_now.setObjectName("success")
        self.btn_backup_now.clicked.connect(self._create_backup)
        b_actions.addWidget(self.btn_backup_now)

        self.btn_restore = QPushButton("♻️ Restaurar Backup a partir de Arquivo .ZIP")
        self.btn_restore.setObjectName("danger")
        self.btn_restore.clicked.connect(self._restore_backup)
        b_actions.addWidget(self.btn_restore)
        b_actions.addStretch()
        b_layout.addLayout(b_actions)

        b_layout.addWidget(QLabel("Backups Locais Recentes:"))
        self.list_backups = QListWidget()
        self.list_backups.setMaximumHeight(90)
        b_layout.addWidget(self.list_backups)

        s_content_layout.addWidget(bkp_card)

        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll)

    def load_settings(self):
        with get_db() as db:
            def get_val(key, default=""):
                row = db.query(SystemSetting).filter_by(key=key).first()
                return row.value if row else default

            self.txt_studio_name.setText(get_val("studio_name", "Studio Manager Tattoo & Piercing"))
            self.txt_studio_cnpj.setText(get_val("studio_cnpj", "00.000.000/0001-00"))
            self.txt_studio_phone.setText(get_val("studio_phone", "(11) 99999-8888"))
            self.txt_studio_email.setText(get_val("studio_email", "contato@studiomanager.com.br"))
            self.txt_studio_address.setText(get_val("studio_address", "Rua das Artes, 100 - Centro"))

            max_att = get_val("max_login_attempts", "5")
            if max_att.isdigit():
                self.sp_max_attempts.setValue(int(max_att))

            lock_m = get_val("lockout_minutes", "15")
            if lock_m.isdigit():
                self.sp_lockout_min.setValue(int(lock_m))

            # Load SMTP Settings
            self.txt_smtp_server.setText(get_val("smtp_server", ""))
            port_val = get_val("smtp_port", "587")
            if port_val.isdigit():
                self.sp_smtp_port.setValue(int(port_val))
            self.txt_smtp_from.setText(get_val("smtp_from", ""))
            self.txt_smtp_user.setText(get_val("smtp_user", ""))
            self.txt_smtp_pwd.setText(get_val("smtp_password", ""))

            use_ssl = get_val("smtp_use_ssl", "false").lower() in ("true", "1")
            use_tls = get_val("smtp_use_tls", "true").lower() in ("true", "1")
            if use_ssl:
                self.cb_smtp_security.setCurrentIndex(1)
            elif use_tls:
                self.cb_smtp_security.setCurrentIndex(0)
            else:
                self.cb_smtp_security.setCurrentIndex(2)

    def load_backups_list(self):
        self.list_backups.clear()
        backups = BackupManager.list_backups()
        if not backups:
            self.list_backups.addItem("Nenhum backup encontrado na pasta padrão.")
        else:
            for b in backups[:10]:
                size_mb = b.stat().st_size / (1024 * 1024)
                self.list_backups.addItem(f"{b.name} ({size_mb:.2f} MB)")

    def _save_studio_info(self):
        with get_db() as db:
            data = {
                "studio_name": self.txt_studio_name.text().strip(),
                "studio_cnpj": self.txt_studio_cnpj.text().strip(),
                "studio_phone": self.txt_studio_phone.text().strip(),
                "studio_email": self.txt_studio_email.text().strip(),
                "studio_address": self.txt_studio_address.text().strip(),
            }
            for k, v in data.items():
                s = db.query(SystemSetting).filter_by(key=k).first()
                if not s:
                    s = SystemSetting(key=k, value=v)
                    db.add(s)
                else:
                    s.value = v
            db.commit()

        QMessageBox.information(self, "Sucesso", "Dados cadastrais do estúdio salvos com sucesso!")

    def _save_security_info(self):
        with get_db() as db:
            data = {
                "max_login_attempts": str(self.sp_max_attempts.value()),
                "lockout_minutes": str(self.sp_lockout_min.value())
            }
            for k, v in data.items():
                s = db.query(SystemSetting).filter_by(key=k).first()
                if not s:
                    s = SystemSetting(key=k, value=v)
                    db.add(s)
                else:
                    s.value = v
            db.commit()

        QMessageBox.information(self, "Sucesso", "Parâmetros de segurança atualizados com sucesso!")

    def _save_smtp_info(self):
        sec_idx = self.cb_smtp_security.currentIndex()
        use_tls = "true" if sec_idx == 0 else "false"
        use_ssl = "true" if sec_idx == 1 else "false"

        data = {
            "smtp_server": self.txt_smtp_server.text().strip(),
            "smtp_port": str(self.sp_smtp_port.value()),
            "smtp_from": self.txt_smtp_from.text().strip(),
            "smtp_user": self.txt_smtp_user.text().strip(),
            "smtp_password": self.txt_smtp_pwd.text(),
            "smtp_use_tls": use_tls,
            "smtp_use_ssl": use_ssl
        }

        with get_db() as db:
            for k, v in data.items():
                s = db.query(SystemSetting).filter_by(key=k).first()
                if not s:
                    s = SystemSetting(key=k, value=v)
                    db.add(s)
                else:
                    s.value = v
            db.commit()

            session = current_session()
            log_audit("SMTP_SETTINGS_UPDATED", "Configurações de servidor SMTP atualizadas.", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Configurações SMTP salvas com sucesso no banco de dados!")

    def _test_smtp(self):
        server = self.txt_smtp_server.text().strip()
        port = self.sp_smtp_port.value()
        user = self.txt_smtp_user.text().strip()
        pwd = self.txt_smtp_pwd.text()
        sec_idx = self.cb_smtp_security.currentIndex()
        use_tls = (sec_idx == 0)
        use_ssl = (sec_idx == 1)

        if not server:
            QMessageBox.warning(self, "Atenção", "Preencha o servidor SMTP antes de testar.")
            return

        to_email, ok = QInputDialog.getText(
            self,
            "Testar Envio de E-mail SMTP",
            "Digite o e-mail de destino para receber a mensagem de teste:",
            text=self.txt_smtp_from.text().strip() or user
        )
        if not ok or not to_email.strip():
            return

        success, msg = test_smtp_settings(
            server=server,
            port=port,
            user=user,
            password=pwd,
            use_tls=use_tls,
            use_ssl=use_ssl,
            to_email=to_email.strip()
        )

        if success:
            QMessageBox.information(self, "Teste Concluído", msg)
        else:
            QMessageBox.critical(self, "Falha no Envio", f"O teste de conexão SMTP falhou:\n\n{msg}")

    def _open_registration_requests(self):
        from src.ui.dialogs.registration_requests_dialog import RegistrationRequestsDialog
        dlg = RegistrationRequestsDialog(self)
        dlg.exec()

    def _create_backup(self):
        folder = QFileDialog.getExistingDirectory(self, "Escolher Pasta de Destino do Backup")
        target_path = Path(folder) if folder else None

        ok, msg = BackupManager.create_backup(target_path)
        if ok:
            QMessageBox.information(self, "Backup Concluído", f"Backup gerado com sucesso em:\n{msg}")
            self.load_backups_list()
        else:
            QMessageBox.critical(self, "Erro no Backup", msg)

    def _restore_backup(self):
        reply = QMessageBox.warning(
            self, "Restaurar Backup",
            "ATENÇÃO: A restauração substituirá os dados atuais pelo backup selecionado!\n"
            "Um snapshot de segurança dos dados atuais será criado antes da substituição.\n\n"
            "Deseja prosseguir?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        file_path, _ = QFileDialog.getOpenFileName(self, "Selecionar Arquivo de Backup ZIP", "", "Backup (*.zip)")
        if not file_path:
            return

        ok, msg = BackupManager.restore_backup(file_path)
        if ok:
            QMessageBox.information(self, "Sucesso", msg)
            self.load_settings()
            self.load_backups_list()
        else:
            QMessageBox.critical(self, "Erro de Restauração", msg)

    def _open_mobile_sync_dialog(self):
        dlg = MobileSyncDialog(self)
        dlg.exec()

    def _open_pairing_dialog(self):
        dlg = DevicePairingDialog(self)
        dlg.exec()
