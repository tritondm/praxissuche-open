import pprint
import pymysql
import os
import random, string
from flask import session
from werkzeug.security import generate_password_hash, check_password_hash
import config

import helper

from geopy.geocoders import Nominatim

# Deutsche Laendernamen -> ISO-Code, damit die Suche auf das richtige Land beschraenkt wird
# (sonst landet z.B. "Kana, Norwegen" in Kana/Ghana).
COUNTRY_CODES = {
    'österreich': 'at', 'oesterreich': 'at', 'deutschland': 'de', 'schweiz': 'ch', 'italien': 'it',
    'südtirol': 'it', 'norwegen': 'no', 'schweden': 'se', 'finnland': 'fi', 'dänemark': 'dk', 'daenemark': 'dk',
    'island': 'is', 'irland': 'ie', 'england': 'gb', 'schottland': 'gb', 'wales': 'gb', 'grossbritannien': 'gb',
    'großbritannien': 'gb', 'holland': 'nl', 'niederlande': 'nl', 'belgien': 'be', 'luxemburg': 'lu',
    'frankreich': 'fr', 'spanien': 'es', 'portugal': 'pt', 'griechenland': 'gr', 'greece': 'gr', 'slowenien': 'si',
    'kroatien': 'hr', 'ungarn': 'hu', 'tschechien': 'cz', 'slowakei': 'sk', 'polen': 'pl', 'liechtenstein': 'li',
    'rumaenien': 'ro', 'rumänien': 'ro', 'bulgarien': 'bg', 'estland': 'ee', 'lettland': 'lv', 'litauen': 'lt',
    'usa': 'us', 'kanada': 'ca', 'australien': 'au', 'neuseeland': 'nz', 'japan': 'jp', 'suedafrika': 'za',
    'südafrika': 'za', 'brasilien': 'br', 'argentinien': 'ar', 'chile': 'cl', 'mexiko': 'mx', 'china': 'cn',
}


GEOCODE_ERROR = 'error'  # Dienst nicht erreichbar -> vorhandene Koordinaten behalten


def _km(a, b):
    import math
    p = math.pi / 180
    h = math.sin((b[0] - a[0]) * p / 2) ** 2 + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


_last_geocode = [0.0]


def _throttle():
    # Nominatim erlaubt max. 1 Anfrage pro Sekunde
    import time
    wait = 1.1 - (time.monotonic() - _last_geocode[0])
    if wait > 0:
        time.sleep(wait)
    _last_geocode[0] = time.monotonic()


def LocationName(ort='', land='', adresse='', plz='', region=''):
    """Koordinaten zu einer Adresse, eingeschraenkt auf das angegebene Land.

    Gleichnamige Orte sind haeufig (Hall, Kirchberg, Hopfgarten ...). Deshalb wird jeder
    Treffer gegen das PLZ-Gebiet geprueft: liegt er zu weit davon entfernt, gilt er
    als falsch. Findet sich nichts Passendes, wird der Mittelpunkt des PLZ-Gebiets verwendet.
    Gibt (lat, lng), None (nichts gefunden) oder GEOCODE_ERROR (Dienst nicht erreichbar) zurueck."""
    ort, land, adresse, plz, region = [str(x or '').strip() for x in (ort, land, adresse, plz, region)]
    cc = COUNTRY_CODES.get(land.lower())
    geolocator = Nominatim(user_agent=getattr(config, "geocoder_user_agent", "praxissuche"))

    def lookup(query):
        if not cc and land:
            query = dict(query, country=land)
        _throttle()
        location = geolocator.geocode(query, country_codes=cc, timeout=10)
        return (location.latitude, location.longitude) if location else None

    tries = []
    if adresse and ort:
        tries.append({k: v for k, v in {'street': adresse, 'postalcode': plz, 'city': ort}.items() if v})
    if plz and ort:
        tries.append({'postalcode': plz, 'city': ort})
    if ort and region and region.lower() != ort.lower():
        tries.append({'city': ort, 'state': region})
    if ort:
        tries.append({'city': ort})
    try:
        plz_area = lookup({'postalcode': plz}) if plz else None
        for query in tries:
            hit = lookup(query)
            # mit PLZ gefundene Treffer duerfen weiter weg liegen (grosse PLZ-Gebiete, z.B. Suedtirol),
            # reine Ortsnamen-Treffer nur wenig (gleichnamige Orte in der Naehe)
            limit = 40 if 'postalcode' in query else 10
            if hit and (plz_area is None or _km(hit, plz_area) <= limit):
                return hit
        return plz_area
    except Exception as e:
        print("Geocoding failed: %s" % e)
        return GEOCODE_ERROR


