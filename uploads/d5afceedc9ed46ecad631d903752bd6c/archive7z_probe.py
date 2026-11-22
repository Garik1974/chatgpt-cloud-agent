"""Read-only format/capability/listing probe for two pinned project 7z files.

No source contents, raw native output, member payloads, credentials, or arbitrary
archive member names leave memory. No extraction, installation or network access.
The parent supplies archive2_records.json as a pinned Cloud Agent input.
"""
import hashlib
import importlib.util
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import threading
import time


SOURCE_SHA256 = "aaef1056dd7ec22496100102bfd65b373dd2eadbaedc23b5b7a6e0671014debb"
SOURCE_GIT_BLOB = "4d8ea1e6ee192765f95e7ff530bb68d2fa921c23"
SOURCE_SIZE = 62149024
SOURCE_MTIME = "1793005369624937400"
EXACT_SOURCES = {
    "КОД ВС интернет магазин/www/shop/data/geo/kladr_base.7z":
        r"C:\Users\igor_\Desktop\КОД ВС интернет магазин\www\shop\data\geo\kladr_base.7z",
    "интернет-магазин/www/shop/data/geo/kladr_base.7z":
        r"C:\Users\igor_\Desktop\интернет-магазин\www\shop\data\geo\kladr_base.7z",
}
SOURCE_ROOTS = (
    r"C:\Users\igor_\Desktop\КОД ВС интернет магазин",
    r"C:\Users\igor_\Desktop\интернет-магазин",
    r"C:\Users\igor_\Desktop\АДМИНКА интернет магазина",
)
PUBLIC_KLADR_MEMBERS = frozenset({
    "KLADR.DBF", "STREET.DBF", "SOCRBASE.DBF", "ALTNAMES.DBF", "DOMA.DBF",
    "FLAT.DBF", "KLADR", "kladr",
})
MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_LIST_BYTES = 256 * 1024
MAX_ERROR_BYTES = 64 * 1024
MAX_MEMBERS = 250
MAX_REPORT_BYTES = 512 * 1024
MAX_EXECUTABLE_BYTES = 64 * 1024 * 1024
TAR_LONG = re.compile(
    r"^(?P<mode>[bcdhlps-][rwxStTs-]{9})(?:[+@.])?\s+\d+\s+\S+\s+\S+\s+"
    r"(?P<size>\d+)\s+\S+\s+\d+\s+\S+\s+(?P<path>.+)$"
)


def require(ok, code):
    if not ok:
        raise ValueError(code)


def identity(s):
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns,
            s.st_mode, getattr(s, "st_file_attributes", 0))


def path_key(path):
    return ntpath.normcase(ntpath.normpath(str(path)))


def no_reparse(path):
    for item in (path, *path.parents):
        s = item.lstat()
        require(not stat.S_ISLNK(s.st_mode)
                and not getattr(s, "st_file_attributes", 0) & 0x400,
                "reparse_path_forbidden")


def overlap_source(path):
    value = path_key(path)
    return any(value == path_key(root) or value.startswith(path_key(root) + "\\")
               for root in SOURCE_ROOTS)


