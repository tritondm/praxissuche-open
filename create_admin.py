#!/usr/bin/env python3
"""Legt einen Admin für den Verwaltungsbereich an (bzw. setzt dessen Passwort neu).

    python3 create_admin.py <benutzername> <vorname> <nachname> <email>

Das Passwort wird abgefragt und nur als Hash gespeichert.
"""
import getpass
import sys

import pymysql
from werkzeug.security import generate_password_hash

import config


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    username, firstname, lastname, email = sys.argv[1:]
    pw = getpass.getpass("Passwort: ")
    if len(pw) < 12 or pw != getpass.getpass("Passwort wiederholen: "):
        sys.exit("Passwörter stimmen nicht überein oder sind kürzer als 12 Zeichen.")
    con = pymysql.connect(host=config.db_host, port=int(getattr(config, 'db_port', 3306)),
                          user=config.db_user, password=config.db_password,
                          database=config.db_db, charset='utf8mb4')
    with con, con.cursor() as cur:
        cur.execute(
            "INSERT INTO users (username, password, firstname, lastname, email, isadmin) VALUES (%s, %s, %s, %s, %s, 1) "
            "ON DUPLICATE KEY UPDATE password=VALUES(password), isadmin=1",
            (username, generate_password_hash(pw, method='scrypt'), firstname, lastname, email))
        con.commit()
    print("Admin '%s' angelegt." % username)


if __name__ == '__main__':
    main()
