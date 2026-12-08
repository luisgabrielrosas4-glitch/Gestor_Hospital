"""Envío opcional de correos de confirmación.

Solo envía si se definieron las variables de entorno del servidor de correo
(ver README). Sin ellas, el aviso queda guardado en el sistema y no se envía nada.
"""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage


def enviar(destinatario: str, asunto: str, mensaje: str) -> str:
    """Devuelve 'enviado', 'fallido' o 'no_configurado'. Nunca lanza excepciones."""
    host = os.environ.get('MEDAGENDA_SMTP_HOST', '').strip()
    remitente = os.environ.get('MEDAGENDA_SMTP_FROM', '').strip()
    if not host or not remitente or not destinatario:
        return 'no_configurado'
    usuario = os.environ.get('MEDAGENDA_SMTP_USER', '')
    contrasena = os.environ.get('MEDAGENDA_SMTP_PASSWORD', '')
    try:
        puerto = int(os.environ.get('MEDAGENDA_SMTP_PORT', '465'))
    except ValueError:
        return 'fallido'

    correo = EmailMessage()
    correo['Subject'] = asunto
    correo['From'] = remitente
    correo['To'] = destinatario
    correo.set_content(mensaje)
    contexto = ssl.create_default_context()
    try:
        if puerto == 465:  # SSL desde el inicio
            with smtplib.SMTP_SSL(host, puerto, timeout=8, context=contexto) as smtp:
                if usuario:
                    smtp.login(usuario, contrasena)
                smtp.send_message(correo)
        else:  # normalmente 587: conexión normal que se cifra con STARTTLS
            with smtplib.SMTP(host, puerto, timeout=8) as smtp:
                smtp.starttls(context=contexto)
                if usuario:
                    smtp.login(usuario, contrasena)
                smtp.send_message(correo)
        return 'enviado'
    except (OSError, smtplib.SMTPException) as exc:
        print('Correo no enviado:', type(exc).__name__)
        return 'fallido'
