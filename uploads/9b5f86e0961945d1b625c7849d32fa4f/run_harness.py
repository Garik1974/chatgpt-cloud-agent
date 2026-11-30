"""Run isolated full-source VS64 baseline/candidate with real PHP/ext-sodium.

No SDK import, network, runtime download, application request or deployment.
The caller supplies the pinned PHP executable and an owned temporary root.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def pin(data: bytes) -> dict:
    return {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def regions(data: bytes) -> tuple[bytes, bytes, bytes]:
    start_marker = b"function vs64OpenBytes(string $blob, string $key = ''): string {"
    end_marker = "\n/** Зашифровать файл".encode()
    require(data.count(start_marker) == 1 and data.count(end_marker) == 1, "Cannot uniquely isolate decoder source")
    start = data.index(start_marker)
    end = data.index(end_marker, start)
    return data[:start], data[start:end], data[end:]


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--php", type=Path, required=True)
    parser.add_argument("--php-extension-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    output = args.output.resolve()
    contract_bytes = (here / "runtime_contract.json").read_bytes()
    contract = json.loads(contract_bytes)
    require(contract["schema"] == "viksale-ap008-vs64-runtime-contract/v1", "Unexpected runtime contract")
    sources = {"baseline": args.baseline.read_bytes(), "candidate": args.candidate.read_bytes()}
    for variant, data in sources.items():
        require(pin(data) == contract[variant], f"{variant} source pin mismatch")
    old_prefix, old_decoder, old_suffix = regions(sources["baseline"])
    new_prefix, new_decoder, new_suffix = regions(sources["candidate"])
    require(old_prefix == new_prefix and old_suffix == new_suffix, "Candidate changes bytes outside vs64OpenBytes")
    require(old_decoder != new_decoder, "Candidate has no decoder change")
    php_script = (here / contract["php_script"]).read_bytes()
    core_stub = (here / contract["core_stub"]).read_bytes()
    php = args.php.resolve(strict=True)
    extension_dir = args.php_extension_dir.resolve(strict=True)
    temp_root = args.temp_root.resolve(strict=True)
    require(php.is_file() and extension_dir.is_dir() and temp_root.is_dir(), "Missing supplied PHP runtime or owned temp root")
    extension_name = "php_sodium.dll" if os.name == "nt" else "sodium.so"
    require((extension_dir / extension_name).is_file(), "Supplied real sodium extension is missing")
    input_pins = {
        "baseline_vault.php": pin(sources["baseline"]),
        "candidate_vault.php": pin(sources["candidate"]),
        "run_vs64.php": pin(php_script),
        "core_stub.php": pin(core_stub),
        "runtime_contract.json": pin(contract_bytes),
        "run_harness.py": pin(Path(__file__).read_bytes()),
    }
    report = {
        "schema": "viksale-ap008-vs64-runtime/v1",
        "status": "RUNNING",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_pins": input_pins,
        "source_scope": {
            "outside_vs64OpenBytes_exact": True,
            "encoder_and_all_other_source_bytes_preserved": True,
            "baseline_decoder": pin(old_decoder),
            "candidate_decoder": pin(new_decoder),
        },
        "lint": [],
        "processes": [],
        "fixture_cleanup_verified": False,
        "limitations": [
            "Synthetic plaintext, ciphertext and keys only; full source is included with a rejecting Core substitute.",
            "No live application, real cases/PDFs/keys/settings, database, mail, browser, SDK or server storage operation.",
            "Does not establish live PHP version, production secretstream availability, UI/roles, original PDF delivery, full storage integrity or full AP008 acceptance.",
            "Controlled CONFIG stub calls are intentionally counted separately; no actual key lookup occurs.",
        ],
    }
    fixture_parent: Path | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="ap008-vs64-", dir=temp_root) as temporary:
            fixture_parent = Path(temporary)
            require(output != fixture_parent and fixture_parent not in output.parents, "Output must survive owned fixture cleanup")
            for variant, data in sources.items():
                fixture = fixture_parent / variant
                owner_dir = fixture / "lib" / "owner"
                owner_dir.mkdir(parents=True)
                source_path = owner_dir / "VsOwnerVault.php"
                source_path.write_bytes(data)
                (owner_dir / "VsOwnerCore.php").write_bytes(core_stub)
                script_path = fixture / "run_vs64.php"
                script_path.write_bytes(php_script)
                # Construct a minimal new environment. Application/key environment
                # names and values are neither inspected nor inherited.
                child_env = {"PATH": str(php.parent), "TEMP": str(fixture), "TMP": str(fixture)}
                if os.name == "nt":
                    system_root = os.environ.get("SystemRoot")
                    require(bool(system_root), "Windows SystemRoot is required to launch supplied PHP")
                    child_env["SystemRoot"] = system_root
                common = [str(php), "-n", "-d", "extension_dir=" + str(extension_dir), "-d", "extension=" + extension_name, "-d", "open_basedir=" + str(fixture), "-d", "disable_functions=" + ",".join(contract["required_disabled_functions"])]
                for name, value in contract["php_options"].items():
                    common.extend(["-d", str(name) + "=" + str(value)])
                for relative in ["run_vs64.php", "lib/owner/VsOwnerCore.php", "lib/owner/VsOwnerVault.php"]:
                    result = subprocess.run(common + ["-l", str(fixture / relative)], cwd=fixture, env=child_env, capture_output=True, timeout=contract["php_timeout_seconds"])
                    lint_row = {"variant": variant, "file": relative, "returncode": result.returncode, "stdout": result.stdout.decode("utf-8", "replace").strip(), "stderr": result.stderr.decode("utf-8", "replace").strip()}
                    report["lint"].append(lint_row)
                    require(result.returncode == 0 and result.stderr == b"", f"PHP lint failed: {variant}/{relative}")
                result = subprocess.run(common + [str(script_path), variant, contract[variant]["sha256"], str(contract[variant]["size_bytes"])], cwd=fixture, env=child_env, capture_output=True, timeout=contract["php_timeout_seconds"])
                require(len(result.stdout) <= 2 * 1024 * 1024 and len(result.stderr) <= 65536, "Unexpected PHP output size")
                process_row = {"variant": variant, "returncode": result.returncode, "stdout_bytes": len(result.stdout), "stderr_bytes": len(result.stderr), "stderr": result.stderr.decode("utf-8", "replace"), "environment_inherited": False, "environment_names_supplied": sorted(child_env), "fixture_only_open_basedir": True, "ini_file_ignored": True}
                report["processes"].append(process_row)
                require(result.stderr == b"", f"Unexpected PHP stderr: {variant}")
                observation = json.loads(result.stdout.decode("utf-8"))
                report[variant] = observation
                require(observation.get("schema") == "viksale-ap008-vs64-harness-result/v1", f"Unexpected PHP report: {variant}")
                require(observation.get("source") == contract[variant], f"PHP reported wrong source pin: {variant}")
                require(observation.get("harness") == pin(php_script) and observation.get("core_stub") == pin(core_stub), "PHP fixture pin mismatch")
                require(observation["runtime"]["real_sodium"] is True and observation["runtime"]["php_int_size"] == 8, "Real sodium and 64-bit PHP are required")
                require(observation["counts"]["total"] == contract["expected_case_count"] and len(observation["cases"]) == contract["expected_case_count"], "Unexpected independent case count")
                require(pin(source_path.read_bytes()) == contract[variant], f"Fixture source changed: {variant}")
                require((owner_dir / "VsOwnerCore.php").read_bytes() == core_stub and script_path.read_bytes() == php_script, "Fixture helper changed")
                require(observation["safety"]["forbidden_total"] == 0, f"Forbidden call observed: {variant}")
                require(observation["safety"]["controlled_config_stub_calls"] == 2, f"Controlled config probe count differs: {variant}")
                if variant == "baseline":
                    require(result.returncode == 0 and observation["status"] == "BASELINE_OBSERVED", "Baseline observation incomplete")
                else:
                    require(result.returncode in [0, 1] and observation["status"] in ["PASS", "FAIL"], "Candidate execution failed outside test oracle")
        report["fixture_cleanup_verified"] = fixture_parent is not None and not fixture_parent.exists()
        require(report["fixture_cleanup_verified"], "Owned temporary fixture cleanup not confirmed")
        baseline_cases = {row["id"]: row for row in report["baseline"]["cases"]}
        candidate_cases = {row["id"]: row for row in report["candidate"]["cases"]}
        require(len(baseline_cases) == len(report["baseline"]["cases"]), "Duplicate baseline IDs")
        require(len(candidate_cases) == len(report["candidate"]["cases"]), "Duplicate candidate IDs")
        require(baseline_cases.keys() == candidate_cases.keys(), "Baseline and candidate ran different cases")
        defects = []
        for name in contract["required_baseline_defects"]:
            before, after = baseline_cases[name], candidate_cases[name]
            verified = before["returned"] is True and before["pass"] is False and after["pass"] is True and after["returned"] is False and after["exception_reason"] == "BAD_FILE"
            defects.append({"id": name, "verified": verified, "baseline_returned_bytes": before["returned_bytes"], "baseline_exception": before["exception_class"], "candidate_returned": after["returned"], "candidate_exception": after["exception_class"], "candidate_reason": after["exception_reason"]})
        same_runtime = report["baseline"]["runtime"] == report["candidate"]["runtime"]
        candidate_all = report["candidate"]["status"] == "PASS" and report["candidate"]["counts"]["failed"] == 0 and all(row["pass"] for row in candidate_cases.values())
        report["comparison"] = {"same_case_ids": True, "same_runtime": same_runtime, "candidate_passed_all": candidate_all, "required_baseline_defects_verified": all(row["verified"] for row in defects), "required_baseline_defects": defects}
        require(same_runtime, "Baseline and candidate runtime differs")
        require(all(row["verified"] for row in defects), "Required baseline defects were not reproduced and rejected by candidate")
        require(candidate_all, "Candidate did not pass all independent cases")
        report["status"] = "CANDIDATE_PASS_BASELINE_DIFFERENCES_VERIFIED"
    except Exception as exc:
        report["status"] = "FAILED"
        report["failure"] = {"class": type(exc).__name__, "message": str(exc)}
        report["fixture_cleanup_verified"] = fixture_parent is not None and not fixture_parent.exists()
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(output, report)
    print(json.dumps({"status": report["status"], "output": str(output), "fixture_cleanup_verified": report["fixture_cleanup_verified"], "baseline_counts": report.get("baseline", {}).get("counts"), "candidate_counts": report.get("candidate", {}).get("counts")}, ensure_ascii=False))
    return 0 if report["status"] == "CANDIDATE_PASS_BASELINE_DIFFERENCES_VERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
