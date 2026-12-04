# -*- coding: utf-8 -*-
"""Mailversand (Benachrichtigung über neue Betriebsanfragen).

Versandweg über `mail_backend` in config.py:
- "smtp" (Standard, auch ohne die Zeile): smtp_host/smtp_port/smtp_sender/smtp_password wie bisher (SMTP AUTH)
- "graph": Microsoft Graph sendMail mit OAuth 2.0 (graph_tenant_id/graph_client_id/graph_client_secret)

Exchange Online schaltet SMTP AUTH mit Passwort ab Ende 2026 standardmäßig ab, siehe MAIL_OAUTH.md.
Zurück auf SMTP jederzeit mit mail_backend = "smtp" (die smtp_*-Werte bleiben stehen).
"""
import base64
import json
import smtplib, ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email.utils import parseaddr
from email import encoders
import config
import os
import pprint

smtppwd = config.smtp_password
smtphost = config.smtp_host
smtpport = config.smtp_port  # Typically, port 587 is used for TLS

GRAPH_TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
GRAPH_SEND_URL = "https://graph.microsoft.com/v1.0/users/{sender}/sendMail"

# App-Token je Prozess, gilt ca. 1 h und wird bis kurz vor Ablauf wiederverwendet
_graph_token = {"value": None, "expires": 0.0}


class MailError(RuntimeError):
    """Versand abgelehnt; der Text landet im Log."""


def mail_backend():
    return (getattr(config, "mail_backend", "smtp") or "smtp").strip().lower()


def _http_error(what, exc):
    try:
        body = exc.read().decode("utf-8", "replace")[:300]
    except OSError:
        body = ""
    return MailError(("%s (HTTP %s) %s" % (what, exc.code, body)).strip())


