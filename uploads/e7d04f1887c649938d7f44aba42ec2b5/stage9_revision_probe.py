"""Stage 9A: one owned unsent fixture and two CSRF rejection checks.

This module does not start/close a browser, log in, publish, approve, delete,
open a listing editor, issue SQL writes, or characterize stale unsent writes.
The caller owns the already authenticated Selenium driver and its shutdown.
Only run_with_driver(..., execute=True) can issue the three explicit POSTs.

Source contract: COPY-VikSale commit 8ea5a8495145d75d67e162bea3011eb8930ad918.
Standalone drafts have no optimistic-concurrency check in this source version.
Listing/draft revision negatives require a later, separately reviewed stage.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import inspect
import json
from pathlib import Path
import re
from typing import Any


SOURCE_COMMIT = "8ea5a8495145d75d67e162bea3011eb8930ad918"
SITE = "https://cc131013.tw1.ru"
STREAM = "stream_224b355297"
_MARKER = re.compile(r"^QA-20261125-[A-Za-z0-9]{6,16}$")
_HEX64 = re.compile(r"^[a-f0-9]{64}$")
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_REQUIRED = {
    "users": {"id", "public_id", "status", "email_verified_at"},
    "ads": {"id", "user_id", "title"},
    "vs_addad_drafts": {"id", "user_id", "listing_id", "kind", "data",
                        "created_at", "updated_at"},
}


class ProbeError(RuntimeError):
    """Only fixed, non-sensitive diagnostic codes are raised by this module."""


def _need(value: Any, code: str) -> None:
    if not value:
        raise ProbeError(code)


def _int(value: Any) -> int:
    _need(not isinstance(value, bool), "INTEGER_SHAPE")
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ProbeError("INTEGER_SHAPE") from None
    _need(str(result) == str(value) or type(value) is int, "INTEGER_SHAPE")
    return result


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _validate(cfg: dict[str, Any]) -> None:
    _need(isinstance(cfg, dict), "CONFIG_REQUIRED")
    _need(str(cfg.get("base_url", "")).rstrip("/") == SITE, "SITE_SCOPE")
    _need(cfg.get("stream_id") == STREAM, "STREAM_SCOPE")
    for name in ("expected_user_id", "expected_public_id", "category_id"):
        _need(type(cfg.get(name)) is int and cfg[name] > 0, "CONFIG_ID_REQUIRED")
    _need(isinstance(cfg.get("marker"), str) and _MARKER.fullmatch(cfg["marker"]),
          "MARKER_SCOPE")
    ready = cfg.get("readiness", {})
    _need(isinstance(ready, dict) and ready.get("account_controlled") is True
          and ready.get("category_verified") is True, "PREFLIGHT_REQUIRED")
    _need(cfg.get("source_commit", SOURCE_COMMIT) == SOURCE_COMMIT, "SOURCE_SCOPE")
    _need(not cfg.get("draft_id") and not cfg.get("resume_draft_id")
          and not cfg.get("listing_id"), "NEW_FIXTURE_ONLY")


def fixture_data(cfg: dict[str, Any]) -> dict[str, Any]:
    """Known benign content; geography is deliberately left for the next stage."""
    return {
        "category_id": cfg["category_id"],
        "title": cfg["marker"] + " Тестовый черновик",
        "description": "Тестовый образец для проверки сохранения собственного "
                       "черновика. Не предназначен для сделки.",
        "price": "100", "kind": "own", "cond": "used", "photos": [], "f": [],
        "contact": "chat", "autorenew": False, "consent": False, "placement": "",
    }


class ReadOnlyDraftOracle:
    """Exact controlled fixture only, through the normal sbx read-only DB API."""

    def __init__(self) -> None:
        self.api = None
        self.prepared = False
        self.row_fingerprint = ""

    def rows(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        _need(self.api is not None, "ORACLE_NOT_INITIALIZED")
        _need(sql.lstrip().upper().startswith(("SELECT ", "DESCRIBE ")),
              "READ_ONLY_SQL_REQUIRED")
        try:
            inspect.signature(self.api.db_query).bind(sql, params=params or [])
        except (TypeError, ValueError):
            raise ProbeError("DB_QUERY_SIGNATURE_UNVERIFIED") from None
        try:
            response = self.api.db_query(sql, params=params or [])
        except Exception:
            raise ProbeError("DB_QUERY_FAILED") from None
        if isinstance(response, dict) and isinstance(response.get("data"), dict):
            response = response["data"]
        _need(isinstance(response, dict) and isinstance(response.get("rows"), list)
              and all(isinstance(row, dict) for row in response["rows"]),
              "DB_ROWS_SHAPE")
        return response["rows"]

    def one(self, sql: str, params: list[Any]) -> dict[str, Any]:
        rows = self.rows(sql, params)
        _need(len(rows) == 1, "ORACLE_EXACTLY_ONE_ROW_REQUIRED")
        return rows[0]

    def prepare(self) -> None:
        if self.prepared:
            return
        import sbx
        self.api = sbx.files_v2
        try:
            caps = self.api.capabilities()
        except Exception:
            raise ProbeError("CAPABILITIES_FAILED") from None
        _need(isinstance(caps, dict) and isinstance(caps.get("features"), dict)
              and caps["features"].get("database") is True, "DATABASE_READ_REQUIRED")
        try:
            ping = self.api.db_ping()
        except Exception:
            raise ProbeError("DB_PING_FAILED") from None
        if isinstance(ping, dict) and isinstance(ping.get("data"), dict):
            ping = ping["data"]
        _need(isinstance(ping, dict) and (ping.get("ok") is True
              or ping.get("connected") is True
              or ping.get("status") in ("ok", "connected", "success")),
              "DB_PING_UNVERIFIED")
        for table, required in _REQUIRED.items():
            columns = {row.get("Field") for row in self.rows("DESCRIBE " + table)}
            _need(all(isinstance(name, str) and _IDENTIFIER.fullmatch(name)
                      for name in columns) and required <= columns,
                  "DATABASE_SCHEMA_UNVERIFIED")
            if table == "vs_addad_drafts":
                # Every column is covered, while only a hash leaves the server.
                quote = chr(96)
                parts = ["CONCAT('" + name + "=',IFNULL(HEX(CAST(" + quote + name
                         + quote + " AS CHAR)),'NULL'))" for name in sorted(columns)]
                self.row_fingerprint = "SHA2(CONCAT_WS('|'," + ",".join(parts) + "),256)"
        self.prepared = True

    def __call__(self, draft_id: int, cfg: dict[str, Any]) -> dict[str, Any]:
        _validate(cfg)
        _need(type(draft_id) is int and draft_id >= 0, "DRAFT_ID_SCOPE")
        self.prepare()
        uid, marker = cfg["expected_user_id"], cfg["marker"]
        account = self.one(
            "SELECT (public_id = ?) AS public_matches,(status = 'active') AS active_ok,"
            "(email_verified_at IS NOT NULL) AS email_ok FROM users WHERE id = ? LIMIT 2",
            [cfg["expected_public_id"], uid],
        )
        _need(all(_int(account[key]) == 1 for key in account), "ACCOUNT_MAPPING_FAILED")
        drafts = self.one(
            "SELECT COUNT(*) AS n,MAX(id) AS only_id FROM vs_addad_drafts "
            "WHERE user_id = ? AND kind = 'draft' AND LOCATE(?,data) > 0", [uid, marker],
        )
        ads = self.one(
            "SELECT COUNT(*) AS n FROM ads WHERE user_id = ? AND LOCATE(?,title) > 0",
            [uid, marker],
        )
        count = _int(drafts["n"])
        state: dict[str, Any] = {
            "controlled_account_matches": True, "marker_draft_count": count,
            "marker_listing_count": _int(ads["n"]),
            "marker_draft_id_if_unique": _int(drafts["only_id"]) if count == 1 else None,
        }
        if not draft_id:
            return state
        data = fixture_data(cfg)
        # Only this exact owned marker row is projected. Neither raw data nor a
        # profile, contact value, another draft, or an arbitrary SQL result is logged.
        row = self.one(
            "SELECT id,(listing_id IS NULL) AS unsent,(kind = 'draft') AS kind_ok,"
            "SHA2(data,256) AS data_sha256," + self.row_fingerprint + " AS row_sha256,"
            "created_at,updated_at,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.title')) = ?) AS title_matches,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.description')) = ?) AS description_matches,"
            "(CAST(JSON_UNQUOTE(JSON_EXTRACT(data,'$.category_id')) AS UNSIGNED) = ?) AS category_matches,"
            "(JSON_LENGTH(JSON_EXTRACT(data,'$.photos')) = 0) AS no_photos,"
            "(JSON_EXTRACT(data,'$._vs_form') IS NULL) AS no_edit_envelope "
            "FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND LOCATE(?,data) > 0 LIMIT 2",
            [data["title"], data["description"], cfg["category_id"], draft_id, uid, marker],
        )
        for key in ("data_sha256", "row_sha256"):
            _need(isinstance(row[key], str) and _HEX64.fullmatch(row[key]), "ROW_HASH_SHAPE")
        state.update({
            "draft_id": _int(row["id"]), "owner_matches": True, "marker_matches": True,
            "unsent": _int(row["unsent"]) == 1, "kind_draft": _int(row["kind_ok"]) == 1,
            "data_sha256": row["data_sha256"], "row_sha256": row["row_sha256"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "title_matches_initial": _int(row["title_matches"]) == 1,
            "description_matches_initial": _int(row["description_matches"]) == 1,
            "category_matches": _int(row["category_matches"]) == 1,
            "no_photos": _int(row["no_photos"]) == 1,
            "no_edit_envelope": _int(row["no_edit_envelope"]) == 1,
        })
        return state


_ACCOUNT_JS = r"""
const expected=arguments[0], site=arguments[1];
let publicId=null;
const n=document.querySelector('.vs-page p.sub')?.lastChild;
if(n && n.nodeType===Node.TEXT_NODE){
  let start=n.length, digits='';
  while(start>0 && digits.length<12){
    const c=n.substringData(start-1,1); if(!/^[0-9]$/.test(c)) break;
    digits=c+digits; start--;
  }
  if(digits && start>=5 && n.substringData(start-5,5)==='· ID ')
    publicId=Number(digits);
}
return {origin_ok:location.origin===site,
  account_path:/^\/account\/?$/.test(location.pathname),
  heading_ok:document.querySelector('.vs-page h1')?.textContent.trim()==='Личный кабинет',
  own_public_id_matches:publicId===expected,
  csrf_available:!!document.querySelector('meta[name="csrf-token"]')?.content,
  no_editor:!document.getElementById('vslAddAd')};
