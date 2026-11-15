from datetime import date
from dateutil.relativedelta import relativedelta
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox,
    QMessageBox, QDateEdit, QFrame
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import ServiceRecord, Employee, FinancialTransaction, CommissionPayment
from src.ui.components.kpi_card import KPICard
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class CommissionsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self.load_commissions()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("CONTROLE E CÁLCULO DE COMISSÕES")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Divisão automática de receitas entre estúdio e tatuadores/piercers")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_pay_commission = QPushButton("💵 Realizar Pagamento / Fechamento de Comissão")
        self.btn_pay_commission.setObjectName("primary")
        self.btn_pay_commission.clicked.connect(self._pay_commissions)
        header.addWidget(self.btn_pay_commission)

        main_layout.addLayout(header)

        # KPI Summary Cards
        kpi_row = QHBoxLayout()
        self.kpi_gross = KPICard("Faturamento Bruto Profissionais", "R$ 0,00", "Total faturado no período", COLORS["primary"])
        self.kpi_artist_comm = KPICard("Total a Repassar (Artistas)", "R$ 0,00", "Comissões devidas", COLORS["accent_gold"])
        self.kpi_studio_share = KPICard("Parte do Estúdio Retida", "R$ 0,00", "Líquido do estúdio", COLORS["success"])

        kpi_row.addWidget(self.kpi_gross)
        kpi_row.addWidget(self.kpi_artist_comm)
        kpi_row.addWidget(self.kpi_studio_share)
        main_layout.addLayout(kpi_row)

        # Filters Bar
        f_box = QFrame()
        f_box.setObjectName("card")
        f_layout = QHBoxLayout(f_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(10)

        f_layout.addWidget(QLabel("Profissional:"))
        self.cb_employee = QComboBox()
        self._load_employees()
        self.cb_employee.currentIndexChanged.connect(self.load_commissions)
        f_layout.addWidget(self.cb_employee)

        f_layout.addWidget(QLabel("Status do Repasse:"))
        self.cb_paid_status = QComboBox()
        self.cb_paid_status.addItems(["Apenas Comissões Pendentes (A Pagar)", "Todas as Comissões", "Apenas Comissões Já Pagas"])
        self.cb_paid_status.currentIndexChanged.connect(self.load_commissions)
        f_layout.addWidget(self.cb_paid_status)

        f_layout.addWidget(QLabel("Período:"))
        self.dt_start = QDateEdit()
        self.dt_start.setCalendarPopup(True)
        self.dt_start.setDisplayFormat("dd/MM/yyyy")
        self.dt_start.setDate(QDate.currentDate().addDays(-30))
        self.dt_start.dateChanged.connect(self.load_commissions)
        f_layout.addWidget(self.dt_start)

        f_layout.addWidget(QLabel("até"))
        self.dt_end = QDateEdit()
        self.dt_end.setCalendarPopup(True)
        self.dt_end.setDisplayFormat("dd/MM/yyyy")
        self.dt_end.setDate(QDate.currentDate())
        self.dt_end.dateChanged.connect(self.load_commissions)
        f_layout.addWidget(self.dt_end)

        btn_refresh = QPushButton("🔄 Atualizar")
        btn_refresh.clicked.connect(self.load_commissions)
        f_layout.addWidget(btn_refresh)

        main_layout.addWidget(f_box)

        # Table of services and commission split
        self.tbl_commissions = QTableWidget(0, 8)
        self.tbl_commissions.setHorizontalHeaderLabels([
            "ID Atend.", "Data", "Profissional", "Cliente", "Procedimento", "Valor Cobrado", "Comissão Artista", "Status Repasse"
        ])
        self.tbl_commissions.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        main_layout.addWidget(self.tbl_commissions)

    def _load_employees(self):
        self.cb_employee.clear()
        self.cb_employee.addItem("Todos os Profissionais", None)
        with get_db() as db:
            emps = db.query(Employee).filter_by(active=True).all()
            for e in emps:
                self.cb_employee.addItem(f"{e.name} ({e.role_name})", e.id)

    def load_commissions(self):
        emp_id = self.cb_employee.currentData()
        status_mode = self.cb_paid_status.currentIndex()

        q_s = self.dt_start.date()
        start_d = date(q_s.year(), q_s.month(), q_s.day())

        q_e = self.dt_end.date()
        end_d = date(q_e.year(), q_e.month(), q_e.day())

        self.tbl_commissions.setRowCount(0)
        tot_gross = 0.0
        tot_comm = 0.0
        tot_studio = 0.0

        with get_db() as db:
            q = db.query(ServiceRecord).filter(
                ServiceRecord.date >= start_d,
                ServiceRecord.date <= end_d
            )

            if emp_id:
                q = q.filter(ServiceRecord.employee_id == emp_id)

            if status_mode == 0:  # Pending only
                q = q.filter(ServiceRecord.commission_paid == False)
            elif status_mode == 2:  # Paid only
                q = q.filter(ServiceRecord.commission_paid == True)

            records = q.order_by(ServiceRecord.date.desc()).all()

            for s in records:
                r = self.tbl_commissions.rowCount()
                self.tbl_commissions.insertRow(r)

                it_id = QTableWidgetItem(str(s.id))
                it_id.setData(Qt.UserRole, s.id)
                self.tbl_commissions.setItem(r, 0, it_id)
                self.tbl_commissions.setItem(r, 1, QTableWidgetItem(s.date.strftime("%d/%m/%Y")))
                self.tbl_commissions.setItem(r, 2, QTableWidgetItem(s.employee.name if s.employee else "—"))
                self.tbl_commissions.setItem(r, 3, QTableWidgetItem(s.client.name if s.client else "—"))
                self.tbl_commissions.setItem(r, 4, QTableWidgetItem(f"{s.service_type}: {s.description}"))
                self.tbl_commissions.setItem(r, 5, QTableWidgetItem(f"R$ {s.charged_value:,.2f}"))

                it_comm = QTableWidgetItem(f"R$ {s.employee_commission_value:,.2f} ({s.employee_commission_rate:.0f}%)")
                it_comm.setForeground(Qt.yellow)
                self.tbl_commissions.setItem(r, 6, it_comm)

                st_text = "PAGO" if s.commission_paid else "PENDENTE"
                it_st = QTableWidgetItem(st_text)
                it_st.setForeground(Qt.green if s.commission_paid else Qt.red)
                self.tbl_commissions.setItem(r, 7, it_st)

                tot_gross += s.charged_value
                tot_comm += s.employee_commission_value
                tot_studio += s.studio_net_value

        self.kpi_gross.update_value(f"R$ {tot_gross:,.2f}")
        self.kpi_artist_comm.update_value(f"R$ {tot_comm:,.2f}")
        self.kpi_studio_share.update_value(f"R$ {tot_studio:,.2f}")

    def _pay_commissions(self):
        emp_id = self.cb_employee.currentData()
        if not emp_id:
            QMessageBox.warning(self, "Atenção", "Selecione um profissional específico no filtro acima para realizar o fechamento e pagamento da comissão.")
            return

        q_s = self.dt_start.date()
        start_d = date(q_s.year(), q_s.month(), q_s.day())
        q_e = self.dt_end.date()
        end_d = date(q_e.year(), q_e.month(), q_e.day())

        session = current_session()
        with get_db() as db:
            emp = db.query(Employee).filter_by(id=emp_id).first()
            if not emp:
                return

            pending_services = db.query(ServiceRecord).filter(
                ServiceRecord.employee_id == emp.id,
                ServiceRecord.commission_paid == False,
                ServiceRecord.date >= start_d,
                ServiceRecord.date <= end_d
            ).all()

            if not pending_services:
                QMessageBox.information(self, "Sem Pendências", f"Não há comissões pendentes para {emp.name} no período selecionado.")
                return

            total_to_pay = sum(s.employee_commission_value for s in pending_services)

            msg = (f"Confirmar fechamento e pagamento de comissões?\n\n"
                   f"Profissional: {emp.name}\n"
                   f"Quantidade de procedimentos: {len(pending_services)}\n"
                   f"Valor total da comissão a pagar: R$ {total_to_pay:,.2f}\n\n"
                   f"Esta operação registrará a despesa no módulo financeiro e dará baixa nas comissões pendentes.")

            reply = QMessageBox.question(self, "Confirmação de Pagamento", msg, QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes:
                return

            # 1. Create Financial Transaction DESPESA (preventing double counting)
            tx = FinancialTransaction(
                type="DESPESA",
                category="Comissões",
                description=f"Pagamento de Comissão: {emp.name} ({len(pending_services)} serviços)",
                amount=total_to_pay,
                due_date=date.today(),
                payment_date=date.today(),
                payment_method="Pix",
                status="PAGO",
                employee_id=emp.id,
                created_by_user_id=session.user_id,
                notes=f"Fechamento de comissões de {start_d.strftime('%d/%m/%Y')} a {end_d.strftime('%d/%m/%Y')}"
            )
            db.add(tx)
            db.flush()

            # 2. Record Commission Payment
            cp = CommissionPayment(
                employee_id=emp.id,
                period_start=start_d,
                period_end=end_d,
                total_amount=total_to_pay,
                payment_date=date.today(),
                payment_method="Pix",
                financial_transaction_id=tx.id,
                notes=f"Fechamento referente a {len(pending_services)} procedimentos."
            )
            db.add(cp)

            # 3. Mark each service record as commission_paid = True
            for s in pending_services:
                s.commission_paid = True

            db.commit()
            log_audit("COMMISSION_PAID", f"Comissão de R$ {total_to_pay:.2f} paga para {emp.name}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", f"Comissão de R$ {total_to_pay:,.2f} quitada com sucesso!\nDespesa gerada no financeiro.")
        self.load_commissions()

