# Покрытие тестами v88 — измеренный baseline

Сборка: 2026-12-02-gui-poll-lifecycle-v88. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
51 этапов PASS в кандидате и после переноса, 116 SHA-256 исходников и тестов совпали.

Строки: 11141/18532 (60.12%). Ветви: 2844/5626 (50.55%).
v87: 60.0324% строк, 50.4280% ветвей. 15 targeted tests, 12 RED, 708 unittest cases.
Критические except/pass: 102; executed 7, not executed 95, unknown 0. Выполнение не доказывает корректность.

| Модуль | v87 строки | v88 строки | v88 пропущено | v87 ветви | v88 ветви |
|---|---:|---:|---:|---:|---:|---:|
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 136/238 | 136/238 | 102 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 871/1189 | 911/1227 | 316 | 279/434 | 296/452 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 54/59 | 53/59 | 6 | 20/28 | 19/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% достигнута. Следующие зоны: caller-specific failures, capability cache semantics, auto-stop/countdown lifecycle, screenshots/hotkeys, diagnostic failures and critical handlers.
Кандидат: 60.12% строк, 50.55% ветвей. Отличия исполнения, если есть: work/v88-poll-fix-_ezgp6vu/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-rcls__97/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v88-poll-fix-_ezgp6vu\source\work\verification-nk7f1sh4\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