"""


_REQUEST_JS = r"""
const mode=arguments[0], draftId=arguments[1], data=arguments[2], site=arguments[3];
const done=arguments[arguments.length-1];
(async()=>{
  if(location.origin!==site || !/^\/account\/?$/.test(location.pathname)
     || document.getElementById('vslAddAd'))
    return done({transport_ok:false,guard:'PAGE_SCOPE'});
  const modes=['create','missing','invalid','config'];
  if(!modes.includes(mode) || (mode!=='create' && !(Number.isSafeInteger(draftId)&&draftId>0))
     || (mode==='create' && draftId!==0))
    return done({transport_ok:false,guard:'REQUEST_SCOPE'});
  const headers={'Accept':'application/json'};
  let options={method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',headers};
  let path='/api/v7/lk/addad/config?draft_id='+draftId;
  if(mode!=='config'){
    const token=document.querySelector('meta[name="csrf-token"]')?.content;
    if(typeof token!=='string' || token.length<16)
      return done({transport_ok:false,guard:'CSRF_NOT_AVAILABLE'});
    headers['Content-Type']='application/json';
    if(mode==='create') headers['X-CSRF-Token']=token;
    if(mode==='invalid') {
      // Same-origin header is deliberately wrong; the real value never leaves JS.
      const c=token.slice(-1)==='a'?'b':'a';
      headers['X-CSRF-Token']=token.slice(0,-1)+c;
    }
    options={...options,method:'POST',body:JSON.stringify({
      listing_id:null,draft_id:mode==='create'?null:draftId,data
    })};
    path='/api/v7/lk/addad/draft';
  }
  const response=await fetch(path,options);
  let j; try{j=await response.json();}catch(_){
    return done({transport_ok:true,http:response.status,json_ok:false});
  }
  const code=j?.error?.code;
  const codes=['CSRF','AUTH','ORIGIN','BAD_INPUT','DRAFT_LIMIT','FORM_DATABASE','NOT_FOUND'];
  const out={transport_ok:true,http:response.status,json_ok:true,
    error_code:typeof code==='string'?(codes.includes(code)?code:'OTHER'):null};
  if(mode==='config'){
    const d=j?.draft, v=d?.data;
    const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':
      x&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':
      JSON.stringify(x);
    out.exact_draft_id=d?.id===draftId;
    out.no_listing=j?.listing===null;
    out.data_matches_initial=!!v && canonical(v)===canonical(data);
    out.no_photos=Array.isArray(v?.photos)&&v.photos.length===0;
    out.no_missing_photos=d?.missing_photo_count===0;
    out.no_edit_envelope=!!v && !Object.hasOwn(v,'_vs_form');
    out.standalone_revision_exposed=typeof d?.revision==='string';
  }else{
    out.returned_id=Number.isSafeInteger(j?.id)&&j.id>0?j.id:null;
    out.draft_revision=typeof j?.draft_revision==='string'&&/^[a-f0-9]{64}$/.test(j.draft_revision)
      ?j.draft_revision:null;
  }
  done(out);
})().catch(()=>done({transport_ok:false,guard:'REQUEST_FAILED'}));
"""


def _api(driver: Any, mode: str, draft_id: int, data: dict[str, Any]) -> dict[str, Any]:
    answer = driver.execute_async_script(_REQUEST_JS, mode, draft_id, data, SITE)
    _need(isinstance(answer, dict), "API_RESULT_SHAPE")
    return answer


def _api_initial_ok(answer: dict[str, Any]) -> bool:
    return (answer.get("transport_ok") is True and answer.get("http") == 200
            and answer.get("json_ok") is True and answer.get("error_code") is None
            and all(answer.get(key) is True for key in (
                "exact_draft_id", "no_listing", "data_matches_initial", "no_photos",
                "no_missing_photos", "no_edit_envelope")))


def _state_initial_ok(state: dict[str, Any], draft_id: int) -> bool:
    return (state.get("draft_id") == draft_id and state.get("marker_draft_count") == 1
            and state.get("marker_draft_id_if_unique") == draft_id
            and state.get("marker_listing_count") == 0
            and all(state.get(key) is True for key in (
                "controlled_account_matches", "owner_matches", "marker_matches", "unsent",
                "kind_draft", "title_matches_initial", "description_matches_initial",
                "category_matches", "no_photos", "no_edit_envelope")))


def run_with_driver(driver: Any, cfg: dict[str, Any], journal_path: str | Path,
                    *, execute: bool = False, oracle: Any = None) -> dict[str, Any]:
    """Create once; retain the unsent draft and evidence for the next stage.

    `oracle`, when injected, is a reviewed read-only callable (draft_id, cfg).
    An existing journal or marker blocks a fresh run. Unknown outcomes require
    reconciliation; this function neither retries a POST nor creates a second draft.
    All non-public error text is suppressed. Browser cleanup belongs to the caller.
    """
    _validate(cfg)
    _need(execute is True, "EXECUTION_DISABLED")
    destination = Path(journal_path)
    _need(not destination.exists() and destination.parent.is_dir(), "NEW_JOURNAL_REQUIRED")
    import sbx
    reader = oracle or ReadOnlyDraftOracle()
    data = fixture_data(cfg)
    state: dict[str, Any] = {
        "schema": "viksale-stage9-unsent-csrf/v1", "source_commit": SOURCE_COMMIT,
        "started_at_utc": _utc(), "complete": False, "draft_id": None, "listing_id": None,
        "marker": cfg["marker"], "category_id": cfg["category_id"],
        "fixture_spec_sha256": _hash(data), "pending_request": None, "checks": {},
        "requests": {}, "snapshots": {}, "revision_conflicts_verified": False,
        "unsent_stale_write_test_executed": False,
        "revision_scope": "existing-listing-edit-only-in-reviewed-source",
        "publication_requested": False, "browser_owned_by_caller": True,
    }

    def checkpoint() -> None:
        # The current SDK verifies a local backup before each existing-file replacement.
        sbx.write_local_file(str(destination), json.dumps(state, ensure_ascii=False,
                             indent=2, sort_keys=True) + "\n", encoding="utf-8")

    draft_id = 0
    checkpoint()
    try:
        driver.set_script_timeout(40)
        driver.get(SITE + "/account/")
        account = driver.execute_script(_ACCOUNT_JS, cfg["expected_public_id"], SITE)
        state["account"] = account
        _need(isinstance(account, dict) and all(value is True for value in account.values()),
              "CONTROLLED_PUBLIC_SESSION_REQUIRED")
        before = reader(0, cfg)
        state["snapshots"]["before_create"] = before
        _need(before.get("controlled_account_matches") is True
              and before.get("marker_draft_count") == 0
              and before.get("marker_listing_count") == 0, "MARKER_ALREADY_EXISTS")
        state["pending_request"] = "create_one_unsent_draft"
        checkpoint()
        created = _api(driver, "create", 0, data)
        state["requests"]["create"] = created
        _need(created.get("transport_ok") is True and created.get("http") == 200
              and created.get("json_ok") is True and created.get("error_code") is None
              and type(created.get("returned_id")) is int and created["returned_id"] > 0
              and isinstance(created.get("draft_revision"), str)
              and _HEX64.fullmatch(created["draft_revision"]), "CREATE_RESULT_UNVERIFIED")
        draft_id = created["returned_id"]
        state["draft_id"] = draft_id
        checkpoint()
        baseline = reader(draft_id, cfg)
        api_baseline = _api(driver, "config", draft_id, data)
        state["snapshots"]["created"] = baseline
        state["requests"]["config_created"] = api_baseline
        _need(_state_initial_ok(baseline, draft_id) and _api_initial_ok(api_baseline)
              and baseline["data_sha256"] == created["draft_revision"], "CREATED_FIXTURE_UNVERIFIED")
        state["checks"]["one_owned_unsent_fixture"] = True
        state["pending_request"] = None
        checkpoint()
        for mode in ("missing", "invalid"):
            fresh = reader(draft_id, cfg)
            _need(fresh == baseline, "FIXTURE_CHANGED_BEFORE_NEGATIVE")
            candidate = deepcopy(data)
            candidate["description"] += " Контрольный вариант " + mode + "."
            state["pending_request"] = mode + "_csrf_same_owned_draft"
            checkpoint()
            response = _api(driver, mode, draft_id, candidate)
            state["requests"][mode + "_csrf"] = response
            after = reader(draft_id, cfg)
            api_after = _api(driver, "config", draft_id, data)
            state["snapshots"]["after_" + mode + "_csrf"] = after
            state["requests"]["config_after_" + mode + "_csrf"] = api_after
            unchanged = after == baseline and api_after == api_baseline
            state["checks"][mode + "_csrf_unchanged"] = unchanged
            rejected = (response.get("transport_ok") is True and response.get("json_ok") is True
                        and response.get("http") == 403 and response.get("error_code") == "CSRF")
            state["checks"][mode + "_csrf_403"] = rejected
            checkpoint()
            _need(rejected and unchanged, "CSRF_NEGATIVE_OR_UNCHANGED_INVARIANT_FAILED")
            state["pending_request"] = None
            checkpoint()
        state["complete"] = True
        state["terminal_state"] = "unsent_fixture_csrf_verified_revision_pending"
        state["retained_fixture"] = {"draft_id": draft_id, "listing_id": None,
                                     "data_sha256": baseline["data_sha256"],
                                     "row_sha256": baseline["row_sha256"]}
    except Exception as error:
        state["complete"] = False
        state["terminal_state"] = "stopped_reconciliation_required"
        state["error_class"] = type(error).__name__
        if isinstance(error, ProbeError):
            state["error_code"] = str(error)
        try:
            state["snapshots"]["on_stop"] = reader(draft_id, cfg)
        except Exception as oracle_error:
            state["stop_oracle_error_class"] = type(oracle_error).__name__
    state["finished_at_utc"] = _utc()
    checkpoint()
    return state
