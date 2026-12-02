# Покрытие тестами v87 — измеренный baseline

Сборка: 2026-12-02-hotkey-delivery-v87. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
50 этапов PASS в кандидате и после переноса, 115 SHA-256 исходников и тестов совпали.

Строки: 11100/18490 (60.03%). Ветви: 2828/5608 (50.43%).
v86: 59.7666% строк, 50.1795% ветвей. 26 targeted tests, 22 RED, 693 unittest cases.
Критические except/pass: 102; executed 7, not executed 95, unknown 0. Выполнение не доказывает корректность.

| Модуль | v86 строки | v87 строки | v87 пропущено | v86 ветви | v87 ветви |
|---|---:|---:|---:|---:|---:|---:|
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 136/238 | 136/238 | 102 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 780/1119 | 871/1189 | 318 | 247/398 | 279/434 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 54/59 | 54/59 | 5 | 20/28 | 20/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% достигнута. Следующие зоны: caller-specific failures, capability cache semantics, auto-stop/countdown lifecycle, screenshots/hotkeys, diagnostic failures and critical handlers.
Кандидат: 60.03% строк, 50.43% ветвей. Отличия исполнения, если есть: work/v87-hotkey-fix-revised-pu09v4gw/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-wfdb4ouw/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v87-hotkey-fix-revised-pu09v4gw\source\work\verification-2o0rsmyn\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
