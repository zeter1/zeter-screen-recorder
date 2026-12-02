# Покрытие тестами v77 — измеренный baseline

Сборка: 2026-12-02-annotation-geometry-v77. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
40 этапов PASS, 105 SHA-256 исходников и тестов совпали.

Строки: 9948/17818 (55.83%). Ветви: 2434/5308 (45.86%).
v76: 55.26% строк, 45.29% ветвей. 23 новых tests, 6 исходных RED, 376 unittest cases.
Критические except/pass: 103; executed 3, not executed 100, unknown 0. Выполнение не доказывает корректность.

| Модуль | v76 строки | v77 строки | v77 пропущено | v76 ветви | v77 ветви |
|---|---:|---:|---:|---:|---:|
| `screen_recorder/components/annotation_overlay.py` | 656/1215 | 866/1410 | 544 | 162/362 | 222/428 |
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

Цель 60% не достигнута. Следующие зоны: remaining annotation cleanup, drawing/undo, problem_logs, instant_buffer, screenshots/hotkeys, critical handlers. Physical mixed DPI/hotplug and native OpenCV isolation separate.

Доказательства: work/verification-vb0s3rp9/report.json, coverage.json и critical_exception_coverage.json в той же папке. Первый candidate regression 39/40, 2 legacy fixture failures; fixture corrected without weakening assertions, 7/7 separately, final full 40/40. Изолированный Tk и синтетический NVENC; физические устройства NOT_VERIFIED.
