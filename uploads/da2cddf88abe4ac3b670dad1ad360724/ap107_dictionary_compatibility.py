"""Read-only AP107 package dictionary -> active public categories compatibility.
Only capabilities/ping/full-schema/db_query. No ads, business rows, browser,
login, PHP, DML or site-file operations. Only the final job report is written.
"""
import contextlib
import hashlib
import io
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

STREAM = "stream_224b355297"
QUEUE = "Garik1974/chatgpt-cloud-agent"
DICT_SIZE = 19114
DICT_SHA = "f64540cd67c4e0b614cb43628036ab6015053f77bc55d4e0fceb29a0455c4e34"
REPORT = "ap107_dictionary_compatibility_report.json"
PAGE_SIZE = 100
MAX_PAGES = 200
SLUG = re.compile(r"^[a-z0-9-]{1,120}$")
# PHP trim() considers only NUL, TAB, LF, VT, CR and ASCII space. Removing
# these throughout a name is equivalent for the nonempty-after-trim predicate.
# name is varchar(120), so mb_substr(...,0,120) does not shorten this column.
NAME_VALUE = "name"
for _code in (0, 9, 10, 11, 13, 32):
    NAME_VALUE = "REPLACE(" + NAME_VALUE + ", CHAR(" + str(_code) + "), '')"
KEEP = "id > 0 AND LENGTH(" + NAME_VALUE + ") > 0"
COUNTS_SQL = "SELECT COUNT(*) AS active_rows, COALESCE(SUM(CASE WHEN " + KEEP + " THEN 1 ELSE 0 END),0) AS valid_rows, COALESCE(MAX(id),0) AS max_id FROM categories WHERE active = 1"
PAGE_SQL = "SELECT id, parent_id, slug, active FROM categories WHERE active = 1 AND " + KEEP + " AND id > ? AND id <= ? ORDER BY id LIMIT 100"


class Stop(Exception):
    pass


class Discard(io.TextIOBase):
    def write(self, value):
        return len(value)


def need(ok, code):
    if not ok:
        raise Stop(code)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(raw):
    need(type(raw) is dict, "response_not_object")
    return raw["data"] if type(raw.get("data")) is dict else raw


def integer(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r"[0-9]+", value), "integer_shape_unknown")
    result = int(value)
    need(0 <= result <= 4294967295, "integer_out_of_range")
    return result


def context():
    job = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    need(re.fullmatch(r"[0-9a-f]{32}", job), "invalid_job")
    need(os.environ.get("CLOUD_AGENT_STREAM_ID") == STREAM, "wrong_stream")
    need(os.environ.get("CLOUD_AGENT_REPOSITORY") == QUEUE and os.environ.get("CLOUD_AGENT_BRANCH") == "main", "wrong_queue")
    u = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
    need(u.scheme == "https" and u.netloc == "cc131013.tw1.ru" and u.path in ("", "/") and not u.query and not u.fragment, "wrong_site")
    inp, out = Path(os.environ.get("CLOUD_AGENT_INPUT_DIR", "")), Path(os.environ.get("CLOUD_AGENT_OUTPUT_DIR", ""))
    need(inp.is_absolute() and inp.is_dir() and out.is_absolute() and out.is_dir(), "invalid_job_directories")
    source = inp / "cat-synonyms.json"
    need(source.is_file() and not source.is_symlink() and source.stat().st_size == DICT_SIZE, "dictionary_file_invalid")
    data = source.read_bytes()
    need(sha(data) == DICT_SHA, "dictionary_sha_mismatch")
    dictionary = json.loads(data)
    need(type(dictionary) is dict and type(dictionary.get("syn")) is dict and type(dictionary.get("pop")) is list, "dictionary_shape_invalid")
    need(len(dictionary["syn"]) == 458 and len(dictionary["pop"]) == 10, "dictionary_counts_mismatch")
    for values in list(dictionary["syn"].values()) + [dictionary["pop"]]:
        need(type(values) is list and all(type(v) is str and SLUG.fullmatch(v) for v in values), "dictionary_slug_invalid")
    need(not (out / REPORT).exists(), "report_exists")
    return job, out, dictionary


