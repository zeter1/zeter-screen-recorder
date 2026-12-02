# Покрытие тестами v74 — измеренный baseline

Сборка: 2026-12-01-webcam-ownership-v74. Python 3.13.6; закреплённый venv; --full --nvenc --coverage --gui-smoke.
37 этапов PASS, 102 SHA-256 исходников и тестов совпали.

Строки: 9523/17460 (54.54%). Ветви: 2283/5152 (44.31%).
v73: 53.22% строк, 43.12% ветвей. 27 новых tests, 10 исходных RED.
Критические except/pass: 103; executed: 3, not executed: 100, unknown: 0. Выполнение не доказывает корректность.

| Модуль | v73 строки | v74 строки | v74 пропущено | v73 ветви | v74 ветви |
|---|---:|---:|---:|---:|---:|
| `screen_recorder/components/webcam_preview.py` | 32/611 | 278/702 | 424 | 0/154 | 66/200 |
| `screen_recorder/mixins/overlay_controls.py` | 16/97 | 30/101 | 71 | 3/30 | 12/38 |
| `screen_recorder/mixins/settings.py` | 245/317 | 263/331 | 68 | 113/148 | 121/156 |
| `screen_recorder/components/annotation_overlay.py` | 504/1110 | 504/1110 | 606 | 90/294 | 90/294 |
| `screen_recorder/mixins/problem_logs.py` | 364/917 | 364/917 | 553 | 116/302 | 116/302 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| `screen_recorder/diagnostic_analysis.py` | 354/444 | 354/444 | 90 | 127/186 | 127/186 |
| `screen_recorder/diagnostic_reports.py` | 53/150 | 53/150 | 97 | 8/28 | 8/28 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 352/952 | 352/952 | 600 | 89/262 | 89/262 |
| `screen_recorder/mixins/timing.py` | 52/372 | 52/372 | 320 | 10/142 | 10/142 |

Цель 60% не достигнута. Следующие зоны: реальный изолированный Tk webcam fixture, process isolation native camera, annotation overlay, problem logs, instant buffer; оставшиеся критические handlers.

Доказательства: work/verification-bs7gvxfd/report.json, coverage.json, critical_exception_coverage.json и gui-source/gui_smoke_report.json. Синтетический NVENC, реальный изолированный Tk GUI; физические устройства NOT_VERIFIED.
