from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QComboBox, QMessageBox, QFrame, QDialog, QTextEdit
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from src.database.connection import get_db
from src.database.models import Jewelry, JewelryMovement
from src.ui.dialogs.jewelry_dialog import JewelryDialog
from src.ui.dialogs.jewelry_movement_dialog import JewelryMovementDialog
from src.ui.theme import COLORS
from src.utils.image_manager import load_pixmap_safe, create_rounded_pixmap, ImageViewerDialog


class JewelryView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_jewelry_id = None
        self._selected_jewelry_name = ""
        self._selected_photo_path = None
        self._init_ui()
        self.load_jewelries()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # Header Title
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("ESTOQUE DE JOIAS & PIERCINGS")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Titânio ASTM F136, Aço Cirúrgico, Ouro, roscas internas e push-fit")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_sale = QPushButton("💎 Vender Joia (Balcão)")
        self.btn_sale.setObjectName("primary")
        self.btn_sale.clicked.connect(self._open_sale)
        header.addWidget(self.btn_sale)

        self.btn_new = QPushButton("+ Nova Joia")
        self.btn_new.clicked.connect(self._create_jewelry)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Filters Bar
        f_box = QFrame()
        f_box.setObjectName("card")
        f_layout = QHBoxLayout(f_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(10)

        f_layout.addWidget(QLabel("Categoria:"))
        self.cb_category = QComboBox()
        self.cb_category.addItems(["Todas as Joias", "Labret", "Argola", "Barbell", "Nostril", "Septum", "Microdermal", "Clicker", "Outros"])
        self.cb_category.currentIndexChanged.connect(self.load_jewelries)
        f_layout.addWidget(self.cb_category)

        f_layout.addWidget(QLabel("Filtro:"))
        self.cb_filter_alert = QComboBox()
        self.cb_filter_alert.addItems(["Todas as Joias", "⚠️ Apenas Estoque Baixo"])
        self.cb_filter_alert.currentIndexChanged.connect(self.load_jewelries)
        f_layout.addWidget(self.cb_filter_alert)

        f_layout.addWidget(QLabel("Busca:"))
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Nome, modelo, SKU ou material...")
        self.txt_search.textChanged.connect(self.load_jewelries)
        f_layout.addWidget(self.txt_search)

        btn_clear = QPushButton("Limpar")
        btn_clear.clicked.connect(self._reset_filters)
        f_layout.addWidget(btn_clear)

        main_layout.addWidget(f_box)

        # Table with Photo Column
        self.tbl_jewelries = QTableWidget(0, 11)
        self.tbl_jewelries.setHorizontalHeaderLabels([
            "Foto", "ID", "SKU", "Nome da Joia", "Categoria", "Material", "Gauge / Medida", "Estoque", "Custo", "Preço Venda", "Margem Lucro"
        ])
        self.tbl_jewelries.setIconSize(QSize(40, 40))
        self.tbl_jewelries.setColumnWidth(0, 56)
        self.tbl_jewelries.setColumnWidth(1, 46)
        self.tbl_jewelries.setColumnWidth(2, 90)
        self.tbl_jewelries.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_jewelries.itemSelectionChanged.connect(self._on_item_selected)
        self.tbl_jewelries.cellDoubleClicked.connect(self._on_cell_double_clicked)
        main_layout.addWidget(self.tbl_jewelries)

        # Action Buttons
        btn_bar = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Editar Joia")
        self.btn_edit.clicked.connect(self._edit_jewelry)
        btn_bar.addWidget(self.btn_edit)

        self.btn_view_photo = QPushButton("🔍 Ver Foto Ampliada")
        self.btn_view_photo.clicked.connect(self._view_photo_selected)
        btn_bar.addWidget(self.btn_view_photo)

        self.btn_movement = QPushButton("📦 Entrada / Reposição de Estoque")
        self.btn_movement.clicked.connect(self._open_movement)
        btn_bar.addWidget(self.btn_movement)

        self.btn_history = QPushButton("📜 Histórico de Vendas/Uso")
        self.btn_history.clicked.connect(self._view_history)
        btn_bar.addWidget(self.btn_history)

        self.btn_disable = QPushButton("🚫 Desativar")
        self.btn_disable.setObjectName("danger")
        self.btn_disable.clicked.connect(self._disable_jewelry)
        btn_bar.addWidget(self.btn_disable)

        btn_bar.addStretch()
        self.lbl_summary = QLabel("")
        self.lbl_summary.setStyleSheet(f"font-weight: 700; color: {COLORS['accent_cyan']};")
        btn_bar.addWidget(self.lbl_summary)

        main_layout.addLayout(btn_bar)

    def _reset_filters(self):
        self.cb_category.setCurrentIndex(0)
        self.cb_filter_alert.setCurrentIndex(0)
        self.txt_search.clear()
        self.load_jewelries()

    def load_jewelries(self):
        cat = self.cb_category.currentText()
        only_low = (self.cb_filter_alert.currentIndex() == 1)
        txt = self.txt_search.text().strip().lower()

        self.tbl_jewelries.setRowCount(0)
        total_items = 0
        total_value_cost = 0.0

        with get_db() as db:
            q = db.query(Jewelry).filter_by(active=True)
            if cat != "Todas as Joias":
                q = q.filter(Jewelry.category == cat)

            jewelries = q.order_by(Jewelry.name).all()

            for j in jewelries:
                if txt and (txt not in j.name.lower() and txt not in (j.sku or "").lower() and txt not in (j.material_type or "").lower()):
                    continue

                is_low = j.quantity <= j.min_stock
                if only_low and not is_low:
                    continue

                r = self.tbl_jewelries.rowCount()
                self.tbl_jewelries.insertRow(r)
                self.tbl_jewelries.setRowHeight(r, 48)

                # Photo Column
                raw_pix = load_pixmap_safe(j.photo_path, default_type="jewelry", size=QSize(40, 40))
                rounded = create_rounded_pixmap(raw_pix, size=40, radius=8)
                it_photo = QTableWidgetItem()
                it_photo.setIcon(QIcon(rounded))
                it_photo.setData(Qt.UserRole, j.photo_path)
                self.tbl_jewelries.setItem(r, 0, it_photo)

                it_id = QTableWidgetItem(str(j.id))
                it_id.setData(Qt.UserRole, j.id)
                self.tbl_jewelries.setItem(r, 1, it_id)
                self.tbl_jewelries.setItem(r, 2, QTableWidgetItem(j.sku or "—"))
                self.tbl_jewelries.setItem(r, 3, QTableWidgetItem(j.name))
                self.tbl_jewelries.setItem(r, 4, QTableWidgetItem(j.category))
                self.tbl_jewelries.setItem(r, 5, QTableWidgetItem(j.material_type or "—"))

                measure_str = f"{j.thickness_gauge or ''} / {j.length_diameter or ''}".strip(" /")
                self.tbl_jewelries.setItem(r, 6, QTableWidgetItem(measure_str or "—"))

                it_qty = QTableWidgetItem(f"{j.quantity} un")
                if is_low:
                    it_qty.setForeground(Qt.red)
                    it_qty.setText(f"⚠️ {j.quantity} un")
                self.tbl_jewelries.setItem(r, 7, it_qty)

                self.tbl_jewelries.setItem(r, 8, QTableWidgetItem(f"R$ {j.cost_price:,.2f}"))
                self.tbl_jewelries.setItem(r, 9, QTableWidgetItem(f"R$ {j.sale_price:,.2f}"))

                # Margin %
                margin = 0.0
                if j.cost_price > 0:
                    margin = ((j.sale_price - j.cost_price) / j.cost_price) * 100.0
                it_margin = QTableWidgetItem(f"{margin:.0f}%")
                if margin >= 100:
                    it_margin.setForeground(Qt.green)
                self.tbl_jewelries.setItem(r, 10, it_margin)

                total_items += j.quantity
                total_value_cost += (j.quantity * j.cost_price)

        self.lbl_summary.setText(f"Total: {self.tbl_jewelries.rowCount()} modelos ({total_items} peças) | Capital em Joias: R$ {total_value_cost:,.2f}")

    def _on_item_selected(self):
        items = self.tbl_jewelries.selectedItems()
        if not items:
            self.selected_jewelry_id = None
            self._selected_jewelry_name = ""
            self._selected_photo_path = None
            return
        row = self.tbl_jewelries.currentRow()
        self.selected_jewelry_id = self.tbl_jewelries.item(row, 1).data(Qt.UserRole)
        self._selected_jewelry_name = self.tbl_jewelries.item(row, 3).text()
        self._selected_photo_path = self.tbl_jewelries.item(row, 0).data(Qt.UserRole)

    def _on_cell_double_clicked(self, row, col):
        if col == 0:
            self._view_photo_selected()
        else:
            self._edit_jewelry()

    def _view_photo_selected(self):
        if not self.selected_jewelry_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma joia para visualizar a foto.")
            return
        dlg = ImageViewerDialog(f"Joia — {self._selected_jewelry_name}", self._selected_photo_path, self)
        dlg.exec()

    def _create_jewelry(self):
        dlg = JewelryDialog(parent=self)
        if dlg.exec():
            self.load_jewelries()

    def _edit_jewelry(self):
        if not self.selected_jewelry_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma joia na tabela.")
            return
        dlg = JewelryDialog(jewelry_id=self.selected_jewelry_id, parent=self)
        if dlg.exec():
            self.load_jewelries()

    def _open_sale(self):
        dlg = JewelryMovementDialog(jewelry_id=self.selected_jewelry_id, parent=self)
        if dlg.exec():
            self.load_jewelries()

    def _open_movement(self):
        dlg = JewelryMovementDialog(jewelry_id=self.selected_jewelry_id, parent=self)
        if dlg.exec():
            self.load_jewelries()

    def _view_history(self):
        if not self.selected_jewelry_id:
            QMessageBox.warning(self, "Atenção", "Selecione uma joia para visualizar o histórico.")
            return

        with get_db() as db:
            j = db.query(Jewelry).filter_by(id=self.selected_jewelry_id).first()
            if not j:
                return

            movs = db.query(JewelryMovement).filter_by(jewelry_id=j.id).order_by(JewelryMovement.date.desc()).all()
            lines = [f"HISTÓRICO DE MOVIMENTAÇÕES: {j.name.upper()} (Saldo Atual: {j.quantity} un)\n"]
            if not movs:
                lines.append("Nenhuma movimentação registrada.")
            else:
                for mov in movs:
                    dt = mov.date.strftime("%d/%m/%Y %H:%M")
                    lines.append(f"[{dt}] {mov.type} de {mov.quantity} un | Preço Unit: R$ {mov.unit_price:.2f} | Obs: {mov.notes or 'N/A'}")

            dlg = QDialog(self)
            dlg.setWindowTitle(f"Histórico de Joia - {j.name}")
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

    def _disable_jewelry(self):
        if not self.selected_jewelry_id:
            return
        reply = QMessageBox.question(self, "Desativar Joia", "Deseja desativar esta joia do catálogo?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                j = db.query(Jewelry).filter_by(id=self.selected_jewelry_id).first()
                if j:
                    j.active = False
                    db.commit()
            self.load_jewelries()
