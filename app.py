#!/usr/bin/env python3
# coding: utf8

import hashlib
import hmac
import json
import os
import re
import tempfile
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from functools import wraps
from urllib.parse import urlparse
from uuid import uuid4

from flask import (Flask, render_template, redirect, request, session, send_from_directory,
                   flash, url_for, abort, jsonify, Response, g)
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect, CSRFError
from wtforms import StringField, PasswordField, SelectField, SelectMultipleField
from wtforms.fields import TextAreaField
from wtforms.validators import InputRequired, Optional, Length, EqualTo
from werkzeug.security import check_password_hash
from PIL import Image

import betrieb_import
import config
import db_handler
import helper
import totp
from mail_handler import send_mail


# Die Vorlage config_example.py ist öffentlich. Mit ihren Platzhaltern könnte jede:r Sitzungs-Cookies
# fälschen (SECRET_KEY) bzw. sich als Schüler:in anmelden (schuelerpwd) - dann startet die App nicht.
_PLACEHOLDERS = {'', 'change_me', 'bitte-aendern'}
if str(getattr(config, 'SECRET_KEY', '')).strip() in _PLACEHOLDERS or len(str(config.SECRET_KEY)) < 16:
    raise SystemExit("config.py: SECRET_KEY fehlt oder ist der Platzhalter. Neu erzeugen mit: "
                     "python3 -c 'import secrets; print(secrets.token_hex(32))'")
if str(getattr(config, 'schuelerpwd', '')).strip() in _PLACEHOLDERS:
    raise SystemExit("config.py: schuelerpwd (Zugangscode für Schüler:innen) ist leer oder der Platzhalter.")

app = Flask(__name__)

app.config['SECRET_KEY'] = config.SECRET_KEY
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = getattr(config, 'SESSION_COOKIE_SECURE', True)
app.config['UPLOAD_FOLDER'] = helper.UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 40 * 1024 * 1024  # wie nginx client_max_body_size
csrf = CSRFProtect(app)

MAX_IMAGES = 5

# Sitzungen laufen nach dieser Zeit ab der Anmeldung ab, egal ob die Seite benutzt wird.
SESSION_HOURS = float(getattr(config, 'session_hours', 12))
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=SESSION_HOURS)

# Schulspezifische Angaben - alle in config.py anpassbar (Vorlage: config_example.py)
SITE = {
    'school_name': getattr(config, 'school_name', 'Meine Schule'),
    'school_subtitle': getattr(config, 'school_subtitle', ''),
    'logo': getattr(config, 'school_logo', 'img/logo.svg'),
    'favicon': getattr(config, 'school_favicon', 'favi.png'),
    'contact_email': getattr(config, 'contact_email', ''),
    'contact_phone': getattr(config, 'contact_phone', ''),
    'base_url': getattr(config, 'base_url', '').rstrip('/'),
}

# Login-Bremse: max. Fehlversuche pro IP in 15 Minuten.
# Schueler-Login hoeher, da die ganze Schule ueber eine IP (NAT) kommt.
MAX_FAILED_ADMIN_LOGINS = 10
MAX_FAILED_STUDENT_LOGINS = 40
REQUIRE_2FA = bool(getattr(config, 'require_2fa', False))  # True: alle Admins müssen 2FA einrichten
TOTP_LOGIN_TIMEOUT = 300  # Sekunden zwischen Passwort und Code
LOGIN_BLOCK_MESSAGE = "Zu viele fehlgeschlagene Anmeldeversuche. Bitte in 15 Minuten erneut versuchen."