def hash_regular(path, max_bytes, git_blob=False):
    no_reparse(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size <= max_bytes,
            "file_type_or_budget_invalid")
    h = hashlib.sha256()
    g = hashlib.sha1(b"blob " + str(before.st_size).encode("ascii") + b"\0") if git_blob else None
    prefix, total = b"", 0
    with path.open("rb") as handle:
        opened = os.fstat(handle.fileno())
        require(identity(opened)[:4] == identity(before)[:4], "file_open_identity_changed")
        while True:
            chunk = handle.read(min(1024 * 1024, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            require(total <= max_bytes, "file_grew_beyond_budget")
            if not prefix:
                prefix = chunk[:32]
            h.update(chunk)
            if g is not None:
                g.update(chunk)
        require(identity(os.fstat(handle.fileno()))[:4] == identity(before)[:4],
                "file_handle_changed_during_read")
    require(total == before.st_size and identity(path.lstat()) == identity(before),
            "file_changed_during_read")
    no_reparse(path)
    return {"size_bytes": total, "sha256": h.hexdigest(),
            "git_blob_sha1": g.hexdigest() if g is not None else None,
            "mtime_ns": str(before.st_mtime_ns)}, prefix, identity(before)


def verify_source(row):
    name = row["repository_path"]
    require(name in EXACT_SOURCES and row["source_path"] == EXACT_SOURCES[name],
            "source_not_in_exact_scope")
    expected = {"size_bytes": SOURCE_SIZE, "sha256": SOURCE_SHA256,
                "git_blob_sha1": SOURCE_GIT_BLOB, "mtime_ns": SOURCE_MTIME}
    require(all(row.get(k) == v for k, v in expected.items()), "source_input_pin_mismatch")
    facts, prefix, source_identity = hash_regular(Path(row["source_path"]), MAX_SOURCE_BYTES, True)
    require(facts == expected, "source_content_or_timestamp_changed")
    require(prefix[:6] == b"7z\xbc\xaf\x27\x1c", "sevenzip_signature_not_present")
    return {"repository_path": name, **facts, "sevenzip_signature_verified": True}, source_identity


def native_environment(executable):
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "SystemDrive", "TEMP", "TMP")
           if k in os.environ}
    env["PATH"] = str(Path(executable).parent)
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    return env


