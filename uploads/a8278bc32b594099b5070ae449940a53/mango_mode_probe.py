"""Read-only Mango mode prerequisite diagnosis. No retries.
No actor guess, OTP values/hashes, DML, row locks, source export or browser use.
"""
import contextlib
import json
import os
import re
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

JOB_ID = 'a8278bc32b594099b5070ae449940a53'
EXPECTED_SOURCES = [{'path': 'lib/telephony/VsTel.php', 'size_bytes': 84903, 'sha256': 'a869676194aa40e1400adbeb355f14b59fa79580e6113e9b6fac40e4c2ebb09c'}, {'path': 'api/v7/lk-profile-phone.php', 'size_bytes': 9950, 'sha256': '5e120e16c1dee36de782711bb382bb895476ad4f4f4efc93dd9c1756da2a6b31'}]
PROJECT_COMMIT = "306224bf5b3f22aaf1f84c33f93cb719540dc7e2"
TARGETS = frozenset(("vs_tel_conf",))
LIMITS = {"capabilities": 1, "stat": 2, "hash": 2, "db_ping": 1, "db_schema": 20, "db_query": 1}
SQL = "SELECT 1 AS row_present, (v IS NULL) AS value_is_sql_null, CASE WHEN v IS NULL THEN NULL ELSE JSON_VALID(v) END AS json_valid, CASE WHEN v IS NULL THEN NULL WHEN JSON_VALID(v)=0 THEN NULL ELSE JSON_TYPE(v) END AS json_type, CASE WHEN v IS NULL THEN NULL WHEN JSON_VALID(v)=0 THEN NULL WHEN JSON_TYPE(v)<>'STRING' THEN NULL WHEN CAST(JSON_UNQUOTE(v) AS BINARY) IN (CAST('off' AS BINARY),CAST('test' AS BINARY),CAST('work' AS BINARY)) THEN JSON_UNQUOTE(v) ELSE NULL END AS mode_enum FROM vs_tel_conf WHERE k=? AND CAST(k AS BINARY)=CAST(? AS BINARY) LIMIT 2"
IDENT = r"[A-Za-z_][A-Za-z0-9_]{0,63}"
LITERAL = r"'(?:\\.|''|[^'\\])*'|\"(?:\\.|\"\"|[^\"\\])*\""
FK = re.compile(r"(?:CONSTRAINT `(" + IDENT + r")`\s+)?FOREIGN KEY\s*\(([^)]+)\)\s+REFERENCES\s+(?:`(" + IDENT + r")`\.)?`(" + IDENT + r")`\s*\(([^)]+)\)", re.I)

class Stop(Exception):
  pass

class Discard:
  def write(self, value): return len(value)
  def flush(self): pass

def need(ok, code):
  if not ok: raise Stop(code)

def integer(value):
  need(type(value) is int or (type(value) is str and re.fullmatch(r"0|[1-9][0-9]{0,15}", value)), "INTEGER_SHAPE")
  n = int(value)
  need(0 <= n <= 9007199254740991, "INTEGER_BOUND")
  return n

def cols(text):
  parts = text.split(",")
  matches = [re.fullmatch(r"\s*`(" + IDENT + r")`\s*(?:ASC|DESC)?\s*", x, re.I) for x in parts]
  return [x.group(1) for x in matches] if all(matches) else None

def foreign_keys(sql):
  return [{"constraint": m[0] or None, "columns": cols(m[1]), "referenced_schema": m[2] or None,
      "referenced_table": m[3], "referenced_columns": cols(m[4])} for m in FK.findall(sql)]

def metadata(entry, sql, fks):
  redacted = re.sub(LITERAL, "'<redacted_literal>'", sql)
  columns = {}
  for line in redacted.splitlines():
    m = re.match(r"\s*`(" + IDENT + r")`\s+(.+?)(?:,\s*)?$", line)
    if m: columns[m[1]] = m[2]
  keys = []
  for m in re.finditer(r"(?:^|\n)\s*(PRIMARY KEY|UNIQUE KEY `[^`]+`)\s*\(([^)]+)\)", redacted, re.I):
    keys.append({"primary": m[1].upper() == "PRIMARY KEY", "columns": cols(m[2])})
  engine = re.search(r"\bENGINE=([A-Za-z0-9_]+)", redacted, re.I)
  sizes = {k: integer(entry[k]) for k in ("size_bytes", "data_length", "index_length", "table_rows") if entry.get(k) is not None}
  triggers = {"provided": "triggers" in entry, "count": None, "names": None}
  if type(entry.get("triggers")) is list:
    raw = entry["triggers"]
    triggers["count"] = len(raw)
    if all(type(t) is dict and type(t.get("name")) is str and re.fullmatch(IDENT, t["name"]) for t in raw):
      triggers["names"] = [t["name"] for t in raw]
  return {"create_sql_literals_redacted": redacted, "columns": columns, "unique_keys": keys,
      "foreign_keys": fks, "engine": engine[1] if engine else None,
      "size_metadata": sizes or None, "trigger_metadata": triggers}

