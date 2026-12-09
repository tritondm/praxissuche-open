# Installation

Diese Anleitung richtet die Praxissuche auf einem eigenen Linux-Server ein. Beschrieben ist **Ubuntu 24.04 / Debian 12**;
andere Distributionen funktionieren genauso, nur die Paketnamen können abweichen.

Am Ende läuft:

```
Browser ──HTTPS──> nginx ──> gunicorn (Praxissuche, Port 8000) ──> MariaDB
```

Zum bloßen Ausprobieren auf dem eigenen Rechner reicht Abschnitt [Lokal ausprobieren](#lokal-ausprobieren).

---

## 1. Voraussetzungen

- Linux-Server oder VM mit 1 CPU, 1 GB RAM und ein paar GB Speicher für hochgeladene Fotos und Berichte
- ein DNS-Name, z. B. `praxissuche.meine-schule.at`, der auf den Server zeigt
- ein Postfach zum Versenden der Benachrichtigungen (SMTP oder Microsoft 365)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-dev build-essential pkg-config \
                    mariadb-server nginx certbot python3-certbot-nginx git
```

## 2. Benutzer und Code

Die Anwendung läuft unter einem eigenen Benutzer ohne Login-Rechte:

```bash
sudo useradd --system --create-home --home-dir /opt/praxissuche --shell /usr/sbin/nologin praxissuche
sudo -u praxissuche git clone <repo-url> /opt/praxissuche/app
cd /opt/praxissuche/app
sudo -u praxissuche python3 -m venv venv
sudo -u praxissuche venv/bin/pip install -r requirements.txt gunicorn
```

Ordner für hochgeladene Fotos und Berichte anlegen:

```bash
sudo -u praxissuche mkdir -p upload/images upload/berichte
```

## 3. Datenbank

```bash
sudo mariadb
```

```sql
CREATE DATABASE praxissuche CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER 'praxissuche'@'localhost' IDENTIFIED BY 'HIER-EIN-LANGES-PASSWORT';
GRANT ALL PRIVILEGES ON praxissuche.* TO 'praxissuche'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

Tabellen und Sparten anlegen:

```bash
sudo mariadb praxissuche < setup/schema.sql
```

Optional vier erfundene Beispielbetriebe zum Ausprobieren (später in der Verwaltung löschen):

```bash
sudo mariadb praxissuche < setup/beispieldaten.sql
```

## 4. Konfiguration

```bash
sudo -u praxissuche cp config_example.py config.py
sudo chmod 640 config.py
sudo -u praxissuche nano config.py
```

Mindestens eintragen:

| Einstellung | Wert |
|---|---|
| `db_password` | das Passwort aus Schritt 3 |
| `SECRET_KEY` | Zufallswert: `python3 -c 'import secrets; print(secrets.token_hex(32))'` |
| `schuelerpwd` | Zugangscode für die Schüler:innen |
| `school_name`, `contact_email`, `contact_phone` | Angaben der Schule |
| `base_url` | z. B. `https://praxissuche.meine-schule.at` |
| `receiver1` | wer bei neuen Betriebsvorschlägen eine Mail bekommt |
| `smtp_*` bzw. `graph_*` | Mailversand, siehe [Mailversand](#8-mailversand) |

**Eigenes Logo:** Datei nach `static/img/` kopieren (PNG oder SVG, ca. 44 px hoch dargestellt) und in `config.py`
eintragen, z. B. `school_logo = "img/mein-logo.png"`. Genauso für `school_favicon`.

## 5. Ersten Admin anlegen

```bash
sudo -u praxissuche venv/bin/python create_admin.py admin Vorname Nachname admin@meine-schule.at
```

Das Passwort wird abgefragt (mindestens 12 Zeichen). Mit demselben Befehl lässt sich ein vergessenes Passwort neu
setzen. Weitere Benutzer legen Admins danach in der Verwaltung unter **Benutzer** an.

## 6. Dienst einrichten (systemd)

`/etc/systemd/system/praxissuche.service`:

```ini
[Unit]
Description=Praxissuche
After=network.target mariadb.service

[Service]
User=praxissuche
Group=praxissuche
WorkingDirectory=/opt/praxissuche/app
ExecStart=/opt/praxissuche/app/venv/bin/gunicorn -w 4 --bind 127.0.0.1:8000 --timeout 300 app:app
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now praxissuche
sudo systemctl status praxissuche
curl -I http://127.0.0.1:8000/          # erwartet: HTTP/1.1 200 OK
```

## 7. Webserver und HTTPS (nginx)

`/etc/nginx/sites-available/praxissuche`:

```nginx
server {
    listen 80;
    server_name praxissuche.meine-schule.at;

    client_max_body_size 40M;      # Fotos und Berichte, passend zur Grenze in app.py

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/praxissuche /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d praxissuche.meine-schule.at
```

Wichtig: `X-Forwarded-For` muss **nginx selbst** setzen (wie oben mit `$remote_addr`). Die Sperre nach zu vielen
Fehlversuchen beim Login richtet sich nach dieser Adresse.

Die Praxissuche ist jetzt unter `https://praxissuche.meine-schule.at` erreichbar:
Schüler:innen melden sich auf der Startseite mit dem Zugangscode an, Lehrkräfte unter `/admin`.

## 8. Mailversand

Bei neuen Betriebsvorschlägen geht eine Mail an `receiver1` (und `receiver2`).

- **SMTP** (`mail_backend = "smtp"`): `smtp_host`, `smtp_port`, `smtp_sender`, `smtp_password` eintragen.
- **Microsoft 365** (`mail_backend = "graph"`): Exchange Online schaltet die Anmeldung per SMTP-Passwort ab Ende 2026
  standardmäßig ab. Dann den Versand über Microsoft Graph mit OAuth 2.0 einrichten, siehe [MAIL_OAUTH.md](MAIL_OAUTH.md).

Testmail:

```bash
sudo -u praxissuche venv/bin/python mail_handler.py ihre.adresse@meine-schule.at
```

## 9. Zwei-Faktor-Anmeldung

Jede:r Admin kann unter **Verwaltung → Zwei-Faktor-Anmeldung** eine Authenticator-App verbinden (Microsoft oder
Google Authenticator, Aegis, 2FAS, FreeOTP …). Danach wird bei der Anmeldung zusätzlich ein 6-stelliger Code abgefragt.

- **Verpflichtend für alle:** in `config.py` `require_2fa = True` setzen und den Dienst neu starten. Admins ohne
  2FA werden nach der Anmeldung zuerst zur Einrichtung geführt.
- **Handy verloren:** Ein:e andere:r Admin öffnet **Benutzer → bearbeiten → Zwei-Faktor-Anmeldung zurücksetzen**.
  Gibt es nur einen Admin, setzt man die 2FA direkt in der Datenbank zurück:
  `UPDATE users SET totp_secret=NULL, totp_last_step=NULL WHERE username='admin';`
- Die Uhrzeit des Servers muss stimmen (NTP), sonst passen die Codes nicht: `timedatectl` sollte
  `System clock synchronized: yes` zeigen.

## 10. Backups

Zu sichern sind **die Datenbank**, der Ordner **`upload/`** und die **`config.py`**. Beispiel für eine tägliche Sicherung
mit 30 Tagen Aufbewahrung, `/etc/cron.daily/praxissuche-backup`:

```bash
#!/bin/sh
set -e
B=/var/backups/praxissuche
mkdir -p $B && chmod 700 $B
D=$(date +%F)
mysqldump --single-transaction praxissuche | gzip > $B/db-$D.sql.gz
tar -czf $B/upload-$D.tgz -C /opt/praxissuche/app upload config.py
find $B -type f -mtime +30 -delete
```

```bash
sudo chmod 755 /etc/cron.daily/praxissuche-backup
```

Die Sicherungen zusätzlich auf einen anderen Rechner kopieren. Eine Sicherung auf demselben Server schützt nicht vor
dem Ausfall des Servers.

## 11. Updates

```bash
cd /opt/praxissuche/app
sudo -u praxissuche git pull --ff-only
sudo -u praxissuche venv/bin/pip install -r requirements.txt
sudo systemctl restart praxissuche
```

Vorher ein Backup machen und die Hinweise zur neuen Version lesen. Wenn ein Update die Datenbank ändert, liegt ein
Skript in `setup/` bei, zum Beispiel:

| Skript | Wann |
|---|---|
| `setup/update_2fa.sql` | Installationen von vor Dezember 2026: Spalten für die Zwei-Faktor-Anmeldung |
| `setup/update_bildvorschlag.sql` | Installationen von vor Dezember 2026: Fotos aus Berichten erst nach Freigabe anzeigen |

```bash
sudo mariadb praxissuche < setup/update_2fa.sql
sudo mariadb praxissuche < setup/update_bildvorschlag.sql
```

Nach diesem Update sind alle einmal abgemeldet (die Sitzungen haben ein neues Format).

## Lokal ausprobieren

Ohne nginx und HTTPS, nur auf dem eigenen Rechner:

```bash
git clone <repo-url> praxissuche && cd praxissuche
python3 -m venv venv && venv/bin/pip install -r requirements.txt
mkdir -p upload/images upload/berichte
# Datenbank wie in Schritt 3 anlegen, dann:
mariadb praxissuche < setup/schema.sql
mariadb praxissuche < setup/beispieldaten.sql
cp config_example.py config.py
```

In `config.py` die Datenbank eintragen und **`SESSION_COOKIE_SECURE = False`** setzen. Ohne HTTPS funktioniert die
Anmeldung sonst nicht.

```bash
venv/bin/python create_admin.py admin Test Admin admin@example.org
venv/bin/flask run --debug
```

Dann <http://127.0.0.1:5000> öffnen: Zugangscode = `schuelerpwd` aus der `config.py`, Verwaltung unter `/admin`.

## Fehlersuche

| Problem | Lösung |
|---|---|
| Seite zeigt „502 Bad Gateway“ | Dienst läuft nicht: `sudo systemctl status praxissuche`, `sudo journalctl -u praxissuche -n 50` |
| Anmeldung klappt, aber man landet wieder auf der Anmeldeseite | ohne HTTPS: `SESSION_COOKIE_SECURE = False` (nur lokal!); mit HTTPS: `X-Forwarded-Proto` in nginx prüfen |
| „Zu viele fehlgeschlagene Anmeldeversuche“ | 15 Minuten warten. Steht in nginx kein `X-Forwarded-For`, zählen alle Nutzer:innen als eine Adresse |
| Upload bricht ab („413 Request Entity Too Large“) | `client_max_body_size 40M;` in nginx |
| Upload-Fehler „No such file or directory“ | Ordner `upload/images` und `upload/berichte` fehlen (Schritt 2) |
| Betriebe erscheinen nicht auf der Karte | Adresse unvollständig oder Nominatim kurz nicht erreichbar: Betrieb in der Verwaltung öffnen, Adresse, PLZ und Land prüfen und speichern |
| 2FA-Code wird immer abgelehnt | Uhrzeit von Server und Handy prüfen (siehe Abschnitt 9) |
| Keine Mail bei neuen Vorschlägen | Testmail aus Abschnitt 8 senden, Fehlermeldung beachten, bei Microsoft 365 [MAIL_OAUTH.md](MAIL_OAUTH.md) |
