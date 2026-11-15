import os
import sys
import io
import time
import uuid
import secrets
import socket
import hashlib
import ipaddress
import threading
import subprocess
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

from fastapi import FastAPI, Depends, HTTPException, Header, UploadFile, File, Form, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn
from PIL import Image

from src.config import (
    BASE_DIR, STORAGE_DIR, STORAGE_CLIENTS, STORAGE_JEWELRY,
    STORAGE_SERVICES, ATTACHMENTS_DIR
)
from src.database.connection import get_db
from src.database.models import (
    User, Employee, Client, ServiceRecord, Appointment, ServiceCatalog,
    Material, MaterialMovement, ServiceMaterialUsed,
    Jewelry, JewelryMovement, ServiceJewelryUsed,
    ServicePhoto, FinancialTransaction, AuditLog, MobileDevice
)
from src.auth.security import authenticate_user, log_audit
from sqlalchemy import or_, func


class NullStream:
    """
    Safe fallback stream when sys.stdout / sys.stderr are None in PyInstaller GUI mode (console=False).
    Implements write, flush and isatty() to avoid AttributeError: 'NoneType' object has no attribute 'isatty'.
    """
    def write(self, s: str) -> int:
        return len(s) if s else 0

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


def _ensure_safe_std_streams():
    """Ensure sys.stdout and sys.stderr are valid stream objects with isatty() support."""
    if sys.stdout is None:
        sys.stdout = NullStream()
    if sys.stderr is None:
        sys.stderr = NullStream()


# Execute immediately on module import
_ensure_safe_std_streams()

LOG_FILE = BASE_DIR / "data" / "sync_server.log"


def log_server_event(msg: str):
    """Write timestamped log event directly to data/sync_server.log."""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def sync_employees_and_users():
    """
    Ensure all active employees with defined credentials or email have a mirrored User record,
    and their role_id and email are consistent.
    """
    try:
        with get_db() as db:
            employees = db.query(Employee).all()
            for emp in employees:
                if emp.user:
                    changed = False
                    if emp.email and not emp.user.email:
                        emp.user.email = emp.email
                        changed = True
                    if emp.user.active != emp.active:
                        emp.user.active = emp.active
                        changed = True
                    if changed:
                        db.commit()
    except Exception as e:
        log_server_event(f"Error syncing employees and users: {e}")

try:
    sync_employees_and_users()
except Exception:
    pass

# ---------------------------------------------------------------------------
# Network & RFC 1918 Helpers
# ---------------------------------------------------------------------------

def get_local_ip() -> str:
    """
    Smart LAN/Wi-Fi IPv4 discovery.
    Prioritizes real physical network interfaces (192.168.x.x, 10.x.x.x),
    filtering out virtual network adapters (VirtualBox, VMware, WSL, Docker, APIPA).
    """
    # 1. First probe default outbound route via UDP socket connect
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect(('8.8.8.8', 80))
            candidate = s.getsockname()[0]
            if candidate and not candidate.startswith("127.") and not candidate.startswith("169.254."):
                # Ensure it's not a VirtualBox host-only adapter
                if not candidate.startswith("192.168.56."):
                    return candidate
    except Exception:
        pass

    # 2. Inspect all local adapter addresses
    try:
        hostname = socket.gethostname()
        addrs = [a[4][0] for a in socket.getaddrinfo(hostname, None, socket.AF_INET)]
        # Priority 1: Physical Wi-Fi/LAN 192.168.x.x (excluding VirtualBox 192.168.56.x)
        for ip in addrs:
            if ip.startswith("192.168.") and not ip.startswith("192.168.56."):
                return ip
        # Priority 2: Enterprise LAN 10.x.x.x
        for ip in addrs:
            if ip.startswith("10."):
                return ip
        # Priority 3: Private subnet 172.16.x.x - 172.31.x.x
        for ip in addrs:
            if ip.startswith("172.") and not ip.startswith("127."):
                return ip
        # Priority 4: Any valid IPv4 that is not loopback or self-assigned
        for ip in addrs:
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


def is_rfc1918_ip(ip_str: Optional[str]) -> bool:
    """Verify if IP belongs to private RFC 1918 subnets or localhost."""
    if not ip_str:
        return True
    if ip_str in ("127.0.0.1", "::1", "localhost", "testclient"):
        return True
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_private or ip.is_loopback
    except Exception:
        return False


def hash_device_token(token: str) -> str:
    """Secure SHA-256 hash of device token for persistent storage."""
    salt = "tatoolog_mobile_salt_v2"
    return hashlib.sha256(f"{salt}_{token}".encode("utf-8")).hexdigest()


def generate_qr_code_base64(data: str) -> str:
    """Generate a base64-encoded PNG QR Code for pairing."""
    try:
        import qrcode
        import base64
        qr = qrcode.QRCode(version=1, box_size=8, border=2)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as e:
        print(f"Error generating QR code: {e}")
        return ""


# ---------------------------------------------------------------------------
# Temporary 6-Digit PIN Pairing Manager (5 Minutes Validity & Rate Limiting)
# ---------------------------------------------------------------------------

class PairingPinManager:
    """Thread-safe store for temporary 6-digit pairing PINs."""
    def __init__(self):
        self._lock = threading.Lock()
        self._pins: Dict[str, Dict[str, Any]] = {}
        self._failed_attempts: Dict[str, List[datetime]] = {}  # ip -> timestamps

    def generate_pin(self) -> Dict[str, Any]:
        with self._lock:
            # Generate random 6-digit PIN
            pin = f"{secrets.randbelow(1000000):06d}"
            now = datetime.now()
            expires_at = now + timedelta(minutes=5)

            local_ip = get_local_ip()
            current_port = get_server_port()
            qr_payload = {
                "server_url": f"http://{local_ip}:{current_port}",
                "pairing_pin": pin,
                "studio_id": "TATOOLOG_STUDIO",
                "expires_at": expires_at.isoformat()
            }
            import json
            qr_base64 = generate_qr_code_base64(json.dumps(qr_payload))

            self._pins[pin] = {
                "pin": pin,
                "created_at": now,
                "expires_at": expires_at,
                "used": False,
                "qr_payload": qr_payload,
                "qr_code_base64": qr_base64
            }
            return self._pins[pin]

    def validate_and_consume_pin(self, pin: str, client_ip: str) -> Tuple[bool, str]:
        with self._lock:
            now = datetime.now()

            # Clean old failed attempts (> 60 seconds)
            attempts = self._failed_attempts.get(client_ip, [])
            attempts = [t for t in attempts if (now - t).total_seconds() < 60]
            self._failed_attempts[client_ip] = attempts

            # Rate limit: max 5 failed attempts per minute
            if len(attempts) >= 5:
                return False, "Muitas tentativas incorretas. Aguarde 1 minuto para tentar novamente."

            pin_data = self._pins.get(pin.strip())
            if not pin_data:
                self._failed_attempts.setdefault(client_ip, []).append(now)
                return False, "Código PIN inválido ou não encontrado."

            if pin_data["used"]:
                return False, "Este código PIN já foi utilizado. Gere um novo PIN no PC."

            if now > pin_data["expires_at"]:
                return False, "Código PIN expirado. A validade é de 5 minutos."

            # Mark as used (single use)
            pin_data["used"] = True
            return True, "PIN validado com sucesso!"


