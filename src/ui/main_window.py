from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
    QLabel, QStackedWidget, QFrame, QMessageBox, QSpacerItem, QSizePolicy
)
from PySide6.QtCore import Qt, QSize, QTimer
from src.config import APP_NAME, APP_VERSION, APP_TITLE
from src.auth.session import current_session
from src.auth.security import log_audit
from src.ui.theme import COLORS, DARK_STYLESHEET

# Import Views
from src.ui.views.dashboard_view import DashboardView
from src.ui.views.birthdays_view import BirthdaysView
from src.ui.views.clients_view import ClientsView
from src.ui.views.services_record_view import ServicesRecordView
from src.ui.views.agenda_view import AgendaView
from src.ui.views.materials_view import MaterialsView
from src.ui.views.jewelry_view import JewelryView
from src.ui.views.financial_view import FinancialView
from src.ui.views.commissions_view import CommissionsView
from src.ui.views.services_catalog_view import ServicesCatalogView
from src.ui.views.employees_view import EmployeesView
from src.ui.views.documents_view import DocumentsView
from src.ui.views.reports_view import ReportsView
from src.ui.views.settings_view import SettingsView
from src.ui.views.mobile_devices_view import MobileDevicesView
from src.ui.dialogs.change_password_dialog import ChangePasswordDialog
from src.ui.dialogs.mobile_sync_dialog import MobileSyncDialog
from src.ui.dialogs.device_pairing_dialog import DevicePairingDialog


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(1200, 760)
        self.setStyleSheet(DARK_STYLESHEET)

        self.nav_buttons = []
        self._init_ui()
        self._apply_permissions()

    def _init_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Left Navigation Sidebar
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(240)
        sb_layout = QVBoxLayout(self.sidebar)
        sb_layout.setContentsMargins(12, 16, 12, 16)
        sb_layout.setSpacing(4)

        # Brand Logo in Sidebar
        brand_box = QFrame()
        b_layout = QVBoxLayout(brand_box)
        b_layout.setContentsMargins(8, 0, 8, 12)
        b_layout.setSpacing(2)

        lbl_top = QLabel("ESTÚDIO PROFISSIONAL")
        lbl_top.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-weight: 800; font-size: 10px; letter-spacing: 1.5px;")
        lbl_app = QLabel("TATOOLOG")
        lbl_app.setStyleSheet(f"color: {COLORS['primary_hover']}; font-weight: 900; font-size: 24px; letter-spacing: 1px;")
        b_layout.addWidget(lbl_top)
        b_layout.addWidget(lbl_app)
        sb_layout.addWidget(brand_box)

        # Navigation Buttons Definition: (Label, Icon/Symbol, Required Permission, View Class)
        self.modules = [
            ("Dashboard", "📊", "dashboard_view"),
            ("Aniversariantes", "🎂", "birthdays_view"),
            ("Clientes", "👥", "clients_view"),
            ("Procedimentos", "💉", "services_view"),
            ("Agenda", "📅", "agenda_view"),
            ("Estoque Materiais", "📦", "materials_view"),
            ("Joias de Piercing", "💎", "jewelry_view"),
            ("Financeiro & Caixa", "💰", "financial_view"),
            ("Comissões", "💵", "commissions_view"),
            ("Catálogo de Serviços", "📋", "catalog_view"),
            ("Funcionários", "🧑‍🎨", "employees_view"),
            ("Termos & LGPD", "📄", "documents_view"),
            ("Relatórios", "📑", "reports_view"),
            ("Dispositivos Mobile", "📱", "settings_manage"),
            ("Configurações", "⚙️", "settings_manage"),
        ]

        # Stacked Widget for module views
        self.stack = QStackedWidget()

        # Instantiate Views
        self.views = [
            DashboardView(),
            BirthdaysView(),
            ClientsView(),
            ServicesRecordView(),
            AgendaView(),
            MaterialsView(),
            JewelryView(),
            FinancialView(),
            CommissionsView(),
            ServicesCatalogView(),
            EmployeesView(),
            DocumentsView(),
            ReportsView(),
            MobileDevicesView(),
            SettingsView(),
        ]

        for v in self.views:
            self.stack.addWidget(v)

        # Create Navigation Buttons
        for idx, (label, icon, perm) in enumerate(self.modules):
            btn = QPushButton(f"{icon}  {label}")
            btn.setObjectName("nav_button")
            btn.setCheckable(False)
            btn.setProperty("active", "false")
            btn.setProperty("perm_key", perm)
            btn.clicked.connect(lambda checked=False, i=idx: self.switch_view(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_layout.addStretch()

        # Version tag in sidebar
        lbl_version = QLabel(f"Versão {APP_VERSION} (Offline)")
        lbl_version.setAlignment(Qt.AlignCenter)
        lbl_version.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px;")
        sb_layout.addWidget(lbl_version)

        root_layout.addWidget(self.sidebar)

        # 2. Right Main Container (Top Bar + Stack)
        right_container = QWidget()
        rc_layout = QVBoxLayout(right_container)
        rc_layout.setContentsMargins(0, 0, 0, 0)
        rc_layout.setSpacing(0)

        # Top Bar
        topbar = QWidget()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(54)
        tb_layout = QHBoxLayout(topbar)
        tb_layout.setContentsMargins(20, 0, 20, 0)
        tb_layout.setSpacing(12)

        self.lbl_current_module = QLabel("DASHBOARD")
        self.lbl_current_module.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {COLORS['text_primary']};")
        tb_layout.addWidget(self.lbl_current_module)

        tb_layout.addStretch()

        # User Badge
        session = current_session()
        self.lbl_user_badge = QLabel(f"👤 {session.full_name or session.username or 'Usuário'}  [{session.role_name or 'Administrador'}]")
        self.lbl_user_badge.setStyleSheet(f"""
            background-color: {COLORS['bg_input']};
            border: 1px solid {COLORS['border']};
            border-radius: 16px;
            padding: 4px 12px;
            font-weight: 600;
            color: {COLORS['text_primary']};
        """)
        tb_layout.addWidget(self.lbl_user_badge)

        # Mobile Wi-Fi Sync button
        btn_mobile = QPushButton("📱 Conexão Mobile")
        btn_mobile.setToolTip("Pareamento e sincronização com o app Android")
        btn_mobile.clicked.connect(self._open_mobile_sync)
        tb_layout.addWidget(btn_mobile)

        # Password change button
        btn_pwd = QPushButton("🔑 Alterar Senha")
        btn_pwd.clicked.connect(self._change_password)
        tb_layout.addWidget(btn_pwd)

        # Fullscreen Toggle Button
        self.btn_fullscreen = QPushButton("⛶ Tela Cheia")
        self.btn_fullscreen.clicked.connect(self._toggle_fullscreen)
        tb_layout.addWidget(self.btn_fullscreen)

        # Logout Button
        btn_logout = QPushButton("🚪 Sair")
        btn_logout.setObjectName("danger")
        btn_logout.clicked.connect(self._logout)
        tb_layout.addWidget(btn_logout)

        rc_layout.addWidget(topbar)
        rc_layout.addWidget(self.stack)

        root_layout.addWidget(right_container)

        # 3. Permanent Status Bar with Local Mobile Server Indicator
        sb = self.statusBar()
        sb.setStyleSheet(f"""
            QStatusBar {{
                background-color: {COLORS['bg_card']};
                border-top: 1px solid {COLORS['border']};
                color: {COLORS['text_muted']};
                font-size: 11px;
                padding: 2px 14px;
            }}
        """)

        self.lbl_server_status_bar = QLabel("🟢 Servidor Mobile Ativo: Inicializando...")
        self.lbl_server_status_bar.setCursor(Qt.PointingHandCursor)
        self.lbl_server_status_bar.setToolTip("Clique para gerenciar os Dispositivos Mobile conectados")
        self.lbl_server_status_bar.mousePressEvent = lambda e: self.switch_view_by_label("Dispositivos Mobile")
        sb.addPermanentWidget(self.lbl_server_status_bar)

        self._update_network_status_bar()

        # Timer to auto-update network IP & status periodically if Wi-Fi changes
        self.network_timer = QTimer(self)
        self.network_timer.timeout.connect(self._update_network_status_bar)
        self.network_timer.start(10000)

        # Select first view
        self.switch_view(0)

    def switch_view_by_label(self, label: str):
        for idx, (mod_label, _, _) in enumerate(self.modules):
            if mod_label.lower() == label.lower():
                self.switch_view(idx)
                break

    def _update_network_status_bar(self):
        try:
            from src.sync.local_api_server import get_server_info, SERVER_STATE
            info = get_server_info()
            if info.get("is_active") or SERVER_STATE.get("running"):
                url = info.get("server_url") or SERVER_STATE.get("url")
                self.lbl_server_status_bar.setText(f"🟢 Servidor Mobile Ativo: {url}")
                self.lbl_server_status_bar.setStyleSheet(f"""
                    color: {COLORS['success']};
                    font-weight: 700;
                    padding: 2px 8px;
                    border-radius: 4px;
                    background-color: rgba(46, 213, 115, 0.12);
                """)
            else:
                err = SERVER_STATE.get("error") or info.get("error")
                err_suffix = f" ({err})" if err else ""
                self.lbl_server_status_bar.setText(f"🔴 Servidor Mobile Inativo{err_suffix}")
                self.lbl_server_status_bar.setStyleSheet(f"""
                    color: {COLORS['danger']};
                    font-weight: 700;
                    padding: 2px 8px;
                """)
        except Exception:
            pass

    def switch_view(self, index: int):
        self.stack.setCurrentIndex(index)
        mod_label = self.modules[index][0]
        self.lbl_current_module.setText(mod_label.upper())

        for idx, btn in enumerate(self.nav_buttons):
            is_active = (idx == index)
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Auto refresh data if view has refresh method
        current_widget = self.views[index]
        if hasattr(current_widget, "refresh_data"):
            current_widget.refresh_data()
        elif hasattr(current_widget, "load_birthdays"):
            current_widget.load_birthdays()
        elif hasattr(current_widget, "load_records"):
            current_widget.load_records()
        elif hasattr(current_widget, "load_clients"):
            current_widget.load_clients()
        elif hasattr(current_widget, "load_appointments"):
            current_widget.load_appointments()
        elif hasattr(current_widget, "load_materials"):
            current_widget.load_materials()
        elif hasattr(current_widget, "load_jewelries"):
            current_widget.load_jewelries()
        elif hasattr(current_widget, "load_transactions"):
            current_widget.load_transactions()
        elif hasattr(current_widget, "load_commissions"):
            current_widget.load_commissions()
        elif hasattr(current_widget, "load_devices"):
            current_widget.load_devices()

    def _apply_permissions(self):
        session = current_session()
        for btn in self.nav_buttons:
            perm_key = btn.property("perm_key")
            if perm_key and not session.has_permission(perm_key):
                btn.setVisible(False)
            else:
                btn.setVisible(True)

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.btn_fullscreen.setText("⛶ Tela Cheia")
        else:
            self.showFullScreen()
            self.btn_fullscreen.setText("🗗 Restaurar Janela")

    def _change_password(self):
        dlg = ChangePasswordDialog(self)
        dlg.exec()

    def _open_mobile_sync(self):
        dlg = MobileSyncDialog(self)
        dlg.exec()

    def _logout(self):
        self.close()

    def closeEvent(self, event):
        """
        Handle MainWindow close event (clicking X or logout button):
        - Shows explicit confirmation dialog
        - Stops all background timers and servers
        - Closes secondary windows
        - Ensures clean exit with zero orphan processes
        """
        reply = QMessageBox.question(
            self,
            "Confirmar Saída",
            "Deseja realmente sair do Studio Manager?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            session = current_session()
            if session.is_authenticated():
                try:
                    log_audit("LOGOUT", f"Usuário {session.username} encerrou a sessão no Studio Manager.", session.user_id, session.username)
                except Exception:
                    pass
                session.clear()

            # 1. Stop all active timers in sub-views
            for v in getattr(self, "views", []):
                if hasattr(v, "refresh_timer") and v.refresh_timer:
                    try:
                        v.refresh_timer.stop()
                    except Exception:
                        pass
                if hasattr(v, "timer") and v.timer:
                    try:
                        v.timer.stop()
                    except Exception:
                        pass

            if hasattr(self, "network_timer") and self.network_timer:
                try:
                    self.network_timer.stop()
                except Exception:
                    pass

            # 2. Stop local sync server if running
            try:
                from src.sync.local_api_server import stop_local_sync_server
                stop_local_sync_server()
            except Exception:
                pass

            event.accept()
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app:
                app.quit()
        else:
            event.ignore()

