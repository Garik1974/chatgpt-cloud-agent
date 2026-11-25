"""Temporary Windows audit of the published Local-site tooling.

All generated files go to output_dir. No source edits, remote calls or Git writes.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True

START_PAGE = "ЛК ВикСейл — для Виктора (GPT)/00_АДМИНКА — все разделы (демо).html"
EXPECTED_TESTS = 12


def _stop_owned(process):
    if process is None:
        return
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def _capture(command, *, cwd, env, timeout):
    process = None
    timed_out = False
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            command, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _stop_owned(process)
            stdout, stderr = process.communicate(timeout=5)
        return {
            "returncode": process.returncode,
            "timed_out": timed_out,
            "stdout": stdout,
            "stderr": stderr,
            "duration_seconds": round(time.monotonic() - started, 3),
        }
    finally:
        _stop_owned(process)


def _bytecode_paths(repo):
    found = set()
    for directory, dirs, files in os.walk(repo, followlinks=False):
        base = Path(directory)
        keep = []
        for name in dirs:
            if name == ".git":
                continue
            path = base / name
            info = path.lstat()
            if path.is_symlink() or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
                continue
            if name == "__pycache__":
                found.add(path.relative_to(repo).as_posix() + "/")
            keep.append(name)
        dirs[:] = keep
        for name in files:
            if name.endswith(".pyc"):
                found.add((base / name).relative_to(repo).as_posix())
    return found


def _git_state(repo, env):
    git = shutil.which("git")
    if not git:
        raise RuntimeError("git is unavailable; clean working tree cannot be verified")
    prefix = [git, "-c", "core.fsmonitor=false", "-c", "core.autocrlf=false", "-c", "core.longpaths=true"]
    state = _capture(prefix + ["status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=repo, env=env, timeout=40)
    head = _capture(prefix + ["rev-parse", "HEAD"], cwd=repo, env=env, timeout=20)
    if state["timed_out"] or head["timed_out"] or state["returncode"] or head["returncode"]:
        raise RuntimeError("Read-only git status/rev-parse did not complete successfully")
    return {
        "head": head["stdout"].decode("ascii").strip(),
        "clean": state["stdout"] == b"",
        "status_porcelain": state["stdout"].decode("utf-8", "replace").split("\x00")[:-1],
    }


def _http_get(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.getheader("Location"), response.getheader("Content-Type"), response.read()
    finally:
        connection.close()


def run_checks(repo_root, output_dir, source_root):
    repo = Path(repo_root).resolve(strict=True)
    source = Path(source_root).resolve()
    out = Path(output_dir).resolve()
    if out == repo or out.is_relative_to(repo):
        raise ValueError("Audit output_dir must be outside the cloned repository")
    original_project = source / START_PAGE.split("/", 1)[0]
    if out == original_project or out.is_relative_to(original_project):
        raise ValueError("Audit output_dir must be outside the original Windows project")
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "VIKSALE_PYTHON": sys.executable,
    })
    report = {
        "schema": "localsite-tooling-validation/v1",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "repository_root": str(repo),
        "source_root": str(source),
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
        "source_files_modified": False,
        "hosting_or_database_requests": False,
        "stages": [],
        "success": False,
    }
    report_path = out / "tooling_validation.json"
    baseline = {}

    def save():
        report_path.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    def stage(name, function):
        started = time.monotonic()
        record = {"name": name, "status": "failed"}
        try:
            result = function()
            record.update(result)
            record.setdefault("status", "passed")
        except Exception as exc:
            record.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)})
        record["duration_seconds"] = round(time.monotonic() - started, 3)
        report["stages"].append(record)
        save()

    def before_checks():
        baseline["git"] = _git_state(repo, env)
        baseline["bytecode"] = _bytecode_paths(repo)
        return {
            "status": "passed" if baseline["git"]["clean"] else "failed",
            "git": baseline["git"],
            "preexisting_bytecode_paths": len(baseline["bytecode"]),
        }

    def unit_tests():
        result = _capture(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test_local_tools.py", "-v"],
            cwd=repo, env=env, timeout=180,
        )
        log = result["stdout"] + (b"\n" if result["stdout"] and result["stderr"] else b"") + result["stderr"]
        (out / "tooling_unittest.log").write_bytes(log)
        text = log.decode("utf-8", "strict")
        ran_match = re.search(r"Ran (\d+) tests? in", text)
        skip_match = re.search(r"skipped=(\d+)", text)
        ran = int(ran_match.group(1)) if ran_match else None
        skipped = int(skip_match.group(1)) if skip_match else 0
        passed = result["returncode"] == 0 and not result["timed_out"] and ran == EXPECTED_TESTS
        return {
            "status": "passed_with_warnings" if passed and skipped else "passed" if passed else "failed",
            "returncode": result["returncode"], "timed_out": result["timed_out"],
            "expected_tests": EXPECTED_TESTS, "tests_ran": ran, "tests_skipped": skipped,
            "log": "tooling_unittest.log",
        }

    def windows_launcher():
        if os.name != "nt":
            raise RuntimeError("The real START_DEMO.cmd check requires Windows")
        launcher = repo / "START_DEMO.cmd"
        if not launcher.is_file():
            raise FileNotFoundError("START_DEMO.cmd is missing from the clone")
        command_env = dict(env, VIKSALE_DEMO_LAUNCHER=str(launcher))
        comspec = os.environ.get("COMSPEC") or shutil.which("cmd.exe")
        if not comspec:
            raise RuntimeError("cmd.exe is unavailable")
        # Windows cmd strips the outer pair; the expanded launcher path keeps its pair.
        command = subprocess.list2cmdline([comspec]) + ' /d /v:off /s /c ""%VIKSALE_DEMO_LAUNCHER%" --help"'
        result = _capture(command, cwd=repo, env=command_env, timeout=30)
        (out / "tooling_launcher_stdout.log").write_bytes(result["stdout"])
        (out / "tooling_launcher_stderr.log").write_bytes(result["stderr"])
        text = result["stdout"].decode("utf-8", "strict")
        passed = result["returncode"] == 0 and not result["timed_out"] and "--no-browser" in text and "--port" in text
        return {
            "status": "passed" if passed else "failed",
            "returncode": result["returncode"], "timed_out": result["timed_out"],
            "entrypoint": "cmd /d /v:off /s /c START_DEMO.cmd --help",
            "explicit_existing_python": True, "browser_opened": False,
            "stdout": "tooling_launcher_stdout.log", "stderr": "tooling_launcher_stderr.log",
        }

    def local_server():
        expected = (repo / START_PAGE).read_bytes()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        process = None
        observations = {}
        try:
            with (out / "tooling_server_stdout.log").open("wb") as stdout, (out / "tooling_server_stderr.log").open("wb") as stderr:
                try:
                    process = subprocess.Popen(
                        [sys.executable, "-B", str(repo / "tools/serve_demo.py"), "--root", str(repo), "--port", str(port), "--no-browser"],
                        cwd=str(repo), env=env, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                    )
                    deadline = time.monotonic() + 20
                    first = None
                    while time.monotonic() < deadline:
                        if process.poll() is not None:
                            raise RuntimeError("The owned local server exited before readiness; see server logs")
                        try:
                            first = _http_get(port, "/")
                            break
                        except (OSError, http.client.HTTPException):
                            time.sleep(0.15)
                    if first is None:
                        raise TimeoutError("The owned local server did not become ready")
                    status, location, _, _ = first
                    if status != 302 or not location:
                        raise RuntimeError("Root did not return the expected redirect")
                    target = urlsplit(location)
                    if target.scheme or target.netloc or unquote(target.path) != "/" + START_PAGE:
                        raise RuntimeError("Root redirect was not the expected local demo entry")
                    page_status, _, content_type, actual = _http_get(port, location)
                    expected_sha = hashlib.sha256(expected).hexdigest()
                    actual_sha = hashlib.sha256(actual).hexdigest()
                    passed = page_status == 200 and actual == expected and (content_type or "").startswith("text/html")
                    observations = {
                        "status": "passed" if passed else "failed", "origin": f"http://127.0.0.1:{port}",
                        "redirect_status": status, "redirect_path": unquote(target.path),
                        "html_status": page_status, "expected_size": len(expected), "actual_size": len(actual),
                        "expected_sha256": expected_sha, "actual_sha256": actual_sha,
                        "bytes_match": actual == expected,
                        "stdout": "tooling_server_stdout.log", "stderr": "tooling_server_stderr.log",
                    }
                finally:
                    _stop_owned(process)
        except Exception as exc:
            observations.update({
                "status": "failed", "error_type": type(exc).__name__, "error": str(exc),
                "stdout": "tooling_server_stdout.log", "stderr": "tooling_server_stderr.log",
            })
        finally:
            _stop_owned(process)
            observations["owned_server_stopped"] = process is None or process.poll() is not None
        return observations

    def snapshot_comparison():
        result = _capture(
            [sys.executable, "-B", str(repo / "tools/compare_snapshot.py"), "--source-root", str(source), "--repository-root", str(repo)],
            cwd=repo, env=env, timeout=600,
        )
        # Preserve the exact stdout bytes, then validate UTF-8 and JSON separately.
        (out / "tooling_comparison.json").write_bytes(result["stdout"])
        (out / "tooling_comparison_stderr.log").write_bytes(result["stderr"])
        try:
            decoded = result["stdout"].decode("utf-8", "strict")
            data = json.loads(decoded)
        except (UnicodeError, json.JSONDecodeError) as exc:
            return {
                "status": "failed", "returncode": result["returncode"], "timed_out": result["timed_out"],
                "json_utf8_valid": False, "error_type": type(exc).__name__,
                "report": "tooling_comparison.json", "stderr": "tooling_comparison_stderr.log",
            }
        complete = data.get("comparison_complete_within_allowed_scope") is True
        passed = result["returncode"] == 0 and not result["timed_out"] and complete and data.get("read_only") is True and data.get("actions_performed") == []
        return {
            "status": "passed" if passed else "failed",
            "returncode": result["returncode"], "timed_out": result["timed_out"],
            "json_utf8_valid": True, "read_only": data.get("read_only"),
            "baseline_files": data.get("baseline_files"), "candidate_files": data.get("candidate_files"),
            "status_counts": data.get("status_counts"),
            "comparison_complete_within_allowed_scope": complete,
            "excluded_paths": len(data.get("excluded_paths", [])), "scan_issues": len(data.get("scan_issues", [])),
            "report": "tooling_comparison.json", "stderr": "tooling_comparison_stderr.log",
        }

    def after_checks():
        final_git = _git_state(repo, env)
        final_bytecode = _bytecode_paths(repo)
        if "git" not in baseline or "bytecode" not in baseline:
            return {"status": "failed", "git": final_git, "reason": "Initial clean state was not established"}
        new_bytecode = sorted(final_bytecode - baseline["bytecode"])
        same_head = final_git["head"] == baseline["git"]["head"]
        passed = baseline["git"]["clean"] and final_git["clean"] and same_head and not new_bytecode
        return {
            "status": "passed" if passed else "failed", "git": final_git,
            "same_head": same_head, "new_bytecode_paths": new_bytecode,
            "repository_unchanged": passed,
        }

    stage("initial_repository_state", before_checks)
    stage("unit_tests", unit_tests)
    stage("windows_launcher_help", windows_launcher)
    stage("loopback_server_real_entry", local_server)
    stage("readonly_three_way_comparison", snapshot_comparison)
    stage("final_repository_state", after_checks)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    report["success"] = all(s["status"] in {"passed", "passed_with_warnings"} for s in report["stages"])
    report["warnings"] = [s["name"] for s in report["stages"] if s["status"] == "passed_with_warnings"]
    save()
    return report
