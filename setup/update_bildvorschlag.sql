-- Nur für bestehende Installationen: Fotos aus Schülerberichten werden erst nach Freigabe beim Betrieb angezeigt.
ALTER TABLE bericht
  ADD COLUMN IF NOT EXISTS `bilder_vorschlag` varchar(600) DEFAULT NULL AFTER `email`;
