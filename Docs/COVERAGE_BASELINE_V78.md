# Покрытие тестами v78 — измеренный baseline

Сборка: 2026-12-02-toolbar-lifecycle-v78. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
41 этап PASS в кандидате и после переноса, 106 SHA-256 исходников и тестов совпали.

Строки: 10114/17943 (56.37%). Ветви: 2489/5354 (46.49%).
v77: 55.83% строк, 45.86% ветвей. 29 новых tests, 6 исходных RED, 405 unittest cases.
Критические except/pass: 103; executed 3, not executed 100, unknown 0. Выполнение не доказывает корректность.

| Модуль | v77 строки | v78 строки | v78 пропущено | v77 ветви | v78 ветви |
|---|---:|---:|---:|---:|---:|
| `screen_recorder/components/annotation_overlay.py` | 866/1410 | 1032/1535 | 503 | 222/428 | 277/474 |
| `screen_recorder/mixins/overlay_controls.py` | 67/126 | 67/126 | 59 | 26/50 | 26/50 |
| `screen_recorder/gui_dispatch.py` | 54/59 | 54/59 | 5 | 20/28 | 20/28 |
| `screen_recorder/components/webcam_preview.py` | 306/726 | 306/726 | 420 | 72/206 | 72/206 |
| `screen_recorder/mixins/problem_logs.py` | 364/917 | 364/917 | 553 | 116/302 | 116/302 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| `screen_recorder/diagnostic_analysis.py` | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| `screen_recorder/diagnostic_reports.py` | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| `screen_recorder/mixins/timing.py` | 52/372 | 52/372 | 320 | 10/142 | 10/142 |

Цель 60% не достигнута. Следующие зоны: problem_logs, instant_buffer, screenshots/hotkeys, diagnostic failures and critical handlers. Physical mixed DPI/hotplug and native OpenCV isolation separate.

Доказательства: work/verification-o2xygnsz/report.json, coverage.json и critical_exception_coverage.json в той же папке. Candidate report: work\v78-toolbar-zci87t4b\source\work\verification-lxd4n216\report.json. Первый targeted regression: 2 subtest FAIL in legacy recording_publication mock fixture; real deferred methods used in corrected test; 106/106 final target tests. Isolated Tk and synthetic NVENC; physical hardware NOT_VERIFIED.
