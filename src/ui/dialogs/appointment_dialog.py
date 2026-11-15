from datetime import date, time, datetime, timedelta
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QDateEdit, QTimeEdit, QDoubleSpinBox, QTextEdit,
    QPushButton, QMessageBox, QFrame
)
from PySide6.QtCore import Qt, QDate, QTime
from src.database.connection import get_db
from src.database.models import Appointment, Client, Employee, ServiceCatalog, FinancialTransaction
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class AppointmentDialog(QDialog):
    def __init__(self, appointment_id: int = None, preset_date: date = None, parent=None):
        super().__init__(parent)
        self.appointment_id = appointment_id
        self.preset_date = preset_date
        self.setWindowTitle("Editar Agendamento" if appointment_id else "Novo Agendamento")
        self.setFixedSize(580, 640)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        if appointment_id:
            self._load_appointment()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("AGENDAMENTO DE SESSÃO / PROCEDIMENTO")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        # Client
        grid.addWidget(QLabel("Cliente *:"), 0, 0)
        self.cb_client = QComboBox()
        self._load_clients()
        grid.addWidget(self.cb_client, 0, 1, 1, 3)

        # Professional
        grid.addWidget(QLabel("Profissional / Artista *:"), 1, 0)
        self.cb_employee = QComboBox()
        self._load_employees()
        grid.addWidget(self.cb_employee, 1, 1, 1, 3)

        # Service Catalog
        grid.addWidget(QLabel("Procedimento Previsto:"), 2, 0)
        self.cb_service = QComboBox()
        self._load_services()
        self.cb_service.currentIndexChanged.connect(self._on_service_changed)
        grid.addWidget(self.cb_service, 2, 1, 1, 3)

        # Date
        grid.addWidget(QLabel("Data da Sessão *:"), 3, 0)
        self.dt_date = QDateEdit()
        self.dt_date.setCalendarPopup(True)
        self.dt_date.setDisplayFormat("dd/MM/yyyy")
        if self.preset_date:
            self.dt_date.setDate(QDate(self.preset_date.year, self.preset_date.month, self.preset_date.day))
        else:
            self.dt_date.setDate(QDate.currentDate())
        grid.addWidget(self.dt_date, 3, 1)

        # Times
        grid.addWidget(QLabel("Horário de Início *:"), 4, 0)
        self.tm_start = QTimeEdit()
        self.tm_start.setDisplayFormat("HH:mm")
        self.tm_start.setTime(QTime(14, 0))
        self.tm_start.timeChanged.connect(self._recalc_end_time)
        grid.addWidget(self.tm_start, 4, 1)

        grid.addWidget(QLabel("Horário de Término *:"), 4, 2)
        self.tm_end = QTimeEdit()
        self.tm_end.setDisplayFormat("HH:mm")
        self.tm_end.setTime(QTime(15, 30))
        grid.addWidget(self.tm_end, 4, 3)

        # Deposit / Sinal
        grid.addWidget(QLabel("Sinal / Entrada (R$):"), 5, 0)
        self.sp_deposit = QDoubleSpinBox()
        self.sp_deposit.setRange(0.0, 999999.0)
        self.sp_deposit.setPrefix("R$ ")
        grid.addWidget(self.sp_deposit, 5, 1)

        # Status
        grid.addWidget(QLabel("Situação do Horário:"), 5, 2)
        self.cb_status = QComboBox()
        self.cb_status.addItems(["AGENDADO", "CONFIRMADO", "CONCLUIDO", "CANCELADO", "NAO_COMPARECEU"])
        grid.addWidget(self.cb_status, 5, 3)

        layout.addLayout(grid)

        # Notes
        layout.addWidget(QLabel("Observações sobre o Projeto / Sessão:"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setPlaceholderText("Ex: Trazer referência impressa, primeira sessão de traço, etc.")
        self.txt_notes.setMaximumHeight(80)
        layout.addWidget(self.txt_notes)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar Agendamento")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _load_clients(self):
        self.cb_client.clear()
        with get_db() as db:
            clients = db.query(Client).filter_by(active=True).order_by(Client.name).all()
            for c in clients:
                phone_str = f" - {c.whatsapp or c.phone}" if (c.whatsapp or c.phone) else ""
                self.cb_client.addItem(f"{c.name}{phone_str}", c.id)

    def _load_employees(self):
        self.cb_employee.clear()
        with get_db() as db:
            emps = db.query(Employee).filter_by(active=True).all()
            for e in emps:
                self.cb_employee.addItem(f"{e.name} ({e.role_name})", e.id)

    def _load_services(self):
        self.cb_service.clear()
        self.cb_service.addItem("— Selecione ou Personalizado —", None)
        with get_db() as db:
            services = db.query(ServiceCatalog).filter_by(active=True).all()
            for s in services:
                self.cb_service.addItem(f"{s.name} ({s.estimated_duration_min} min)", s.id)

    def _on_service_changed(self):
        sid = self.cb_service.currentData()
        if not sid:
            return
        with get_db() as db:
            s = db.query(ServiceCatalog).filter_by(id=sid).first()
            if s and s.estimated_duration_min:
                start = self.tm_start.time()
                end = start.addSecs(s.estimated_duration_min * 60)
                self.tm_end.setTime(end)

    def _recalc_end_time(self):
        sid = self.cb_service.currentData()
        if sid:
            with get_db() as db:
                s = db.query(ServiceCatalog).filter_by(id=sid).first()
                if s and s.estimated_duration_min:
                    start = self.tm_start.time()
                    self.tm_end.setTime(start.addSecs(s.estimated_duration_min * 60))

    def _load_appointment(self):
        with get_db() as db:
            app = db.query(Appointment).filter_by(id=self.appointment_id).first()
            if not app:
                return
            idx_c = self.cb_client.findData(app.client_id)
            if idx_c >= 0:
                self.cb_client.setCurrentIndex(idx_c)
            idx_e = self.cb_employee.findData(app.employee_id)
            if idx_e >= 0:
                self.cb_employee.setCurrentIndex(idx_e)
            idx_s = self.cb_service.findData(app.service_id)
            if idx_s >= 0:
                self.cb_service.setCurrentIndex(idx_s)
            self.dt_date.setDate(QDate(app.scheduled_date.year, app.scheduled_date.month, app.scheduled_date.day))
            self.tm_start.setTime(QTime(app.start_time.hour, app.start_time.minute))
            self.tm_end.setTime(QTime(app.end_time.hour, app.end_time.minute))
            self.sp_deposit.setValue(app.deposit_amount or 0.0)
            idx_st = self.cb_status.findText(app.status)
            if idx_st >= 0:
                self.cb_status.setCurrentIndex(idx_st)
            self.txt_notes.setPlainText(app.notes or "")

    def _save(self):
        client_id = self.cb_client.currentData()
        emp_id = self.cb_employee.currentData()
        if not client_id or not emp_id:
            QMessageBox.warning(self, "Atenção", "Selecione o cliente e o profissional.")
            return

        qd = self.dt_date.date()
        target_date = date(qd.year(), qd.month(), qd.day())

        qs = self.tm_start.time()
        start_t = time(qs.hour(), qs.minute())

        qe = self.tm_end.time()
        end_t = time(qe.hour(), qe.minute())

        if start_t >= end_t:
            QMessageBox.warning(self, "Horário Inválido", "O horário de término deve ser posterior ao horário de início.")
            return

        # Check for schedule conflicts for the same employee
        session = current_session()
        with get_db() as db:
            conflict_query = db.query(Appointment).filter(
                Appointment.employee_id == emp_id,
                Appointment.scheduled_date == target_date,
                Appointment.status.in_(["AGENDADO", "CONFIRMADO"])
            )
            if self.appointment_id:
                conflict_query = conflict_query.filter(Appointment.id != self.appointment_id)

            conflicts = []
            for app in conflict_query.all():
                # Overlap test: (startA < endB) and (endA > startB)
                if (start_t < app.end_time) and (end_t > app.start_time):
                    conflicts.append(app)

            if conflicts:
                first_c = conflicts[0]
                msg = (f"ATENÇÃO: Conflito de agenda para este profissional!\n\n"
                       f"Já existe agendamento das {first_c.start_time.strftime('%H:%M')} às {first_c.end_time.strftime('%H:%M')} "
                       f"para o cliente {first_c.client.name}.\n\n"
                       f"Deseja autorizar esta exceção e agendar mesmo assim?")
                reply = QMessageBox.question(self, "Conflito de Horário", msg, QMessageBox.Yes | QMessageBox.No)
                if reply != QMessageBox.Yes:
                    return

            if self.appointment_id:
                app = db.query(Appointment).filter_by(id=self.appointment_id).first()
                action = "APPOINTMENT_UPDATED"
            else:
                app = Appointment()
                db.add(app)
                action = "APPOINTMENT_CREATED"

            app.client_id = client_id
            app.employee_id = emp_id
            app.service_id = self.cb_service.currentData()
            app.scheduled_date = target_date
            app.start_time = start_t
            app.end_time = end_t
            old_deposit = app.deposit_amount or 0.0
            app.deposit_amount = self.sp_deposit.value()
            app.status = self.cb_status.currentText()
            app.notes = self.txt_notes.toPlainText().strip()

            # If a deposit was newly recorded, launch financial revenue
            if app.deposit_amount > 0 and app.deposit_amount > old_deposit:
                diff = app.deposit_amount - old_deposit
                tx = FinancialTransaction(
                    type="RECEITA",
                    category="Outros recebimentos",
                    description=f"Sinal/Entrada de Agendamento - Cliente: {app.client.name if app.client else ''}",
                    amount=diff,
                    due_date=target_date,
                    payment_date=date.today(),
                    payment_method="Pix",
                    status="PAGO",
                    client_id=client_id,
                    employee_id=emp_id,
                    created_by_user_id=session.user_id,
                    notes=f"Entrada agendamento para {target_date.strftime('%d/%m/%Y')} às {start_t.strftime('%H:%M')}"
                )
                db.add(tx)

            db.commit()
            log_audit(action, f"Agendamento salvo para {target_date.strftime('%d/%m/%Y')} às {start_t.strftime('%H:%M')}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Agendamento salvo com sucesso!")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        if not self.appointment_id:
            return bool(self.txt_notes.toPlainText().strip() or self.sp_deposit.value() > 0)
        return False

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

