# Vorlage: kopieren nach config.py und anpassen. config.py kommt nie ins Git (siehe .gitignore).

# ---------------------------------------------------------------------------
# Schule / Erscheinungsbild
# ---------------------------------------------------------------------------
school_name = "Meine Schule"                 # erscheint im Seitentitel, in der Fußzeile und in Mails
school_subtitle = ""                         # z. B. Fachrichtung, nur in der Mail-Signatur
school_logo = "img/logo.svg"                 # Pfad unter static/, z. B. "img/mein-logo.png" (Höhe ca. 44 px)
school_favicon = "favi.png"                  # Pfad unter static/
school_website = ""                          # z. B. "https://www.meine-schule.at" (Mail-Signatur)
contact_email = ""                           # Ansprechstelle bei Problemen (Fußzeile, Hilfeseite, Fehlermeldungen, Mail)
contact_phone = ""                           # Telefon der Ansprechstelle, z. B. "+43 1234 5678" (Fußzeile, Hilfeseite, Mail)
base_url = ""                                # öffentliche Adresse, z. B. "https://praxissuche.meine-schule.at"
mail_signature_lines = [                     # weitere Zeilen der Mail-Signatur (Adresse, Telefon ...)
    # "Musterstraße 1, 1234 Musterort",
]
geocoder_user_agent = "praxissuche"          # Kennung für OpenStreetMap/Nominatim, am besten eigene Domain eintragen

# ---------------------------------------------------------------------------
# Zugang
# ---------------------------------------------------------------------------
# Gemeinsamer Zugangscode für Schüler:innen (wird von der Lehrkraft ausgegeben).
# Ein neuer Code meldet alle angemeldeten Schüler:innen ab. Mit dem Platzhalter startet die App nicht.
schuelerpwd = "bitte-aendern"

# Flask secret key - generieren mit: python3 -c 'import secrets; print(secrets.token_hex(32))'
# Mit dem Platzhalter startet die App nicht. Ein neuer Schlüssel meldet alle ab.
SECRET_KEY = "change_me"

# Sitzungen laufen so viele Stunden nach der Anmeldung ab (Schüler:innen und Verwaltung)
session_hours = 12

# Zwei-Faktor-Anmeldung (TOTP) für den Verwaltungsbereich:
# False = freiwillig (jede:r Admin kann sie unter Verwaltung > Zwei-Faktor-Anmeldung einschalten)
# True  = Pflicht, Admins ohne 2FA müssen sie nach der Anmeldung zuerst einrichten
require_2fa = False

# Nur für lokale Tests ohne HTTPS auf False setzen
SESSION_COOKIE_SECURE = True

# ---------------------------------------------------------------------------
# Datenbank (MariaDB / MySQL)
# ---------------------------------------------------------------------------
db_host = "localhost"
db_user = "praxissuche"
db_password = "bitte-aendern"
db_db = "praxissuche"

# ---------------------------------------------------------------------------
# Mailversand (Benachrichtigung bei neuen Betriebsvorschlägen)
# ---------------------------------------------------------------------------
receiver1 = "praxis@meine-schule.at"         # Empfänger:in der Vorschläge
receiver2 = ""                               # optional zweite Empfänger:in

smtp_host = "smtp.office365.com"
smtp_port = 587
smtp_sender = "praxissuche@meine-schule.at"
smtp_password = "bitte-aendern"

# Versandweg: "smtp" (Anmeldung mit smtp_sender/smtp_password) oder "graph" (Microsoft Graph mit OAuth 2.0).
# Exchange Online schaltet SMTP AUTH mit Passwort ab Ende 2026 standardmäßig ab - siehe MAIL_OAUTH.md.
mail_backend = "smtp"
graph_tenant_id = ""      # Verzeichnis-(Mandanten-)ID
graph_client_id = ""      # Anwendungs-(Client-)ID
graph_client_secret = ""  # geheimer Clientschlüssel (Ablaufdatum vormerken)

# Testing mode
Testing = False
