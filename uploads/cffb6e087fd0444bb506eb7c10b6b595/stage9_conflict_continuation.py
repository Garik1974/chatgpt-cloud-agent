"""Bounded stage 9 continuation; no browser start, admin action, or job creation.

Dependencies: the reviewed stage9_revision_probe.py in the same runtime directory.
Phases: submit_hidden -> draft_conflict -> root's normal exact-listing reject ->
stale_listing_after_reject. No approval, public publication, or foreign writes.
The caller owns the driver and preserves the journal between phases.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import json
import re
from typing import Any

from stage9_revision_probe import (
    SOURCE_COMMIT, SITE, ProbeError, ReadOnlyDraftOracle, _ACCOUNT_JS,
    _hash, _int, _need, _utc, _validate, fixture_data,
)

_HEX = re.compile(r"^[a-f0-9]{64}$")
_PHASES = ("submit_hidden", "draft_conflict", "stale_listing_after_reject")


def _cfg(cfg: dict[str, Any]) -> None:
    _validate(cfg)
    _need(type(cfg.get("source_draft_id")) is int and cfg["source_draft_id"] > 0,
          "SOURCE_DRAFT_ID_REQUIRED")
    for key in ("expected_geo_data_sha256", "expected_geo_row_sha256"):
        _need(isinstance(cfg.get(key), str) and _HEX.fullmatch(cfg[key]), "GEOGRAPHY_HASH_REQUIRED")
    _need(cfg.get("readiness", {}).get("geography_verified") is True,
          "GEOGRAPHY_ACCEPTANCE_REQUIRED")


class ContinuationOracle(ReadOnlyDraftOracle):
    """Server-side hashes and metadata for the one controlled fixture only."""

    def __init__(self) -> None:
        super().__init__()
        self.extra_prepared = False
        self.fingerprints: dict[str, str] = {}

    @staticmethod
    def fingerprint(columns: set[str]) -> str:
        quote = chr(96)
        parts = ["CONCAT('" + name + "=',IFNULL(HEX(CAST(" + quote + name + quote
                 + " AS CHAR)),'NULL'))" for name in sorted(columns)]
        return "SHA2(CONCAT_WS('|'," + ",".join(parts) + "),256)"

    def prepare(self) -> None:
        super().prepare()
        if self.extra_prepared:
            return
        required = {
            "ads": {"id", "user_id", "title", "description", "price", "category_id",
                    "status", "hidden", "created_at", "updated_at", "published_at", "expires_at"},
            "vs_listing_ext": {"listing_id", "user_id", "seller_kind", "limit_key",
                               "photos_limit", "placement_source", "first_published_at"},
            "vs_addad_photos": {"id", "user_id", "listing_id"},
            "vs_notifications": {"user_id", "type", "dedup_key"},
        }
        for table, needed in required.items():
            columns = {row.get("Field") for row in self.rows("DESCRIBE " + table)}
            _need(all(isinstance(c, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c)
                      for c in columns) and needed <= columns, "CONTINUATION_SCHEMA_UNVERIFIED")
            if table in ("ads", "vs_listing_ext"):
                self.fingerprints[table] = self.fingerprint(columns)
            if table == "ads":
                self.fingerprints["ads_preserved"] = self.fingerprint(
                    columns - {"status", "hidden", "updated_at"})
        self.extra_prepared = True

    def __call__(self, listing_id: int, cfg: dict[str, Any]) -> dict[str, Any]:
        _cfg(cfg)
        _need(type(listing_id) is int and listing_id >= 0 and listing_id != 28,
              "NEW_LISTING_SCOPE")
        source_id, uid, marker = cfg["source_draft_id"], cfg["expected_user_id"], cfg["marker"]
        source = super().__call__(source_id, cfg)
        row = self.one(
            "SELECT listing_id,JSON_UNQUOTE(JSON_EXTRACT(data,'$._vs_form.state')) AS form_state,"
            "SHA2(JSON_REMOVE(data,'$.consent'),256) AS nonconsent_sha256,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.consent')) = 'true') AS consent_true,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.city')) = 'Москва') AS city_matches,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.address')) = 'Красная площадь') AS address_matches,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.visibility')) = 'area') AS area_only,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.lat')) = 'null' OR JSON_EXTRACT(data,'$.location.lat') IS NULL) AS lat_null,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.lng')) = 'null' OR JSON_EXTRACT(data,'$.location.lng') IS NULL) AS lng_null,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.address_id')) = 'null' OR JSON_EXTRACT(data,'$.location.address_id') IS NULL) AS address_id_null,"
            "(JSON_UNQUOTE(JSON_EXTRACT(data,'$.location.save_address')) = 'false') AS no_address_save "
            "FROM vs_addad_drafts WHERE id = ? AND user_id = ? AND LOCATE(?,data) > 0 LIMIT 2",
            [source_id, uid, marker],
        )
        source.update({
            "listing_id": None if row["listing_id"] is None else _int(row["listing_id"]),
            "form_state": row["form_state"] if row["form_state"] in (None, "submitted", "editing") else "other",
            "nonconsent_sha256": row["nonconsent_sha256"],
            "consent_true": _int(row["consent_true"] or 0) == 1,
            "fixture_location_matches": all(_int(row[k] or 0) == 1 for k in (
                "city_matches", "address_matches", "area_only", "lat_null", "lng_null",
                "address_id_null", "no_address_save")),
        })
        result: dict[str, Any] = {"source": source, "listing": None, "drafts": []}
        if listing_id == 0:
            return result
        _need(source["listing_id"] == listing_id, "SOURCE_LISTING_ASSOCIATION")
        data = fixture_data(cfg)
        listing = self.one(
            "SELECT id,category_id,status,hidden,created_at,published_at,expires_at,"
            + self.fingerprints["ads"] + " AS row_sha256,"
            + self.fingerprints["ads_preserved"] + " AS preserved_sha256,"
            "(title = ?) AS initial_title,(description = ?) AS initial_description,"
            "(price = 100) AS initial_price FROM ads "
            "WHERE id = ? AND user_id = ? AND LOCATE(?,title) > 0 LIMIT 2",
            [data["title"], data["description"], listing_id, uid, marker],
        )
        ext = self.one(
            "SELECT (seller_kind='own' AND limit_key='standard' AND placement_source='free' "
            "AND photos_limit=10) AS free_standard,first_published_at,"
            + self.fingerprints["vs_listing_ext"] + " AS row_sha256 "
            "FROM vs_listing_ext WHERE listing_id = ? AND user_id = ? LIMIT 2", [listing_id, uid],
        )
        photos = self.one("SELECT COUNT(*) AS n FROM vs_addad_photos WHERE listing_id = ?", [listing_id])
        notices = self.one(
            "SELECT COALESCE(SUM(CASE WHEN user_id = ? THEN 1 ELSE 0 END),0) AS owner_n,"
            "COALESCE(SUM(CASE WHEN user_id <> ? THEN 1 ELSE 0 END),0) AS other_n "
            "FROM vs_notifications WHERE type IN ('listing_admin_approve','listing_admin_reject',"
            "'listing_admin_expire','listing_admin_remoder') AND dedup_key LIKE 'vka:%' "
            "AND SUBSTRING_INDEX(SUBSTRING_INDEX(dedup_key,':',3),':',-1) = CAST(? AS CHAR)",
            [uid, uid, listing_id],
        )
        result["listing"] = {
            "id": _int(listing["id"]), "owner_matches": True,
            "category_id": _int(listing["category_id"]),
            "status": listing["status"] if listing["status"] in ("moderation", "rejected") else "unexpected",
            "hidden": _int(listing["hidden"]), "created_at": listing["created_at"],
            "published_at": listing["published_at"], "expires_at": listing["expires_at"],
            "row_sha256": listing["row_sha256"], "preserved_sha256": listing["preserved_sha256"],
            "rights_sha256": ext["row_sha256"], "free_standard": _int(ext["free_standard"]) == 1,
            "first_published_at": ext["first_published_at"], "photo_count": _int(photos["n"]),
            "initial_content": all(_int(listing[k]) == 1 for k in (
                "initial_title", "initial_description", "initial_price")),
            "owner_notification_count": _int(notices["owner_n"]),
            "other_owner_notification_count": _int(notices["other_n"]),
        }
        rows = self.rows(
            "SELECT id,listing_id,kind,SHA2(data,256) AS data_sha256,"
            + self.row_fingerprint + " AS row_sha256,"
            "JSON_UNQUOTE(JSON_EXTRACT(data,'$._vs_form.state')) AS form_state,"
            "JSON_UNQUOTE(JSON_EXTRACT(data,'$._vs_form.base')) AS base_revision,"
            "(JSON_LENGTH(JSON_EXTRACT(data,'$.photos'))=0) AS no_photos "
            "FROM vs_addad_drafts WHERE user_id = ? AND listing_id = ? ORDER BY id LIMIT 4",
            [uid, listing_id],
        )
        for d in rows:
            result["drafts"].append({
                "id": _int(d["id"]), "listing_id": _int(d["listing_id"]),
                "kind_draft": d["kind"] == "draft", "data_sha256": d["data_sha256"],
                "row_sha256": d["row_sha256"], "form_state": d["form_state"],
                "base_revision": d["base_revision"], "no_photos": _int(d["no_photos"] or 0) == 1,
            })
        return result


_JS = r"""
const op=arguments[0], scope=arguments[1], tokens=arguments[2], seed=arguments[3];
const done=arguments[arguments.length-1];
(async()=>{
  const safeError=code=>({transport_ok:false,guard:code});
  if(location.origin!==scope.site || !/^\/account\/?$/.test(location.pathname)
     || document.getElementById('vslAddAd')) return done(safeError('PAGE_SCOPE'));
  const token=document.querySelector('meta[name="csrf-token"]')?.content;
  if(typeof token!=='string'||token.length<16) return done(safeError('CSRF_UNAVAILABLE'));
  const get=async(path)=>{
    const r=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',
      headers:{Accept:'application/json'}});
    let j=null;try{j=await r.json();}catch(_){}
    return {http:r.status,j};
  };
  const post=async(path,body)=>{
    const r=await fetch(path,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
      headers:{Accept:'application/json','Content-Type':'application/json','X-CSRF-Token':token},
      body:JSON.stringify(body)});
    let j=null;try{j=await r.json();}catch(_){}
    const codes=['EDIT_CONFLICT','DRAFT_CONFLICT','DRAFT_SUBMITTED','BAD_INPUT','CSRF','AUTH',
      'NOT_FOUND','EMAIL_REQUIRED','PHONE_REQUIRED','PUBLICATION_NOT_READY','FORM_DATABASE'];
    const c=j?.error?.code;
    return {transport_ok:true,http:r.status,json_ok:!!j,
      error_code:typeof c==='string'?(codes.includes(c)?c:'OTHER'):null,
      id:Number.isSafeInteger(j?.id)&&j.id>0?j.id:null,
      draft_revision:typeof j?.draft_revision==='string'&&/^[a-f0-9]{64}$/.test(j.draft_revision)?j.draft_revision:null,
      status:['moderation','rejected'].includes(j?.status)?j.status:null,
      duplicate:j?.duplicate===true,edited:j?.edited===true,ok:j?.ok===true};
  };
  const linked=scope.listing_id>0;
  const got=await get('/api/v7/lk/addad/config?'+(linked?'id='+scope.listing_id:'draft_id='+scope.source_draft_id));
  const p=got.j,L=p?.listing,D=p?.draft;
  const base=linked?L?.data:D?.data;
  if(got.http!==200 || !p || p.error || !base || typeof base!=='object')
    return done(safeError('CONFIG_UNAVAILABLE'));
  if(linked ? L?.id!==scope.listing_id : (L!==null||D?.id!==scope.source_draft_id))
    return done(safeError('CONFIG_ID_SCOPE'));
  const loc=base.location;
  const priceIs100=base.price===100 || (typeof base.price==='string'&&/^100(?:\.0{1,2})?$/.test(base.price));
  if(base.category_id!==scope.category_id || base.title!==seed.title || !priceIs100
     || !Array.isArray(base.photos) || base.photos.length!==0 || base.kind!=='own'
     || base.contact!=='chat' || base.autorenew!==false || !loc || loc.city!=='Москва'
     || loc.address!=='Красная площадь' || loc.visibility!=='area' || loc.lat!==null || loc.lng!==null
     || loc.address_id!==null || loc.save_address!==false)
    return done(safeError('BENIGN_FIXTURE_SCOPE'));
  const hex=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
  const out={transport_ok:true,http:got.http,exact_scope:true,
    listing_id:linked?L.id:null,source_draft_id:scope.source_draft_id,
    revision:linked&&hex(L.revision)?L.revision:null,
    editing_draft_id:linked&&D?D.id:null,
    draft_revision:linked&&D&&hex(D.revision)?D.revision:null,
    stale_draft_preserved:linked&&L.stale_draft_preserved===true,
    status:linked&&['moderation','rejected'].includes(L.status)?L.status:null,
    no_missing_photos:!D||D.missing_photo_count===0,
    consent_true:base.consent===true,
    initial_description:base.description===seed.description,
    variant_a:base.description===seed.description+' Проверка ревизии A.',
    variant_b:base.description===seed.description+' Проверка ревизии B.'};
  if(op==='config') return done(out);
  if(op==='consent'){
    if(linked||!out.initial_description) return done(safeError('CONSENT_SCOPE'));
    const data=structuredClone(base);data.consent=true;
    return done(await post('/api/v7/lk/addad/draft',
      {draft_id:scope.source_draft_id,listing_id:null,data}));
  }
  if(op==='submit_hidden'){
    if(linked||!out.initial_description||!out.consent_true) return done(safeError('SUBMIT_SCOPE'));
    return done(await post('/api/v7/lk/addad/publish',
      {draft_id:scope.source_draft_id,listing_id:null}));
  }
  if(!linked||scope.listing_id===28||!hex(tokens.R0)) return done(safeError('EDIT_SCOPE'));
  const data=structuredClone(base);
  if(op==='edit_a'){
    if(out.status!=='moderation'||out.revision!==tokens.R0||D!==null||out.stale_draft_preserved
       ||!out.initial_description) return done(safeError('EDIT_A_SCOPE'));
    data.description=seed.description+' Проверка ревизии A.';
    return done(await post('/api/v7/lk/addad/draft',
      {listing_id:scope.listing_id,draft_id:null,revision:tokens.R0,data}));
  }
  if(op==='edit_b'||op==='stale_draft'){
    const expected=op==='edit_b'?tokens.D0:tokens.D1;
    if(out.status!=='moderation'||out.revision!==tokens.R0||out.editing_draft_id!==scope.working_draft_id
       ||out.draft_revision!==expected||out.stale_draft_preserved
       ||(op==='edit_b'?!out.variant_a:!out.variant_b)) return done(safeError('EDIT_B_SCOPE'));
    data.description=seed.description+(op==='edit_b'?' Проверка ревизии B.':' Проверка ревизии C.');
    return done(await post('/api/v7/lk/addad/draft',{listing_id:scope.listing_id,
      draft_id:scope.working_draft_id,revision:tokens.R0,draft_revision:tokens.D0,data}));
  }
  if(op==='stale_listing'||op==='delete_working'){
    if(out.status!=='rejected'||out.revision!==tokens.R1||out.revision===tokens.R0||D!==null
       ||!out.stale_draft_preserved||!out.initial_description)
      return done(safeError('REJECTED_SCOPE'));
    if(op==='delete_working') return done(await post('/api/v7/lk/addad/draft-delete',
      {id:scope.working_draft_id}));
    data.description=seed.description+' Проверка ревизии C.';
    return done(await post('/api/v7/lk/addad/draft',{listing_id:scope.listing_id,
      draft_id:scope.working_draft_id,revision:tokens.R0,draft_revision:tokens.D1,data}));
  }
  done(safeError('OPERATION_NOT_ALLOWED'));
})().catch(()=>done({transport_ok:false,guard:'REQUEST_FAILED'}));
"""


def _request(driver: Any, op: str, cfg: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    scope = {"site": SITE, "source_draft_id": cfg["source_draft_id"],
             "category_id": cfg["category_id"], "listing_id": state.get("listing_id") or 0,
             "working_draft_id": state.get("working_draft_id") or 0}
    answer = driver.execute_async_script(_JS, op, scope, state["revisions"], fixture_data(cfg))
    _need(isinstance(answer, dict), "API_RESPONSE_SHAPE")
    return answer


def _success(response: dict[str, Any]) -> bool:
    return response.get("transport_ok") is True and response.get("http") == 200 \
        and response.get("json_ok") is True and response.get("error_code") is None


def _hidden(snapshot: dict[str, Any], cfg: dict[str, Any], status: str, notices: int,
            working: int = 0) -> None:
    source, listing = snapshot["source"], snapshot["listing"]
    _need(isinstance(listing, dict) and listing["id"] != 28 and listing["owner_matches"] is True
          and listing["status"] == status and listing["hidden"] == 1
          and listing["category_id"] == cfg["category_id"] and listing["free_standard"] is True
          and listing["published_at"] is None and listing["expires_at"] is None
          and listing["first_published_at"] is None and listing["photo_count"] == 0
          and listing["initial_content"] is True and listing["owner_notification_count"] == notices
          and listing["other_owner_notification_count"] == 0, "HIDDEN_LISTING_INVARIANTS")
    _need(source["draft_id"] == cfg["source_draft_id"] and source["owner_matches"] is True
          and source["marker_matches"] is True and source["form_state"] == "submitted"
          and source["listing_id"] == listing["id"] and source["marker_listing_count"] == 1
          and source["marker_draft_count"] == (2 if working else 1), "SOURCE_INVARIANTS")
    expected = {cfg["source_draft_id"]} | ({working} if working else set())
    _need({d["id"] for d in snapshot["drafts"]} == expected
          and all(d["listing_id"] == listing["id"] and d["kind_draft"] and d["no_photos"]
                  for d in snapshot["drafts"]), "EXACT_DRAFT_SET_REQUIRED")
    for d in snapshot["drafts"]:
        _need(d["form_state"] == ("editing" if d["id"] == working else "submitted"),
              "DRAFT_ENVELOPE_REQUIRED")


def _working(snapshot: dict[str, Any], working_id: int) -> dict[str, Any]:
    rows = [d for d in snapshot["drafts"] if d["id"] == working_id]
    _need(len(rows) == 1, "WORKING_DRAFT_EXACT_ID")
    return rows[0]


def _source_without_counts(source: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in source.items()
            if k not in ("marker_draft_count", "marker_draft_id_if_unique")}


def _live_and_source_unchanged(before: dict[str, Any], after: dict[str, Any]) -> None:
    _need(before["listing"] == after["listing"]
          and _source_without_counts(before["source"]) == _source_without_counts(after["source"]),
          "WORKING_EDIT_CHANGED_LIVE_OR_SOURCE")


def run_phase(driver: Any, cfg: dict[str, Any], phase: str, journal_path: str | Path,
              *, execute: bool = False, oracle: Any = None) -> dict[str, Any]:
    """Run a named bounded phase. Preserve the same journal between phases.

    A pending request always blocks automatic repetition. Verified checkpoints can
    continue a partial phase only after their exact state is read back unchanged.
    The module never performs the intervening admin reject; root does that normally.
    """
    _cfg(cfg)
    _need(execute is True and phase in _PHASES, "EXPLICIT_PHASE_EXECUTION_REQUIRED")
    path = Path(journal_path)
    _need(path.parent.is_dir(), "JOURNAL_PARENT_REQUIRED")
    import sbx
    scope_hash = _hash({k: cfg[k] for k in (
        "expected_user_id", "expected_public_id", "category_id", "marker", "source_draft_id",
        "expected_geo_data_sha256", "expected_geo_row_sha256")})
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        _need(state.get("schema") == "viksale-stage9-conflicts/v1"
              and state.get("scope_sha256") == scope_hash
              and state.get("source_commit") == SOURCE_COMMIT, "JOURNAL_SCOPE")
    else:
        _need(phase == "submit_hidden", "SUBMIT_PHASE_MUST_START_JOURNAL")
        state = {"schema": "viksale-stage9-conflicts/v1", "scope_sha256": scope_hash,
                 "source_commit": SOURCE_COMMIT, "started_at_utc": _utc(),
                 "source_draft_id": cfg["source_draft_id"], "listing_id": None,
                 "working_draft_id": None, "pending_request": None, "steps": {}, "phases": {},
                 "revisions": {}, "snapshots": {}, "requests": {}, "checks": {},
                 "complete": False, "approval_requested": False, "admin_action_performed": False}
    reader = oracle or ContinuationOracle()
    state["call_succeeded"] = False
    state["last_phase"] = phase
    state["last_call_started_at_utc"] = _utc()

    def checkpoint() -> None:
        state["last_checkpoint_at_utc"] = _utc()
        sbx.write_local_file(str(path), json.dumps(state, ensure_ascii=False, indent=2,
                             sort_keys=True) + "\n", encoding="utf-8")

    def snapshot(name: str) -> dict[str, Any]:
        value = reader(state.get("listing_id") or 0, cfg)
        state["snapshots"][name] = value
        return value

    def begin(op: str) -> None:
        state["pending_request"] = op
        checkpoint()

    def finish(op: str, value: dict[str, Any]) -> None:
        state["steps"][op] = True
        state["checkpoint_snapshot"] = value
        state["pending_request"] = None
        checkpoint()

    def send(op: str) -> dict[str, Any]:
        begin(op)
        value = _request(driver, op, cfg, state)
        state["requests"][op] = value
        checkpoint()
        return value

    checkpoint()
    try:
        _need(state["pending_request"] is None, "PENDING_REQUEST_REQUIRES_RECONCILIATION")
        driver.set_script_timeout(40)
        driver.get(SITE + "/account/")
        account = driver.execute_script(_ACCOUNT_JS, cfg["expected_public_id"], SITE)
        _need(isinstance(account, dict) and all(value is True for value in account.values()),
              "CONTROLLED_PUBLIC_SESSION_REQUIRED")
        state["account"] = account
        completed_step = {"submit_hidden": "submit_hidden", "draft_conflict": "stale_draft",
                          "stale_listing_after_reject": "delete_working"}[phase]
        if state["phases"].get(phase) is True or state["steps"].get(completed_step) is True:
            completed_readback = snapshot("already_completed_readback")
            # A crash after the last verified checkpoint cannot replay submit or
            # deletion. The current named phase must still match that checkpoint.
            _need(completed_readback == state.get("checkpoint_snapshot"), "COMPLETED_CHECKPOINT_CHANGED")
            state["phases"][phase] = True
            if phase == "stale_listing_after_reject":
                state["complete"] = True
            state["last_call_status"] = "phase_already_completed_no_writes"
            state["call_succeeded"] = True
            checkpoint()
            return state
        fresh = snapshot("entry_" + phase)
        if phase != "stale_listing_after_reject" and state.get("checkpoint_snapshot") is not None:
            _need(fresh == state["checkpoint_snapshot"], "CHECKPOINT_CHANGED")

        if phase == "submit_hidden":
            _need(not state.get("listing_id"), "SOURCE_ALREADY_SUBMITTED")
            source = fresh["source"]
            _need(source["owner_matches"] is True and source["marker_matches"] is True
                  and source["unsent"] is True and source["kind_draft"] is True
                  and source["form_state"] is None and source["marker_draft_count"] == 1
                  and source["marker_listing_count"] == 0 and source["no_photos"] is True
                  and source["fixture_location_matches"] is True
                  and source["title_matches_initial"] is True
                  and source["description_matches_initial"] is True, "UNSENT_GEOGRAPHY_SCOPE")
            if not state["steps"].get("consent"):
                _need(source["data_sha256"] == cfg["expected_geo_data_sha256"]
                      and source["row_sha256"] == cfg["expected_geo_row_sha256"], "GEOGRAPHY_PIN_CHANGED")
                state["snapshots"]["geography_baseline"] = deepcopy(fresh)
                answer = send("consent")
                _need(_success(answer) and answer["id"] == cfg["source_draft_id"], "CONSENT_SAVE_FAILED")
                after = snapshot("consent_saved")
                _need(after["source"]["unsent"] is True and after["source"]["consent_true"] is True
                      and after["source"]["nonconsent_sha256"] == source["nonconsent_sha256"]
                      and after["source"]["data_sha256"] == answer["draft_revision"]
                      and after["source"]["marker_draft_count"] == 1
                      and after["source"]["marker_listing_count"] == 0, "CONSENT_SAVE_INVARIANTS")
                finish("consent", after)
            _need(snapshot("before_submit") == state["checkpoint_snapshot"], "SOURCE_CHANGED_BEFORE_SUBMIT")
            answer = send("submit_hidden")
            _need(_success(answer) and type(answer["id"]) is int and answer["id"] > 0
                  and answer["id"] != 28 and answer["status"] == "moderation"
                  and answer["duplicate"] is False and answer["edited"] is False, "SUBMIT_RESULT_UNVERIFIED")
            state["listing_id"] = answer["id"]
            checkpoint()
            after = snapshot("hidden_submitted")
            _hidden(after, cfg, "moderation", 0)
            finish("submit_hidden", after)
            state["phases"][phase] = True
            state["last_call_status"] = "hidden_moderation_fixture_ready"

        elif phase == "draft_conflict":
            _need(state["steps"].get("submit_hidden") is True, "HIDDEN_SUBMIT_REQUIRED")
            working_id = state.get("working_draft_id") or 0
            _hidden(fresh, cfg, "moderation", 0, working_id)
            config = _request(driver, "config", cfg, state)
            state["requests"]["config_draft_phase_entry"] = config
            _need(config.get("exact_scope") is True and config.get("status") == "moderation"
                  and config.get("stale_draft_preserved") is False, "EDIT_CONFIG_REQUIRED")
            if not state["steps"].get("edit_a"):
                _need(config.get("editing_draft_id") is None and isinstance(config.get("revision"), str)
                      and _HEX.fullmatch(config["revision"]), "NO_EXISTING_EDIT_REQUIRED")
                state["revisions"]["R0"] = config["revision"]
                answer = send("edit_a")
                _need(_success(answer) and type(answer["id"]) is int and answer["id"] > 0
                      and answer["id"] != cfg["source_draft_id"]
                      and isinstance(answer["draft_revision"], str), "EDIT_A_SAVE_FAILED")
                state["working_draft_id"] = answer["id"]
                state["revisions"]["D0"] = answer["draft_revision"]
                checkpoint()
                after = snapshot("edit_a_saved")
                _hidden(after, cfg, "moderation", 0, answer["id"])
                _live_and_source_unchanged(fresh, after)
                draft = _working(after, answer["id"])
                _need(draft["data_sha256"] == state["revisions"]["D0"]
                      and draft["base_revision"] == state["revisions"]["R0"], "EDIT_A_REVISION_UNVERIFIED")
                finish("edit_a", after)
            if not state["steps"].get("edit_b"):
                before = snapshot("before_edit_b")
                _need(before == state["checkpoint_snapshot"], "EDIT_CHANGED_BEFORE_B")
                answer = send("edit_b")
                _need(_success(answer) and answer["id"] == state["working_draft_id"]
                      and isinstance(answer["draft_revision"], str)
                      and answer["draft_revision"] != state["revisions"]["D0"], "EDIT_B_SAVE_FAILED")
                state["revisions"]["D1"] = answer["draft_revision"]
                after = snapshot("edit_b_saved")
                _hidden(after, cfg, "moderation", 0, state["working_draft_id"])
                _live_and_source_unchanged(before, after)
                draft = _working(after, state["working_draft_id"])
                _need(draft["data_sha256"] == state["revisions"]["D1"]
                      and draft["base_revision"] == state["revisions"]["R0"], "EDIT_B_REVISION_UNVERIFIED")
                finish("edit_b", after)
            before = snapshot("before_stale_draft")
            _need(before == state["checkpoint_snapshot"], "EDIT_CHANGED_BEFORE_STALE")
            config_before = _request(driver, "config", cfg, state)
            answer = send("stale_draft")
            after = snapshot("after_stale_draft")
            config_after = _request(driver, "config", cfg, state)
            state["requests"]["config_after_stale_draft"] = config_after
            state["checks"]["stale_draft_unchanged"] = before == after and config_before == config_after
            _need(answer.get("transport_ok") is True and answer.get("http") == 409
                  and answer.get("error_code") == "DRAFT_CONFLICT"
                  and state["checks"]["stale_draft_unchanged"], "DRAFT_CONFLICT_NOT_VERIFIED")
            finish("stale_draft", after)
            state["phases"][phase] = True
            state["last_call_status"] = "draft_conflict_verified_awaiting_normal_admin_reject"

        else:
            _need(state["phases"].get("draft_conflict") is True, "DRAFT_CONFLICT_PHASE_REQUIRED")
            working_id = state["working_draft_id"]
            if not state["steps"].get("stale_listing"):
                _hidden(fresh, cfg, "rejected", 1, working_id)
                old = state["snapshots"]["after_stale_draft"]
                _need(fresh["source"] == old["source"] and fresh["drafts"] == old["drafts"],
                      "REJECT_CHANGED_SOURCE_OR_WORKING_DRAFT")
                for key in ("preserved_sha256", "rights_sha256", "created_at", "published_at",
                            "expires_at", "first_published_at", "photo_count", "initial_content"):
                    _need(fresh["listing"][key] == old["listing"][key], "REJECT_PRESERVATION_FAILED")
                config_before = _request(driver, "config", cfg, state)
                _need(config_before.get("exact_scope") is True and config_before.get("status") == "rejected"
                      and config_before.get("editing_draft_id") is None
                      and config_before.get("stale_draft_preserved") is True
                      and isinstance(config_before.get("revision"), str)
                      and _HEX.fullmatch(config_before["revision"])
                      and config_before["revision"] != state["revisions"]["R0"], "REJECT_REVISION_UNVERIFIED")
                state["revisions"]["R1"] = config_before["revision"]
                state["snapshots"]["post_reject_baseline"] = deepcopy(fresh)
                checkpoint()
                answer = send("stale_listing")
                after = snapshot("after_stale_listing")
                config_after = _request(driver, "config", cfg, state)
                state["requests"]["config_after_stale_listing"] = config_after
                state["checks"]["stale_listing_unchanged"] = fresh == after and config_before == config_after
                _need(answer.get("transport_ok") is True and answer.get("http") == 409
                      and answer.get("error_code") == "EDIT_CONFLICT"
                      and state["checks"]["stale_listing_unchanged"], "EDIT_CONFLICT_NOT_VERIFIED")
                finish("stale_listing", after)
            before = snapshot("before_delete_working")
            _need(before == state["checkpoint_snapshot"], "WORKING_CHANGED_BEFORE_DELETE")
            _hidden(before, cfg, "rejected", 1, working_id)
            draft = _working(before, working_id)
            _need(draft["data_sha256"] == state["revisions"]["D1"]
                  and draft["base_revision"] == state["revisions"]["R0"], "DELETE_EXACT_WORKING_SCOPE")
            answer = send("delete_working")
            _need(_success(answer) and answer["ok"] is True, "DELETE_WORKING_FAILED")
            after = snapshot("after_delete_working")
            _hidden(after, cfg, "rejected", 1)
            _live_and_source_unchanged(before, after)
            _need(after["drafts"] == [d for d in before["drafts"] if d["id"] != working_id],
                  "DELETE_CHANGED_SUBMITTED_SOURCE")
            finish("delete_working", after)
            state["phases"][phase] = True
            state["complete"] = True
            state["last_call_status"] = "both_conflicts_verified_edit_removed_base_rejected_hidden"
        state.pop("error_class", None)
        state.pop("error_code", None)
        state["call_succeeded"] = True
    except Exception as error:
        state["last_call_status"] = "stopped_reconciliation_required"
        state["error_class"] = type(error).__name__
        if isinstance(error, ProbeError):
            state["error_code"] = str(error)
        try:
            snapshot("on_stop")
        except Exception as oracle_error:
            state["stop_oracle_error_class"] = type(oracle_error).__name__
    state["last_phase"] = phase
    checkpoint()
    return state
