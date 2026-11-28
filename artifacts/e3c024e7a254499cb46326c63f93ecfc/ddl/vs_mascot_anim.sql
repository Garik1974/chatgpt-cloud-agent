CREATE TABLE `vs_mascot_anim` (
  `id` tinyint unsigned NOT NULL,
  `on_flag` tinyint(1) NOT NULL DEFAULT '1',
  `scenario` tinyint unsigned NOT NULL DEFAULT '1',
  `updated_by` int unsigned DEFAULT NULL,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  CONSTRAINT `vs_mascot_anim_sc` CHECK ((`scenario` between 1 and 3))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci