# coding: utf8
"""Import von Betrieben aus einer CSV- oder Excel-Datei (XLSX).

Dieses Modul liest und prueft die Datei nur; es schreibt nichts in die Datenbank.
Ergebnis ist eine Liste von Zeilen mit den erkannten Werten, Fehlern und Hinweisen,
die in der Vorschau angezeigt und danach von app.py importiert wird.
"""

import csv
import io
import re
import unicodedata

MAX_ROWS = 2000

# Spalten der Importdatei: (Feld in der Tabelle betrieb, Spaltenname in der Vorlage, Pflicht, Beschreibung, Beispiel)
COLUMNS = [
    ('name', 'Name', True, 'Hofname oder Firmenname', 'Biohof Sonnleiten'),
    ('ort', 'Ort', True, 'Ort bzw. Gemeinde', 'Strass im Zillertal'),
    ('land', 'Land', True, 'Land auf Deutsch, wie in der Länderliste (z.B. Österreich, Deutschland, Schweiz)', 'Österreich'),
    ('inhaber_v', 'Vorname', False, 'Vorname der Inhaberin / des Inhabers', 'Maria'),
    ('inhaber_n', 'Nachname', False, 'Nachname der Inhaberin / des Inhabers', 'Huber'),
    ('tel', 'Telefon', False, 'Telefonnummer, am besten mit Vorwahl (+43 …)', '+43 650 1234567'),
    ('email', 'E-Mail', False, 'E-Mail-Adresse des Betriebs', 'info@sonnleiten.at'),
    ('url', 'Homepage', False, 'Webseite des Betriebs', 'https://www.sonnleiten.at'),
    ('adresse', 'Adresse', False, 'Straße und Hausnummer', 'Dorf 33a'),
    ('plz', 'PLZ', False, 'Postleitzahl', '6261'),
    ('region', 'Region', False, 'Region bzw. Bundesland', 'Tirol'),
    ('betriebsform', 'Betriebsform', False, 'z.B. Haupterwerb, Nebenerwerb', 'Haupterwerb'),
    ('betriebsarten', 'Betriebsarten', False,
     'Eine oder mehrere Betriebsarten, getrennt mit Komma oder senkrechtem Strich (|). '
     'Die Namen müssen den Betriebsarten in der Verwaltung entsprechen.', 'Milchviehbetrieb, Bio-Landbau'),
    ('lat', 'Breitengrad', False, 'Koordinate (z.B. 47.3936). Leer lassen: wird automatisch aus der Adresse ermittelt.', ''),
    ('lng', 'Längengrad', False, 'Koordinate (z.B. 11.8203). Nur zusammen mit dem Breitengrad.', ''),
]

FIELDS = [c[0] for c in COLUMNS]
REQUIRED = [c[0] for c in COLUMNS if c[2]]
LABELS = {c[0]: c[1] for c in COLUMNS}

# Maximale Laengen laut Datenbankschema
MAX_LEN = {f: 255 for f in FIELDS}
MAX_LEN.update({'adresse': 217, 'lat': 100, 'lng': 100})

# Weitere erlaubte Spaltenueberschriften (werden normalisiert verglichen)
ALIASES = {
    'name': ['name', 'betrieb', 'betriebsname', 'hofname', 'firma', 'hofnamefirma', 'firmenname'],
    'ort': ['ort', 'gemeinde', 'stadt', 'city', 'wohnort'],
    'land': ['land', 'staat', 'country'],
    'inhaber_v': ['vorname', 'inhabervorname', 'vornameinhaber', 'vornameinhaberin', 'vornameinhaberinnen'],
    'inhaber_n': ['nachname', 'inhabernachname', 'nachnameinhaber', 'nachnameinhaberin', 'familienname', 'inhaber', 'inhaberin'],
    'tel': ['telefon', 'tel', 'telefonnummer', 'handy', 'mobil', 'phone'],
    'email': ['email', 'mail', 'emailadresse'],
    'url': ['homepage', 'webseite', 'website', 'url', 'internet', 'web'],
    'adresse': ['adresse', 'strasse', 'straße', 'anschrift', 'strassehausnummer'],
    'plz': ['plz', 'postleitzahl', 'zip'],
    'region': ['region', 'bundesland', 'kanton', 'regionbundesland', 'provinz'],
    'betriebsform': ['betriebsform'],
    'betriebsarten': ['betriebsarten', 'betriebsart', 'sparte', 'sparten', 'kategorie', 'kategorien'],
    'lat': ['breitengrad', 'lat', 'latitude', 'breite'],
    'lng': ['laengengrad', 'längengrad', 'lng', 'lon', 'longitude', 'laenge', 'länge'],
}


