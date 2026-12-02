# Покрытие тестами v76 — измеренный baseline

Сборка: 2026-12-02-annotation-ownership-v76. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
39 этапов PASS, 104 SHA-256 исходников и тестов совпали.

Строки: 9738/17623 (55.26%). Ветви: 2374/5242 (45.29%).
v75: 54.94% строк, 44.79% ветвей. 16 новых tests, 15 RED, 353 unittest cases.
Критические except/pass: 103; executed: 3, not executed: 100, unknown: 0. Выполнение не доказывает корректность.

| Модуль | v75 строки | v76 строки | v76 пропущено | v75 ветви | v76 ветви |
|---|---:|---:|---:|---:|---:|
| `screen_recorder/components/annotation_overlay.py` | 588/1144 | 656/1215 | 559 | 128/320 | 162/362 |
| `screen_recorder/mixins/overlay_controls.py` | 30/101 | 67/126 | 59 | 12/38 | 26/50 |
| `screen_recorder/gui_dispatch.py` | 45/50 | 54/59 | 5 | 16/24 | 20/28 |
| `screen_recorder/components/webcam_preview.py` | 306/726 | 306/726 | 420 | 72/206 | 72/206 |
| `screen_recorder/mixins/problem_logs.py` | 364/917 | 364/917 | 553 | 116/302 | 116/302 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| `screen_recorder/diagnostic_analysis.py` | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| `screen_recorder/diagnostic_reports.py` | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| `screen_recorder/mixins/timing.py` | 52/372 | 52/372 | 320 | 10/142 | 10/142 |

Цель 60% не достигнута. Следующие зоны: virtual desktop geometry/DPI, drawing input/partial window failure, problem logs, instant buffer; оставшиеся критические handlers. Native OpenCV process isolation остаётся отдельной задачей.

Доказательства: work/verification-z0pox62q/report.json, coverage.json, critical_exception_coverage.json и gui-source/gui_smoke_report.json. Синтетический NVENC, изолированный Tk GUI; физические устройства NOT_VERIFIED.
