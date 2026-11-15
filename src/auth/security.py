import os
import hashlib
import binascii
from datetime import datetime, timedelta
from typing import Optional, Tuple
try:
    import bcrypt
    HAS_BCRYPT = True
except ImportError:
    HAS_BCRYPT = False

from src.database.connection import get_db
from src.database.models import User, Employee, AuditLog, SystemSetting
from sqlalchemy import or_, func


def hash_password(password: str) -> str:
    """Hash password using bcrypt if available or secure pbkdf2_hmac with salt."""
    if HAS_BCRYPT:
        salt = bcrypt.gensalt(rounds=12)
        hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
        return "bcrypt$" + hashed.decode("utf-8")
    else:
        salt = os.urandom(16)
        kdf = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
        salt_hex = binascii.hexlify(salt).decode("ascii")
        kdf_hex = binascii.hexlify(kdf).decode("ascii")
        return f"pbkdf2${salt_hex}${kdf_hex}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify plain password against stored hash."""
    if not stored_hash or not plain_password:
        return False
    try:
        if stored_hash.startswith("bcrypt$"):
            hashed_part = stored_hash[len("bcrypt$"):].encode("utf-8")
            if HAS_BCRYPT:
                return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_part)
            return False
        elif stored_hash.startswith("pbkdf2$"):
            _, salt_hex, kdf_hex = stored_hash.split("$")
            salt = binascii.unhexlify(salt_hex.encode("ascii"))
            kdf = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, 100000)
            return binascii.hexlify(kdf).decode("ascii") == kdf_hex
        else:
            # Fallback legacy or plain
            return False
    except Exception:
        return False


def log_audit(action: str, details: str = "", user_id: Optional[int] = None, username: Optional[str] = None):
    """Write an entry in the audit trail."""
    try:
        with get_db() as db:
            entry = AuditLog(
                user_id=user_id,
                username=username,
                action=action,
                details=details,
                timestamp=datetime.now()
            )
            db.add(entry)
    except Exception as e:
        print(f"Error logging audit: {e}")


def authenticate_user(username: str, password: str) -> Tuple[Optional[User], str]:
    """
    Authenticate user with brute-force lockout checking.
    Supports case-insensitive username or email.
    Returns (User or None, error_message_or_empty).
    """
    ident = (username or "").strip()
    if not ident or not password:
        return None, "Usuário ou senha incorretos."

    ident_lower = ident.lower()

    with get_db() as db:
        # Search by username or email case-insensitively
        candidates = db.query(User).filter(
            or_(func.lower(User.username) == ident_lower, func.lower(User.email) == ident_lower)
        ).all()

        if not candidates:
            # Fallback: check Employee email or name
            emp = db.query(Employee).filter(
                or_(func.lower(Employee.name) == ident_lower, func.lower(Employee.email) == ident_lower)
            ).first()
            if emp and emp.user:
                candidates = [emp.user]

        if not candidates:
            return None, "Usuário ou senha incorretos."

        # Find matching candidate by password
        matched_user = None
        for cand in candidates:
            if verify_password(password, cand.password_hash):
                matched_user = cand
                break

        now = datetime.now()

        # If no password match found, increment failed_attempts on candidate
        if not matched_user:
            target_user = candidates[0]
            target_user.failed_attempts = (target_user.failed_attempts or 0) + 1
            max_attempts = 5
            lockout_mins = 15

            s_att = db.query(SystemSetting).filter_by(key="max_login_attempts").first()
            if s_att and s_att.value and s_att.value.isdigit():
                max_attempts = int(s_att.value)

            s_lock = db.query(SystemSetting).filter_by(key="lockout_minutes").first()
            if s_lock and s_lock.value and s_lock.value.isdigit():
                lockout_mins = int(s_lock.value)

            if target_user.failed_attempts >= max_attempts:
                target_user.locked_until = now + timedelta(minutes=lockout_mins)
                log_audit("LOGIN_LOCKED", f"Usuário {target_user.username} excedeu {max_attempts} tentativas e foi bloqueado por {lockout_mins} min.", target_user.id, target_user.username)
                db.commit()
                return None, f"Conta bloqueada temporariamente por {lockout_mins} minutos devido a tentativas consecutivas incorretas."

            remaining = max_attempts - target_user.failed_attempts
            log_audit("LOGIN_FAILED", f"Tentativa de senha incorreta para {target_user.username}. Restantes: {remaining}", target_user.id, target_user.username)
            db.commit()
            return None, "Usuário ou senha incorretos."

        # Matched user validations
        if not matched_user.active:
            log_audit("LOGIN_INACTIVE", f"Tentativa de login em usuário inativo: {matched_user.username}", matched_user.id, matched_user.username)
            return None, "Conta inativa ou aguardando aprovação do administrador no PC"

        status = getattr(matched_user, "approval_status", "APPROVED")
        if status == "PENDING":
            log_audit("LOGIN_PENDING", f"Tentativa de login em usuário pendente de aprovação: {matched_user.username}", matched_user.id, matched_user.username)
            return None, "Conta inativa ou aguardando aprovação do administrador no PC"
        if status == "REJECTED":
            log_audit("LOGIN_REJECTED", f"Tentativa de login em usuário rejeitado: {matched_user.username}", matched_user.id, matched_user.username)
            return None, "Sua solicitação de cadastro foi rejeitada pelo administrador."

        if matched_user.locked_until and matched_user.locked_until > now:
            remaining_mins = int((matched_user.locked_until - now).total_seconds() / 60) + 1
            return None, f"Conta bloqueada temporariamente. Tente novamente em {remaining_mins} minutos."

        # Authentication successful
        matched_user.failed_attempts = 0
        matched_user.locked_until = None
        matched_user.last_login = now
        log_audit("LOGIN_SUCCESS", f"Usuário {matched_user.username} efetuou login com sucesso.", matched_user.id, matched_user.username)

        # Cache relationships while session is open
        _ = matched_user.role
        _ = matched_user.employee
        if matched_user.role:
            _ = matched_user.role.permissions
        db.commit()
        return matched_user, ""

