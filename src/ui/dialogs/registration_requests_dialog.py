from datetime import datetime
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QComboBox, QFrame, QDialogButtonBox, QWidget
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont
from src.database.connection import get_db
from src.database.models import User, Role, Employee
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class EditUserRoleDialog(QDialog):
    """Sub-dialog to change the role of a user before or after approval."""
    def __init__(self, user_id: int, parent=None):
        super().__init__(parent)
        self.user_id = user_id
        self.setWindowTitle("Editar Cargo & Permissões do Usuário")
        self.setFixedSize(400, 260)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        self._load_user_role()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.lbl_user_name = QLabel("Usuário: Carregando...")
        self.lbl_user_name.setStyleSheet(f"font-weight: 700; color: {COLORS['primary_hover']}; font-size: 14px;")
        layout.addWidget(self.lbl_user_name)

        layout.addWidget(QLabel("Selecione o Cargo / Função do Usuário:"))
        self.cb_roles = QComboBox()
        layout.addWidget(self.cb_roles)

        layout.addStretch()

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_cancel)

        btn_save = QPushButton("Salvar Alteração")
        btn_save.setObjectName("primary")
        btn_save.clicked.connect(self._save)
        btn_box.addWidget(btn_save)

        layout.addLayout(btn_box)

    def _load_user_role(self):
        with get_db() as db:
            user = db.query(User).filter_by(id=self.user_id).first()
            if not user:
                return
            self.lbl_user_name.setText(f"Usuário: {user.full_name} (@{user.username})")
            roles = db.query(Role).all()
            for r in roles:
                self.cb_roles.addItem(r.name, r.id)

            if user.role_id:
                idx = self.cb_roles.findData(user.role_id)
                if idx >= 0:
                    self.cb_roles.setCurrentIndex(idx)

    def _save(self):
        new_role_id = self.cb_roles.currentData()
        new_role_name = self.cb_roles.currentText()
        session = current_session()
        with get_db() as db:
            user = db.query(User).filter_by(id=self.user_id).first()
            if user:
                user.role_id = new_role_id
                user.requested_role = new_role_name
                if user.employee:
                    user.employee.role_name = new_role_name
                db.commit()
                log_audit("USER_ROLE_CHANGED", f"Cargo do usuário '{user.username}' alterado para '{new_role_name}'.", session.user_id, session.username)
        QMessageBox.information(self, "Sucesso", f"O cargo do usuário foi atualizado para '{new_role_name}'.")
        self.accept()

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()


