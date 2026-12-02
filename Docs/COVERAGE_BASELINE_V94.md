# v94 measured coverage baseline

Build: 2026-12-02-worker-handoff-v94. Pinned venv; --full --nvenc --coverage --gui-smoke.
57 stages PASS in candidate and promoted source, 122 exact SHA-256 source and test hashes.
Lines: 11497/18786 (61.20%). Branches: 2954/5722 (51.63%).
v93: 61.13427410733376% lines, 51.5311510031679% branches.
14 targeted tests, 11 RED, 814 unittest cases.
Critical except/pass: 102; executed 8, not executed 94, unknown 0. Execution is not proof of correctness.

| Module | v93 lines | v94 lines | v94 missing | v93 branches | v94 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 419/757 | 478/821 | 343 | 106/222 | 131/256 |
| screen_recorder/mixins/lifecycle.py | 239/284 | 240/285 | 45 | 64/68 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 141/241 | 141/241 | 100 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 911/1227 | 915/1233 | 318 | 296/452 | 300/456 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 53/59 | 60/66 | 6 | 19/28 | 21/30 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 61.20% lines, 51.63% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-7w12wlfl/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v94-worker-handoff-fix-yqfll90c\source\work\verification-u9rr1dtx\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
