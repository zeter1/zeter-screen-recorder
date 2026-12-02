# Покрытие тестами v82 — измеренный baseline

Сборка: 2026-12-02-managed-popen-v82. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
45 этапов PASS в кандидате и после переноса, 110 SHA-256 исходников и тестов совпали.

Строки: 10526/18207 (57.81%). Ветви: 2641/5480 (48.19%).
v81: 57.74% строк, 48.16% ветвей. 29 targeted tests, 11 RED, 540 unittest cases.
Критические except/pass: 102; executed 3, not executed 99, unknown 0. Выполнение не доказывает корректность.

| Модуль | v81 строки | v82 строки | v82 пропущено | v81 ветви | v82 ветви |
|---|---:|---:|---:|---:|---:|---:|
| screen_recorder/mixins/processes.py | 382/576 | 403/590 | 187 | 96/158 | 99/160 |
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
Кандидат: 57.81% строк, 48.19% ветвей. Отличия исполнения, если есть: work/v82-popen-fix-oq_9p0jq/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-bubfwrl9/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v82-popen-fix-oq_9p0jq\source\work\verification-us3q8w02\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
