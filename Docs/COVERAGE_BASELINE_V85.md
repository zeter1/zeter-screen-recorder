# Покрытие тестами v85 — измеренный baseline

Сборка: 2026-12-02-timer-lifecycle-v85. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
48 этапов PASS в кандидате и после переноса, 113 SHA-256 исходников и тестов совпали.

Строки: 10717/18280 (58.63%). Ветви: 2701/5510 (49.02%).
v84: 58.26% строк, 48.61% ветвей. 36 targeted tests, 18 RED, 634 unittest cases.
Критические except/pass: 102; executed 7, not executed 95, unknown 0. Выполнение не доказывает корректность.

| Модуль | v84 строки | v85 строки | v85 пропущено | v84 ветви | v85 ветви |
|---|---:|---:|---:|---:|---:|---:|
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 205/580 | 297/624 | 327 | 55/160 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 136/238 | 136/238 | 102 | 33/74 | 33/74 |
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
Кандидат: 58.63% строк, 49.02% ветвей. Отличия исполнения, если есть: work/v85-timers-fix-h_igoq30/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-273kvg88/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v85-timers-fix-h_igoq30\source\work\verification-4moorwdv\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
