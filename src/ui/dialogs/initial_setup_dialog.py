from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame
)
from PySide6.QtCore import Qt
from src.database.connection import get_db, has_admin_user
from src.database.models import User, Role, Employee
from src.auth.security import hash_password, log_audit
from src.ui.theme import COLORS


class InitialSetupDialog(QDialog):
    """
    Mandatory first-access administrative account creation dialog.
    Triggered only when no administrator account exists in the database.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Studio Manager — Configuração do Administrador")
        self.setFixedSize(480, 580)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self._check_forbidden_access()
        self._init_ui()

    def _check_forbidden_access(self):
        """Prevent setup if an admin already exists (security lock)."""
        if has_admin_user():
            QMessageBox.critical(
                self, "Acesso Negado",
                "A configuração inicial já foi realizada anteriormente.\n"
                "Não é permitido sobrescrever o administrador existente."
            )
            self.reject()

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
        
        lbl_app = QLabel("CONFIGURAÇÃO INICIAL")
        lbl_app.setAlignment(Qt.AlignCenter)
        lbl_app.setStyleSheet(f"color: {COLORS['primary_hover']}; font-weight: 900; font-size: 24px; letter-spacing: 1px;")
        
        lbl_sub = QLabel("Criação da conta principal de administrador")
        lbl_sub.setAlignment(Qt.AlignCenter)
        lbl_sub.setStyleSheet(f"color: {COLORS['warning']}; font-size: 12px; font-weight: 600;")

        h_layout.addWidget(lbl_logo)
        h_layout.addWidget(lbl_app)
        h_layout.addWidget(lbl_sub)
        main_layout.addWidget(header_frame)

        # Information notice
        lbl_info = QLabel(
            "Defina suas credenciais personalizadas de acesso administrativo.\n"
            "O e-mail será utilizado para recuperação segura de senha via código."
        )
        lbl_info.setAlignment(Qt.AlignCenter)
        lbl_info.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px; line-height: 1.3;")
        main_layout.addWidget(lbl_info)

        # Form Fields Frame
        form_frame = QFrame()
        f_layout = QVBoxLayout(form_frame)
        f_layout.setContentsMargins(0, 4, 0, 4)
        f_layout.setSpacing(10)

        # 1. Full Name
        f_layout.addWidget(QLabel("Nome Completo do Administrador *: "))
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Ex: Carlos Silva")
        f_layout.addWidget(self.txt_name)

        # 2. Email (Mandatory for recovery)
        f_layout.addWidget(QLabel("E-mail para Acesso e Recuperação *: "))
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("admin@estudio.com.br")
        f_layout.addWidget(self.txt_email)

        # 3. Username
        f_layout.addWidget(QLabel("Nome de Usuário (Login) *: "))
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("Escolha seu login de acesso (sem espaços)")
        f_layout.addWidget(self.txt_username)

        # 4. Password
        f_layout.addWidget(QLabel("Senha de Acesso *: "))
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_password.setPlaceholderText("Mínimo de 6 caracteres")
        f_layout.addWidget(self.txt_password)

        # 5. Confirm Password
        f_layout.addWidget(QLabel("Confirmação da Senha *: "))
        self.txt_confirm = QLineEdit()
        self.txt_confirm.setEchoMode(QLineEdit.Password)
        self.txt_confirm.setPlaceholderText("Repita exatamente a mesma senha")
        f_layout.addWidget(self.txt_confirm)

        main_layout.addWidget(form_frame)

        # Action Button
        self.btn_submit = QPushButton("Concluir Configuração e Ir para Login")
        self.btn_submit.setObjectName("primary")
        self.btn_submit.setFixedHeight(44)
        self.btn_submit.clicked.connect(self._create_admin_account)
        self.txt_confirm.returnPressed.connect(self._create_admin_account)
        main_layout.addWidget(self.btn_submit)

        # Footer security badge
        lbl_security = QLabel("🔒 Criptografia Argon2/Bcrypt • Permissões Totais • Procedimento Único")
        lbl_security.setAlignment(Qt.AlignCenter)
        lbl_security.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px;")
        main_layout.addWidget(lbl_security)

    def _create_admin_account(self):
        # Double-check that no admin was created in the meantime
        if has_admin_user():
            QMessageBox.critical(self, "Acesso Negado", "Já existe um administrador cadastrado no sistema.")
            self.reject()
            return

        name = self.txt_name.text().strip()
        email = self.txt_email.text().strip().lower()
        username = self.txt_username.text().strip().lower()
        pwd = self.txt_password.text()
        pwd_confirm = self.txt_confirm.text()

        # Validations
        if not name:
            QMessageBox.warning(self, "Campo Obrigatório", "Por favor, informe o Nome Completo do Administrador.")
            self.txt_name.setFocus()
            return

        if not email or "@" not in email or "." not in email:
            QMessageBox.warning(self, "E-mail Obrigatório", "Por favor, informe um endereço de e-mail válido para a conta de administrador.")
            self.txt_email.setFocus()
            return

        if not username:
            QMessageBox.warning(self, "Campo Obrigatório", "Por favor, defina um Nome de Usuário (Login) para o acesso.")
            self.txt_username.setFocus()
            return

        if " " in username:
            QMessageBox.warning(self, "Login Inválido", "O nome de usuário não pode conter espaços.")
            self.txt_username.setFocus()
            return

        if len(username) < 3:
            QMessageBox.warning(self, "Login Inválido", "O nome de usuário deve possuir no mínimo 3 caracteres.")
            self.txt_username.setFocus()
            return

        if not pwd:
            QMessageBox.warning(self, "Campo Obrigatório", "Por favor, digite a sua senha de acesso.")
            self.txt_password.setFocus()
            return

        if len(pwd) < 6:
            QMessageBox.warning(self, "Senha Fraca", "A senha do administrador deve possuir no mínimo 6 caracteres.")
            self.txt_password.setFocus()
            return

        if pwd != pwd_confirm:
            QMessageBox.warning(self, "Senhas Divergentes", "A senha e a confirmação de senha não coincidem. Digite novamente.")
            self.txt_confirm.setFocus()
            return

        with get_db() as db:
            # Check duplicate username
            existing_u = db.query(User).filter(User.username.ilike(username)).first()
            if existing_u:
                QMessageBox.warning(self, "Login Já Existente", f"O nome de usuário '{username}' já está em uso. Escolha outro.")
                self.txt_username.setFocus()
                return

            # 1. Fetch Administrator Role
            admin_role = db.query(Role).filter_by(name="Administrador").first()
            if not admin_role:
                QMessageBox.critical(self, "Erro no Banco", "O perfil de Administrador não foi localizado no banco de dados.")
                return

            # 2. Hash password with bcrypt
            pwd_hashed = hash_password(pwd)

            # 3. Create User with Full Permissions
            admin_user = User(
                username=username,
                password_hash=pwd_hashed,
                full_name=name,
                email=email,
                role_id=admin_role.id,
                active=True,
                approval_status="APPROVED",
                requested_role="Administrador",
                must_change_password=False
            )
            db.add(admin_user)
            db.flush()

            # 4. Create linked Employee profile for the administrator
            emp = db.query(Employee).filter_by(user_id=admin_user.id).first()
            if not emp:
                emp = Employee(
                    user_id=admin_user.id,
                    name=name,
                    email=email,
                    role_name="Administrador",
                    active=True
                )
                db.add(emp)

            db.commit()
            log_audit(
                "INITIAL_ADMIN_SETUP_COMPLETED",
                f"Conta de administrador inicial '{username}' ({name}) criada com sucesso com e-mail '{email}'.",
                admin_user.id,
                username
            )

        # Inform the user
        msg = (
            f"Parabéns, {name}!\n\n"
            f"A conta de administrador '{username}' foi criada com sucesso com permissões totais.\n\n"
            f"O e-mail '{email}' foi registrado e está vinculado à recuperação segura de senha.\n\n"
            f"Você será redirecionado para a tela de login. Digite suas credenciais para entrar no sistema."
        )
        QMessageBox.information(self, "Configuração Concluída", msg)

        # Accept closes the InitialSetupDialog and returns to main()
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(
            self.txt_name.text().strip() or
            self.txt_email.text().strip() or
            self.txt_username.text().strip() or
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
