"""Exact-fixture read-only oracle for viksale_free_cycle.py.

Only sbx.files_v2 capabilities, db_ping and db_query. No direct DB driver,
PDO, new endpoint, db_execute, restore, secret/config read or raw-response log.
Prepared locally, never executed here. listing_id==0 checks readiness.
"""
from __future__ import annotations

from decimal import Decimal
import inspect
import re
from typing import Any

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MARKER = re.compile(r"^QA-[0-9]{8}-[A-Za-z0-9]{6,16}$")
_REQUIRED = {
    "users": {"id", "public_id", "status", "email_verified_at"},
    "ads": {"id", "user_id", "category_id", "status", "hidden", "title", "description",
            "price", "created_at", "published_at", "expires_at"},
    "vs_listing_ext": {"listing_id", "user_id", "seller_kind", "limit_key",
                       "placement_source", "photos_limit", "first_published_at", "updated_at"},
    "vs_addad_photos": {"id", "user_id", "listing_id", "position", "rotation"},
    "vs_notifications": {"user_id", "type", "dedup_key"},
}


class OracleError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)


def _need(value: Any, code: str) -> None:
    if not value:
        raise OracleError(code)


def _integer(value: Any) -> int:
    _need(not isinstance(value, bool), "ORACLE_INTEGER_INVALID")
    try:
        converted = int(value)
    except (TypeError, ValueError):
        raise OracleError("ORACLE_INTEGER_INVALID") from None
    _need(str(converted) == str(value) or isinstance(value, int), "ORACLE_INTEGER_INVALID")
    return converted


