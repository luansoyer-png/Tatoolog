from datetime import date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QPushButton,
    QMessageBox, QCheckBox, QFrame
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import Employee, User, Role
from sqlalchemy import func
from src.auth.security import hash_password, log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class EmployeeDialog(QDialog):
    def __init__(self, employee_id: int = None, parent=None):
        super().__init__(parent)
        self.employee_id = employee_id
        self.setWindowTitle("Editar Funcionário" if employee_id else "Novo Funcionário / Profissional")
        self.setFixedSize(650, 720)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        if employee_id:
            self._load_employee()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("CADASTRO DE FUNCIONÁRIO / ARTISTA")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        # Name
        grid.addWidget(QLabel("Nome Completo *:"), 0, 0)
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Nome do colaborador ou artista")
        grid.addWidget(self.txt_name, 0, 1, 1, 3)

        # CPF & Phone
        grid.addWidget(QLabel("CPF:"), 1, 0)
        self.txt_cpf = QLineEdit()
        self.txt_cpf.setPlaceholderText("000.000.000-00")
        grid.addWidget(self.txt_cpf, 1, 1)

        grid.addWidget(QLabel("Telefone:"), 1, 2)
        self.txt_phone = QLineEdit()
        self.txt_phone.setPlaceholderText("(00) 90000-0000")
        grid.addWidget(self.txt_phone, 1, 3)

        # Email & Address
        grid.addWidget(QLabel("E-mail:"), 2, 0)
        self.txt_email = QLineEdit()
        self.txt_email.setPlaceholderText("funcionario@estudio.com")
        grid.addWidget(self.txt_email, 2, 1, 1, 3)

        grid.addWidget(QLabel("Endereço:"), 3, 0)
        self.txt_address = QLineEdit()
        self.txt_address.setPlaceholderText("Rua, Número, Bairro, Cidade")
        grid.addWidget(self.txt_address, 3, 1, 1, 3)

        # Dates
        grid.addWidget(QLabel("Nascimento:"), 4, 0)
        self.dt_birth = QDateEdit()
        self.dt_birth.setCalendarPopup(True)
        self.dt_birth.setDisplayFormat("dd/MM/yyyy")
        self.dt_birth.setDate(QDate.currentDate().addYears(-25))
        grid.addWidget(self.dt_birth, 4, 1)

        grid.addWidget(QLabel("Contratação:"), 4, 2)
        self.dt_hire = QDateEdit()
        self.dt_hire.setCalendarPopup(True)
        self.dt_hire.setDisplayFormat("dd/MM/yyyy")
        self.dt_hire.setDate(QDate.currentDate())
        grid.addWidget(self.dt_hire, 4, 3)

        # Role & Specialty
        grid.addWidget(QLabel("Cargo *:"), 5, 0)
        self.cb_role = QComboBox()
        self._load_roles_combo()
        grid.addWidget(self.cb_role, 5, 1)

        grid.addWidget(QLabel("Especialidade:"), 5, 2)
        self.txt_specialty = QLineEdit()
        self.txt_specialty.setPlaceholderText("Ex: Blackwork, Piercing, Realismo")
        grid.addWidget(self.txt_specialty, 5, 3)

        # Financial Compensation: Commission % and Fixed Salary
        grid.addWidget(QLabel("Comissão Padrão (%):"), 6, 0)
        self.sp_commission = QDoubleSpinBox()
        self.sp_commission.setRange(0.0, 100.0)
        self.sp_commission.setValue(50.0)
        self.sp_commission.setSuffix(" %")
        grid.addWidget(self.sp_commission, 6, 1)

        grid.addWidget(QLabel("Salário Base (R$):"), 6, 2)
        self.sp_salary = QDoubleSpinBox()
        self.sp_salary.setRange(0.0, 999999.0)
        self.sp_salary.setPrefix("R$ ")
        self.sp_salary.setValue(0.0)
        grid.addWidget(self.sp_salary, 6, 3)

        layout.addLayout(grid)

        # Access Credentials Box
        cred_frame = QFrame()
        cred_frame.setObjectName("card")
        c_layout = QVBoxLayout(cred_frame)
        c_layout.setContentsMargins(12, 10, 12, 10)
        c_layout.setSpacing(8)

        lbl_cred_title = QLabel("Credenciais de Acesso ao Tatoolog:")
        lbl_cred_title.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-weight: 700; font-size: 12px;")
        c_layout.addWidget(lbl_cred_title)

        cred_grid = QGridLayout()
        cred_grid.addWidget(QLabel("Login/Usuário:"), 0, 0)
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("Nome de usuário para login")
        cred_grid.addWidget(self.txt_username, 0, 1)

        cred_grid.addWidget(QLabel("Senha:"), 0, 2)
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_password.setPlaceholderText("Deixe em branco p/ manter senha atual" if self.employee_id else "Defina a senha inicial")
        cred_grid.addWidget(self.txt_password, 0, 3)

        c_layout.addLayout(cred_grid)
        layout.addWidget(cred_frame)

        # Active Checkbox
        self.chk_active = QCheckBox("Funcionário Ativo no Sistema")
        self.chk_active.setChecked(True)
        layout.addWidget(self.chk_active)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar Funcionário")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _load_roles_combo(self):
        self.cb_role.clear()
        with get_db() as db:
            roles = db.query(Role).all()
            for r in roles:
                self.cb_role.addItem(r.name, r.id)

    def _load_employee(self):
        with get_db() as db:
            emp = db.query(Employee).filter_by(id=self.employee_id).first()
            if not emp:
                return
            self.txt_name.setText(emp.name or "")
            self.txt_cpf.setText(emp.cpf or "")
            self.txt_phone.setText(emp.phone or "")
            self.txt_email.setText(emp.email or "")
            self.txt_address.setText(emp.address or "")
            if emp.birth_date:
                self.dt_birth.setDate(QDate(emp.birth_date.year, emp.birth_date.month, emp.birth_date.day))
            if emp.hire_date:
                self.dt_hire.setDate(QDate(emp.hire_date.year, emp.hire_date.month, emp.hire_date.day))
            
            idx = self.cb_role.findText(emp.role_name)
            if idx >= 0:
                self.cb_role.setCurrentIndex(idx)
            self.txt_specialty.setText(emp.specialty or "")
            self.sp_commission.setValue(emp.default_commission_rate or 50.0)
            self.sp_salary.setValue(emp.salary or 0.0)
            self.chk_active.setChecked(bool(emp.active))

            if emp.user:
                self.txt_username.setText(emp.user.username)

            self._initial_data = {
                "name": emp.name or "",
                "cpf": emp.cpf or "",
                "phone": emp.phone or "",
                "email": emp.email or "",
                "address": emp.address or "",
                "specialty": emp.specialty or "",
                "username": emp.user.username if emp.user else ""
            }

    def _has_unsaved_changes(self) -> bool:
        if bool(self.txt_password.text()):
            return True
        if not self.employee_id:
            return bool(
                self.txt_name.text().strip() or
                self.txt_cpf.text().strip() or
                self.txt_phone.text().strip() or
                self.txt_email.text().strip() or
                self.txt_username.text().strip()
            )
        init = getattr(self, "_initial_data", {})
        return (
            self.txt_name.text().strip() != init.get("name", "") or
            self.txt_cpf.text().strip() != init.get("cpf", "") or
            self.txt_phone.text().strip() != init.get("phone", "") or
            self.txt_email.text().strip() != init.get("email", "") or
            self.txt_address.text().strip() != init.get("address", "") or
            self.txt_specialty.text().strip() != init.get("specialty", "") or
            self.txt_username.text().strip() != init.get("username", "")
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

    def _save(self):
        name = self.txt_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Atenção", "O nome do funcionário é obrigatório.")
            return

        role_name = self.cb_role.currentText()
        role_id = self.cb_role.currentData()
        username = self.txt_username.text().strip()
        password = self.txt_password.text()

        qbirth = self.dt_birth.date()
        birth_d = date(qbirth.year(), qbirth.month(), qbirth.day())

        qhire = self.dt_hire.date()
        hire_d = date(qhire.year(), qhire.month(), qhire.day())

        session = current_session()
        with get_db() as db:
            if self.employee_id:
                emp = db.query(Employee).filter_by(id=self.employee_id).first()
                action = "EMPLOYEE_UPDATED"
            else:
                emp = Employee()
                db.add(emp)
                action = "EMPLOYEE_CREATED"

            emp.name = name
            emp.cpf = self.txt_cpf.text().strip()
            emp.phone = self.txt_phone.text().strip()
            emp.email = self.txt_email.text().strip()
            emp.address = self.txt_address.text().strip()
            emp.birth_date = birth_d
            emp.hire_date = hire_d
            emp.role_name = role_name
            emp.specialty = self.txt_specialty.text().strip()
            emp.default_commission_rate = self.sp_commission.value()
            emp.salary = self.sp_salary.value()
            emp.active = self.chk_active.isChecked()

            # Handle User login creation or update
            if username:
                if emp.user:
                    u = emp.user
                    u.username = username
                    u.full_name = name
                    u.role_id = role_id
                    u.active = emp.active
                    if email:
                        u.email = email
                    if password:
                        u.password_hash = hash_password(password)
                else:
                    # Check if username exists (case-insensitive)
                    existing = db.query(User).filter(func.lower(User.username) == username.lower()).first()
                    if existing:
                        QMessageBox.warning(self, "Atenção", "Já existe um usuário com esse login.")
                        return
                    if not password:
                        QMessageBox.warning(self, "Atenção", "Defina uma senha para o novo usuário.")
                        return
                    u = User(
                        username=username,
                        password_hash=hash_password(password),
                        full_name=name,
                        email=email if email else None,
                        role_id=role_id,
                        active=emp.active,
                        approval_status="APPROVED"
                    )
                    db.add(u)
                    db.flush()
                    emp.user_id = u.id

            db.commit()
            log_audit(action, f"Funcionário '{name}' (Cargo: {role_name}) salvo.", session.user_id, session.username)

        self.accept()

