-- Praxissuche: Datenbankschema (MariaDB/MySQL)
-- Einspielen: mysql praxissuche < setup/schema.sql
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;


CREATE TABLE `bericht` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `bericht` varchar(6000) DEFAULT NULL,
  `dokument` varchar(255) DEFAULT NULL,
  `betrieb_id` int(11) DEFAULT NULL,
  `vorname` varchar(100) DEFAULT NULL,
  `nachname` varchar(100) DEFAULT NULL,
  `email` varchar(100) DEFAULT NULL,
  `bilder_vorschlag` varchar(600) DEFAULT NULL,
  `ts` timestamp NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
CREATE TABLE `betrieb` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(255) DEFAULT NULL,
  `inhaber_v` varchar(255) DEFAULT NULL,
  `inhaber_n` varchar(255) DEFAULT NULL,
  `tel` varchar(255) DEFAULT NULL,
  `email` varchar(255) DEFAULT NULL,
  `plz` varchar(255) DEFAULT NULL,
  `ort` varchar(255) DEFAULT NULL,
  `land` varchar(255) DEFAULT NULL,
  `region` varchar(255) DEFAULT NULL,
  `ts` timestamp NULL DEFAULT NULL ON UPDATE current_timestamp(),
  `comment` varchar(1000) DEFAULT NULL,
  `betriebsform` varchar(255) DEFAULT NULL,
  `produktionszweig` varchar(255) DEFAULT NULL,
  `lat` varchar(100) DEFAULT NULL,
  `lng` varchar(100) DEFAULT NULL,
  `url` varchar(255) DEFAULT NULL,
  `inhaber_t` varchar(100) DEFAULT NULL,
  `adresse` varchar(217) DEFAULT NULL,
  `bild1` varchar(100) DEFAULT NULL,
  `bild2` varchar(100) DEFAULT NULL,
  `bild3` varchar(100) DEFAULT NULL,
  `bild4` varchar(100) DEFAULT NULL,
  `bild5` varchar(100) DEFAULT NULL,
  `request` int(1) DEFAULT 0,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
CREATE TABLE `betrieb_betriebsart` (
  `betrieb_id` int(11) NOT NULL,
  `betriebsart_id` int(11) NOT NULL,
  PRIMARY KEY (`betrieb_id`,`betriebsart_id`),
  KEY `betriebsart_id` (`betriebsart_id`),
  CONSTRAINT `betrieb_betriebsart_ibfk_1` FOREIGN KEY (`betrieb_id`) REFERENCES `betrieb` (`id`),
  CONSTRAINT `betrieb_betriebsart_ibfk_2` FOREIGN KEY (`betriebsart_id`) REFERENCES `betriebsart` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
CREATE TABLE `betriebsart` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `betriebsart` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
CREATE TABLE `details` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `betriebsform` varchar(255) DEFAULT NULL,
  `produktionszweige` varchar(500) DEFAULT NULL,
  `betriebszweige` varchar(500) DEFAULT NULL,
  `nutzflaeche` varchar(500) DEFAULT NULL,
  `tierhaltung` varchar(500) DEFAULT NULL,
  `arbeitsverhaeltnisse` varchar(500) DEFAULT NULL,
  `produktionsfaktoren` varchar(500) DEFAULT NULL,
  `bevermarktung` varchar(500) DEFAULT NULL,
  `gaestebeherbergung` varchar(500) DEFAULT NULL,
  `unfallverhuetung` varchar(500) DEFAULT NULL,
  `buchhaltung` varchar(500) DEFAULT NULL,
  `betrieb_id` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
CREATE TABLE `logging` (
  `logging_id` int(255) NOT NULL AUTO_INCREMENT,
  `user` varchar(255) DEFAULT NULL,
  `ip` varchar(255) DEFAULT NULL,
  `text` varchar(1000) DEFAULT NULL,
  `action` varchar(255) DEFAULT NULL,
  `register_id` int(30) DEFAULT NULL,
  `ts` timestamp NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`logging_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
CREATE TABLE `users` (
  `id` int(11) unsigned NOT NULL AUTO_INCREMENT,
  `username` varchar(64) NOT NULL,
  `password` varchar(253) NOT NULL DEFAULT '',
  `firstname` varchar(253) NOT NULL,
  `lastname` varchar(253) NOT NULL,
  `email` varchar(253) NOT NULL DEFAULT '',
  `isadmin` int(11) DEFAULT NULL,
  `totp_secret` varchar(64) DEFAULT NULL,
  `totp_last_step` bigint(20) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `adminname_2` (`username`),
  KEY `adminname` (`username`(32))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;


SET FOREIGN_KEY_CHECKS = 1;

-- Betriebsarten (Sparten) - frei anpassbar, auch später im Verwaltungsbereich
INSERT INTO betriebsart (betriebsart) VALUES
  ('Ackerbau'),
  ('Almwirtschaft'),
  ('B&B-Guesthouse'),
  ('Bibliothek'),
  ('Bio-Landbau'),
  ('Büro'),
  ('Campingplatz'),
  ('Dienstleistungen'),
  ('Eisproduktion'),
  ('Forschung'),
  ('Forstwirtschaft'),
  ('Gärtnerei'),
  ('Gastronomie'),
  ('Gemeinschaftsverpflegung'),
  ('Gemüsebau'),
  ('Hauswirtschaft'),
  ('Hühnerbetrieb'),
  ('Hundefriseursalon'),
  ('Hundepension'),
  ('Imkerei'),
  ('Institution und Regierung'),
  ('Kartoffelanbau'),
  ('Käserei'),
  ('Kinderbetreuung'),
  ('Krankenhaus'),
  ('Kräuterfarm'),
  ('Labor'),
  ('Landwirtschaft'),
  ('Lebensmittelproduktion'),
  ('LFI Ländliches Fortbildungsinstitut'),
  ('Maschinenring'),
  ('Metzgerei'),
  ('Milchviehbetrieb'),
  ('Mosch- und Wildbauernhof'),
  ('Outdoor Tourismus'),
  ('Pferdebetrieb,
 Reitbetrieb'),
  ('Pferdezucht'),
  ('Rinderbetrieb'),
  ('Schafbetrieb'),
  ('Schweinemast'),
  ('Tierarztpraxis'),
  ('Wasseraufsicht'),
  ('Ziegenbetrieb');
