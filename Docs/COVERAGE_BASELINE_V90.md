# Покрытие тестами v90 — измеренный baseline

Сборка: 2026-12-02-shutdown-poll-v90. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
53 этапов PASS в кандидате и после переноса, 118 SHA-256 исходников и тестов совпали.

Строки: 11229/18587 (60.41%). Ветви: 2865/5642 (50.78%).
v89: 60.3492% строк, 50.6750% ветвей. 15 targeted tests, 10 RED, 747 unittest cases.
Критические except/pass: 102; executed 7, not executed 95, unknown 0. Выполнение не доказывает корректность.

| Модуль | v89 строки | v90 строки | v90 пропущено | v89 ветви | v90 ветви |
|---|---:|---:|---:|---:|---:|---:|
| screen_recorder/mixins/processes.py | 467/626 | 467/626 | 159 | 111/162 | 111/162 |
| screen_recorder/mixins/instant_buffer.py | 297/624 | 297/624 | 327 | 90/186 | 90/186 |
| screen_recorder/mixins/ffmpeg_support.py | 136/238 | 136/238 | 102 | 33/74 | 33/74 |
| screen_recorder/mixins/problem_logs.py | 631/1104 | 631/1104 | 473 | 220/398 | 220/398 |
| screen_recorder/mixins/screenshots_hotkeys.py | 911/1227 | 911/1227 | 316 | 296/452 | 296/452 |
| screen_recorder/diagnostic_analysis.py | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| screen_recorder/diagnostic_reports.py | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| screen_recorder/mixins/smoothness_diagnostics.py | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| screen_recorder/mixins/timing.py | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| screen_recorder/gui_dispatch.py | 53/59 | 53/59 | 6 | 19/28 | 19/28 |
| screen_recorder/components/annotation_overlay.py | 1032/1535 | 1032/1535 | 503 | 277/474 | 277/474 |
| screen_recorder/components/webcam_preview.py | 306/726 | 306/726 | 420 | 72/206 | 72/206 |

Цель 60% достигнута. Следующие зоны: caller-specific failures, capability cache semantics, auto-stop/countdown lifecycle, screenshots/hotkeys, diagnostic failures and critical handlers.
Кандидат: 60.41% строк, 50.78% ветвей. Отличия исполнения, если есть: work/v90-shutdown-poll-fix-8vziicy1/coverage_delta.json. Baseline использует результат после переноса.
Доказательства: work/verification-3uqlpqrq/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v90-shutdown-poll-fix-8vziicy1\source\work\verification-a1bxgcac\report.json. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
