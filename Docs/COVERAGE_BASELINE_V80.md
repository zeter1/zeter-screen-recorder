# Покрытие тестами v80 — измеренный baseline

Сборка: 2026-12-02-problem-log-deletion-v80. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
43 этапа PASS в кандидате и после переноса, 108 SHA-256 исходников и тестов совпали.

Строки: 10381/18130 (57.26%). Ветви: 2593/5450 (47.58%).
v79: 56.62% строк, 46.85% ветвей. 32 targeted tests, 7 исходных RED, 465 unittest cases.
Критические except/pass: 103; executed 3, not executed 100, unknown 0. Выполнение не доказывает корректность.

| Модуль | v79 строки | v80 строки | v80 пропущено | v79 ветви | v80 ветви |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/problem_logs.py | 425/945 | 631/1104 | 473 | 140/312 | 220/398 |
| screen_recorder/mixins/instant_buffer.py | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| screen_recorder/mixins/screenshots_hotkeys.py | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 54/59 | 54/59 | 5 | 20/28 | 20/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% не достигнута. Следующие зоны: instant_buffer lifecycle, screenshots/hotkeys, diagnostic failures and critical handlers.
Кандидат: 57.32% строк, 47.67% ветвей. После переноса 57.26% и 47.58%. Разница исполнения только в неизменённых selector_events.py и capture_region_ui.py, см. work/v80-deletion-q843x7dj/coverage_delta.json. Точная причина вариации UI-ветвей не установлена; хеши и все 43 этапа совпали.
Доказательства: work/verification-a7pkv4he/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v80-deletion-q843x7dj\source\work\verification-ezfrwg3x\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