# Laenderliste (deutsch) fuer Betrieb anlegen/aendern.
COUNTRY_CHOICES_DE = [
    ('Afghanistan', 'Afghanistan'), ('Aegypten', 'Aegypten'), ('Albanien', 'Albanien'), ('Algerien', 'Algerien'),
    ('Andorra', 'Andorra'), ('Angola', 'Angola'), ('Antigua und Barbuda', 'Antigua und Barbuda'),
    ('Aequatorialguinea', 'Aequatorialguinea'), ('Argentinien', 'Argentinien'), ('Armenien', 'Armenien'),
    ('Aserbaidschan', 'Aserbaidschan'), ('Aethiopien', 'Aethiopien'), ('Australien', 'Australien'),
    ('Bahamas', 'Bahamas'), ('Bahrain', 'Bahrain'), ('Bangladesch', 'Bangladesch'), ('Barbados', 'Barbados'),
    ('Belgien', 'Belgien'), ('Belize', 'Belize'), ('Benin', 'Benin'), ('Bhutan', 'Bhutan'),
    ('Bolivien', 'Bolivien'), ('Bosnien und Herzegowina', 'Bosnien und Herzegowina'), ('Botsuana', 'Botsuana'),
    ('Brasilien', 'Brasilien'), ('Brunei', 'Brunei'), ('Bulgarien', 'Bulgarien'), ('Burkina Faso', 'Burkina Faso'),
    ('Burundi', 'Burundi'), ('Chile', 'Chile'), ('China', 'China'), ('Costa Rica', 'Costa Rica'),
    ('Dänemark', 'Dänemark'), ('Deutschland', 'Deutschland'), ('Dominica', 'Dominica'),
    ('Dominikanische Republik', 'Dominikanische Republik'), ('Dschibuti', 'Dschibuti'), ('Ecuador', 'Ecuador'),
    ('El Salvador', 'El Salvador'), ('Eritrea', 'Eritrea'), ('Estland', 'Estland'), ('Eswatini', 'Eswatini'),
    ('Fidschi', 'Fidschi'), ('Finnland', 'Finnland'), ('Frankreich', 'Frankreich'), ('Gabun', 'Gabun'),
    ('Gambia', 'Gambia'), ('Georgien', 'Georgien'), ('Ghana', 'Ghana'), ('Grenada', 'Grenada'),
    ('Griechenland', 'Griechenland'), ('Grossbritannien', 'Grossbritannien'), ('Guatemala', 'Guatemala'),
    ('Guinea', 'Guinea'), ('Guinea-Bissau', 'Guinea-Bissau'), ('Guyana', 'Guyana'), ('Haiti', 'Haiti'), ('Holland', 'Holland'),
    ('Honduras', 'Honduras'), ('Indien', 'Indien'), ('Indonesien', 'Indonesien'), ('Irak', 'Irak'),
    ('Iran', 'Iran'), ('Irland', 'Irland'), ('Island', 'Island'), ('Israel', 'Israel'), ('Italien', 'Italien'),
    ('Jamaika', 'Jamaika'), ('Japan', 'Japan'), ('Jemen', 'Jemen'), ('Jordanien', 'Jordanien'),
    ('Kambodscha', 'Kambodscha'), ('Kamerun', 'Kamerun'), ('Kanada', 'Kanada'), ('Kap Verde', 'Kap Verde'),
    ('Kasachstan', 'Kasachstan'), ('Katar', 'Katar'), ('Kenia', 'Kenia'), ('Kirgisistan', 'Kirgisistan'),
    ('Kiribati', 'Kiribati'), ('Kolumbien', 'Kolumbien'), ('Komoren', 'Komoren'), ('Kongo', 'Kongo'),
    ('Kongo, Demokratische Republik', 'Kongo, Demokratische Republik'), ('Kosovo', 'Kosovo'), ('Kroatien', 'Kroatien'),
    ('Kuba', 'Kuba'), ('Kuwait', 'Kuwait'), ('Laos', 'Laos'), ('Lesotho', 'Lesotho'), ('Lettland', 'Lettland'),
    ('Libanon', 'Libanon'), ('Liberia', 'Liberia'), ('Libyen', 'Libyen'), ('Liechtenstein', 'Liechtenstein'),
    ('Litauen', 'Litauen'), ('Luxemburg', 'Luxemburg'), ('Madagaskar', 'Madagaskar'), ('Malawi', 'Malawi'),
    ('Malaysia', 'Malaysia'), ('Malediven', 'Malediven'), ('Mali', 'Mali'), ('Malta', 'Malta'),
    ('Marokko', 'Marokko'), ('Marshallinseln', 'Marshallinseln'), ('Mauretanien', 'Mauretanien'),
    ('Mauritius', 'Mauritius'), ('Mexiko', 'Mexiko'), ('Mikronesien', 'Mikronesien'), ('Moldau', 'Moldau'),
    ('Monaco', 'Monaco'), ('Mongolei', 'Mongolei'), ('Montenegro', 'Montenegro'), ('Mosambik', 'Mosambik'),
    ('Myanmar', 'Myanmar'), ('Namibia', 'Namibia'), ('Nauru', 'Nauru'), ('Nepal', 'Nepal'),
    ('Neuseeland', 'Neuseeland'), ('Nicaragua', 'Nicaragua'), ('Niger', 'Niger'),
    ('Nigeria', 'Nigeria'), ('Nordkorea', 'Nordkorea'), ('Nordmazedonien', 'Nordmazedonien'), ('Norwegen', 'Norwegen'),
    ('Oman', 'Oman'), ('Österreich', 'Österreich'), ('Pakistan', 'Pakistan'), ('Palau', 'Palau'),
    ('Palaestina', 'Palaestina'), ('Panama', 'Panama'), ('Papua-Neuguinea', 'Papua-Neuguinea'), ('Paraguay', 'Paraguay'),
    ('Peru', 'Peru'), ('Philippinen', 'Philippinen'), ('Polen', 'Polen'), ('Portugal', 'Portugal'),
    ('Ruanda', 'Ruanda'), ('Rumaenien', 'Rumaenien'), ('Russland', 'Russland'), ('Salomonen', 'Salomonen'),
    ('Sambia', 'Sambia'), ('Samoa', 'Samoa'), ('San Marino', 'San Marino'),
    ('Sao Tome und Principe', 'Sao Tome und Principe'), ('Saudi-Arabien', 'Saudi-Arabien'), ('Schweden', 'Schweden'),
    ('Schweiz', 'Schweiz'), ('Senegal', 'Senegal'), ('Serbien', 'Serbien'), ('Seychellen', 'Seychellen'),
    ('Sierra Leone', 'Sierra Leone'), ('Simbabwe', 'Simbabwe'), ('Singapur', 'Singapur'), ('Slowakei', 'Slowakei'),
    ('Slowenien', 'Slowenien'), ('Somalia', 'Somalia'), ('Spanien', 'Spanien'), ('Sri Lanka', 'Sri Lanka'),
    ('St. Kitts und Nevis', 'St. Kitts und Nevis'), ('St. Lucia', 'St. Lucia'),
    ('St. Vincent und die Grenadinen', 'St. Vincent und die Grenadinen'), ('Sudan', 'Sudan'), ('Suedafrika', 'Suedafrika'),
    ('Suedkorea', 'Suedkorea'), ('Suedsudan', 'Suedsudan'), ('Suriname', 'Suriname'), ('Syrien', 'Syrien'),
    ('Tadschikistan', 'Tadschikistan'), ('Taiwan', 'Taiwan'), ('Tansania', 'Tansania'), ('Thailand', 'Thailand'),
    ('Timor-Leste', 'Timor-Leste'), ('Togo', 'Togo'), ('Tonga', 'Tonga'), ('Trinidad und Tobago', 'Trinidad und Tobago'),
    ('Tschad', 'Tschad'), ('Tschechien', 'Tschechien'), ('Tunesien', 'Tunesien'), ('Tuerkei', 'Tuerkei'),
    ('Turkmenistan', 'Turkmenistan'), ('Tuvalu', 'Tuvalu'), ('Uganda', 'Uganda'), ('Ukraine', 'Ukraine'),
    ('Ungarn', 'Ungarn'), ('Uruguay', 'Uruguay'), ('USA', 'USA'), ('Usbekistan', 'Usbekistan'), ('Vanuatu', 'Vanuatu'),
    ('Vatikanstadt', 'Vatikanstadt'), ('Venezuela', 'Venezuela'), ('Vereinigte Arabische Emirate', 'Vereinigte Arabische Emirate'),
    ('Vietnam', 'Vietnam'), ('Weissrussland', 'Weissrussland'),
    ('Zentralafrikanische Republik', 'Zentralafrikanische Republik'), ('Zypern', 'Zypern')
]

def get_country_choices_de():
    # Oesterreich immer als erste Option.
    return [('Österreich', 'Österreich')] + [
        country for country in COUNTRY_CHOICES_DE if country[0] != 'Österreich'
    ]


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------

def client_ip():
    if request.headers.getlist("X-Forwarded-For"):
        return request.headers.getlist("X-Forwarded-For")[0]
    return request.remote_addr


def _fingerprint(value):
    """Kurzer Prüfwert (nicht umkehrbar). Das Sitzungs-Cookie ist nur signiert, nicht verschlüsselt:
    darin steht daher nie der Zugangscode oder ein Passwort-Hash selbst."""
    return hmac.new(str(config.SECRET_KEY).encode(), str(value).encode(), hashlib.sha256).hexdigest()[:24]


def _session_fresh():
    return time.time() - session.get('login_ts', 0) < SESSION_HOURS * 3600


def _admin_session_valid():
    """Admin-Sitzung nur gültig, solange der Benutzer existiert, Admin ist und sein Passwort nicht
    geändert wurde (Passwort ändern meldet also alle anderen Geräte ab)."""
    if not (session.get('isadmin') and session.get('username') and _session_fresh()):
        return False
    try:
        user = db_handler.Database().get_session_user(session['username'])
    except Exception as e:
        print("Sitzungsprüfung fehlgeschlagen: %s" % e)
        return False
    return bool(user and user['isadmin'] and
                hmac.compare_digest(session.get('pw_fp', ''), _fingerprint(user['password'])))


def is_admin():
    if 'admin_ok' not in g:
        g.admin_ok = _admin_session_valid()
    return g.admin_ok


def is_student():
    # Admins duerfen alles sehen, was Schueler sehen.
    # Ein neuer Zugangscode in config.py meldet alle Schüler:innen ab.
    if session.get('guestcode') and _session_fresh() and \
            hmac.compare_digest(session.get('code_fp', ''), _fingerprint(config.schuelerpwd)):
        return True
    return is_admin()


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_admin():
            return redirect(url_for('admin', next=request.path))
        if session.get('must_setup_2fa') and request.endpoint not in ('konto_2fa', 'logout'):
            flash("Bitte richten Sie zuerst die Zwei-Faktor-Anmeldung ein.", "warning")
            return redirect(url_for('konto_2fa'))
        return view(*args, **kwargs)
    return wrapper


