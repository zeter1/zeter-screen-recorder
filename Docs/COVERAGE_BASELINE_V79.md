# Покрытие тестами v79 — измеренный baseline

Сборка: 2026-12-02-problem-log-lifecycle-v79. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
42 этапа PASS в кандидате и после переноса, 107 SHA-256 исходников и тестов совпали.

Строки: 10175/17971 (56.62%). Ветви: 2513/5364 (46.85%).
v78: 56.37% строк, 46.49% ветвей. 28 новых tests, 6 исходных RED, 433 unittest cases.
Критические except/pass: 103; executed 3, not executed 100, unknown 0. Выполнение не доказывает корректность.

| Модуль | v78 строки | v79 строки | v79 пропущено | v78 ветви | v79 ветви |
|---|---:|---:|---:|---:|---:|
| screen_recorder/mixins/problem_logs.py | 364/917 | 425/945 | 520 | 116/302 | 140/312 |
| screen_recorder/mixins/instant_buffer.py | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| screen_recorder/mixins/screenshots_hotkeys.py | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 54/59 | 54/59 | 5 | 20/28 | 20/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% не достигнута. Следующие зоны: problem_logs deletion/ownership/retention, instant_buffer, screenshots/hotkeys, diagnostic failures and critical handlers.
Доказательства: work/verification-omm2uk_f/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v79-problem-logs-074fdq5n\source\work\verification-iotu0foo\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
