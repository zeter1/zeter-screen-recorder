# v95 measured coverage baseline

Build: 2026-12-02-stop-launch-v95. Pinned venv; --full --nvenc --coverage --gui-smoke.
58 stages PASS in candidate and promoted source, 123 exact SHA-256 source and test hashes.
Lines: 11565/18862 (61.31%). Branches: 2990/5766 (51.86%).
v94: 61.19982966038539% lines, 51.62530583711989% branches.
25 targeted tests, 22 RED, 839 unittest cases.
Critical except/pass: 102; executed 8, not executed 94, unknown 0. Execution is not proof of correctness.

| Module | v94 lines | v95 lines | v95 missing | v94 branches | v95 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 478/821 | 546/897 | 351 | 131/256 | 167/300 |
| screen_recorder/mixins/lifecycle.py | 240/285 | 240/285 | 45 | 64/68 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 141/241 | 141/241 | 100 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 915/1233 | 915/1233 | 318 | 300/456 | 300/456 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 60/66 | 60/66 | 6 | 21/30 | 21/30 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 61.31% lines, 51.86% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-cd02oya7/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v95-stop-launch-fix-reviewed-0lc0zz07\source\work\verification-0w4kkp3y\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