pin_manager = PairingPinManager()


# ---------------------------------------------------------------------------
# Mobile Session / User Token Manager
# ---------------------------------------------------------------------------

class MobileTokenManager:
    """Thread-safe session token store for active mobile connections."""
    def __init__(self):
        self._lock = threading.Lock()
        self._tokens: Dict[str, Dict[str, Any]] = {}

    def create_token(self, user: User, employee_id: Optional[int] = None, device_name: str = "Mobile") -> str:
        with self._lock:
            token = secrets.token_hex(32)
            permissions = {}
            role_name = ""
            if user.role:
                role_name = user.role.name
                permissions = user.role.permissions if hasattr(user.role, 'permissions') else {}
            
            is_admin = (role_name == "Administrador")

            self._tokens[token] = {
                "user_id": user.id,
                "username": user.username,
                "full_name": user.full_name,
                "role_name": role_name,
                "is_admin": is_admin,
                "employee_id": employee_id,
                "device_name": device_name,
                "created_at": datetime.now(),
                "expires_at": datetime.now() + timedelta(days=7),
            }
            return token

    def validate_token(self, token: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._tokens.get(token)
            if not data:
                return None
            if datetime.now() > data["expires_at"]:
                del self._tokens[token]
                return None
            return data

    def revoke_token(self, token: str) -> bool:
        with self._lock:
            if token in self._tokens:
                del self._tokens[token]
                return True
            return False


token_manager = MobileTokenManager()

# ---------------------------------------------------------------------------
# FastAPI Application & Schemas
# ---------------------------------------------------------------------------

api_app = FastAPI(
    title="Studio Manager Local Sync API",
    description="Local LAN Synchronization & Device Pairing Server for Android Mobile App",
    version="2.0.0"
)

api_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static storage for image preview on mobile
if STORAGE_DIR.exists():
    api_app.mount("/storage", StaticFiles(directory=str(STORAGE_DIR)), name="storage")

if ATTACHMENTS_DIR.exists():
    api_app.mount("/attachments", StaticFiles(directory=str(ATTACHMENTS_DIR)), name="attachments")


class PairRequest(BaseModel):
    device_uuid: str
    device_name: Optional[str] = "Smartphone Android"
    app_version: Optional[str] = "2.0.0"
    pairing_pin: Optional[str] = None


class LoginRequest(BaseModel):
    username: Optional[str] = None
    login: Optional[str] = None
    email: Optional[str] = None
    password: str
    device_name: Optional[str] = "Android App"

    class Config:
        extra = "allow"


class MaterialItem(BaseModel):
    material_id: int
    quantity: float


class JewelryItem(BaseModel):
    jewelry_id: int
    quantity: int = 1


class ServiceCreateRequest(BaseModel):
    client_id: int
    employee_id: int
    service_type: str = "Tatuagem"
    service_catalog_id: Optional[int] = None
    description: str
    charged_value: float
    discount: float = 0.0
    payment_method: str = "Pix"
    payment_status: str = "PAGO"  # PAGO, PENDENTE
    appointment_id: Optional[int] = None
    observations: Optional[str] = None
    materials_used: List[MaterialItem] = []
    jewelries_used: List[JewelryItem] = []


class AppointmentStatusUpdate(BaseModel):
    status: str  # AGENDADO, CONFIRMADO, CONCLUIDO, CANCELADO


# ---------------------------------------------------------------------------
# Device Verification Dependency (X-Device-Token + RFC 1918)
# ---------------------------------------------------------------------------

def verify_paired_device(
    request: Request,
    x_device_token: Optional[str] = Header(None)
) -> MobileDevice:
    """
    Validates that the request originates from a paired and authorized Android device
    within the local private RFC 1918 network.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    if not is_rfc1918_ip(client_ip):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado. A sincronização só é permitida na rede Wi-Fi local do estúdio."
        )

    if not x_device_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Dispositivo não vinculado. É necessário parear o aparelho com o PC do estúdio."
        )

    token_hash = hash_device_token(x_device_token.strip())

    with get_db() as db:
        device = db.query(MobileDevice).filter_by(pairing_token_hash=token_hash).first()
        if not device:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Dispositivo não encontrado ou desvinculado pelo administrador."
            )

        if device.status == "PENDENTE":
            log_server_event(f"DEVICE_AUTH_FAIL: PENDENTE (device_id={device.id}, name='{device.device_name}')")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Este celular ainda está aguardando aprovação na tela 'Dispositivos Mobile' do PC."
            )

        if device.status == "BLOQUEADO":
            log_server_event(f"DEVICE_AUTH_FAIL: BLOQUEADO (device_id={device.id}, name='{device.device_name}')")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Este dispositivo está temporariamente bloqueado pelo administrador."
            )

        if device.status == "REVOGADO":
            log_server_event(f"DEVICE_AUTH_FAIL: REVOGADO (device_id={device.id}, name='{device.device_name}')")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="O acesso deste dispositivo foi revogado pelo administrador."
            )

        # Update last seen and IP
        device.last_seen_at = datetime.now()
        device.ip_address = client_ip
        db.commit()

        # Detach object attributes for downstream use
        db.refresh(device)
        return device


# ---------------------------------------------------------------------------
# User Auth Dependency (Employee Session Token)
# ---------------------------------------------------------------------------

def get_current_mobile_user(
    authorization: Optional[str] = Header(None),
    x_session_token: Optional[str] = Header(None)
) -> Dict[str, Any]:
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1].strip()
    elif x_session_token:
        token = x_session_token.strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticação não fornecido."
        )

    session_data = token_manager.validate_token(token)
    if not session_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão inválida ou expirada. Faça login novamente."
        )

    with get_db() as db:
        user = db.query(User).filter_by(id=session_data["user_id"]).first()
        if not user or not user.active or getattr(user, 'approval_status', 'APPROVED') != 'APPROVED':
            token_manager.revoke_token(token)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário inativo ou não autorizado."
            )

    return session_data


# ---------------------------------------------------------------------------
# API Routes: Pairing & Device Management
# ---------------------------------------------------------------------------

@api_app.get("/api/ping")
def ping():
    """Automatic server discovery endpoint."""
    ip = get_local_ip()
    port = get_server_port()
    return {
        "status": "online",
        "online": True,
        "ok": True,
        "app": "StudioManager",
        "version": "2.0",
        "server_name": "Studio Manager Desktop Local Sync",
        "server_ip": ip,
        "port": port,
        "url": f"http://{ip}:{port}",
        "timestamp": datetime.now().isoformat()
    }


@api_app.post("/api/pair/generate-pin")
def generate_pairing_pin():
    """Generate a new 6-digit pairing PIN and QR Code (called from desktop UI)."""
    pin_data = pin_manager.generate_pin()
    return {
        "success": True,
        "pairing_pin": pin_data["pin"],
        "expires_in_sec": 300,
        "qr_payload": pin_data["qr_payload"],
        "qr_code_base64": pin_data["qr_code_base64"]
    }


@api_app.post("/api/pair")
def pair_device(req: PairRequest, request: Request):
    """
    Pair Android smartphone with PC:
    - Validates RFC 1918 private network
    - If PIN provided, validates 5-minute single-use PIN; if direct QR, pairs on local LAN
    - Creates or updates MobileDevice record in SQLite
    - Generates permanent device_token and returns it
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    if not is_rfc1918_ip(client_ip):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pareamento bloqueado: dispositivo fora da rede Wi-Fi local do estúdio."
        )

    pin = (req.pairing_pin or "").strip()
    dev_name = req.device_name or "Smartphone Android"
    target_status = "PENDENTE"

    if pin:
        valid, msg = pin_manager.validate_and_consume_pin(pin, client_ip)
        if not valid:
            log_audit(
                action="DEVICE_REJECTED",
                details=f"Tentativa de pareamento rejeitada para '{dev_name}' (IP: {client_ip}): {msg}"
            )
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
        target_status = "AUTORIZADO"

    # Generate permanent device token and its hash
    device_token = secrets.token_hex(32)
    token_hash = hash_device_token(device_token)

    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(device_uuid=req.device_uuid).first()
        now = datetime.now()

        # If connecting without PIN but already authorized previously, maintain authorized state
        if not pin and dev and dev.status == "AUTORIZADO":
            target_status = "AUTORIZADO"

        if dev:
            dev.device_name = dev_name
            dev.pairing_token_hash = token_hash
            dev.ip_address = client_ip
            dev.app_version = req.app_version or "2.0.0"
            dev.status = target_status
            dev.paired_at = now
            dev.last_seen_at = now
        else:
            dev = MobileDevice(
                device_uuid=req.device_uuid,
                device_name=dev_name,
                pairing_token_hash=token_hash,
                ip_address=client_ip,
                app_version=req.app_version or "2.0.0",
                status=target_status,
                paired_at=now,
                last_seen_at=now
            )
            db.add(dev)
        db.commit()

        if target_status == "AUTORIZADO":
            log_audit(
                action="DEVICE_PAIRED",
                details=f"Dispositivo '{dev_name}' (UUID: {req.device_uuid}) vinculado com sucesso (IP: {client_ip})."
            )
            return {
                "success": True,
                "status": "AUTORIZADO" if pin else "paired",
                "pairing_status": "AUTORIZADO",
                "device_token": device_token,
                "server_url": get_server_url(),
                "device_name": dev_name,
                "message": "Dispositivo pareado com sucesso!"
            }
        else:
            log_audit(
                action="DEVICE_PENDING",
                details=f"Dispositivo '{dev_name}' (UUID: {req.device_uuid}) solicitou conexão e aguarda autorização no PC (IP: {client_ip})."
            )
            return {
                "success": True,
                "status": "PENDING_APPROVAL",
                "pairing_status": "PENDENTE",
                "device_token": device_token,
                "server_url": get_server_url(),
                "device_name": dev_name,
                "message": "Aguardando liberação no PC"
            }


