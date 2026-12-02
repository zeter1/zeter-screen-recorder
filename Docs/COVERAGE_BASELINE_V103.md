# v103 measured coverage baseline

Build: 2026-12-02-restart-delivery-v103. Pinned venv; --full --nvenc --coverage --gui-smoke.
66 stages PASS in candidate and promoted source, 131 exact SHA-256 source and test hashes.
Lines: 12010/19176 (62.63%). Branches: 3151/5918 (53.24%).
v102: 62.48% lines, 53.05% branches.
15 targeted tests, 3 RED, 985 unittest cases.
Critical except/pass: 95; executed 9, not executed 86, unknown 0. Execution is not proof of correctness.

| Module | v102 lines | v103 lines | v103 missing | v102 branches | v103 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 911/1135 | 964/1191 | 227 | 299/424 | 313/442 |
| screen_recorder/mixins/lifecycle.py | 241/286 | 242/287 | 45 | 64/68 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 141/241 | 141/241 | 100 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 919/1239 | 923/1245 | 322 | 304/460 | 308/464 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 66/72 | 66/72 | 6 | 23/32 | 23/32 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 62.57% lines, 53.16% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-v6dmzv2b/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v103-restart-delivery-revised-i__dknz2\source\work\verification-fq9wcyap\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
