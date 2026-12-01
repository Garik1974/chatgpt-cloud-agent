"""Bounded read-only current owner Finance cooldown diagnosis.
Native browser self-binding: unique sessions[].me, admin_id=1, role=owner.
No OTP/hash values, DML, row locks, source export, application requests or retries.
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

JOB_ID = '8280e307ce4b42589bb130082dfe308a'
EXPECTED_SOURCES = [{'path': 'lib/dash/VsDashAccess.php', 'size_bytes': 42848, 'sha256': '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'}, {'path': 'lib/dash/VsAdminGuard.php', 'size_bytes': 84770, 'sha256': '117fa19e601dec6baa11cd6b8270ba008217dc2bf25d4d9b3dfa03ec5ad4cf6b'}, {'path': 'api/v7/admin-dash.php', 'size_bytes': 29974, 'sha256': '6137750eeba161ea53769ac4a7a90c040645ff1582e320218ad0dca195e5c9f0'}, {'path': 'api/v7/_lk_common.php', 'size_bytes': 27998, 'sha256': '91a998cc064f2a5e99e075f64a0d060795d648fc37fcaa23324ecc91c7724bf4'}, {'path': 'admin2/code.php', 'size_bytes': 2084, 'sha256': '6e77a3cf46900c304044150a320710314d9eb30c1cc47a3817251387a66ac5a7'}]
PROJECT_COMMIT = "306224bf5b3f22aaf1f84c33f93cb719540dc7e2"
TARGETS = frozenset(("vs_dash_login_codes", "vs_rate_hits"))
LIMITS = {"capabilities": 1, "stat": 5, "hash": 5, "db_ping": 1, "db_schema": 20, "db_query": 4}
ADMIN_ID = 1
CODE_SQL = ("SELECT admin_id, scope, tries, blocked_until, expires_at, sent_at, "
  "UTC_TIMESTAMP() AS server_utc, (blocked_until > UTC_TIMESTAMP()) AS blocked_active, "
  "(expires_at > UTC_TIMESTAMP()) AS code_live, "
  "TIMESTAMPDIFF(SECOND, sent_at, expires_at) AS lifetime_seconds "
  "FROM vs_dash_login_codes WHERE admin_id = ? AND scope = ? LIMIT 2")
RATE_SQL = ("SELECT COUNT(*) AS hits, MIN(at) AS first_hit, MAX(at) AS last_hit, "
  "UTC_TIMESTAMP() AS server_utc FROM vs_rate_hits WHERE k = ? "
  "AND at >= (UTC_TIMESTAMP() - INTERVAL ? SECOND)")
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
  r = {"schema": "ap008-auth-timing-preflight/v1", "job_id": JOB_ID,
       "source_project_commit": PROJECT_COMMIT, "started_at_utc": datetime.now(timezone.utc).isoformat(),
       "status": "started", "stage": "scope", "scope_matches": {}, "sdk_calls": dict.fromkeys(LIMITS, 0),
       "maximum_sdk_calls": sum(LIMITS.values()), "schema_pages": [],
       "target_metadata": {}, "inbound_foreign_keys": [], "schema_entries_without_create_sql": [],
       "database_writes": 0, "row_locks": 0, "browser_actions": 0, "application_requests": 0,
       "site_file_reads": 0, "site_file_writes": 0, "otp_or_hash_values_read": 0,
       "actor_binding": {"admin_id": ADMIN_ID, "role": "owner", "me": True, "current_session_match_count": 1, "source": "fresh native browser /admin2/api/sec?action=state", "observed_at_utc": None}, "retries": 0, "errors": []}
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
    out = root / ("auth_timing_preflight_" + JOB_ID)
    out.mkdir(exist_ok=False)
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
      import sbx
    api = sbx.files_v2
    r["stage"] = "capabilities"
    caps = call("capabilities", api.capabilities)
    need(type(caps) is dict and type(caps.get("features")) is dict, "CAPABILITIES_SHAPE")
    r["capabilities"] = {k: caps["features"].get(k) is True for k in
                 ("database", "database_write", "database_table_backups", "database_idempotency", "database_group_restore", "sha256")}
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
    need({"admin_id", "scope", "tries", "blocked_until", "expires_at", "sent_at"} <= set(r["target_metadata"]["vs_dash_login_codes"]["columns"]), "CODE_QUERY_COLUMNS_MISSING")
    need({"k", "at"} <= set(r["target_metadata"]["vs_rate_hits"]["columns"]), "RATE_QUERY_COLUMNS_MISSING")
    r["code_key_unique"] = any(k["columns"] in (["admin_id","scope"],["scope","admin_id"]) for k in r["target_metadata"]["vs_dash_login_codes"]["unique_keys"])
    def query(sql,params,max_rows,fields):
      q = call("db_query", lambda: api.db_query(sql, params=params, max_rows=max_rows, offset=0, max_bytes=4096))
      need(type(q) is dict and type(q.get("rows")) is list and q.get("has_more") is False and q.get("truncated") is False, "QUERY_SHAPE")
      need(type(q.get("count")) is int and q["count"] == len(q["rows"]) <= max_rows and q.get("offset") == 0, "QUERY_BOUND")
      for row in q["rows"]: need(type(row) is dict and set(row)==set(fields), "QUERY_FIELDS")
      return q["rows"]
    def timestamp(v):
      need(v is None or (type(v) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?",v)), "TIMESTAMP_SHAPE")
      return v
    r["stage"] = "bound_code_metadata"
    rows = query(CODE_SQL,[ADMIN_ID,"finance"],2,("admin_id","scope","tries","blocked_until","expires_at","sent_at","server_utc","blocked_active","code_live","lifetime_seconds"))
    need(len(rows)<=1,"BOUND_CODE_NOT_UNIQUE")
    r["bound_code"] = None
    if rows:
      row=rows[0]
      need(integer(row["admin_id"])==ADMIN_ID and row["scope"]=="finance", "ACTOR_SCOPE_MISMATCH")
      safe={"admin_id":ADMIN_ID,"scope":"finance","tries":integer(row["tries"])}
      for k in ("blocked_until","expires_at","sent_at","server_utc"): safe[k]=timestamp(row[k])
      for k in ("blocked_active","code_live"):
        need(row[k] is None or integer(row[k]) in (0,1),"BIT_SHAPE")
        safe[k]=False if row[k] is None else bool(integer(row[k]))
      safe["lifetime_seconds"]=integer(row["lifetime_seconds"])
      r["bound_code"]=safe
    r["stage"]="bound_rate_metadata"
    r["rate_metadata"]=[]
    for action,maximum,window in (("dash_code_send",3,900),("dash_code_chk",20,900),("dash_w",240,600)):
      row=query(RATE_SQL,[action+":"+str(ADMIN_ID),window],1,("hits","first_hit","last_hit","server_utc"))
      need(len(row)==1,"RATE_AGGREGATE_MISSING")
      row=row[0]
      r["rate_metadata"].append({"action":action,"maximum":maximum,"window_seconds":window,"hits":integer(row["hits"]),"first_hit":timestamp(row["first_hit"]),"last_hit":timestamp(row["last_hit"]),"server_utc":timestamp(row["server_utc"])})
    r["status"] = "PASS_READ_ONLY_BOUND_TIMING"
    r["stage"] = "complete"
  except BaseException as e:
    r["status"] = "STOPPED_READ_ONLY_NO_RETRY"
    r["errors"].append({"code": str(e) if isinstance(e, Stop) else "DETAILS_SUPPRESSED", "class": type(e).__name__})
  finally:
    r["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    r["sdk_call_total"] = sum(r["sdk_calls"].values())
    r["limitations"] = ["Browser self-binding supplied by root from native me=true row; no session or cookie extracted.",
      "Sequential reads, not a transaction snapshot. Five source stat/hash pins must all match.",
      "Missing trigger/size fields remain unknown; SHOW CREATE TABLE alone does not prove no triggers.",
      "Inbound FK metadata is parsed from supplied canonical CREATE SQL; missing definitions leave coverage incomplete.",
      "PASS means bounded reads completed, not that a future mutation is safe or any finance gate was unlocked."]
    if out is not None:
      with (out / "AUTH_TIMING_BOUND_PROBE.json").open("x", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"job_id": JOB_ID, "status": r["status"], "sdk_calls": r["sdk_call_total"], "database_writes": 0}))
  return 0 if r["status"] == "PASS_READ_ONLY_BOUND_TIMING" else 2

if __name__ == "__main__":
  raise SystemExit(run())
