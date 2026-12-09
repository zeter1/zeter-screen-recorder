"""Run verification in a fresh source-only copy, not the live application."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SUITES = {
    "quick": ("verify_project.py", "verify_ai_maintenance.py", "verify_modular_contracts.py", "verify_maintenance_v62.py", "verify_maintenance_v64.py", "verify_maintenance_v65.py", "verify_data_safety_v66.py", "verify_fault_paths_v67.py", "verify_dispatch_v68.py", "verify_architecture_v68.py", "verify_jobs_v69.py", "verify_refresh_v70.py", "verify_hotkeys_v71.py", "verify_diagnostics_v72.py", "verify_diagnostic_jobs_v73.py", "verify_webcam_v74.py", "verify_ui_edges_v75.py", "verify_annotation_v76.py", "verify_annotation_v77.py", "verify_annotation_v78.py", "verify_problem_logs_v79.py", "verify_problem_log_deletion_v80.py", "verify_preflight_v81.py", "verify_managed_popen_v82.py", "verify_process_cleanup_v83.py", "verify_capabilities_v84.py", "verify_timers_v85.py", "verify_screenshots_v86.py", "verify_hotkey_delivery_v87.py", "verify_gui_poll_v88.py", "verify_shutdown_cleanup_v89.py", "verify_shutdown_poll_v90.py", "verify_pause_exit_v91.py", "verify_finalize_exit_v92.py", "verify_worker_diagnostics_v93.py", "verify_worker_handoff_v94.py", "verify_stop_launch_v95.py", "verify_pause_handoff_v96.py", "verify_pause_launch_v97.py", "verify_resume_transition_v98.py", "verify_restart_completion_v99.py", "verify_restart_launch_v100.py", "verify_restart_poll_v101.py", "verify_restart_worker_v102.py", "verify_restart_delivery_v103.py"),
    "audio": ("verify_audit_regressions.py", "verify_loopback_conversion.py", "verify_audio_recovery.py", "verify_save_safety.py", "verify_fault_paths_v67.py", "verify_dispatch_v68.py", "verify_architecture_v68.py", "verify_jobs_v69.py", "verify_refresh_v70.py", "verify_hotkeys_v71.py", "verify_diagnostics_v72.py", "verify_diagnostic_jobs_v73.py", "verify_webcam_v74.py", "verify_ui_edges_v75.py", "verify_annotation_v76.py", "verify_annotation_v77.py", "verify_annotation_v78.py", "verify_problem_logs_v79.py", "verify_problem_log_deletion_v80.py", "verify_preflight_v81.py", "verify_managed_popen_v82.py", "verify_process_cleanup_v83.py", "verify_capabilities_v84.py", "verify_timers_v85.py", "verify_screenshots_v86.py", "verify_hotkey_delivery_v87.py", "verify_gui_poll_v88.py", "verify_shutdown_cleanup_v89.py", "verify_shutdown_poll_v90.py", "verify_pause_exit_v91.py", "verify_finalize_exit_v92.py", "verify_worker_diagnostics_v93.py", "verify_worker_handoff_v94.py", "verify_stop_launch_v95.py", "verify_pause_handoff_v96.py", "verify_pause_launch_v97.py", "verify_resume_transition_v98.py", "verify_restart_completion_v99.py", "verify_restart_launch_v100.py", "verify_restart_poll_v101.py", "verify_restart_worker_v102.py", "verify_restart_delivery_v103.py"),
    "ui": ("verify_ui_responsiveness.py", "verify_interaction_latency.py",
           "verify_toolbar_tools.py", "verify_recorder_redesign.py", "verify_ai_maintenance.py", "verify_modular_contracts.py", "verify_maintenance_v62.py", "verify_services_v63.py", "verify_maintenance_v64.py", "verify_maintenance_v65.py", "verify_data_safety_v66.py", "verify_fault_paths_v67.py", "verify_dispatch_v68.py", "verify_architecture_v68.py", "verify_jobs_v69.py", "verify_refresh_v70.py", "verify_hotkeys_v71.py", "verify_diagnostics_v72.py", "verify_diagnostic_jobs_v73.py", "verify_webcam_v74.py", "verify_ui_edges_v75.py", "verify_annotation_v76.py", "verify_annotation_v77.py", "verify_annotation_v78.py", "verify_problem_logs_v79.py", "verify_problem_log_deletion_v80.py", "verify_preflight_v81.py", "verify_managed_popen_v82.py", "verify_process_cleanup_v83.py", "verify_capabilities_v84.py", "verify_timers_v85.py", "verify_screenshots_v86.py", "verify_hotkey_delivery_v87.py", "verify_gui_poll_v88.py", "verify_shutdown_cleanup_v89.py", "verify_shutdown_poll_v90.py", "verify_pause_exit_v91.py", "verify_finalize_exit_v92.py", "verify_worker_diagnostics_v93.py", "verify_worker_handoff_v94.py", "verify_stop_launch_v95.py", "verify_pause_handoff_v96.py", "verify_pause_launch_v97.py", "verify_resume_transition_v98.py", "verify_restart_completion_v99.py", "verify_restart_launch_v100.py", "verify_restart_poll_v101.py", "verify_restart_worker_v102.py", "verify_restart_delivery_v103.py"),
}
FFMPEG_TESTS = {"verify_capture_recovery.py", "verify_save_safety.py", "verify_trim_integration.py", "verify_history_integrity.py", "verify_services_v63.py", "verify_stress_v68.py"}
ISOLATION = """from pathlib import Path
from screen_recorder import shared as s
r=Path.cwd().resolve()
for k in ('APP_DIR','DATA_DIR','SETTINGS_PATH','LOGS_DIR','TEMP_RECORDINGS_DIR'):
    p=Path(getattr(s,k)).resolve()
    assert p.is_relative_to(r), (k,p,r)
