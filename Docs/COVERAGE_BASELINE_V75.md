# Покрытие тестами v75 — измеренный baseline

Сборка: 2026-12-01-ui-edges-v75. Закреплённый venv; --full --nvenc --coverage --gui-smoke.
38 этапов PASS, 103 SHA-256 исходников и тестов совпали.

Строки: 9624/17518 (54.94%). Ветви: 2322/5184 (44.79%).
v74: 54.54% строк, 44.31% ветвей. 16 новых tests, 14 RED, 337 unittest cases.
Критические except/pass: 103; executed: 3, not executed: 100, unknown: 0. Выполнение не доказывает корректность.

| Модуль | v74 строки | v75 строки | v75 пропущено | v74 ветви | v75 ветви |
|---|---:|---:|---:|---:|---:|
| `screen_recorder/components/webcam_preview.py` | 278/702 | 306/726 | 420 | 66/200 | 72/206 |
| `screen_recorder/components/annotation_overlay.py` | 504/1110 | 588/1144 | 556 | 90/294 | 128/320 |
| `screen_recorder/mixins/overlay_controls.py` | 30/101 | 30/101 | 71 | 12/38 | 12/38 |
| `screen_recorder/mixins/settings.py` | 263/331 | 263/331 | 68 | 121/156 | 121/156 |
| `screen_recorder/mixins/problem_logs.py` | 364/917 | 364/917 | 553 | 116/302 | 116/302 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| `screen_recorder/diagnostic_analysis.py` | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| `screen_recorder/diagnostic_reports.py` | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| `screen_recorder/mixins/timing.py` | 52/372 | 52/372 | 320 | 10/142 | 10/142 |

Цель 60% не достигнута. Следующие зоны: annotation Escape ownership/stale delivery, geometry/DPI, problem logs, instant buffer; оставшиеся критические handlers. Native OpenCV process isolation остаётся отдельной задачей.

Доказательства: work/verification-l24zr88o/report.json, coverage.json, critical_exception_coverage.json и gui-source/gui_smoke_report.json. Синтетический NVENC, изолированный Tk GUI; физические устройства NOT_VERIFIED.