def run():
  start = time.monotonic()
  r = {"schema": "ap008-mango-mode-prerequisite/v1", "job_id": JOB_ID,
       "source_project_commit": PROJECT_COMMIT, "started_at_utc": datetime.now(timezone.utc).isoformat(),
       "status": "started", "stage": "scope", "scope_matches": {}, "sdk_calls": dict.fromkeys(LIMITS, 0),
       "maximum_sdk_calls": sum(LIMITS.values()), "schema_pages": [],
       "target_metadata": {}, "inbound_foreign_keys": [], "schema_entries_without_create_sql": [],
       "database_writes": 0, "row_locks": 0, "browser_actions": 0, "application_requests": 0,
       "site_file_reads": 0, "site_file_writes": 0, "otp_or_hash_values_read": 0,
       "actor_binding": "Not needed for a global nonsecret configuration enum; current owner Finance access already confirmed.", "retries": 0, "errors": []}
  out = None

  def call(name, fn):
    need(name in LIMITS and r["sdk_calls"][name] < LIMITS[name], "SDK_LIMIT")
    need(time.monotonic() - start < 210, "DEADLINE")
    r["sdk_calls"][name] += 1
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
      return fn()

  try:
    need(type(JOB_ID) is str and re.fullmatch(r"[0-9a-f]{32}", JOB_ID), "ROOT_JOB_BINDING_REQUIRED")
    for k, v in {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": "stream_224b355297",
          "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}.items():
      r["scope_matches"][k] = os.environ.get(k) == v
      need(r["scope_matches"][k], "SCOPE_MISMATCH")
    u = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
    need(u.scheme == "https" and u.netloc == "cc131013.tw1.ru" and u.path in ("", "/") and not u.query and not u.fragment, "SITE_MISMATCH")
    need(socket.gethostname().upper() == "GARIK", "MACHINE_MISMATCH")
    root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
    need(root.is_absolute() and root.is_dir() and not root.is_symlink(), "OUTPUT_ROOT")
    out = root / ("mango_mode_probe_" + JOB_ID)
    out.mkdir(exist_ok=False)
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
      import sbx
    api = sbx.files_v2
    r["stage"] = "capabilities"
    caps = call("capabilities", api.capabilities)
    need(type(caps) is dict and type(caps.get("features")) is dict, "CAPABILITIES_SHAPE")
    r["capabilities"] = {k: caps["features"].get(k) is True for k in
                 ("database", "sha256")}
    need(r["capabilities"]["database"], "READ_CAPABILITY_MISSING")
    del caps
    need(r["capabilities"]["sha256"], "SOURCE_HASH_UNAVAILABLE")
    r["stage"] = "source_pins"
    r["source_validation"] = []
    for expected in EXPECTED_SOURCES:
      info = call("stat", lambda: api.stat(expected["path"]))
      need(type(info) is dict and info.get("type") == "file", "SOURCE_TYPE")
      need(all(info[k] is False for k in ("is_link", "is_symlink") if k in info), "SOURCE_LINK")
      value = call("hash", lambda: api.hash(expected["path"]))
      need(type(value) is dict, "SOURCE_HASH_SHAPE")
      observed = {"size_bytes": info.get("size"), "sha256": value.get("sha256")}
      need(type(observed["size_bytes"]) is int and type(observed["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", observed["sha256"]), "SOURCE_PIN_SHAPE")
      matched = observed == {"size_bytes": expected["size_bytes"], "sha256": expected["sha256"]}
      r["source_validation"].append({"path":expected["path"], "observed":observed, "matches":matched})
      need(matched, "LIVE_SOURCE_DIFFERS_STOP")
    r["stage"] = "db_ping"
    ping = call("db_ping", api.db_ping)
    need(type(ping) is dict and ping.get("connected") is True, "DATABASE_PING_FAILED")
    r["database_ping_connected"] = True
    r["stage"] = "schema"
    seen, cursor, complete = set(), 0, False
    for n in range(1, 21):
      page = call("db_schema", lambda: api.db_schema(limit=100, cursor=cursor))
      need(type(page) is dict and type(page.get("tables")) is list and type(page.get("has_more")) is bool and "next_cursor" in page, "SCHEMA_SHAPE")
      need(len(page["tables"]) <= 100 and all(page[k] is False for k in ("truncated", "scan_truncated") if k in page), "SCHEMA_TRUNCATED")
      for e in page["tables"]:
        need(type(e) is dict and type(e.get("name")) is str and re.fullmatch(IDENT, e["name"]), "TABLE_SHAPE")
        name = e["name"]
        need(name not in seen, "DUPLICATE_TABLE")
        seen.add(name)
        sql = e.get("create_sql")
        if not isinstance(sql, str) or not sql:
          r["schema_entries_without_create_sql"].append(name)
          need(name not in TARGETS, "TARGET_CREATE_SQL_MISSING")
          continue
        need(len(sql.encode("utf-8")) <= 131072, "SCHEMA_SIZE")
        fks = foreign_keys(sql)
        for fk in fks:
          if fk["referenced_table"] in TARGETS:
            r["inbound_foreign_keys"].append({"from_table": name, **fk})
        if name in TARGETS:
          need(re.match(r"\s*CREATE TABLE `" + re.escape(name) + r"`\s*\(", sql, re.I), "TARGET_CREATE_MISMATCH")
          r["target_metadata"][name] = metadata(e, sql, fks)
      r["schema_pages"].append({"cursor": cursor, "table_count": len(page["tables"]), "has_more": page["has_more"]})
      if page["has_more"] is False:
        complete = True
        break
      need(page["tables"] and type(page["next_cursor"]) is int and page["next_cursor"] > cursor, "SCHEMA_CURSOR")
      cursor = page["next_cursor"]
    need(complete and set(r["target_metadata"]) == TARGETS, "SCHEMA_INCOMPLETE")
    r["schema_complete"] = True
    r["schema_table_count"] = len(seen)
    table = r["target_metadata"]["vs_tel_conf"]
    need({"k", "v"} <= set(table["columns"]), "MODE_COLUMNS_MISSING")
    need(any(x["columns"] == ["k"] for x in table["unique_keys"]), "MODE_KEY_NOT_UNIQUE")
    r["stage"] = "mango_mode_enum"
    q = call("db_query", lambda: api.db_query(SQL, params=["mango.mode","mango.mode"], max_rows=2, offset=0, max_bytes=2048))
    need(type(q) is dict and type(q.get("rows")) is list and q.get("has_more") is False and q.get("truncated") is False, "QUERY_SHAPE")
    need(type(q.get("count")) is int and q["count"] == len(q["rows"]) <= 1 and q.get("offset") == 0, "QUERY_BOUND_OR_DUPLICATE")
    r["mango_mode"] = {"row_present":False,"effective_mode":"off","reason":"native_default_for_missing_row"}
    if q["rows"]:
      row=q["rows"][0]
      need(type(row) is dict and set(row)=={"row_present","value_is_sql_null","json_valid","json_type","mode_enum"},"MODE_FIELDS")
      need(integer(row["row_present"])==1 and integer(row["value_is_sql_null"]) in (0,1),"MODE_BITS")
      need(row["json_valid"] is None or integer(row["json_valid"]) in (0,1),"JSON_VALID_BIT")
      need(row["json_type"] is None or row["json_type"] in ("OBJECT","ARRAY","BOOLEAN","NULL","STRING","INTEGER","DOUBLE","DECIMAL"),"JSON_TYPE_ENUM")
      need(row["mode_enum"] is None or row["mode_enum"] in ("off","test","work"),"MODE_ENUM")
      r["mango_mode"]={"row_present":True,"value_is_sql_null":bool(integer(row["value_is_sql_null"])),"json_valid":None if row["json_valid"] is None else bool(integer(row["json_valid"])),"json_type":row["json_type"],"mode_enum":row["mode_enum"],"effective_mode":row["mode_enum"] or "off","reason":"native_allowlisted_enum" if row["mode_enum"] is not None else "native_fallback_off"}
    r["mode_off_blocks_sms_ready"] = r["mango_mode"]["effective_mode"] == "off"
    r["status"] = "PASS_READ_ONLY_MANGO_MODE"
    r["stage"] = "complete"
  except BaseException as e:
    r["status"] = "STOPPED_READ_ONLY_NO_RETRY"
    r["errors"].append({"code": str(e) if isinstance(e, Stop) else "DETAILS_SUPPRESSED", "class": type(e).__name__})
  finally:
    r["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    r["sdk_call_total"] = sum(r["sdk_calls"].values())
    r["limitations"] = ["One exact nonsecret key mango.mode only; no v/enc/mask or other setting values returned.",
      "The two live source pins must match before DB reads; mode inference follows those sources.",
      "No provider request, SMS, email, application endpoint, key presence or decryption check, configuration change or DML.",
      "Off is a sufficient prerequisite blocker, not a diagnosis of keys, balances or actual delivery.",
      "Sequential reads, not a transaction snapshot. Missing trigger/size metadata stays unknown."]
    if out is not None:
      with (out / "MANGO_MODE_PREREQUISITE.json").open("x", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"job_id": JOB_ID, "status": r["status"], "sdk_calls": r["sdk_call_total"], "database_writes": 0}))
  return 0 if r["status"] == "PASS_READ_ONLY_MANGO_MODE" else 2

if __name__ == "__main__":
  raise SystemExit(run())