class ImportFileError(Exception):
    """Die Datei kann gar nicht gelesen werden (falsches Format, keine Kopfzeile ...)."""


def _norm(text):
    """Vergleichswert: klein, ohne Akzente/Umlaute-Unterschiede, ohne Leer- und Satzzeichen."""
    text = str(text or '').strip().lower()
    text = text.replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue').replace('ß', 'ss')
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]', '', text)


_HEADER_MAP = {}
for _field, _names in ALIASES.items():
    for _n in _names + [LABELS[_field]]:
        _HEADER_MAP[_norm(_n)] = _field


def _cell(value):
    """Zellwert als bereinigter Text (Excel liefert Zahlen als int/float)."""
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r'\s+', ' ', str(value)).strip()


# ---------------------------------------------------------------------------
# Datei lesen
# ---------------------------------------------------------------------------

def _read_csv(data):
    for enc in ('utf-8-sig', 'cp1252'):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ImportFileError("Die Datei konnte nicht gelesen werden. Bitte als CSV (UTF-8) speichern.")
    sample = text[:5000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=';,\t')
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ';' if sample.count(';') >= sample.count(',') else ','
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def _read_xlsx(data):
    try:
        import openpyxl
    except ImportError:
        raise ImportFileError("Excel-Import ist auf dem Server nicht verfügbar (Paket openpyxl fehlt). "
                              "Bitte die Datei als CSV speichern oder openpyxl installieren.")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise ImportFileError("Die Excel-Datei konnte nicht geöffnet werden. Ist sie beschädigt oder kennwortgeschützt?")
    try:
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def read_rows(filename, data):
    """Liest die Datei und gibt (Kopfzeile, [(Zeilennummer, Zellen), ...]) zurueck."""
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext == 'csv' or ext == 'txt':
        raw = _read_csv(data)
    elif ext in ('xlsx', 'xlsm'):
        raw = _read_xlsx(data)
    elif ext == 'xls':
        raise ImportFileError("Das alte Excel-Format .xls wird nicht unterstützt. "
                              "Bitte in Excel „Speichern unter“ → „Excel-Arbeitsmappe (.xlsx)“ wählen.")
    else:
        raise ImportFileError("Bitte eine Datei im Format .xlsx oder .csv hochladen.")

    rows = [(i, [_cell(c) for c in r]) for i, r in enumerate(raw, start=1)]
    rows = [(i, r) for i, r in rows if any(r)]
    if not rows:
        raise ImportFileError("Die Datei ist leer.")
    header_line, header = rows[0]
    return header, rows[1:]


def map_header(header):
    """Ordnet die Spalten den Feldern zu. Gibt (index->feld, unbekannte Spalten, fehlende Pflichtspalten)."""
    mapping, unknown, seen = {}, [], set()
    for idx, title in enumerate(header):
        if not title:
            continue
        field = _HEADER_MAP.get(_norm(title))
        if field and field not in seen:
            mapping[idx] = field
            seen.add(field)
        else:
            unknown.append(title)
    missing = [LABELS[f] for f in REQUIRED if f not in seen]
    return mapping, unknown, missing


# ---------------------------------------------------------------------------
# Pruefen
# ---------------------------------------------------------------------------

def _parse_coord(value, limit):
    value = value.replace(',', '.').strip()
    try:
        number = float(value)
    except ValueError:
        return None
    return number if -limit <= number <= limit else None