class Database():
    def __init__(self):

        host = config.db_host
        user = config.db_user
        password = config.db_password
        db = config.db_db
        self.con = pymysql.connect(host=host, port=int(getattr(config, "db_port", 3306)), user=user, password=password, db=db,
                                   cursorclass=pymysql.cursors.DictCursor)
        self.cur = self.con.cursor()

    def list_emails(self):
        self.cur.execute("SELECT email FROM register LIMIT 500")
        result = self.cur.fetchall()
        self.con.close()
        return result

    def get_userdata_userlogin(self, username):
        status = False
        try:
            self.cur.execute("SELECT id, username, password, isadmin, totp_secret FROM users WHERE username=%s", (username,))
            result = self.cur.fetchall()
        except (pymysql.Error, pymysql.Warning) as e:
            print("Fehler in der mysql query: %s" % e)
            raise
        finally:
            self.con.close()
            return result

    def add_user(self, adduser):
        try:
            self.cur.execute("SELECT username FROM users WHERE username=%s", (adduser.username.data,))
            result = self.cur.fetchall()
            if len(result) < 1:
                hashed_password = generate_password_hash(adduser.password.data, method='scrypt')
                self.cur.execute("INSERT INTO users(username, password, firstname, lastname, email, isadmin) V"
                                 "ALUES (%s, %s, %s, %s, %s, 1)",
                                 (adduser.username.data, hashed_password, adduser.firstname.data, adduser.lastname.data,
                                  adduser.email.data)
                                 )
                self.con.commit()
                #logging
                self.logging(session['username'], "", "Benutzer erstellt", "INSERT", self.cur.lastrowid)
            else:
                raise NameError("Benutzer existiert bereits")
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def create_initial_user(self):
        # deaktiviert: legte bei fehlendem 'admin' automatisch admin/admin an
        return
        try:
            self.cur.execute("SELECT username FROM users WHERE username='admin' ")
            result = self.cur.fetchall()
            if len(result) < 1:
                name = 'admin'
                firstname = 'admin'
                lastname = 'admin'
                email = getattr(config, 'contact_email', '')
                hashed_password = generate_password_hash('admin', method='scrypt')
                self.cur.execute(
                    "INSERT INTO users(username, password, firstname, lastname, email) VALUES (%s, %s, %s, %s, %s)",
                    (name, hashed_password, firstname, lastname, email))
                self.con.commit()
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def list_users(self):
        try:
            self.cur.execute("SELECT firstname, lastname, email, id, isadmin, (totp_secret IS NOT NULL) AS has_2fa FROM users LIMIT 500")
            users = self.cur.fetchall()
            pprint.pprint(users)
        except Exception as e:
            print(e)
            raise
        finally:
            return users

    def update_user(self, adduser, id):
        try:
            if adduser.password.data:
                hashed_password = generate_password_hash(adduser.password.data, method='scrypt')
                self.cur.execute("UPDATE users SET password=%s WHERE id=%s", (hashed_password, id))
            sql_update = "UPDATE users SET firstname=%s, lastname=%s, email=%s WHERE id=%s"
            self.cur.execute(sql_update, (adduser.firstname.data, adduser.lastname.data, adduser.email.data, id))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Benutzer aktualisiert", "UPDATE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def delete_user(self, id):
        try:

            sql_delete = "DELETE FROM users WHERE id=%s"
            self.cur.execute(sql_delete, (id,))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Benutzer gelöscht", "DELETE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def get_userdata(self, id):
        try:
            self.cur.execute("SELECT username, firstname, lastname, email, isadmin, id, (totp_secret IS NOT NULL) AS has_2fa FROM users WHERE id=%s", (id,))
            users = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return users

    #### handle betriebsart

    def addbetriebsart(self, addbetriebsart):
        try:
            self.cur.execute("INSERT INTO betriebsart(betriebsart) VALUES (%s)", (addbetriebsart.betriebsart.data))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betriebsart erstellt", "INSERT", self.cur.lastrowid)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def list_betriebsart(self):
        try:
            self.cur.execute("SELECT * FROM betriebsart ORDER BY betriebsart")
            betriebsart = self.cur.fetchall()
        except Exception as e:
            print(e)
            raise
        finally:
            return betriebsart

    def delete_betriebsart(self, id):
        try:
            # check if betriebsart is used
            self.cur.execute("SELECT * FROM betrieb_betriebsart WHERE betriebsart_id=%s", (id,))
            betrieb_betriebsart = self.cur.fetchall()
            if len(betrieb_betriebsart) > 0:
                return False
            # delete betriebsart
            sql_delete = "DELETE FROM betriebsart WHERE id=%s"
            self.cur.execute(sql_delete, (id,))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betriebsart gelöscht", "DELETE", id)
            return True
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def get_betriebsartdata(self, id):
        try:
            self.cur.execute("SELECT * FROM betriebsart WHERE id=%s", (id,))
            betriebsart = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            self.con.close()
            return betriebsart

    def update_betriebsart(self, betriebsart, id):
        try:
            sql_update = "UPDATE betriebsart SET betriebsart=%s WHERE id=%s"
            self.cur.execute(sql_update, (betriebsart.betriebsart.data, id))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betriebsart aktualisiert", "UPDATE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

