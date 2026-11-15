"""
Studio Manager Mobile — Aplicativo Nativo Android em Python (Flet)
Vínculo por QR Code/PIN, Autenticação com Token Duplo, Agenda em Tempo Real,
Consulta de Clientes com Alertas LGPD (Alergias), Registro de Procedimentos e Câmera.
"""

import os
import sys
import json
import time
import uuid
import base64
import socket
import urllib.request
import urllib.error
import threading
from datetime import datetime, date
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

import flet as ft
import httpx

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except Exception:
    cv2 = None
    np = None
    HAS_CV2 = False

try:
    from PIL import Image
    HAS_PIL = True
except Exception:
    HAS_PIL = False


def normalize_server_url(raw: str, default_port: int = 8090) -> str:
    """
    Normalizes server address input:
    - '192.168.0.100' -> 'http://192.168.0.100:8090'
    - '192.168.0.100:8090' -> 'http://192.168.0.100:8090'
    - 'http://192.168.0.100' -> 'http://192.168.0.100:8090'
    - 'http://192.168.0.100:8090/' -> 'http://192.168.0.100:8090'
    """
    if not raw or not isinstance(raw, str):
        return ""
    s = raw.strip()
    if s.startswith("http://"):
        rest = s[7:].strip("/")
        scheme = "http://"
    elif s.startswith("https://"):
        rest = s[8:].strip("/")
        scheme = "https://"
    else:
        rest = s.strip("/")
        scheme = "http://"

    if ":" not in rest:
        rest = f"{rest}:{default_port}"
    return f"{scheme}{rest}"


def discover_studio_pc(port: int = 8090, timeout_sec: float = 0.5) -> Optional[str]:
    """
    Scans in parallel the current local subnet (e.g. 192.168.0.1 to 192.168.0.254 on port 8090)
    calling GET /api/ping with short timeout (500ms).
    Returns the found server URL (e.g. 'http://192.168.0.100:8090') or None.
    """
    candidates = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.3)
            s.connect(("8.8.8.8", 80))
            my_ip = s.getsockname()[0]
            prefix = ".".join(my_ip.split(".")[:3]) + "."
            candidates.append(prefix)
    except Exception:
        pass

    for p in ["192.168.0.", "192.168.1.", "10.0.0."]:
        if p not in candidates:
            candidates.append(p)

    found_url = [None]
    stop_event = threading.Event()

    def check_host(ip_str: str):
        if stop_event.is_set():
            return
        target = f"http://{ip_str}:{port}/api/ping"
        try:
            req = urllib.request.Request(target, method="GET")
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("status") == "online" or data.get("app") == "StudioManager":
                        found_url[0] = f"http://{ip_str}:{port}"
                        stop_event.set()
        except Exception:
            pass

    # Priority IPs (common DHCP router / server assignments)
    priority_hosts = []
    remaining_hosts = []
    for prefix in candidates:
        for last in [100, 101, 102, 103, 104, 105, 110, 120, 2, 3, 10, 15, 20]:
            priority_hosts.append(f"{prefix}{last}")
        for last in range(1, 255):
            h = f"{prefix}{last}"
            if h not in priority_hosts:
                remaining_hosts.append(h)

    # Scan priority in parallel
    threads = []
    for h in priority_hosts:
        t = threading.Thread(target=check_host, args=(h,), daemon=True)
        threads.append(t)
        t.start()
    for t in threads:
        t.join(timeout=0.6)
        if found_url[0]:
            return found_url[0]

    # If not found in priority, scan remaining hosts in batches of 40
    batch_size = 40
    for i in range(0, len(remaining_hosts), batch_size):
        if stop_event.is_set():
            break
        batch = remaining_hosts[i:i + batch_size]
        threads = []
        for h in batch:
            t = threading.Thread(target=check_host, args=(h,), daemon=True)
            threads.append(t)
            t.start()
        for t in threads:
            t.join(timeout=0.6)
            if found_url[0]:
                return found_url[0]

    return found_url[0]


def validate_and_parse_qr_payload(qr_text: str, allow_connect_only: bool = False) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """
    Validates and decodes the JSON or URL payload scanned from Studio Manager QR Code.
    Supports both:
    - PIN Pairing QR: {"server_url": "http://192.168.X.X:8090", "pairing_pin": "123456"}
    - Standard modal QR / URL: {"server_url": "http://192.168.X.X:8090"} or "http://192.168.0.100:8090"
    """
    if not qr_text or not isinstance(qr_text, str):
        return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."

    raw = qr_text.strip()

    # Check if raw string is direct URL or IP
    if raw.startswith("http://") or raw.startswith("https://") or (raw.count(".") == 3 and not "{" in raw):
        if not allow_connect_only:
            return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."
        norm = normalize_server_url(raw)
        return True, {"server_url": norm, "pairing_pin": ""}, ""

    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."
    except Exception:
        return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."

    server_url = str(data.get("server_url", "")).strip()
    pairing_pin = str(data.get("pairing_pin", "")).strip()

    if not server_url:
        return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."

    server_url = normalize_server_url(server_url)

    if not allow_connect_only and not pairing_pin:
        return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."

    if pairing_pin:
        if len(pairing_pin) != 6 or not pairing_pin.isdigit():
            return False, None, "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."

    data["server_url"] = server_url
    data["pairing_pin"] = pairing_pin
    return True, data, ""


def decode_qr_from_image_bytes(img_bytes: bytes) -> Optional[str]:
    """Decodes QR code data from raw bytes using OpenCV or PIL."""
    if HAS_CV2 and np is not None:
        try:
            nparr = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is not None:
                detector = cv2.QRCodeDetector()
                data, _, _ = detector.detectAndDecode(img)
                if data:
                    return data
        except Exception as e:
            print(f"Error decoding QR image with cv2: {e}")
    return None


def decode_qr_from_file(file_path: str) -> Optional[str]:
    """Decodes QR code data from a local image file."""
    try:
        with open(file_path, "rb") as f:
            return decode_qr_from_image_bytes(f.read())
    except Exception as e:
        print(f"Error reading image file for QR: {e}")
        return None

def format_connection_error(err_str: str, server_url: str) -> str:
    err_low = (err_str or "").lower()
    if "timeout" in err_low or "timed out" in err_low:
        return f"Tempo esgotado ao conectar a {server_url}. Verifique se o Firewall do Windows no PC está bloqueando a porta 8090 ou se o Studio Manager está aberto."
    elif "refused" in err_low:
        return f"Conexão recusada por {server_url}. Verifique se o Studio Manager está em execução no PC."
    elif "network unreachable" in err_low or "no route" in err_low or "errno 101" in err_low:
        return "Rede inacessível. Certifique-se de que o celular está conectado na mesma rede Wi-Fi do PC."
    else:
        return f"Não foi possível alcançar o PC ({server_url}). Verifique se ambos estão no mesmo Wi-Fi e se o Firewall do PC permite a porta 8090."

