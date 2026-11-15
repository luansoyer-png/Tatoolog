import re
import urllib.parse
import webbrowser
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl


def format_whatsapp_number(raw_phone: str) -> str:
    """
    Format phone number to standard international WhatsApp format: 55DDDNUMERO.
    Returns cleaned digits or empty string if invalid.
    """
    if not raw_phone:
        return ""

    # Remove all non-digit characters
    digits = re.sub(r"\D", "", raw_phone)
    if not digits:
        return ""

    # If starts with '0', strip leading zero
    if digits.startswith("0"):
        digits = digits[1:]

    # Brazilian phone rules:
    # 10 digits: DDD + 8 digits (e.g. 2188887777) -> 552188887777
    # 11 digits: DDD + 9 digits (e.g. 21999998888) -> 5521999998888
    # 12 digits: 55 + DDD + 8 digits -> 552188887777
    # 13 digits: 55 + DDD + 9 digits -> 5521999998888
    if len(digits) in (10, 11):
        digits = "55" + digits
    elif len(digits) in (12, 13) and digits.startswith("55"):
        pass  # already properly formatted
    elif len(digits) < 10 or len(digits) > 13:
        # Invalid phone length
        return ""

    return digits


def get_whatsapp_url(phone: str, message: str = "") -> str:
    """Generate wa.me link with optional pre-filled encoded message."""
    formatted = format_whatsapp_number(phone)
    if not formatted:
        return ""
    base_url = f"https://wa.me/{formatted}"
    if message:
        encoded_msg = urllib.parse.quote(message)
        return f"{base_url}?text={encoded_msg}"
    return base_url


def open_whatsapp_chat(parent, phone: str, client_name: str = "", message: str = "") -> bool:
    """
    Open WhatsApp chat in default browser or desktop application.
    Shows informative warning if phone is missing or invalid.
    """
    if not phone or not phone.strip():
        QMessageBox.warning(
            parent, "Telefone Não Cadastrado",
            f"O cliente {client_name or ''} não possui telefone ou WhatsApp cadastrado.\n"
            "Por favor, atualize o cadastro do cliente com um número válido."
        )
        return False

    formatted = format_whatsapp_number(phone)
    if not formatted:
        QMessageBox.warning(
            parent, "Telefone Inválido",
            f"O número cadastrado '{phone}' é inválido para envio via WhatsApp.\n\n"
            "Certifique-se de que o número contém DDD e telefone com 10 ou 11 dígitos "
            "(Ex: (21) 99999-8888)."
        )
        return False

    url = get_whatsapp_url(phone, message)
    try:
        # Use QDesktopServices or webbrowser
        qurl = QUrl(url)
        if not QDesktopServices.openUrl(qurl):
            webbrowser.open(url)
        return True
    except Exception as e:
        QMessageBox.critical(parent, "Erro ao Abrir WhatsApp", f"Não foi possível abrir o navegador: {e}")
        return False


def get_birthday_message(client_name: str) -> str:
    """Standard festive birthday greeting message for studio clients."""
    first_name = client_name.split()[0] if client_name else "Cliente"
    return (
        f"Olá, {first_name}! 🎉 A equipe do nosso estúdio deseja a você um feliz aniversário, "
        f"muita saúde e muitas realizações! Esperamos que seu dia seja incrível. "
        f"Será sempre um prazer receber você em nosso estúdio!"
    )


def get_birthday_message_url(phone: str, client_name: str) -> str:
    """Generate wa.me link with pre-filled birthday greeting message."""
    msg = get_birthday_message(client_name)
    return get_whatsapp_url(phone, msg)


def open_whatsapp_birthday_message(parent, phone: str, client_name: str) -> bool:
    """Open WhatsApp with customized birthday greeting message."""
    msg = get_birthday_message(client_name)
    return open_whatsapp_chat(parent, phone, client_name, message=msg)


