from datetime import date
from dateutil.relativedelta import relativedelta
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QSpinBox,
    QPushButton, QMessageBox, QTextEdit
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import FinancialTransaction
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class FinancialTransactionDialog(QDialog):
    def __init__(self, transaction_id: int = None, default_type: str = "DESPESA", parent=None):
        super().__init__(parent)
        self.transaction_id = transaction_id
        self.default_type = default_type
        self.setWindowTitle("Editar Lançamento" if transaction_id else "Novo Lançamento Financeiro")
        self.setFixedSize(580, 620)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        if transaction_id:
            self._load_transaction()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("LANÇAMENTO FINANCEIRO")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        # Type
        grid.addWidget(QLabel("Tipo de Lançamento *:"), 0, 0)
        self.cb_type = QComboBox()
        self.cb_type.addItems(["DESPESA", "RECEITA"])
        idx_t = self.cb_type.findText(self.default_type)
        if idx_t >= 0:
            self.cb_type.setCurrentIndex(idx_t)
        self.cb_type.currentIndexChanged.connect(self._on_type_changed)
        grid.addWidget(self.cb_type, 0, 1)

        # Category
        grid.addWidget(QLabel("Categoria *:"), 1, 0)
        self.cb_category = QComboBox()
        grid.addWidget(self.cb_category, 1, 1)

        # Description
        grid.addWidget(QLabel("Descrição *:"), 2, 0)
        self.txt_description = QLineEdit()
        self.txt_description.setPlaceholderText("Ex: Conta de Luz / Aluguel do Estúdio")
        grid.addWidget(self.txt_description, 2, 1)

        # Amount
        grid.addWidget(QLabel("Valor (R$) *:"), 3, 0)
        self.sp_amount = QDoubleSpinBox()
        self.sp_amount.setRange(0.01, 999999.0)
        self.sp_amount.setPrefix("R$ ")
        self.sp_amount.setValue(100.0)
        grid.addWidget(self.sp_amount, 3, 1)

        # Due Date & Payment Date
        grid.addWidget(QLabel("Data de Vencimento *:"), 4, 0)
        self.dt_due = QDateEdit()
        self.dt_due.setCalendarPopup(True)
        self.dt_due.setDisplayFormat("dd/MM/yyyy")
        self.dt_due.setDate(QDate.currentDate())
        grid.addWidget(self.dt_due, 4, 1)

        grid.addWidget(QLabel("Data de Pagamento:"), 5, 0)
        self.dt_payment = QDateEdit()
        self.dt_payment.setCalendarPopup(True)
        self.dt_payment.setDisplayFormat("dd/MM/yyyy")
        self.dt_payment.setDate(QDate.currentDate())
        grid.addWidget(self.dt_payment, 5, 1)

        # Payment Method & Status
        grid.addWidget(QLabel("Forma de Pagamento:"), 6, 0)
        self.cb_payment_method = QComboBox()
        self.cb_payment_method.addItems(["Pix", "Boleto", "Cartão de Crédito", "Cartão de Débito", "Dinheiro", "Transferência", "Outros"])
        grid.addWidget(self.cb_payment_method, 6, 1)

        grid.addWidget(QLabel("Situação *:"), 7, 0)
        self.cb_status = QComboBox()
        self.cb_status.addItems(["PAGO", "PENDENTE", "ATRASADO"])
        grid.addWidget(self.cb_status, 7, 1)

        # Installments
        grid.addWidget(QLabel("Parcelamento (Repetir):"), 8, 0)
        self.sp_installments = QSpinBox()
        self.sp_installments.setRange(1, 48)
        self.sp_installments.setValue(1)
        self.sp_installments.setSuffix(" parcela(s)")
        if self.transaction_id:
            self.sp_installments.setEnabled(False)
        grid.addWidget(self.sp_installments, 8, 1)

        layout.addLayout(grid)

        layout.addWidget(QLabel("Observações Financeiras:"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setPlaceholderText("Notas sobre nota fiscal, comprovante, etc.")
        self.txt_notes.setMaximumHeight(65)
        layout.addWidget(self.txt_notes)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar Lançamento")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

        self._on_type_changed()

    def _on_type_changed(self):
        self.cb_category.clear()
        t = self.cb_type.currentText()
        if t == "RECEITA":
            self.cb_category.addItems([
                "Serviços de tatuagem",
                "Serviços de piercing",
                "Venda de joias",
                "Outros recebimentos"
            ])
        else:
            self.cb_category.addItems([
                "Aluguel",
                "Compra de materiais",
                "Compra de joias",
                "Água",
                "Energia",
                "Internet",
                "Marketing",
                "Salários",
                "Comissões",
                "Manutenção",
                "Outras despesas"
            ])

    def _load_transaction(self):
        with get_db() as db:
            tx = db.query(FinancialTransaction).filter_by(id=self.transaction_id).first()
            if not tx:
                return
            idx_t = self.cb_type.findText(tx.type)
            if idx_t >= 0:
                self.cb_type.setCurrentIndex(idx_t)
            self._on_type_changed()
            idx_c = self.cb_category.findText(tx.category)
            if idx_c >= 0:
                self.cb_category.setCurrentIndex(idx_c)
            self.txt_description.setText(tx.description)
            self.sp_amount.setValue(tx.amount)
            if tx.due_date:
                self.dt_due.setDate(QDate(tx.due_date.year, tx.due_date.month, tx.due_date.day))
            if tx.payment_date:
                self.dt_payment.setDate(QDate(tx.payment_date.year, tx.payment_date.month, tx.payment_date.day))
            idx_p = self.cb_payment_method.findText(tx.payment_method or "Pix")
            if idx_p >= 0:
                self.cb_payment_method.setCurrentIndex(idx_p)
            idx_s = self.cb_status.findText(tx.status or "PAGO")
            if idx_s >= 0:
                self.cb_status.setCurrentIndex(idx_s)
            self.txt_notes.setPlainText(tx.notes or "")

    def _save(self):
        desc = self.txt_description.text().strip()
        if not desc:
            QMessageBox.warning(self, "Atenção", "Preencha a descrição do lançamento.")
            return

        tx_type = self.cb_type.currentText()
        cat = self.cb_category.currentText()
        amount = self.sp_amount.value()
        status = self.cb_status.currentText()

        qd_due = self.dt_due.date()
        base_due = date(qd_due.year(), qd_due.month(), qd_due.day())

        qd_pay = self.dt_payment.date()
        pay_date = date(qd_pay.year(), qd_pay.month(), qd_pay.day()) if status == "PAGO" else None

        pay_method = self.cb_payment_method.currentText()
        notes = self.txt_notes.toPlainText().strip()
        total_installments = self.sp_installments.value()

        session = current_session()
        with get_db() as db:
            if self.transaction_id:
                tx = db.query(FinancialTransaction).filter_by(id=self.transaction_id).first()
                tx.type = tx_type
                tx.category = cat
                tx.description = desc
                tx.amount = amount
                tx.due_date = base_due
                tx.payment_date = pay_date
                tx.payment_method = pay_method
                tx.status = status
                tx.notes = notes
                action = "TRANSACTION_UPDATED"
            else:
                action = "TRANSACTION_CREATED"
                for i in range(1, total_installments + 1):
                    # Installment due date advances monthly
                    inst_due = base_due + relativedelta(months=i - 1)
                    inst_desc = f"{desc} ({i}/{total_installments})" if total_installments > 1 else desc
                    inst_status = status if i == 1 else "PENDENTE"
                    inst_pay_date = pay_date if (i == 1 and status == "PAGO") else None

                    tx = FinancialTransaction(
                        type=tx_type,
                        category=cat,
                        description=inst_desc,
                        amount=amount,
                        due_date=inst_due,
                        payment_date=inst_pay_date,
                        payment_method=pay_method,
                        status=inst_status,
                        installment_current=i,
                        installment_total=total_installments,
                        created_by_user_id=session.user_id,
                        notes=notes
                    )
                    db.add(tx)

            db.commit()
            log_audit(action, f"Lançamento financeiro '{desc}' - R$ {amount:.2f}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Lançamento financeiro registrado com sucesso!")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        if not self.transaction_id:
            return bool(
                self.txt_description.text().strip() or
                self.txt_notes.toPlainText().strip()
            )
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

