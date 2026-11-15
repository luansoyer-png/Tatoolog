from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox,
    QMessageBox, QFrame, QGridLayout
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import FinancialTransaction
from src.ui.dialogs.financial_transaction_dialog import FinancialTransactionDialog
from src.ui.components.kpi_card import KPICard
from src.auth.session import current_session
from src.ui.theme import COLORS


class FinancialView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_transaction_id = None
        self._init_ui()
        self.load_transactions()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title & Action Buttons
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("MÓDULO FINANCEIRO & FLUXO DE CAIXA")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Controle de contas a pagar, contas a receber, faturamento e despesas")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_new_expense = QPushButton("- Nova Despesa (Contas a Pagar)")
        self.btn_new_expense.setObjectName("danger")
        self.btn_new_expense.clicked.connect(lambda: self._create_transaction("DESPESA"))
        header.addWidget(self.btn_new_expense)

        self.btn_new_revenue = QPushButton("+ Nova Receita (Contas a Receber)")
        self.btn_new_revenue.setObjectName("primary")
        self.btn_new_revenue.clicked.connect(lambda: self._create_transaction("RECEITA"))
        header.addWidget(self.btn_new_revenue)

        main_layout.addLayout(header)

        # KPI Summary Cards for Finance
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)

        self.kpi_tot_rev = KPICard("Receitas Filtradas", "R$ 0,00", "Total recebido", COLORS["success"])
        self.kpi_tot_exp = KPICard("Despesas Filtradas", "R$ 0,00", "Total pago", COLORS["danger"])
        self.kpi_net = KPICard("Saldo Líquido", "R$ 0,00", "Receitas - Despesas", COLORS["primary"])
        self.kpi_ticket = KPICard("Ticket Médio", "R$ 0,00", "Média por procedimento", COLORS["accent_cyan"])

        kpi_row.addWidget(self.kpi_tot_rev)
        kpi_row.addWidget(self.kpi_tot_exp)
        kpi_row.addWidget(self.kpi_net)
        kpi_row.addWidget(self.kpi_ticket)
        main_layout.addLayout(kpi_row)

        # Filter Box
        f_box = QFrame()
        f_box.setObjectName("card")
        f_layout = QHBoxLayout(f_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(10)

        f_layout.addWidget(QLabel("Tipo:"))
        self.cb_filter_type = QComboBox()
        self.cb_filter_type.addItems(["Todos os Lançamentos", "Apenas RECEITAS", "Apenas DESPESAS"])
        self.cb_filter_type.currentIndexChanged.connect(self.load_transactions)
        f_layout.addWidget(self.cb_filter_type)

        f_layout.addWidget(QLabel("Status:"))
        self.cb_filter_status = QComboBox()
        self.cb_filter_status.addItems(["Todos os Status", "PAGO", "PENDENTE", "ATRASADO"])
        self.cb_filter_status.currentIndexChanged.connect(self.load_transactions)
        f_layout.addWidget(self.cb_filter_status)

        f_layout.addWidget(QLabel("Mês de Referência:"))
        self.cb_month = QComboBox()
        self.cb_month.addItems([
            "Todos os Meses", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
            "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
        ])
        # Current month default
        cur_m = date.today().month
        self.cb_month.setCurrentIndex(cur_m)
        self.cb_month.currentIndexChanged.connect(self.load_transactions)
        f_layout.addWidget(self.cb_month)

        btn_refresh = QPushButton("🔄 Atualizar")
        btn_refresh.clicked.connect(self.load_transactions)
        f_layout.addWidget(btn_refresh)

        main_layout.addWidget(f_box)

        # Main Financial Table
        self.tbl_finance = QTableWidget(0, 9)
        self.tbl_finance.setHorizontalHeaderLabels([
            "ID", "Tipo", "Categoria", "Descrição", "Valor (R$)", "Vencimento", "Pagamento", "Forma Pagto", "Status"
        ])
        self.tbl_finance.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_finance.itemSelectionChanged.connect(self._on_item_selected)
        main_layout.addWidget(self.tbl_finance)

        # Bottom Actions Bar
        btn_bar = QHBoxLayout()
        self.btn_pay = QPushButton("💳 Dar Baixa / Marcar como Pago")
        self.btn_pay.setObjectName("success")
        self.btn_pay.clicked.connect(self._mark_paid)
        btn_bar.addWidget(self.btn_pay)

        self.btn_edit = QPushButton("✏️ Editar Lançamento")
        self.btn_edit.clicked.connect(self._edit_transaction)
        btn_bar.addWidget(self.btn_edit)

        self.btn_delete = QPushButton("🗑️ Excluir")
        self.btn_delete.setObjectName("danger")
        self.btn_delete.clicked.connect(self._delete_transaction)
        btn_bar.addWidget(self.btn_delete)

        btn_bar.addStretch()
        main_layout.addLayout(btn_bar)

    def load_transactions(self):
        t_filter = self.cb_filter_type.currentIndex()
        s_filter = self.cb_filter_status.currentText()
        m_filter = self.cb_month.currentIndex()

        self.tbl_finance.setRowCount(0)
        tot_rev = 0.0
        tot_exp = 0.0
        service_rev_count = 0
        service_rev_sum = 0.0

        with get_db() as db:
            q = db.query(FinancialTransaction)

            if t_filter == 1:
                q = q.filter(FinancialTransaction.type == "RECEITA")
            elif t_filter == 2:
                q = q.filter(FinancialTransaction.type == "DESPESA")

            if s_filter != "Todos os Status":
                q = q.filter(FinancialTransaction.status == s_filter)

            transactions = q.order_by(FinancialTransaction.due_date.desc()).all()

            for tx in transactions:
                # Month filter
                if m_filter > 0:
                    d = tx.payment_date or tx.due_date
                    if d and d.month != m_filter:
                        continue

                r = self.tbl_finance.rowCount()
                self.tbl_finance.insertRow(r)

                it_id = QTableWidgetItem(str(tx.id))
                it_id.setData(Qt.UserRole, tx.id)
                self.tbl_finance.setItem(r, 0, it_id)

                it_type = QTableWidgetItem(tx.type)
                if tx.type == "RECEITA":
                    it_type.setForeground(Qt.green)
                    if tx.status == "PAGO":
                        tot_rev += tx.amount
                        if "Serviço" in tx.category or tx.service_record_id:
                            service_rev_count += 1
                            service_rev_sum += tx.amount
                else:
                    it_type.setForeground(Qt.red)
                    if tx.status == "PAGO":
                        tot_exp += tx.amount
                self.tbl_finance.setItem(r, 1, it_type)

                self.tbl_finance.setItem(r, 2, QTableWidgetItem(tx.category))
                self.tbl_finance.setItem(r, 3, QTableWidgetItem(tx.description))
                self.tbl_finance.setItem(r, 4, QTableWidgetItem(f"R$ {tx.amount:,.2f}"))
                self.tbl_finance.setItem(r, 5, QTableWidgetItem(tx.due_date.strftime("%d/%m/%Y") if tx.due_date else "—"))
                self.tbl_finance.setItem(r, 6, QTableWidgetItem(tx.payment_date.strftime("%d/%m/%Y") if tx.payment_date else "—"))
                self.tbl_finance.setItem(r, 7, QTableWidgetItem(tx.payment_method or "—"))

                it_status = QTableWidgetItem(tx.status)
                if tx.status == "PAGO":
                    it_status.setForeground(Qt.green)
                elif tx.status == "ATRASADO":
                    it_status.setForeground(Qt.red)
                else:
                    it_status.setForeground(Qt.yellow)
                self.tbl_finance.setItem(r, 8, it_status)

        self.kpi_tot_rev.update_value(f"R$ {tot_rev:,.2f}")
        self.kpi_tot_exp.update_value(f"R$ {tot_exp:,.2f}")
        net = tot_rev - tot_exp
        self.kpi_net.update_value(f"R$ {net:,.2f}")

        avg_ticket = (service_rev_sum / service_rev_count) if service_rev_count > 0 else 0.0
        self.kpi_ticket.update_value(f"R$ {avg_ticket:,.2f}", f"{service_rev_count} procedimentos considerados")

    def _on_item_selected(self):
        items = self.tbl_finance.selectedItems()
        if not items:
            self.selected_transaction_id = None
            return
        row = self.tbl_finance.currentRow()
        self.selected_transaction_id = self.tbl_finance.item(row, 0).data(Qt.UserRole)

    def _create_transaction(self, t_type: str):
        dlg = FinancialTransactionDialog(default_type=t_type, parent=self)
        if dlg.exec():
            self.load_transactions()

    def _edit_transaction(self):
        if not self.selected_transaction_id:
            QMessageBox.warning(self, "Atenção", "Selecione um lançamento financeiro na tabela.")
            return
        dlg = FinancialTransactionDialog(transaction_id=self.selected_transaction_id, parent=self)
        if dlg.exec():
            self.load_transactions()

    def _mark_paid(self):
        if not self.selected_transaction_id:
            QMessageBox.warning(self, "Atenção", "Selecione um lançamento financeiro na tabela.")
            return

        with get_db() as db:
            tx = db.query(FinancialTransaction).filter_by(id=self.selected_transaction_id).first()
            if not tx:
                return
            if tx.status == "PAGO":
                QMessageBox.information(self, "Informação", "Este lançamento já consta como PAGO.")
                return

            tx.status = "PAGO"
            tx.payment_date = date.today()
            db.commit()

        self.load_transactions()
        QMessageBox.information(self, "Sucesso", "Lançamento baixado como PAGO com sucesso!")

    def _delete_transaction(self):
        if not self.selected_transaction_id:
            return
        reply = QMessageBox.question(self, "Excluir Lançamento", "Tem certeza que deseja remover este lançamento financeiro?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                tx = db.query(FinancialTransaction).filter_by(id=self.selected_transaction_id).first()
                if tx:
                    db.delete(tx)
                    db.commit()
            self.load_transactions()

