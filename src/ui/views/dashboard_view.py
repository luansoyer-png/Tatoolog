from datetime import datetime, date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QFrame, QScrollArea, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QComboBox, QMessageBox
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QColor, QFont
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from src.database.connection import get_db
from src.database.models import (
    FinancialTransaction, ServiceRecord, Appointment, Client,
    Material, Jewelry, Employee
)
from src.ui.components.kpi_card import KPICard
from src.ui.dialogs.client_dialog import ClientDialog
from src.ui.theme import COLORS
from src.utils.image_manager import load_pixmap_safe, create_rounded_pixmap, ImageViewerDialog
from src.utils.whatsapp import open_whatsapp_chat, open_whatsapp_birthday_message

MONTH_NAMES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
]


class DashboardView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self.refresh_data()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(14)

        # Header Title
        header_layout = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("DASHBOARD GERENCIAL")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Visão panorâmica em tempo real do estúdio de tatuagem e piercing")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header_layout.addLayout(v_title)
        header_layout.addStretch()

        btn_refresh = QPushButton("🔄 Atualizar Indicadores")
        btn_refresh.clicked.connect(self.refresh_data)
        header_layout.addWidget(btn_refresh)
        main_layout.addLayout(header_layout)

        # Scroll area for entire dashboard
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll_content = QWidget()
        self.dash_layout = QVBoxLayout(scroll_content)
        self.dash_layout.setSpacing(16)

        # 1. Top KPI Cards Grid
        self.kpi_grid = QGridLayout()
        self.kpi_grid.setSpacing(12)

        self.kpi_day_rev = KPICard("Faturamento Hoje", "R$ 0,00", "Receitas de hoje", COLORS["success"])
        self.kpi_month_rev = KPICard("Faturamento Mês", "R$ 0,00", "Receitas do mês corrente", COLORS["primary"])
        self.kpi_month_exp = KPICard("Despesas Mês", "R$ 0,00", "Despesas pagas no mês", COLORS["danger"])
        self.kpi_profit = KPICard("Lucro Estimado Mês", "R$ 0,00", "Receitas - Despesas", COLORS["accent_cyan"])

        self.kpi_grid.addWidget(self.kpi_day_rev, 0, 0)
        self.kpi_grid.addWidget(self.kpi_month_rev, 0, 1)
        self.kpi_grid.addWidget(self.kpi_month_exp, 0, 2)
        self.kpi_grid.addWidget(self.kpi_profit, 0, 3)

        self.kpi_services = KPICard("Serviços Realizados", "0", "Atendimentos finalizados", COLORS["primary"])
        self.kpi_clients = KPICard("Clientes Cadastrados", "0", "Total na base de dados", COLORS["accent_gold"])
        self.kpi_low_stock = KPICard("Estoque em Alerta", "0 itens", "Materiais e joias baixos", COLORS["warning"])
        self.kpi_overdue = KPICard("Contas Vencidas", "R$ 0,00", "Pendências financeiras", COLORS["danger"])

        self.kpi_grid.addWidget(self.kpi_services, 1, 0)
        self.kpi_grid.addWidget(self.kpi_clients, 1, 1)
        self.kpi_grid.addWidget(self.kpi_low_stock, 1, 2)
        self.kpi_grid.addWidget(self.kpi_overdue, 1, 3)

        self.dash_layout.addLayout(self.kpi_grid)

        # 2. Charts and Upcoming Appointments Row
        mid_layout = QHBoxLayout()
        mid_layout.setSpacing(14)

        # Matplotlib Chart Frame
        chart_frame = QFrame()
        chart_frame.setObjectName("card")
        c_layout = QVBoxLayout(chart_frame)
        c_layout.setContentsMargins(12, 12, 12, 12)

        lbl_chart_title = QLabel("DESEMPENHO FINANCEIRO & SERVIÇOS")
        lbl_chart_title.setStyleSheet(f"font-weight: 700; color: {COLORS['primary_hover']}; font-size: 13px;")
        c_layout.addWidget(lbl_chart_title)

        self.figure = Figure(figsize=(5, 3.2), dpi=100)
        self.figure.patch.set_facecolor(COLORS["bg_card"])
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background: transparent;")
        c_layout.addWidget(self.canvas)
        mid_layout.addWidget(chart_frame, 3)

        # Today / Upcoming Appointments Frame
        app_frame = QFrame()
        app_frame.setObjectName("card")
        a_layout = QVBoxLayout(app_frame)
        a_layout.setContentsMargins(12, 12, 12, 12)

        lbl_app_title = QLabel("PRÓXIMOS AGENDAMENTOS (HOJE & ADIANTE)")
        lbl_app_title.setStyleSheet(f"font-weight: 700; color: {COLORS['accent_cyan']}; font-size: 13px;")
        a_layout.addWidget(lbl_app_title)

        self.tbl_upcoming = QTableWidget(0, 4)
        self.tbl_upcoming.setHorizontalHeaderLabels(["Horário", "Cliente", "Profissional", "Status"])
        self.tbl_upcoming.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        a_layout.addWidget(self.tbl_upcoming)

        mid_layout.addWidget(app_frame, 2)
        self.dash_layout.addLayout(mid_layout)

        # 3. Aniversariantes do Mês (Section 7.1)
        bday_frame = QFrame()
        bday_frame.setObjectName("card")
        bday_frame.setStyleSheet(f"background-color: {COLORS['card']}; border: 1px solid {COLORS['border']}; border-radius: 8px;")
        b_layout = QVBoxLayout(bday_frame)
        b_layout.setContentsMargins(14, 12, 14, 12)
        b_layout.setSpacing(10)

        bday_head = QHBoxLayout()
        lbl_bday_title = QLabel("🎂 ANIVERSARIANTES DO MÊS — RELACIONAMENTO & FIDELIZAÇÃO")
        lbl_bday_title.setStyleSheet(f"font-weight: 800; color: {COLORS['accent_gold']}; font-size: 13px; letter-spacing: 0.5px;")
        bday_head.addWidget(lbl_bday_title)
        bday_head.addStretch()

        bday_head.addWidget(QLabel("Consultar Mês:"))
        self.cb_bday_month = QComboBox()
        for idx, m_name in enumerate(MONTH_NAMES, start=1):
            self.cb_bday_month.addItem(f"{idx:02d} - {m_name}", idx)
        self.cb_bday_month.setCurrentIndex(datetime.now().month - 1)
        self.cb_bday_month.currentIndexChanged.connect(self._refresh_birthdays_section)
        bday_head.addWidget(self.cb_bday_month)

        b_layout.addLayout(bday_head)

        self.tbl_dash_birthdays = QTableWidget(0, 7)
        self.tbl_dash_birthdays.setHorizontalHeaderLabels([
            "Foto", "Dia", "Cliente", "Idade", "Telefone", "WhatsApp", "Ações"
        ])
        self.tbl_dash_birthdays.setIconSize(QSize(36, 36))
        self.tbl_dash_birthdays.setColumnWidth(0, 50)
        self.tbl_dash_birthdays.setColumnWidth(1, 110)
        self.tbl_dash_birthdays.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_dash_birthdays.setColumnWidth(3, 80)
        self.tbl_dash_birthdays.setColumnWidth(4, 130)
        self.tbl_dash_birthdays.setColumnWidth(5, 210)
        self.tbl_dash_birthdays.setColumnWidth(6, 90)
        self.tbl_dash_birthdays.setMaximumHeight(180)
        self.tbl_dash_birthdays.cellDoubleClicked.connect(self._on_bday_cell_double_clicked)
        b_layout.addWidget(self.tbl_dash_birthdays)

        self.dash_layout.addWidget(bday_frame)

        # 4. Stock Low Warnings Table
        stock_frame = QFrame()
        stock_frame.setObjectName("card")
        s_layout = QVBoxLayout(stock_frame)
        s_layout.setContentsMargins(12, 12, 12, 12)

        lbl_stock_title = QLabel("⚠️ ITENS COM ESTOQUE BAIXO OU VALIDADE PRÓXIMA")
        lbl_stock_title.setStyleSheet(f"font-weight: 700; color: {COLORS['warning']}; font-size: 13px;")
        s_layout.addWidget(lbl_stock_title)

        self.tbl_low_stock = QTableWidget(0, 5)
        self.tbl_low_stock.setHorizontalHeaderLabels(["Item / Descrição", "Tipo", "Estoque Atual", "Estoque Mínimo", "Validade"])
        self.tbl_low_stock.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_low_stock.setMaximumHeight(130)
        s_layout.addWidget(self.tbl_low_stock)

        self.dash_layout.addWidget(stock_frame)

        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll)

    def refresh_data(self):
        today = date.today()
        month_start = date(today.year, today.month, 1)

        with get_db() as db:
            # 1. Financial KPIs
            today_txs = db.query(FinancialTransaction).filter(
                FinancialTransaction.type == "RECEITA",
                FinancialTransaction.status == "PAGO",
                FinancialTransaction.payment_date == today
            ).all()
            today_rev = sum(t.amount for t in today_txs)
            self.kpi_day_rev.update_value(f"R$ {today_rev:,.2f}")

            month_rev_txs = db.query(FinancialTransaction).filter(
                FinancialTransaction.type == "RECEITA",
                FinancialTransaction.status == "PAGO",
                FinancialTransaction.payment_date >= month_start
            ).all()
            month_rev = sum(t.amount for t in month_rev_txs)
            self.kpi_month_rev.update_value(f"R$ {month_rev:,.2f}")

            month_exp_txs = db.query(FinancialTransaction).filter(
                FinancialTransaction.type == "DESPESA",
                FinancialTransaction.status == "PAGO",
                FinancialTransaction.payment_date >= month_start
            ).all()
            month_exp = sum(t.amount for t in month_exp_txs)
            self.kpi_month_exp.update_value(f"R$ {month_exp:,.2f}")

            profit = month_rev - month_exp
            self.kpi_profit.update_value(f"R$ {profit:,.2f}")

            srv_count = db.query(ServiceRecord).count()
            self.kpi_services.update_value(str(srv_count), f"{srv_count} procedimentos cadastrados")

            cli_count = db.query(Client).filter_by(active=True).count()
            self.kpi_clients.update_value(str(cli_count), "Clientes ativos")

            overdue_txs = db.query(FinancialTransaction).filter(
                FinancialTransaction.type == "DESPESA",
                FinancialTransaction.status != "PAGO",
                FinancialTransaction.due_date < today
            ).all()
            overdue_tot = sum(t.amount for t in overdue_txs)
            self.kpi_overdue.update_value(f"R$ {overdue_tot:,.2f}", f"{len(overdue_txs)} conta(s) em atraso")

            # Low Stock
            low_mats = db.query(Material).filter(
                Material.active == True,
                Material.quantity <= Material.min_stock
            ).all()
            low_jewels = db.query(Jewelry).filter(
                Jewelry.active == True,
                Jewelry.quantity <= Jewelry.min_stock
            ).all()
            tot_low = len(low_mats) + len(low_jewels)
            self.kpi_low_stock.update_value(f"{tot_low} alerta(s)", f"{len(low_mats)} materiais, {len(low_jewels)} joias")

            # Populate Low Stock Table
            self.tbl_low_stock.setRowCount(0)
            for m in low_mats:
                r = self.tbl_low_stock.rowCount()
                self.tbl_low_stock.insertRow(r)
                self.tbl_low_stock.setItem(r, 0, QTableWidgetItem(f"{m.name} ({m.category})"))
                self.tbl_low_stock.setItem(r, 1, QTableWidgetItem("Material"))
                self.tbl_low_stock.setItem(r, 2, QTableWidgetItem(f"{m.quantity} {m.unit}"))
                self.tbl_low_stock.setItem(r, 3, QTableWidgetItem(f"{m.min_stock} {m.unit}"))
                exp_str = m.expiration_date.strftime("%d/%m/%Y") if m.expiration_date else "N/A"
                self.tbl_low_stock.setItem(r, 4, QTableWidgetItem(exp_str))

            for j in low_jewels:
                r = self.tbl_low_stock.rowCount()
                self.tbl_low_stock.insertRow(r)
                self.tbl_low_stock.setItem(r, 0, QTableWidgetItem(f"{j.name} ({j.category} - {j.material_type or ''})"))
                self.tbl_low_stock.setItem(r, 1, QTableWidgetItem("Joia Piercing"))
                self.tbl_low_stock.setItem(r, 2, QTableWidgetItem(f"{j.quantity} un"))
                self.tbl_low_stock.setItem(r, 3, QTableWidgetItem(f"{j.min_stock} un"))
                self.tbl_low_stock.setItem(r, 4, QTableWidgetItem("Indeterminado"))

            # Upcoming Appointments
            upcoming = db.query(Appointment).filter(
                Appointment.scheduled_date >= today,
                Appointment.status.in_(["AGENDADO", "CONFIRMADO"])
            ).order_by(Appointment.scheduled_date, Appointment.start_time).limit(10).all()

            self.tbl_upcoming.setRowCount(0)
            for app in upcoming:
                r = self.tbl_upcoming.rowCount()
                self.tbl_upcoming.insertRow(r)
                time_str = f"{app.scheduled_date.strftime('%d/%m')} {app.start_time.strftime('%H:%M')}"
                self.tbl_upcoming.setItem(r, 0, QTableWidgetItem(time_str))
                self.tbl_upcoming.setItem(r, 1, QTableWidgetItem(app.client.name if app.client else "N/I"))
                self.tbl_upcoming.setItem(r, 2, QTableWidgetItem(app.employee.name if app.employee else "N/I"))
                self.tbl_upcoming.setItem(r, 3, QTableWidgetItem(app.status))

            # 4. Render Matplotlib Chart
            self._render_chart(month_rev, month_exp, profit)

        # 5. Populate Birthdays Section
        self._refresh_birthdays_section()

    def _refresh_birthdays_section(self):
        target_month = self.cb_bday_month.currentData()
        today = date.today()
        self.tbl_dash_birthdays.setRowCount(0)

        with get_db() as db:
            clients = db.query(Client).filter(
                Client.active == True,
                Client.birth_date != None
            ).all()

            month_clients = [c for c in clients if c.birth_date and c.birth_date.month == target_month]
            month_clients.sort(key=lambda c: c.birth_date.day)

            for c in month_clients:
                b_day = c.birth_date.day
                is_today = (target_month == today.month and b_day == today.day)
                age_turning = today.year - c.birth_date.year
                if age_turning < 0:
                    age_turning = 0

                r = self.tbl_dash_birthdays.rowCount()
                self.tbl_dash_birthdays.insertRow(r)
                self.tbl_dash_birthdays.setRowHeight(r, 44)

                # Foto
                raw_pix = load_pixmap_safe(c.photo_path, default_type="avatar", size=QSize(36, 36))
                rounded = create_rounded_pixmap(raw_pix, size=36, radius=18)
                it_photo = QTableWidgetItem()
                it_photo.setIcon(QIcon(rounded))
                it_photo.setData(Qt.UserRole, c.photo_path)
                it_photo.setData(Qt.UserRole + 1, c.name)
                self.tbl_dash_birthdays.setItem(r, 0, it_photo)

                # Dia
                if is_today:
                    it_day = QTableWidgetItem(f"🎉 HOJE ({b_day:02d})")
                    it_day.setForeground(QColor("#10b981"))
                    f = QFont()
                    f.setBold(True)
                    it_day.setFont(f)
                else:
                    it_day = QTableWidgetItem(f"Dia {b_day:02d}")
                self.tbl_dash_birthdays.setItem(r, 1, it_day)

                # Nome
                it_name = QTableWidgetItem(c.name)
                if is_today:
                    it_name.setForeground(QColor("#38bdf8"))
                    f = QFont()
                    f.setBold(True)
                    it_name.setFont(f)
                self.tbl_dash_birthdays.setItem(r, 2, it_name)

                # Idade
                self.tbl_dash_birthdays.setItem(r, 3, QTableWidgetItem(f"{age_turning} anos"))

                # Telefone
                phone_num = c.whatsapp or c.phone or "—"
                self.tbl_dash_birthdays.setItem(r, 4, QTableWidgetItem(phone_num))

                # WhatsApp Buttons
                wa_box = QWidget()
                wa_l = QHBoxLayout(wa_box)
                wa_l.setContentsMargins(2, 2, 2, 2)
                wa_l.setSpacing(4)

                btn_msg = QPushButton("🎂 Felicitar")
                btn_msg.setStyleSheet("background-color: #f59e0b; color: #000; font-weight: 700; padding: 3px 6px; border-radius: 4px; font-size: 11px;")
                btn_msg.clicked.connect(lambda checked, num=phone_num, nm=c.name: open_whatsapp_birthday_message(self, num, nm))
                wa_l.addWidget(btn_msg)

                btn_wa = QPushButton("💬 Chat")
                btn_wa.setStyleSheet("background-color: #10b981; color: white; font-weight: 600; padding: 3px 6px; border-radius: 4px; font-size: 11px;")
                btn_wa.clicked.connect(lambda checked, num=phone_num, nm=c.name: open_whatsapp_chat(self, num, nm))
                wa_l.addWidget(btn_wa)

                self.tbl_dash_birthdays.setCellWidget(r, 5, wa_box)

                # Open Client Profile
                btn_open = QPushButton("👤 Ficha")
                btn_open.setStyleSheet("padding: 3px 6px; font-size: 11px;")
                btn_open.clicked.connect(lambda checked, cid=c.id: self._open_client_profile(cid))
                self.tbl_dash_birthdays.setCellWidget(r, 6, btn_open)

    def _on_bday_cell_double_clicked(self, row, col):
        if col == 0:
            it = self.tbl_dash_birthdays.item(row, 0)
            if it:
                p_path = it.data(Qt.UserRole)
                c_name = it.data(Qt.UserRole + 1)
                dlg = ImageViewerDialog(f"Fotografia — {c_name}", p_path, self)
                dlg.exec()

    def _open_client_profile(self, client_id: int):
        dlg = ClientDialog(client_id=client_id, parent=self)
        if dlg.exec():
            self.refresh_data()

    def _render_chart(self, rev: float, exp: float, profit: float):
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(COLORS["bg_card"])

        categories = ['Receitas', 'Despesas', 'Lucro Líq.']
        values = [rev, exp, max(0.0, profit)]
        bar_colors = [COLORS["primary"], COLORS["danger"], COLORS["accent_cyan"]]

        bars = ax.bar(categories, values, color=bar_colors, width=0.45)

        ax.tick_params(colors=COLORS["text_secondary"], labelsize=10)
        for spine in ax.spines.values():
            spine.set_color(COLORS["border"])

        ax.grid(axis='y', linestyle='--', alpha=0.2, color='#ffffff')
        ax.set_title("Balanço Mensal (R$)", color=COLORS["text_primary"], fontsize=11, fontweight='bold', pad=10)

        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"R$ {h:,.0f}",
                        xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 4), textcoords="offset points",
                        ha='center', va='bottom',
                        color=COLORS["text_primary"], fontsize=9, fontweight='bold')

        self.figure.tight_layout()
        self.canvas.draw()
