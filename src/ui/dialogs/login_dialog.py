from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame
)
from PySide6.QtCore import Qt
from src.auth.security import authenticate_user
from src.auth.session import current_session
from src.ui.dialogs.password_recovery_dialog import PasswordRecoveryDialog
from src.ui.theme import COLORS


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Studio Manager — Acesso ao Sistema")
        self.setFixedSize(440, 520)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(32, 28, 32, 28)
        main_layout.setSpacing(14)

        # Header branding
        header_frame = QFrame()
        h_layout = QVBoxLayout(header_frame)
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(4)
        h_layout.setAlignment(Qt.AlignCenter)

        lbl_logo = QLabel("TATUAGEM & PIERCING")
        lbl_logo.setAlignment(Qt.AlignCenter)
        lbl_logo.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-weight: 800; font-size: 11px; letter-spacing: 2px;")
        
        lbl_app = QLabel("STUDIO MANAGER")
        lbl_app.setAlignment(Qt.AlignCenter)
        lbl_app.setStyleSheet(f"color: {COLORS['primary_hover']}; font-weight: 900; font-size: 26px; letter-spacing: 1px;")
        
        self.lbl_subtitle = QLabel("Informe suas credenciais para acessar")
        self.lbl_subtitle.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        self.lbl_subtitle.setAlignment(Qt.AlignCenter)

        h_layout.addWidget(lbl_logo)
        h_layout.addWidget(lbl_app)
        h_layout.addWidget(self.lbl_subtitle)
        main_layout.addWidget(header_frame)

        # Form Fields
        form_frame = QFrame()
        f_layout = QVBoxLayout(form_frame)
        f_layout.setContentsMargins(0, 8, 0, 8)
        f_layout.setSpacing(10)

        lbl_user = QLabel("Usuário de Acesso:")
        lbl_user.setStyleSheet(f"color: {COLORS['text_secondary']}; font-weight: 600;")
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("Digite seu login")
        f_layout.addWidget(lbl_user)
        f_layout.addWidget(self.txt_username)

        lbl_pass = QLabel("Senha:")
        lbl_pass.setStyleSheet(f"color: {COLORS['text_secondary']}; font-weight: 600;")
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_password.setPlaceholderText("Digite sua senha")
        f_layout.addWidget(lbl_pass)
        f_layout.addWidget(self.txt_password)

        main_layout.addWidget(form_frame)

        # Action Buttons
        self.btn_login = QPushButton("Entrar no Sistema")
        self.btn_login.setObjectName("primary")
        self.btn_login.setFixedHeight(42)
        self.btn_login.clicked.connect(self._handle_login)
        self.txt_password.returnPressed.connect(self._handle_login)
        main_layout.addWidget(self.btn_login)

        # "Criar novo cadastro" Button
        self.btn_register = QPushButton("📝 Criar novo cadastro")
        self.btn_register.setFixedHeight(38)
        self.btn_register.setCursor(Qt.PointingHandCursor)
        self.btn_register.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                border: 1px solid {COLORS['primary']};
                color: {COLORS['primary_hover']};
                font-weight: 700;
                font-size: 13px;
                border-radius: 6px;
                padding: 6px 14px;
            }}
            QPushButton:hover {{
                background-color: rgba(139, 92, 246, 0.18);
                border-color: {COLORS['primary_hover']};
                color: #ffffff;
            }}
        """)
        self.btn_register.clicked.connect(self._open_register)
        main_layout.addWidget(self.btn_register)

        # Password Recovery Link Button (Email verification code)
        btn_recover = QPushButton("🔑 Esqueci minha senha")
        btn_recover.setStyleSheet(f"background: transparent; border: none; color: {COLORS['text_muted']}; font-size: 11px; text-decoration: underline;")
        btn_recover.setCursor(Qt.PointingHandCursor)
        btn_recover.clicked.connect(self._open_recovery)
        main_layout.addWidget(btn_recover, alignment=Qt.AlignCenter)

        # Footer info
        lbl_footer = QLabel("Sistema Seguro • Autenticação com Criptografia • Local")
        lbl_footer.setAlignment(Qt.AlignCenter)
        lbl_footer.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px;")
        main_layout.addWidget(lbl_footer)

    def _handle_login(self):
        username = self.txt_username.text().strip()
        pwd = self.txt_password.text()

        if not username or not pwd:
            QMessageBox.warning(self, "Atenção", "Informe o usuário e a senha para continuar.")
            return

        user, err = authenticate_user(username, pwd)
        if err:
            QMessageBox.warning(self, "Falha de Autenticação", err)
            return

        current_session().set_user(user)
        self.accept()

    def _open_register(self):
        from src.ui.dialogs.register_dialog import RegisterUserDialog
        dlg = RegisterUserDialog(self)
        dlg.exec()

    def _open_recovery(self):
        dlg = PasswordRecoveryDialog(self)
        dlg.exec()

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()
