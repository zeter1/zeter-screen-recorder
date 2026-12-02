# v97 measured coverage baseline

Build: 2026-12-02-pause-launch-v97. Pinned venv; --full --nvenc --coverage --gui-smoke.
60 stages PASS in candidate and promoted source, 125 exact SHA-256 source and test hashes.
Lines: 11697/18981 (61.62%). Branches: 3041/5822 (52.23%).
v96: 61.521394611727416% lines, 52.07182320441989% branches.
23 targeted tests, 20 RED, 877 unittest cases.
Critical except/pass: 101; executed 9, not executed 92, unknown 0. Execution is not proof of correctness.

| Module | v96 lines | v97 lines | v97 missing | v96 branches | v97 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 616/952 | 667/1003 | 336 | 187/320 | 212/350 |
| screen_recorder/mixins/lifecycle.py | 241/286 | 241/286 | 45 | 64/68 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 141/241 | 141/241 | 100 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 919/1239 | 919/1239 | 320 | 304/460 | 304/460 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 66/72 | 66/72 | 6 | 23/32 | 23/32 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 61.62% lines, 52.23% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-ntiz_hx9/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v97-pause-launch-fix-4x9ebcc8\source\work\verification-1xyro783\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