def split_arten(value):
    return [a.strip() for a in re.split(r'[,;|\n]', value or '') if a.strip()]


def validate(header, rows, countries, betriebsarten, existing, create_arten=False):
    """Prueft alle Zeilen.

    countries:     Liste der erlaubten Laendernamen
    betriebsarten: {id: name} der vorhandenen Betriebsarten
    existing:      Menge von (name, ort) bereits vorhandener Betriebe, normalisiert mit _norm
    create_arten:  unbekannte Betriebsarten neu anlegen statt ignorieren

    Gibt ein dict mit 'rows', 'unknown_columns', 'new_arten' und Zaehlern zurueck.
    Wirft ImportFileError, wenn Pflichtspalten fehlen oder die Datei zu gross ist.
    """
    mapping, unknown, missing = map_header(header)
    if missing:
        raise ImportFileError("In der Kopfzeile fehlen die Pflichtspalten: %s. Erkannt wurden: %s."
                              % (', '.join(missing), ', '.join(h for h in header if h) or 'keine Spalten'))
    if not rows:
        raise ImportFileError("Die Datei enthält nur die Kopfzeile, aber keine Betriebe.")
    if len(rows) > MAX_ROWS:
        raise ImportFileError("Die Datei enthält %d Zeilen. Bitte höchstens %d Betriebe auf einmal importieren."
                              % (len(rows), MAX_ROWS))

    country_map = {_norm(c): c for c in countries}
    art_map = {_norm(name): (aid, name) for aid, name in betriebsarten.items()}
    seen = set(existing)
    new_arten = {}
    result = []

    example = {c[0]: c[4] for c in COLUMNS}

    for line, cells in rows:
        data = {f: '' for f in FIELDS}
        for idx, field in mapping.items():
            if idx < len(cells):
                data[field] = cells[idx]
        errors, warnings = [], []

        if _norm(data['name']) == _norm(example['name']) and _norm(data['ort']) == _norm(example['ort']):
            errors.append("Beispielzeile aus der Vorlage – wird übersprungen")

        for f in REQUIRED:
            if not data[f]:
                errors.append("%s fehlt" % LABELS[f])
        for f in FIELDS:
            if f != 'betriebsarten' and len(data[f]) > MAX_LEN[f]:
                errors.append("%s ist zu lang (max. %d Zeichen)" % (LABELS[f], MAX_LEN[f]))

        if data['land']:
            canonical = country_map.get(_norm(data['land']))
            if canonical:
                data['land'] = canonical
            else:
                warnings.append("Land „%s“ steht nicht in der Länderliste – Schreibweise prüfen" % data['land'])

        if re.fullmatch(r'[1-9]\d{6,}', data['tel']):
            warnings.append("Telefon „%s“ ohne + oder führende 0 – Excel hat die Nummer vermutlich als Zahl "
                            "gespeichert (Spalte als Text formatieren)" % data['tel'])

        if data['email'] and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', data['email']):
            warnings.append("E-Mail „%s“ sieht ungültig aus" % data['email'])

        if data['url'] and not data['url'].lower().startswith(('http://', 'https://')):
            if ' ' in data['url'] or '.' not in data['url']:
                warnings.append("Homepage „%s“ sieht ungültig aus" % data['url'])
            else:
                data['url'] = 'https://' + data['url']

        # Koordinaten: nur verwenden, wenn beide gueltig sind
        lat = lng = None
        if data['lat'] or data['lng']:
            lat = _parse_coord(data['lat'], 90)
            lng = _parse_coord(data['lng'], 180)
            if lat is None or lng is None:
                warnings.append("Koordinaten ungültig – werden aus der Adresse ermittelt")
                lat = lng = None
        data['lat'] = '' if lat is None else str(lat)
        data['lng'] = '' if lng is None else str(lng)

        art_ids, art_names = [], []
        for name in split_arten(data['betriebsarten']):
            hit = art_map.get(_norm(name))
            if hit:
                if hit[0] not in art_ids:
                    art_ids.append(hit[0])
                    art_names.append(hit[1])
            elif create_arten:
                new_arten.setdefault(_norm(name), name)
                if name not in art_names:
                    art_names.append(name)
            else:
                warnings.append("Betriebsart „%s“ gibt es nicht – wird ignoriert" % name)

        key = (_norm(data['name']), _norm(data['ort']))
        if not errors and key in seen:
            errors.append("Betrieb gibt es schon (gleicher Name und Ort) – wird übersprungen")
        elif not errors:
            seen.add(key)

        result.append({
            'line': line,
            'data': data,
            'art_ids': art_ids,
            'art_names': art_names,
            'errors': errors,
            'warnings': warnings,
        })

    ok = [r for r in result if not r['errors']]
    return {
        'rows': result,
        'unknown_columns': unknown,
        'new_arten': sorted(new_arten.values(), key=str.lower),
        'count_ok': len(ok),
        'count_error': len(result) - len(ok),
        'count_warning': sum(1 for r in ok if r['warnings']),
    }