def student_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_student():
            return redirect(url_for('slogin'))
        return view(*args, **kwargs)
    return wrapper


def safe_next(target, default):
    """Nur relative Pfade der eigenen Seite als Weiterleitungsziel zulassen."""
    if target and target.startswith('/') and not target.startswith('//') and '\\' not in target:
        return target
    return default


def _timestamp_name(ext):
    return f"{datetime.now().strftime('%Y%m-%d%H-%M%S-')}{uuid4()}.{ext}"


def save_images(files, subdir='images'):
    """Speichert hochgeladene Bilder (max. MAX_IMAGES) und gibt die Dateinamen zurueck."""
    names = []
    target_dir = os.path.join(app.config['UPLOAD_FOLDER'], subdir)
    for f in files:
        if len(names) >= MAX_IMAGES:
            break
        if not (f and f.filename and helper.allowed_file(f.filename)):
            continue
        name = _timestamp_name(f.filename.rsplit('.', 1)[1].lower())
        path = os.path.join(target_dir, name)
        f.save(path)
        try:
            with Image.open(path) as im:
                im.verify()
        except Exception:
            os.remove(path)
            continue
        names.append(name)
    if names:
        try:
            with Image.open(os.path.join(target_dir, names[0])) as im:
                im = im.convert('RGB')
                im.thumbnail((136, 136))
                im.save(os.path.join(target_dir, names[0].rsplit('.', 1)[0] + "-thumbnail.jpg"), "JPEG")
        except Exception as e:
            print("Thumbnail fehlgeschlagen: %s" % e)
    return names


def uploaded_image_files():
    """Bilder aus dem Mehrfach-Upload 'bilder' sowie den alten Feldern bild1..bild5."""
    files = request.files.getlist('bilder')
    files += [request.files.get('bild%d' % i) for i in range(1, MAX_IMAGES + 1)]
    return [f for f in files if f and f.filename]


def save_document(f):
    """Speichert eine Berichtsdatei. Gibt (dateiname, fehler) zurück; ohne Datei ('', None)."""
    if not (f and f.filename):
        return '', None
    if not helper.allowed_file_bericht(f.filename):
        return '', "Als Datei sind nur PDF und Word (DOC, DOCX) erlaubt."
    name = _timestamp_name(f.filename.rsplit('.', 1)[1].lower())
    path = os.path.join(app.config['UPLOAD_FOLDER'], 'berichte', name)
    f.save(path)
    try:
        problem = helper.check_document(path)
    except Exception as e:
        print("Dokumentprüfung fehlgeschlagen: %s" % e)
        problem = helper.DOC_REJECT % "Die Datei konnte nicht geprüft werden."
    if problem:
        os.remove(path)
        return '', problem
    return name, None


def betrieb_images(betrieb):
    return [betrieb.get('bild%d' % i) for i in range(1, MAX_IMAGES + 1) if betrieb.get('bild%d' % i)]


def set_images(target, names):
    names = (list(names) + [''] * MAX_IMAGES)[:MAX_IMAGES]
    for i, name in enumerate(names, start=1):
        setattr(target, 'bild%d' % i, name)


def arten_by_betrieb():
    dbh = db_handler.Database()
    arten = {a['id']: a['betriebsart'] for a in dbh.list_betrieb_arten()}
    result = defaultdict(list)
    for row in dbh.get_all_betrieb_betriebart():
        if row['betriebsart_id'] in arten:
            result[row['betrieb_id']].append(arten[row['betriebsart_id']])
    for v in result.values():
        v.sort(key=str.lower)
    return result


def betriebsart_choices():
    return [(int(r['id']), str(r['betriebsart'])) for r in db_handler.Database().list_betriebsart()]


# ---------------------------------------------------------------------------
# Template-Helfer
# ---------------------------------------------------------------------------

@app.after_request
def security_headers(resp):
    # Browser sollen hochgeladene Dateien nicht als etwas anderes (z. B. HTML) deuten
    resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
    return resp


@app.template_filter('safe_url')
def safe_url_filter(url):
    """Nur http(s)-Links ausgeben (verhindert javascript:-Links)."""
    url = (url or '').strip()
    if not url:
        return ''
    if url.lower().startswith(('http://', 'https://')):
        return url
    if ':' not in url and '.' in url and ' ' not in url:
        return 'https://' + url
    return ''


