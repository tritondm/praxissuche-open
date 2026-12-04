"""Zeitbasierte Einmal-Codes (TOTP, RFC 6238) für die optionale Zwei-Faktor-Anmeldung der Verwaltung.

Kompatibel mit allen gängigen Authenticator-Apps (Microsoft/Google Authenticator, Aegis, FreeOTP, 2FAS ...):
SHA-1, 6 Stellen, 30 Sekunden.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

DIGITS = 6
PERIOD = 30
WINDOW = 1  # +-1 Zeitschritt Toleranz für ungenaue Uhren


def new_secret():
    """Neues zufälliges Geheimnis (160 Bit, Base32)."""
    return base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')


def _code_at(secret, step):
    key = base64.b32decode(secret + '=' * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack('>Q', step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** DIGITS)).zfill(DIGITS)


def verify(secret, code, last_step=None, now=None):
    """Prüft einen Code. Gibt den verwendeten Zeitschritt zurück (zum Speichern gegen Wiederverwendung)
    oder None, wenn der Code falsch ist oder schon benutzt wurde."""
    code = ''.join(ch for ch in str(code or '') if ch.isdigit())
    if not secret or len(code) != DIGITS:
        return None
    current = int((now if now is not None else time.time()) // PERIOD)
    for step in range(current - WINDOW, current + WINDOW + 1):
        if last_step is not None and step <= int(last_step):
            continue
        if hmac.compare_digest(_code_at(secret, step), code):
            return step
    return None


def provisioning_uri(secret, account, issuer):
    label = quote('%s:%s' % (issuer, account))
    return 'otpauth://totp/%s?secret=%s&issuer=%s&digits=%d&period=%d' % (
        label, secret, quote(issuer), DIGITS, PERIOD)


def qr_svg(data):
    """QR-Code als SVG-Text (benötigt das Paket 'qrcode'); None, wenn nicht installiert."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    svg = img.to_string(encoding='unicode')
    return svg[svg.index('<svg'):]