def schema_gate(api):
    cursor, seen, names, ddl, pages = 0, set(), set(), None, 0
    for pages in range(1, MAX_PAGES + 1):
        key = json.dumps(cursor, sort_keys=True)
        need(key not in seen, "schema_cursor_cycle")
        seen.add(key)
        page = unpack(api.db_schema(limit=100, cursor=cursor))
        need(type(page.get("tables")) is list and type(page.get("has_more")) is bool and page.get("scan_truncated") is not True, "schema_incomplete")
        for item in page["tables"]:
            need(type(item) is dict, "schema_table_shape")
            name = item.get("table", item.get("name", item.get("table_name")))
            need(type(name) is str and re.fullmatch(r"[A-Za-z0-9_$]{1,64}", name) and name not in names, "schema_table_identifier")
            names.add(name)
            if name == "categories":
                ddl = item.get("create_sql")
        need(len(names) <= 20000, "schema_table_limit")
        if page["has_more"] is False:
            break
        nxt = page.get("next_cursor")
        need(type(nxt) in (int, str) and nxt != cursor and (type(nxt) is not str or len(nxt) <= 1024), "schema_next_cursor")
        cursor = nxt
    else:
        raise Stop("schema_page_limit")
    need(type(ddl) is str and len(ddl.encode()) <= 131072, "categories_ddl_missing")
    cols = {m.group(1): (m.group(2).lower(), m.group(3)) for m in re.finditer(r"^\s*`([A-Za-z0-9_]+)`\s+([A-Za-z]+)(?:\(([0-9,]+)\))?", ddl, re.M)}
    need(all(k in cols for k in ("id", "parent_id", "slug", "active", "name")), "category_columns_missing")
    need(cols["id"][0] == "int" and cols["parent_id"][0] == "int" and cols["active"][0] == "tinyint", "category_id_types_changed")
    need(cols["name"] == ("varchar", "120") and cols["slug"] == ("varchar", "120"), "category_text_types_changed")
    need(re.search(r"PRIMARY KEY\s*\(\s*`id`\s*\)", ddl, re.I), "category_primary_key_changed")
    return {"complete": True, "pages": pages, "table_count": len(names), "categories_ddl_sha256": sha(ddl.encode()), "required_columns_and_id_pk_confirmed": True}


def query(api, sql, params, max_rows, record):
    record["select_queries"] += 1
    response = unpack(api.db_query(sql, params=params, max_rows=max_rows, offset=0, max_bytes=131072))
    need(response.get("ok") is not False and not response.get("error"), "query_failed")
    need(not response.get("truncated"), "query_truncated")
    rows = response.get("rows")
    need(type(rows) is list and len(rows) <= max_rows and all(type(row) is dict for row in rows), "query_rows_unknown")
    return rows


def counts(api, record):
    rows = query(api, COUNTS_SQL, None, 1, record)
    need(len(rows) == 1, "aggregate_shape_unknown")
    return {k: integer(rows[0].get(k)) for k in ("active_rows", "valid_rows", "max_id")}


def read_categories(api, record):
    before = counts(api, record)
    need(before["valid_rows"] <= PAGE_SIZE * MAX_PAGES, "category_row_limit")
    by, last, pages, ended = {}, 0, 0, False
    for pages in range(1, MAX_PAGES + 1):
        rows = query(api, PAGE_SQL, [last, before["max_id"]], PAGE_SIZE, record)
        for row in rows:
            ident, parent = integer(row.get("id")), integer(row.get("parent_id") or 0)
            need(ident > last and ident <= before["max_id"] and ident not in by and integer(row.get("active")) == 1, "category_page_order_or_identity")
            slug = row.get("slug")
            need(slug is None or type(slug) is str, "category_slug_shape")
            # PHP preg_match uses ^...$ (including its final-newline behavior).
            slug = slug if slug and SLUG.match(slug) else ""
            by[ident] = {"parent": parent, "slug": slug}
            last = ident
        if len(rows) < PAGE_SIZE:
            ended = True
            break
    need(ended, "category_page_limit")
    after = counts(api, record)
    need(before == after and len(by) == before["valid_rows"], "category_count_changed_or_incomplete")
    record["category_read"] = {"complete": True, "pages": pages, "active_rows": before["active_rows"], "kept_nonempty_name_rows": len(by),
        "excluded_id_or_empty_name_rows": before["active_rows"] - len(by), "start_end_count_and_max_id_equal": True,
        "all_rows_exported": False, "consistency_limit": "bounded scan with count/max_id checks; not an atomic database snapshot"}
    return by


