from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QComboBox, QMessageBox, QSplitter, QFrame, QDialog, QTextEdit
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import Material, MaterialMovement
from src.ui.dialogs.material_dialog import MaterialDialog
from src.ui.dialogs.material_movement_dialog import MaterialMovementDialog
from src.ui.theme import COLORS


class MaterialsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_material_id = None
        self._init_ui()
        self.load_materials()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("ESTOQUE DE MATERIAIS & INSUMOS")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Agulhas, cartuchos, tintas, descartáveis com controle de lote e validade")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_move = QPushButton("📦 Lançar Movimentação (Entrada/Saída)")
        self.btn_move.clicked.connect(self._open_movement)
        header.addWidget(self.btn_move)

        self.btn_new = QPushButton("+ Novo Material")
        self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self._create_material)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Filter Bar
        f_box = QFrame()
        f_box.setObjectName("card")
        f_layout = QHBoxLayout(f_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(10)

        f_layout.addWidget(QLabel("Categoria:"))
        self.cb_category = QComboBox()
        self.cb_category.addItems([
            "Todas as Categorias", "Agulhas", "Cartuchos", "Tintas", "Luvas",
            "Máscaras", "Produtos de higienização", "Materiais descartáveis", "Equipamentos", "Outros"
        ])
        self.cb_category.currentIndexChanged.connect(self.load_materials)
        f_layout.addWidget(self.cb_category)

        f_layout.addWidget(QLabel("Status:"))
        self.cb_status_filter = QComboBox()
        self.cb_status_filter.addItems(["Todos os Materiais", "⚠️ Apenas Estoque Baixo", "⏳ Validade Próxima (30 dias)"])
        self.cb_status_filter.currentIndexChanged.connect(self.load_materials)
        f_layout.addWidget(self.cb_status_filter)

        f_layout.addWidget(QLabel("Busca:"))
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Nome, código ou marca...")
        self.txt_search.textChanged.connect(self.load_materials)
        f_layout.addWidget(self.txt_search)

        btn_clear = QPushButton("Limpar")
        btn_clear.clicked.connect(self._reset_filters)
        f_layout.addWidget(btn_clear)

        main_layout.addWidget(f_box)

        # Table
        self.tbl_materials = QTableWidget(0, 9)
        self.tbl_materials.setHorizontalHeaderLabels([
            "ID", "Código", "Material", "Categoria", "Marca", "Estoque Atual", "Estoque Mín.", "Custo Unit.", "Validade"
        ])
        self.tbl_materials.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_materials.itemSelectionChanged.connect(self._on_item_selected)
        main_layout.addWidget(self.tbl_materials)

        # Action Buttons
        btn_bar = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Editar Material")
        self.btn_edit.clicked.connect(self._edit_material)
        btn_bar.addWidget(self.btn_edit)

        self.btn_history = QPushButton("📜 Histórico de Movimentações")
        self.btn_history.clicked.connect(self._view_history)
        btn_bar.addWidget(self.btn_history)

        self.btn_disable = QPushButton("🚫 Desativar")
        self.btn_disable.setObjectName("danger")
        self.btn_disable.clicked.connect(self._disable_material)
        btn_bar.addWidget(self.btn_disable)

        btn_bar.addStretch()
        self.lbl_summary = QLabel("")
        self.lbl_summary.setStyleSheet(f"font-weight: 700; color: {COLORS['text_secondary']};")
        btn_bar.addWidget(self.lbl_summary)

        main_layout.addLayout(btn_bar)

    def _reset_filters(self):
        self.cb_category.setCurrentIndex(0)
        self.cb_status_filter.setCurrentIndex(0)
        self.txt_search.clear()
        self.load_materials()

    def load_materials(self):
        cat = self.cb_category.currentText()
        status_f = self.cb_status_filter.currentIndex()
        txt = self.txt_search.text().strip().lower()

        self.tbl_materials.setRowCount(0)
        today = date.today()

        with get_db() as db:
            q = db.query(Material).filter_by(active=True)
            if cat != "Todas as Categorias":
                q = q.filter(Material.category == cat)

            materials = q.order_by(Material.name).all()

            for m in materials:
                if txt and (txt not in m.name.lower() and txt not in (m.internal_code or "").lower() and txt not in (m.brand or "").lower()):
                    continue

                is_low = m.quantity <= m.min_stock
                is_near_exp = False
                if m.expiration_date:
                    days_left = (m.expiration_date - today).days
                    is_near_exp = (0 <= days_left <= 30)

                if status_f == 1 and not is_low:
                    continue
                if status_f == 2 and not is_near_exp:
                    continue

                r = self.tbl_materials.rowCount()
                self.tbl_materials.insertRow(r)

                it_id = QTableWidgetItem(str(m.id))
                it_id.setData(Qt.UserRole, m.id)
                self.tbl_materials.setItem(r, 0, it_id)
                self.tbl_materials.setItem(r, 1, QTableWidgetItem(m.internal_code or "—"))
                self.tbl_materials.setItem(r, 2, QTableWidgetItem(m.name))
                self.tbl_materials.setItem(r, 3, QTableWidgetItem(m.category))
                self.tbl_materials.setItem(r, 4, QTableWidgetItem(m.brand or "—"))

                it_qty = QTableWidgetItem(f"{m.quantity:g} {m.unit}")
                if is_low:
                    it_qty.setForeground(Qt.red)
                    it_qty.setText(f"⚠️ {m.quantity:g} {m.unit}")
                self.tbl_materials.setItem(r, 5, it_qty)

                self.tbl_materials.setItem(r, 6, QTableWidgetItem(f"{m.min_stock:g} {m.unit}"))
                self.tbl_materials.setItem(r, 7, QTableWidgetItem(f"R$ {m.cost_price:,.2f}"))

                exp_str = m.expiration_date.strftime("%d/%m/%Y") if m.expiration_date else "—"
                it_exp = QTableWidgetItem(exp_str)
                if is_near_exp:
                    it_exp.setForeground(Qt.yellow)
                    it_exp.setText(f"⏳ {exp_str}")
                self.tbl_materials.setItem(r, 8, it_exp)

        self.lbl_summary.setText(f"Total: {self.tbl_materials.rowCount()} itens listados")

    def _on_item_selected(self):
        items = self.tbl_materials.selectedItems()
        if not items:
            self.selected_material_id = None
            return
        row = self.tbl_materials.currentRow()
        self.selected_material_id = self.tbl_materials.item(row, 0).data(Qt.UserRole)

    def _create_material(self):
        dlg = MaterialDialog(parent=self)
        if dlg.exec():
            self.load_materials()

    def _edit_material(self):
        if not self.selected_material_id:
            QMessageBox.warning(self, "Atenção", "Selecione um material na tabela.")
            return
        dlg = MaterialDialog(material_id=self.selected_material_id, parent=self)
        if dlg.exec():
            self.load_materials()

    def _open_movement(self):
        dlg = MaterialMovementDialog(material_id=self.selected_material_id, parent=self)
        if dlg.exec():
            self.load_materials()

    def _view_history(self):
        if not self.selected_material_id:
            QMessageBox.warning(self, "Atenção", "Selecione um material para consultar o histórico.")
            return

        with get_db() as db:
            m = db.query(Material).filter_by(id=self.selected_material_id).first()
            if not m:
                return

            movs = db.query(MaterialMovement).filter_by(material_id=m.id).order_by(MaterialMovement.date.desc()).all()
            lines = [f"HISTÓRICO DE MOVIMENTAÇÕES: {m.name.upper()} (Saldo Atual: {m.quantity} {m.unit})\n"]
            if not movs:
                lines.append("Nenhuma movimentação registrada.")
            else:
                for mov in movs:
                    dt = mov.date.strftime("%d/%m/%Y %H:%M")
                    lines.append(f"[{dt}] {mov.type} de {mov.quantity} {m.unit} | Motivo: {mov.reason or 'N/A'}")

            dlg = QDialog(self)
            dlg.setWindowTitle(f"Histórico de Movimentação - {m.name}")
            dlg.setFixedSize(540, 420)
            l = QVBoxLayout(dlg)
            t = QTextEdit()
            t.setReadOnly(True)
            t.setPlainText("\n".join(lines))
            l.addWidget(t)
            btn_ok = QPushButton("Fechar")
            btn_ok.clicked.connect(dlg.accept)
            l.addWidget(btn_ok)
            dlg.exec()

    def _disable_material(self):
        if not self.selected_material_id:
            return
        reply = QMessageBox.question(self, "Desativar Material", "Deseja desativar este item do estoque?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                m = db.query(Material).filter_by(id=self.selected_material_id).first()
                if m:
                    m.active = False
                    db.commit()
            self.load_materials()

