-- Скользящие лимиты OTP и короткий необязательный журнал событий входа.
CREATE TABLE IF NOT EXISTS vs_shop_auth_requests (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  phone_key CHAR(64) NOT NULL,
  ip_hash CHAR(64) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_auth_requests_ip_created (ip_hash, created_at),
  KEY idx_auth_requests_phone_created (phone_key, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS vs_shop_auth_security_log (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  dedupe_key CHAR(64) NOT NULL,
  phone_masked VARCHAR(100) NOT NULL,
  ip_address VARCHAR(45) NOT NULL DEFAULT '',
  reason VARCHAR(48) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_auth_security_dedupe (dedupe_key),
  KEY idx_auth_security_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
