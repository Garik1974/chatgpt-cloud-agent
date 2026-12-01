"""AP008 read-only presence inventory for persisted working-key dependencies.
INERT until root review binds JOB_ID. Nine constant SELECTs return booleans only.
No key/config reads, decryption, PHP, application requests, file inventory or writes.
"""
import contextlib
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

JOB_ID = '1639faa7428e49dd95f92a498cc81646'
SOURCE_PROJECT_COMMIT = "281f7065de18a26eb4cf0563e44bf8e77248b5e9"
SCHEMA_PAGE_SIZE = 100
DEADLINE_SECONDS = 210
MAX_QUERY_BYTES = 4096
LIMITS = {"capabilities": 1, "db_ping": 1, "db_schema": 20, "db_query": 9}
QUERY_SPECS = [{'id': 'private_profile',
  'table': 'vs_user_prefs',
  'required_columns': {'prefs': ['json']},
  'sql': "SELECT EXISTS(SELECT 1 FROM vs_user_prefs WHERE JSON_CONTAINS_PATH(prefs, 'one', ?) = 1 LIMIT 1) "
         "AS namespace_exists, EXISTS(SELECT 1 FROM vs_user_prefs WHERE JSON_CONTAINS_PATH(prefs, 'one', ?) "
         "= 1 AND JSON_TYPE(JSON_EXTRACT(prefs, ?)) <> 'NULL' LIMIT 1) AS identity_value_exists, "
         "EXISTS(SELECT 1 FROM vs_user_prefs WHERE JSON_CONTAINS_PATH(prefs, 'one', ?) = 1 AND "
         "JSON_TYPE(JSON_EXTRACT(prefs, ?)) <> 'OBJECT' LIMIT 1) AS malformed_namespace_exists",
  'params': ['$."owner64.private_profile.v1"',
             '$."owner64.private_profile.v1".identity',
             '$."owner64.private_profile.v1".identity',
             '$."owner64.private_profile.v1"',
             '$."owner64.private_profile.v1"'],
  'fields': ['namespace_exists', 'identity_value_exists', 'malformed_namespace_exists'],
  'dependency_fields': ['identity_value_exists'],
  'history_fields': ['namespace_exists', 'malformed_namespace_exists'],
  'source_refs': ['lib/owner/VsOwnerProfile.php:9,56-87,121-143,162-187,196-199']},
 {'id': 'checks',
  'table': 'vs_owner64_checks',
  'required_columns': {'fields_enc': ['char',
                                      'varchar',
                                      'tinytext',
                                      'text',
                                      'mediumtext',
                                      'longtext',
                                      'enum',
                                      'binary',
                                      'varbinary',
                                      'tinyblob',
                                      'blob',
                                      'mediumblob',
                                      'longblob'],
                       'fio_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob'],
                       'obj_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob'],
                       'status': ['char', 'varchar', 'tinytext', 'text', 'mediumtext', 'longtext', 'enum'],
                       'vault_id': ['tinyint', 'smallint', 'mediumint', 'int', 'integer', 'bigint']},
  'sql': 'SELECT EXISTS(SELECT 1 FROM vs_owner64_checks LIMIT 1) AS any_checks, EXISTS(SELECT 1 FROM '
         'vs_owner64_checks WHERE fields_enc IS NOT NULL OR fio_hmac IS NOT NULL OR obj_hmac IS NOT NULL '
         'LIMIT 1) AS working_artifact_exists, EXISTS(SELECT 1 FROM vs_owner64_checks WHERE vault_id IS NOT '
         "NULL OR status IN ('approved','rejected','revoked','expired','withdrawn') LIMIT 1) AS "
         'completed_or_archived_checks',
  'params': [],
  'fields': ['any_checks', 'working_artifact_exists', 'completed_or_archived_checks'],
  'dependency_fields': ['working_artifact_exists'],
  'history_fields': ['any_checks', 'completed_or_archived_checks'],
  'source_refs': ['lib/owner/VsOwnerBots.php:62-69,81-110,145-163', 'lib/owner/VsOwnerVault.php:86-108']},
 {'id': 'ocr_credentials',
  'table': 'vs_owner64_settings',
  'required_columns': {'k': ['char', 'varchar', 'tinytext', 'text', 'mediumtext', 'longtext', 'enum'],
                       'v': ['char',
                             'varchar',
                             'tinytext',
                             'text',
                             'mediumtext',
                             'longtext',
                             'enum',
                             'binary',
                             'varbinary',
                             'tinyblob',
                             'blob',
                             'mediumblob',
                             'longblob']},
  'sql': "SELECT EXISTS(SELECT 1 FROM vs_owner64_settings WHERE k LIKE 'ocr.key.%' LIMIT 1) AS "
         "key_namespace_exists, EXISTS(SELECT 1 FROM vs_owner64_settings WHERE k LIKE 'ocr.key.%' AND v IS "
         'NOT NULL AND OCTET_LENGTH(v) > 0 LIMIT 1) AS nonempty_key_value_exists, EXISTS(SELECT 1 FROM '
         "vs_owner64_settings WHERE k LIKE 'ocr.mask.%' LIMIT 1) AS mask_namespace_exists",
  'params': [],
  'fields': ['key_namespace_exists', 'nonempty_key_value_exists', 'mask_namespace_exists'],
  'dependency_fields': ['nonempty_key_value_exists'],
  'history_fields': ['key_namespace_exists', 'mask_namespace_exists'],
  'source_refs': ['lib/owner/VsOwnerDocs.php:21-61']},
 {'id': 'vault',
  'table': 'vs_owner64_vault',
  'required_columns': {'fio_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob'],
                       'vin_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob'],
                       'cad_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob'],
                       'inn_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob'],
                       'payload_enc': ['char',
                                       'varchar',
                                       'tinytext',
                                       'text',
                                       'mediumtext',
                                       'longtext',
                                       'enum',
                                       'binary',
                                       'varbinary',
                                       'tinyblob',
                                       'blob',
                                       'mediumblob',
                                       'longblob'],
                       'files_json': ['json', 'text', 'mediumtext', 'longtext']},
  'sql': 'SELECT EXISTS(SELECT 1 FROM vs_owner64_vault LIMIT 1) AS any_vault, EXISTS(SELECT 1 FROM '
         'vs_owner64_vault WHERE fio_hmac IS NOT NULL OR vin_hmac IS NOT NULL OR cad_hmac IS NOT NULL OR '
         'inn_hmac IS NOT NULL LIMIT 1) AS working_hmac_exists, EXISTS(SELECT 1 FROM vs_owner64_vault WHERE '
         'payload_enc IS NOT NULL LIMIT 1) AS archive_cipher_exists, EXISTS(SELECT 1 FROM vs_owner64_vault '
         'WHERE files_json IS NOT NULL LIMIT 1) AS file_reference_exists',
  'params': [],
  'fields': ['any_vault', 'working_hmac_exists', 'archive_cipher_exists', 'file_reference_exists'],
  'dependency_fields': ['working_hmac_exists'],
  'history_fields': ['any_vault', 'archive_cipher_exists', 'file_reference_exists'],
  'source_refs': ['lib/owner/VsOwnerVault.php:19-61,86-118,216-217,464-482']},
 {'id': 'vehicle_registry',
  'table': 'vs_vehicle_registry',
  'required_columns': {'vin_hmac': ['char',
                                    'varchar',
                                    'tinytext',
                                    'text',
                                    'mediumtext',
                                    'longtext',
                                    'enum',
                                    'binary',
                                    'varbinary',
                                    'tinyblob',
                                    'blob',
                                    'mediumblob',
                                    'longblob']},
  'sql': 'SELECT EXISTS(SELECT 1 FROM vs_vehicle_registry LIMIT 1) AS any_registry, EXISTS(SELECT 1 FROM '
         'vs_vehicle_registry WHERE vin_hmac IS NOT NULL LIMIT 1) AS working_hmac_exists',
  'params': [],
  'fields': ['any_registry', 'working_hmac_exists'],
  'dependency_fields': ['working_hmac_exists'],
  'history_fields': ['any_registry'],
  'source_refs': ['lib/owner/VsOwnerDocs.php:405-412', 'api/v7/lk-owner.php:63']},
 {'id': 'badges',
  'table': 'vs_owner64_badges',
  'required_columns': {'active': ['tinyint', 'smallint', 'mediumint', 'int', 'integer', 'bigint']},
  'sql': 'SELECT EXISTS(SELECT 1 FROM vs_owner64_badges LIMIT 1) AS any_badges, EXISTS(SELECT 1 FROM '
         'vs_owner64_badges WHERE active = 1 LIMIT 1) AS active_badges_exist',
  'params': [],
  'fields': ['any_badges', 'active_badges_exist'],
  'dependency_fields': [],
  'history_fields': ['any_badges', 'active_badges_exist'],
  'source_refs': ['lib/owner/VsOwnerCore.php:316-346', 'lib/owner/VsOwnerDocs.php:391-393']},
 {'id': 'company',
  'table': 'vs_owner64_company',
  'required_columns': {'status': ['char', 'varchar', 'tinytext', 'text', 'mediumtext', 'longtext', 'enum']},
  'sql': 'SELECT EXISTS(SELECT 1 FROM vs_owner64_company LIMIT 1) AS any_company_checks, EXISTS(SELECT 1 '
         "FROM vs_owner64_company WHERE status = 'approved' LIMIT 1) AS approved_company_exists",
  'params': [],
  'fields': ['any_company_checks', 'approved_company_exists'],
  'dependency_fields': [],
  'history_fields': ['any_company_checks', 'approved_company_exists'],
  'source_refs': ['lib/owner/VsOwnerBank.php:131-141,212-219', 'lib/owner/VsOwnerVault.php:112-118']},
 {'id': 'backup_history',
  'table': 'vs_owner64_runs',
  'required_columns': {'bot': ['char', 'varchar', 'tinytext', 'text', 'mediumtext', 'longtext', 'enum'],
                       'ok': ['tinyint', 'smallint', 'mediumint', 'int', 'integer', 'bigint']},
  'sql': "SELECT EXISTS(SELECT 1 FROM vs_owner64_runs WHERE bot = 'owner_vault_backup' LIMIT 1) AS "
         "backup_run_exists, EXISTS(SELECT 1 FROM vs_owner64_runs WHERE bot = 'owner_vault_backup' AND ok = "
         '1 LIMIT 1) AS successful_backup_run_exists',
  'params': [],
  'fields': ['backup_run_exists', 'successful_backup_run_exists'],
  'dependency_fields': [],
  'history_fields': ['backup_run_exists', 'successful_backup_run_exists'],
  'source_refs': ['lib/owner/VsOwnerBots.php:125-132', 'lib/owner/VsOwnerVault.php:464-482']},
 {'id': 'profile_audit',
  'table': 'vs_lk_audit',
  'required_columns': {'action': ['char', 'varchar', 'tinytext', 'text', 'mediumtext', 'longtext', 'enum']},
  'sql': "SELECT EXISTS(SELECT 1 FROM vs_lk_audit WHERE action = 'owner_profile_save' LIMIT 1) AS "
         "profile_save_audit_exists, EXISTS(SELECT 1 FROM vs_lk_audit WHERE action = 'owner_profile_clear' "
         'LIMIT 1) AS profile_clear_audit_exists',
  'params': [],
  'fields': ['profile_save_audit_exists', 'profile_clear_audit_exists'],
  'dependency_fields': [],
  'history_fields': ['profile_save_audit_exists', 'profile_clear_audit_exists'],
  'source_refs': ['lib/owner/VsOwnerProfile.php:185-186', 'api/v7/_lk_common.php:111-118,302-309']}]
