import re
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QComboBox, QPushButton, QMessageBox, QFrame
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import User, Role, Employee
from src.auth.security import hash_password, log_audit
from src.ui.theme import COLORS


class RegisterUserDialog(QDialog):
    """Dialog for employee self-registration with admin approval requirement."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Criar Novo Cadastro — Studio Manager")
        self.setFixedSize(500, 560)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        self._load_available_roles()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 24, 30, 24)
        layout.setSpacing(12)

        # Header branding
        lbl_title = QLabel("NOVO CADASTRO DE FUNCIONÁRIO")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 800; letter-spacing: 0.5px;")
        layout.addWidget(lbl_title)

        info_box = QFrame()
        info_box.setStyleSheet(f"background-color: {COLORS['bg_card']}; border: 1px solid {COLORS['border']}; border-radius: 6px; padding: 8px;")
        ib_l = QVBoxLayout(info_box)
        ib_l.setContentsMargins(10, 8, 10, 8)
        lbl_info = QLabel("Preencha seus dados para solicitar acesso. Após o envio, o administrador do estúdio precisará aprovar sua conta antes do primeiro login.")
        lbl_info.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px;")
        lbl_info.setWordWrap(True)
        ib_l.addWidget(lbl_info)
        layout.addWidget(info_box)

        # Form
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        # 1. Full name
        grid.addWidget(QLabel("Nome Completo *:"), 0, 0)
        self.txt_full_name = QLineEdit()
        self.txt_full_name.setPlaceholderText("Ex: Carlos Silva")
        grid.addWidget(self.txt_full_name, 0, 1)

        # 2. Username
        grid.addWidget(QLabel("Nome de Usuário (Login) *:"), 1, 0)
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("Ex: carlossilva (sem espaços)")
        grid.addWidget(self.txt_username, 1, 1)

        # 3. Email
        grid.addWidget(QLabel("E-mail *:"), 2, 0)
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("carlos@exemplo.com")
        grid.addWidget(self.txt_email, 2, 1)

        # 4. Role
        grid.addWidget(QLabel("Cargo ou Função *:"), 3, 0)
        self.cb_role = QComboBox()
        grid.addWidget(self.cb_role, 3, 1)

        # 5. Password
        grid.addWidget(QLabel("Senha *:"), 4, 0)
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_password.setPlaceholderText("Mínimo de 6 caracteres")
        grid.addWidget(self.txt_password, 4, 1)

        # 6. Confirm password
        grid.addWidget(QLabel("Confirmar Senha *:"), 5, 0)
        self.txt_confirm_pwd = QLineEdit()
        self.txt_confirm_pwd.setEchoMode(QLineEdit.Password)
        self.txt_confirm_pwd.setPlaceholderText("Repita a senha digitada")
        grid.addWidget(self.txt_confirm_pwd, 5, 1)

        layout.addLayout(grid)
        layout.addSpacing(6)

        # Buttons
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(self.btn_cancel)

        self.btn_submit = QPushButton("Concluir Cadastro")
        self.btn_submit.setObjectName("primary")
        self.btn_submit.setFixedHeight(38)
        self.btn_submit.clicked.connect(self._handle_submit)
        btn_box.addWidget(self.btn_submit)

        layout.addLayout(btn_box)

    def _load_available_roles(self):
        """Load roles authorized for employee selection, excluding Administrator."""
        self.cb_role.clear()
        with get_db() as db:
            roles = db.query(Role).all()
            for r in roles:
                # Strictly exclude Administrator role
                if r.name.strip().lower() == "administrador":
                    continue
                self.cb_role.addItem(r.name, r.id)

        # If no non-admin roles exist yet in DB, add standard safe defaults
        if self.cb_role.count() == 0:
            for safe_role in ["Tatuador", "Piercer", "Recepcionista", "Estoquista", "Gerente", "Financeiro"]:
                self.cb_role.addItem(safe_role, None)

    def _handle_submit(self):
        full_name = self.txt_full_name.text().strip()
        username = self.txt_username.text().strip().lower()
        email = self.txt_email.text().strip().lower()
        pwd = self.txt_password.text()
        confirm_pwd = self.txt_confirm_pwd.text()
        role_name = self.cb_role.currentText()
        role_id = self.cb_role.currentData()

        # Validation 1: Required fields
        if not full_name or not username or not email or not pwd:
            QMessageBox.warning(self, "Atenção", "Todos os campos marcados com (*) são obrigatórios.")
            return

        if len(full_name) < 3:
            QMessageBox.warning(self, "Nome Inválido", "O nome completo deve conter ao menos 3 caracteres.")
            return

        # Validation 2: Username format
        if not re.match(r"^[a-zA-Z0-9_\.\-]+$", username):
            QMessageBox.warning(self, "Login Inválido", "O nome de usuário não pode conter espaços nem caracteres especiais.")
            return

        # Validation 3: Password rules
        if len(pwd) < 6:
            QMessageBox.warning(self, "Senha Fraca", "A senha deve ter no mínimo 6 caracteres.")
            return

        if pwd != confirm_pwd:
            QMessageBox.warning(self, "Confirmação Incorreta", "A senha e a confirmação de senha não coincidem.")
            return

        # Validation 4: Email basic format
        if "@" not in email or "." not in email:
            QMessageBox.warning(self, "E-mail Inválido", "Por favor, informe um endereço de e-mail válido.")
            return

        # Validation 5: Block Administrator role spoofing
        if role_name.strip().lower() == "administrador":
            QMessageBox.critical(self, "Ação Não Permitida", "Não é permitido solicitar conta de Administrador pelo cadastro inicial.")
            return

        with get_db() as db:
            # Check duplicate username
            existing = db.query(User).filter(User.username.ilike(username)).first()
            if existing:
                QMessageBox.warning(self, "Usuário Já Existe", f"O nome de usuário '{username}' já está em uso.\nPor favor, escolha outro.")
                return

            # If role_id is None, query it
            if not role_id:
                r_obj = db.query(Role).filter_by(name=role_name).first()
                role_id = r_obj.id if r_obj else None

            # Create User with approval_status = PENDING and active = False
            new_user = User(
                username=username,
                password_hash=hash_password(pwd),
                full_name=full_name,
                email=email,
                role_id=role_id,
                active=False,  # strictly inactive until approved
                approval_status="PENDING",
                requested_role=role_name,
                approval_notes=f"Solicitação enviada pelo formulário de cadastro para o cargo '{role_name}'."
            )
            db.add(new_user)
            db.flush()

            # Create preliminary Employee profile linked to this user
            new_emp = Employee(
                user_id=new_user.id,
                name=full_name,
                email=email,
                role_name=role_name,
                active=False
            )
            db.add(new_emp)
            db.commit()

            log_audit(
                "USER_REGISTRATION_REQUESTED",
                f"Novo cadastro de funcionário solicitado: '{username}' ({full_name}) para o cargo '{role_name}'.",
                new_user.id,
                username
            )

        # Requirement 8: Exibir mensagem exata
        QMessageBox.information(
            self,
            "Cadastro Realizado",
            "Cadastro realizado! Aguarde a aprovação do administrador."
        )
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(
            self.txt_full_name.text().strip() or
            self.txt_username.text().strip() or
            self.txt_email.text().strip() or
            self.txt_password.text().strip()
        )

    def reject(self):
        self.close()

    def closeEvent(self, event):
        if self._has_unsaved_changes():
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
        else:
            event.accept()
            super().reject()

