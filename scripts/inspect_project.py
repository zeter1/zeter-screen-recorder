"""Bounded read-only queries for the generated source map. No application import."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {
    "dispatch": ("gui_dispatch.py screenshots_hotkeys.py hotkey_lifecycle.py", "contracts/dispatch.md", "verify_dispatch_v68.py verify_architecture_v68.py verify_stress_v68.py verify_hotkeys_v71.py"),
    "history": ("ui_recordings.py history_repository.py history_scan.py recording_files.py background_jobs.py", "AI_TASK_ROUTER.md contracts/history.md", "verify_history_integrity.py verify_ui_responsiveness.py verify_services_v63.py verify_data_safety_v66.py verify_fault_paths_v67.py verify_refresh_v70.py"),
    "recording": ("recording_session.py recording_control.py recording_state.py finalize.py capture_commands.py", "03_RECORDING_PIPELINE.md STATE_AND_DEPENDENCIES.md", "verify_project.py verify_recording_publication.py verify_recording_boundaries.py verify_save_safety.py verify_capture_recovery.py verify_history_integrity.py verify_services_v63.py verify_maintenance_v65.py"),
    "audio": ("audio_loopback.py segment_audio.py audio_devices.py audio_peak.py gui_dispatch.py", "04_AUDIO_PIPELINE.md contracts/audio.md", "verify_audio_recovery.py verify_loopback_conversion.py verify_audit_regressions.py verify_maintenance_v65.py verify_fault_paths_v67.py verify_refresh_v70.py"),
    "processes": ("processes.py process_contracts.py lifecycle.py", "05_THREADING_AND_PROCESSES.md", "verify_recording_publication.py verify_capture_recovery.py verify_interaction_latency.py verify_maintenance_v62.py verify_services_v63.py verify_maintenance_v64.py verify_maintenance_v65.py"),
    "diagnostics": ("smoothness_diagnostics.py diagnostic_rules.py diagnostic_views.py diagnostic_analysis.py frame_analysis.py diagnostic_reports.py problem_logs.py timing.py", "06_DIAGNOSTICS_AND_LOGS.md", "verify_project.py verify_ai_maintenance.py verify_maintenance_v62.py verify_services_v63.py verify_diagnostics_v72.py verify_diagnostic_jobs_v73.py"),
    "settings": ("settings.py settings_model.py ui_settings.py packaging_gui_smoke.py", "STATE_AND_DEPENDENCIES.md contracts/settings.md", "verify_settings_recovery.py verify_ui_responsiveness.py verify_maintenance_v62.py verify_services_v63.py verify_maintenance_v64.py"),
    "ui": ("ui.py ui_settings.py ui_recordings.py capture_region_ui.py capture_palette.py selector_events.py selector_state.py region_geometry.py screenshots_hotkeys.py hotkey_rules.py annotation_overlay.py", "02_CODE_MAP.md", "verify_toolbar_tools.py verify_interaction_latency.py verify_ui_responsiveness.py verify_maintenance_v62.py verify_services_v63.py verify_maintenance_v64.py verify_maintenance_v65.py"),
    "export": ("file_tools.py media_export.py background_jobs.py recording_control.py", "07_DEVELOPMENT_AND_TESTING.md contracts/export.md", "verify_trim_integration.py verify_history_integrity.py verify_save_safety.py verify_services_v63.py verify_data_safety_v66.py verify_fault_paths_v67.py verify_jobs_v69.py"),
}


def route(name):
    if name not in ROUTES:
        raise ValueError(f"Unknown subsystem {name!r}; choose: {', '.join(ROUTES)}")
    modules, docs, tests = ROUTES[name]
    return {"subsystem": name, "modules": modules.split(), "docs": docs.split(), "tests": tests.split()}


def query(data, command, term, limit=30):
    """Return bounded exact matches, plus explicit AST limitations."""
    out = {"build": data["build"], "command": command, "query": term,
           "limitations": data["limitations"]}
    if command in ("subsystem", "tests"):
        result = route(term)
        out["results"] = result if command == "subsystem" else result["tests"]
        return out
    symbols = [{"file": file, **item} for file, module in data["modules"].items()
               for item in module["symbols"]]
    if command == "task":
        matching = [s for s in symbols if s["name"] == term or s["name"].rsplit(".", 1)[-1] == term]
        files = {s["file"] for s in matching}
        out["callers"] = [c for c in data["self_calls"] if c["method"] == term.rsplit(".", 1)[-1]][:limit]
        out["gui_dispatch_routes"] = [r for r in data.get("gui_dispatch_routes", []) if r["target"] == term.rsplit(".", 1)[-1] or r["event"] == term][:limit]
        out["routes"] = [route(n) for n in ROUTES if any(f.rsplit("/", 1)[-1] in route(n)["modules"] for f in files)]
        out["state_references"] = [{"attribute": name, "access": mode} for name, modes in data["self_attributes"].items()
            for mode, refs in modes.items() if any(ref == s["file"] + "::" + s["name"] for s in matching for ref in refs)][:limit]
        rows = matching
    elif command == "symbol":
        out["delegation_candidates"] = [x for x in data.get("delegations", []) if x["target"].rsplit(".", 1)[-1] == term.rsplit(".", 1)[-1]][:limit]
        rows = [s for s in symbols if s["name"] == term or s["name"].rsplit(".", 1)[-1] == term]
    elif command == "callers":
        out["delegation_candidates"] = [x for x in data.get("delegations", []) if x["target"].rsplit(".", 1)[-1] == term][:limit]
        rows = [c for c in data["self_calls"] if c["method"] == term]
        out["gui_dispatch_routes"] = [r for r in data.get("gui_dispatch_routes", []) if r["target"] == term or r["event"] == term][:limit]
    elif command == "state":
        out["literal_dynamic_references"] = [x for x in data.get("literal_dynamic_refs", []) if x["attribute"] == term][:limit]
        attr = data["self_attributes"].get(term, {})
        rows = [{"access": mode, "reference": ref} for mode, refs in attr.items() for ref in refs]
    elif command == "impact":
        files = [file for file in data["modules"] if file == term or file.rsplit("/", 1)[-1] == term]
        names = {s["name"].rsplit(".", 1)[-1] for s in symbols if s["file"] in files}
        rows = [s for s in symbols if s["file"] in files]
        out["matching_files"] = files
        out["delegation_candidates"] = [x for x in data.get("delegations", []) if x["caller"].split("::")[0] in files or x["target"].rsplit(".", 1)[-1] in names][:limit]
        out["caller_candidates"] = [c for c in data["self_calls"] if c["method"] in names][:limit]
        out["routes"] = [route(n) for n in ROUTES if any(f.rsplit("/", 1)[-1] in route(n)["modules"] for f in files)]
    else:
        raise ValueError(command)
    out.update(total=len(rows), truncated=len(rows)>limit, results=rows[:limit])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("symbol", "callers", "state", "subsystem", "tests", "impact", "task"))
    parser.add_argument("term")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--index", type=Path, default=ROOT/"Docs/generated/source_index.json")
    args = parser.parse_args()
    if not 1 <= args.limit <= 200:
        parser.error("--limit must be in 1..200")
    try:
        data = json.loads(args.index.read_text(encoding="utf-8"))
        result = query(data, args.command, args.term, args.limit)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("total") == 0 and not result.get("literal_dynamic_references") and not result.get("delegation_candidates") and not result.get("gui_dispatch_routes") else 0


if __name__ == "__main__":
    raise SystemExit(main())
