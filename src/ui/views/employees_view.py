from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import Employee, User
from src.ui.dialogs.employee_dialog import EmployeeDialog
from src.ui.dialogs.roles_permission_dialog import RolesPermissionDialog
from src.ui.dialogs.registration_requests_dialog import RegistrationRequestsDialog
from src.auth.session import current_session
from src.ui.theme import COLORS


class EmployeesView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_employee_id = None
        self._init_ui()
        self.load_employees()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("GESTÃO DE FUNCIONÁRIOS & ARTISTAS")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Equipe do estúdio, tatuadores, piercers, comissões e acessos")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_requests = QPushButton("🔔 Solicitações de Cadastro")
        self.btn_requests.clicked.connect(self._open_requests)
        header.addWidget(self.btn_requests)

        self.btn_roles = QPushButton("🛡️ Gerenciar Cargos & Permissões")
        self.btn_roles.clicked.connect(self._open_roles)
        header.addWidget(self.btn_roles)

        self.btn_new = QPushButton("+ Novo Funcionário")
        self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self._create_employee)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Search Bar
        s_layout = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Pesquisar funcionário por nome, CPF ou cargo...")
        self.txt_search.textChanged.connect(self.load_employees)
        s_layout.addWidget(self.txt_search)
        main_layout.addLayout(s_layout)

        # Table
        self.tbl_employees = QTableWidget(0, 9)
        self.tbl_employees.setHorizontalHeaderLabels([
            "ID", "Nome Completo", "Cargo", "Especialidade", "Telefone", "E-mail", "Comissão", "Login", "Status"
        ])
        self.tbl_employees.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_employees.itemSelectionChanged.connect(self._on_item_selected)
        main_layout.addWidget(self.tbl_employees)

        # Action Buttons
        btn_bar = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Editar Funcionário")
        self.btn_edit.clicked.connect(self._edit_employee)
        btn_bar.addWidget(self.btn_edit)

        self.btn_disable = QPushButton("🚫 Desativar")
        self.btn_disable.setObjectName("danger")
        self.btn_disable.clicked.connect(self._disable_employee)
        btn_bar.addWidget(self.btn_disable)

        btn_bar.addStretch()
        main_layout.addLayout(btn_bar)

    def load_employees(self):
        txt = self.txt_search.text().strip().lower()
        self.tbl_employees.setRowCount(0)

        with get_db() as db:
            # Check pending registration requests count
            pending = db.query(User).filter_by(approval_status="PENDING").count()
            if pending > 0:
                self.btn_requests.setText(f"🔔 Solicitações de Cadastro ({pending})")
                self.btn_requests.setStyleSheet("background-color: #f59e0b; color: #000; font-weight: 700; padding: 6px 12px; border-radius: 4px;")
            else:
                self.btn_requests.setText("🔔 Solicitações de Cadastro")
                self.btn_requests.setStyleSheet("")

            q = db.query(Employee)
            employees = q.order_by(Employee.name).all()

            for e in employees:
                if txt and (txt not in e.name.lower() and txt not in e.role_name.lower() and txt not in (e.cpf or "").lower()):
                    continue

                r = self.tbl_employees.rowCount()
                self.tbl_employees.insertRow(r)

                it_id = QTableWidgetItem(str(e.id))
                it_id.setData(Qt.UserRole, e.id)
                self.tbl_employees.setItem(r, 0, it_id)
                self.tbl_employees.setItem(r, 1, QTableWidgetItem(e.name))
                self.tbl_employees.setItem(r, 2, QTableWidgetItem(e.role_name))
                self.tbl_employees.setItem(r, 3, QTableWidgetItem(e.specialty or "—"))
                self.tbl_employees.setItem(r, 4, QTableWidgetItem(e.phone or "—"))
                self.tbl_employees.setItem(r, 5, QTableWidgetItem(e.email or "—"))
                self.tbl_employees.setItem(r, 6, QTableWidgetItem(f"{e.default_commission_rate:.0f}%"))

                login_str = e.user.username if e.user else "Sem Acesso"
                self.tbl_employees.setItem(r, 7, QTableWidgetItem(login_str))

                status_str = "Ativo" if e.active else "Inativo"
                it_st = QTableWidgetItem(status_str)
                it_st.setForeground(Qt.green if e.active else Qt.red)
                self.tbl_employees.setItem(r, 8, it_st)

    def _on_item_selected(self):
        items = self.tbl_employees.selectedItems()
        if not items:
            self.selected_employee_id = None
            return
        row = self.tbl_employees.currentRow()
        self.selected_employee_id = self.tbl_employees.item(row, 0).data(Qt.UserRole)

    def _create_employee(self):
        dlg = EmployeeDialog(parent=self)
        if dlg.exec():
            self.load_employees()

    def _edit_employee(self):
        if not self.selected_employee_id:
            QMessageBox.warning(self, "Atenção", "Selecione um funcionário na tabela.")
            return
        dlg = EmployeeDialog(employee_id=self.selected_employee_id, parent=self)
        if dlg.exec():
            self.load_employees()

    def _open_requests(self):
        dlg = RegistrationRequestsDialog(self)
        dlg.exec()
        self.load_employees()

    def _open_roles(self):
        dlg = RolesPermissionDialog(parent=self)
        dlg.exec()

    def _disable_employee(self):
        if not self.selected_employee_id:
            return
        reply = QMessageBox.question(self, "Desativar Funcionário", "Deseja desativar este colaborador?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                e = db.query(Employee).filter_by(id=self.selected_employee_id).first()
                if e:
                    e.active = False
                    if e.user:
                        e.user.active = False
                    db.commit()
            self.load_employees()