TARGETS = frozenset(s["table"] for s in QUERY_SPECS)


class Stop(Exception):
    pass

class Discard:
    def write(self, value):
        return len(value)

    def flush(self):
        pass

def require(value, code):
    if not value:
        raise Stop(code)

def shape(value):
    """Only top-level key/type names; never repr or arbitrary response values."""
    if type(value) is not dict:
        return {"type": type(value).__name__}
    fields = []
    for key, val in list(value.items())[:30]:
        safe = key if type(key) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", key) else "OMITTED_FIELD"
        fields.append({"key": safe, "type": type(val).__name__})
    return {"type": "dict", "fields": fields, "more_fields": len(value) > 30}

def number(value, code, low=0, high=9007199254740991):
    require(type(value) is int or (type(value) is str and re.fullmatch(r"0|[1-9][0-9]{0,15}", value)), code)
    result = int(value)
    require(low <= result <= high, code)
    return result

def bit(value, code):
    return bool(number(value, code, 0, 1))

def index_columns(raw):
    # Whole-column unique keys only. Prefix/expression indexes do not prove uniqueness.
    parts = raw.split(",")
    cols = []
    for part in parts:
        m = re.fullmatch(r"\s*`([A-Za-z_][A-Za-z0-9_]*)`\s*(?:ASC|DESC)?\s*", part, re.I)
        require(m is not None, "SCHEMA_INDEX_UNSUPPORTED")
        cols.append(m.group(1))
    return cols