@app.template_filter('datum')
def datum_filter(value, fmt='%d.%m.%Y'):
    if not value:
        return ''
    if isinstance(value, str):
        try:
            value = datetime.strptime(value[:19], '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return value
    return value.strftime(fmt)


@app.template_filter('monat')
def monat_filter(value):
    """'2025-06' -> '06/2025'"""
    if not value or len(str(value)) < 7:
        return ''
    value = str(value)
    return value[5:7] + '/' + value[0:4]


@app.context_processor
def inject_globals():
    data = {'is_admin': is_admin(), 'is_student': is_student(), 'nav_request_count': 0, 'nav_bilder_count': 0,
            'site': SITE}
    if is_admin():
        try:
            dbh = db_handler.Database()
            data['nav_request_count'] = dbh.count_requests()
            data['nav_bilder_count'] = dbh.count_pending_bilder()
        except Exception as e:
            print("count_requests fehlgeschlagen: %s" % e)
    return data


def referrer_path(default):
    """Pfad der vorherigen Seite (nur eigene Seite)."""
    ref = urlparse(request.referrer or '')
    if ref.netloc and ref.netloc != request.host:
        return default
    return safe_next(ref.path + ('?' + ref.query if ref.query else ''), default)


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    flash("Die Sitzung ist abgelaufen. Bitte nochmals versuchen.", "warning")
    return redirect(referrer_path(url_for('slogin')))


@app.errorhandler(404)
def not_found(e):
    return render_template('message.html', title="Nicht gefunden",
                           message="Diese Seite gibt es nicht (mehr).", survey='error',
                           okbacklink=url_for('suche') if is_student() else url_for('slogin')), 404


@app.errorhandler(413)
def too_large(e):
    flash("Die Dateien sind zu gross (max. 40 MB insgesamt). Bitte kleinere Bilder verwenden.", "danger")
    return redirect(referrer_path(url_for('slogin')))


# ---------------------------------------------------------------------------
# Formulare
# ---------------------------------------------------------------------------

def _strip(value):
    return value.strip() if isinstance(value, str) else value


class BaseForm(FlaskForm):
    """Entfernt Leerzeichen am Anfang/Ende aller Text-Eingaben (nicht bei Passwoertern)."""
    class Meta:
        def bind_field(self, form, unbound_field, options):
            filters = list(unbound_field.kwargs.get('filters', []))
            if issubclass(unbound_field.field_class, StringField) and \
                    not issubclass(unbound_field.field_class, PasswordField):
                filters.insert(0, _strip)
            return unbound_field.bind(form=form, filters=filters, **options)


class LoginForm(FlaskForm):
    username = StringField('Benutzername', [InputRequired()])
    password = PasswordField('Passwort', [InputRequired()])


class TotpForm(FlaskForm):
    code = StringField('Code', [InputRequired(), Length(min=6, max=7)])


class LoginFormSearch(FlaskForm):
    password = PasswordField('Zugangscode', [InputRequired()])


class AddUser(BaseForm):
    username = StringField('Benutzername', [InputRequired(), Length(max=64)])
    password = PasswordField('Passwort', [InputRequired(), Length(min=8, message='Mindestens 8 Zeichen'),
                                          EqualTo('confirm', message='Die Passwörter stimmen nicht überein')])
    confirm = PasswordField('Passwort wiederholen')
    firstname = StringField('Vorname', [InputRequired()])
    lastname = StringField('Nachname', [InputRequired()])
    email = StringField('E-Mail', [InputRequired()])


class ChangeUser(AddUser):
    username = StringField('Benutzername')  # nicht aenderbar, wird nicht mitgesendet
    password = PasswordField('Neues Passwort', [Optional(), Length(min=8, message='Mindestens 8 Zeichen'),
                                                EqualTo('confirm', message='Die Passwörter stimmen nicht überein')])


class AddBetriebsart(BaseForm):
    betriebsart = StringField('Betriebsart', [InputRequired(), Length(max=255)],
                              render_kw={"placeholder": 'z.B. Milchviehbetrieb'})


class AddBetrieb(BaseForm):
    name = StringField('Hofname / Firma', [InputRequired()], render_kw={"placeholder": 'Hofname/Firma'})
    inhaber_v = StringField('Vorname Inhaber:in', [Optional()], render_kw={"placeholder": 'Vorname'})
    inhaber_n = StringField('Nachname Inhaber:in', [Optional()], render_kw={"placeholder": 'Nachname'})
    tel = StringField('Telefon', [Optional()], render_kw={"placeholder": '+43 650 224 4445'})
    email = StringField('E-Mail', [Optional()], render_kw={"placeholder": 'max@betrieb.com'})
    url = StringField('Homepage', [Optional()], render_kw={"placeholder": 'https://betrieb.com'})
    adresse = StringField('Adresse', [Optional()], render_kw={"placeholder": 'Dorf 33a'})
    plz = StringField('PLZ', [Optional()], render_kw={"placeholder": '6200'})
    ort = StringField('Ort', [InputRequired()], render_kw={"placeholder": 'Strass'})
    land = SelectField('Land', [InputRequired()], choices=[])
    region = StringField('Region / Bundesland', [Optional()], render_kw={"placeholder": 'Tirol'})
    betriebsform = StringField('Betriebsform', [Optional()])
    betriebsart = SelectMultipleField('Betriebsarten', coerce=int, choices=[], validate_choice=False)
    bild1 = bild2 = bild3 = bild4 = bild5 = ''


class RequestBetrieb(BaseForm):
    name = StringField('Hofname / Firma', [InputRequired()], render_kw={"placeholder": 'Hofname/Firma'})
    inhaber_v = StringField('Vorname Inhaber:in', [InputRequired()], render_kw={"placeholder": 'Vorname'})
    inhaber_n = StringField('Nachname Inhaber:in', [InputRequired()], render_kw={"placeholder": 'Nachname'})
    tel = StringField('Telefon', [InputRequired()], render_kw={"placeholder": '+43 650 224 4445'})
    email = StringField('E-Mail', [InputRequired()], render_kw={"placeholder": 'max@betrieb.com'})
    url = StringField('Homepage (optional)', [Optional()], render_kw={"placeholder": 'https://betrieb.com'})
    adresse = StringField('Adresse', [InputRequired()], render_kw={"placeholder": 'Dorf 33a'})
    plz = StringField('PLZ', [InputRequired()], render_kw={"placeholder": '6200'})
    ort = StringField('Ort', [InputRequired()], render_kw={"placeholder": 'Strass'})
    land = SelectField('Land', [InputRequired()], choices=[])
    region = StringField('Region / Bundesland (optional)', [Optional()], render_kw={"placeholder": 'Tirol'})
    betriebsart = SelectMultipleField('Betriebsarten', [InputRequired(message='Bitte mindestens eine Betriebsart wählen')],
                                      coerce=int, choices=[], validate_choice=False)


class AddBericht(BaseForm):
    bericht = TextAreaField('Kurzbeschreibung', [InputRequired()], render_kw={"rows": 8})
    vorname = StringField('Vorname', [InputRequired()], render_kw={"placeholder": 'Vorname'})
    nachname = StringField('Nachname', [InputRequired()], render_kw={"placeholder": 'Nachname'})
    email = StringField('E-Mail', [InputRequired()], render_kw={"placeholder": 'vorname.nachname@schule.at'})
    doc = ''
    bild1 = bild2 = bild3 = bild4 = bild5 = ''


# ---------------------------------------------------------------------------
# Login / Logout
# ---------------------------------------------------------------------------

@app.route('/', methods=['POST', 'GET'])
def slogin():
    if is_student():
        return redirect(url_for('suche'))
    logins = LoginFormSearch()
    ip = client_ip()
    if logins.validate_on_submit():
        dbh = db_handler.Database()
        if dbh.count_failed_logins(ip, 'schuelerlogin') >= MAX_FAILED_STUDENT_LOGINS:
            flash(LOGIN_BLOCK_MESSAGE, 'danger')
            return render_template('landing.html', logins=logins), 429
        if hmac.compare_digest(str(logins.password.data.strip()), str(config.schuelerpwd)):
            session.clear()
            session.permanent = True
            session['guestcode'] = True
            session['code_fp'] = _fingerprint(config.schuelerpwd)
            session['login_ts'] = int(time.time())
            session['ip'] = ip
            session['studentsessionid'] = str(uuid.uuid4().hex[:32].upper())
            dbh.logging('Schülerlogin', ip, session['studentsessionid'], 'schuelerlogin', 1)
            return redirect(url_for('suche'))
        dbh.logging('Schülerlogin', ip, 'FalseLogin', 'schuelerlogin', 0)
        flash("Der Zugangscode ist nicht richtig.", "danger")
    return render_template('landing.html', logins=logins)


@app.route('/admin', methods=['POST', 'GET'])
def admin():
    next_url = safe_next(request.args.get('next') or request.form.get('next'), url_for('listbetrieb'))
    if is_admin():
        return redirect(next_url)
    login = LoginForm()
    ip = client_ip()
    if login.validate_on_submit():
        dbh = db_handler.Database()
        if dbh.count_failed_logins(ip, 'adminlogin') >= MAX_FAILED_ADMIN_LOGINS:
            flash(LOGIN_BLOCK_MESSAGE, 'danger')
            return render_template('logon.html', login=login, next=next_url), 429
        for user_data in db_handler.Database().get_userdata_userlogin(login.username.data):
            if user_data and check_password_hash(user_data['password'], login.password.data):
                session.clear()
                if user_data.get('totp_secret'):
                    # Passwort stimmt - zweiter Schritt: Code aus der Authenticator-App
                    session['2fa_pending'] = {'username': user_data['username'],
                                              'next': next_url, 't': int(time.time())}
                    return redirect(url_for('admin_2fa'))
                start_admin_session(user_data['username'], ip)
                if REQUIRE_2FA:
                    session['must_setup_2fa'] = True
                    return redirect(url_for('konto_2fa'))
                return redirect(next_url)
        db_handler.Database().logging(login.username.data, ip, 'FalseLogin', 'adminlogin', 0)
        flash("Benutzername oder Passwort ist falsch.", "danger")
    return render_template('logon.html', login=login, next=next_url)


def start_admin_session(username, ip):
    user = db_handler.Database().get_session_user(username)
    session.clear()
    g.pop('admin_ok', None)
    session.permanent = True
    session['ip'] = ip
    session['sessionid'] = str(uuid.uuid4().hex[:32].upper())
    session['username'] = username
    session['isadmin'] = user['isadmin']
    session['pw_fp'] = _fingerprint(user['password'])
    session['login_ts'] = int(time.time())
    db_handler.Database().logging(username, ip, session['sessionid'], 'adminlogin', 1)


def refresh_password_fingerprint():
    """Nach dem Ändern des eigenen Passworts: diese Sitzung behalten, alle anderen werden ungültig."""
    user = db_handler.Database().get_session_user(session['username'])
    if user:
        session['pw_fp'] = _fingerprint(user['password'])


@app.route('/admin/2fa', methods=['POST', 'GET'])
def admin_2fa():
    pending = session.get('2fa_pending')
    if not pending or time.time() - pending.get('t', 0) > TOTP_LOGIN_TIMEOUT:
        session.pop('2fa_pending', None)
        flash("Bitte melden Sie sich erneut an.", "warning")
        return redirect(url_for('admin'))
    form = TotpForm()
    ip = client_ip()
    if form.validate_on_submit():
        dbh = db_handler.Database()
        if dbh.count_failed_logins(ip, 'admin2fa') >= MAX_FAILED_ADMIN_LOGINS:
            flash(LOGIN_BLOCK_MESSAGE, 'danger')
            return render_template('totp_login.html', form=form), 429
        info = dbh.get_totp(pending['username'])
        step = totp.verify(info and info['totp_secret'], form.code.data, info and info['totp_last_step'])
        if step is not None:
            dbh.set_totp_last_step(pending['username'], step)
            start_admin_session(pending['username'], ip)
            return redirect(safe_next(pending.get('next'), url_for('listbetrieb')))
        dbh.logging(pending['username'], ip, 'FalseLogin', 'admin2fa', 0)
        flash("Der Code ist falsch oder abgelaufen.", "danger")
    return render_template('totp_login.html', form=form)


@app.route('/konto/2fa', methods=['POST', 'GET'])
@admin_required
def konto_2fa():
    username = session['username']
    dbh = db_handler.Database()
    info = dbh.get_totp(username) or {}
    form = TotpForm()
    enabled = bool(info.get('totp_secret'))
    if enabled:
        if form.validate_on_submit():
            step = totp.verify(info['totp_secret'], form.code.data, info.get('totp_last_step'))
            if step is not None:
                dbh.set_totp(username, None)
                dbh.logging(username, client_ip(), 'Zwei-Faktor-Anmeldung ausgeschaltet', 'UPDATE', 0)
                flash("Die Zwei-Faktor-Anmeldung ist ausgeschaltet.", "success")
                return redirect(url_for('konto_2fa'))
            flash("Der Code ist falsch oder abgelaufen.", "danger")
        return render_template('konto_2fa.html', form=form, enabled=True, required=REQUIRE_2FA)

    secret = session.get('2fa_setup_secret') or totp.new_secret()
    session['2fa_setup_secret'] = secret
    if form.validate_on_submit():
        step = totp.verify(secret, form.code.data)
        if step is not None:
            dbh.set_totp(username, secret, step)
            session.pop('2fa_setup_secret', None)
            session.pop('must_setup_2fa', None)
            dbh.logging(username, client_ip(), 'Zwei-Faktor-Anmeldung eingeschaltet', 'UPDATE', 0)
            flash("Die Zwei-Faktor-Anmeldung ist eingeschaltet. Ab jetzt wird bei der Anmeldung ein Code abgefragt.", "success")
            return redirect(url_for('konto_2fa'))
        flash("Der Code passt nicht. Uhrzeit am Handy prüfen und den aktuellen Code eingeben.", "danger")
    uri = totp.provisioning_uri(secret, username, SITE['school_name'] + ' Praxissuche')
    return render_template('konto_2fa.html', form=form, enabled=False, required=REQUIRE_2FA,
                           secret=secret, qr=totp.qr_svg(uri), uri=uri)


@app.route('/reset2fa/<int:id>', methods=['POST'])
@admin_required
def reset2fa(id):
    """Zwei-Faktor-Anmeldung eines anderen Benutzers zurücksetzen (z. B. Handy verloren)."""
    data = db_handler.Database().get_userdata(id)
    if not data:
        abort(404)
    db_handler.Database().reset_totp_by_id(id)
    db_handler.Database().logging(session['username'], client_ip(),
                                  'Zwei-Faktor-Anmeldung zurückgesetzt für %s' % data[0]['username'], 'UPDATE', id)
    flash("Die Zwei-Faktor-Anmeldung von %s wurde zurückgesetzt." % data[0]['username'], "success")
    return redirect(url_for('changeuser', id=id))


@app.route('/logout', methods=['POST', 'GET'])
def logout():
    was_admin = bool(session.get('isadmin'))
    session.clear()
    flash("Sie wurden abgemeldet.", "success")
    return redirect(url_for('admin') if was_admin else url_for('slogin'))


# ---------------------------------------------------------------------------
# Schueler: Suche, Detail, Bericht, Betrieb vorschlagen
# ---------------------------------------------------------------------------

@app.route('/suche')
@student_required
def suche():
    arten_map = arten_by_betrieb()
    arten = db_handler.Database().list_betrieb_arten()
    betriebe = db_handler.Database().list_betrieb()
    for b in betriebe:
        b['arten'] = arten_map.get(b['id'], [])
    laender = sorted({b['land'] for b in betriebe if b['land']}, key=lambda l: (l != 'Österreich', l.lower()))
    used_arten = sorted({a for b in betriebe for a in b['arten']}, key=str.lower)
    map_points = [{'id': b['id'], 'name': b['name'], 'ort': b['ort'] or '', 'lat': float(b['lat']), 'lng': float(b['lng'])}
                  for b in betriebe if b.get('lat') not in (None, '') and b.get('lng') not in (None, '')]
    return render_template('suche.html', betriebe=betriebe, laender=laender, arten=used_arten or [a['betriebsart'] for a in arten],
                           map_points=map_points)


@app.route('/detail/<int:id>')
@student_required
def detail(id):
    dbh = db_handler.Database()
    betrieb = dbh.get_betriebdata(id)
    if not betrieb or (betrieb[0].get('request') and not is_admin()):
        abort(404)
    bet = betrieb[0]
    berichte = sorted(db_handler.Database().get_all_bericht_by_betrieb(id) or [],
                      key=lambda b: b.get('ts') or datetime.min, reverse=True)
    return render_template('suche-detail.html', bet=bet, arten=arten_by_betrieb().get(id, []),
                           berichte=berichte, images=betrieb_images(bet))


@app.route('/addbericht/<int:id>', methods=['GET', 'POST'])
@student_required
def addbericht(id):
    betrieb = db_handler.Database().get_betriebdata(id)
    if not betrieb:
        abort(404)
    form = AddBericht()
    if form.validate_on_submit():
        dbh = db_handler.Database()
        dup = dbh.check_bericht_exists(form.vorname.data, form.nachname.data, form.email.data, id, form.bericht.data)
        if dup == 'text':
            flash("Dieser Bericht ist bereits gespeichert – er wurde nicht noch einmal angelegt.", "info")
            return redirect(url_for('detail', id=id))
        if dup == 'recent':
            flash("Sie haben für diesen Betrieb in den letzten 24 Stunden bereits einen Bericht eingereicht.", "warning")
            return redirect(url_for('detail', id=id))
        doc, problem = save_document(request.files.get('doc'))
        if problem:
            flash(problem, "danger")
            return render_template('addbericht.html', form=form, bet=betrieb[0], id=id)
        form.doc = doc
        set_images(form, save_images(uploaded_image_files()))
        dbh.add_bericht(form, id, client_ip())
        if form.bild1:
            flash("Danke! Ihr Bericht wurde gespeichert. Die Fotos werden von der Schule geprüft und danach beim Betrieb angezeigt.", "success")
        else:
            flash("Danke! Ihr Bericht wurde gespeichert.", "success")
        return redirect(url_for('detail', id=id))
    return render_template('addbericht.html', form=form, bet=betrieb[0], id=id)


@app.route('/request_betrieb', methods=['POST', 'GET'])
@student_required
def request_betrieb():
    form = RequestBetrieb()
    form.land.choices = get_country_choices_de()
    form.betriebsart.choices = betriebsart_choices()
    if request.method == 'GET':
        form.land.data = 'Österreich'
    if form.validate_on_submit():
        dbh = db_handler.Database()
        if dbh.check_email_exists_in_betrieb(form.email.data):
            form.email.errors.append("Ein Betrieb mit dieser E-Mail-Adresse ist bereits eingetragen.")
        else:
            dbh.add_request_betrieb(form, client_ip())
            link = (SITE['base_url'] + '/list_requests') if SITE['base_url'] else url_for('list_requests', _external=True)
            mail_text = ("neuer Betrieb %s wurde angefragt<br><br> siehe Link: <a href='%s'>%s</a>"
                         "<br><br>Bitte den Betrieb annehmen oder ablehnen") % (helper.escape_html(form.name.data), link, link)
            try:
                send_mail(sender=config.smtp_sender, text=mail_text, subject='Betriebsanfrage', receiver=config.receiver1,
                          receiver2=config.receiver2)
            except Exception as e:
                print("Mailversand fehlgeschlagen: %s" % e)
            flash("Danke! Der Betrieb wurde vorgeschlagen und wird von der Schule geprüft.", "success")
            return redirect(url_for('suche'))
    return render_template('request_betrieb.html', form=form)


@app.route('/hilfe')
def hilfe():
    return render_template('hilfe.html')


@app.route('/static/HandbuchPraxissucheSchueler.pdf')
def altes_handbuch():
    # altes PDF-Handbuch -> neue Hilfeseite (alte Links/Lesezeichen)
    return redirect(url_for('hilfe'), code=301)


@app.route('/upload/<path:filename>')
@student_required
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)


