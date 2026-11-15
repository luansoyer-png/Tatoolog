import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Tuple, Optional
from src.database.connection import get_db
from src.database.models import SystemSetting


def get_smtp_config():
    """Retrieve SMTP settings from database."""
    config = {
        "smtp_server": "",
        "smtp_port": 587,
        "smtp_user": "",
        "smtp_password": "",
        "smtp_use_tls": True,
        "smtp_use_ssl": False,
        "smtp_from": ""
    }
    with get_db() as db:
        rows = db.query(SystemSetting).filter(SystemSetting.key.like("smtp_%")).all()
        for r in rows:
            if r.key == "smtp_port":
                try:
                    config[r.key] = int(r.value)
                except Exception:
                    pass
            elif r.key in ("smtp_use_tls", "smtp_use_ssl"):
                config[r.key] = (r.value.strip().lower() in ("true", "1", "yes"))
            else:
                config[r.key] = r.value or ""

    if not config["smtp_from"] and config["smtp_user"]:
        config["smtp_from"] = config["smtp_user"]

    return config


def test_smtp_settings(
    server: str,
    port: int,
    user: str,
    password: str,
    use_tls: bool,
    use_ssl: bool,
    to_email: str
) -> Tuple[bool, str]:
    """Test SMTP connection and credentials by sending a test message."""
    if not server or not to_email:
        return False, "Servidor SMTP e e-mail de destino para teste são obrigatórios."

    try:
        msg = MIMEMultipart()
        msg["From"] = user or to_email
        msg["To"] = to_email
        msg["Subject"] = "Teste de Envio de E-mail — Studio Manager"

        body = (
            "Olá!\n\n"
            "Este é um e-mail de teste para validar a configuração SMTP do Studio Manager.\n"
            "Se você está recebendo esta mensagem, o envio de e-mails está funcionando perfeitamente.\n\n"
            "Equipe Studio Manager."
        )
        msg.attach(MIMEText(body, "plain", "utf-8"))

        if use_ssl:
            smtp = smtplib.SMTP_SSL(server, port, timeout=12)
        else:
            smtp = smtplib.SMTP(server, port, timeout=12)
            if use_tls:
                smtp.starttls()

        if user and password:
            smtp.login(user, password)

        smtp.sendmail(user or to_email, [to_email], msg.as_string())
        smtp.quit()
        return True, f"E-mail de teste enviado com sucesso para {to_email}!"
    except Exception as e:
        return False, f"Falha na comunicação SMTP: {str(e)}"


def send_smtp_email(to_email: str, subject: str, body: str) -> Tuple[bool, str]:
    """Send an email using saved SMTP settings."""
    config = get_smtp_config()
    server = config.get("smtp_server", "").strip()
    port = config.get("smtp_port", 587)
    user = config.get("smtp_user", "").strip()
    password = config.get("smtp_password", "")
    use_tls = config.get("smtp_use_tls", True)
    use_ssl = config.get("smtp_use_ssl", False)
    from_email = config.get("smtp_from", "").strip() or user

    if not server:
        return False, "Servidor SMTP não configurado. Configure as credenciais de e-mail no painel de configurações."

    try:
        msg = MIMEMultipart()
        msg["From"] = f"Studio Manager <{from_email}>"
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain", "utf-8"))

        if use_ssl:
            smtp = smtplib.SMTP_SSL(server, port, timeout=10)
        else:
            smtp = smtplib.SMTP(server, port, timeout=10)
            if use_tls:
                smtp.starttls()

        if user and password:
            smtp.login(user, password)

        smtp.sendmail(from_email, [to_email], msg.as_string())
        smtp.quit()
        return True, "E-mail enviado com sucesso."
    except Exception as e:
        return False, f"Erro ao enviar e-mail: {str(e)}"


def send_recovery_code_email(to_email: str, code: str) -> Tuple[bool, str]:
    """
    Format and send verification code email using the exact required template.
    Never logs or prints the code.
    """
    subject = "Recuperação de senha — Studio Manager"
    body = (
        "Olá!\n\n"
        "Recebemos uma solicitação de recuperação de senha para sua conta.\n\n"
        "Seu código de verificação é:\n\n"
        f"{code}\n\n"
        "Esse código expira em 10 minutos e poderá ser utilizado apenas uma vez.\n\n"
        "Se você não solicitou essa recuperação, ignore este e-mail.\n\n"
        "Equipe Studio Manager."
    )
    return send_smtp_email(to_email, subject, body)