def metadata(table, create_sql):
    """Parse canonical SHOW CREATE TABLE metadata; redact all string literals."""
    require(type(create_sql) is str and 0 < len(create_sql.encode("utf-8")) <= 131072, "SCHEMA_CREATE_SQL_SHAPE")
    require(re.match(r"\s*CREATE TABLE `" + re.escape(table) + r"`\s*\(", create_sql, re.I), "SCHEMA_CREATE_TABLE_MISMATCH")
    literal = r"'(?:\\.|''|[^'\\])*'|\"(?:\\.|\"\"|[^\"\\])*\""
    redacted = re.sub(literal, "'<redacted_literal>'", create_sql)
    columns, unique_keys, foreign_keys = {}, [], []
    for line in redacted.splitlines():
        cm = re.match(r"\s*`([A-Za-z_][A-Za-z0-9_]*)`\s+(.+?)(?:,\s*)?$", line)
        if cm:
            name, definition = cm.groups()
            require(name not in columns, "SCHEMA_DUPLICATE_COLUMN")
            tm = re.match(r"([A-Za-z]+)(?:\(([0-9]+)(?:,[0-9]+)?\))?", definition)
            require(tm is not None, "SCHEMA_COLUMN_TYPE")
            columns[name] = {
                "type": tm.group(1).lower(),
                "unsigned": bool(re.search(r"\bunsigned\b", definition, re.I)),
                "nullable": not bool(re.search(r"\bNOT NULL\b", definition, re.I)),
                "has_default": bool(re.search(r"\bDEFAULT\b", definition, re.I)),
                "auto_increment": bool(re.search(r"\bAUTO_INCREMENT\b", definition, re.I)),
                "on_update": bool(re.search(r"\bON UPDATE\b", definition, re.I)),
                "definition_sql_literals_redacted": definition,
            }
        um = re.match(r"\s*(PRIMARY KEY|UNIQUE KEY `[^`]+`)\s*\(([^)]+)\)", line, re.I)
        if um:
            unique_keys.append({"primary": um.group(1).upper() == "PRIMARY KEY", "columns": index_columns(um.group(2))})
        fm = re.search(r"FOREIGN KEY\s*\(([^)]+)\)\s+REFERENCES\s+`([A-Za-z_][A-Za-z0-9_]*)`\s*\(([^)]+)\)", line, re.I)
        if fm:
            foreign_keys.append({"columns": index_columns(fm.group(1)), "referenced_table": fm.group(2), "referenced_columns": index_columns(fm.group(3))})
    require(columns, "SCHEMA_COLUMNS_ABSENT")
    engine = re.search(r"\bENGINE=([A-Za-z0-9_]+)", redacted, re.I)
    return {"table": table, "create_sql_sha256": hashlib.sha256(create_sql.encode("utf-8")).hexdigest(),
            "create_sql_literals_redacted": redacted, "columns": columns,
            "unique_keys": unique_keys, "foreign_keys": foreign_keys,
            "engine": engine.group(1) if engine else None}