print(s.APP_BUILD)
"""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_files(root: Path, *, legacy_execution: bool = False) -> list[Path]:
    candidates = [root / "main.py", root / "ZeTer Screen Recorder.py"] + list((root if legacy_execution else root / "tests").glob("verify_*.py"))
    candidates += list((root / "screen_recorder").rglob("*.py"))
    candidates += list((root / "scripts").glob("*.py"))
    candidates += [root / "Docs" / "architecture_contract.json"]
    return sorted(p for p in candidates if p.is_file() and not p.is_symlink()
                  and p.resolve() == p and "__pycache__" not in p.parts)


def run_command(args: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    process = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    try:
        out, _ = process.communicate(timeout=timeout)
        return process.returncode, out
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            try:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass
        try:
            process.kill()
        except OSError:
            pass
        try:
            out, _ = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            if process.stdout:
                process.stdout.close()
            out = ""
        return 124, out + "\nTIMEOUT: process exceeded verification limit\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    for mode in ("full", "quick", "windows", "audio", "ui"):
        modes.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    parser.add_argument("--test", action="append", metavar="VERIFY_FILE", help="run a named test in isolation; repeat to select multiple")
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg"))
    parser.add_argument("--nvenc", action="store_true", help="also run synthetic NVENC recovery integration")
    parser.add_argument("--gui-smoke", action="store_true", help="opt-in isolated real Tk smoke without hooks, capture or autorun")
    parser.add_argument("--coverage", action="store_true", help="collect line/branch coverage of isolated test processes")
    parser.add_argument("--timeout", type=int, default=300, help="seconds per verification script")
    args = parser.parse_args()
    if args.coverage and importlib.util.find_spec("coverage") is None:
        parser.error("--coverage requires coverage (install requirements-dev.txt)")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.test and args.mode:
        parser.error("--test cannot be combined with a suite")
    mode = args.mode or "full"
    if mode == "windows" and os.name != "nt":
        parser.error("--windows requires Windows")
    if args.nvenc and mode not in ("full", "windows"):
        parser.error("--nvenc requires --full or --windows")
    if args.nvenc and not args.ffmpeg:
        parser.error("--nvenc requires FFmpeg")
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    if work.resolve() != work:
        raise RuntimeError("work directory must not redirect outside the project")
    folder = Path(tempfile.mkdtemp(prefix="verification-", dir=work)).resolve()
    copy = folder / "source"
    copy.mkdir()
    mapping = {p.relative_to(ROOT): digest(p) for p in source_files(ROOT)}
    if not mapping:
        raise RuntimeError("No sources found")
    # Preserve the legacy test import/file layout only inside the disposable copy.
    # The tracked tests remain byte-for-byte unchanged in tests/.
    def execution_rel(rel: Path) -> Path:
        return Path(rel.name) if rel.parts[0] == "tests" else rel
    flattened = {execution_rel(rel): expected for rel, expected in mapping.items()}
    if len(flattened) != len(mapping):
        raise RuntimeError("Colliding source paths in isolated execution layout")
    for rel, expected in mapping.items():
        dest = copy / execution_rel(rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            raise RuntimeError(f"Destination exists: {rel}")
        shutil.copy2(ROOT / rel, dest)
        if digest(dest) != expected:
            raise RuntimeError(f"Source changed while copying: {rel}")
    print("REPORT_DIR:", folder, flush=True)
    checks = [
        ("isolation", [sys.executable, "-c", ISOLATION]),
        ("compileall", [sys.executable, "-m", "compileall", "-q", "."]),
    ]
    names = sorted(p.name for p in copy.glob("verify*.py"))
    if args.test:
        available = set(names)
        names = list(dict.fromkeys(args.test))
        if any(name not in available for name in names):
            parser.error("--test expects an existing verify_*.py basename")
    elif mode in SUITES:
        names = list(SUITES[mode])
    if not names or any(not (copy / name).is_file() for name in names):
        raise RuntimeError(f"Missing verification scripts: {names}")
    coverage_file = folder / ".coverage"
    coverage_config = folder / "coverage.ini"
    if args.coverage:
        coverage_config.write_text("[run]\nrelative_files = True\nsource = screen_recorder\nbranch = True\nparallel = True\n", encoding="utf-8")
    coverage_prefix = [sys.executable, "-m", "coverage", "run",
                       "--rcfile=" + str(coverage_config), "--data-file=" + str(coverage_file)]
    check_cwds = {}
    for name in names:
        cmd = [sys.executable, str(copy / name)]
        if args.coverage:
            cmd = coverage_prefix + [str(copy / name)]
        if name in FFMPEG_TESTS and args.ffmpeg:
            cmd += ["--ffmpeg", str(Path(args.ffmpeg).resolve())]
        if name == "verify_capture_recovery.py" and args.nvenc:
            cmd.append("--nvenc")
        checks.append((name, cmd))
    gui_copy = None
    if args.gui_smoke:
        gui_copy = folder / "gui-source"
        gui_copy.mkdir()
        for rel, expected in mapping.items():
            if rel.parts[0] != "screen_recorder" and rel.name not in ("main.py", "ZeTer Screen Recorder.py"):
                continue
            dest = gui_copy / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copy / rel, dest)
            if digest(dest) != expected:
                raise RuntimeError(f"GUI copy mismatch: {rel}")
        (gui_copy / ".screen-recorder-qa").write_text("screen-recorder-packaging-gui-smoke-v1", encoding="utf-8")
        cmd = (coverage_prefix if args.coverage else [sys.executable]) + [str(gui_copy / "main.py"), "--packaging-gui-smoke"]
        checks.append(("gui_smoke", cmd))
        check_cwds["gui_smoke"] = gui_copy
    results = []
    build = None
    for name, cmd in checks:
        start = time.monotonic()
        rc, output = run_command(cmd, check_cwds.get(name, copy), args.timeout)
        (folder / (name + ".log")).write_text(output, encoding="utf-8")
        status = "FAIL" if rc else ("NOT_VERIFIED" if "NOT_VERIFIED:" in output or "skipped=" in output else "PASS")
        if name in FFMPEG_TESTS and not args.ffmpeg and rc == 0:
            status = "NOT_VERIFIED"
        if name == "gui_smoke" and rc == 0:
            try:
                gui_report = json.loads((gui_copy / "gui_smoke_report.json").read_text(encoding="utf-8"))
                if gui_report["build"] != build or gui_report["errors"] or gui_report["owned_children_remaining"] != 0 or len(gui_report["checks"]) != 5 or len(gui_report["settings_checks"]) != 5 or not all(gui_report["settings_checks"].values()):
                    status = "FAIL"
            except (OSError, ValueError, KeyError):
                status = "FAIL"
        results.append({"name": name, "status": status, "exit_code": rc,
                        "seconds": round(time.monotonic() - start, 3), "command": cmd})
        print(f"{status:13s} {name} (exit={rc})", flush=True)
        if name == "isolation":
            build = output.strip() if rc == 0 else None
        if name in ("isolation", "compileall") and rc:
            break
    coverage_result = None
    if args.coverage:
        commands = [
            ("coverage_combine", [sys.executable, "-m", "coverage", "combine",
                                  "--rcfile=" + str(coverage_config), "--data-file=" + str(coverage_file), str(folder)]),
            ("coverage_json", [sys.executable, "-m", "coverage", "json",
                               "--rcfile=" + str(coverage_config), "--data-file=" + str(coverage_file), "-o", str(folder / "coverage.json")]),
            ("coverage_xml", [sys.executable, "-m", "coverage", "xml",
                              "--rcfile=" + str(coverage_config), "--data-file=" + str(coverage_file), "-o", str(folder / "coverage.xml")]),
        ]
        coverage_result = {"status": "PASS", "scope": "test Python processes and their threads; no external subprocess or live hardware coverage"}
        for label, cmd in commands:
            rc, output = run_command(cmd, copy, args.timeout)
            (folder / (label + ".log")).write_text(output, encoding="utf-8")
            if rc:
                coverage_result.update(status="FAIL", failed_step=label, exit_code=rc)
                break
        if coverage_result["status"] == "PASS":
            totals = json.loads((folder / "coverage.json").read_text(encoding="utf-8"))["totals"]
            coverage_result.update(totals=totals, report="coverage.json", cobertura_report="coverage.xml")
        print("COVERAGE:", coverage_result, flush=True)
    current = {p.relative_to(ROOT): digest(p) for p in source_files(ROOT)}
    copied = {p.relative_to(copy): digest(p) for p in source_files(copy, legacy_execution=True)}
    hashes_match = mapping == current and flattened == copied
    report = {"build": build, "mode": "selected" if args.test else mode, "python": sys.version, "platform": sys.platform, "nvenc_requested": args.nvenc,
              "hashes_match": hashes_match, "gui_smoke_requested": args.gui_smoke, "source_sha256": {str(k): v for k,v in mapping.items()},
              "checks": results, "coverage": coverage_result, "live_hardware": "NOT_VERIFIED",
              "note": "No real screen, microphone, system audio or live NVENC recording was tested by this runner."}
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SOURCE_HASHES_MATCH:", hashes_match, flush=True)
    print("LIVE_HARDWARE: NOT_VERIFIED", flush=True)
    coverage_ok = coverage_result is None or coverage_result["status"] == "PASS"
    return 0 if coverage_ok and hashes_match and len(results) == len(checks) and all(r["status"] == "PASS" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
