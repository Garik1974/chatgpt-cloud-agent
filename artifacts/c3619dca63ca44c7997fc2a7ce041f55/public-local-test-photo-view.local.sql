-- Requires the locked view owner created by public-grants.local.sql.
GRANT SELECT (id, listing_id, user_id, draft_id, file, file_sha256)
    ON viksale_board_20261115.vs_addad_photos TO 'vs_board_public_view'@'localhost';
GRANT SELECT (id, listing_id, user_id, kind)
    ON viksale_board_20261115.vs_addad_drafts TO 'vs_board_public_view'@'localhost';

GRANT SELECT (expires_at) ON viksale_board_20261115.ads TO 'vs_board_public_view'@'localhost';

CREATE OR REPLACE DEFINER = 'vs_board_public_view'@'localhost' SQL SECURITY DEFINER VIEW viksale_board_20261115.vs_local_active_photos AS
SELECT a.id AS ad_id,p.id AS photo_id,p.file,p.file_sha256,j.position,j.rotation
FROM viksale_board_20261115.ads a
JOIN JSON_TABLE(a.custom_data,'$.pending_photos[*]' COLUMNS (
  position FOR ORDINALITY,
  photo_id BIGINT UNSIGNED PATH '$.id',
  rotation INT PATH '$.rot'
)) j
JOIN viksale_board_20261115.vs_addad_photos p
  ON p.listing_id=a.id AND p.user_id=a.user_account_id AND p.id=j.photo_id
JOIN viksale_board_20261115.vs_addad_drafts d
  ON d.id=p.draft_id AND d.listing_id=a.id AND d.user_id=a.user_account_id AND d.kind='draft'
WHERE a.status='active' AND (a.expires_at IS NULL OR a.expires_at > UTC_TIMESTAMP())
  AND JSON_EXTRACT(a.custom_data,'$.local_test')=TRUE;

GRANT SELECT ON viksale_board_20261115.vs_local_active_photos TO 'vs_new_board_public'@'127.0.0.1';