class RegistrationRequestsDialog(QDialog):
    """Administrative window for managing new employee account registration requests."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Solicitações de Cadastro — Painel Administrativo")
        self.setMinimumSize(920, 560)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._selected_user_id = None
        self._init_ui()
        self.load_requests()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(22, 20, 22, 20)
        main_layout.setSpacing(14)

        # Header Title
        header = QHBoxLayout()
        v_head = QVBoxLayout()
        lbl_title = QLabel("SOLICITAÇÕES DE CADASTRO")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 17px; font-weight: 800; letter-spacing: 0.5px;")
        lbl_sub = QLabel("Gerenciamento de solicitações de novos funcionários. Aprove, rejeite ou altere cargos e permissões.")
        lbl_sub.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        v_head.addWidget(lbl_title)
        v_head.addWidget(lbl_sub)
        header.addLayout(v_head)
        header.addStretch()

        btn_refresh = QPushButton("🔄 Atualizar")
        btn_refresh.clicked.connect(self.load_requests)
        header.addWidget(btn_refresh)
        main_layout.addLayout(header)

        # Top Filter Bar & Summary
        filter_box = QFrame()
        filter_box.setStyleSheet(f"background-color: {COLORS['bg_card']}; border: 1px solid {COLORS['border']}; border-radius: 8px; padding: 10px;")
        f_layout = QHBoxLayout(filter_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(14)

        f_layout.addWidget(QLabel("Filtrar por Status:"))
        self.cb_filter_status = QComboBox()
        self.cb_filter_status.addItems(["Todas as Solicitações", "Apenas Pendentes (Aguardando Aprovação)", "Aprovadas", "Rejeitadas"])
        self.cb_filter_status.currentIndexChanged.connect(self.load_requests)
        f_layout.addWidget(self.cb_filter_status)

        f_layout.addStretch()
        self.lbl_kpi_pending = QLabel("Pendentes: 0")
        self.lbl_kpi_pending.setStyleSheet("font-weight: 700; color: #f59e0b; font-size: 13px;")
        f_layout.addWidget(self.lbl_kpi_pending)

        main_layout.addWidget(filter_box)

        # Requests Table
        self.tbl_requests = QTableWidget(0, 7)
        self.tbl_requests.setHorizontalHeaderLabels([
            "ID", "Data da Solicitação", "Nome Completo", "Login (Usuário)", "E-mail", "Cargo Solicitado", "Status"
        ])
        self.tbl_requests.setColumnWidth(0, 46)
        self.tbl_requests.setColumnWidth(1, 140)
        self.tbl_requests.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_requests.setColumnWidth(3, 120)
        self.tbl_requests.setColumnWidth(4, 180)
        self.tbl_requests.setColumnWidth(5, 120)
        self.tbl_requests.setColumnWidth(6, 120)
        self.tbl_requests.itemSelectionChanged.connect(self._on_item_selected)
        main_layout.addWidget(self.tbl_requests)

        # Action Buttons Bar
        btn_bar = QHBoxLayout()
        btn_bar.setSpacing(10)

        self.btn_approve = QPushButton("✅ Aprovar Cadastro")
        self.btn_approve.setStyleSheet("background-color: #10b981; color: white; font-weight: 700; padding: 8px 16px; border-radius: 6px;")
        self.btn_approve.clicked.connect(self._approve_selected)
        btn_bar.addWidget(self.btn_approve)

        self.btn_reject = QPushButton("❌ Rejeitar Cadastro")
        self.btn_reject.setStyleSheet("background-color: #ef4444; color: white; font-weight: 700; padding: 8px 16px; border-radius: 6px;")
        self.btn_reject.clicked.connect(self._reject_selected)
        btn_bar.addWidget(self.btn_reject)

        self.btn_edit_role = QPushButton("✏️ Editar Cargo & Permissões")
        self.btn_edit_role.clicked.connect(self._edit_role_selected)
        btn_bar.addWidget(self.btn_edit_role)

        self.btn_delete = QPushButton("🗑️ Excluir Solicitação")
        self.btn_delete.clicked.connect(self._delete_selected)
        btn_bar.addWidget(self.btn_delete)

        btn_bar.addStretch()

        btn_close = QPushButton("Fechar")
        btn_close.clicked.connect(self.accept)
        btn_bar.addWidget(btn_close)

        main_layout.addLayout(btn_bar)

    def load_requests(self):
        filter_idx = self.cb_filter_status.currentIndex()
        self.tbl_requests.setRowCount(0)
        pending_count = 0

        with get_db() as db:
            users = db.query(User).order_by(User.id.desc()).all()

            for u in users:
                # Do not show administrator initial accounts in requests
                if u.role and u.role.name == "Administrador" and u.approval_status == "APPROVED":
                    continue

                status = u.approval_status or "APPROVED"
                if status == "PENDING":
                    pending_count += 1

                if filter_idx == 1 and status != "PENDING":
                    continue
                elif filter_idx == 2 and status != "APPROVED":
                    continue
                elif filter_idx == 3 and status != "REJECTED":
                    continue

                r = self.tbl_requests.rowCount()
                self.tbl_requests.insertRow(r)

                it_id = QTableWidgetItem(str(u.id))
                it_id.setData(Qt.UserRole, u.id)
                self.tbl_requests.setItem(r, 0, it_id)

                date_str = u.created_at.strftime("%d/%m/%Y %H:%M") if u.created_at else "—"
                self.tbl_requests.setItem(r, 1, QTableWidgetItem(date_str))
                self.tbl_requests.setItem(r, 2, QTableWidgetItem(u.full_name))
                self.tbl_requests.setItem(r, 3, QTableWidgetItem(u.username))
                self.tbl_requests.setItem(r, 4, QTableWidgetItem(u.email or "—"))

                role_display = u.requested_role or (u.role.name if u.role else "Não Definido")
                self.tbl_requests.setItem(r, 5, QTableWidgetItem(role_display))

                # Status item
                it_status = QTableWidgetItem()
                font = QFont()
                font.setBold(True)
                it_status.setFont(font)
                if status == "PENDING":
                    it_status.setText("⏳ PENDENTE")
                    it_status.setForeground(QColor("#f59e0b"))
                elif status == "APPROVED":
                    it_status.setText("✅ APROVADO")
                    it_status.setForeground(QColor("#10b981"))
                elif status == "REJECTED":
                    it_status.setText("❌ REJEITADO")
                    it_status.setForeground(QColor("#ef4444"))
                else:
                    it_status.setText(status)
                self.tbl_requests.setItem(r, 6, it_status)

        self.lbl_kpi_pending.setText(f"Pendentes de Análise: {pending_count}")

    def _on_item_selected(self):
        items = self.tbl_requests.selectedItems()
        if not items:
            self._selected_user_id = None
            return
        row = self.tbl_requests.currentRow()
        self._selected_user_id = self.tbl_requests.item(row, 0).data(Qt.UserRole)

    def _approve_selected(self):
        if not self._selected_user_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma solicitação na tabela para aprovar.")
            return

        session = current_session()
        with get_db() as db:
            u = db.query(User).filter_by(id=self._selected_user_id).first()
            if not u:
                return

            reply = QMessageBox.question(
                self,
                "Confirmar Aprovação",
                f"Deseja aprovar o acesso do usuário '{u.username}' ({u.full_name}) para o cargo '{u.requested_role or 'Funcionário'}'?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply != QMessageBox.Yes:
                return

            u.approval_status = "APPROVED"
            u.active = True
            u.approval_notes = f"Aprovado pelo administrador {session.username} em {datetime.now().strftime('%d/%m/%Y %H:%M')}."

            # Ensure Employee record is active
            if u.employee:
                u.employee.active = True
            else:
                emp = Employee(
                    user_id=u.id,
                    name=u.full_name,
                    email=u.email,
                    role_name=u.requested_role or "Tatuador",
                    active=True
                )
                db.add(emp)

            db.commit()
            log_audit(
                "USER_REGISTRATION_APPROVED",
                f"Cadastro do usuário '{u.username}' (ID: {u.id}) aprovado por {session.username}.",
                session.user_id,
                session.username
            )

        QMessageBox.information(
            self,
            "Cadastro Aprovado",
            f"O cadastro do usuário foi aprovado com sucesso!\nO funcionário já pode acessar o sistema com o login e senha cadastrados."
        )
        self.load_requests()

    def _reject_selected(self):
        if not self._selected_user_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma solicitação na tabela para rejeitar.")
            return

        session = current_session()
        with get_db() as db:
            u = db.query(User).filter_by(id=self._selected_user_id).first()
            if not u:
                return

            reply = QMessageBox.question(
                self,
                "Confirmar Rejeição",
                f"Tem certeza que deseja rejeitar o cadastro de '{u.username}' ({u.full_name})?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply != QMessageBox.Yes:
                return

            u.approval_status = "REJECTED"
            u.active = False
            u.approval_notes = f"Rejeitado pelo administrador {session.username} em {datetime.now().strftime('%d/%m/%Y %H:%M')}."
            if u.employee:
                u.employee.active = False
            db.commit()

            log_audit(
                "USER_REGISTRATION_REJECTED",
                f"Cadastro do usuário '{u.username}' rejeitado por {session.username}.",
                session.user_id,
                session.username
            )

        QMessageBox.information(
            self,
            "Solicitação Rejeitada",
            f"A solicitação de cadastro do usuário '{u.username}' foi rejeitada."
        )
        self.load_requests()

    def _edit_role_selected(self):
        if not self._selected_user_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma solicitação para editar.")
            return
        dlg = EditUserRoleDialog(self._selected_user_id, self)
        if dlg.exec():
            self.load_requests()

    def _delete_selected(self):
        if not self._selected_user_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma solicitação para excluir.")
            return

        reply = QMessageBox.question(
            self,
            "Excluir Solicitação",
            "Deseja excluir permanentemente este registro de solicitação?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            session = current_session()
            with get_db() as db:
                u = db.query(User).filter_by(id=self._selected_user_id).first()
                if u:
                    if u.employee:
                        db.delete(u.employee)
                    db.delete(u)
                    db.commit()
                    log_audit("USER_REGISTRATION_DELETED", f"Solicitação do usuário ID {self._selected_user_id} excluída por {session.username}.", session.user_id, session.username)
            self.load_requests()

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()

