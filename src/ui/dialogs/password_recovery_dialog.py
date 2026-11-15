from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame, QStackedWidget
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont

from src.auth.recovery_service import (
    request_password_recovery, verify_recovery_code, complete_password_reset
)
from src.ui.theme import COLORS


class PasswordRecoveryDialog(QDialog):
    """
    Complete Email Verification Code Password Recovery Dialog.
    Replaces the deprecated master-key recovery system.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Recuperação de Senha — Studio Manager")
        self.setFixedSize(480, 500)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.current_email = ""
        self.verified_code_id = None

        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 24, 28, 24)
        main_layout.setSpacing(14)

        # Header branding
        lbl_title = QLabel("RECUPERAÇÃO DE SENHA")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 800; letter-spacing: 0.5px;")
        main_layout.addWidget(lbl_title)

        self.lbl_step_indicator = QLabel("Etapa 1 de 3: Identificação por E-mail")
        self.lbl_step_indicator.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-size: 12px; font-weight: 700;")
        main_layout.addWidget(self.lbl_step_indicator)

        # Stacked Pages for 3-step wizard
        self.stack = QStackedWidget()

        # ==========================================
        # STEP 1: Enter Email
        # ==========================================
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 8, 0, 8)
        l1.setSpacing(12)

        lbl_p1_info = QLabel(
            "Informe o endereço de e-mail cadastrado na sua conta.\n"
            "Enviaremos um código numérico de 6 dígitos para verificação de identidade."
        )
        lbl_p1_info.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        lbl_p1_info.setWordWrap(True)
        l1.addWidget(lbl_p1_info)

        l1.addWidget(QLabel("E-mail Cadastrado *: "))
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("exemplo@estudio.com.br")
        self.txt_email.returnPressed.connect(self._handle_send_code)
        l1.addWidget(self.txt_email)

        l1.addStretch()

        b1_box = QHBoxLayout()
        btn_cancel1 = QPushButton("Cancelar")
        btn_cancel1.clicked.connect(self.reject)
        b1_box.addWidget(btn_cancel1)

        self.btn_send_code = QPushButton("Enviar Código de Verificação")
        self.btn_send_code.setObjectName("primary")
        self.btn_send_code.setFixedHeight(40)
        self.btn_send_code.clicked.connect(self._handle_send_code)
        b1_box.addWidget(self.btn_send_code)
        l1.addLayout(b1_box)

        self.stack.addWidget(p1)

        # ==========================================
        # STEP 2: Enter Verification Code
        # ==========================================
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.setContentsMargins(0, 8, 0, 8)
        l2.setSpacing(12)

        self.lbl_p2_info = QLabel("Um código de 6 dígitos foi enviado para o seu e-mail.\nEle expira em 10 minutos.")
        self.lbl_p2_info.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        self.lbl_p2_info.setWordWrap(True)
        l2.addWidget(self.lbl_p2_info)

        l2.addWidget(QLabel("Digite o Código de 6 Dígitos *: "))
        self.txt_code = QLineEdit()
        self.txt_code.setMaxLength(6)
        self.txt_code.setAlignment(Qt.AlignCenter)
        self.txt_code.setPlaceholderText("000000")
        f = QFont("Consolas", 20, QFont.Bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 8)
        self.txt_code.setFont(f)
        self.txt_code.setStyleSheet(f"background-color: {COLORS['bg_input']}; color: {COLORS['primary_hover']}; padding: 6px;")
        self.txt_code.returnPressed.connect(self._handle_verify_code)
        l2.addWidget(self.txt_code)

        lbl_p2_sec = QLabel("⚠️ O código é de uso único. Máximo de 5 tentativas de validação.")
        lbl_p2_sec.setStyleSheet(f"color: {COLORS['warning']}; font-size: 11px;")
        l2.addWidget(lbl_p2_sec)

        l2.addStretch()

        b2_box = QHBoxLayout()
        btn_back2 = QPushButton("Voltar")
        btn_back2.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        b2_box.addWidget(btn_back2)

        self.btn_resend = QPushButton("Reenviar Código")
        self.btn_resend.clicked.connect(self._handle_resend_code)
        b2_box.addWidget(self.btn_resend)

        self.btn_verify = QPushButton("Validar Código")
        self.btn_verify.setObjectName("primary")
        self.btn_verify.setFixedHeight(40)
        self.btn_verify.clicked.connect(self._handle_verify_code)
        b2_box.addWidget(self.btn_verify)
        l2.addLayout(b2_box)

        self.stack.addWidget(p2)

        # ==========================================
        # STEP 3: Define New Password
        # ==========================================
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        l3.setContentsMargins(0, 8, 0, 8)
        l3.setSpacing(12)

        lbl_p3_info = QLabel("Código validado com sucesso! Crie agora a sua nova senha de acesso.")
        lbl_p3_info.setStyleSheet(f"color: {COLORS['success']}; font-size: 12px; font-weight: 700;")
        l3.addWidget(lbl_p3_info)

        l3.addWidget(QLabel("Nova Senha *: "))
        self.txt_new_pwd = QLineEdit()
        self.txt_new_pwd.setEchoMode(QLineEdit.Password)
        self.txt_new_pwd.setPlaceholderText("Mínimo de 6 caracteres")
        l3.addWidget(self.txt_new_pwd)

        l3.addWidget(QLabel("Confirmar Nova Senha *: "))
        self.txt_confirm_pwd = QLineEdit()
        self.txt_confirm_pwd.setEchoMode(QLineEdit.Password)
        self.txt_confirm_pwd.setPlaceholderText("Repita exatamente a nova senha")
        self.txt_confirm_pwd.returnPressed.connect(self._handle_save_password)
        l3.addWidget(self.txt_confirm_pwd)

        l3.addStretch()

        b3_box = QHBoxLayout()
        btn_cancel3 = QPushButton("Cancelar")
        btn_cancel3.clicked.connect(self.reject)
        b3_box.addWidget(btn_cancel3)

        self.btn_save_pwd = QPushButton("Salvar Nova Senha e Concluir")
        self.btn_save_pwd.setObjectName("primary")
        self.btn_save_pwd.setFixedHeight(40)
        self.btn_save_pwd.clicked.connect(self._handle_save_password)
        b3_box.addWidget(self.btn_save_pwd)
        l3.addLayout(b3_box)

        self.stack.addWidget(p3)

        main_layout.addWidget(self.stack)

    def _handle_send_code(self):
        email = self.txt_email.text().strip()
        if not email:
            QMessageBox.warning(self, "Atenção", "Por favor, informe seu e-mail cadastrado.")
            return

        ok, msg = request_password_recovery(email)
        if not ok:
            QMessageBox.warning(self, "Aviso", msg)
            return

        self.current_email = email
        QMessageBox.information(self, "Código Enviado", msg)
        self.lbl_step_indicator.setText("Etapa 2 de 3: Confirmação do Código de 6 Dígitos")
        self.lbl_p2_info.setText(f"Enviamos um código de 6 dígitos para:\n{email}\n(Válido por 10 minutos)")
        self.txt_code.clear()
        self.stack.setCurrentIndex(1)
        self.txt_code.setFocus()

    def _handle_resend_code(self):
        if not self.current_email:
            return
        ok, msg = request_password_recovery(self.current_email)
        if ok:
            QMessageBox.information(self, "Reenvio", msg)
        else:
            QMessageBox.warning(self, "Aviso", msg)

    def _handle_verify_code(self):
        code = self.txt_code.text().strip()
        if not code or len(code) != 6:
            QMessageBox.warning(self, "Código Incompleto", "Digite o código completo com os 6 dígitos recebidos.")
            return

        ok, msg, code_id = verify_recovery_code(self.current_email, code)
        if not ok:
            QMessageBox.warning(self, "Verificação Falhou", msg)
            return

        self.verified_code_id = code_id
        self.lbl_step_indicator.setText("Etapa 3 de 3: Definição da Nova Senha")
        self.stack.setCurrentIndex(2)
        self.txt_new_pwd.setFocus()

    def _handle_save_password(self):
        new_pwd = self.txt_new_pwd.text()
        confirm_pwd = self.txt_confirm_pwd.text()

        if not self.verified_code_id:
            QMessageBox.critical(self, "Erro", "Sessão de verificação inválida.")
            return

        ok, msg = complete_password_reset(self.verified_code_id, new_pwd, confirm_pwd)
        if not ok:
            QMessageBox.warning(self, "Atenção", msg)
            return

        QMessageBox.information(
            self,
            "Sucesso",
            f"{msg}\n\nVocê será redirecionado para a tela de login."
        )
        self.accept()

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()