@app.route('/bild/<path:filename>')
@student_required
def show_image(filename):
    """Bilder inline anzeigen (nicht als Download)."""
    if not helper.allowed_file(filename):
        abort(404)
    return send_from_directory(os.path.join(app.config['UPLOAD_FOLDER'], 'images'), filename)


# ---------------------------------------------------------------------------
# Admin: Betriebe
# ---------------------------------------------------------------------------

@app.route('/listbetrieb')
@admin_required
def listbetrieb():
    arten_map = arten_by_betrieb()
    betriebe = sorted(db_handler.Database().list_betrieb(), key=lambda b: (b['name'] or '').lower())
    for b in betriebe:
        b['arten'] = arten_map.get(b['id'], [])
    return render_template('listbetrieb.html', betriebe=betriebe)


def _betrieb_form_page(form, id, images, title):
    return render_template('betrieb_form.html', form=form, id=id, images=images, title=title)


@app.route('/addbetrieb', methods=['GET', 'POST'])
@admin_required
def addbetrieb():
    form = AddBetrieb()
    form.land.choices = get_country_choices_de()
    form.betriebsart.choices = betriebsart_choices()
    if request.method == 'GET':
        form.land.data = 'Österreich'
    if form.validate_on_submit():
        set_images(form, save_images(uploaded_image_files()))
        db_handler.Database().add_betrieb(form)
        flash("Betrieb „%s“ wurde angelegt." % form.name.data, "success")
        return redirect(url_for('listbetrieb'))
    return _betrieb_form_page(form, None, [], "Betrieb anlegen")