def safe_error_classification(exc):
    """Matched fixed tokens only; no text, attributes, status URL or endpoint escapes."""
    categories = {
        "network": r"\b(network|connection|connect|dns|unreachable)\b|name resolution|соедин[её]н|подключени",
        "timeout": r"\b(timeout|timedout)\b|timed out|deadline exceeded|тайм[- ]?аут|ист[её]кло время|время ожидания ист[её]кл",
        "authentication": r"\b(authentication|authorization|unauthorized|unauthenticated)\b|аутентификац|авторизац",
        "permission": r"\b(permission|forbidden|denied)\b|запрещ[её]н|отказано в доступе|нет доступа",
        "protocol": r"\b(protocol|malformed|json|decode)\b|response format",
        "configuration": r"\bnot[\t ]+configured\b|\bmissing[\t ]+configuration\b|не настроен|отсутствует конфигурац",
        "http_4xx": r"\b(?:http(?:/[12](?:\.[01])?)?(?:[\t ]+status(?:[\t ]+code)?)?|status[\t _-]*code|status)[\"']?[\t ]{0,8}[:=]?[\t ]{0,8}4[0-9]{2}\b",
        "http_5xx": r"\b(?:http(?:/[12](?:\.[01])?)?(?:[\t ]+status(?:[\t ]+code)?)?|status[\t _-]*code|status)[\"']?[\t ]{0,8}[:=]?[\t ]{0,8}5[0-9]{2}\b",
    }
    try:
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            transient = str(exc)[:8192].lower()
        matched = [name for name, pattern in categories.items() if re.search(pattern, transient)]
        del transient
        return {"matched_categories": matched or ["unknown"],
                "basis": "FIXED_TOKEN_MATCH_NOT_ROOT_CAUSE_PROOF", "raw_details_returned": False}
    except BaseException:
        return {"matched_categories": ["unknown"], "basis": "CLASSIFICATION_UNAVAILABLE",
                "raw_details_returned": False}