@api_app.get("/api/devices/status")
def check_device_status(x_device_token: Optional[str] = Header(None)):
    """Check device authorization status."""
    if not x_device_token:
        raise HTTPException(status_code=403, detail="X-Device-Token obrigatório.")
    token_hash = hash_device_token(x_device_token.strip())
    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(pairing_token_hash=token_hash).first()
        if not dev:
            raise HTTPException(status_code=404, detail="Dispositivo não encontrado.")
        return {
            "status": dev.status,
            "device_name": dev.device_name,
            "is_authorized": dev.status == "AUTORIZADO",
            "server_time": datetime.now().isoformat()
        }


@api_app.post("/api/devices/heartbeat")
def device_heartbeat(
    request: Request,
    x_device_token: Optional[str] = Header(None),
    authorization: Optional[str] = Header(None)
):
    """
    Heartbeat sent by Android APK every 15s to update real-time status and active employee.
    If device was blocked or revoked by admin on PC, returns HTTP 403.
    """
    if not x_device_token:
        raise HTTPException(status_code=403, detail="X-Device-Token obrigatório.")

    client_ip = request.client.host if request.client else "127.0.0.1"
    token_hash = hash_device_token(x_device_token.strip())

    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(pairing_token_hash=token_hash).first()
        if not dev:
            raise HTTPException(status_code=403, detail="Dispositivo não vinculado.")

        if dev.status in ("BLOQUEADO", "REVOGADO"):
            raise HTTPException(
                status_code=403,
                detail=f"Dispositivo {dev.status.lower()} pelo administrador do estúdio."
            )

        dev.last_seen_at = datetime.now()
        dev.ip_address = client_ip

        # If user token provided, link last_user_id
        if authorization and authorization.startswith("Bearer "):
            u_token = authorization.split(" ")[1].strip()
            s_data = token_manager.validate_token(u_token)
            if s_data:
                dev.last_user_id = s_data.get("user_id")

        db.commit()

        return {
            "status": dev.status,
            "server_time": datetime.now().isoformat(),
            "force_sync": False
        }


@api_app.get("/api/devices")
def list_devices():
    """List all paired devices for desktop management panel."""
    with get_db() as db:
        devices = db.query(MobileDevice).order_by(MobileDevice.last_seen_at.desc()).all()
        now = datetime.now()
        res = []
        for d in devices:
            is_online = bool(d.last_seen_at and (now - d.last_seen_at).total_seconds() < 45)
            user_name = d.last_user.full_name or d.last_user.username if d.last_user else "Nenhum"
            res.append({
                "id": d.id,
                "device_uuid": d.device_uuid,
                "device_name": d.device_name,
                "ip_address": d.ip_address or "—",
                "app_version": d.app_version or "2.0.0",
                "status": d.status,
                "is_online": is_online,
                "paired_at": d.paired_at.strftime("%d/%m/%Y %H:%M") if d.paired_at else "—",
                "last_seen_at": d.last_seen_at.strftime("%d/%m/%Y %H:%M:%S") if d.last_seen_at else "—",
                "logged_user": user_name
            })
        return res


