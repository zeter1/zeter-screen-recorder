# v99 measured coverage baseline

Build: 2026-12-02-restart-completion-v99. Pinned venv; --full --nvenc --coverage --gui-smoke.
62 stages PASS in candidate and promoted source, 127 exact SHA-256 source and test hashes.
Lines: 11783/19011 (61.98%). Branches: 3083/5852 (52.68%).
v98: 61.75433054283157% lines, 52.43317340644277% branches.
22 targeted tests, 17 RED, 921 unittest cases.
Critical except/pass: 96; executed 9, not executed 87, unknown 0. Execution is not proof of correctness.

| Module | v98 lines | v99 lines | v99 missing | v98 branches | v99 branches |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/recording_control.py | 699/1015 | 753/1033 | 280 | 231/364 | 254/380 |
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

Candidate: 61.98% lines, 52.68% branches. See coverage_delta.json in candidate stage.
Evidence: work/verification-i0w52beq/report.json, coverage.json and critical_exception_coverage.json; candidate: work\v99-restart-completion-fix-9aqq4qkw\source\work\verification-531ydjb4\report.json. Baseline uses promoted result. Physical hardware NOT_VERIFIED.