def prove_metadata(tables):
    require(set(tables) == TARGETS, "TARGET_TABLE_METADATA_INCOMPLETE")
    proven = {}
    for spec in QUERY_SPECS:
        cols = tables[spec["table"]]["columns"]
        require(set(spec["required_columns"]).issubset(cols), "TARGET_COLUMNS_INCOMPLETE")
        for column, allowed in spec["required_columns"].items():
            require(cols[column]["type"] in allowed, "TARGET_COLUMN_TYPE_UNSUPPORTED")
        proven[spec["id"]] = {"table": spec["table"], "required_columns_present": True,
                              "predicate_types_supported": True}
    return proven


def run():
    started = time.monotonic()
    report = {"schema": "ap008-working-key-persistence-presence/v1", "job_id": JOB_ID,
              "source_project_commit": SOURCE_PROJECT_COMMIT,
              "started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "started", "stage": "scope",
              "scope_matches": {}, "sdk_calls": {k: 0 for k in LIMITS}, "maximum_sdk_calls": sum(LIMITS.values()),
              "limits": {"schema_pages": 20, "tables_per_page": 100, "queries": 9, "query_rows": 1,
                         "query_bytes": MAX_QUERY_BYTES, "deadline_seconds": DEADLINE_SECONDS,
                         "exists_subqueries": sum(len(s["fields"]) for s in QUERY_SPECS)},
              "schema_complete": False, "inventory_complete": False, "schema_pages": [], "target_metadata": {},
              "observations": {}, "database_writes": 0, "row_locks": 0, "application_http_requests": 0,
              "php_executions": 0, "browser_actions": 0, "site_file_reads": 0, "site_file_writes": 0,
              "secret_reads": 0, "private_identity_values_returned": 0, "identifiers_returned": 0,
              "payload_values_returned": 0, "retries": 0, "key_initialization_authorized": False, "errors": []}
    out = None

    def call(name, fn):
        require(name in LIMITS and report["sdk_calls"][name] < LIMITS[name], "SDK_CALL_LIMIT")
        require(time.monotonic() - started < DEADLINE_SECONDS, "DEADLINE")
        report["sdk_calls"][name] += 1
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            value = fn()
        require(time.monotonic() - started < DEADLINE_SECONDS, "DEADLINE_AFTER_SDK")
        return value

    def query(spec):
        require(any(spec is s for s in QUERY_SPECS), "QUERY_NOT_PINNED")
        value = call("db_query", lambda: api.db_query(spec["sql"], params=spec["params"], max_rows=1, offset=0, max_bytes=MAX_QUERY_BYTES))
        report["last_response_shape"] = shape(value)
        require(type(value) is dict and type(value.get("rows")) is list, "QUERY_RESPONSE_SHAPE")
        require(value.get("has_more") is False and value.get("truncated") is False, "QUERY_INCOMPLETE")
        require(type(value.get("count")) is int and value["count"] == len(value["rows"]) == 1 and value.get("offset") == 0, "QUERY_BOUND_MISMATCH")
        row = value["rows"][0]
        report["last_row_shape"] = shape(row)
        require(type(row) is dict and set(row) == set(spec["fields"]), "QUERY_ROW_SHAPE")
        result = {field: bit(row[field], "QUERY_BOOLEAN_SHAPE") for field in spec["fields"]}
        del row, value
        return result

    try:
        require(re.fullmatch(r"[0-9a-f]{32}", JOB_ID) is not None, "ROOT_JOB_BINDING_REQUIRED")
        for name, expected in {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": "stream_224b355297",
                               "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}.items():
            report["scope_matches"][name] = os.environ.get(name) == expected
            require(report["scope_matches"][name], "SCOPE_MISMATCH")
        url = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        require(url.scheme == "https" and url.netloc == "cc131013.tw1.ru" and url.path in ("", "/") and not url.query and not url.fragment, "SITE_MISMATCH")
        root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(root.is_absolute() and root.is_dir() and not root.is_symlink(), "OUTPUT_ROOT")
        out = root / ("owner_key_inventory_" + JOB_ID)
        out.mkdir(exist_ok=False)
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
            import sbx
        api = sbx.files_v2
        report["stage"] = "capabilities"
        caps = call("capabilities", api.capabilities)
        report["last_response_shape"] = shape(caps)
        require(type(caps) is dict and type(caps.get("features")) is dict and caps["features"].get("database") is True, "DATABASE_UNAVAILABLE")
        report["database_capability"] = True
        del caps
        report["stage"] = "db_ping"
        ping = call("db_ping", api.db_ping)
        report["last_response_shape"] = shape(ping)
        require(type(ping) is dict and ping.get("connected") is True, "DATABASE_PING_FAILED")
        report["database_ping_connected"] = True
        del ping
        report["stage"] = "schema"
        seen, cursor, complete = set(), 0, False
        for page_number in range(1, LIMITS["db_schema"] + 1):
            page = call("db_schema", lambda: api.db_schema(limit=SCHEMA_PAGE_SIZE, cursor=cursor))
            report["last_response_shape"] = shape(page)
            require(type(page) is dict and type(page.get("tables")) is list and type(page.get("has_more")) is bool and "next_cursor" in page, "SCHEMA_RESPONSE_SHAPE")
            require(all(page[key] is False for key in ("truncated", "scan_truncated") if key in page), "SCHEMA_TRUNCATED")
            require(len(page["tables"]) <= SCHEMA_PAGE_SIZE, "SCHEMA_PAGE_BOUND")
            for entry in page["tables"]:
                report["last_schema_entry_shape"] = shape(entry)
                require(type(entry) is dict and type(entry.get("name")) is str and re.fullmatch(r"[A-Za-z0-9_]{1,64}", entry["name"]), "SCHEMA_TABLE_ENTRY_SHAPE")
                name = entry["name"]
                require(name not in seen, "SCHEMA_DUPLICATE_TABLE")
                seen.add(name)
                if name in TARGETS:
                    report["target_metadata"][name] = metadata(name, entry.get("create_sql"))
            report["schema_pages"].append({"number": page_number, "cursor": cursor, "table_count": len(page["tables"]),
                                           "has_more": page["has_more"],
                                           "truncation_markers_present": [key for key in ("truncated", "scan_truncated") if key in page]})
            if page["has_more"] is False:
                complete = True
                del page
                break
            require(page["tables"] and type(page["next_cursor"]) is int and page["next_cursor"] > cursor, "SCHEMA_CURSOR_INVALID")
            cursor = page["next_cursor"]
            del page
        require(complete, "SCHEMA_PAGE_LIMIT_INCOMPLETE")
        report["schema_complete"] = True
        report["schema_table_count"] = len(seen)
        del seen
        report["schema_proof"] = prove_metadata(report["target_metadata"])
        for spec in QUERY_SPECS:
            report["stage"] = "presence_" + spec["id"]
            observed = query(spec)
            report["observations"][spec["id"]] = {"table": spec["table"], "complete": True, "flags": observed,
                "query_sha256": hashlib.sha256(spec["sql"].encode("utf-8")).hexdigest()}
        report["inventory_complete"] = True
        direct = [s["id"] + "." + field for s in QUERY_SPECS for field in s["dependency_fields"]
                  if report["observations"][s["id"]]["flags"][field]]
        history = [s["id"] + "." + field for s in QUERY_SPECS for field in s["history_fields"]
                   if report["observations"][s["id"]]["flags"][field]]
        report["dependency_markers_present"] = direct
        report["history_markers_present"] = history
        report["interpretation"] = ("PERSISTED_WORKING_KEY_DEPENDENCY_MARKER_PRESENT" if direct else
                                    "PERSISTED_HISTORY_REQUIRES_RECONCILIATION" if history else
                                    "NO_REFERENCED_ARTIFACT_OBSERVED_IN_CURRENT_DATABASE")
        report["status"] = "PASS_READ_ONLY_PRESENCE_INVENTORY"
        report["stage"] = "complete"
    except BaseException as exc:
        report["status"] = "STOPPED_READ_ONLY_NO_RETRY"
        error = {"code": str(exc) if isinstance(exc, Stop) else "DETAILS_SUPPRESSED", "class": type(exc).__name__}
        if not isinstance(exc, Stop):
            error["safe_classification"] = safe_error_classification(exc)
        report["errors"].append(error)
    finally:
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        report["sdk_call_total"] = sum(report["sdk_calls"].values())
        report["queries_completed"] = len(report["observations"])
        report["unobserved_targets"] = [s["table"] for s in QUERY_SPECS if s["id"] not in report["observations"]]
        report["limitations"] = [
            "EXISTS may stop at the first match; absence can require a full underlying scan. LIMIT 1/max_rows bound returned rows, not examined rows or handler work.",
            "The 210-second deadline is checked around calls; it cannot interrupt an in-flight SDK request. The outer job timeout remains mandatory.",
            "Nine sequential SELECTs are not an atomic snapshot. Concurrent business changes and every omitted/unobserved target remain unknown.",
            "Missing tables, unsupported metadata/types, malformed response, truncation, JSON query errors and call failure STOP without fallback, retries or fabricated false/zero results.",
            "Only nine target tables metadata is retained; SQL string literals in DDL are redacted. No identifiers, FIO, phone/email, prefs, ciphertext, masks, paths or key bytes are returned by SELECTs.",
            "Non-null/namespace markers are conservative presence evidence, not ciphertext validity, proof of which key was used, successful decryption or completeness of historical retention.",
            "No key/config/env-secret/source execution or runtime file inventory occurs. Custom modules, database dumps, backups, external storage and orphan encrypted files are outside this current DB inventory.",
            "Archive payload/files use a separate vault key and backup bundles a separate backup key; archive search HMACs still use VS_OWNER_KEY.",
            "All check statuses are inspected; no native JSON parsing or active-only filter hides completed, archived or legacy checks.",
            "An all-false result does not prove a key never existed and does not authorize initialization, replacement or rotation.",
            "SDK counts are top-level calls and exclude transport, internal handler work and ordinary access logging.",
            "Exception categories use bounded fixed-token matching only; no exception text/attributes/URLs are returned and categories are not proof of root cause."
        ]
        if out is not None:
            (out / "OWNER_KEY_PERSISTENCE_INVENTORY.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"job_id": JOB_ID, "status": report["status"], "sdk_calls": report["sdk_call_total"],
                          "queries_completed": report["queries_completed"], "database_writes": 0}))
    return 0 if report["status"] == "PASS_READ_ONLY_PRESENCE_INVENTORY" else 2


if __name__ == "__main__":
    raise SystemExit(run())
