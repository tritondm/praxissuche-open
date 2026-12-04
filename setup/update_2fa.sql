-- Nur für bestehende Installationen: Spalten für die optionale Zwei-Faktor-Anmeldung (TOTP) ergänzen.
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS `totp_secret` varchar(64) DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS `totp_last_step` bigint(20) DEFAULT NULL;
