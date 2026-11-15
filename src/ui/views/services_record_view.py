from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QComboBox, QDateEdit, QMessageBox, QDialog, QTextEdit, QFrame
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import ServiceRecord, Employee
from src.ui.dialogs.service_record_dialog import ServiceRecordDialog
from src.ui.theme import COLORS


class ServicesRecordView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self.load_records()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("HISTÓRICO GERAL DE PROCEDIMENTOS")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Fichas de atendimento realizadas, materiais descontados e fotos")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_new = QPushButton("+ Registrar Procedimento")
        self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self._create_record)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Filters Bar
        filter_box = QFrame()
        filter_box.setObjectName("card")
        f_layout = QHBoxLayout(filter_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(10)

        f_layout.addWidget(QLabel("Filtrar Tipo:"))
        self.cb_filter_type = QComboBox()
        self.cb_filter_type.addItems(["Todos os Tipos", "Tatuagem", "Piercing", "Troca de joia", "Manutenção", "Retoque"])
        self.cb_filter_type.currentIndexChanged.connect(self.load_records)
        f_layout.addWidget(self.cb_filter_type)

        f_layout.addWidget(QLabel("Profissional:"))
        self.cb_filter_emp = QComboBox()
        self._load_employees_filter()
        self.cb_filter_emp.currentIndexChanged.connect(self.load_records)
        f_layout.addWidget(self.cb_filter_emp)

        f_layout.addWidget(QLabel("Busca:"))
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Cliente ou descrição...")
        self.txt_search.textChanged.connect(self.load_records)
        f_layout.addWidget(self.txt_search)

        btn_filter_reset = QPushButton("Limpar")
        btn_filter_reset.clicked.connect(self._reset_filters)
        f_layout.addWidget(btn_filter_reset)

        main_layout.addWidget(filter_box)

        # Main Table
        self.tbl_records = QTableWidget(0, 8)
        self.tbl_records.setHorizontalHeaderLabels([
            "ID", "Data/Hora", "Cliente", "Tipo", "Descrição", "Profissional", "Valor Cobrado", "Comissão Artista"
        ])
        self.tbl_records.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        main_layout.addWidget(self.tbl_records)

        # Bottom Actions
        bottom_box = QHBoxLayout()
        btn_details = QPushButton("🔍 Ver Ficha Técnica Detalhada")
        btn_details.clicked.connect(self._view_details)
        bottom_box.addWidget(btn_details)
        bottom_box.addStretch()

        self.lbl_totals = QLabel("Total: 0 atendimentos | R$ 0,00")
        self.lbl_totals.setStyleSheet(f"font-weight: 700; color: {COLORS['accent_cyan']}; font-size: 13px;")
        bottom_box.addWidget(self.lbl_totals)
        main_layout.addLayout(bottom_box)

    def _load_employees_filter(self):
        self.cb_filter_emp.clear()
        self.cb_filter_emp.addItem("Todos os Profissionais", None)
        with get_db() as db:
            emps = db.query(Employee).all()
            for e in emps:
                self.cb_filter_emp.addItem(e.name, e.id)

    def _reset_filters(self):
        self.cb_filter_type.setCurrentIndex(0)
        self.cb_filter_emp.setCurrentIndex(0)
        self.txt_search.clear()
        self.load_records()

    def load_records(self):
        type_filter = self.cb_filter_type.currentText()
        emp_id = self.cb_filter_emp.currentData()
        search_txt = self.txt_search.text().strip().lower()

        self.tbl_records.setRowCount(0)
        tot_amount = 0.0

        with get_db() as db:
            q = db.query(ServiceRecord)

            if type_filter != "Todos os Tipos":
                q = q.filter(ServiceRecord.service_type == type_filter)
            if emp_id:
                q = q.filter(ServiceRecord.employee_id == emp_id)

            records = q.order_by(ServiceRecord.date.desc()).all()

            for r_item in records:
                # search text
                c_name = r_item.client.name if r_item.client else ""
                desc = r_item.description or ""
                if search_txt and (search_txt not in c_name.lower() and search_txt not in desc.lower()):
                    continue

                r = self.tbl_records.rowCount()
                self.tbl_records.insertRow(r)

                it_id = QTableWidgetItem(str(r_item.id))
                it_id.setData(Qt.UserRole, r_item.id)
                self.tbl_records.setItem(r, 0, it_id)
                self.tbl_records.setItem(r, 1, QTableWidgetItem(r_item.date.strftime("%d/%m/%Y %H:%M")))
                self.tbl_records.setItem(r, 2, QTableWidgetItem(c_name))
                self.tbl_records.setItem(r, 3, QTableWidgetItem(r_item.service_type))
                self.tbl_records.setItem(r, 4, QTableWidgetItem(desc))
                self.tbl_records.setItem(r, 5, QTableWidgetItem(r_item.employee.name if r_item.employee else "—"))
                self.tbl_records.setItem(r, 6, QTableWidgetItem(f"R$ {r_item.charged_value:,.2f}"))
                self.tbl_records.setItem(r, 7, QTableWidgetItem(f"R$ {r_item.employee_commission_value:,.2f} ({r_item.employee_commission_rate:.0f}%)"))

                tot_amount += r_item.charged_value

        self.lbl_totals.setText(f"Total: {self.tbl_records.rowCount()} procedimento(s) | Faturamento: R$ {tot_amount:,.2f}")

    def _create_record(self):
        dlg = ServiceRecordDialog(parent=self)
        if dlg.exec():
            self.load_records()

    def _view_details(self):
        row = self.tbl_records.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Atenção", "Selecione um procedimento na tabela.")
            return

        sid = self.tbl_records.item(row, 0).data(Qt.UserRole)
        with get_db() as db:
            s = db.query(ServiceRecord).filter_by(id=sid).first()
            if not s:
                return

            c_name = s.client.name if s.client else "N/I"
            e_name = s.employee.name if s.employee else "N/I"

            details = f"=== FICHA DE ATENDIMENTO Nº {s.id} ===\n\n"
            details += f"Data: {s.date.strftime('%d/%m/%Y %H:%M')}\n"
            details += f"Cliente: {c_name}\n"
            details += f"Profissional Responsável: {e_name}\n"
            details += f"Tipo de Procedimento: {s.service_type}\n"
            details += f"Descrição: {s.description}\n"
            details += f"Valor Cobrado: R$ {s.charged_value:,.2f} (Pagamento: {s.payment_method})\n"
            details += f"Comissão do Artista: R$ {s.employee_commission_value:,.2f} ({s.employee_commission_rate}%)\n"
            details += f"Retenção do Estúdio: R$ {s.studio_net_value:,.2f}\n\n"

            # Materials
            details += "MATERIAIS CONSUMIDOS:\n"
            if s.materials_used:
                for mu in s.materials_used:
                    details += f"  • {mu.material.name}: {mu.quantity} {mu.material.unit}\n"
            else:
                details += "  Nenhum insumo extra registrado.\n"

            # Jewelries
            details += "\nJOIAS UTILIZADAS:\n"
            if s.jewelries_used:
                for ju in s.jewelries_used:
                    details += f"  • {ju.jewelry.name} ({ju.jewelry.material_type or ''}): {ju.quantity} un\n"
            else:
                details += "  Nenhuma joia vinculada.\n"

            # Photos
            details += f"\nFOTOGRAFIAS ANEXADAS ({len(s.photos)}):\n"
            for p in s.photos:
                details += f"  • {p.file_path}\n"

            if s.observations:
                details += f"\nOBSERVAÇÕES / CUIDADOS:\n{s.observations}\n"

            dlg = QDialog(self)
            dlg.setWindowTitle(f"Detalhes do Atendimento #{s.id}")
            dlg.setFixedSize(560, 480)
            l = QVBoxLayout(dlg)
            t = QTextEdit()
            t.setReadOnly(True)
            t.setPlainText(details)
            l.addWidget(t)
            btn_close = QPushButton("Fechar")
            btn_close.clicked.connect(dlg.accept)
            l.addWidget(btn_close)
            dlg.exec()

