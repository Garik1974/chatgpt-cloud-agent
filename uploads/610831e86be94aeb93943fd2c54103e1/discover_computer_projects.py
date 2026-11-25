"""Metadata-only discovery wrapper for the current Windows user and fixed drives.

Requires local_site_links.py beside this script. No registry/network access, file
content reads, writes outside CLOUD_AGENT_OUTPUT_DIR, or other-user profile reads.
"""

import ctypes
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys


USER_CONTAINER_NAMES = {"users", "documents and settings", "пользователи", "user profiles", "profiles"}
DRIVE_SYSTEM_NAMES = {
    "windows", "windows.old", "program files", "program files (x86)", "programdata",
    "$recycle.bin", "system volume information", "recovery", "boot", "efi", "msocache",
    "config.msi", "intel", "amd", "nvidia", "drivers", "driverstore", "perflogs",
    "$windows.~bt", "$windows.~ws", "$winreagent", "$getcurrent", "$sysreset",
    "onedrivetemp", "wudownloadcache", "windowsapps", "wp system", "wpsystem",
    "python", "python27", "python310", "python311", "python312", "python313", "python314",
    "nodejs", "mingw", "mingw64", "msys64", "cygwin", "cygwin64", "temp", "tmp",
}
PROFILE_SKIP_NAMES = {
    "appdata", "application data", "local settings", "cookies", "nethood", "printhood",
    "recent", "sendto", "templates", "start menu", "главное меню", "недавние",
    "saved games", "searches", "contacts", "favorites", "links",
}
AGENT_DIRECTORY_PATTERN = re.compile(r"^(?:chatgpt[ _-]*)?cloud[ _-]*agent(?:[ _-].*)?$", re.I)
RUNTIME_CONTAINER_NAMES = {"jobs", "job_runs", "job-runs", "runs", "outputs", "output", "inputs", "input", "runtime", "sandbox_runs", "sandbox-runs", "cache", "caches"}