def _graph_access_token():
    if _graph_token["value"] and time.time() < _graph_token["expires"] - 60:
        return _graph_token["value"]
    tenant = getattr(config, "graph_tenant_id", "")
    client_id = getattr(config, "graph_client_id", "")
    secret = getattr(config, "graph_client_secret", "")
    if not (tenant and client_id and secret):
        raise MailError('mail_backend = "graph", aber graph_tenant_id/graph_client_id/graph_client_secret fehlen in config.py')
    data = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": secret,
        "scope": "https://graph.microsoft.com/.default",
    }).encode()
    req = urllib.request.Request(GRAPH_TOKEN_URL.format(tenant=urllib.parse.quote(tenant)), data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise _http_error("Graph-Token abgelehnt: Mandanten-ID, Client-ID oder Geheimnis falsch/abgelaufen?", exc) from exc
    _graph_token["value"] = payload["access_token"]
    _graph_token["expires"] = time.time() + int(payload.get("expires_in", 3600))
    return _graph_token["value"]


def _send_graph(sender, message):
    """Fertige MIME-Nachricht base64-kodiert an /users/{absender}/sendMail; 202 = angenommen.
    Graph liest die Empfänger aus To/Cc/Bcc im Mailkopf. Die Mail landet zusätzlich in „Gesendete Elemente“."""
    address = parseaddr(sender or "")[1] or sender
    if not address:
        raise MailError("Kein Absender: smtp_sender in config.py setzen")
    req = urllib.request.Request(
        GRAPH_SEND_URL.format(sender=urllib.parse.quote(address)),
        data=base64.b64encode(message.as_bytes()),
        method="POST",
        headers={"Authorization": "Bearer " + _graph_access_token(), "Content-Type": "text/plain"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.status
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            _graph_token["value"] = None  # beim nächsten Versuch neu holen
        hint = ": Mail.Send fehlt oder Postfach für die App nicht freigegeben?" if exc.code == 403 else ""
        raise _http_error("Graph sendMail abgelehnt%s" % hint, exc) from exc
    if status != 202:
        raise MailError("Graph sendMail: unerwartete Antwort HTTP %s" % status)


def send_mail(sender, receiver, text, subject, file1=None, file2=None, file3=None, receiver2=None, receiver3=None, bcc=None, bcc2=None):
    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = receiver
    htmltext = text
    part1 = MIMEText(text, "plain", "utf-8")
    part2 = MIMEText(htmltext, "html", "utf-8")
    # Adressen im Mailkopf mit Komma trennen (";" ist dort ungültig; Graph liest die Empfänger aus dem Kopf)
    cc = [str(r) for r in (receiver2, receiver3) if r]
    if cc:
        message["Cc"] = ", ".join(cc)
    pprint.pprint(message)
    message.attach(part1)
    message.attach(part2)
    # add bcc if available

    for file in [file1, file2, file3]:
        if file:
            with open(file, "rb") as attachment:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(attachment.read())
                encoders.encode_base64(part)
                part.add_header("Content-Disposition", f"attachment; filename= {os.path.basename(file)}")
                message.attach(part)

    context = ssl.create_default_context()
    if config.Testing:
        print('Testing Mode!! send mail to: ' + receiver)
    elif mail_backend() == "graph":
        bccs = [str(b) for b in (bcc, bcc2) if b]
        if bccs:
            message["Bcc"] = ", ".join(bccs)  # bei Graph unsichtbar für die Empfänger, wie bei SMTP
        _send_graph(sender, message)
    elif mail_backend() != "smtp":
        raise MailError('mail_backend = %r unbekannt, erlaubt: "smtp" oder "graph"' % mail_backend())
    else:
        with smtplib.SMTP(smtphost, smtpport) as server:
            server.starttls(context=context)
            try:
                server.login(sender, smtppwd)
            except smtplib.SMTPAuthenticationError as exc:
                # 535 5.7.139 / 5.7.3: SMTP AUTH im Mandanten oder Postfach abgeschaltet
                raise MailError(
                    "SMTP-Anmeldung abgelehnt (%s). Ist SMTP AUTH für %s abgeschaltet? "
                    'Umstellung auf mail_backend = "graph": siehe MAIL_OAUTH.md' % (exc.smtp_code, sender)
                ) from exc
            all_recipients = [receiver]
            if receiver2:
                all_recipients.append(receiver2)
            if receiver3:
                all_recipients.append(receiver3)
            if bcc:
                all_recipients.append(bcc)
            if bcc2:
                all_recipients.append(bcc2)
            server.sendmail(sender, all_recipients, message.as_string())

# generate html bodytext for the mail
def mail_signature_html():
    """Signatur unter jeder Mail - Angaben aus config.py (school_name, school_subtitle, mail_signature_lines,
    contact_email, school_website)."""
    from html import escape
    name = escape(getattr(config, 'school_name', ''))
    sub = escape(getattr(config, 'school_subtitle', ''))
    lines = [escape(l) for l in getattr(config, 'mail_signature_lines', [])]
    if getattr(config, 'contact_phone', ''):
        lines.append(escape(config.contact_phone))
    mail = escape(getattr(config, 'contact_email', ''))
    web = escape(getattr(config, 'school_website', ''))
    parts = []
    if name:
        parts.append("<b><span style='color:#E6320F'>%s</span></b>" % name)
    if sub:
        parts.append("<span style='color:#E6320F'>%s</span>" % sub)
    parts += lines
    if mail:
        parts.append("<a href='mailto:%s'>%s</a>" % (mail, mail))
    if web:
        parts.append("<a href='%s'><span style='color:black'>%s</span></a>" % (web, web.split('://')[-1]))
    if not parts:
        return ''
    return "<p class=MsoNormal><o:p>&nbsp;</o:p></p><p class=MsoNormal>%s</p>" % '<br>'.join(parts)


def generate_html_mail_text(text):
    html = """\
        <html xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns:m="http://schemas.microsoft.com/office/2004/12/omml" xmlns="http://www.w3.org/TR/REC-html40"><head><meta http-equiv=Content-Type content="text/html; charset=iso-8859-1"><meta name=Generator content="Microsoft Word 15 (filtered medium)"><style><!--
        /* Font Definitions */
        @font-face
            {font-family:"Cambria Math";
            panose-1:2 4 5 3 5 4 6 3 2 4;}
        @font-face
            {font-family:Calibri;
            panose-1:2 15 5 2 2 2 4 3 2 4;}
        /* Style Definitions */
        p.MsoNormal, li.MsoNormal, div.MsoNormal
            {margin:0cm;
            margin-bottom:.0001pt;
            font-size:11.0pt;
            font-family:"Calibri",sans-serif;
            mso-fareast-language:EN-US;}
        a:link, span.MsoHyperlink
            {mso-style-priority:99;
            color:#0563C1;
            text-decoration:underline;}
        a:visited, span.MsoHyperlinkFollowed
            {mso-style-priority:99;
            color:#954F72;
            text-decoration:underline;}
        span.E-MailFormatvorlage17
            {mso-style-type:personal-compose;
            font-family:"Calibri",sans-serif;
            color:windowtext;}
        .MsoChpDefault
            {mso-style-type:export-only;
            font-family:"Calibri",sans-serif;
            mso-fareast-language:EN-US;}
        @page WordSection1
            {size:612.0pt 792.0pt;
            margin:70.85pt 70.85pt 2.0cm 70.85pt;}
        div.WordSection1
            {page:WordSection1;}
        --></style><!--[if gte mso 9]><xml>
        <o:shapedefaults v:ext="edit" spidmax="1026" />
        </xml><![endif]--><!--[if gte mso 9]><xml>
        <o:shapelayout v:ext="edit">
        <o:idmap v:ext="edit" data="1" />
        </o:shapelayout></xml><![endif]--></head><body lang=DE link="#0563C1" vlink="#954F72"><div class=WordSection1><p class=MsoNormal><span style='mso-fareast-language:DE'>
        %s
        <o:p></o:p></span></p><p class=MsoNormal><o:p>&nbsp;</o:p></p>%s</div></body></html>    
    """ % (text, mail_signature_html())
    return html


if __name__ == "__main__":
    # Testmail: venv/bin/python mail_handler.py empfaenger@example.org
    import sys

    if len(sys.argv) != 2:
        sys.exit("Aufruf: python mail_handler.py <empfänger>")
    if config.Testing:
        print("Hinweis: Testing = True in config.py, es wird nichts verschickt.")
    try:
        send_mail(sender=config.smtp_sender, receiver=sys.argv[1], subject="Praxissuche: Testmail",
                  text="Testmail von der Praxissuche. Der Mailversand funktioniert.")
    except Exception as exc:  # noqa: BLE001
        sys.exit("Versandweg %s: FEHLER - %s" % (mail_backend(), exc))
    print("Versandweg %s: OK" % mail_backend())
