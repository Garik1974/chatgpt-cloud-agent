"""Run the approved HTML inventory and optionally read existing .lnk properties.

The PowerShell helper is launched once with NoProfile/NonInteractive. It opens
existing shortcut objects and reads properties only. It never calls shortcut
Save, Run, Exec, Resolve or any target program. Raw Arguments are never returned.
The plan must set resolve_lnk_in_confirmed_roots=true to enable this capability.
"""

import argparse
import base64
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


POWERSHELL_PROPERTY_READER = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-StrictMode -Version 2.0
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Get-SafeLocalUri([string]$candidate) {
    try {
        $uri = New-Object System.Uri($candidate, [System.UriKind]::Absolute)
        $local = ($uri.Scheme -eq 'file') -or (($uri.Scheme -in @('http','https')) -and $uri.IsLoopback)
        if (-not $local) { return $null }
        $builder = New-Object System.UriBuilder($uri)
        $queryRemoved = -not [string]::IsNullOrEmpty($uri.Query)
        $userinfoRemoved = -not [string]::IsNullOrEmpty($uri.UserInfo)
        $fragmentRemoved = -not [string]::IsNullOrEmpty($uri.Fragment)
        $builder.Query = ''
        $builder.UserName = ''
        $builder.Password = ''
        $builder.Fragment = ''
        return [ordered]@{url=$builder.Uri.AbsoluteUri; query_removed=$queryRemoved; userinfo_removed=$userinfoRemoved; fragment_removed=$fragmentRemoved}
    } catch { return $null }
}
function Get-SafeArgumentUris([string]$arguments) {
    $candidates = New-Object System.Collections.Generic.List[string]
    foreach ($match in [regex]::Matches($arguments, '(?i)["''](?<uri>(?:file|https?)://[^"'']+)["'']')) {
        $candidates.Add($match.Groups['uri'].Value)
    }
    foreach ($match in [regex]::Matches($arguments, '(?i)(?:file|https?)://[^\s"''<>]+')) {
        $candidates.Add($match.Value)
    }
    $seen = @{}
    $safe = New-Object System.Collections.Generic.List[object]
    foreach ($candidate in $candidates) {
        $uri = Get-SafeLocalUri $candidate
        if (($null -ne $uri) -and (-not $seen.ContainsKey($uri.url))) {
            $seen[$uri.url] = $true
            $safe.Add($uri)
        }
    }
    return ,$safe.ToArray()
}
try {
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $shellObject = New-Object -ComObject WScript.Shell
    $rows = New-Object System.Collections.Generic.List[object]
    foreach ($item in $request.shortcuts) {
        $shortcutObject = $null
        try {
            $path = [string]$item.path
            if ([IO.Path]::GetExtension($path) -ine '.lnk') { throw [ArgumentException]::new('extension') }
            $metadata = Get-Item -LiteralPath $path -Force
            if ($metadata.PSIsContainer -or (($metadata.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { throw [ArgumentException]::new('type') }
            # Existing .lnk only. Property getters do not save or execute the target.
            $shortcutObject = $shellObject.CreateShortcut($path)
            $target = [string]$shortcutObject.TargetPath
            $working = [string]$shortcutObject.WorkingDirectory
            $safeUris = Get-SafeArgumentUris ([string]$shortcutObject.Arguments)
            $rows.Add([ordered]@{id=[int]$item.id;status='properties_read';target_path=$target;working_directory=$working;argument_local_uris=@($safeUris)})
        } catch {
            $rows.Add([ordered]@{id=[int]$item.id;status='property_read_failed';error_type=$_.Exception.GetType().Name;hresult=$_.Exception.HResult})
        } finally {
            if ($null -ne $shortcutObject) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shortcutObject) }
        }
    }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shellObject)
    $response = [ordered]@{status='completed';capability='WScript.Shell.CreateShortcut existing-file property getters';rows=@($rows.ToArray())}
    [Console]::Write(($response | ConvertTo-Json -Depth 8 -Compress))
} catch {
    [Console]::Write(([ordered]@{status='capability_unavailable';error_type=$_.Exception.GetType().Name;hresult=$_.Exception.HResult} | ConvertTo-Json -Compress))
    exit 2
}
'''


def load_scanner():
    path = Path(__file__).absolute().with_name("local_site_links.py")
    spec = importlib.util.spec_from_file_location("local_site_links_scan_runtime", path)
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    return scanner


def safe_path_property(scanner, inventory, value):
    if not value:
        return {"status": "empty_property"}
    try:
        path = scanner.lexical_path(value)
    except (ValueError, OSError):
        return {"status": "nonabsolute_or_unrecognized_property_not_reported"}
    if scanner.protected_reason(path):
        return {"status": "protected_target_path_not_reported", "target_basename": path.name}
    return {"path": str(path), "file_url": scanner.file_uri(path), "status": inventory.target_status(path)}


def resolve_existing_lnk(scanner, inventory):
    report = inventory.report
    requested = bool(inventory.plan.get("resolve_lnk_in_confirmed_roots"))
    result = {"requested": requested, "invoked_once": False, "shortcut_execution": False,
              "shortcut_save": False, "raw_arguments_reported": False, "target_files_read": False,
              "supported_properties": ["TargetPath", "WorkingDirectory", "local URIs extracted from Arguments"],
              "documentation": "https://learn.microsoft.com/en-us/powershell/scripting/samples/creating-.net-and-com-objects--new-object-"}
    report["scope"]["lnk_property_read"] = result
    if not requested:
        result["status"] = "not_requested"
        return
    if os.name != "nt":
        result["status"] = "windows_capability_unavailable"
        return
    system_root = os.environ.get("SystemRoot")
    if not system_root:
        result["status"] = "windows_powershell_path_unavailable"
        return
    powershell = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not powershell.is_file():
        result["status"] = "windows_powershell_unavailable"
        return
    allowlist = inventory.plan.get("lnk_allowlist")
    allowed = {os.path.normcase(str(scanner.lexical_path(p))) for p in allowlist} if allowlist is not None else None
    selected = []
    snapshots = {}
    for row in report["shortcuts"]:
        if row.get("kind") != "windows_shortcut":
            continue
        path = Path(row["path"])
        if allowed is not None and os.path.normcase(str(path)) not in allowed:
            continue
        if path.suffix.lower() != ".lnk" or not inventory.allowed_root(path) or scanner.protected_reason(path):
            continue
        try:
            scanner.no_reparse_components(path)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or scanner.is_reparse(info):
                continue
            ident = len(selected)
            snapshots[ident] = (row, scanner.identity(info))
            selected.append({"id": ident, "path": str(path)})
        except (OSError, ValueError) as exc:
            row["lnk_property_status"] = "preflight_failed"
            row["lnk_property_error_type"] = type(exc).__name__
    result["selected_count"] = len(selected)
    if not selected:
        result["status"] = "no_existing_eligible_shortcuts"
        return
    if len(selected) > 5000:
        result["status"] = "explicit_shortcut_limit_exceeded"
        return
    command = base64.b64encode(POWERSHELL_PROPERTY_READER.encode("utf-16-le")).decode("ascii")
    try:
        process = subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                                 input=json.dumps({"shortcuts": selected}, ensure_ascii=False).encode("utf-8"),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result["invoked_once"] = True
        result["exit_code"] = process.returncode
        # Never print or persist subprocess stderr, which could contain exception details.
        if len(process.stdout) > 8 * 1024 * 1024:
            result["status"] = "property_output_limit_exceeded"
            return
        payload = json.loads(process.stdout.decode("utf-8-sig"))
    except Exception as exc:
        result.update({"status": "property_process_failed", "error_type": type(exc).__name__})
        return
    if payload.get("status") != "completed":
        result.update({"status": "capability_unavailable", "error_type": payload.get("error_type")})
        return
    result["status"] = "completed"
    resolved = 0
    for item in payload.get("rows", []):
        ident = item.get("id")
        if ident not in snapshots:
            continue
        row, before = snapshots[ident]
        path = Path(row["path"])
        try:
            scanner.no_reparse_components(path)
            if scanner.identity(path.lstat()) != before:
                row["lnk_property_status"] = "shortcut_changed_during_property_read"
                continue
        except (OSError, ValueError):
            row["lnk_property_status"] = "shortcut_postcheck_failed"
            continue
        if item.get("status") != "properties_read":
            row["lnk_property_status"] = "property_read_failed"
            row["lnk_property_error_type"] = item.get("error_type")
            continue
        row["lnk_property_status"] = "properties_read_without_execution"
        row["status"] = "properties_read_without_execution"
        row["content_read"] = "selected_shortcut_properties_only"
        row["target_property"] = safe_path_property(scanner, inventory, item.get("target_path", ""))
        row["working_directory_property"] = safe_path_property(scanner, inventory, item.get("working_directory", ""))
        row["argument_local_uris"] = []
        for candidate in item.get("argument_local_uris", []):
            before_refs = len(report["references"])
            inventory.reference(path, candidate.get("url", ""), "shortcut:argument_local_uri")
            if len(report["references"]) > before_refs:
                reference = report["references"][-1]
                reference["redactions"] = sorted(set(reference["redactions"]) | {name for name in ("query_removed", "userinfo_removed", "fragment_removed") if candidate.get(name)})
                row["argument_local_uris"].append({"url": reference["url"], "redactions": reference["redactions"], "target_status": reference["target_status"]})
        target = row["target_property"]
        if target.get("file_url"):
            inventory.reference(path, target["file_url"], "shortcut:target_property")
        resolved += 1
    result["resolved_count"] = resolved
    result["unresolved_count"] = len(selected) - resolved
    report["counts"]["lnk_shortcuts_properties_read"] = resolved
    report["counts"]["lnk_shortcuts_not_parsed"] = sum(r.get("kind") == "windows_shortcut" and r.get("status") != "properties_read_without_execution" for r in report["shortcuts"])
    report["scope"]["lnk_parsing"] = "selected_properties_read_without_execution; unresolved_count=" + str(result["unresolved_count"])
    report["known_limitations"] = [x for x in report["known_limitations"] if not x.startswith("Windows .lnk targets are unresolved")]
    report["known_limitations"].append("Selected existing Windows .lnk properties were read without execution; targets and URLs outside confirmed roots were not accessed.")
    report["finished_at_utc"] = scanner.utc_now()


def main():
    scanner = load_scanner()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=str(Path(os.environ.get("CLOUD_AGENT_INPUT_DIR", ".")) / "plan.json"))
    parser.add_argument("--output", default=os.environ.get("CLOUD_AGENT_OUTPUT_DIR"))
    args = parser.parse_args()
    if not args.output:
        raise ValueError("output_required")
    plan_path = scanner.lexical_path(args.plan)
    output = scanner.lexical_path(args.output)
    cloud_output = os.environ.get("CLOUD_AGENT_OUTPUT_DIR")
    if cloud_output and not scanner.within(output, scanner.lexical_path(cloud_output)):
        raise ValueError("output_outside_cloud_agent_directory")
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    if plan.get("mode") != "scan":
        raise ValueError("scan_mode_required")
    inventory = scanner.Inventory(plan)
    for root in inventory.roots:
        path = Path(root["path"])
        if output == path or (root["kind"] == "directory" and scanner.within(output, path)):
            raise ValueError("output_inside_source_root")
    scanner.load_repository_index(inventory, plan_path)
    inventory.run()
    resolve_existing_lnk(scanner, inventory)
    print(json.dumps(scanner.write_reports(inventory.report, output), ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "failed", "error_type": type(exc).__name__, "errno": getattr(exc, "errno", None)}))
        sys.exit(1)