@app.route('/changebetrieb/<int:id>', methods=['GET', 'POST'])
@admin_required
def changebetrieb(id):
    betrieb = db_handler.Database().get_betriebdata(id)
    if not betrieb:
        abort(404)
    bet = betrieb[0]
    form = AddBetrieb()
    form.land.choices = get_country_choices_de()
    if bet['land'] and bet['land'] not in {v for v, _ in form.land.choices}:
        form.land.choices.append((bet['land'], bet['land']))
    form.betriebsart.choices = betriebsart_choices()
    images = betrieb_images(bet)

    if form.validate_on_submit():
        remove = set(request.form.getlist('remove_bild'))
        keep = [b for b in images if b not in remove]
        new = save_images(uploaded_image_files())
        set_images(form, keep + new)
        db_handler.Database().update_betrieb(form, id)
        flash("Betrieb „%s“ wurde gespeichert." % form.name.data, "success")
        if 'save_next' in request.form:
            next_id = db_handler.Database().next_betrieb_id(id)
            if next_id:
                return redirect(url_for('changebetrieb', id=next_id))
            flash("Das war der letzte Betrieb.", "info")
        return redirect(url_for('listbetrieb'))

    if request.method == 'GET':
        for field in ['name', 'inhaber_v', 'inhaber_n', 'tel', 'email', 'adresse', 'land', 'plz', 'ort', 'region', 'url', 'betriebsform']:
            getattr(form, field).data = bet[field]
        form.betriebsart.data = [int(r['betriebsart_id']) for r in db_handler.Database().get_betrieb_betriebart(id)]
    return _betrieb_form_page(form, id, images, "Betrieb bearbeiten")


@app.route('/deletebetrieb/<int:id>', methods=['POST'])
@admin_required
def deletebetrieb(id):
    db_handler.Database().delete_betrieb(id)
    flash("Der Betrieb wurde gelöscht.", "success")
    return redirect(safe_next(request.form.get('next'), url_for('listbetrieb')))


# ---------------------------------------------------------------------------
# Admin: Betriebe aus Datei importieren (XLSX / CSV)
# ---------------------------------------------------------------------------

IMPORT_DIR = os.path.join(tempfile.gettempdir(), 'praxissuche-import')
IMPORT_MAX_AGE = 24 * 3600
GEOCODE_BATCH_SECONDS = 20  # pro Anfrage, Nominatim erlaubt nur 1 Abfrage/Sekunde