# Configuration constants
APP_TITLE = "Studio Manager Mobile"
APP_VERSION = "1.0.0"
CONFIG_FILE = Path.home() / ".studiomanager_mobile.json"
DEFAULT_PORT = "8090"

# Color Palette (Dark Luxury Studio)
BG_DARK = "#0f111a"
BG_CARD = "#161924"
BG_INPUT = "#1e2230"
PRIMARY = "#8b5cf6"
PRIMARY_HOVER = "#7c3aed"
ACCENT_GOLD = "#f59e0b"
ACCENT_CYAN = "#06b6d4"
DANGER = "#ef4444"
SUCCESS = "#10b981"
TEXT_PRIMARY = "#f8fafc"
TEXT_MUTED = "#94a3b8"


class MobileAppState:
    """Persistent State & Local Storage for Device Pairing & Session."""
    def __init__(self):
        self.server_url: str = ""
        self.device_uuid: str = ""
        self.device_name: str = ""
        self.device_token: str = ""
        self.session_token: str = ""
        self.current_user: Dict[str, Any] = {}
        self.is_online: bool = False
        self.heartbeat_running: bool = False
        self._load()

    def _load(self):
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                self.server_url = data.get("sm_server_url") or data.get("server_url", "")
                self.device_uuid = data.get("sm_device_uuid") or data.get("device_uuid", "")
                self.device_name = data.get("device_name", "")
                self.device_token = data.get("sm_device_token") or data.get("device_token", "")
                self.session_token = data.get("session_token", "")
                self.current_user = data.get("current_user", {})
            except Exception:
                pass
        if not self.device_uuid:
            self.device_uuid = str(uuid.uuid4())
            self.save()

    def save(self):
        try:
            data = {
                "sm_server_url": self.server_url,
                "sm_device_uuid": self.device_uuid,
                "sm_device_token": self.device_token,
                "server_url": self.server_url,
                "device_uuid": self.device_uuid,
                "device_name": self.device_name,
                "device_token": self.device_token,
                "session_token": self.session_token,
                "current_user": self.current_user
            }
            CONFIG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"Error saving config: {e}")

    def is_paired(self) -> bool:
        return bool(self.server_url and self.device_token)

    def is_authenticated(self) -> bool:
        return bool(self.session_token and self.current_user)

    def clear_session(self):
        self.session_token = ""
        self.current_user = {}
        self.save()

    def clear_pairing(self):
        self.server_url = ""
        self.device_token = ""
        self.session_token = ""
        self.current_user = {}
        self.save()

    def get_headers(self) -> Dict[str, str]:
        headers = {}
        if self.device_token:
            headers["X-Device-Token"] = self.device_token
        if self.session_token:
            headers["Authorization"] = f"Bearer {self.session_token}"
        return headers


state = MobileAppState()


# ---------------------------------------------------------------------------
# API Client Helper
# ---------------------------------------------------------------------------
class ApiClient:
    @staticmethod
    def get(path: str, params: Optional[Dict] = None, timeout: float = 10.0) -> Tuple[int, Any]:
        url = f"{state.server_url}{path}"
        try:
            with httpx.Client(timeout=timeout) as client:
                res = client.get(url, headers=state.get_headers(), params=params)
                return res.status_code, res.json() if res.headers.get("content-type", "").startswith("application/json") else res.text
        except Exception as e:
            return 500, str(e)

    @staticmethod
    def post(path: str, json_data: Optional[Dict] = None, timeout: float = 10.0) -> Tuple[int, Any]:
        url = f"{state.server_url}{path}"
        try:
            with httpx.Client(timeout=timeout) as client:
                res = client.post(url, headers=state.get_headers(), json=json_data)
                return res.status_code, res.json() if res.headers.get("content-type", "").startswith("application/json") else res.text
        except Exception as e:
            return 500, str(e)

    @staticmethod
    def upload_photo(service_id: int, file_path: str, description: str = "") -> Tuple[int, Any]:
        url = f"{state.server_url}/api/upload/photo"
        try:
            with httpx.Client(timeout=30.0) as client:
                with open(file_path, "rb") as f:
                    files = {"file": (os.path.basename(file_path), f, "image/jpeg")}
                    data = {"service_id": str(service_id), "description": description}
                    res = client.post(url, headers=state.get_headers(), data=data, files=files)
                    return res.status_code, res.json() if res.headers.get("content-type", "").startswith("application/json") else res.text
        except Exception as e:
            return 500, str(e)


from typing import Tuple


