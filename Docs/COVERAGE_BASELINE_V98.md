# v98 measured coverage baseline

Build: 2026-12-02-resume-transition-v98. Pinned venv; --full --nvenc --coverage --gui-smoke.
61 stages PASS in candidate and promoted source, 126 exact SHA-256 source and test hashes.
Lines: 11729/18993 (61.75%). Branches: 3060/5836 (52.43%).
v97: 61.62478267741426% lines, 52.232909653040196% branches.
22 targeted tests, 18 RED, 899 unittest cases.
Critical except/pass: 98; executed 9, not executed 89, unknown 0. Execution is not proof of correctness.

| Module | v97 lines | v98 lines | v98 missing | v97 branches | v98 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 667/1003 | 699/1015 | 316 | 212/350 | 231/364 |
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

Candidate: 61.75% lines, 52.43% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-yzgoprj3/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v98-resume-transition-fix-ibnl8vjl\source\work\verification-qekra4iy\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
