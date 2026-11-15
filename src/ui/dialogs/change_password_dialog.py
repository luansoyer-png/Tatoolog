from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox, QFrame
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import User
from src.auth.security import hash_password, verify_password, log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class ChangePasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Alterar Senha de Acesso")
        self.setFixedSize(380, 360)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        lbl_title = QLabel("Alteração de Senha")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 18px; font-weight: 700;")
        layout.addWidget(lbl_title)

        lbl_desc = QLabel("Por motivos de segurança, escolha uma senha forte.")
        lbl_desc.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px;")
        layout.addWidget(lbl_desc)

        layout.addWidget(QLabel("Senha Atual:"))
        self.txt_current = QLineEdit()
        self.txt_current.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.txt_current)

        layout.addWidget(QLabel("Nova Senha:"))
        self.txt_new = QLineEdit()
        self.txt_new.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.txt_new)

        layout.addWidget(QLabel("Confirmar Nova Senha:"))
        self.txt_confirm = QLineEdit()
        self.txt_confirm.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.txt_confirm)

        layout.addSpacing(10)
        self.btn_save = QPushButton("Salvar Nova Senha")
        self.btn_save.setObjectName("primary")
        self.btn_save.setFixedHeight(38)
        self.btn_save.clicked.connect(self._save)
        layout.addWidget(self.btn_save)

    def _save(self):
        current_pwd = self.txt_current.text()
        new_pwd = self.txt_new.text()
        confirm_pwd = self.txt_confirm.text()

        if not current_pwd or not new_pwd:
            QMessageBox.warning(self, "Atenção", "Preencha todos os campos de senha.")
            return

        if len(new_pwd) < 6:
            QMessageBox.warning(self, "Atenção", "A nova senha deve ter no mínimo 6 caracteres.")
            return

        if new_pwd != confirm_pwd:
            QMessageBox.warning(self, "Atenção", "A nova senha e a confirmação não conferem.")
            return

        session = current_session()
        with get_db() as db:
            user = db.query(User).filter_by(id=session.user_id).first()
            if not user or not verify_password(current_pwd, user.password_hash):
                QMessageBox.critical(self, "Erro", "Senha atual incorreta.")
                return

            user.password_hash = hash_password(new_pwd)
            user.must_change_password = False
            log_audit("PASSWORD_CHANGE", "Senha alterada com sucesso pelo próprio usuário.", user.id, user.username)

        QMessageBox.information(self, "Sucesso", "Senha alterada com sucesso!")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(self.txt_current.text() or self.txt_new.text() or self.txt_confirm.text())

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

