from datetime import datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QFrame,
    QMessageBox, QAbstractItemView
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor

from src.database.connection import get_db
from src.database.models import MobileDevice
from src.sync.local_api_server import (
    get_local_ip, is_server_running, restart_local_sync_server
)
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.dialogs.device_pairing_dialog import DevicePairingDialog
from src.ui.components.kpi_card import KPICard
from src.ui.theme import COLORS


class MobileDevicesView(QWidget):
    """
    Management & Real-time Monitoring View for Connected Android Devices (APKs em Uso).
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        try:
            self.load_devices()
        except Exception as e:
            import logging
            logging.error(f"Erro na inicialização de MobileDevicesView: {e}")

        # Real-time refresh timer every 3 seconds while view is active
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.load_devices)
        self.refresh_timer.start(3000)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(14)

        # 1. Header with Server Status & Restart
        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("DISPOSITIVOS MOBILE (APKS EM USO NA REDE WI-FI)")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Vínculo seguro, monitoramento em tempo real e controle de acesso dos celulares dos funcionários")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        # Server Status Card in Header
        self.lbl_server_status = QLabel("🟢 SERVIDOR ATIVO")
        self.lbl_server_status.setStyleSheet(f"""
            background-color: rgba(46, 213, 115, 0.15);
            border: 1px solid rgba(46, 213, 115, 0.4);
            color: {COLORS['success']};
            font-weight: 800;
            padding: 6px 12px;
            border-radius: 8px;
            font-size: 12px;
        """)
        header.addWidget(self.lbl_server_status)

        btn_restart = QPushButton("🔄 Reiniciar Servidor")
        btn_restart.setToolTip("Reiniciar servidor HTTP local se a rede Wi-Fi mudar")
        btn_restart.clicked.connect(self._restart_server)
        header.addWidget(btn_restart)

        main_layout.addLayout(header)

        # 2. KPI Cards: Total, Online Agora, Bloqueados
        kpi_layout = QHBoxLayout()
        kpi_layout.setSpacing(12)

        self.kpi_total = KPICard("📱 Total de Celulares", "0", "Dispositivos registrados", COLORS['primary_hover'])
        self.kpi_online = KPICard("🟢 Online Agora", "0", "Sinal há menos de 45s", COLORS['success'])
        self.kpi_blocked = KPICard("⛔ Bloqueados / Revogados", "0", "Acesso restrito", COLORS['danger'])

        kpi_layout.addWidget(self.kpi_total)
        kpi_layout.addWidget(self.kpi_online)
        kpi_layout.addWidget(self.kpi_blocked)
        main_layout.addLayout(kpi_layout)

        # 3. Actions Toolbar
        actions_bar = QHBoxLayout()
        actions_bar.setSpacing(10)

        # Primary Action: Autorizar Dispositivo in first position
        btn_approve = QPushButton("✅ Autorizar Dispositivo")
        btn_approve.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLORS['success']};
                color: #ffffff;
                font-weight: 700;
                padding: 8px 16px;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: #059669;
            }}
        """)
        btn_approve.setToolTip("Autoriza imediatamente o celular selecionado para acessar a rede e fazer login")
        btn_approve.clicked.connect(self._approve_selected)
        actions_bar.addWidget(btn_approve)

        btn_pair = QPushButton("➕ Vincular Novo Celular (QR Code / PIN)")
        btn_pair.setObjectName("primary")
        btn_pair.clicked.connect(self._open_pairing_dialog)
        actions_bar.addWidget(btn_pair)

        btn_block = QPushButton("⏸️ Bloquear Temporariamente")
        btn_block.clicked.connect(self._block_selected)
        actions_bar.addWidget(btn_block)

        btn_unpair = QPushButton("🚫 Desvincular / Revogar Acesso")
        btn_unpair.setObjectName("danger")
        btn_unpair.clicked.connect(self._unpair_selected)
        actions_bar.addWidget(btn_unpair)

        btn_firewall = QPushButton("🔓 Liberar Porta 8090 no Firewall")
        btn_firewall.setToolTip("Adiciona regra no Windows Defender Firewall para permitir conexões do aplicativo Android")
        btn_firewall.clicked.connect(self._release_firewall)
        actions_bar.addWidget(btn_firewall)

        btn_diag = QPushButton("🩺 Diagnóstico Wi-Fi")
        btn_diag.setToolTip("Verifica IP local, status da porta 8090 e regras de Firewall")
        btn_diag.clicked.connect(self._run_diagnostics)
        actions_bar.addWidget(btn_diag)

        actions_bar.addStretch()

        btn_refresh = QPushButton("🔄 Atualizar Lista")
        btn_refresh.clicked.connect(self.load_devices)
        actions_bar.addWidget(btn_refresh)

        main_layout.addLayout(actions_bar)

        # 4. Devices Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Status", "Nome do Aparelho", "Funcionário Ativo", "Endereço IP", "Versão APK", "Situação", "Última Atividade"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)

        main_layout.addWidget(self.table)

    def load_devices(self):
        """Query database and render paired devices with live status."""
        try:
            from src.sync.local_api_server import get_server_info, SERVER_STATE
            info = get_server_info()
            if info.get("is_active") or SERVER_STATE.get("running"):
                url = info.get("server_url") or SERVER_STATE.get("url")
                self.lbl_server_status.setText(f"🟢 SERVIDOR ATIVO ({url})")
                self.lbl_server_status.setStyleSheet(f"""
                    background-color: rgba(46, 213, 115, 0.15);
                    border: 1px solid rgba(46, 213, 115, 0.4);
                    color: {COLORS['success']};
                    font-weight: 800;
                    padding: 6px 12px;
                    border-radius: 8px;
                    font-size: 12px;
                """)
            else:
                err = SERVER_STATE.get("error") or info.get("error")
                status_txt = f"🔴 SERVIDOR PARADO ({err})" if err else "🔴 SERVIDOR PARADO"
                self.lbl_server_status.setText(status_txt)
                self.lbl_server_status.setStyleSheet(f"""
                    background-color: rgba(255, 71, 87, 0.15);
                    border: 1px solid rgba(255, 71, 87, 0.4);
                    color: {COLORS['danger']};
                    font-weight: 800;
                    padding: 6px 12px;
                    border-radius: 8px;
                    font-size: 12px;
                """)

            total = 0
            online_count = 0
            blocked_count = 0

            with get_db() as db:
                devices = db.query(MobileDevice).order_by(MobileDevice.last_seen_at.desc()).all()
                total = len(devices) if devices else 0
                now = datetime.now()

                self.table.setRowCount(total)
                if devices:
                    for row, d in enumerate(devices):
                        is_online = bool(d.last_seen_at and (now - d.last_seen_at).total_seconds() < 45)
                        if is_online:
                            online_count += 1
                        if d.status in ("BLOQUEADO", "REVOGADO"):
                            blocked_count += 1

                        is_pending = (d.status == "PENDENTE")
                        if is_pending:
                            status_text = "⏳ Pendente"
                        elif is_online:
                            status_text = "🟢 Online"
                        else:
                            status_text = "⚪ Offline"

                        # 0. Status Indicator
                        item_status = QTableWidgetItem(status_text)
                        if is_pending:
                            item_status.setForeground(QColor(COLORS['warning']))
                        elif is_online:
                            item_status.setForeground(QColor(COLORS['success']))
                        else:
                            item_status.setForeground(QColor(COLORS['text_muted']))
                        item_status.setData(Qt.UserRole, d.id)

                        # 1. Device Name
                        item_name = QTableWidgetItem(d.device_name)
                        item_name.setToolTip(f"UUID: {d.device_uuid}")

                        # 2. Logged Employee
                        user_name = d.last_user.full_name if d.last_user else (d.last_user.username if d.last_user else "Nenhum")
                        item_user = QTableWidgetItem(f"👤 {user_name}")

                        # 3. IP Address
                        item_ip = QTableWidgetItem(d.ip_address or "—")

                        # 4. APK Version
                        item_ver = QTableWidgetItem(f"v{d.app_version or '1.0.0'}")

                        # 5. Situation
                        if d.status == "AUTORIZADO":
                            item_sit = QTableWidgetItem("AUTORIZADO")
                            item_sit.setForeground(QColor(COLORS['success']))
                        elif is_pending:
                            item_sit = QTableWidgetItem("⏳ PENDENTE (Aguardando Aprovação)")
                            item_sit.setForeground(QColor(COLORS['warning']))
                        elif d.status == "BLOQUEADO":
                            item_sit = QTableWidgetItem("BLOQUEADO")
                            item_sit.setForeground(QColor(COLORS['warning']))
                        elif d.status == "REVOGADO":
                            item_sit = QTableWidgetItem("REVOGADO")
                            item_sit.setForeground(QColor(COLORS['danger']))
                        else:
                            item_sit = QTableWidgetItem(d.status)
                            item_sit.setForeground(QColor(COLORS['accent_gold']))

                        # 6. Last Activity
                        last_act = d.last_seen_at.strftime("%d/%m/%Y %H:%M:%S") if d.last_seen_at else "—"
                        item_act = QTableWidgetItem(last_act)

                        # Highlight pending devices in yellow/orange
                        if is_pending:
                            pending_bg = QColor(245, 158, 11, 45)
                            for it in (item_status, item_name, item_user, item_ip, item_ver, item_sit, item_act):
                                it.setBackground(pending_bg)

                        self.table.setItem(row, 0, item_status)
                        self.table.setItem(row, 1, item_name)
                        self.table.setItem(row, 2, item_user)
                        self.table.setItem(row, 3, item_ip)
                        self.table.setItem(row, 4, item_ver)
                        self.table.setItem(row, 5, item_sit)
                        self.table.setItem(row, 6, item_act)

            # Safe KPI updates supporting both set_value and update_value
            if hasattr(self.kpi_total, "update_value"):
                self.kpi_total.update_value(str(total))
            else:
                self.kpi_total.set_value(str(total))

            if hasattr(self.kpi_online, "update_value"):
                self.kpi_online.update_value(str(online_count))
            else:
                self.kpi_online.set_value(str(online_count))

            if hasattr(self.kpi_blocked, "update_value"):
                self.kpi_blocked.update_value(str(blocked_count))
            else:
                self.kpi_blocked.set_value(str(blocked_count))
        except Exception as e:
            import logging
            logging.error(f"Erro ao atualizar lista de dispositivos mobile: {e}")

    def _open_pairing_dialog(self):
        dlg = DevicePairingDialog(self)
        dlg.exec()
        self.load_devices()

    def _get_selected_device_id(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Aviso", "Selecione um dispositivo na tabela primeiro.")
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def _approve_selected(self):
        dev_id = self._get_selected_device_id()
        if not dev_id:
            return
        with get_db() as db:
            dev = db.query(MobileDevice).filter_by(id=dev_id).first()
            if dev:
                dev.status = "AUTORIZADO"
                db.commit()
                session = current_session()
                log_audit("DEVICE_PAIRED", f"Dispositivo '{dev.device_name}' autorizado pelo administrador {session.username}.", session.user_id, session.username)
                QMessageBox.information(self, "Sucesso", f"Dispositivo '{dev.device_name}' autorizado com sucesso!")
                self.load_devices()

    def _block_selected(self):
        dev_id = self._get_selected_device_id()
        if not dev_id:
            return
        with get_db() as db:
            dev = db.query(MobileDevice).filter_by(id=dev_id).first()
            if dev:
                dev.status = "BLOQUEADO"
                db.commit()
                session = current_session()
                log_audit("DEVICE_BLOCKED", f"Dispositivo '{dev.device_name}' bloqueado temporariamente pelo administrador {session.username}.", session.user_id, session.username)
                QMessageBox.information(self, "Bloqueado", f"Dispositivo '{dev.device_name}' foi bloqueado.")
                self.load_devices()

    def _unpair_selected(self):
        dev_id = self._get_selected_device_id()
        if not dev_id:
            return
        reply = QMessageBox.warning(
            self,
            "Desvincular Dispositivo",
            "Deseja realmente desvincular e revogar o acesso deste aparelho?\n"
            "O funcionário será desconectado e o aparelho precisará ser pareado novamente com um novo PIN.",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            with get_db() as db:
                dev = db.query(MobileDevice).filter_by(id=dev_id).first()
                if dev:
                    dev.status = "REVOGADO"
                    db.commit()
                    session = current_session()
                    log_audit("DEVICE_UNPAIRED", f"Dispositivo '{dev.device_name}' desvinculado e revogado por {session.username}.", session.user_id, session.username)
                    QMessageBox.information(self, "Revogado", f"Dispositivo '{dev.device_name}' desvinculado.")
                    self.load_devices()

    def _restart_server(self):
        from src.sync.local_api_server import restart_local_sync_server, get_server_info
        info = get_server_info()
        port = info.get("port", 8090)
        ok = restart_local_sync_server(host="0.0.0.0", port=port)
        if ok:
            new_info = get_server_info()
            QMessageBox.information(
                self,
                "Servidor Reiniciado",
                f"Servidor de rede local reiniciado com sucesso em:\n{new_info['server_url']}"
            )
            self.load_devices()
        else:
            QMessageBox.critical(self, "Erro", "Não foi possível reiniciar o servidor local.")

    def _release_firewall(self):
        from src.sync.local_api_server import release_windows_firewall_port, get_server_port
        port = get_server_port() or 8090
        ok, msg = release_windows_firewall_port(port)
        if ok:
            QMessageBox.information(self, "Firewall do Windows", msg)
        else:
            QMessageBox.warning(self, "Firewall do Windows", msg)

    def _run_diagnostics(self):
        from src.sync.local_api_server import diagnose_local_network, get_server_port
        port = get_server_port() or 8090
        diag = diagnose_local_network(port)
        status_srv = "🟢 Em Execução" if diag["server_running"] else "🔴 Parado"
        status_port = "🟢 Escutando (Aberta)" if diag["port_listening"] else "🔴 Fechada"
        status_fw = "🟢 Configurada" if diag["firewall_rule_configured"] else "⚠️ Não detectada (Clique em 'Liberar Porta 8090 no Firewall')"

        msg = (
            f"DIAGNÓSTICO DA CONEXÃO LOCAL PC ↔ APK:\n\n"
            f"• IP Local do PC: {diag['lan_ip']}\n"
            f"• Porta Local: {diag['port']}\n"
            f"• URL de Sincronização: {diag['url']}\n"
            f"• Servidor HTTP: {status_srv}\n"
            f"• Escuta de Rede Local: {status_port}\n"
            f"• Regra do Firewall do Windows: {status_fw}\n\n"
            f"Dica: Certifique-se de que o celular Android esteja conectado ao mesmo Wi-Fi deste computador."
        )
        QMessageBox.information(self, "Diagnóstico de Conexão Wi-Fi", msg)

    def stop_timer(self):
        if hasattr(self, "refresh_timer") and self.refresh_timer:
            try:
                self.refresh_timer.stop()
            except Exception:
                pass

    def closeEvent(self, event):
        self.stop_timer()
        event.accept()