# ---------------------------------------------------------------------------
# Vorlagen
# ---------------------------------------------------------------------------

def template_csv():
    out = io.StringIO()
    w = csv.writer(out, delimiter=';', lineterminator='\r\n')
    w.writerow([c[1] for c in COLUMNS])
    w.writerow([c[4] for c in COLUMNS])
    # BOM, damit Excel die Umlaute richtig anzeigt
    return ('﻿' + out.getvalue()).encode('utf-8')


def template_xlsx():
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.comments import Comment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Betriebe'
    bold = Font(bold=True)
    req_fill = PatternFill('solid', fgColor='FFE4B5')
    opt_fill = PatternFill('solid', fgColor='E8F0F7')
    for col, (field, label, required, desc, example) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col, value=label)
        cell.font = bold
        cell.fill = req_fill if required else opt_fill
        cell.comment = Comment(('Pflichtfeld. ' if required else 'Optional. ') + desc, 'Praxissuche')
        ws.cell(row=2, column=col, value=example)
        ws.column_dimensions[cell.column_letter].width = max(14, len(label) + 4, min(len(example) + 2, 32))
    # PLZ und Telefon als Text, damit fuehrende Nullen / + erhalten bleiben
    for field in ('plz', 'tel'):
        letter = ws.cell(row=1, column=FIELDS.index(field) + 1).column_letter
        for r in range(2, 1001):
            ws['%s%d' % (letter, r)].number_format = '@'
    ws.freeze_panes = 'A2'

    info = wb.create_sheet('Anleitung')
    info.column_dimensions['A'].width = 18
    info.column_dimensions['B'].width = 12
    info.column_dimensions['C'].width = 90
    info.append(['Import von Betrieben – Anleitung'])
    info['A1'].font = Font(bold=True, size=14)
    info.append([])
    for text in (
        'Nur das erste Tabellenblatt („Betriebe“) wird importiert. Dieses Blatt „Anleitung“ wird ignoriert.',
        'Zeile 1 enthält die Spaltennamen. Die Reihenfolge der Spalten ist egal, nicht benötigte optionale Spalten dürfen fehlen.',
        'Ab Zeile 2 steht pro Zeile ein Betrieb. Die Beispielzeile bitte überschreiben oder löschen.',
        'Betriebe mit gleichem Namen und Ort, die es schon gibt, werden übersprungen.',
        'Importierte Betriebe sind sofort freigeschaltet und in der Suche sichtbar.',
    ):
        info.append(['', '', text])
    info.append([])
    info.append(['Spalte', 'Pflicht?', 'Beschreibung'])
    for c in info[info.max_row]:
        c.font = bold
    for field, label, required, desc, example in COLUMNS:
        info.append([label, 'Pflicht' if required else 'optional', desc])
        info.cell(row=info.max_row, column=2).fill = req_fill if required else opt_fill
    for row in info.iter_rows():
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical='top')

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