class ReadOnlyFixtureOracle:
    def __init__(self) -> None:
        self.api = None
        self.prepared = False
        self.ext_fingerprint_sql = ""

    def rows(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        _need(self.api is not None, "ORACLE_NOT_INITIALIZED")
        _need(sql.lstrip().upper().startswith(("SELECT ", "DESCRIBE ")), "ORACLE_READ_ONLY_SCOPE")
        try:
            # A different signature requires review, never SQL interpolation.
            inspect.signature(self.api.db_query).bind(sql, params=params or [])
        except (TypeError, ValueError):
            raise OracleError("SDK_DB_QUERY_SIGNATURE_UNVERIFIED") from None
        try:
            response = self.api.db_query(sql, params=params or [])
        except Exception:
            raise OracleError("HANDLER_READ_ONLY_QUERY_FAILED") from None
        if isinstance(response, dict) and isinstance(response.get("data"), dict):
            response = response["data"]
        _need(isinstance(response, dict) and isinstance(response.get("rows"), list),
              "SDK_DB_QUERY_RESPONSE_UNVERIFIED")
        rows = response["rows"]
        _need(all(isinstance(row, dict) for row in rows), "SDK_ROW_SHAPE_UNVERIFIED")
        return rows

    def one(self, sql: str, params: list[Any] | None = None) -> dict[str, Any]:
        rows = self.rows(sql, params)
        _need(len(rows) == 1, "ORACLE_EXPECTED_EXACTLY_ONE_ROW")
        return rows[0]

    def prepare(self) -> None:
        if self.prepared:
            return
        import sbx
        self.api = sbx.files_v2
        try:
            caps = self.api.capabilities()
        except Exception:
            raise OracleError("HANDLER_CAPABILITIES_FAILED") from None
        _need(isinstance(caps, dict) and isinstance(caps.get("features"), dict)
              and caps["features"].get("database") is True, "DATABASE_READ_CAPABILITY_REQUIRED")
        try:
            ping = self.api.db_ping()
        except Exception:
            raise OracleError("DATABASE_PING_FAILED") from None
        if isinstance(ping, dict) and isinstance(ping.get("data"), dict):
            ping = ping["data"]
        _need(isinstance(ping, dict) and (
            ping.get("ok") is True or ping.get("connected") is True
            or ping.get("status") in ("ok", "connected", "success")),
            "DATABASE_PING_SHAPE_UNVERIFIED")
        columns: dict[str, set[str]] = {}
        for table, required in _REQUIRED.items():
            found = self.rows("DESCRIBE " + table)
            names = {row.get("Field") for row in found}
            _need(all(isinstance(name, str) and _IDENTIFIER.fullmatch(name) for name in names),
                  "DATABASE_COLUMN_METADATA_UNVERIFIED")
            _need(required <= names, "DATABASE_REQUIRED_COLUMNS_MISSING")
            columns[table] = names
        # Hash every ext column except updated_at on the server. No values from
        # unknown optional rights columns are exported. Names came from DESCRIBE.
        parts = []
        quote = chr(96)
        for name in sorted(columns["vs_listing_ext"] - {"updated_at"}):
            identifier = quote + name + quote
            parts.append("CONCAT('" + name + "=',IFNULL(HEX(CAST(" + identifier + " AS CHAR)),'NULL'))")
        self.ext_fingerprint_sql = "SHA2(CONCAT_WS('|'," + ",".join(parts) + "),256)"
        probe = self.one("SELECT SHA2(CONCAT_WS('|',CONCAT('probe=',HEX(CAST(1 AS CHAR)))),256) AS fp")
        _need(isinstance(probe.get("fp"), str) and re.fullmatch(r"[a-f0-9]{64}", probe["fp"]),
              "READ_ONLY_FINGERPRINT_FUNCTIONS_UNVERIFIED")
        self.prepared = True

    def account_matches(self, user_id: int, public_id: int) -> bool:
        row = self.one(
            "SELECT (public_id = ?) AS public_matches, (status = 'active') AS active_ok, "
            "(email_verified_at IS NOT NULL) AS email_ok FROM users WHERE id = ? LIMIT 2",
            [public_id, user_id],
        )
        return all(_integer(row[key]) == 1 for key in ("public_matches", "active_ok", "email_ok"))

    def marker_count(self, user_id: int, marker: str) -> int:
        return _integer(self.one(
            "SELECT COUNT(*) AS n FROM ads WHERE user_id = ? AND LOCATE(?,title) > 0",
            [user_id, marker],
        )["n"])

    def __call__(self, listing_id: int, user_id: int, marker: str, public_id: int) -> dict[str, Any]:
        _need(type(listing_id) is int and listing_id >= 0 and type(user_id) is int and user_id > 0
              and type(public_id) is int and public_id > 0 and isinstance(marker, str)
              and _MARKER.fullmatch(marker), "ORACLE_INPUT_SCOPE")
        self.prepare()
        _need(self.account_matches(user_id, public_id), "CONTROLLED_ACCOUNT_MAPPING_FAILED")
        count = self.marker_count(user_id, marker)
        if listing_id == 0:
            return {"ready": True, "controlled_account_matches": True, "marker_listing_count": count}
        # The marker filter prevents an incorrect ID from exporting another
        # listing's title or description to the harness.
        ad = self.one(
            "SELECT id,category_id,status,hidden,title,description,price,created_at,published_at,expires_at "
            "FROM ads WHERE id = ? AND user_id = ? AND LOCATE(?,title) > 0 LIMIT 2",
            [listing_id, user_id, marker],
        )
        ext = self.one(
            "SELECT seller_kind,limit_key,placement_source,photos_limit,first_published_at,"
            + self.ext_fingerprint_sql + " AS rights_fingerprint "
            "FROM vs_listing_ext WHERE listing_id = ? AND user_id = ? LIMIT 2",
            [listing_id, user_id],
        )
        photos = self.rows(
            "SELECT id,position,rotation FROM vs_addad_photos "
            "WHERE listing_id = ? AND user_id = ? ORDER BY position,id LIMIT 3",
            [listing_id, user_id],
        )
        total_photos = _integer(self.one(
            "SELECT COUNT(*) AS n FROM vs_addad_photos WHERE listing_id = ?", [listing_id],
        )["n"])
        _need(total_photos == len(photos), "PHOTO_OTHER_OWNER_OR_EXTRA_ROWS")
        notices = self.one(
            "SELECT COALESCE(SUM(CASE WHEN user_id = ? THEN 1 ELSE 0 END),0) AS owner_n,"
            "COALESCE(SUM(CASE WHEN user_id <> ? THEN 1 ELSE 0 END),0) AS other_n "
            "FROM vs_notifications WHERE type IN ('listing_admin_approve','listing_admin_reject',"
            "'listing_admin_expire','listing_admin_remoder') AND dedup_key LIKE 'vka:%' "
            "AND SUBSTRING_INDEX(SUBSTRING_INDEX(dedup_key,':',3),':',-1) = CAST(? AS CHAR)",
            [user_id, user_id, listing_id],
        )
        try:
            price = Decimal(str(ad["price"]))
        except Exception:
            raise OracleError("FIXTURE_PRICE_UNVERIFIED") from None
        _need(price == price.to_integral_value(), "FIXTURE_PRICE_NOT_INTEGER")
        return {
            "listing_id": _integer(ad["id"]),
            "owner_matches": True,
            "marker_matches": True,
            "marker_listing_count": count,
            "status": str(ad["status"]),
            "hidden": _integer(ad["hidden"]),
            "category_id": _integer(ad["category_id"]),
            "created_at": ad["created_at"],
            "published_at": ad["published_at"],
            "expires_at": ad["expires_at"],
            "first_published_at": ext["first_published_at"],
            "free_standard": ext["seller_kind"] == "own" and ext["limit_key"] == "standard"
                             and ext["placement_source"] == "free" and _integer(ext["photos_limit"]) == 10,
            "rights_fingerprint": ext["rights_fingerprint"],
            "title": ad["title"],
            "description": ad["description"],
            "price": int(price),
            "photos": [
                {"id": _integer(photo["id"]), "position": _integer(photo["position"]),
                 "rotation": _integer(photo["rotation"]), "owner_matches": True}
                for photo in photos
            ],
            "notification_count": _integer(notices["owner_n"]),
            "notification_other_owner_count": _integer(notices["other_n"]),
        }


_ORACLE: ReadOnlyFixtureOracle | None = None


def read_fixture_state(listing_id: int, expected_user_id: int, marker: str,
                       expected_public_id: int) -> dict[str, Any]:
    global _ORACLE
    if _ORACLE is None:
        _ORACLE = ReadOnlyFixtureOracle()
    return _ORACLE(listing_id, expected_user_id, marker, expected_public_id)