# ---------------------------------------------------------------------------
# Main Flet Application
# ---------------------------------------------------------------------------
def main(page: ft.Page):
    page.title = APP_TITLE
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG_DARK
    page.padding = 16
    page.window_width = 420
    page.window_height = 800

    # Notification SnackBar helper
    def notify(msg: str, is_error: bool = False):
        page.snack_bar = ft.SnackBar(
            content=ft.Text(msg, color="#ffffff"),
            bgcolor=DANGER if is_error else SUCCESS,
            duration=3500
        )
        page.snack_bar.open = True
        page.update()

    # Heartbeat Worker Thread (Runs every 15s)
    def heartbeat_loop():
        while state.heartbeat_running:
            if state.is_paired():
                try:
                    payload = {"device_uuid": state.device_uuid, "app_version": APP_VERSION}
                    status_code, res = ApiClient.post("/api/devices/heartbeat", json_data=payload)
                    if status_code == 200:
                        state.is_online = True
                    elif status_code in (401, 403):
                        # Remote block or unpair triggered from PC
                        state.is_online = False
                        state.clear_pairing()
                        rev_msg = "Este aparelho foi desvinculado pelo administrador no PC."
                        page.run_thread(lambda: notify(rev_msg, is_error=True))
                        page.run_thread(lambda: show_pairing_screen(revocation_msg=rev_msg))
                        break
                    else:
                        state.is_online = False
                except Exception:
                    state.is_online = False
            time.sleep(15)

    def start_heartbeat():
        if not state.heartbeat_running:
            state.heartbeat_running = True
            t = threading.Thread(target=heartbeat_loop, daemon=True, name="MobileHeartbeat")
            t.start()

    # -----------------------------------------------------------------------
    # SCREEN 1: Device Pairing Screen with QR Code Scanner & Manual Fallback
    # -----------------------------------------------------------------------
    def show_pairing_screen(revocation_msg: Optional[str] = None):
        page.views.clear()
        is_scanning = [False]

        # File picker for selecting QR code images
        def on_qr_file_picked(e: ft.FilePickerResultEvent):
            if e.files and len(e.files) > 0:
                file_path = e.files[0].path
                if file_path and os.path.exists(file_path):
                    lbl_scan_status.value = "Processando e decodificando imagem do QR Code..."
                    page.update()
                    qr_text = decode_qr_from_file(file_path)
                    if qr_text:
                        process_detected_qr(qr_text)
                    else:
                        lbl_scan_status.value = "Nenhum código QR reconhecido na foto selecionada."
                        notify("Não foi possível ler um QR Code na foto selecionada.", is_error=True)
                        page.update()

        qr_file_picker = ft.FilePicker(on_result=on_qr_file_picked)
        if qr_file_picker not in page.overlay:
            page.overlay.append(qr_file_picker)

        # Scanner Dialog controls
        lbl_scan_status = ft.Text(
            "Iniciando câmera...",
            size=12,
            color=TEXT_MUTED,
            text_align=ft.TextAlign.CENTER
        )
        preview_img = ft.Image(
            visible=False,
            width=250,
            height=250,
            fit=ft.ImageFit.COVER,
            border_radius=12
        )
        icon_reticle = ft.Icon(ft.Icons.CENTER_FOCUS_STRONG, size=150, color=PRIMARY)

        viewfinder_stack = ft.Stack(
            [
                icon_reticle,
                preview_img,
                ft.Container(
                    border=ft.border.all(2, PRIMARY),
                    border_radius=12,
                    width=250,
                    height=250
                )
            ],
            alignment=ft.alignment.center
        )

        viewfinder_box = ft.Container(
            content=viewfinder_stack,
            width=260,
            height=260,
            bgcolor="#0a0c14",
            border_radius=16,
            border=ft.border.all(3, PRIMARY),
            alignment=ft.alignment.center
        )

        txt_manual_qr_input = ft.TextField(
            label="Código / JSON do QR Code",
            hint_text='Ex: {"server_url": "http://192.168.0.100:8090", "pairing_pin": "123456"}',
            text_size=12,
            multiline=True,
            max_lines=3,
            border_color=PRIMARY,
            filled=True,
            fill_color=BG_INPUT,
            visible=False
        )

        def handle_manual_qr_paste(e):
            code_text = txt_manual_qr_input.value.strip()
            if code_text:
                process_detected_qr(code_text)

        btn_confirm_paste = ft.ElevatedButton(
            "Validar Código Colado",
            icon=ft.Icons.CHECK,
            style=ft.ButtonStyle(bgcolor=PRIMARY, color="#ffffff"),
            visible=False,
            on_click=handle_manual_qr_paste
        )

        scanner_content = ft.Column(
            [
                ft.Container(
                    content=ft.Text(
                        "Aponte a câmera para o QR Code na tela 'Dispositivos Mobile' do PC",
                        text_align=ft.TextAlign.CENTER,
                        size=13,
                        weight=ft.FontWeight.W_600,
                        color=ACCENT_CYAN
                    ),
                    padding=4
                ),
                viewfinder_box,
                lbl_scan_status,
                ft.Row(
                    [
                        ft.ElevatedButton(
                            "📸 Tirar Foto / Câmera",
                            icon=ft.Icons.CAMERA_ALT,
                            style=ft.ButtonStyle(bgcolor=PRIMARY, color="#ffffff"),
                            on_click=lambda _: qr_file_picker.pick_files(
                                allow_multiple=False,
                                file_type=ft.FilePickerFileType.IMAGE
                            )
                        ),
                        ft.ElevatedButton(
                            "📁 Galeria",
                            icon=ft.Icons.PHOTO_LIBRARY,
                            style=ft.ButtonStyle(bgcolor=BG_INPUT, color=TEXT_PRIMARY),
                            on_click=lambda _: qr_file_picker.pick_files(
                                allow_multiple=False,
                                file_type=ft.FilePickerFileType.IMAGE
                            )
                        ),
                        ft.ElevatedButton(
                            "Colar",
                            icon=ft.Icons.PASTE,
                            style=ft.ButtonStyle(bgcolor=BG_INPUT, color=TEXT_PRIMARY),
                            on_click=lambda _: setattr(txt_manual_qr_input, "visible", not txt_manual_qr_input.visible) or setattr(btn_confirm_paste, "visible", txt_manual_qr_input.visible) or page.update()
                        )
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=8
                ),
                txt_manual_qr_input,
                btn_confirm_paste
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
            tight=True
        )

        def close_scanner(e=None):
            is_scanning[0] = False
            dlg_scanner.open = False
            if hasattr(page, "close"):
                try:
                    page.close(dlg_scanner)
                except Exception:
                    pass
            page.update()

        dlg_scanner = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Icon(ft.Icons.QR_CODE_SCANNER, color=PRIMARY, size=24),
                    ft.Text("Leitor de QR Code — Pareamento", size=16, weight=ft.FontWeight.BOLD)
                ],
                alignment=ft.MainAxisAlignment.CENTER
            ),
            content=ft.Container(content=scanner_content, width=320, padding=10),
            actions=[
                ft.TextButton("Fechar", on_click=close_scanner)
            ],
            actions_alignment=ft.MainAxisAlignment.CENTER
        )
        page.dialog = dlg_scanner

        def open_qr_scanner(e=None):
            is_scanning[0] = True
            lbl_scan_status.value = "Acessando câmera... Aponte para o QR Code."
            preview_img.visible = False
            dlg_scanner.open = True
            if hasattr(page, "open"):
                try:
                    page.open(dlg_scanner)
                except Exception:
                    pass
            page.update()

            def camera_worker():
                detector = cv2.QRCodeDetector() if HAS_CV2 else None
                cap = None
                if HAS_CV2:
                    try:
                        cap = cv2.VideoCapture(0)
                    except Exception:
                        cap = None

                if cap and cap.isOpened():
                    lbl_scan_status.value = "Câmera ativa! Enquadre o QR Code gerado no PC."
                    page.update()
                    while is_scanning[0]:
                        ret, frame = cap.read()
                        if not ret or frame is None:
                            time.sleep(0.1)
                            continue

                        # Detect QR in current frame
                        try:
                            data, _, _ = detector.detectAndDecode(frame)
                            if data and is_scanning[0]:
                                is_scanning[0] = False
                                cap.release()
                                page.run_thread(lambda: process_detected_qr(data))
                                return
                        except Exception:
                            pass

                        # Update preview thumbnail
                        try:
                            small = cv2.resize(frame, (250, 250))
                            _, buf = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 55])
                            b64 = base64.b64encode(buf).decode('utf-8')
                            preview_img.src_base64 = b64
                            preview_img.visible = True
                            page.update()
                        except Exception:
                            pass

                        time.sleep(0.08)
                    if cap and cap.isOpened():
                        cap.release()
                else:
                    lbl_scan_status.value = "Câmera direta indisponível. Carregue uma foto ou insira o código."
                    page.update()

            t = threading.Thread(target=camera_worker, daemon=True, name="QRCameraWorker")
            t.start()

        def process_detected_qr(raw_text: str):
            close_scanner()

            # 1. Parse & Validate Schema (accepting connection-only QR codes or paired PIN QR codes)
            valid, payload, err = validate_and_parse_qr_payload(raw_text, allow_connect_only=True)
            if not valid or not payload:
                msg = "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC."
                lbl_status.value = msg
                lbl_status.color = DANGER
                notify(msg, is_error=True)
                page.update()
                return

            server_url = normalize_server_url(payload.get("server_url", ""))
            pin = payload.get("pairing_pin", "")

            txt_ip.value = server_url
            state.server_url = server_url

            lbl_status.value = f"Verificando conexão com {server_url}..."
            lbl_status.color = ACCENT_CYAN
            prg_spinner.visible = True
            btn_scan_qr.disabled = True
            btn_discover.disabled = True
            btn_manual_pair.disabled = True
            page.update()

            def qr_worker():
                # 2. Test Connection (GET /api/ping)
                code, ping_res = ApiClient.get("/api/ping")
                if code != 200:
                    prg_spinner.visible = False
                    btn_scan_qr.disabled = False
                    btn_discover.disabled = False
                    btn_manual_pair.disabled = False
                    msg = format_connection_error(str(ping_res), server_url)
                    lbl_status.value = msg
                    lbl_status.color = DANGER
                    notify(msg, is_error=True)
                    page.update()
                    return

                # If QR Code had only URL and no pairing PIN:
                if not pin:
                    prg_spinner.visible = False
                    btn_scan_qr.disabled = False
                    btn_discover.disabled = False
                    btn_manual_pair.disabled = False
                    msg = f"PC encontrado em {server_url}! Informe o PIN de 6 dígitos gerado no PC para vincular."
                    lbl_status.value = msg
                    lbl_status.color = SUCCESS
                    txt_pin.focus()
                    page.update()
                    return

                # 3. Auto-Dispatch Pairing Request (POST /api/pair)
                txt_pin.value = pin
                lbl_status.value = "Vinculando aparelho ao Studio Manager..."
                page.update()

                dev_name = txt_name.value.strip() or state.device_name or "Android Smartphone"
                state.device_name = dev_name
                pair_payload = {
                    "device_uuid": state.device_uuid,
                    "device_name": dev_name,
                    "pairing_pin": pin,
                    "app_version": APP_VERSION
                }

                code, resp = ApiClient.post("/api/pair", json_data=pair_payload)
                prg_spinner.visible = False
                btn_scan_qr.disabled = False
                btn_discover.disabled = False
                btn_manual_pair.disabled = False

                if code == 200 and isinstance(resp, dict) and (resp.get("success") is True or "device_token" in resp):
                    state.device_token = resp.get("device_token", "")
                    state.save()
                    notify("Celular vinculado com sucesso ao PC!")
                    start_heartbeat()
                    show_login_screen()
                else:
                    err_detail = ""
                    if isinstance(resp, dict):
                        err_detail = resp.get("detail", str(resp))
                    else:
                        err_detail = str(resp)

                    if "expirado" in err_detail.lower():
                        err_msg = "Código PIN expirado. Gere um novo QR Code no PC do estúdio."
                    elif "utilizado" in err_detail.lower():
                        err_msg = "Este código PIN já foi utilizado. Gere um novo QR Code no PC."
                    else:
                        err_msg = f"Falha no vínculo: {err_detail}"

                    lbl_status.value = err_msg
                    lbl_status.color = DANGER
                    notify(err_msg, is_error=True)
                    page.update()

            threading.Thread(target=qr_worker, daemon=True, name="QRWorker").start()

        # Connection Options & Fields
        initial_ip = state.server_url or "http://192.168.0.100:8090"
        txt_ip = ft.TextField(
            label="Endereço IP do PC",
            hint_text="Ex: 192.168.0.100 ou http://192.168.0.100:8090",
            value=initial_ip,
            prefix_icon=ft.Icons.WIFI,
            border_color=PRIMARY,
            filled=True,
            fill_color=BG_INPUT
        )

        txt_pin = ft.TextField(
            label="PIN de Pareamento (Opcional se for aprovar no PC)",
            hint_text="Gerado na tela Dispositivos Mobile do PC (opcional)",
            max_length=6,
            keyboard_type=ft.KeyboardType.NUMBER,
            prefix_icon=ft.Icons.KEY,
            border_color=ACCENT_GOLD,
            filled=True,
            fill_color=BG_INPUT
        )

        txt_name = ft.TextField(
            label="Nome deste Aparelho",
            hint_text="Ex: Samsung Galaxy S23 — Lucas",
            value=state.device_name or "Android Smartphone",
            prefix_icon=ft.Icons.PHONE_ANDROID,
            border_color=PRIMARY,
            filled=True,
            fill_color=BG_INPUT
        )

        initial_status_msg = revocation_msg or ""
        lbl_status = ft.Text(
            initial_status_msg,
            color=DANGER if revocation_msg else TEXT_MUTED,
            size=13,
            weight=ft.FontWeight.W_600,
            text_align=ft.TextAlign.CENTER
        )
        prg_spinner = ft.ProgressRing(visible=False, color=PRIMARY)

        def handle_auto_discover(e):
            btn_discover.disabled = True
            btn_scan_qr.disabled = True
            btn_manual_pair.disabled = True
            prg_spinner.visible = True
            lbl_status.value = "Varrendo rede Wi-Fi local para localizar o Studio Manager..."
            lbl_status.color = ACCENT_CYAN
            page.update()

            def run_discovery():
                found_url = discover_studio_pc(port=8090, timeout_sec=0.5)
                prg_spinner.visible = False
                btn_discover.disabled = False
                btn_scan_qr.disabled = False
                btn_manual_pair.disabled = False
                if found_url:
                    txt_ip.value = found_url
                    state.server_url = found_url
                    lbl_status.value = f"PC encontrado na rede! ({found_url})"
                    lbl_status.color = SUCCESS
                    notify("PC do estúdio encontrado na rede local!")
                else:
                    lbl_status.value = "Nenhum PC com Studio Manager encontrado na rede local. Digite o IP manualmente ou use o QR Code."
                    lbl_status.color = DANGER
                page.update()

            threading.Thread(target=run_discovery, daemon=True, name="LANDiscoveryThread").start()

        def handle_manual_pair(e):
            raw_ip = txt_ip.value.strip()
            pin = txt_pin.value.strip()
            dev_name = txt_name.value.strip() or "Android Smartphone"

            if not raw_ip:
                lbl_status.value = "Informe o Endereço IP do PC."
                lbl_status.color = DANGER
                page.update()
                return

            server_url = normalize_server_url(raw_ip)
            txt_ip.value = server_url
            state.server_url = server_url
            state.device_name = dev_name

            lbl_status.value = f"Conectando a {server_url}..."
            lbl_status.color = ACCENT_CYAN
            prg_spinner.visible = True
            btn_manual_pair.disabled = True
            btn_scan_qr.disabled = True
            btn_discover.disabled = True
            page.update()

            def pair_worker():
                # 1. Connectivity ping test with short timeout 2.5s
                code, ping_res = ApiClient.get("/api/ping", timeout=2.5)
                if code != 200:
                    prg_spinner.visible = False
                    btn_manual_pair.disabled = False
                    btn_scan_qr.disabled = False
                    btn_discover.disabled = False
                    lbl_status.value = format_connection_error(str(ping_res), server_url)
                    lbl_status.color = DANGER
                    page.update()
                    return

                # 2. Pair request
                lbl_status.value = "Enviando solicitação de conexão ao PC..."
                page.update()

                payload = {
                    "device_uuid": state.device_uuid,
                    "device_name": dev_name,
                    "pairing_pin": pin if pin else None,
                    "app_version": APP_VERSION
                }
                code, resp = ApiClient.post("/api/pair", json_data=payload, timeout=6.0)
                prg_spinner.visible = False
                btn_manual_pair.disabled = False
                btn_scan_qr.disabled = False
                btn_discover.disabled = False

                if code == 200 and isinstance(resp, dict):
                    status_pair = resp.get("status")
                    state.device_token = resp.get("device_token", "")
                    state.save()

                    if status_pair == "PENDING_APPROVAL":
                        msg_pend = "⏳ Solicitação enviada! Aprove este celular na tela 'Dispositivos Mobile' do PC."
                        lbl_status.value = msg_pend
                        lbl_status.color = ACCENT_GOLD
                        notify("Solicitação enviada! Aguardando autorização no PC.")
                        page.update()

                        # Background poll until authorized on PC
                        def poll_approval():
                            while state.is_paired() and not state.is_authenticated():
                                time.sleep(3)
                                c_code, c_res = ApiClient.get("/api/devices/status", timeout=3.0)
                                if c_code == 200 and isinstance(c_res, dict):
                                    if c_res.get("status") == "AUTORIZADO":
                                        page.run_thread(lambda: notify("Dispositivo autorizado pelo administrador!"))
                                        start_heartbeat()
                                        page.run_thread(show_login_screen)
                                        break
                        threading.Thread(target=poll_approval, daemon=True, name="ApprovalPolling").start()
                        return

                    notify("Celular vinculado com sucesso ao PC!")
                    start_heartbeat()
                    show_login_screen()
                else:
                    err_detail = ""
                    if isinstance(resp, dict):
                        err_detail = resp.get("detail", str(resp))
                    else:
                        err_detail = str(resp)

                    if "expirado" in err_detail.lower():
                        err_msg = "Código PIN expirado. Gere um novo QR Code no PC do estúdio."
                    elif "utilizado" in err_detail.lower():
                        err_msg = "Este código PIN já foi utilizado. Gere um novo QR Code no PC."
                    else:
                        err_msg = f"Falha na conexão: {err_detail}"

                    lbl_status.value = err_msg
                    lbl_status.color = DANGER
                    notify(err_msg, is_error=True)
                    page.update()

            threading.Thread(target=pair_worker, daemon=True, name="PairWorker").start()

        # Option 1: QR Code Scanner
        btn_scan_qr = ft.ElevatedButton(
            "📷 Escanear QR Code do PC",
            icon=ft.Icons.QR_CODE_SCANNER,
            style=ft.ButtonStyle(
                color="#ffffff",
                bgcolor=PRIMARY,
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=16
            ),
            width=380,
            on_click=open_qr_scanner
        )

        # Option 2: Wi-Fi Auto-Discovery
        btn_discover = ft.ElevatedButton(
            "🔍 Procurar PC Automaticamente na Wi-Fi",
            icon=ft.Icons.SEARCH,
            style=ft.ButtonStyle(
                color="#ffffff",
                bgcolor="#1e293b",
                shape=ft.RoundedRectangleBorder(radius=10),
                side=ft.BorderSide(1, PRIMARY),
                padding=14
            ),
            width=380,
            on_click=handle_auto_discover
        )

        # Option 3: Manual Connection Button & Expansion
        btn_manual_pair = ft.ElevatedButton(
            "Solicitar Conexão com o PC",
            icon=ft.Icons.LINK,
            style=ft.ButtonStyle(
                color="#ffffff",
                bgcolor=PRIMARY,
                shape=ft.RoundedRectangleBorder(radius=8),
                padding=16
            ),
            width=380,
            on_click=handle_manual_pair
        )

        manual_expansion = ft.ExpansionTile(
            title=ft.Text("Ou conectar e vincular manualmente (IP e PIN)", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
            subtitle=ft.Text("Clique para exibir os campos de digitação", size=11, color=TEXT_MUTED),
            initially_expanded=True,
            controls=[
                ft.Container(
                    content=ft.Column(
                        [
                            txt_ip,
                            txt_pin,
                            txt_name,
                            ft.Container(content=btn_manual_pair, width=380, alignment=ft.alignment.center, margin=ft.margin.only(top=4))
                        ],
                        spacing=10
                    ),
                    padding=4
                )
            ]
        )

        view = ft.View(
            "/pair",
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.PHONELINK_LOCK, size=54, color=PRIMARY),
                            ft.Text("Conectar ao PC do Estúdio", size=22, weight=ft.FontWeight.BOLD, color=PRIMARY, text_align=ft.TextAlign.CENTER),
                            ft.Text(
                                "Certifique-se de que este celular está conectado na mesma rede Wi-Fi do computador.",
                                size=13,
                                color=TEXT_MUTED,
                                text_align=ft.TextAlign.CENTER
                            ),
                            ft.Divider(color=BG_INPUT),
                            ft.Container(content=btn_scan_qr, width=380, alignment=ft.alignment.center),
                            ft.Container(content=btn_discover, width=380, alignment=ft.alignment.center),
                            prg_spinner,
                            lbl_status,
                            manual_expansion,
                            ft.Container(
                                content=ft.Text(f"UUID do Aparelho: {state.device_uuid[:18]}...", size=11, color=TEXT_MUTED),
                                margin=ft.margin.only(top=8)
                            )
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=10
                    ),
                    padding=20,
                    bgcolor=BG_CARD,
                    border_radius=12,
                    border=ft.border.all(1, "#272a38")
                )
            ]
        )
        page.views.append(view)
        page.update()

    # -----------------------------------------------------------------------
    # SCREEN 2: Employee Login Screen
    # -----------------------------------------------------------------------
    def show_login_screen():
        page.views.clear()

        server_display = (state.server_url or "").replace("http://", "").replace("https://", "").rstrip("/") or "192.168.0.100:8090"
        top_connection_banner = ft.Container(
            content=ft.Row(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.CHECK_CIRCLE, color=SUCCESS, size=16),
                            ft.Text(f"🟢 Conectado ao PC: {server_display}", size=12, weight=ft.FontWeight.W_600, color=SUCCESS)
                        ],
                        spacing=6
                    ),
                    ft.TextButton(
                        "Alterar PC / Ler QR Code",
                        on_click=lambda _: show_unpair_confirm()
                    )
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN
            ),
            bgcolor="#131622",
            border_radius=8,
            padding=8,
            border=ft.border.all(1, "#272a38")
        )

        txt_user = ft.TextField(
            label="Usuário ou E-mail",
            prefix_icon=ft.Icons.PERSON,
            border_color=PRIMARY,
            filled=True,
            fill_color=BG_INPUT,
            autocorrect=False,
            capitalization=ft.TextCapitalization.NONE
        )

        txt_pass = ft.TextField(
            label="Senha",
            password=True,
            can_reveal_password=True,
            prefix_icon=ft.Icons.LOCK,
            border_color=PRIMARY,
            filled=True,
            fill_color=BG_INPUT
        )

        lbl_login_err = ft.Text("", color=DANGER, size=13, weight=ft.FontWeight.W_600)
        spin = ft.ProgressRing(visible=False, color=PRIMARY)

        def handle_login(e):
            username = (txt_user.value or "").strip()
            password = txt_pass.value or ""

            if not username or not password:
                lbl_login_err.value = "Preencha o usuário/e-mail e a senha."
                page.update()
                return

            spin.visible = True
            btn_login.disabled = True
            lbl_login_err.value = "Autenticando..."
            page.update()

            payload = {"username": username, "password": password, "device_name": state.device_name or "Android Smartphone"}
            code, resp = ApiClient.post("/api/login", json_data=payload)
            if code == 404:
                code, resp = ApiClient.post("/api/auth/login", json_data=payload)
            spin.visible = False
            btn_login.disabled = False

            if code == 200 and isinstance(resp, dict) and "token" in resp:
                state.session_token = resp["token"]
                state.current_user = resp.get("user", {})
                state.save()
                lbl_login_err.value = ""
                txt_pass.value = ""
                notify(f"Bem-vindo, {state.current_user.get('full_name', username)}!")
                start_heartbeat()
                show_main_tabs()
            else:
                err_msg = resp.get("detail", resp) if isinstance(resp, dict) else str(resp)
                lbl_login_err.value = f"Erro no login: {err_msg}"
                txt_pass.value = ""
                page.update()

        btn_login = ft.ElevatedButton(
            "Entrar no Sistema",
            icon=ft.Icons.LOGIN,
            style=ft.ButtonStyle(
                color="#ffffff",
                bgcolor=PRIMARY,
                shape=ft.RoundedRectangleBorder(radius=8),
                padding=16
            ),
            on_click=handle_login
        )

        btn_unpair = ft.ElevatedButton(
            "Desvincular / Trocar PC (Ler novo QR Code)",
            icon=ft.Icons.QR_CODE_SCANNER,
            style=ft.ButtonStyle(
                color="#ffffff",
                bgcolor="#4c1d95",
                shape=ft.RoundedRectangleBorder(radius=8),
                padding=12
            ),
            on_click=lambda _: show_unpair_confirm()
        )

        view = ft.View(
            "/login",
            [
                ft.Container(
                    content=ft.Column(
                        [
                            top_connection_banner,
                            ft.Icon(ft.Icons.VERIFIED_USER, size=56, color=PRIMARY),
                            ft.Text("STUDIO MANAGER", size=24, weight=ft.FontWeight.BOLD, color=PRIMARY),
                            ft.Text(f"Dispositivo Vinculado: {state.device_name}", size=12, color=TEXT_MUTED),
                            ft.Divider(color=BG_INPUT),
                            txt_user,
                            txt_pass,
                            lbl_login_err,
                            spin,
                            ft.Container(content=btn_login, width=380),
                            ft.Container(content=btn_unpair, margin=ft.margin.only(top=10))
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=12
                    ),
                    padding=24,
                    bgcolor=BG_CARD,
                    border_radius=12,
                    border=ft.border.all(1, "#272a38")
                )
            ]
        )
        page.views.append(view)
        page.update()

    def show_unpair_confirm():
        def confirm_unpair(e):
            state.clear_pairing()
            notify("Aparelho desvinculado com sucesso.")
            dlg.open = False
            page.update()
            show_pairing_screen()

        dlg = ft.AlertDialog(
            title=ft.Text("Desvincular Dispositivo"),
            content=ft.Text("Deseja realmente remover o vínculo deste smartphone com o PC do estúdio?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: setattr(dlg, "open", False) or page.update()),
                ft.ElevatedButton("Desvincular", bgcolor=DANGER, color="#ffffff", on_click=confirm_unpair)
            ]
        )
        page.dialog = dlg
        dlg.open = True
        page.update()

    # -----------------------------------------------------------------------
    # SCREEN 3: Main Dashboard with Tabs
    # -----------------------------------------------------------------------
    def show_main_tabs():
        page.views.clear()

        # Content container
        content_area = ft.Container(expand=True)

        # Tab 0: Agenda do Dia
        def render_agenda_tab():
            code, resp = ApiClient.get("/api/agenda/today")
            items = []
            if code == 200 and isinstance(resp, list):
                if not resp:
                    items.append(
                        ft.Container(
                            content=ft.Column(
                                [
                                    ft.Icon(ft.Icons.EVENT_AVAILABLE, size=48, color=TEXT_MUTED),
                                    ft.Text("Nenhum agendamento para hoje.", color=TEXT_MUTED, size=15)
                                ],
                                alignment=ft.MainAxisAlignment.CENTER,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER
                            ),
                            padding=40,
                            alignment=ft.alignment.center
                        )
                    )
                for item in resp:
                    c_name = item.get("client_name", "Cliente")
                    s_name = item.get("service_name", "Procedimento")
                    st_time = item.get("start_time", "—")
                    end_time = item.get("end_time", "—")
                    status_lbl = item.get("status", "AGENDADO")

                    badge_color = SUCCESS if status_lbl == "CONCLUIDO" else (DANGER if status_lbl == "CANCELADO" else ACCENT_GOLD)

                    card = ft.Container(
                        content=ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(f"⏰ {st_time} - {end_time}", weight=ft.FontWeight.BOLD, color=ACCENT_CYAN, size=14),
                                        ft.Container(
                                            content=ft.Text(status_lbl, size=11, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                            bgcolor=badge_color,
                                            padding=ft.padding.symmetric(horizontal=8, vertical=3),
                                            border_radius=6
                                        )
                                    ],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                                ),
                                ft.Text(f"👤 {c_name}", weight=ft.FontWeight.W_600, size=16),
                                ft.Text(f"💉 {s_name}", color=TEXT_MUTED, size=13),
                                ft.Text(f"🧑‍🎨 Profissional: {item.get('employee_name', 'Estúdio')}", color=TEXT_MUTED, size=12)
                            ],
                            spacing=6
                        ),
                        bgcolor=BG_CARD,
                        padding=14,
                        border_radius=8,
                        border=ft.border.all(1, "#272a38"),
                        margin=ft.margin.only(bottom=10)
                    )
                    items.append(card)
            else:
                items.append(ft.Text(f"Não foi possível carregar a agenda: {resp}", color=DANGER))

            return ft.ListView(
                controls=[
                    ft.Row(
                        [
                            ft.Text("📅 AGENDA DE HOJE", size=18, weight=ft.FontWeight.BOLD, color=PRIMARY),
                            ft.IconButton(ft.Icons.REFRESH, on_click=lambda _: update_tab_content(0))
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                    ),
                    *items
                ],
                expand=True,
                spacing=8
            )

        # Tab 1: Clientes & Alergias LGPD
        txt_search_client = ft.TextField(
            hint_text="Buscar cliente por nome ou CPF...",
            prefix_icon=ft.Icons.SEARCH,
            filled=True,
            fill_color=BG_INPUT,
            border_color=PRIMARY,
            on_submit=lambda _: update_tab_content(1)
        )

        def render_clients_tab():
            q = txt_search_client.value.strip() if txt_search_client.value else ""
            code, resp = ApiClient.get("/api/clients", params={"q": q} if q else None)
            client_cards = []

            if code == 200 and isinstance(resp, list):
                for c in resp:
                    c_id = c.get("id")
                    name = c.get("name", "Sem Nome")
                    phone = c.get("phone") or c.get("whatsapp") or "Sem telefone"
                    allergies = c.get("allergies_health_info", "").strip()

                    col_content = [
                        ft.Row(
                            [
                                ft.Text(name, size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ft.Text(f"ID #{c_id}", size=12, color=TEXT_MUTED)
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                        ),
                        ft.Text(f"📞 {phone}", size=13, color=TEXT_MUTED)
                    ]

                    # LGPD Critical Allergy Highlight
                    if allergies:
                        col_content.append(
                            ft.Container(
                                content=ft.Row(
                                    [
                                        ft.Icon(ft.Icons.WARNING_AMBER, color="#ffffff", size=18),
                                        ft.Text(f"LGPD SENSÍVEL: {allergies}", color="#ffffff", size=12, weight=ft.FontWeight.BOLD)
                                    ],
                                    spacing=6
                                ),
                                bgcolor=DANGER,
                                padding=8,
                                border_radius=6,
                                margin=ft.margin.only(top=4, bottom=4)
                            )
                        )

                    # WhatsApp Quick Button
                    wa_clean = "".join(filter(str.isdigit, phone))
                    if wa_clean:
                        col_content.append(
                            ft.ElevatedButton(
                                "Abrir no WhatsApp",
                                icon=ft.Icons.CHAT,
                                bgcolor="#25D366",
                                color="#ffffff",
                                on_click=lambda _, num=wa_clean: page.launch_url(f"https://wa.me/55{num}")
                            )
                        )

                    card = ft.Container(
                        content=ft.Column(col_content, spacing=6),
                        bgcolor=BG_CARD,
                        padding=14,
                        border_radius=8,
                        border=ft.border.all(1, "#272a38"),
                        margin=ft.margin.only(bottom=10)
                    )
                    client_cards.append(card)
            else:
                client_cards.append(ft.Text(f"Erro ao consultar clientes: {resp}", color=DANGER))

            return ft.ListView(
                controls=[
                    ft.Text("👥 CONSULTA DE CLIENTES (LGPD)", size=18, weight=ft.FontWeight.BOLD, color=PRIMARY),
                    txt_search_client,
                    *client_cards
                ],
                expand=True,
                spacing=8
            )

        # Tab 2: Novo Procedimento
        def render_new_service_tab():
            txt_srv_desc = ft.TextField(label="Descrição do Procedimento *", filled=True, fill_color=BG_INPUT, border_color=PRIMARY)
            txt_srv_price = ft.TextField(label="Valor Total (R$) *", value="250.00", keyboard_type=ft.KeyboardType.NUMBER, filled=True, fill_color=BG_INPUT, border_color=PRIMARY)
            drop_cat = ft.Dropdown(
                label="Categoria do Procedimento",
                value="Tatuagem",
                options=[ft.dropdown.Option("Tatuagem"), ft.dropdown.Option("Piercing"), ft.dropdown.Option("Outros")],
                filled=True,
                fill_color=BG_INPUT
            )

            # Client selector
            _, clients = ApiClient.get("/api/clients")
            client_options = []
            if isinstance(clients, list):
                for cl in clients[:30]:
                    client_options.append(ft.dropdown.Option(key=str(cl.get("id")), text=f"{cl.get('name')} (ID: {cl.get('id')})"))

            drop_client = ft.Dropdown(
                label="Selecione o Cliente *",
                options=client_options,
                value=client_options[0].key if client_options else None,
                filled=True,
                fill_color=BG_INPUT
            )

            # Photo selector
            photo_path_holder = ft.Text("Nenhuma foto selecionada.", size=12, color=TEXT_MUTED)

            def on_file_result(e: ft.FilePickerResultEvent):
                if e.files:
                    photo_path_holder.value = f"Foto selecionada: {e.files[0].name}"
                    photo_path_holder.data = e.files[0].path
                    photo_path_holder.color = SUCCESS
                    page.update()

            file_picker = ft.FilePicker(on_result=on_file_result)
            page.overlay.append(file_picker)

            btn_camera = ft.ElevatedButton(
                "📸 Tirar Foto / Selecionar Imagem",
                icon=ft.Icons.CAMERA_ALT,
                bgcolor=ACCENT_CYAN,
                color="#ffffff",
                on_click=lambda _: file_picker.pick_files(allow_multiple=False, file_type=ft.FilePickerFileType.IMAGE)
            )

            lbl_srv_status = ft.Text("", size=13, weight=ft.FontWeight.W_600)

            def handle_submit_service(e):
                if not drop_client.value or not txt_srv_desc.value.strip():
                    lbl_srv_status.value = "Selecione o cliente e preencha a descrição do procedimento."
                    lbl_srv_status.color = DANGER
                    page.update()
                    return

                try:
                    price_val = float(txt_srv_price.value.replace(",", "."))
                except ValueError:
                    lbl_srv_status.value = "Valor inválido."
                    lbl_srv_status.color = DANGER
                    page.update()
                    return

                payload = {
                    "client_id": int(drop_client.value),
                    "service_type": drop_cat.value,
                    "description": txt_srv_desc.value.strip(),
                    "price": price_val,
                    "payment_method": "Pix",
                    "materials_used": [],
                    "jewelries_used": []
                }

                lbl_srv_status.value = "Gravando procedimento no PC..."
                lbl_srv_status.color = PRIMARY
                page.update()

                code, resp = ApiClient.post("/api/services", json_data=payload)
                if code == 200 and isinstance(resp, dict) and "id" in resp:
                    srv_id = resp["id"]
                    # If photo is selected, upload it
                    if hasattr(photo_path_holder, "data") and photo_path_holder.data:
                        lbl_srv_status.value = "Enviando fotografia para o servidor..."
                        page.update()
                        up_code, up_resp = ApiClient.upload_photo(srv_id, photo_path_holder.data, "Foto enviada via Smartphone")
                    notify(f"Procedimento #{srv_id} gravado no PC com sucesso!")
                    update_tab_content(0)
                else:
                    err_msg = resp.get("detail", resp) if isinstance(resp, dict) else str(resp)
                    lbl_srv_status.value = f"Erro: {err_msg}"
                    lbl_srv_status.color = DANGER
                    page.update()

            btn_submit = ft.ElevatedButton(
                "Finalizar Atendimento e Gravar no PC",
                icon=ft.Icons.CHECK_CIRCLE,
                bgcolor=PRIMARY,
                color="#ffffff",
                padding=16,
                on_click=handle_submit_service
            )

            return ft.ListView(
                controls=[
                    ft.Text("💉 REGISTRAR ATENDIMENTO TÉCNICO", size=18, weight=ft.FontWeight.BOLD, color=PRIMARY),
                    drop_client,
                    drop_cat,
                    txt_srv_desc,
                    txt_srv_price,
                    btn_camera,
                    photo_path_holder,
                    lbl_srv_status,
                    ft.Container(content=btn_submit, margin=ft.margin.only(top=10))
                ],
                expand=True,
                spacing=12
            )

        # Tab 3: Dispositivo & Perfil
        def render_profile_tab():
            user = state.current_user or {}
            online_text = "🟢 CONECTADO AO PC" if state.is_online else "🔴 DESCONECTADO (Verifique o Wi-Fi)"
            online_color = SUCCESS if state.is_online else DANGER

            def handle_logout(e):
                ApiClient.post("/api/auth/logout")
                state.clear_session()
                notify("Sessão encerrada.")
                show_login_screen()

            return ft.ListView(
                controls=[
                    ft.Text("📱 MEU DISPOSITIVO & PERFIL", size=18, weight=ft.FontWeight.BOLD, color=PRIMARY),
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text(f"👤 {user.get('full_name', 'Funcionário')}", size=18, weight=ft.FontWeight.BOLD),
                                ft.Text(f"Cargo: {user.get('role_name', 'Sem cargo')}", color=TEXT_MUTED, size=13),
                                ft.Text(f"Login: @{user.get('username', '')}", color=TEXT_MUTED, size=13),
                                ft.Divider(color="#272a38"),
                                ft.Text(f"Aparelho: {state.device_name}", weight=ft.FontWeight.W_600),
                                ft.Text(f"Servidor PC: {state.server_url}", color=TEXT_MUTED, size=12),
                                ft.Text(f"Status do Link: {online_text}", color=online_color, size=13, weight=ft.FontWeight.BOLD),
                                ft.Text(f"UUID: {state.device_uuid}", color=TEXT_MUTED, size=10)
                            ],
                            spacing=6
                        ),
                        bgcolor=BG_CARD,
                        padding=16,
                        border_radius=8,
                        border=ft.border.all(1, "#272a38")
                    ),
                    ft.ElevatedButton("Encerrar Sessão (Logout)", icon=ft.Icons.LOGOUT, bgcolor=BG_INPUT, color="#ffffff", on_click=handle_logout),
                    ft.ElevatedButton("Desvincular Aparelho deste PC", icon=ft.Icons.LINK_OFF, bgcolor=DANGER, color="#ffffff", on_click=lambda _: show_unpair_confirm())
                ],
                expand=True,
                spacing=14
            )

        def update_tab_content(tab_idx: int):
            if tab_idx == 0:
                content_area.content = render_agenda_tab()
            elif tab_idx == 1:
                content_area.content = render_clients_tab()
            elif tab_idx == 2:
                content_area.content = render_new_service_tab()
            elif tab_idx == 3:
                content_area.content = render_profile_tab()
            page.update()

        nav_bar = ft.NavigationBar(
            destinations=[
                ft.NavigationDestination(icon=ft.Icons.CALENDAR_TODAY, label="Agenda"),
                ft.NavigationDestination(icon=ft.Icons.PEOPLE, label="Clientes"),
                ft.NavigationDestination(icon=ft.Icons.ADD_CIRCLE, label="Novo Atendimento"),
                ft.NavigationDestination(icon=ft.Icons.PHONE_ANDROID, label="Aparelho")
            ],
            selected_index=0,
            on_change=lambda e: update_tab_content(e.control.selected_index),
            bgcolor=BG_CARD
        )

        update_tab_content(0)

        view = ft.View(
            "/dashboard",
            [
                content_area,
                nav_bar
            ]
        )
        page.views.append(view)
        page.update()

    # App Entry Point
    if not state.is_paired():
        show_pairing_screen()
    elif not state.is_authenticated():
        start_heartbeat()
        show_login_screen()
    else:
        start_heartbeat()
        show_main_tabs()


if __name__ == "__main__":
    ft.app(target=main)

