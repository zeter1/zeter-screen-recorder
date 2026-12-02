# v92 measured coverage baseline

Build: 2026-12-02-finalize-exit-v92. Pinned venv; --full --nvenc --coverage --gui-smoke.
55 stages PASS in candidate and promoted source, 120 exact SHA-256 source and test hashes.
Lines: 11396/18686 (60.99%). Branches: 2920/5682 (51.39%).
v91: 60.550754200440174% lines, 50.972074938140686% branches.
20 targeted tests, 17 RED, 784 unittest cases.
Critical except/pass: 102; executed 7, not executed 95, unknown 0. Execution is not proof of correctness.

| Module | v91 lines | v92 lines | v92 missing | v91 branches | v92 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 281/684 | 394/738 | 344 | 69/200 | 103/222 |
| screen_recorder/mixins/lifecycle.py | 236/281 | 239/284 | 45 | 62/66 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 136/238 | 136/238 | 102 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 911/1227 | 911/1227 | 316 | 296/452 | 296/452 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 53/59 | 53/59 | 6 | 19/28 | 19/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 60.99% lines, 51.39% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-dz4vp0ku/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v92-finalize-exit-fix-8xozzd8m\source\work\verification-76wpqjst\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