@api_app.post("/api/devices/{device_id}/approve")
def approve_device(device_id: int):
    """Admin action to approve/authorize device."""
    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(id=device_id).first()
        if not dev:
            raise HTTPException(status_code=404, detail="Dispositivo não encontrado.")
        dev.status = "AUTORIZADO"
        db.commit()
        log_audit("DEVICE_PAIRED", f"Dispositivo '{dev.device_name}' aprovado pelo administrador.")
        return {"success": True, "status": "AUTORIZADO"}


@api_app.post("/api/devices/{device_id}/block")
def block_device(device_id: int):
    """Admin action to temporarily block device."""
    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(id=device_id).first()
        if not dev:
            raise HTTPException(status_code=404, detail="Dispositivo não encontrado.")
        dev.status = "BLOQUEADO"
        db.commit()
        log_audit("DEVICE_BLOCKED", f"Dispositivo '{dev.device_name}' bloqueado temporariamente pelo administrador.")
        return {"success": True, "status": "BLOQUEADO"}


@api_app.post("/api/devices/{device_id}/unpair")
def unpair_device(device_id: int):
    """Admin action to revoke access and unpair device."""
    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(id=device_id).first()
        if not dev:
            raise HTTPException(status_code=404, detail="Dispositivo não encontrado.")
        dev.status = "REVOGADO"
        db.commit()
        log_audit("DEVICE_UNPAIRED", f"Dispositivo '{dev.device_name}' desvinculado/revogado pelo administrador.")
        return {"success": True, "status": "REVOGADO"}


# ---------------------------------------------------------------------------
# Operational API Routes (Dual Authentication: Device + User)
# ---------------------------------------------------------------------------

@api_app.post("/api/login")
@api_app.post("/api/auth/login")
def mobile_login(
    req: LoginRequest,
    device: MobileDevice = Depends(verify_paired_device)
):
    """Authenticate employee on paired device."""
    ident = (req.username or req.login or req.email or "").strip()
    if not ident:
        log_server_event("LOGIN_FAIL: USER_NOT_FOUND (Empty identifier provided)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Informe o usuário ou e-mail."
        )

    user, err = authenticate_user(ident, req.password)
    if not user:
        if "inativ" in err.lower() or "aguardando" in err.lower() or "pendente" in err.lower():
            log_server_event(f"LOGIN_FAIL: USER_INACTIVE (ident='{ident}', reason='{err}')")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Conta inativa ou aguardando aprovação do administrador no PC"
            )
        elif "bloqueada" in err.lower():
            log_server_event(f"LOGIN_FAIL: USER_LOCKED (ident='{ident}', reason='{err}')")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=err
            )
        else:
            with get_db() as db:
                cand = db.query(User).filter(
                    or_(func.lower(User.username) == ident.lower(), func.lower(User.email) == ident.lower())
                ).first()
                if not cand:
                    emp = db.query(Employee).filter(
                        or_(func.lower(Employee.name) == ident.lower(), func.lower(Employee.email) == ident.lower())
                    ).first()
                    if emp:
                        cand = emp.user

                if cand:
                    log_server_event(f"LOGIN_FAIL: WRONG_PASSWORD (ident='{ident}')")
                else:
                    log_server_event(f"LOGIN_FAIL: USER_NOT_FOUND (ident='{ident}')")

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Usuário ou senha incorretos."
            )

    with get_db() as db:
        db_user = db.query(User).filter_by(id=user.id).first()
        emp_id = None
        if db_user and db_user.employee:
            emp_id = db_user.employee.id

        token = token_manager.create_token(db_user, employee_id=emp_id, device_name=req.device_name)

        # Update last user on device in real time
        dev = db.query(MobileDevice).filter_by(id=device.id).first()
        if dev:
            dev.last_user_id = db_user.id
            dev.last_seen_at = datetime.now()
            db.commit()

        log_server_event(f"LOGIN_SUCCESS: User '{db_user.username}' (emp_id={emp_id}) authenticated on device '{device.device_name}' (device_id={device.id})")

        log_audit(
            action="MOBILE_LOGIN",
            details=f"Login mobile efetuado pelo usuário {db_user.username} via {req.device_name} (Aparelho: {device.device_name})",
            user_id=db_user.id,
            username=db_user.username
        )

        role_name = db_user.role.name if db_user.role else "Funcionário"
        perms = db_user.role.permissions if (db_user.role and hasattr(db_user.role, 'permissions')) else {}

        return {
            "token": token,
            "user": {
                "id": db_user.id,
                "username": db_user.username,
                "full_name": db_user.full_name,
                "email": db_user.email,
                "role_name": role_name,
                "is_admin": role_name == "Administrador",
                "employee_id": emp_id,
                "permissions": perms
            }
        }