#get betrieb_betriebart
    def get_betrieb_betriebart(self, id):
        try:
            self.cur.execute("SELECT * FROM betrieb_betriebsart WHERE betrieb_id=%s", (id,))
            ids = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return ids

    #### betrieb

    def list_betrieb(self):
        try:
            sql="""
            SELECT bt.id 
            	   ,bt.name
            	   ,bt.inhaber_v 
            	   ,bt.inhaber_n 
            	   ,bt.tel
            	   ,bt.email 
            	   ,bt.plz
            	   ,bt.ort
            	   ,bt.land
            	   ,bt.region
            	   ,bt.betriebsform
            	   ,bt.url
            	   ,bt.adresse
                   ,bt.lat
                   ,bt.lng
                   ,count(b.id) as berichte
                   ,DATE_FORMAT(MAX(b.ts), '%Y-%m') as zuletzt_besucht
            FROM betrieb bt 
                left join bericht b
                on b.betrieb_id = bt.id
            where bt.request=0
            group by bt.id
            order by zuletzt_besucht desc
            """
            self.cur.execute(sql)
            betrieb = self.cur.fetchall()
        except Exception as e:
            print(e)
            raise
        finally:
            self.con.close()
            return betrieb

    def list_betrieb_name(self):
        try:
            self.cur.execute("SELECT name, inhaber_v, inhaber_n, id FROM betrieb WHERE request=0 ORDER BY name")
            betrieb = self.cur.fetchall()
        except Exception as e:
            print(e)
            raise
        finally:
            self.con.close()
            return betrieb

    def add_betrieb(self, addbetrieb):
        coordinats = LocationName(addbetrieb.ort.data, addbetrieb.land.data, addbetrieb.adresse.data, addbetrieb.plz.data, addbetrieb.region.data)
        lat = coordinats[0] if isinstance(coordinats, tuple) else None
        lng = coordinats[1] if isinstance(coordinats, tuple) else None
        pprint.pprint(coordinats)
        print("bild1" + str(addbetrieb.bild1))
        try:
            self.con.ping()
            self.cur.execute("INSERT INTO betrieb(name, inhaber_v, inhaber_n, tel, email, adresse, plz, ort, land, region, url, betriebsform, bild1, bild2, bild3, bild4, bild5, lat, lng)"
                             "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                             (addbetrieb.name.data,
                              addbetrieb.inhaber_v.data,
                              addbetrieb.inhaber_n.data,
                              addbetrieb.tel.data,
                              addbetrieb.email.data,
                              addbetrieb.adresse.data,
                              addbetrieb.plz.data,
                              addbetrieb.ort.data,
                              addbetrieb.land.data,
                              addbetrieb.region.data,
                              addbetrieb.url.data,
                              addbetrieb.betriebsform.data,
                              addbetrieb.bild1,
                              addbetrieb.bild2,
                              addbetrieb.bild3,
                              addbetrieb.bild4,
                              addbetrieb.bild5,
                               lat,
                               lng
                              )
                             )

            myid=self.cur.lastrowid
            print("myid:" + str(myid))
            self.con.commit()

            for bsa in addbetrieb.betriebsart.data:
                self.cur.execute("INSERT INTO betrieb_betriebsart(betriebsart_id, betrieb_id)"
                                    "VALUES (%s, %s)",
                                    (bsa,myid)
                                )
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betrieb erstellt", "INSERT", myid)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise


    def list_betrieb_keys(self):
        """Name und Ort aller Betriebe (auch nicht freigeschaltete), fuer die Duplikatpruefung beim Import."""
        self.cur.execute("SELECT name, ort FROM betrieb")
        return self.cur.fetchall()

    def import_betriebe(self, rows, new_arten=()):
        """Legt die Betriebe aus dem Datei-Import an (freigeschaltet). Alles oder nichts.

        rows: Liste von dicts mit 'data' (Feldwerte), 'art_ids' und 'art_names'.
        new_arten: Namen neu anzulegender Betriebsarten.
        Gibt die IDs der neuen Betriebe zurueck."""
        user = session.get('username')
        ids = []
        try:
            self.con.ping()
            self.con.begin()
            art_ids = {}
            self.cur.execute("SELECT id, betriebsart FROM betriebsart")
            for a in self.cur.fetchall():
                art_ids[(a['betriebsart'] or '').strip().lower()] = a['id']
            for name in new_arten:
                if name.strip().lower() not in art_ids:
                    self.cur.execute("INSERT INTO betriebsart(betriebsart) VALUES (%s)", (name,))
                    art_ids[name.strip().lower()] = self.cur.lastrowid

            for row in rows:
                d = row['data']
                self.cur.execute(
                    "INSERT INTO betrieb(name, inhaber_v, inhaber_n, tel, email, adresse, plz, ort, land, region, "
                    "url, betriebsform, lat, lng, request) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0)",
                    (d['name'], d['inhaber_v'], d['inhaber_n'], d['tel'], d['email'], d['adresse'], d['plz'],
                     d['ort'], d['land'], d['region'], d['url'], d['betriebsform'], d['lat'] or None, d['lng'] or None))
                bid = self.cur.lastrowid
                ids.append(bid)
                arten = set(row['art_ids'])
                arten.update(art_ids[n.strip().lower()] for n in row['art_names'] if n.strip().lower() in art_ids)
                for aid in arten:
                    self.cur.execute("INSERT INTO betrieb_betriebsart(betriebsart_id, betrieb_id) VALUES (%s, %s)",
                                     (aid, bid))
                self.cur.execute("INSERT INTO logging(user, ip, text, action, register_id) VALUES (%s, %s, %s, %s, %s)",
                                 (user, "", "Betrieb importiert (Datei)", "INSERT", bid))
            self.con.commit()
        except (pymysql.Error, pymysql.Warning) as e:
            self.con.rollback()
            print(e)
            raise
        return ids

    def betriebe_without_coords(self, ids):
        ids = [int(i) for i in ids]
        if not ids:
            return []
        placeholders = ', '.join(['%s'] * len(ids))
        self.cur.execute("SELECT id, name, adresse, plz, ort, land, region FROM betrieb "
                         "WHERE id IN (" + placeholders + ") AND (lat IS NULL OR lat = '' OR lng IS NULL OR lng = '')",
                         ids)
        return self.cur.fetchall()

    def set_coords(self, id, lat, lng):
        self.con.ping()
        self.cur.execute("UPDATE betrieb SET lat=%s, lng=%s WHERE id=%s", (lat, lng, id))
        self.con.commit()

    def list_betrieb_allcountrys(self):
        try:
            self.cur.execute("SELECT distinct land FROM betrieb ORDER BY land")
            laender = self.cur.fetchall()
        except Exception as e:
            print(e)
            raise
        finally:
            return laender

    def list_betrieb_arten(self):
        try:
            self.cur.execute("SELECT distinct * FROM betriebsart ORDER BY betriebsart")
            arten = self.cur.fetchall()
        except Exception as e:
            print(e)
            raise
        finally:
            return arten

    def get_betriebdata(self, id):
        try:
            self.cur.execute("SELECT * FROM betrieb WHERE id=%s", (id,))
            betrieb = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return betrieb


    def update_betrieb(self, addbetrieb, id):
        pprint.pprint(addbetrieb)
        try:
            self.cur.execute("SELECT lat, lng, adresse, plz, ort, land FROM betrieb WHERE id=%s", (id,))
            existing = self.cur.fetchone() or {}
            lat = existing.get('lat')
            lng = existing.get('lng')

            # Neu berechnen, wenn Koordinaten fehlen oder sich die Adresse geaendert hat.
            norm = lambda v: str(v or '').strip().lower()
            address_changed = any(norm(existing.get(f)) != norm(getattr(addbetrieb, f).data)
                                  for f in ('adresse', 'plz', 'ort', 'land'))
            if lat in (None, '') or lng in (None, '') or address_changed:
                coordinats = LocationName(addbetrieb.ort.data, addbetrieb.land.data, addbetrieb.adresse.data, addbetrieb.plz.data, addbetrieb.region.data)
                if isinstance(coordinats, tuple):
                    lat, lng = coordinats
                elif coordinats is None and address_changed:
                    lat = lng = None  # alte Koordinaten passen nicht mehr zur Adresse

            sql_update = (
                "UPDATE betrieb SET name=%s, inhaber_v=%s, inhaber_n=%s, tel=%s, email=%s, "
                "adresse=%s, plz=%s, ort=%s, land=%s, region=%s, url=%s, betriebsform=%s, "
                "bild1=%s, bild2=%s, bild3=%s, bild4=%s, bild5=%s, lat=%s, lng=%s WHERE id=%s"
            )
            self.cur.execute(sql_update, (
                addbetrieb.name.data,
                addbetrieb.inhaber_v.data,
                addbetrieb.inhaber_n.data,
                addbetrieb.tel.data,
                addbetrieb.email.data,
                addbetrieb.adresse.data,
                addbetrieb.plz.data,
                addbetrieb.ort.data,
                addbetrieb.land.data,
                addbetrieb.region.data,
                addbetrieb.url.data,
                addbetrieb.betriebsform.data,
                addbetrieb.bild1,
                addbetrieb.bild2,
                addbetrieb.bild3,
                addbetrieb.bild4,
                addbetrieb.bild5,
                lat,
                lng,
                id,
            ))
            self.con.commit()

            #update betriebsart
            sql_delete = "DELETE FROM betrieb_betriebsart WHERE betrieb_id=%s"
            self.cur.execute(sql_delete, (id,))
            self.con.commit()

            for bsa in addbetrieb.betriebsart.data:
                self.cur.execute("INSERT INTO betrieb_betriebsart(betriebsart_id, betrieb_id)"
                         "VALUES (%s, %s)",
                         (str(bsa),str(id))
                         )
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betrieb aktualisiert", "UPDATE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise


    def delete_betrieb(self, id):
        try:
            sql_delete = "DELETE FROM betrieb_betriebsart WHERE betrieb_id=%s"
            self.cur.execute(sql_delete, (id,))
            self.con.commit()
            sql_delete = "DELETE FROM betrieb WHERE id=%s"
            self.cur.execute(sql_delete, (id,))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betrieb gelöscht", "DELETE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def get_all_betrieb_betriebart(self):
        try:
            self.cur.execute("SELECT * FROM betrieb_betriebsart")
            ids = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return ids


