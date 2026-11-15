import secrets
import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Tuple, Optional
from src.database.connection import get_db
from src.database.models import User, PasswordResetCode
from src.auth.security import hash_password, log_audit
from src.utils.email_sender import send_recovery_code_email


def _hash_code(code: str, user_id: int) -> str:
    """Generate SHA-256 hash of verification code salted with user_id."""
    salt_str = f"recovery_{user_id}_{code}"
    return hashlib.sha256(salt_str.encode("utf-8")).hexdigest()


def request_password_recovery(raw_email: str) -> Tuple[bool, str]:
    """
    Request password reset code for an email.
    Applies security rules:
    - Does not reveal if email exists.
    - Expires in 10 minutes.
    - Invalidates previous codes for the user.
    - Never logs verification code.
    - Enforces cooldown rate limit.
    """
    email = raw_email.strip().lower()
    if not email or "@" not in email or "." not in email:
        return False, "Por favor, informe um endereço de e-mail válido."

    generic_success_msg = (
        "Se o e-mail informado estiver cadastrado em nosso sistema, um código de verificação "
        "de 6 dígitos foi enviado.\n\n"
        "Verifique sua caixa de entrada e a pasta de spam. O código é válido por 10 minutos."
    )

    with get_db() as db:
        user = db.query(User).filter(User.email.ilike(email)).first()
        if not user:
            # Silent return to prevent account enumeration
            return True, generic_success_msg

        now = datetime.now()

        # Rate limiting: check if code requested in the last 45 seconds (cooldown)
        recent_code = db.query(PasswordResetCode).filter(
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.created_at >= (now - timedelta(seconds=45))
        ).first()
        if recent_code:
            return False, "Um código já foi solicitado recentemente. Aguarde 1 minuto antes de solicitar novamente."

        # Invalidate any existing unused codes for this user
        existing_codes = db.query(PasswordResetCode).filter(
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.used == False
        ).all()
        for c in existing_codes:
            c.used = True

        # Generate random 6-digit verification code
        code = f"{secrets.randbelow(900000) + 100000}"
        code_hashed = _hash_code(code, user.id)

        reset_record = PasswordResetCode(
            user_id=user.id,
            email=email,
            code_hash=code_hashed,
            expires_at=now + timedelta(minutes=10),
            used=False,
            attempts=0,
            created_at=now
        )
        db.add(reset_record)
        db.commit()

        # Send email with exact required template
        ok_mail, err_mail = send_recovery_code_email(email, code)
        if not ok_mail:
            # If SMTP failed, log diagnostic without code
            log_audit("PASSWORD_RECOVERY_EMAIL_ERROR", f"Falha ao enviar e-mail de recuperação: {err_mail}", user.id, user.username)

        log_audit("PASSWORD_RECOVERY_REQUESTED", f"Código de recuperação solicitado para o e-mail cadastrado.", user.id, user.username)

    return True, generic_success_msg


def verify_recovery_code(raw_email: str, raw_code: str) -> Tuple[bool, str, Optional[int]]:
    """
    Validate the 6-digit recovery code.
    Enforces maximum 5 attempts.
    Returns (success, message, reset_code_id).
    """
    email = raw_email.strip().lower()
    code = raw_code.strip()

    if not code or len(code) != 6 or not code.isdigit():
        return False, "O código de verificação deve conter exatamente 6 dígitos numéricos.", None

    now = datetime.now()

    with get_db() as db:
        user = db.query(User).filter(User.email.ilike(email)).first()
        if not user:
            return False, "Código inválido ou expirado. Solicite um novo código.", None

        # Fetch latest unused code for this user
        reset_code = db.query(PasswordResetCode).filter(
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.used == False
        ).order_by(PasswordResetCode.id.desc()).first()

        if not reset_code:
            return False, "Nenhum código ativo encontrado para este e-mail. Solicite um novo código.", None

        # Check expiration (10 min)
        if reset_code.expires_at < now:
            reset_code.used = True
            db.commit()
            return False, "Este código expirou (tempo limite de 10 minutos excedido). Solicite um novo código.", None

        # Check attempts limit (max 5)
        reset_code.attempts += 1
        if reset_code.attempts > 5:
            reset_code.used = True
            db.commit()
            log_audit("RECOVERY_CODE_LOCKED", "Código invalidado por excesso de tentativas incorretas.", user.id, user.username)
            return False, "Excesso de tentativas incorretas. Este código foi invalidado por segurança. Solicite um novo código.", None

        # Hash check
        expected_hash = _hash_code(code, user.id)
        if not hmac.compare_digest(reset_code.code_hash, expected_hash):
            remaining = max(0, 5 - reset_code.attempts)
            db.commit()
            return False, f"Código incorreto. Você tem {remaining} tentativa(s) restante(s).", None

        # Code is valid!
        db.commit()
        return True, "Código validado com sucesso!", reset_code.id


def complete_password_reset(reset_code_id: int, new_pwd: str, confirm_pwd: str) -> Tuple[bool, str]:
    """
    Apply new password after successful code verification.
    Preserves user roles, permissions and account status.
    """
    if not new_pwd:
        return False, "A nova senha não pode estar em branco."

    if len(new_pwd) < 6:
        return False, "A nova senha deve possuir no mínimo 6 caracteres."

    if new_pwd != confirm_pwd:
        return False, "A nova senha e a confirmação de senha não coincidem."

    now = datetime.now()

    with get_db() as db:
        reset_code = db.query(PasswordResetCode).filter_by(id=reset_code_id).first()
        if not reset_code:
            return False, "Sessão de recuperação inválida. Inicie o processo novamente."

        if reset_code.used:
            return False, "Este código de recuperação já foi utilizado anteriormente."

        if reset_code.expires_at < now:
            return False, "A sessão de recuperação expirou. Solicite um novo código."

        user = reset_code.user
        if not user:
            return False, "Usuário associado não foi encontrado."

        # Mark code as used (single use guarantee)
        reset_code.used = True

        # Invalidate any other active codes for this user
        other_codes = db.query(PasswordResetCode).filter(
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.used == False
        ).all()
        for oc in other_codes:
            oc.used = True

        # Update password with bcrypt hash
        user.password_hash = hash_password(new_pwd)
        user.failed_attempts = 0
        user.locked_until = None
        # Note: Do NOT modify user.role_id, user.approval_status or user.active!
        # Suspended or pending accounts strictly retain their status.

        db.commit()
        log_audit(
            "PASSWORD_RESET_SUCCESS",
            f"Senha redefinida com sucesso através de verificação por e-mail.",
            user.id,
            user.username
        )

    return True, "Sua senha foi redefinida com sucesso! Você já pode entrar com as novas credenciais."