@api_app.get("/api/auth/me")
def mobile_me(
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """Returns currently authenticated mobile user profile."""
    return {"user": user, "device": {"id": device.id, "name": device.device_name}}


@api_app.post("/api/auth/logout")
def mobile_logout(
    device: MobileDevice = Depends(verify_paired_device),
    authorization: Optional[str] = Header(None),
    x_session_token: Optional[str] = Header(None),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1].strip()
    elif x_session_token:
        token = x_session_token.strip()

    if token:
        token_manager.revoke_token(token)
        log_audit(
            action="MOBILE_LOGOUT",
            details=f"Logout mobile do usuário {user.get('username')} no aparelho {device.device_name}",
            user_id=user.get("user_id"),
            username=user.get("username")
        )
    return {"success": True, "message": "Desconectado com sucesso."}


@api_app.get("/api/agenda/today")
def get_today_agenda(
    all_appointments: bool = Query(False, alias="all"),
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """Retrieve today's schedule for the logged employee or studio."""
    today = date.today()
    with get_db() as db:
        query = db.query(Appointment).filter(Appointment.scheduled_date == today)

        if not user.get("is_admin") and not all_appointments and user.get("employee_id"):
            query = query.filter(Appointment.employee_id == user["employee_id"])

        records = query.order_by(Appointment.start_time.asc()).all()
        result = []
        for a in records:
            client_name = a.client.name if a.client else "Cliente não identificado"
            client_phone = a.client.phone or a.client.whatsapp if a.client else ""
            employee_name = a.employee.name if a.employee else ""
            service_name = a.service_catalog.name if a.service_catalog else (a.notes or "Procedimento")

            result.append({
                "id": a.id,
                "client_id": a.client_id,
                "client_name": client_name,
                "client_phone": client_phone,
                "employee_id": a.employee_id,
                "employee_name": employee_name,
                "service_id": a.service_id,
                "service_name": service_name,
                "scheduled_date": a.scheduled_date.isoformat(),
                "start_time": a.start_time.strftime("%H:%M") if a.start_time else "",
                "end_time": a.end_time.strftime("%H:%M") if a.end_time else "",
                "status": a.status,
                "deposit_amount": a.deposit_amount or 0.0,
                "notes": a.notes or ""
            })
        return {"date": today.isoformat(), "total": len(result), "appointments": result}


@api_app.put("/api/agenda/{appointment_id}/status")
def update_appointment_status(
    appointment_id: int,
    req: AppointmentStatusUpdate,
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """Update status of appointment (AGENDADO, CONFIRMADO, CONCLUIDO, CANCELADO)."""
    with get_db() as db:
        app = db.query(Appointment).filter_by(id=appointment_id).first()
        if not app:
            raise HTTPException(status_code=404, detail="Agendamento não encontrado.")

        old_status = app.status
        app.status = req.status
        db.commit()

        log_audit(
            action="MOBILE_AGENDA_STATUS",
            details=f"Status do agendamento #{app.id} alterado de '{old_status}' para '{req.status}' via mobile ({device.device_name})",
            user_id=user["user_id"],
            username=user["username"]
        )
        return {"success": True, "id": app.id, "new_status": app.status}


@api_app.get("/api/clients")
def get_clients(
    q: Optional[str] = Query(None, description="Search by name, phone or CPF"),
    limit: int = 50,
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """List clients with medical/allergy highlights and WhatsApp link info."""
    with get_db() as db:
        query = db.query(Client).filter(Client.active == True)
        if q:
            term = f"%{q.strip()}%"
            query = query.filter(
                (Client.name.ilike(term)) |
                (Client.phone.ilike(term)) |
                (Client.whatsapp.ilike(term)) |
                (Client.cpf.ilike(term))
            )

        clients = query.order_by(Client.name.asc()).limit(limit).all()
        result = []
        for c in clients:
            has_allergy_alert = bool(c.allergies_health_info and c.allergies_health_info.strip())
            
            photo_url = None
            if c.photo_path:
                rel = c.photo_path.replace("\\", "/")
                if rel.startswith("storage/"):
                    photo_url = f"/storage/{rel[len('storage/'):]}"
                elif rel.startswith("data/attachments/"):
                    photo_url = f"/attachments/{rel[len('data/attachments/'):]}"
                else:
                    photo_url = f"/storage/{Path(rel).name}"

            result.append({
                "id": c.id,
                "name": c.name,
                "cpf": c.cpf or "",
                "birth_date": c.birth_date.isoformat() if c.birth_date else None,
                "phone": c.phone or "",
                "whatsapp": c.whatsapp or c.phone or "",
                "email": c.email or "",
                "address": c.address or "",
                "allergies_health_info": c.allergies_health_info or "",
                "has_allergy_alert": has_allergy_alert,
                "photo_path": c.photo_path,
                "photo_url": photo_url,
                "notes": c.notes or ""
            })
        return {"total": len(result), "clients": result}


@api_app.get("/api/clients/{client_id}")
def get_client_detail(
    client_id: int,
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """Retrieve full client profile including medical allergies and procedure history."""
    with get_db() as db:
        c = db.query(Client).filter_by(id=client_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Cliente não encontrado.")

        services = (
            db.query(ServiceRecord)
            .filter_by(client_id=client_id)
            .order_by(ServiceRecord.date.desc())
            .all()
        )
        history = []
        for s in services:
            emp_name = s.employee.name if s.employee else "Profissional"
            photos = []
            for sp in s.photos:
                photos.append(sp.file_path)

            history.append({
                "id": s.id,
                "date": s.date.strftime("%d/%m/%Y %H:%M") if s.date else "",
                "service_type": s.service_type,
                "description": s.description,
                "employee_name": emp_name,
                "charged_value": s.charged_value,
                "payment_method": s.payment_method,
                "photos": photos
            })

        has_allergy_alert = bool(c.allergies_health_info and c.allergies_health_info.strip())

        photo_url = None
        if c.photo_path:
            rel = c.photo_path.replace("\\", "/")
            if rel.startswith("storage/"):
                photo_url = f"/storage/{rel[len('storage/'):]}"
            elif rel.startswith("data/attachments/"):
                photo_url = f"/attachments/{rel[len('data/attachments/'):]}"
            else:
                photo_url = f"/storage/{Path(rel).name}"

        return {
            "id": c.id,
            "name": c.name,
            "cpf": c.cpf or "",
            "birth_date": c.birth_date.isoformat() if c.birth_date else None,
            "phone": c.phone or "",
            "whatsapp": c.whatsapp or c.phone or "",
            "email": c.email or "",
            "address": c.address or "",
            "allergies_health_info": c.allergies_health_info or "",
            "has_allergy_alert": has_allergy_alert,
            "emergency_contact": c.emergency_contact or "",
            "photo_path": c.photo_path,
            "photo_url": photo_url,
            "notes": c.notes or "",
            "history": history
        }


@api_app.get("/api/catalog")
def get_service_catalog(
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """List active procedure catalog."""
    with get_db() as db:
        items = db.query(ServiceCatalog).filter(ServiceCatalog.active == True).order_by(ServiceCatalog.name.asc()).all()
        return [{
            "id": sc.id,
            "name": sc.name,
            "category": sc.category,
            "default_price": sc.default_price,
            "default_commission_rate": sc.default_commission_rate,
            "estimated_duration_min": sc.estimated_duration_min
        } for sc in items]


@api_app.get("/api/employees")
def get_employees(
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """List active artists / piercers for service attribution."""
    with get_db() as db:
        emps = db.query(Employee).filter(Employee.active == True).order_by(Employee.name.asc()).all()
        return [{
            "id": e.id,
            "name": e.name,
            "role_name": e.role_name,
            "specialty": e.specialty or "",
            "default_commission_rate": e.default_commission_rate or 50.0
        } for e in emps]


@api_app.get("/api/inventory/materials")
def get_materials(
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """List disposable materials with current stock."""
    with get_db() as db:
        mats = db.query(Material).filter(Material.active == True).order_by(Material.name.asc()).all()
        return [{
            "id": m.id,
            "name": m.name,
            "category": m.category,
            "quantity": m.quantity,
            "unit": m.unit,
            "cost_price": m.cost_price,
            "min_stock": m.min_stock
        } for m in mats]


@api_app.get("/api/inventory/jewelries")
def get_jewelries(
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """List available jewelries with stock and sale price."""
    with get_db() as db:
        jewels = db.query(Jewelry).filter(Jewelry.active == True).order_by(Jewelry.name.asc()).all()
        result = []
        for j in jewels:
            photo_url = None
            if j.photo_path:
                rel = j.photo_path.replace("\\", "/")
                if rel.startswith("storage/"):
                    photo_url = f"/storage/{rel[len('storage/'):]}"
                else:
                    photo_url = f"/storage/jewelry/{Path(rel).name}"

            result.append({
                "id": j.id,
                "name": j.name,
                "category": j.category,
                "material_type": j.material_type or "",
                "quantity": j.quantity,
                "sale_price": j.sale_price or 0.0,
                "photo_path": j.photo_path,
                "photo_url": photo_url
            })
        return result


@api_app.post("/api/services")
def create_service_record(
    req: ServiceCreateRequest,
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """
    Register service record via mobile:
    - Creates ServiceRecord
    - Calculates employee commission
    - Decrements material stock & records MaterialMovement
    - Decrements jewelry stock & records JewelryMovement
    - Registers FinancialTransaction (RECEITA) if payment_status == 'PAGO'
    - Updates appointment status to CONCLUIDO if appointment_id provided
    - Logs MOBILE_SERVICE_CREATE in audit_logs
    """
    with get_db() as db:
        client = db.query(Client).filter_by(id=req.client_id).first()
        if not client:
            raise HTTPException(status_code=404, detail="Cliente não encontrado.")

        employee = db.query(Employee).filter_by(id=req.employee_id).first()
        if not employee:
            raise HTTPException(status_code=404, detail="Profissional não encontrado.")

        charged = max(0.0, req.charged_value - req.discount)
        comm_rate = employee.default_commission_rate if employee.default_commission_rate is not None else 50.0
        comm_value = round(charged * (comm_rate / 100.0), 2)
        studio_net = round(charged - comm_value, 2)

        sr = ServiceRecord(
            client_id=req.client_id,
            employee_id=req.employee_id,
            service_catalog_id=req.service_catalog_id,
            appointment_id=req.appointment_id,
            date=datetime.now(),
            service_type=req.service_type,
            description=req.description,
            charged_value=charged,
            payment_method=req.payment_method,
            employee_commission_rate=comm_rate,
            employee_commission_value=comm_value,
            studio_net_value=studio_net,
            observations=req.observations or ""
        )
        db.add(sr)
        db.flush()

        # 1. Decrement materials stock
        for m_item in req.materials_used:
            if m_item.quantity <= 0:
                continue
            mat = db.query(Material).filter_by(id=m_item.material_id).first()
            if mat:
                mat.quantity = max(0.0, mat.quantity - m_item.quantity)
                smu = ServiceMaterialUsed(
                    service_record_id=sr.id,
                    material_id=mat.id,
                    quantity=m_item.quantity
                )
                db.add(smu)
                mm = MaterialMovement(
                    material_id=mat.id,
                    type="CONSUMO_SERVICO",
                    quantity=m_item.quantity,
                    reason=f"Consumo via Mobile ({device.device_name}) em {req.service_type} - Cliente: {client.name}",
                    unit_cost=mat.cost_price or 0.0,
                    user_id=user["user_id"],
                    service_record_id=sr.id,
                    date=datetime.now()
                )
                db.add(mm)

        # 2. Decrement jewelry stock
        for j_item in req.jewelries_used:
            if j_item.quantity <= 0:
                continue
            jewel = db.query(Jewelry).filter_by(id=j_item.jewelry_id).first()
            if jewel:
                jewel.quantity = max(0, jewel.quantity - j_item.quantity)
                sju = ServiceJewelryUsed(
                    service_record_id=sr.id,
                    jewelry_id=jewel.id,
                    quantity=j_item.quantity,
                    charged_price=jewel.sale_price or 0.0
                )
                db.add(sju)
                jm = JewelryMovement(
                    jewelry_id=jewel.id,
                    type="CONSUMO_PROCEDIMENTO",
                    quantity=j_item.quantity,
                    unit_price=jewel.sale_price or 0.0,
                    user_id=user["user_id"],
                    service_record_id=sr.id,
                    notes=f"Aplicação via Mobile ({device.device_name}) em {req.service_type} - Cliente: {client.name}",
                    date=datetime.now()
                )
                db.add(jm)

        # 3. Financial entry if paid
        fin_tx_id = None
        if req.payment_status.upper() == "PAGO" and charged > 0:
            fin_cat = "Serviços de tatuagem" if "Tatuagem" in req.service_type else "Serviços de piercing"
            tx = FinancialTransaction(
                type="RECEITA",
                category=fin_cat,
                description=f"{req.service_type} (Mobile - {device.device_name}): {req.description}",
                amount=charged,
                due_date=date.today(),
                payment_date=date.today(),
                payment_method=req.payment_method,
                status="PAGO",
                client_id=req.client_id,
                employee_id=req.employee_id,
                service_record_id=sr.id,
                created_by_user_id=user["user_id"],
                notes=f"Registrado via app Mobile no dispositivo {device.device_name} por {user['username']}. Comissão: R$ {comm_value:.2f}"
            )
            db.add(tx)
            db.flush()
            fin_tx_id = tx.id

        # 4. If linked to an appointment, conclude it
        if req.appointment_id:
            app = db.query(Appointment).filter_by(id=req.appointment_id).first()
            if app:
                app.status = "CONCLUIDO"

        db.commit()

        # Audit log
        log_audit(
            action="MOBILE_SERVICE_CREATE",
            details=f"Atendimento #{sr.id} ({req.service_type}) registrado via mobile no aparelho {device.device_name} pelo usuário {user['username']} para {client.name}. Total: R$ {charged:.2f}",
            user_id=user["user_id"],
            username=user["username"]
        )

        return {
            "success": True,
            "service_id": sr.id,
            "charged_value": charged,
            "commission_value": comm_value,
            "studio_net_value": studio_net,
            "financial_transaction_id": fin_tx_id,
            "message": "Atendimento registrado com sucesso!"
        }


@api_app.post("/api/upload/photo")
async def upload_photo(
    file: UploadFile = File(...),
    entity_type: str = Form(...),
    entity_id: int = Form(...),
    description: Optional[str] = Form(None),
    device: MobileDevice = Depends(verify_paired_device),
    user: Dict[str, Any] = Depends(get_current_mobile_user)
):
    """
    Accepts multipart/form-data image upload from Android camera or gallery.
    Validates format with Pillow and saves to storage/ on the PC.
    """
    allowed_exts = {".jpg", ".jpeg", ".png", ".webp"}
    original_ext = Path(file.filename or "photo.jpg").suffix.lower()
    if original_ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Formato de imagem não suportado ({original_ext}). Use JPG, PNG ou WEBP."
        )

    content = await file.read()
    try:
        pil_img = Image.open(io.BytesIO(content))
        pil_img.verify()
    except Exception:
        raise HTTPException(status_code=400, detail="Arquivo de imagem corrompido ou inválido.")

    if entity_type == "service":
        target_dir = STORAGE_SERVICES
        prefix = f"srv_{entity_id}"
    elif entity_type == "client":
        target_dir = STORAGE_CLIENTS
        prefix = f"client_{entity_id}"
    elif entity_type == "jewelry":
        target_dir = STORAGE_JEWELRY
        prefix = f"jewel_{entity_id}"
    else:
        target_dir = STORAGE_DIR
        prefix = f"misc_{entity_id}"

    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{prefix}_{int(time.time())}_{uuid.uuid4().hex[:6]}{original_ext}"
    target_path = target_dir / filename

    with open(target_path, "wb") as f:
        f.write(content)

    rel_storage_path = str(target_path.relative_to(BASE_DIR)).replace("\\", "/")

    with get_db() as db:
        if entity_type == "service":
            sr = db.query(ServiceRecord).filter_by(id=entity_id).first()
            if not sr:
                raise HTTPException(status_code=404, detail="Atendimento não encontrado.")
            photo = ServicePhoto(
                service_record_id=sr.id,
                client_id=sr.client_id,
                file_path=rel_storage_path,
                description=description or f"Foto capturada via {device.device_name} ({datetime.now().strftime('%d/%m/%Y %H:%M')})"
            )
            db.add(photo)
        elif entity_type == "client":
            client = db.query(Client).filter_by(id=entity_id).first()
            if not client:
                raise HTTPException(status_code=404, detail="Cliente não encontrado.")
            client.photo_path = rel_storage_path
        elif entity_type == "jewelry":
            jewel = db.query(Jewelry).filter_by(id=entity_id).first()
            if not jewel:
                raise HTTPException(status_code=404, detail="Joia não encontrada.")
            jewel.photo_path = rel_storage_path

        db.commit()

    log_audit(
        action="MOBILE_PHOTO_UPLOAD",
        details=f"Upload de foto para {entity_type} #{entity_id} ({filename}) realizado via mobile ({device.device_name}) por {user['username']}",
        user_id=user["user_id"],
        username=user["username"]
    )

    return {
        "success": True,
        "filename": filename,
        "file_path": rel_storage_path,
        "url": f"/storage/{target_path.relative_to(STORAGE_DIR).as_posix()}",
        "message": "Foto enviada e sincronizada com sucesso!"
    }


# ---------------------------------------------------------------------------
# Background Daemon Server Lifecycle, Safe Logging & Global Controller
# ---------------------------------------------------------------------------


SERVER_STATE: Dict[str, Any] = {
    "running": False,
    "ip": "127.0.0.1",
    "port": 8090,
    "url": "http://127.0.0.1:8090",
    "error": None
}


def _sync_server_state_dict(running: bool, ip: str, port: int, error: Optional[str] = None):
    SERVER_STATE["running"] = running
    SERVER_STATE["ip"] = ip
    SERVER_STATE["port"] = port
    SERVER_STATE["url"] = f"http://{ip}:{port}"
    SERVER_STATE["error"] = error


class LocalServerState:
    """Thread-safe state manager for the local sync server."""
    def __init__(self):
        self._lock = threading.Lock()
        self.host: str = "0.0.0.0"
        self.port: int = 8090
        self.status: str = "STOPPED"  # STOPPED, STARTING, ACTIVE, ERROR
        self.started_at: Optional[datetime] = None
        self.server_instance: Optional[uvicorn.Server] = None
        self.server_thread: Optional[threading.Thread] = None
        self.error_message: str = ""

    def get_info(self) -> Dict[str, Any]:
        with self._lock:
            ip = get_local_ip()
            is_active = bool(
                self.server_thread and self.server_thread.is_alive() and
                self.status in ("ACTIVE", "STARTING")
            )
            return {
                "status": "ACTIVE" if is_active else self.status,
                "is_active": is_active,
                "running": is_active,
                "host": self.host,
                "port": self.port,
                "local_ip": ip,
                "server_url": f"http://{ip}:{self.port}",
                "started_at": self.started_at.isoformat() if self.started_at else None,
                "uptime_seconds": (datetime.now() - self.started_at).total_seconds() if self.started_at else 0,
                "error_message": self.error_message,
                "error": self.error_message or None
            }


_server_state = LocalServerState()
_server_lock = threading.Lock()


def is_port_in_use(port: int, host: str = "0.0.0.0") -> bool:
    """Check if a port is already bound on localhost or all interfaces."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        try:
            s.bind((host, port))
            return False
        except OSError:
            return True


def find_available_port(preferred_port: int = 8090, fallback_ports: Optional[List[int]] = None) -> int:
    """Find the first available port among preferred and fallback options."""
    if fallback_ports is None:
        fallback_ports = [8091, 8092, 8093, 8094]
    candidates = [preferred_port] + [p for p in fallback_ports if p != preferred_port]
    for p in candidates:
        if not is_port_in_use(p, "0.0.0.0"):
            return p
    return preferred_port


def wait_until_ready(host: str = "127.0.0.1", port: int = 8090, timeout_sec: float = 3.0) -> bool:
    """
    Actively wait up to timeout_sec for the server TCP socket to open and
    for GET http://127.0.0.1:{port}/api/ping to respond 200 OK.
    """
    deadline = time.time() + timeout_sec
    target_host = "127.0.0.1" if host in ("0.0.0.0", "") else host

    # 1. Wait for TCP socket
    socket_ready = False
    while time.time() < deadline:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.3)
                if s.connect_ex((target_host, port)) == 0:
                    socket_ready = True
                    break
        except Exception:
            pass
        time.sleep(0.05)

    if not socket_ready:
        return False

    # 2. Wait for HTTP /api/ping 200 OK
    import urllib.request
    ping_url = f"http://{target_host}:{port}/api/ping"
    while time.time() < deadline:
        try:
            req = urllib.request.Request(ping_url, method="GET")
            with urllib.request.urlopen(req, timeout=0.8) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.05)

    return False


def configure_windows_firewall_rule(port: int = 8090):
    """
    Silently checks and configures Windows Firewall rule for the local sync port.
    Runs asynchronously/safely without blocking or throwing fatal exceptions.
    """
    if sys.platform != "win32":
        return

    def _firewall_worker():
        rule_name = f"StudioManager Sync {port}"
        try:
            # Delete any outdated rule and enforce profile=any
            subprocess.run(
                ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={rule_name}"],
                capture_output=True,
                timeout=4
            )
            subprocess.run(
                [
                    "netsh", "advfirewall", "firewall", "add", "rule",
                    f"name={rule_name}",
                    "dir=in",
                    "action=allow",
                    "protocol=TCP",
                    f"localport={port}",
                    "profile=any",
                    "description=Studio Manager Local Wi-Fi Sync"
                ],
                capture_output=True,
                timeout=4
            )
        except Exception:
            pass

    t = threading.Thread(target=_firewall_worker, daemon=True, name="FirewallWorker")
    t.start()


def release_windows_firewall_port(port: int = 8090) -> Tuple[bool, str]:
    """
    Explicitly adds/releases inbound TCP port rule in Windows Defender Firewall.
    Tries non-elevated command first; if access denied, requests administrator privileges via ShellExecuteW.
    """
    if sys.platform != "win32":
        return True, "Firewall do Windows não se aplica neste sistema operacional."

    rule_name = f"StudioManager Sync {port}"
    rule_args = f'advfirewall firewall add rule name="{rule_name}" dir=in action=allow protocol=TCP localport={port} profile=any'

    try:
        # Non-elevated check/try
        res = subprocess.run(
            ["netsh", "advfirewall", "firewall", "add", "rule", f"name={rule_name}", "dir=in", "action=allow", "protocol=TCP", f"localport={port}", "profile=any"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if res.returncode == 0:
            return True, f"Porta {port} liberada com sucesso no Firewall do Windows ({rule_name})!"
    except Exception:
        pass

    # Elevation requested via ShellExecuteW runas
    try:
        import ctypes
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", "netsh.exe", rule_args, None, 1)
        if ret > 32:
            return True, f"Solicitação de permissão de administrador enviada ao Windows para liberar a porta {port}."
        else:
            return False, f"Permissão de administrador não foi concedida (código: {ret})."
    except Exception as e:
        return False, f"Falha ao solicitar permissão de firewall: {e}"


def diagnose_local_network(port: int = 8090) -> Dict[str, Any]:
    """Diagnostic report of the local sync server, network address, and firewall status."""
    lan_ip = get_local_ip()
    server_info = _server_state.get_info()
    is_up = bool(server_info.get("is_active"))

    rule_found = False
    if sys.platform == "win32":
        try:
            chk = subprocess.run(
                ["netsh", "advfirewall", "firewall", "show", "rule", f"name=StudioManager Sync {port}"],
                capture_output=True,
                text=True,
                timeout=3
            )
            if chk.returncode == 0 and ("Regra" in chk.stdout or "Rule Name" in chk.stdout):
                rule_found = True
        except Exception:
            pass

    port_open = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        res = s.connect_ex(("127.0.0.1", port))
        port_open = (res == 0)
        s.close()
    except Exception:
        pass

    return {
        "lan_ip": lan_ip,
        "port": port,
        "url": f"http://{lan_ip}:{port}",
        "server_running": is_up,
        "port_listening": port_open,
        "firewall_rule_configured": rule_found
    }


def get_server_state() -> LocalServerState:
    return _server_state


def get_server_info() -> Dict[str, Any]:
    return _server_state.get_info()


def get_server_port() -> int:
    return _server_state.port


def get_server_url() -> str:
    ip = get_local_ip()
    return f"http://{ip}:{_server_state.port}"


def is_server_running() -> bool:
    info = _server_state.get_info()
    return bool(info.get("is_active"))


def start_local_sync_server(host: str = "0.0.0.0", port: int = 8090) -> bool:
    """
    Start local sync server in a daemon thread so it runs alongside desktop GUI.
    Thread-safe singleton with automatic port fallback (8090 -> 8091..8094),
    isolated asyncio event loop, safe logging without sys.stderr crash,
    and active health check (wait_until_ready).
    """
    global _server_state
    _ensure_safe_std_streams()

    with _server_lock:
        lan_ip = get_local_ip()
        # Check if already running (singleton)
        if _server_state.server_thread and _server_state.server_thread.is_alive():
            _sync_server_state_dict(running=True, ip=lan_ip, port=_server_state.port, error=None)
            return True

        # Check port availability and select available port
        effective_port = find_available_port(port, [8091, 8092, 8093, 8094])
        _server_state.host = host
        _server_state.port = effective_port
        _server_state.status = "STARTING"
        _server_state.error_message = ""
        _sync_server_state_dict(running=False, ip=lan_ip, port=effective_port, error=None)

        log_server_event(f"Initializing local sync server on {host}:{effective_port} (LAN IP: {lan_ip})...")

        try:
            # Crucial: log_config=None and access_log=False prevent Uvicorn from
            # creating default StreamHandlers that invoke sys.stderr.isatty()
            config = uvicorn.Config(
                app=api_app,
                host=host,
                port=effective_port,
                log_level="warning",
                log_config=None,
                access_log=False,
                loop="asyncio"
            )
            server = uvicorn.Server(config)
            _server_state.server_instance = server

            def run_server():
                _ensure_safe_std_streams()
                log_server_event(f"Worker thread starting Uvicorn server on port {effective_port}...")
                try:
                    import asyncio
                    # Explicit new event loop for this secondary daemon thread
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    _server_state.status = "ACTIVE"
                    _server_state.started_at = datetime.now()
                    _sync_server_state_dict(running=True, ip=lan_ip, port=effective_port, error=None)
                    server.run()
                except Exception as e:
                    err = str(e)
                    _server_state.status = "ERROR"
                    _server_state.error_message = err
                    _sync_server_state_dict(running=False, ip=lan_ip, port=effective_port, error=err)
                    log_server_event(f"FATAL: Uvicorn server encountered an exception: {err}")
                finally:
                    if _server_state.status == "ACTIVE":
                        _server_state.status = "STOPPED"
                    _sync_server_state_dict(
                        running=False,
                        ip=lan_ip,
                        port=effective_port,
                        error=_server_state.error_message or None
                    )
                    log_server_event(f"Uvicorn server stopped on port {effective_port}.")

            thread = threading.Thread(target=run_server, name="LocalSyncServerDaemon", daemon=True)
            thread.start()
            _server_state.server_thread = thread

            # Active health check: verify socket & /api/ping responds within 3 seconds
            ready = wait_until_ready(host="127.0.0.1", port=effective_port, timeout_sec=3.0)
            if ready:
                _server_state.status = "ACTIVE"
                _sync_server_state_dict(running=True, ip=lan_ip, port=effective_port, error=None)
                log_server_event(f"Server is verified ACTIVE & responding at http://{lan_ip}:{effective_port}")
                configure_windows_firewall_rule(effective_port)
                return True
            else:
                # If thread failed or timed out
                if not thread.is_alive() or _server_state.status == "ERROR":
                    err = _server_state.error_message or "Server thread terminated unexpectedly"
                    log_server_event(f"Server startup failed: {err}")
                    _sync_server_state_dict(running=False, ip=lan_ip, port=effective_port, error=err)
                    return False
                log_server_event(f"Health check wait timed out, but thread is still running.")
                return thread.is_alive()

        except Exception as e:
            err = str(e)
            _server_state.status = "ERROR"
            _server_state.error_message = err
            _sync_server_state_dict(running=False, ip=lan_ip, port=effective_port, error=err)
            log_server_event(f"Warning: Could not start local sync server: {err}")
            return False


def stop_local_sync_server():
    """Graceful shutdown of local sync server."""
    global _server_state
    with _server_lock:
        if _server_state.server_instance:
            _server_state.server_instance.should_exit = True
            _server_state.status = "STOPPED"
            _sync_server_state_dict(running=False, ip=get_local_ip(), port=_server_state.port, error=None)
            log_server_event("Stop request delivered to Uvicorn server.")


def restart_local_sync_server(host: str = "0.0.0.0", port: int = 8090) -> bool:
    """Restart local sync server (e.g. if Wi-Fi network changed)."""
    stop_local_sync_server()
    time.sleep(1)
    return start_local_sync_server(host=host, port=port)