def run_bounded(executable, arguments, cwd, timeout, stdout_limit):
    process = subprocess.Popen([str(executable), *arguments], shell=False,
        cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=native_environment(executable),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    counts = {"stdout": 0, "stderr": 0}
    limits = {"stdout": stdout_limit, "stderr": MAX_ERROR_BYTES}
    overflow = threading.Event()
    failed_read = threading.Event()

    def drain(name, pipe):
        try:
            while True:
                raw = pipe.read(4096)
                if not raw:
                    break
                counts[name] += len(raw)
                room = limits[name] - len(buffers[name])
                if room > 0:
                    buffers[name].extend(raw[:room])
                if counts[name] > limits[name]:
                    overflow.set()
        except Exception:
            failed_read.set()
        finally:
            pipe.close()

    workers = [threading.Thread(target=drain, args=(name, getattr(process, name)), daemon=True)
               for name in ("stdout", "stderr")]
    for worker in workers:
        worker.start()
    deadline = time.monotonic() + timeout
    timed_out = False
    while process.poll() is None:
        if overflow.is_set() or failed_read.is_set() or time.monotonic() >= deadline:
            timed_out = time.monotonic() >= deadline
            process.kill()
            break
        time.sleep(0.02)
    process.wait(timeout=5)
    for worker in workers:
        worker.join(timeout=5)
    require(not any(worker.is_alive() for worker in workers), "native_pipe_drain_incomplete")
    raw_error = bytes(buffers["stderr"]).lower()
    report = {"exit_code": process.returncode, "timed_out": timed_out,
              "output_budget_exceeded": overflow.is_set(), "pipe_read_failed": failed_read.is_set(),
              "stdout_bytes": counts["stdout"], "stderr_bytes": counts["stderr"],
              "raw_output_exported": False,
              "error_classes": [label for label, needle in (
                  ("unsupported_archive_format", b"unrecognized archive format"),
                  ("unsupported_feature", b"unsupported"),
                  ("passphrase_required", b"passphrase"),
                  ("encrypted_archive", b"encrypted"),
                  ("permission_denied", b"permission denied"),
              ) if needle in raw_error]}
    return report, bytes(buffers["stdout"])


def member_path_metadata(raw_name, index):
    # Only fixed public KLADR filenames are emitted. Unexpected names are kept
    # anonymous; no individual-name hashes or arbitrary text are exported.
    normalized = raw_name.replace("\\", "/")
    if normalized.startswith("./"):
        normalized = normalized[2:]
    parts = normalized.rstrip("/").split("/")
    safe = bool(parts) and not normalized.startswith("/") and ":" not in normalized \
        and not any(part in ("", ".", "..") for part in parts) \
        and not any(ord(c) < 32 or ord(c) == 127 for c in normalized)
    fixed_name = safe and all(part in PUBLIC_KLADR_MEMBERS for part in parts)
    suffix = PurePosixPath(normalized.rstrip("/")).suffix.lower()
    out = {"member_index": index, "relative_path_safety_passed": safe,
           "fixed_public_kladr_name": fixed_name,
           "suffix_class": suffix if suffix in {".dbf", ".dbt", ".txt", ".xml", ".csv"} else "other",
           "arbitrary_member_name_omitted": not fixed_name}
    if fixed_name:
        out["member_path"] = normalized
    return out


def parse_listing(raw, verbose=False):
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        return {"decode_succeeded": False, "entries": [], "listing_complete": False}
    lines = text.splitlines()
    if len(lines) > MAX_MEMBERS:
        return {"decode_succeeded": True, "entries": [], "listing_complete": False,
                "member_budget_exceeded": True, "observed_lines": len(lines)}
    rows, parse_failures = [], 0
    for index, line in enumerate(lines, 1):
        if not line:
            continue
        if verbose:
            match = TAR_LONG.fullmatch(line)
            if not match:
                parse_failures += 1
                rows.append({"member_index": index, "verbose_line_parsed": False})
                continue
            item = member_path_metadata(match["path"], index)
            item.update({"size_bytes": int(match["size"]), "entry_type": match["mode"][0],
                         "regular_file": match["mode"][0] == "-", "verbose_line_parsed": True})
        else:
            item = member_path_metadata(line, index)
        rows.append(item)
    return {"decode_succeeded": True, "entries": rows, "member_count": len(rows),
            "parse_failures": parse_failures, "listing_complete": parse_failures == 0}


def main():
    require(os.name == "nt", "windows_runtime_required")
    require(os.environ.get("CLOUD_AGENT_STREAM_ID") == "main"
            and os.environ.get("CLOUD_AGENT_REPOSITORY") == "Garik1974/chatgpt-cloud-agent"
            and os.environ.get("CLOUD_AGENT_BRANCH") == "main", "queue_identity_mismatch")
    job_id = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,96}", job_id), "job_id_invalid")
    inputs = Path(os.environ["CLOUD_AGENT_INPUT_DIR"])
    output_parent = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
    for directory in (inputs, output_parent):
        require(directory.is_absolute() and directory.is_dir() and not overlap_source(directory),
                "job_directory_invalid")
        no_reparse(directory)
    input_path = inputs / "archive2_records.json"
    no_reparse(input_path)
    require(input_path.stat().st_size < 16384, "record_input_too_large")
    rows = json.loads(input_path.read_text(encoding="utf-8"))
    require(isinstance(rows, list) and len(rows) == 2
            and {row.get("repository_path") for row in rows} == set(EXACT_SOURCES),
            "archive_record_scope_mismatch")
    rows.sort(key=lambda row: row["repository_path"])
    output = output_parent / "archive7z_probe"
    output.mkdir(exist_ok=False)
    no_reparse(output)
    report = {"schema": "online-store-archive7z-readonly-probe/v1", "job_id": job_id,
              "stream_id": "main", "status": "started", "source_files_modified": False,
              "source_payload_exported": False, "member_payload_stream_requested": False,
              "member_payload_exported_or_extracted": False,
              "network_operations": 0, "installed_packages": False, "target_written": False,
              "transfer_allowed": False, "original_holds_retained": True,
              "source_before": [], "source_after": [], "capabilities": {}, "native_calls": []}
    identities = {}
    try:
        for row in rows:
            facts, source_identity = verify_source(row)
            identities[row["repository_path"]] = source_identity
            report["source_before"].append(facts)
        capabilities = report["capabilities"]
        capabilities["python_modules"] = {}
        for name in ("py7zr", "libarchive"):
            try:
                capabilities["python_modules"][name] = importlib.util.find_spec(name) is not None
            except Exception:
                capabilities["python_modules"][name] = "probe_failed"
        capabilities["executables"] = {}
        executable_rows = {}
        for name in ("tar", "7z", "7za"):
            candidate = shutil.which(name)
            if candidate is None:
                capabilities["executables"][name] = {"found": False}
                continue
            path = Path(candidate)
            item = {"found": True, "source_tree_executable_rejected": overlap_source(path)}
            if not item["source_tree_executable_rejected"]:
                facts, unused, executable_identity = hash_regular(path, MAX_EXECUTABLE_BYTES)
                item.update({"path": str(path), "size_bytes": facts["size_bytes"],
                             "sha256": facts["sha256"], "mtime_ns": facts["mtime_ns"]})
                executable_rows[name] = (path, executable_identity)
            capabilities["executables"][name] = item
        if "tar" in executable_rows:
            executable, executable_identity = executable_rows["tar"]
            expected_system_tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
            require(path_key(executable) == path_key(expected_system_tar), "tar_location_requires_review")
            version, raw = run_bounded(executable, ["--version"], output, 15, 16384)
            version["operation"] = "tar_version"
            version["recognized_components"] = [
                {"name": name.decode("ascii").lower(), "version": version.decode("ascii")}
                for name, version in re.findall(rb"(?i)\b(bsdtar|libarchive|zlib|lzma|zstd)[ /]+([0-9][0-9A-Za-z.+_-]{0,40})", raw)]
            report["native_calls"].append(version)
            require(version["exit_code"] == 0 and not version["output_budget_exceeded"]
                    and not version["timed_out"], "tar_version_probe_failed")
            archive = rows[0]["source_path"]
            for operation, options, verbose in (("tar_member_names", ["-tf", archive], False),
                                                ("tar_member_metadata", ["-tvf", archive], True)):
                call, raw = run_bounded(executable, options, output, 60, MAX_LIST_BYTES)
                call["operation"] = operation
                report["native_calls"].append(call)
                if call["exit_code"] == 0 and not any(call[k] for k in ("timed_out", "output_budget_exceeded", "pipe_read_failed")):
                    call["listing"] = parse_listing(raw, verbose)
                else:
                    call["listing"] = {"listing_complete": False}
                require(identity(executable.lstat()) == executable_identity, "native_executable_changed")
                no_reparse(executable)
            report["listed_representative"] = rows[0]["repository_path"]
            report["alias_listing_reused_only_after_hash_identity"] = True
        for row in rows:
            facts, source_identity = verify_source(row)
            require(source_identity == identities[row["repository_path"]], "source_identity_changed_after_listing")
            report["source_after"].append(facts)
        report["all_source_hashes_reverified"] = True
        names = next((call for call in report["native_calls"] if call["operation"] == "tar_member_names"), {})
        report["status"] = "completed_listing_only" if names.get("listing", {}).get("listing_complete") else "completed_capability_only"
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]{1,100}", str(exc)) else "probe_failed"
        report.update({"status": "failed_metadata_only", "error_type": type(exc).__name__, "error_code": code})
    raw = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    require(len(raw) <= MAX_REPORT_BYTES, "report_budget_exceeded")
    with (output / "archive7z_probe.json").open("xb") as handle:
        handle.write(raw)
    print(json.dumps({"status": report["status"], "source_aliases": len(rows),
                      "native_calls": len(report["native_calls"]), "transfer_allowed": False}))
    if report["status"] == "failed_metadata_only":
        raise RuntimeError("archive7z_probe_failed_see_metadata")


if __name__ == "__main__":
    main()