### Berichte

    #check if same data exists within last 24 hours
    def check_bericht_exists(self, vorname, nachname, email, betrieb_id, bericht=''):
        """'text' = gleicher Bericht schon vorhanden, 'recent' = in den letzten 24h schon eingereicht, sonst None."""
        try:
            self.con.ping()
            name = "betrieb_id=%s AND LOWER(TRIM(vorname))=LOWER(TRIM(%s)) AND LOWER(TRIM(nachname))=LOWER(TRIM(%s))"
            args = (betrieb_id, vorname, nachname)
            self.cur.execute("SELECT 1 FROM bericht WHERE " + name + " AND TRIM(bericht)=TRIM(%s) LIMIT 1", args + (bericht,))
            if self.cur.fetchone():
                return 'text'
            self.cur.execute("SELECT 1 FROM bericht WHERE ((" + name + ") OR (betrieb_id=%s AND LOWER(TRIM(email))=LOWER(TRIM(%s))))"
                             " AND ts >= NOW() - INTERVAL 24 HOUR LIMIT 1", args + (betrieb_id, email))
            return 'recent' if self.cur.fetchone() else None
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def add_bericht(self, addbericht, id, ip):
        """Bericht speichern. Mitgeschickte Fotos werden nur vorgemerkt (bilder_vorschlag) und erst
        sichtbar, wenn eine Lehrkraft sie beim Bericht übernimmt."""
        bilder = [getattr(addbericht, 'bild%d' % i) for i in range(1, 6) if getattr(addbericht, 'bild%d' % i)]
        try:
            self.con.ping()
            self.cur.execute("INSERT INTO bericht(bericht, vorname, nachname, email, dokument, betrieb_id, bilder_vorschlag)"
                             "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                             (addbericht.bericht.data,
                              addbericht.vorname.data,
                              addbericht.nachname.data,
                              addbericht.email.data,
                              addbericht.doc,
                              id,
                              ','.join(bilder) or None
                              )
                             )
            self.con.commit()
            self.logging('guest', ip, "Bericht erstellt" + (" (Fotos zur Prüfung)" if bilder else ""), "INSERT", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def count_pending_bilder(self):
        self.con.ping()
        self.cur.execute("SELECT COUNT(*) AS n FROM bericht WHERE bilder_vorschlag IS NOT NULL AND bilder_vorschlag <> ''")
        row = self.cur.fetchone()
        return int(row['n']) if row else 0

    def accept_bericht_bilder(self, id, user):
        """Vorgemerkte Fotos eines Berichts als Fotos des Betriebs übernehmen (ersetzt die bisherigen)."""
        self.con.ping()
        self.cur.execute("SELECT betrieb_id, bilder_vorschlag FROM bericht WHERE id=%s", (id,))
        row = self.cur.fetchone()
        if not row or not row['bilder_vorschlag']:
            return False
        bilder = (row['bilder_vorschlag'].split(',') + [''] * 5)[:5]
        self.cur.execute("UPDATE betrieb SET bild1=%s, bild2=%s, bild3=%s, bild4=%s, bild5=%s WHERE id=%s",
                         tuple(bilder) + (row['betrieb_id'],))
        self.cur.execute("UPDATE bericht SET bilder_vorschlag=NULL, ts=ts WHERE id=%s", (id,))
        self.con.commit()
        self.logging(user, "", "Fotos aus Bericht %s übernommen" % id, "UPDATE", row['betrieb_id'])
        return True

    def discard_bericht_bilder(self, id, user=None):
        """Vorgemerkte Fotos eines Berichts verwerfen und die Dateien löschen."""
        self.con.ping()
        self.cur.execute("SELECT bilder_vorschlag FROM bericht WHERE id=%s", (id,))
        row = self.cur.fetchone()
        if not row or not row['bilder_vorschlag']:
            return False
        for name in row['bilder_vorschlag'].split(','):
            name = os.path.basename(name)
            for f in (name, name.rsplit('.', 1)[0] + "-thumbnail.jpg"):
                path = os.path.join(helper.UPLOAD_FOLDER, 'images', f)
                if name and os.path.isfile(path):
                    os.unlink(path)
        self.cur.execute("UPDATE bericht SET bilder_vorschlag=NULL, ts=ts WHERE id=%s", (id,))
        self.con.commit()
        if user:
            self.logging(user, "", "Fotos aus Bericht verworfen", "UPDATE", id)
        return True


    def get_all_bericht_by_betrieb(self, id):
        try:
            self.cur.execute("SELECT * FROM bericht WHERE betrieb_id=%s", (id,))
            berichte = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return berichte


    def get_all_berichte(self):
        try:
            self.cur.execute("SELECT * FROM bericht ORDER BY ts DESC")
            berichte = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return berichte

    def delete_bericht(self, id):
        try:
            #get all files
            self.cur.execute("SELECT dokument FROM bericht WHERE id=%s", (id,))
            dokument = self.cur.fetchall()
            #delete files
            if dokument[0]["dokument"]:
                print("remove image from:" + helper.UPLOAD_FOLDER + str(dokument[0]["dokument"]))
                # remove only if file exists
                if os.path.isfile(helper.UPLOAD_FOLDER + "/berichte/" + str(dokument[0]["dokument"])):
                    print("removing file")
                    os.unlink(helper.UPLOAD_FOLDER + "/berichte/" + str(dokument[0]["dokument"]))

            self.discard_bericht_bilder(id)
            sql_delete = "DELETE FROM bericht WHERE id=%s"
            self.cur.execute(sql_delete, (id,))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Bericht gelöscht", "DELETE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def delete_old_images(self, betrieb_id):
        try:
            self.cur.execute("SELECT bild1, bild2, bild3, bild4, bild5 FROM betrieb WHERE id=%s", (betrieb_id,))
            bilder = self.cur.fetchall()
            for bild in ["bild1", "bild2", "bild3", "bild4", "bild5"]:
                if bilder[0][bild]:
                    print("remoe image from:" + helper.UPLOAD_FOLDER + str(bilder[0][bild]))
                    os.unlink(helper.UPLOAD_FOLDER + "/images/" + str(bilder[0][bild]))
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def update_bericht(self, addbericht, id, betrieb_id, ip):
        try:
            sql_update = "UPDATE bericht SET bericht=%s, vorname=%s, nachname=%s, email=%s, dokument=%s WHERE id=%s"
            self.cur.execute(sql_update,
                         (addbericht.bericht.data,
                          addbericht.vorname.data,
                          addbericht.nachname.data,
                          addbericht.email.data,
                          addbericht.doc,
                          id
                          ))
            self.con.commit()
            #update images on betrieb (nur wenn neue Bilder hochgeladen wurden)
            if not addbericht.bild1:
                self.logging(session['username'], ip, "Bericht aktualisiert", "UPDATE", id)
                return
            sql_updatebet = "UPDATE betrieb SET bild1=%s, bild2=%s, bild3=%s, bild4=%s, bild5=%s WHERE id=%s"
            self.cur.execute(sql_updatebet,
                         (addbericht.bild1,
                          addbericht.bild2,
                          addbericht.bild3,
                          addbericht.bild4,
                          addbericht.bild5,
                          int(betrieb_id)
                          ))
            self.con.commit()
            #logging
            self.logging(session['username'], ip, "Betrieb Update", "UPDATE", betrieb_id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def get_betriebid_bybericht(self,id):
        try:
            self.cur.execute("SELECT betrieb_id FROM bericht WHERE id=%s", (id,))
            betrieb_id = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return betrieb_id[0]["betrieb_id"]

    def get_bericht_data(self, id):
        try:
            self.cur.execute("SELECT * FROM bericht WHERE id=%s", (id,))
            bericht = self.cur.fetchall()
        except Exception as e:
            print(e)
        finally:
            return bericht

    #add add_request_betrieb from RequestBetrieb form  to betrieb and set request=1
    def add_request_betrieb(self, addrequest, ip):
        try:
            self.cur.execute("INSERT INTO betrieb(name, inhaber_v, inhaber_n, tel, email, adresse, plz, ort, land, region, url)"
                             "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                                (addrequest.name.data,
                                addrequest.inhaber_v.data,
                                addrequest.inhaber_n.data,
                                addrequest.tel.data,
                                addrequest.email.data,
                                addrequest.adresse.data,
                                addrequest.plz.data,
                                addrequest.ort.data,
                                addrequest.land.data,
                                addrequest.region.data,
                                addrequest.url.data
                                )
                            )
            self.con.commit()
            myid = self.cur.lastrowid
            #update betriebsart
            for bsa in addrequest.betriebsart.data:
                self.cur.execute("INSERT INTO betrieb_betriebsart(betriebsart_id, betrieb_id)"
                                 "VALUES (%s, %s)",
                                 (bsa, myid)
                                 )
            self.con.commit()
            #update request
            sql_update = "UPDATE betrieb SET request=1 WHERE id=%s"
            self.cur.execute(sql_update, (myid,))
            self.con.commit()
            #logging
            self.logging('Schüler', ip, "Betrieb Anfrage gestellt", "INSERT", myid)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def list_request_betrieb(self):
        try:
            self.cur.execute("SELECT * FROM betrieb WHERE request=1")
            betrieb = self.cur.fetchall()
        except Exception as e:
            print(e)
            raise
        finally:
            return betrieb

    # add accept_request_betrieb
    def accept_request_betrieb(self, id):
        try:
            #update request
            sql_update = "UPDATE betrieb SET request=0 WHERE id=%s"
            self.cur.execute(sql_update, (id,))
            # Koordinaten ergaenzen, falls noch keine vorhanden (Vorschlaege haben keine)
            self.cur.execute("SELECT lat, lng, adresse, plz, ort, land, region FROM betrieb WHERE id=%s", (id,))
            row = self.cur.fetchone() or {}
            if row and row.get('lat') in (None, ''):
                coords = LocationName(row.get('ort'), row.get('land'), row.get('adresse'), row.get('plz'), row.get('region'))
                if isinstance(coords, tuple):
                    self.cur.execute("UPDATE betrieb SET lat=%s, lng=%s WHERE id=%s", (coords[0], coords[1], id))
            self.con.commit()
            #logging
            self.logging(session['username'], "", "Betrieb Anfrage akzeptiert", "UPDATE", id)
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    # check if check_email_exists in Betrieb
    def check_email_exists_in_betrieb(self, email):
        try:
            self.cur.execute("SELECT * FROM betrieb WHERE email=%s", (email,))
            result = self.cur.fetchall()
            if len(result) > 0:
                return True
            else:
                return False
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise

    def count_requests(self):
        self.cur.execute("SELECT COUNT(*) AS n FROM betrieb WHERE request=1")
        row = self.cur.fetchone()
        self.con.close()
        return int(row['n']) if row else 0

    def next_betrieb_id(self, id):
        self.cur.execute("SELECT MIN(id) AS id FROM betrieb WHERE id > %s AND request=0", (id,))
        row = self.cur.fetchone()
        self.con.close()
        return row['id'] if row and row['id'] else None

    def count_failed_logins(self, ip, action, minutes=15):
        """Anzahl fehlgeschlagener Logins einer IP fuer einen Login-Typ im Zeitfenster."""
        self.con.ping()
        self.cur.execute("SELECT COUNT(*) AS n FROM logging WHERE ip=%s AND text='FalseLogin' AND action=%s "
                         "AND ts >= NOW() - INTERVAL %s MINUTE", (ip, action, int(minutes)))
        row = self.cur.fetchone()
        return int(row['n']) if row else 0

    def get_session_user(self, username):
        """Passwort-Hash und Admin-Status für die Prüfung einer laufenden Sitzung."""
        self.con.ping()
        self.cur.execute("SELECT password, isadmin FROM users WHERE username=%s", (username,))
        return self.cur.fetchone()

    # --- Zwei-Faktor-Anmeldung (TOTP) ---------------------------------------------------------
    def get_totp(self, username):
        """{'totp_secret', 'totp_last_step'} eines Benutzers oder None."""
        self.con.ping()
        self.cur.execute("SELECT totp_secret, totp_last_step FROM users WHERE username=%s", (username,))
        return self.cur.fetchone()

    def set_totp(self, username, secret, last_step=None):
        """2FA einschalten (secret) bzw. ausschalten (secret=None)."""
        self.con.ping()
        self.cur.execute("UPDATE users SET totp_secret=%s, totp_last_step=%s WHERE username=%s",
                         (secret, last_step, username))
        self.con.commit()

    def set_totp_last_step(self, username, step):
        """Zuletzt verwendeten Zeitschritt merken - jeder Code gilt nur einmal."""
        self.con.ping()
        self.cur.execute("UPDATE users SET totp_last_step=%s WHERE username=%s", (step, username))
        self.con.commit()

    def reset_totp_by_id(self, id):
        self.con.ping()
        self.cur.execute("UPDATE users SET totp_secret=NULL, totp_last_step=NULL WHERE id=%s", (id,))
        self.con.commit()

    def logging(self, user, ip, text, action, register_id):
        self.con.ping()
        self.cur.execute("INSERT INTO logging(user, ip, text, action, register_id) VALUES (%s, %s, %s, %s, %s)", (user, ip, text, action, register_id))
        self.con.commit()

    def get_audit_logs(self, reg_id):
        try:
            if reg_id == 0 or reg_id == None:
                sqlstring = "SELECT * FROM logging ORDER BY ts DESC LIMIT 500"
            else:
                sqlstring = "SELECT * FROM logging WHERE register_id=%s ORDER BY ts DESC LIMIT 500" % (int(reg_id),)
            self.cur.execute(sqlstring)
            logs = self.cur.fetchall()
        except (pymysql.Error, pymysql.Warning) as e:
            print(e)
            raise
        finally:
            self.cur.close()
            self.con.close()
            return logs
