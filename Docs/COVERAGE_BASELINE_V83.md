# Покрытие тестами v83 — измеренный baseline

Сборка: 2026-12-02-process-cleanup-v83. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
46 этапов PASS в кандидате и после переноса, 111 SHA-256 исходников и тестов совпали.

Строки: 10601/18243 (58.11%). Ветви: 2658/5482 (48.49%).
v82: 57.81% строк, 48.19% ветвей. 25 targeted tests, 12 RED, 565 unittest cases.
Критические except/pass: 102; executed 7, not executed 95, unknown 0. Выполнение не доказывает корректность.

| Модуль | v82 строки | v83 строки | v83 пропущено | v82 ветви | v83 ветви |
|---|---:|---:|---:|---:|---:|---:|
| screen_recorder/mixins/processes.py | 403/590 | 467/626 | 159 | 99/160 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 205/580 | 205/580 | 375 | 55/160 | 55/160 |
| screen_recorder/mixins/ffmpeg_support.py | 101/245 | 101/245 | 144 | 20/72 | 20/72 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 54/59 | 54/59 | 5 | 20/28 | 20/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% не достигнута. Следующие зоны: caller-specific failures, capability cache semantics, auto-stop/countdown lifecycle, screenshots/hotkeys, diagnostic failures and critical handlers.
Кандидат: 58.05% строк, 48.39% ветвей. Отличия исполнения, если есть: work/v83-cleanup-fix-kj1okj3k/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-ui5jy6ao/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v83-cleanup-fix-kj1okj3k\source\work\verification-133izcki\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