def assess(dictionary, by):
    syn = dictionary["syn"]
    syn_slugs = set(s for values in syn.values() for s in values)
    pop_slugs = set(dictionary["pop"])
    targets = syn_slugs | pop_slugs
    # Mirrors only the source conditions necessary to interpret the slug map.
    # Active nodes whose parent is absent are promoted to roots, not discarded.
    parents = {i: n["parent"] if n["parent"] in by else 0 for i, n in by.items()}
    orphans = {i for i, n in by.items() if n["parent"] and n["parent"] not in by}
    children = set(p for p in parents.values() if p)
    invalid_reachability = 0
    for ident in by:
        current, seen, depth = ident, set(), -1
        while current and current not in seen:
            seen.add(current)
            depth += 1
            current = parents[current]
        if current or depth > 8:
            invalid_reachability += 1
    mapping = defaultdict(list)
    for ident, node in by.items():
        if node["slug"]:
            mapping[node["slug"]].append(ident)
    duplicate_slugs = {s for s, ids in mapping.items() if len(ids) > 1}
    missing = targets - mapping.keys()
    ambiguous = targets & duplicate_slugs
    unique = {s for s in targets if len(mapping.get(s, [])) == 1}
    full_words = partial_words = no_words = resolved_relations = 0
    for values in syn.values():
        resolved = sum(s in unique for s in values)
        resolved_relations += resolved
        if resolved == len(values):
            full_words += 1
        elif resolved:
            partial_words += 1
        else:
            no_words += 1
    nonleaf_pop = sorted(s for s in pop_slugs & unique if mapping[s][0] in children)
    build_ready = bool(by) and invalid_reachability == 0 and not duplicate_slugs
    return {"dictionary_synonym_keys": len(syn), "dictionary_synonym_target_slugs": len(syn_slugs), "dictionary_popular_slugs": len(pop_slugs),
      "dictionary_combined_distinct_slugs": len(targets), "uniquely_resolved_target_slugs": len(unique),
      "missing_dictionary_slugs": sorted(missing), "ambiguous_dictionary_slugs": sorted(ambiguous),
      "missing_popular_slugs": sorted(pop_slugs & missing), "ambiguous_popular_slugs": sorted(pop_slugs & ambiguous),
      "synonym_words_all_targets_unique": full_words, "synonym_words_some_targets_unique": partial_words, "synonym_words_no_unique_targets": no_words,
      "resolved_synonym_relations": resolved_relations, "base_popular_nonleaf_slugs": nonleaf_pop,
      "active_orphans_promoted_to_root_count": len(orphans), "dictionary_targets_promoted_to_root_count": sum(mapping[s][0] in orphans for s in unique),
      "invalid_cycle_or_depth_node_count": invalid_reachability, "all_active_tree_duplicate_valid_slug_count": len(duplicate_slugs),
      "vscat_slug_map_build_preconditions_satisfied": build_ready,
      "all_dictionary_targets_uniquely_resolve": not missing and not ambiguous,
      "compatible_with_current_vscat_slug_mapping": build_ready and not missing and not ambiguous,
      "popular_semantics": "The pinned base fallback accepts any existing slug, including a non-leaf; manual/ads popular branches require leaves. Ads/popular business rows were not read.",
      "effective_runtime_dictionary_claimed": False}


def main():
    job, out, dictionary = context()
    report = {"schema": "viksale-ap107-dictionary-compatibility/v1", "job_id": job, "stream_id": STREAM,
      "started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "started",
      "source_dictionary_pin": {"input_name": "cat-synonyms.json", "size_bytes": DICT_SIZE, "sha256": DICT_SHA,
          "git_blob": "7f6030086142445ee73a40ecaea86b5a61a0602e", "source_ref": "87b715e2a5d658e54351bbd1b2b42c22f7f12d41"},
      "mapping_basis": {"table": "categories", "where": "active = 1", "live_bootstrap_pin_job": "877b1c0e10214b4fb559c81f1c14f00d",
          "live_bootstrap_sha256": "b41f24a6737392a24e783ea776b6735e2329cf08358563ce3578cefceb574413", "live_tree_pin_job": "f4f2c4daccd84495802b8c8c7584d536"},
      "select_queries": 0, "database_writes": 0, "site_file_operations": 0, "business_rows_read": False, "category_names_exported": False,
      "browser_started": False, "php_executed": False, "live_installation_performed": False}
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
        try:
            import sbx
            api = sbx.files_v2
            for method in ("capabilities", "db_ping", "db_schema", "db_query"):
                need(callable(getattr(api, method, None)), "public_sdk_method_missing")
            caps = api.capabilities()
            need(type(caps) is dict and type(caps.get("features")) is dict and caps["features"].get("database") is True, "database_capability_unconfirmed")
            report["database_capability"] = True
            ping = unpack(api.db_ping())
            need(ping.get("connected") is not False and ping.get("ok") is not False, "ping_failed")
            report["db_schema"] = schema_gate(api)
            report["compatibility"] = assess(dictionary, read_categories(api, report))
            c = report["compatibility"]
            report["summary_counts"] = {"active_category_rows": report["category_read"]["active_rows"],
                "kept_category_nodes": report["category_read"]["kept_nonempty_name_rows"],
                "dictionary_synonym_keys": c["dictionary_synonym_keys"],
                "distinct_synonym_target_slugs": c["dictionary_synonym_target_slugs"],
                "distinct_popular_slugs": c["dictionary_popular_slugs"],
                "combined_distinct_target_slugs": c["dictionary_combined_distinct_slugs"],
                "unique_resolved_targets": c["uniquely_resolved_target_slugs"],
                "missing_targets": len(c["missing_dictionary_slugs"]),
                "ambiguous_targets": len(c["ambiguous_dictionary_slugs"]),
                "nonleaf_popular_targets": len(c["base_popular_nonleaf_slugs"])}
            report["status"] = "observation_completed"
        except Exception as exc:
            report["status"] = "observation_incomplete"
            report.update({"error_code": str(exc)} if isinstance(exc, Stop) else {"error_type": type(exc).__name__[:80]})
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    with (out / REPORT).open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"report": REPORT, "status": report["status"]}))
    return 0 if report["status"] == "observation_completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
