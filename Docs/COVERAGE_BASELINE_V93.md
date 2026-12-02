# v93 measured coverage baseline

Build: 2026-12-02-worker-diagnostics-v93. Pinned venv; --full --nvenc --coverage --gui-smoke.
56 stages PASS in candidate and promoted source, 121 exact SHA-256 source and test hashes.
Lines: 11437/18708 (61.13%). Branches: 2928/5682 (51.53%).
v92: 60.98683506368404% lines, 51.39035550862373% branches.
16 targeted tests, 13 RED, 800 unittest cases.
Critical except/pass: 102; executed 8, not executed 94, unknown 0. Execution is not proof of correctness.

| Module | v92 lines | v93 lines | v93 missing | v92 branches | v93 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 394/738 | 419/757 | 338 | 103/222 | 106/222 |
| screen_recorder/mixins/lifecycle.py | 239/284 | 239/284 | 45 | 64/68 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 136/238 | 141/241 | 100 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 911/1227 | 911/1227 | 316 | 296/452 | 296/452 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 53/59 | 53/59 | 6 | 19/28 | 19/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 61.08% lines, 51.44% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-nbk9746f/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v93-worker-diagnostics-fix-s_zxuoca\source\work\verification-oxlqot7c\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
