# Praxissuche

Webplattform, über die Schüler:innen einen **geprüften Betrieb für ihr Pflichtpraktikum** finden – im In- und Ausland.
Entwickelt und seit 2021 im Einsatz an der HBLFA Tirol; frei nutzbar für jede Schule mit Pflichtpraktikum.

- **Suche** nach Land, Betriebsart (Sparte), Region, Name, mit **Karte** (OpenStreetMap)
- **Erfahrungsberichte** von Schüler:innen für Schüler:innen, mit Fotos und Dokumenten
- **Betriebe vorschlagen**: Schüler:innen schlagen neue Betriebe vor, die Schule prüft und schaltet frei
- **Verwaltung** für Lehrkräfte: Betriebe, Berichte, Sparten, Benutzer, Änderungsprotokoll
- **Zwei-Faktor-Anmeldung (TOTP)** für die Verwaltung, optional oder verpflichtend
- Anmeldung für Schüler:innen mit gemeinsamem **Zugangscode**, ohne persönliche Konten
- am Computer und am Handy, Hilfeseite mit Screenshots

## Voraussetzungen

- Python 3.10 oder neuer
- MariaDB 10.5+ oder MySQL 8
- ein Webserver als Reverse Proxy mit HTTPS (z. B. nginx) und ein WSGI-Server (z. B. gunicorn)

## Installation

```bash
git clone <repo-url> praxissuche && cd praxissuche
python3 -m venv venv
venv/bin/pip install -r requirements.txt gunicorn
```

**Datenbank anlegen**

```sql
CREATE DATABASE praxissuche CHARACTER SET utf8mb4;
CREATE USER 'praxissuche'@'localhost' IDENTIFIED BY 'ein-sicheres-passwort';
GRANT ALL PRIVILEGES ON praxissuche.* TO 'praxissuche'@'localhost';
```

```bash
mariadb praxissuche < setup/schema.sql
mariadb praxissuche < setup/beispieldaten.sql   # optional: 4 erfundene Betriebe zum Ausprobieren
```

**Konfigurieren**

```bash
cp config_example.py config.py
```

In `config.py` mindestens Datenbank-Zugang, `SECRET_KEY`, `schuelerpwd` (Zugangscode) und die Angaben zur Schule eintragen.

**Ersten Admin anlegen** (Passwort wird abgefragt)

```bash
venv/bin/python create_admin.py admin Vorname Nachname admin@meine-schule.at
```

**Starten**

```bash
venv/bin/gunicorn -w 3 -b 127.0.0.1:8000 app:app     # Betrieb hinter nginx
venv/bin/flask run --debug                           # lokal zum Ausprobieren (SESSION_COOKIE_SECURE = False)
```

Schüler:innen melden sich auf der Startseite mit dem Zugangscode an, Lehrkräfte unter `/admin`.

## An die eigene Schule anpassen

Alles Schulspezifische steht in `config.py` – Code muss dafür nicht geändert werden:

| Einstellung | Wofür |
|---|---|
| `school_name`, `school_subtitle` | Seitentitel, Fußzeile, Mail-Signatur |
| `school_logo` | eigenes Logo unter `static/`, z. B. `img/mein-logo.png` (ca. 44 px hoch) |
| `school_favicon` | Symbol im Browser-Tab |
| `contact_email`, `contact_phone` | Ansprechstelle in Fußzeile, Hilfeseite, Fehlermeldungen und Mails |
| `school_website`, `mail_signature_lines` | weitere Zeilen der Mail-Signatur (Adresse ...) |
| `base_url` | öffentliche Adresse, für Links in Benachrichtigungs-Mails |
| `receiver1`, `receiver2` | wer bei neuen Betriebsvorschlägen eine Mail bekommt |
| `require_2fa` | Zwei-Faktor-Anmeldung für alle Admins vorschreiben |

Die Sparten (Betriebsarten) sind in `setup/schema.sql` vorbelegt und lassen sich in der Verwaltung ändern.
Die Screenshots der Hilfeseite (`static/img/hilfe/`) zeigen das Erscheinungsbild der HBLFA Tirol mit erfundenen Daten
und können durch eigene ersetzt werden.

## Zwei-Faktor-Anmeldung

Jede:r Admin kann unter **Verwaltung → Zwei-Faktor-Anmeldung** eine Authenticator-App verbinden
(Microsoft/Google Authenticator, Aegis, 2FAS ...). Danach wird bei der Anmeldung zusätzlich ein 6-stelliger Code abgefragt.
Geht das Handy verloren, setzt ein:e andere:r Admin die 2FA unter **Benutzer → bearbeiten** zurück.
Mit `require_2fa = True` müssen alle Admins sie einrichten.

Bestehende Installationen ergänzen die nötigen Spalten mit `mariadb praxissuche < setup/update_2fa.sql`.

## Mailversand

Bei neuen Betriebsvorschlägen geht eine Mail an `receiver1`/`receiver2` – wahlweise über SMTP oder Microsoft Graph
(OAuth 2.0), siehe [MAIL_OAUTH.md](MAIL_OAUTH.md). Testmail: `venv/bin/python mail_handler.py <empfänger>`.

## Datenschutz

Die Plattform speichert Kontaktdaten der Betriebe sowie Namen und E-Mail-Adressen der Schüler:innen, die einen Bericht
schreiben. Betriebe nur mit deren Einverständnis aufnehmen, den Zugangscode regelmäßig wechseln und die Datenschutz-
informationen der Schule entsprechend ergänzen.

## Technik

Python/Flask, MariaDB, Bootstrap 5, Leaflet + OpenStreetMap, Geokodierung über Nominatim (max. 1 Anfrage/Sekunde).

## Lizenz

BSD 2-Clause, siehe [LICENSE](LICENSE).
