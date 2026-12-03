-- Shop contract 26.10.2026 §7.2: record the first verified admission.
-- Apply after shop_install.sql, before serving the updated checkout.
SET @shop_admission_ddl := IF(EXISTS (
    SELECT 1 FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='vs_shop_seller_settings'
      AND COLUMN_NAME='first_admitted_at'
), 'DO 0', 'ALTER TABLE vs_shop_seller_settings ADD COLUMN first_admitted_at DATETIME NULL');
PREPARE shop_admission_stmt FROM @shop_admission_ddl;
EXECUTE shop_admission_stmt;
DEALLOCATE PREPARE shop_admission_stmt;

-- Keep only the earliest structured company approval when the parallel staff
-- journal corroborates it and no historical order predates the recorded approval.
-- Missing or conflicting legacy evidence leaves NULL. Do not change seller update time.
UPDATE vs_shop_seller_settings s
JOIN (
    SELECT company_id,MIN(created_at) AS first_at
    FROM vs_shop_seller_log
    WHERE action='admin.approve' AND entity='company' AND entity_id=company_id
    GROUP BY company_id
) first_approval ON first_approval.company_id=s.company_id
SET s.first_admitted_at=first_approval.first_at,s.updated_at=s.updated_at
WHERE s.first_admitted_at IS NULL
  AND first_approval.first_at<=NOW()
  AND EXISTS (
      SELECT 1 FROM vs_shop_seller_log evidence
      JOIN vs_shop_admin_log corroboration
        ON corroboration.action='seller.approve' AND corroboration.entity='seller'
       AND corroboration.entity_id=CAST(evidence.company_id AS CHAR)
       AND corroboration.user_id=evidence.user_id
       AND corroboration.created_at>=evidence.created_at
       AND corroboration.created_at<evidence.created_at+INTERVAL 1 MINUTE
       AND RIGHT(corroboration.note,CHAR_LENGTH(evidence.note))=evidence.note
      WHERE evidence.company_id=s.company_id AND evidence.action='admin.approve'
        AND evidence.entity='company' AND evidence.entity_id=s.company_id
        AND evidence.created_at=first_approval.first_at
        AND evidence.user_id>0 AND evidence.note<>''
  )
  AND NOT EXISTS (
      SELECT 1 FROM vs_shop_orders o WHERE o.company_id=s.company_id AND o.created_at<first_approval.first_at
  );