def _import_path(key):
    token = session.get(key) or ''
    if not re.fullmatch(r'[0-9a-f]{32}', token):
        return None
    return os.path.join(IMPORT_DIR, token + '.json')


def _import_save(key, data):
    os.makedirs(IMPORT_DIR, mode=0o700, exist_ok=True)
    now = time.time()
    for name in os.listdir(IMPORT_DIR):  # alte Zwischenstaende aufraeumen
        path = os.path.join(IMPORT_DIR, name)
        try:
            if now - os.path.getmtime(path) > IMPORT_MAX_AGE:
                os.remove(path)
        except OSError:
            pass
    token = uuid4().hex
    with open(os.path.join(IMPORT_DIR, token + '.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f)
    session[key] = token


def _import_load(key):
    path = _import_path(key)
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _import_drop(key):
    path = _import_path(key)
    session.pop(key, None)
    if path and os.path.exists(path):
        os.remove(path)


@app.route('/importbetriebe', methods=['GET', 'POST'])
@admin_required
def importbetriebe():
    columns = betrieb_import.COLUMNS
    if request.method == 'POST':
        f = request.files.get('datei')
        if not (f and f.filename):
            flash("Bitte eine Datei auswählen.", "danger")
            return render_template('import_betriebe.html', columns=columns, max_rows=betrieb_import.MAX_ROWS)
        create_arten = bool(request.form.get('create_arten'))
        try:
            header, rows = betrieb_import.read_rows(f.filename, f.read())
            dbh = db_handler.Database()
            arten = {int(a['id']): str(a['betriebsart']) for a in dbh.list_betriebsart()}
            existing = {(betrieb_import._norm(b['name']), betrieb_import._norm(b['ort'])) for b in dbh.list_betrieb_keys()}
            result = betrieb_import.validate(header, rows, [v for v, _ in COUNTRY_CHOICES_DE], arten, existing,
                                             create_arten=create_arten)
        except betrieb_import.ImportFileError as e:
            flash(str(e), "danger")
            return render_template('import_betriebe.html', columns=columns, max_rows=betrieb_import.MAX_ROWS)
        result['filename'] = f.filename
        _import_save('import_preview', result)
        return render_template('import_vorschau.html', result=result, labels=betrieb_import.LABELS)
    return render_template('import_betriebe.html', columns=columns, max_rows=betrieb_import.MAX_ROWS)


@app.route('/importbetriebe/vorlage.<fmt>')
@admin_required
def importbetriebe_vorlage(fmt):
    if fmt == 'csv':
        return Response(betrieb_import.template_csv(), mimetype='text/csv; charset=utf-8',
                        headers={'Content-Disposition': 'attachment; filename=betriebe-vorlage.csv'})
    if fmt == 'xlsx':
        try:
            data = betrieb_import.template_xlsx()
        except ImportError:
            flash("Die Excel-Vorlage ist auf dem Server nicht verfügbar (Paket openpyxl fehlt). "
                  "Bitte die CSV-Vorlage verwenden.", "warning")
            return redirect(url_for('importbetriebe'))
        return Response(data,
                        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={'Content-Disposition': 'attachment; filename=betriebe-vorlage.xlsx'})
    abort(404)


@app.route('/importbetriebe/ausfuehren', methods=['POST'])
@admin_required
def importbetriebe_ausfuehren():
    result = _import_load('import_preview')
    if not result:
        flash("Die Vorschau ist abgelaufen. Bitte die Datei erneut hochladen.", "warning")
        return redirect(url_for('importbetriebe'))
    rows = [r for r in result['rows'] if not r['errors']]
    if not rows:
        flash("Es gibt keine fehlerfreien Zeilen zum Importieren.", "warning")
        return redirect(url_for('importbetriebe'))
    ids = db_handler.Database().import_betriebe(rows, result.get('new_arten', []))
    _import_drop('import_preview')
    db_handler.Database().logging(session.get('username'), client_ip(),
                                  "Import aus %s: %d Betrieb(e)" % (result.get('filename', 'Datei'), len(ids)), "IMPORT", 0)
    pending = [r['id'] for r in db_handler.Database().betriebe_without_coords(ids)]
    _import_save('import_done', {'ids': ids, 'pending': pending, 'failed': [], 'skipped': result['count_error']})
    if len(ids) == 1:
        flash("1 Betrieb wurde importiert und ist jetzt in der Suche sichtbar.", "success")
    else:
        flash("%d Betriebe wurden importiert und sind jetzt in der Suche sichtbar." % len(ids), "success")
    return redirect(url_for('importbetriebe_ergebnis'))


@app.route('/importbetriebe/ergebnis')
@admin_required
def importbetriebe_ergebnis():
    state = _import_load('import_done')
    if not state:
        return redirect(url_for('listbetrieb'))
    return render_template('import_ergebnis.html', state=state)


@app.route('/importbetriebe/verorten', methods=['POST'])
@admin_required
def importbetriebe_verorten():
    """Ermittelt die Koordinaten der importierten Betriebe portionsweise (wird von der Ergebnisseite aufgerufen)."""
    state = _import_load('import_done')
    if not state:
        return jsonify({'error': 'Kein laufender Import.'}), 404
    dbh = db_handler.Database()
    start = time.monotonic()
    service_error = False
    while state['pending'] and time.monotonic() - start < GEOCODE_BATCH_SECONDS:
        bid = state['pending'][0]
        rows = dbh.betriebe_without_coords([bid])
        if rows:
            b = rows[0]
            coords = db_handler.LocationName(b['ort'], b['land'], b['adresse'], b['plz'], b['region'])
            if coords == db_handler.GEOCODE_ERROR:
                service_error = True
                break
            if isinstance(coords, tuple):
                dbh.set_coords(bid, str(coords[0]), str(coords[1]))
            else:
                state['failed'].append({'id': bid, 'name': b['name'], 'ort': b['ort']})
        state['pending'].pop(0)
    path = _import_path('import_done')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(state, f)
    failed = [dict(x, url=url_for('changebetrieb', id=x['id'])) for x in state['failed']]
    return jsonify({'pending': len(state['pending']), 'total': len(state['ids']), 'failed': failed,
                    'service_error': service_error})


@app.route('/list_requests')
@admin_required
def listrequest():
    arten_map = arten_by_betrieb()
    betriebe = db_handler.Database().list_request_betrieb()
    for b in betriebe:
        b['arten'] = arten_map.get(b['id'], [])
    return render_template('list_request_betrieb.html', betriebe=betriebe)


@app.route('/accept_request/<int:id>', methods=['POST'])
@admin_required
def accept_request(id):
    db_handler.Database().accept_request_betrieb(id)
    flash("Der Betrieb wurde freigeschaltet und ist jetzt in der Suche sichtbar.", "success")
    return redirect(url_for('listrequest'))


# ---------------------------------------------------------------------------
# Admin: Berichte
# ---------------------------------------------------------------------------

@app.route('/listberichte')
@admin_required
def listberichte():
    berichte = db_handler.Database().get_all_berichte()
    betriebe = {b['id']: b for b in db_handler.Database().list_betrieb_name()}
    return render_template('listberichte.html', berichte=berichte, betriebe=betriebe)


@app.route('/changebericht/<int:id>', methods=['GET', 'POST'])
@admin_required
def changebebericht(id):
    data = db_handler.Database().get_bericht_data(id)
    if not data:
        abort(404)
    bericht = data[0]
    form = AddBericht()
    if form.validate_on_submit():
        new_doc, problem = save_document(request.files.get('doc'))
        if problem:
            flash(problem, "danger")
            return redirect(url_for('changebebericht', id=id))
        form.doc = new_doc or ('' if request.form.get('remove_doc') else (bericht['dokument'] or ''))
        set_images(form, save_images(uploaded_image_files()))
        db_handler.Database().update_bericht(form, id, bericht['betrieb_id'], client_ip())
        flash("Der Bericht wurde gespeichert.", "success")
        return redirect(url_for('listberichte'))
    if request.method == 'GET':
        for field in ['bericht', 'vorname', 'nachname', 'email']:
            getattr(form, field).data = bericht[field]
    betrieb = db_handler.Database().get_betriebdata(bericht['betrieb_id'])
    vorschlag = [b for b in (bericht.get('bilder_vorschlag') or '').split(',') if b]
    return render_template('changebericht.html', form=form, id=id, bericht=bericht, bet=betrieb[0] if betrieb else None,
                           vorschlag=vorschlag)


@app.route('/bericht_bilder/<int:id>/<aktion>', methods=['POST'])
@admin_required
def bericht_bilder(id, aktion):
    """Fotos, die mit einem Schülerbericht kamen, beim Betrieb übernehmen oder verwerfen."""
    dbh = db_handler.Database()
    if aktion == 'annehmen':
        ok = dbh.accept_bericht_bilder(id, session['username'])
        msg = "Die Fotos werden jetzt beim Betrieb angezeigt."
    elif aktion == 'verwerfen':
        ok = dbh.discard_bericht_bilder(id, session['username'])
        msg = "Die Fotos wurden verworfen und gelöscht."
    else:
        abort(404)
    flash(msg if ok else "Zu diesem Bericht gibt es keine Fotos zur Prüfung.", "success" if ok else "info")
    return redirect(safe_next(request.form.get('next'), url_for('changebebericht', id=id)))


@app.route('/deletebericht/<int:id>', methods=['POST'])
@admin_required
def deletebericht(id):
    db_handler.Database().delete_bericht(id)
    flash("Der Bericht wurde gelöscht.", "success")
    return redirect(safe_next(request.form.get('next'), url_for('listberichte')))


# ---------------------------------------------------------------------------
# Admin: Betriebsarten
# ---------------------------------------------------------------------------

@app.route('/listbetriebsart')
@admin_required
def listbetriebsart():
    counts = defaultdict(int)
    for row in db_handler.Database().get_all_betrieb_betriebart():
        counts[row['betriebsart_id']] += 1
    betriebsarten = db_handler.Database().list_betriebsart()
    for a in betriebsarten:
        a['anzahl'] = counts.get(a['id'], 0)
    return render_template('listbetriebsart.html', betriebsarten=betriebsarten, form=AddBetriebsart())


@app.route('/addbetriebsart', methods=['GET', 'POST'])
@admin_required
def addbetriebsart():
    form = AddBetriebsart()
    if form.validate_on_submit():
        db_handler.Database().addbetriebsart(form)
        flash("Betriebsart „%s“ wurde angelegt." % form.betriebsart.data, "success")
    elif request.method == 'POST':
        flash("Bitte einen Namen für die Betriebsart eingeben.", "danger")
    return redirect(url_for('listbetriebsart'))


@app.route('/changebetriebsart/<int:id>', methods=['GET', 'POST'])
@admin_required
def changebetriebsart(id):
    form = AddBetriebsart()
    if form.validate_on_submit():
        db_handler.Database().update_betriebsart(form, id)
        flash("Betriebsart wurde gespeichert.", "success")
        return redirect(url_for('listbetriebsart'))
    data = db_handler.Database().get_betriebsartdata(id)
    if not data:
        abort(404)
    if request.method == 'GET':
        form.betriebsart.data = data[0]['betriebsart']
    return render_template('changebetriebsart.html', form=form, id=id)


@app.route('/deletebetriebsart/<int:id>', methods=['POST'])
@admin_required
def deletebetriebsart(id):
    if db_handler.Database().delete_betriebsart(id):
        flash("Betriebsart wurde gelöscht.", "success")
    else:
        flash("Die Betriebsart wird noch von Betrieben verwendet und kann nicht gelöscht werden.", "warning")
    return redirect(url_for('listbetriebsart'))


# ---------------------------------------------------------------------------
# Admin: Benutzer
# ---------------------------------------------------------------------------

@app.route('/listuser')
@admin_required
def listuser():
    return render_template('listusers.html', users=db_handler.Database().list_users())


@app.route('/adduser', methods=['GET', 'POST'])
@admin_required
def adduser():
    form = AddUser()
    if form.validate_on_submit():
        try:
            db_handler.Database().add_user(form)
        except NameError:
            form.username.errors.append("Diesen Benutzernamen gibt es schon.")
        else:
            flash("Benutzer „%s“ wurde angelegt." % form.username.data, "success")
            return redirect(url_for('listuser'))
    return render_template('user_form.html', form=form, id=None, title="Benutzer anlegen")


@app.route('/changeuser/<int:id>', methods=['GET', 'POST'])
@admin_required
def changeuser(id):
    data = db_handler.Database().get_userdata(id)
    if not data:
        abort(404)
    form = ChangeUser()
    form.username.data = data[0]['username']  # Benutzername ist nicht aenderbar
    if form.validate_on_submit():
        db_handler.Database().update_user(form, id)
        if data[0]['username'] == session.get('username'):
            refresh_password_fingerprint()
        flash("Benutzer wurde gespeichert.", "success")
        return redirect(url_for('listuser'))
    if request.method == 'GET':
        form.firstname.data = data[0]['firstname']
        form.lastname.data = data[0]['lastname']
        form.email.data = data[0]['email']
    return render_template('user_form.html', form=form, id=id, title="Benutzer bearbeiten", has_2fa=bool(data[0].get('has_2fa')))


@app.route('/deleteuser/<int:id>', methods=['POST'])
@admin_required
def deleteuser(id):
    data = db_handler.Database().get_userdata(id)
    if data and data[0]['username'] == session.get('username'):
        flash("Sie können sich nicht selbst löschen.", "warning")
    else:
        db_handler.Database().delete_user(id)
        flash("Benutzer wurde gelöscht.", "success")
    return redirect(url_for('listuser'))


# ---------------------------------------------------------------------------
# Admin: Audit-Log
# ---------------------------------------------------------------------------

@app.route('/audit_logs/<int:sid>', methods=['GET'])
@app.route('/audit_logs', methods=['GET'])
@admin_required
def audit_logs(sid=None):
    logs = db_handler.Database().get_audit_logs(sid)
    return render_template('admin_audit_logs.html', logs=logs)


if __name__ == '__main__':
    app.run(host='127.0.0.1', debug=False, threaded=True)
