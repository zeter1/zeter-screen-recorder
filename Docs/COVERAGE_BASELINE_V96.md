# v96 measured coverage baseline

Build: 2026-12-02-pause-handoff-v96. Pinned venv; --full --nvenc --coverage --gui-smoke.
59 stages PASS in candidate and promoted source, 124 exact SHA-256 source and test hashes.
Lines: 11646/18930 (61.52%). Branches: 3016/5792 (52.07%).
v95: 61.31375251829074% lines, 51.85570586194936% branches.
15 targeted tests, 12 RED, 854 unittest cases.
Critical except/pass: 102; executed 8, not executed 94, unknown 0. Execution is not proof of correctness.

| Module | v95 lines | v96 lines | v96 missing | v95 branches | v96 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 546/897 | 616/952 | 336 | 167/300 | 187/320 |
| screen_recorder/mixins/lifecycle.py | 240/285 | 241/286 | 45 | 64/68 | 64/68 |
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 141/241 | 141/241 | 100 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 915/1233 | 919/1239 | 320 | 300/456 | 304/460 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 60/66 | 66/72 | 6 | 21/30 | 23/32 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Candidate: 61.52% lines, 52.07% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-gtzow0sc/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v96-pause-handoff-fix-4p_3mlc4\source\work\verification-ohhjacby\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
