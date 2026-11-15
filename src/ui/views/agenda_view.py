from datetime import date, timedelta
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QCalendarWidget,
    QComboBox, QMessageBox, QFrame, QSplitter
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import Appointment, Employee
from src.ui.dialogs.appointment_dialog import AppointmentDialog
from src.ui.dialogs.service_record_dialog import ServiceRecordDialog
from src.auth.session import current_session
from src.ui.theme import COLORS


class AgendaView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_appointment_id = None
        self._init_ui()
        self.load_appointments()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title & New Action
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("AGENDA DE ATENDIMENTOS & SESSÕES")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Planejamento de horários por tatuador e piercer sem conflitos")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_new = QPushButton("+ Novo Agendamento")
        self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self._create_appointment)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Splitter: Left Calendar & Filter | Right Appointments Table
        splitter = QSplitter(Qt.Horizontal)

        # Left Column: Calendar & Filters
        left_box = QFrame()
        left_box.setObjectName("card")
        l_layout = QVBoxLayout(left_box)
        l_layout.setContentsMargins(12, 12, 12, 12)
        l_layout.setSpacing(10)

        lbl_cal = QLabel("Selecione a Data:")
        lbl_cal.setStyleSheet(f"font-weight: 700; color: {COLORS['primary_hover']};")
        l_layout.addWidget(lbl_cal)

        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.clicked.connect(self.load_appointments)
        l_layout.addWidget(self.calendar)

        l_layout.addWidget(QLabel("Modo de Exibição:"))
        self.cb_view_mode = QComboBox()
        self.cb_view_mode.addItems(["Visualização Diária (Dia selecionado)", "Visualização Semanal (Semana atual)", "Visualização Mensal (Mês inteiro)"])
        self.cb_view_mode.currentIndexChanged.connect(self.load_appointments)
        l_layout.addWidget(self.cb_view_mode)

        l_layout.addWidget(QLabel("Filtrar por Profissional:"))
        self.cb_filter_emp = QComboBox()
        self._load_employees_filter()
        self.cb_filter_emp.currentIndexChanged.connect(self.load_appointments)
        l_layout.addWidget(self.cb_filter_emp)

        l_layout.addStretch()
        splitter.addWidget(left_box)

        # Right Column: Appointments List
        right_box = QFrame()
        r_layout = QVBoxLayout(right_box)
        r_layout.setContentsMargins(0, 0, 0, 0)
        r_layout.setSpacing(8)

        self.tbl_appointments = QTableWidget(0, 7)
        self.tbl_appointments.setHorizontalHeaderLabels([
            "ID", "Data", "Horário", "Cliente", "Profissional", "Procedimento", "Status"
        ])
        self.tbl_appointments.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_appointments.itemSelectionChanged.connect(self._on_item_selected)
        r_layout.addWidget(self.tbl_appointments)

        # Action Buttons below table
        actions_bar = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Alterar Agendamento")
        self.btn_edit.clicked.connect(self._edit_appointment)
        actions_bar.addWidget(self.btn_edit)

        self.btn_done = QPushButton("✅ Realizar / Concluir Atendimento")
        self.btn_done.setObjectName("success")
        self.btn_done.clicked.connect(self._complete_appointment)
        actions_bar.addWidget(self.btn_done)

        self.btn_noshow = QPushButton("⚠️ Não Compareceu")
        self.btn_noshow.clicked.connect(self._mark_noshow)
        actions_bar.addWidget(self.btn_noshow)

        self.btn_cancel = QPushButton("❌ Cancelar")
        self.btn_cancel.setObjectName("danger")
        self.btn_cancel.clicked.connect(self._cancel_appointment)
        actions_bar.addWidget(self.btn_cancel)

        actions_bar.addStretch()
        r_layout.addLayout(actions_bar)

        splitter.addWidget(right_box)
        splitter.setSizes([340, 600])
        main_layout.addWidget(splitter)

    def _load_employees_filter(self):
        self.cb_filter_emp.clear()
        self.cb_filter_emp.addItem("Todos os Profissionais", None)
        with get_db() as db:
            emps = db.query(Employee).filter_by(active=True).all()
            for e in emps:
                self.cb_filter_emp.addItem(e.name, e.id)

    def load_appointments(self):
        qcal = self.calendar.selectedDate()
        target_date = date(qcal.year(), qcal.month(), qcal.day())
        mode_idx = self.cb_view_mode.currentIndex()
        emp_id = self.cb_filter_emp.currentData()

        self.tbl_appointments.setRowCount(0)

        with get_db() as db:
            q = db.query(Appointment)
            if emp_id:
                q = q.filter(Appointment.employee_id == emp_id)

            if mode_idx == 0:  # Daily
                q = q.filter(Appointment.scheduled_date == target_date)
            elif mode_idx == 1:  # Weekly
                # Start of week (Monday) to Sunday
                start_w = target_date - timedelta(days=target_date.weekday())
                end_w = start_w + timedelta(days=6)
                q = q.filter(Appointment.scheduled_date >= start_w, Appointment.scheduled_date <= end_w)
            else:  # Monthly
                start_m = date(target_date.year, target_date.month, 1)
                # Next month start minus 1 day
                if target_date.month == 12:
                    end_m = date(target_date.year, 12, 31)
                else:
                    end_m = date(target_date.year, target_date.month + 1, 1) - timedelta(days=1)
                q = q.filter(Appointment.scheduled_date >= start_m, Appointment.scheduled_date <= end_m)

            appointments = q.order_by(Appointment.scheduled_date, Appointment.start_time).all()

            for app in appointments:
                r = self.tbl_appointments.rowCount()
                self.tbl_appointments.insertRow(r)

                it_id = QTableWidgetItem(str(app.id))
                it_id.setData(Qt.UserRole, app.id)
                self.tbl_appointments.setItem(r, 0, it_id)
                self.tbl_appointments.setItem(r, 1, QTableWidgetItem(app.scheduled_date.strftime("%d/%m/%Y")))
                time_range = f"{app.start_time.strftime('%H:%M')} - {app.end_time.strftime('%H:%M')}"
                self.tbl_appointments.setItem(r, 2, QTableWidgetItem(time_range))
                self.tbl_appointments.setItem(r, 3, QTableWidgetItem(app.client.name if app.client else "N/I"))
                self.tbl_appointments.setItem(r, 4, QTableWidgetItem(app.employee.name if app.employee else "N/I"))
                srv_name = app.service_catalog.name if app.service_catalog else "Sessão Personalizada"
                self.tbl_appointments.setItem(r, 5, QTableWidgetItem(srv_name))

                it_status = QTableWidgetItem(app.status)
                if app.status == "CONCLUIDO":
                    it_status.setForeground(Qt.green)
                elif app.status == "CANCELADO":
                    it_status.setForeground(Qt.red)
                elif app.status == "NAO_COMPARECEU":
                    it_status.setForeground(Qt.yellow)
                self.tbl_appointments.setItem(r, 6, it_status)

    def _on_item_selected(self):
        items = self.tbl_appointments.selectedItems()
        if not items:
            self.selected_appointment_id = None
            return
        row = self.tbl_appointments.currentRow()
        self.selected_appointment_id = self.tbl_appointments.item(row, 0).data(Qt.UserRole)

    def _create_appointment(self):
        qcal = self.calendar.selectedDate()
        preset = date(qcal.year(), qcal.month(), qcal.day())
        dlg = AppointmentDialog(preset_date=preset, parent=self)
        if dlg.exec():
            self.load_appointments()

    def _edit_appointment(self):
        if not self.selected_appointment_id:
            QMessageBox.warning(self, "Atenção", "Selecione um agendamento na tabela.")
            return
        dlg = AppointmentDialog(appointment_id=self.selected_appointment_id, parent=self)
        if dlg.exec():
            self.load_appointments()

    def _complete_appointment(self):
        if not self.selected_appointment_id:
            QMessageBox.warning(self, "Atenção", "Selecione um agendamento para concluir.")
            return

        with get_db() as db:
            app = db.query(Appointment).filter_by(id=self.selected_appointment_id).first()
            if not app:
                return
            cid = app.client_id

        # Open Service Record Dialog pre-linked with this appointment and client
        dlg = ServiceRecordDialog(client_id=cid, appointment_id=self.selected_appointment_id, parent=self)
        if dlg.exec():
            self.load_appointments()

    def _mark_noshow(self):
        if not self.selected_appointment_id:
            return
        with get_db() as db:
            app = db.query(Appointment).filter_by(id=self.selected_appointment_id).first()
            if app:
                app.status = "NAO_COMPARECEU"
                db.commit()
        self.load_appointments()

    def _cancel_appointment(self):
        if not self.selected_appointment_id:
            return
        reply = QMessageBox.question(self, "Cancelar Agendamento", "Tem certeza que deseja cancelar este agendamento?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                app = db.query(Appointment).filter_by(id=self.selected_appointment_id).first()
                if app:
                    app.status = "CANCELADO"
                    db.commit()
            self.load_appointments()

