from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QCheckBox, QPushButton, QMessageBox, QScrollArea, QWidget,
    QLineEdit, QInputDialog, QFrame
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import Role
from src.config import PERMISSION_LABELS
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class RolesPermissionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gerenciar Cargos e Permissões")
        self.setFixedSize(720, 600)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.chk_map = {}
        self.current_role_id = None
        self._init_ui()
        self._load_roles()

    def _init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(16)

        # Left Column: Roles list
        left_box = QFrame()
        left_box.setObjectName("card")
        l_layout = QVBoxLayout(left_box)
        l_layout.setContentsMargins(10, 10, 10, 10)
        l_layout.setSpacing(8)

        lbl_roles = QLabel("Cargos Cadastrados:")
        lbl_roles.setStyleSheet(f"font-weight: 700; color: {COLORS['primary_hover']};")
        l_layout.addWidget(lbl_roles)

        self.list_roles = QListWidget()
        self.list_roles.currentRowChanged.connect(self._on_role_selected)
        l_layout.addWidget(self.list_roles)

        btn_new_role = QPushButton("+ Novo Cargo")
        btn_new_role.clicked.connect(self._create_new_role)
        l_layout.addWidget(btn_new_role)

        main_layout.addWidget(left_box, 1)

        # Right Column: Permissions for selected role
        right_box = QFrame()
        right_box.setObjectName("card")
        r_layout = QVBoxLayout(right_box)
        r_layout.setContentsMargins(14, 14, 14, 14)
        r_layout.setSpacing(10)

        self.lbl_selected_role = QLabel("Selecione um cargo à esquerda")
        self.lbl_selected_role.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {COLORS['text_primary']};")
        r_layout.addWidget(self.lbl_selected_role)

        # Scroll area for permissions checkboxes
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll_content = QWidget()
        self.perms_layout = QVBoxLayout(scroll_content)
        self.perms_layout.setSpacing(8)

        for key, label_text in PERMISSION_LABELS.items():
            chk = QCheckBox(f"{label_text}  ({key})")
            self.chk_map[key] = chk
            self.perms_layout.addWidget(chk)

        self.perms_layout.addStretch()
        scroll.setWidget(scroll_content)
        r_layout.addWidget(scroll)

        # Save button
        b_layout = QHBoxLayout()
        b_layout.addStretch()
        self.btn_save_perms = QPushButton("Salvar Permissões do Cargo")
        self.btn_save_perms.setObjectName("primary")
        self.btn_save_perms.clicked.connect(self._save_permissions)
        b_layout.addWidget(self.btn_save_perms)

        r_layout.addLayout(b_layout)
        main_layout.addWidget(right_box, 2)

    def _load_roles(self):
        self.list_roles.clear()
        with get_db() as db:
            roles = db.query(Role).all()
            for r in roles:
                self.list_roles.addItem(r.name)
        if self.list_roles.count() > 0:
            self.list_roles.setCurrentRow(0)

    def _on_role_selected(self, row: int):
        if row < 0:
            return
        role_name = self.list_roles.item(row).text()
        with get_db() as db:
            r = db.query(Role).filter_by(name=role_name).first()
            if not r:
                return
            self.current_role_id = r.id
            self.lbl_selected_role.setText(f"Permissões para: {r.name}")
            perms = r.permissions
            is_admin = (r.name == "Administrador")

            for key, chk in self.chk_map.items():
                if is_admin:
                    chk.setChecked(True)
                    chk.setEnabled(False)
                else:
                    chk.setEnabled(True)
                    chk.setChecked(bool(perms.get(key, False)))

    def _create_new_role(self):
        name, ok = QInputDialog.getText(self, "Novo Cargo", "Nome do novo cargo:")
        if not ok or not name.strip():
            return
        name = name.strip()

        with get_db() as db:
            existing = db.query(Role).filter_by(name=name).first()
            if existing:
                QMessageBox.warning(self, "Atenção", "Já existe um cargo com esse nome.")
                return
            r = Role(name=name, description="Cargo personalizado", is_system=False)
            r.permissions = {}
            db.add(r)
            db.commit()

        self._load_roles()
        # Select the newly created role
        items = self.list_roles.findItems(name, Qt.MatchExactly)
        if items:
            self.list_roles.setCurrentItem(items[0])

    def _save_permissions(self):
        if not self.current_role_id:
            return
        session = current_session()
        with get_db() as db:
            r = db.query(Role).filter_by(id=self.current_role_id).first()
            if not r:
                return
            if r.name == "Administrador":
                QMessageBox.information(self, "Informação", "O cargo Administrador possui acesso total irrestrito.")
                return

            new_perms = {}
            for key, chk in self.chk_map.items():
                new_perms[key] = chk.isChecked()

            r.permissions = new_perms
            db.commit()
            log_audit("ROLE_PERMISSIONS_UPDATED", f"Permissões do cargo '{r.name}' foram atualizadas.", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Permissões salvas com sucesso!")

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()

