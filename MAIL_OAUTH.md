# Mailversand: SMTP AUTH oder Microsoft Graph (OAuth 2.0)

**Stand 23.11.2026, vorbereitet, noch nicht umgestellt.** Die Praxissuche schickt bei jeder neuen Betriebsanfrage
eine Mail an `receiver1` (Kopie an `receiver2`), Absender `smtp_sender`. Der Versandweg wird in `config.py` mit
`mail_backend` gewählt und lässt sich **jederzeit umschalten**:

| `mail_backend` | Versand | braucht |
|---|---|---|
| `"smtp"` (Standard, auch wenn die Zeile fehlt) | `smtp.office365.com:587` mit `smtp_sender` + `smtp_password` (SMTP AUTH), wie bisher | `smtp_host`, `smtp_port`, `smtp_sender`, `smtp_password` |
| `"graph"` | Microsoft Graph `sendMail` über HTTPS, App-Anmeldung mit OAuth 2.0 | `graph_tenant_id`, `graph_client_id`, `graph_client_secret`, `smtp_sender` |

## Warum

Exchange Online schaltet SMTP AUTH mit Passwort (Basic Authentication) ab:

| Wann | Was |
|---|---|
| bis Dezember 2026 | unverändert |
| **Ende Dezember 2026** | für bestehende Mandanten **standardmäßig aus**; Admins können es wieder einschalten |
| 2. Hälfte 2027 | Microsoft nennt das endgültige Abschaltdatum, danach geht es nicht mehr |

Quelle: [Microsoft Exchange Team Blog](https://techcommunity.microsoft.com/blog/exchange/updated-exchange-online-smtp-auth-basic-authentication-deprecation-timeline/4489835)
(27.01.2026).

Ist SMTP AUTH aus, kommt keine Benachrichtigung mehr. Die Anfrage selbst wird trotzdem gespeichert und steht unter
`/list_requests`. Im Log steht dann
`Mailversand fehlgeschlagen: SMTP-Anmeldung abgelehnt (535). Ist SMTP AUTH für … abgeschaltet?`.

## Übergangslösung (ohne Umstellung)

Die IT schaltet SMTP AUTH **nur für das Absender-Postfach** wieder ein:

```powershell
Set-CASMailbox -Identity <smtp_sender> -SmtpClientAuthenticationDisabled $false
```

## Dauerhafte Lösung: Microsoft Graph

### Was die IT einrichtet

1. **Entra ID → App-Registrierungen → Neue Registrierung**, z. B. „Praxissuche Mailversand“. Einzelmandant, keine
   Umleitungs-URI.
2. **API-Berechtigungen → Microsoft Graph → Anwendungsberechtigungen → `Mail.Send`**, dann
   **Administratorzustimmung erteilen**.
3. **Zertifikate & Geheimnisse → Neuer geheimer Clientschlüssel**, z. B. 24 Monate. Den *Wert* notieren, nicht die ID.
4. **Die App auf das Absender-Postfach beschränken.** Ohne diesen Schritt dürfte sie im Namen *jedes* Postfachs senden.
   „RBAC for Applications“ (Exchange Online PowerShell):

   ```powershell
   New-ManagementScope -Name "Praxissuche Mail" -RecipientRestrictionFilter "PrimarySmtpAddress -eq '<smtp_sender>'"
   New-ServicePrincipal -AppId <client-id> -ObjectId <objekt-id der Unternehmensanwendung> -DisplayName "Praxissuche"
   New-ManagementRoleAssignment -App <client-id> -Role "Application Mail.Send" -CustomResourceScope "Praxissuche Mail"
   ```

   Dann die Freigabe aus Schritt 2 wieder entfernen, sonst gilt sie weiter für alle Postfächer. Alternativ:
   `New-ApplicationAccessPolicy -AccessRight RestrictAccess` mit einer Sicherheitsgruppe, die nur dieses Postfach enthält.
5. **Sicher** übermitteln: Verzeichnis-(Mandanten-)ID, Anwendungs-(Client-)ID, geheimer Clientschlüssel samt Ablaufdatum.

Befehle und Berechtigungsnamen bitte gegen die aktuelle Microsoft-Doku prüfen. Dieselbe Einrichtung gibt es auch für
KulturenGut, das Ladesäulen-Backend, Boxenstopp und milchinfo; eine eigene App je Anwendung lässt sich getrennt sperren.

### Umstellen (`config.py` auf dem Server)

```python
mail_backend = "graph"
graph_tenant_id = "<Verzeichnis-ID>"
graph_client_id = "<Anwendungs-ID>"
graph_client_secret = "<geheimer Clientschlüssel>"
```

`smtp_sender` bleibt der Absender; die übrigen `smtp_*`-Werte stehen lassen. Danach im Projektordner auf dem Server:

```bash
venv/bin/python mail_handler.py <empfänger>   # Ausgabe: Versandweg graph: OK
```

(Mit `Testing = True` wird nichts verschickt.) Dann die App neu starten, damit sie `config.py` neu liest.

Fehlermeldungen:

- `Graph-Token abgelehnt (HTTP 400/401)`: Mandanten-ID, Client-ID oder Geheimnis falsch bzw. abgelaufen.
- `Graph sendMail abgelehnt: Mail.Send fehlt … (HTTP 403)`: Berechtigung oder Zustimmung fehlt, oder `smtp_sender`
  ist nicht im erlaubten Bereich (Schritt 4).

Die Mails landen bei Graph zusätzlich in „Gesendete Elemente“ des Postfachs.

### Zurück auf SMTP

```python
mail_backend = "smtp"
```

App neu starten, fertig. Die `graph_*`-Zeilen dürfen stehen bleiben.

**Ablauf des Geheimnisses:** Ist der Clientschlüssel abgelaufen, schlägt der Versand fehl (HTTP 401). Ablaufdatum im
Kalender vormerken und rechtzeitig ein neues Geheimnis eintragen.
