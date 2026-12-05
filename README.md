# Praxissuche

**Die geprüfte Plattform, über die Schüler:innen einen seriösen Betrieb für ihr Pflichtpraktikum finden, im In- und Ausland.**

Entwickelt an der HBLFA Tirol und dort seit 2021 jedes Schuljahr im Einsatz. Die Plattform ist frei nutzbar für jede
Schule mit Pflichtpraktikum.

![Suche mit Filtern (Demodaten)](static/img/hilfe/00-uebersicht-desktop.webp)

## Worum es geht

Viele Schüler:innen verbringen ihr Pflichtpraktikum mehrere Wochen weit weg von zu Hause, oft noch minderjährig.
Schüler:innen und Eltern wollen vor allem eines: einen **seriösen, verlässlichen Praxisplatz**. Eine allgemeine
Jobbörse kann das nicht garantieren.

Die Praxissuche verbindet zwei Dinge:

- **Geprüfte Auswahl:** Neue Betriebe erscheinen erst, wenn die Schule sie geprüft und freigeschaltet hat.
  Betriebe mit Missständen werden entfernt.
- **Gemeinsames Erfahrungswissen:** Nach dem Praktikum schreiben die Schüler:innen einen Bericht für die
  nächsten Jahrgänge. So geht das Wissen nicht mehr verloren, und es wächst mit jedem Jahr.

An der HBLFA Tirol sind das derzeit 784 Betriebe in 19 Ländern und 811 Erfahrungsberichte (Stand Dezember 2026).

## Funktionen

**Für Schüler:innen**
- Suche nach Land, Betriebsart (Sparte), Region und Name, mit Filtern und Freitextsuche
- Karte aller Betriebe (OpenStreetMap), Listen- und Kartenansicht
- Detailseite mit Kontakt, Fotos und Erfahrungsberichten
- eigenen Bericht schreiben, mit Dokument und Fotos
- neue Betriebe vorschlagen
- Anmeldung mit einem gemeinsamen Zugangscode, ohne persönliche Konten
- am Computer und am Handy, mit Hilfeseite und Screenshots

**Für Lehrkräfte (Verwaltung)**
- Betriebe anlegen, bearbeiten, löschen; Vorschläge prüfen und freischalten
- viele Betriebe auf einmal aus einer Excel- oder CSV-Datei importieren, mit Vorlage und Vorschau vor dem Speichern
- Mail-Benachrichtigung bei neuen Vorschlägen (SMTP oder Microsoft Graph mit OAuth 2.0)
- Berichte, Sparten und Benutzer verwalten
- Änderungsprotokoll (Audit-Log) aller Aktionen
- automatische Verortung der Adressen auf der Karte
- **Zwei-Faktor-Anmeldung (TOTP)** mit jeder Authenticator-App, freiwillig oder verpflichtend
- Schutz gegen das Durchprobieren von Passwörtern und Codes

**Für die Schule**
- Logo, Name, Kontakt-E-Mail und -Telefon und die Mail-Signatur werden in der Konfiguration eingestellt,
  ohne Codeänderung
- keine Lizenzkosten, läuft auf eigener Infrastruktur, die Daten bleiben an der Schule

## Schnellstart

```bash
python3 -m venv venv && venv/bin/pip install -r requirements.txt
mkdir -p upload/images upload/berichte
mariadb praxissuche < setup/schema.sql
mariadb praxissuche < setup/beispieldaten.sql      # optional: erfundene Beispielbetriebe
cp config_example.py config.py                    # Datenbank, Zugangscode, Schule eintragen
venv/bin/python create_admin.py admin Vorname Nachname admin@meine-schule.at
venv/bin/flask run
```

Die vollständige Anleitung für einen Server (Datenbank, nginx, HTTPS, systemd, Backups, Updates) steht in
**[INSTALL.md](INSTALL.md)**.

## An die eigene Schule anpassen

Alles Schulspezifische steht in `config.py`:

| Einstellung | Wofür |
|---|---|
| `school_name`, `school_subtitle` | Seitentitel, Fußzeile, Mail-Signatur |
| `school_logo`, `school_favicon` | eigenes Logo und Browser-Symbol unter `static/` |
| `contact_email`, `contact_phone` | Ansprechstelle in Fußzeile, Hilfeseite, Fehlermeldungen und Mails |
| `school_website`, `mail_signature_lines` | weitere Zeilen der Mail-Signatur |
| `base_url` | öffentliche Adresse, für Links in Mails |
| `receiver1`, `receiver2` | wer bei neuen Betriebsvorschlägen benachrichtigt wird |
| `schuelerpwd` | Zugangscode für Schüler:innen |
| `require_2fa` | Zwei-Faktor-Anmeldung für alle Admins vorschreiben |

Die Sparten sind in `setup/schema.sql` vorbelegt und lassen sich in der Verwaltung ändern.
Die Screenshots der Hilfeseite (`static/img/hilfe/`) zeigen das Erscheinungsbild der HBLFA Tirol mit erfundenen
Daten. Sie können durch eigene ersetzt werden.

## Projektaufbau

```
app.py             Webanwendung (Flask): Seiten, Formulare, Anmeldung
db_handler.py      Datenbankzugriff, Geokodierung
mail_handler.py    Mailversand (SMTP oder Microsoft Graph)
totp.py            Zwei-Faktor-Codes (RFC 6238)
helper.py          Hilfsfunktionen, Upload-Einstellungen
create_admin.py    ersten Admin anlegen / Passwort neu setzen
config_example.py  Vorlage für config.py
setup/             Datenbankschema, Beispieldaten, Update-Skripte
templates/         Seiten (Jinja2)
static/            CSS, JavaScript, Bootstrap, Leaflet, Bilder
```

## Technik

Python 3 mit Flask, MariaDB oder MySQL, Bootstrap 5, Leaflet mit OpenStreetMap, Geokodierung über Nominatim.
Im Betrieb läuft die Anwendung mit gunicorn hinter nginx.

## Datenschutz

Die Plattform speichert Kontaktdaten der Betriebe sowie Namen und E-Mail-Adressen der Schüler:innen, die einen
Bericht schreiben. Bitte Betriebe nur mit deren Einverständnis aufnehmen, den Zugangscode regelmäßig wechseln und die
Datenschutzinformation der Schule entsprechend ergänzen.

## Mitmachen

Fehler, Ideen und Verbesserungen sind willkommen, gern als Issue oder Pull Request. Wenn Ihre Schule die
Praxissuche einsetzt, freuen wir uns über eine kurze Nachricht.

## Lizenz

Copyright © 2021–2026 Andreas Kraxner

Lizenziert unter der **European Union Public Licence (EUPL) v1.2**, siehe [LICENSE](LICENSE).
Die EUPL ist die Open-Source-Lizenz der Europäischen Union für Software der öffentlichen Verwaltung. Sie gibt es in
allen Amtssprachen der EU, die deutsche Fassung finden Sie bei der
[Europäischen Kommission](https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12).
Wer die Praxissuche verändert und weitergibt oder als Online-Dienst für andere betreibt, muss den geänderten
Quellcode ebenfalls unter der EUPL zur Verfügung stellen.

Mitgelieferte Bibliotheken (Bootstrap, Leaflet …) stehen unter ihren eigenen Lizenzen, siehe
[THIRD-PARTY.md](THIRD-PARTY.md).