def load_scanner():
    path = Path(__file__).absolute().with_name("local_site_links.py")
    spec = importlib.util.spec_from_file_location("local_site_links_discovery_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixed_drives():
    """GetLogicalDrives/GetDriveTypeW inspect volume metadata; no network I/O."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    logical = kernel32.GetLogicalDrives
    logical.argtypes = []
    logical.restype = ctypes.c_uint32
    drive_type = kernel32.GetDriveTypeW
    drive_type.argtypes = [ctypes.c_wchar_p]
    drive_type.restype = ctypes.c_uint32
    mask = logical()
    if not mask:
        raise OSError(ctypes.get_last_error(), "logical_drive_metadata_unavailable")
    names = {0: "unknown", 1: "no_root_directory", 2: "removable", 3: "fixed", 4: "remote", 5: "optical", 6: "ramdisk"}
    rows = []
    for number in range(26):
        if mask & (1 << number):
            root = chr(ord("A") + number) + ":\\"
            dtype = int(drive_type(root))
            rows.append({"path": root, "drive_type": names.get(dtype, "unknown"), "selected": dtype == 3})
    return rows


def runtime_exclusions(scanner, profile, observed_paths):
    """Use observed ancestor names, never a broad common ancestor such as Desktop."""
    selected = []
    evidence = []
    for observed in observed_paths:
        chain = [observed] + list(observed.parents)
        safe_chain = [p for p in chain if p != profile and p != Path(p.anchor) and not scanner.within(profile, p)]
        named_application = [p for p in safe_chain if AGENT_DIRECTORY_PATTERN.fullmatch(p.name)]
        named_runtime = [p for p in safe_chain if p.name.casefold() in RUNTIME_CONTAINER_NAMES]
        if named_application:
            chosen = min(named_application, key=lambda p: len(p.parts))
            basis = "observed_cloud_agent_application_ancestor"
        elif named_runtime:
            chosen = min(named_runtime, key=lambda p: len(p.parts))
            basis = "observed_runtime_container_ancestor"
        else:
            chosen = observed
            basis = "exact_observed_runtime_path_only"
        selected.append(chosen)
        evidence.append({"observed_runtime_path": str(observed), "excluded_path": str(chosen), "basis": basis})
    # Drop nested duplicates, keeping the smallest set of excluded observed branches.
    unique = []
    for candidate in sorted(set(selected), key=lambda p: len(p.parts)):
        if not any(candidate == prior or scanner.within(candidate, prior) for prior in unique):
            unique.append(candidate)
    return unique, evidence


def select_roots(scanner, profile, drive_rows, runtime_paths):
    """List only top-level metadata; partition any ancestor of runtime paths."""
    selection = {"schema": "viksale-local-root-selection/v1", "current_user_profile": str(profile),
                 "fixed_drive_metadata": drive_rows, "selected_roots": [], "skipped": [], "errors": [],
                 "selection_complete_within_declared_rules": True,
                 "rules": ["current_user_profile_children", "nonsystem_fixed_drive_top_level_children",
                           "other_user_profile_containers_excluded", "runtime_input_output_subtrees_excluded",
                           "symlinks_and_reparse_points_excluded", "metadata_only_no_content_reads"]}
    roots = []
    seen = set()
    eligible_extensions = scanner.HTML_EXTENSIONS | scanner.SERVER_EXTENSIONS | scanner.LINK_EXTENSIONS

    def skipped(path, reason):
        selection["skipped"].append({"path": str(path), "reason": reason})

    def error(path, operation, exc):
        selection["errors"].append({"path": str(path), "operation": operation, "error_type": type(exc).__name__, "errno": getattr(exc, "errno", None)})
        selection["selection_complete_within_declared_rules"] = False

    def add_candidate(path, origin, partition_depth=0):
        normalized = os.path.normcase(str(path))
        if normalized in seen:
            return
        seen.add(normalized)
        name = path.name.casefold().rstrip(". ")
        reason = scanner.protected_reason(path, discovery=True)
        if reason:
            skipped(path, reason)
            return
        if name in USER_CONTAINER_NAMES:
            skipped(path, "other_user_profile_container")
            return
        if origin == "fixed_drive_top_level" and name in DRIVE_SYSTEM_NAMES:
            skipped(path, "system_or_application_directory")
            return
        if origin == "current_user_profile" and name in PROFILE_SKIP_NAMES:
            skipped(path, "profile_service_or_browser_data_directory")
            return
        if any(path == runtime or scanner.within(path, runtime) for runtime in runtime_paths):
            skipped(path, "cloud_agent_runtime_subtree")
            return
        # Never scan the whole Users container through a fixed-drive root.
        if origin == "fixed_drive_top_level" and (path == profile or scanner.within(profile, path)):
            skipped(path, "current_profile_handled_separately")
            return
        try:
            scanner.no_reparse_components(path)
            info = path.lstat()
            if scanner.is_reparse(info):
                skipped(path, "symbolic_link_or_reparse_point")
                return
            if stat.S_ISDIR(info.st_mode):
                if any(scanner.within(runtime, path) for runtime in runtime_paths):
                    if partition_depth >= 24:
                        skipped(path, "runtime_ancestor_partition_depth_limit")
                        selection["selection_complete_within_declared_rules"] = False
                        return
                    skipped(path, "runtime_ancestor_partitioned_into_safe_children")
                    for child in sorted(path.iterdir(), key=lambda p: p.name.casefold()):
                        add_candidate(child, "runtime_ancestor_partition", partition_depth + 1)
                    return
                kind = "directory"
            elif stat.S_ISREG(info.st_mode) and path.suffix.lower() in eligible_extensions:
                kind = "file"
            else:
                return
            root = {"id": "discovery_%04d" % (len(roots) + 1), "path": str(path), "kind": kind, "selection_origin": origin}
            roots.append(root)
            selection["selected_roots"].append(dict(root))
        except Exception as exc:
            error(path, "select_candidate_metadata", exc)

    def list_children(parent, origin):
        try:
            scanner.no_reparse_components(parent)
            for child in sorted(parent.iterdir(), key=lambda p: p.name.casefold()):
                add_candidate(child, origin)
        except Exception as exc:
            error(parent, "list_top_level_metadata", exc)

    list_children(profile, "current_user_profile")
    for drive in drive_rows:
        if drive["selected"]:
            list_children(Path(drive["path"]), "fixed_drive_top_level")
    selection["selected_root_count"] = len(roots)
    selection["skipped_count"] = len(selection["skipped"])
    return roots, selection


def main():
    if os.name != "nt":
        raise RuntimeError("Windows_metadata_capability_required")
    scanner = load_scanner()
    profile_value = os.environ.get("USERPROFILE")
    input_value = os.environ.get("CLOUD_AGENT_INPUT_DIR")
    output_value = os.environ.get("CLOUD_AGENT_OUTPUT_DIR")
    if not profile_value or not input_value or not output_value:
        raise ValueError("required_cloud_agent_environment_missing")
    profile = scanner.lexical_path(profile_value)
    input_dir = scanner.lexical_path(input_value)
    output_dir = scanner.lexical_path(output_value)
    scanner.no_reparse_components(profile)
    # Exclude the observed application/runtime container, including prior sibling jobs.
    # Never infer Desktop/Documents/profile as an exclusion from a common ancestor.
    runtime_paths, runtime_evidence = runtime_exclusions(scanner, profile, [input_dir, output_dir])
    roots, selection = select_roots(scanner, profile, fixed_drives(), runtime_paths)
    selection["runtime_exclusion_evidence"] = runtime_evidence
    selection["excluded_runtime_branches"] = [str(p) for p in runtime_paths]
    if not roots:
        raise RuntimeError("no_safe_discovery_roots_selected")
    plan = {"schema": scanner.PLAN_SCHEMA, "stream_id": scanner.STREAM_ID, "mode": "discover", "roots": roots,
            "excluded_directory_names": sorted(USER_CONTAINER_NAMES | DRIVE_SYSTEM_NAMES),
            "limits": {"max_entries": 1500000, "max_depth": 50, "max_discovery_examples_per_directory": 2000}}
    inventory = scanner.Inventory(plan)
    report = inventory.run()
    report["scope"]["root_selection"] = selection
    report["scope"]["whole_computer_claim"] = False
    report["errors"].extend(selection["errors"])
    if not selection["selection_complete_within_declared_rules"]:
        report["enumeration_complete_within_declared_scope_and_exclusions"] = False
    report["known_limitations"].extend([
        "Only the current user profile and nonsystem top-level roots on fixed drives were selected.",
        "Other user profiles, removable/network/optical drives, registry, browser favorites/history and runtime input/output are excluded.",
        "Standalone HTML, URL, LNK and server-source files are metadata candidates; contents are not read during discovery.",
    ])
    summary = scanner.write_reports(report, output_dir)
    print(json.dumps(summary, ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "failed", "error_type": type(exc).__name__, "errno": getattr(exc, "errno", None)}))
        sys.exit(1)
