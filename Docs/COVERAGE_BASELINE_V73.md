# Покрытие тестами v73 — измеренный baseline

Сборка: 2026-12-01-diagnostic-jobs-v73. Python 3.13.6; закреплённый venv; --full --nvenc --coverage --gui-smoke. 36 этапов PASS, 101 SHA-256 исходников и тестов совпали.

Строки: 9234/17351 (53.22%). Ветви: 2195/5090 (43.12%).
v72: 52.22% строк, 42.32% ветвей. 22 новых tests (9 подтверждённых RED), 12 повторных таймаутов реальных синтетических процессов.
Критические except/pass: 103; executed: 3, not executed: 100, unknown: 0. Выполнение строки не подтверждает корректность обработки ошибки.

| Модуль | v72 строки | v73 строки | v73 пропущено | v72 ветви | v73 ветви |
|---|---:|---:|---:|---:|---:|
| `screen_recorder/diagnostic_analysis.py` | 234/322 | 354/444 | 90 | 97/156 | 127/186 |
| `screen_recorder/diagnostic_reports.py` | 7/126 | 53/150 | 97 | 0/24 | 8/28 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 281/929 | 352/952 | 600 | 77/256 | 89/262 |
| `screen_recorder/components/annotation_overlay.py` | 504/1110 | 504/1110 | 606 | 90/294 | 90/294 |
| `screen_recorder/components/webcam_preview.py` | 32/611 | 32/611 | 579 | 0/154 | 0/154 |
| `screen_recorder/mixins/problem_logs.py` | 364/917 | 364/917 | 553 | 116/302 | 116/302 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 497/986 | 497/986 | 489 | 154/336 | 154/336 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 98/528 | 430 | 16/132 | 16/132 |
| `screen_recorder/mixins/recording_control.py` | 281/684 | 281/684 | 403 | 69/200 | 69/200 |
| `screen_recorder/mixins/dxcam_capture.py` | 21/359 | 21/359 | 338 | 4/116 | 4/116 |
| `screen_recorder/mixins/timing.py` | 52/372 | 52/372 | 320 | 10/142 | 10/142 |
| `screen_recorder/mixins/audio_devices.py` | 305/613 | 305/613 | 308 | 106/246 | 106/246 |
| `screen_recorder/mixins/segment_audio.py` | 342/630 | 342/630 | 288 | 88/224 | 88/224 |
| `screen_recorder/components/audio_loopback.py` | 240/488 | 240/488 | 248 | 79/172 | 79/172 |
| `screen_recorder/mixins/recording_session.py` | 321/548 | 321/548 | 227 | 56/112 | 56/112 |
| `screen_recorder/mixins/file_tools.py` | 126/346 | 126/346 | 220 | 24/108 | 24/108 |
| `screen_recorder/mixins/processes.py` | 366/566 | 368/566 | 198 | 91/158 | 92/158 |

Цель 60% не достигнута. Следующие зоны: webcam preview, annotation overlay, problem logs, instant buffer; оставшиеся части диагностики/FFprobe и критические handlers.

Доказательства: work/verification-zcgyd1rf/report.json, coverage.json, critical_exception_coverage.json и gui-source/gui_smoke_report.json. Синтетический NVENC, реальный изолированный Tk GUI; физические устройства NOT_VERIFIED.
