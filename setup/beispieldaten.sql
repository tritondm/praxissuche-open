-- Erfundene Beispielbetriebe und -berichte zum Ausprobieren (nach schema.sql einspielen).
-- Alle Namen, Adressen und Kontaktdaten sind frei erfunden.
SET NAMES utf8mb4;

INSERT INTO betrieb (id, name, inhaber_v, inhaber_n, tel, email, adresse, plz, ort, land, region, lat, lng, request) VALUES
  (1, 'Alpenkäserei Beispieltal', 'Josef', 'Muster', '+43 000 000000', 'info@example.org', 'Beispielweg 1', '6290', 'Mayrhofen', 'Österreich', 'Tirol', '47.1667', '11.8667', 0),
  (2, 'Bergbauernhof Allgäu', 'Klara', 'Muster', '+49 000 000000', 'hof@example.org', 'Musterstraße 5', '87561', 'Oberstdorf', 'Deutschland', 'Bayern', '47.4097', '10.2792', 0),
  (3, 'Biohof Wiesengrund', 'Maria', 'Probst', '+43 000 000001', 'bio@example.org', 'Wiesenweg 3', '5600', 'St. Johann im Pongau', 'Österreich', 'Salzburg', '47.3500', '13.2000', 0),
  (4, 'Fjordgård Demo', 'Ingrid', 'Eksempel', '+47 000 00000', 'gard@example.org', 'Fjordvegen 7', '5750', 'Odda', 'Norwegen', 'Vestland', '60.0690', '6.5460', 0);

INSERT INTO betrieb_betriebsart (betrieb_id, betriebsart_id)
SELECT b.id, a.id FROM betrieb b JOIN betriebsart a ON
     (b.id = 1 AND a.betriebsart IN ('Käserei', 'Lebensmittelproduktion'))
  OR (b.id = 2 AND a.betriebsart IN ('Milchviehbetrieb', 'Rinderbetrieb'))
  OR (b.id = 3 AND a.betriebsart IN ('Bio-Landbau', 'Gemüsebau', 'Hühnerbetrieb'))
  OR (b.id = 4 AND a.betriebsart IN ('Outdoor Tourismus', 'Schafbetrieb'));

INSERT INTO bericht (bericht, betrieb_id, vorname, nachname, email) VALUES
  ('Ich habe acht Wochen in der Käserei mitgearbeitet: Milchannahme, Käsepflege im Keller und Verkauf im Hofladen. Unterkunft im eigenen Zimmer, sehr nette Familie. Klare Empfehlung!', 1, 'Max', 'Beispiel', 'max.beispiel@example.org'),
  ('Viel Arbeit im Stall, dafür habe ich enorm viel gelernt. Wochenenden waren meistens frei.', 2, 'Lena', 'Muster', 'lena.muster@example.org');
