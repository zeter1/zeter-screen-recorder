# Покрытие тестами v81 — измеренный baseline

Сборка: 2026-12-02-preflight-resilience-v81. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
44 этапа PASS в кандидате и после переноса, 109 SHA-256 исходников и тестов совпали.

Строки: 10505/18193 (57.74%). Ветви: 2638/5478 (48.16%).
v80: 57.26% строк, 47.58% ветвей. 46 targeted tests, 20 RED, 511 unittest cases.
Критические except/pass: 103; executed 3, not executed 100, unknown 0. Выполнение не доказывает корректность.

| Модуль | v80 строки | v81 строки | v81 пропущено | v80 ветви | v81 ветви |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/instant_buffer.py | 98/528 | 205/580 | 375 | 16/132 | 55/160 |
| screen_recorder/mixins/ffmpeg_support.py | 98/244 | 101/245 | 144 | 18/72 | 20/72 |
| screen_recorder/mixins/processes.py | 368/566 | 382/576 | 194 | 92/158 | 96/158 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 54/59 | 54/59 | 5 | 20/28 | 20/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% не достигнута. Следующие зоны: managed Popen logging, capability cache semantics, auto-stop/countdown lifecycle, screenshots/hotkeys, diagnostic failures and critical handlers.
Кандидат: 57.74% строк, 48.16% ветвей. Отличия исполнения, если есть: work/v81-preflight-fix-frsye3au/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-z1n2of_9/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v81-preflight-fix-frsye3au\source\work\verification-5wl7n5ld\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
