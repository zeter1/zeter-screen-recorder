# Покрытие тестами v72 — измеренный baseline

Сборка: 2026-12-01-diagnostic-integrity-v72. Python 3.13.6; закреплённый venv; --full --nvenc --coverage --gui-smoke. 35 этапов PASS, 100 SHA-256 исходников и тестов совпали.

Строки: 8973/17182 (52.22%). Ветви: 2137/5050 (42.32%).
v71: 52.03% строк, 41.90% ветвей. 12 новых целевых тестов (8 RED), 25 повторных проверок session paths.

Критические except/pass: 103; executed: 3, not executed: 100, unknown: 0. Выполнение строки не подтверждает корректность обработки ошибки.

| Модуль | Строки выполнены / всего | Пропущено | Ветви выполнены / всего |
|---|---:|---:|---:|
| `screen_recorder/diagnostic_analysis.py` | 234/322 | 88 | 97/156 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 281/929 | 648 | 77/256 |
| `screen_recorder/components/annotation_overlay.py` | 504/1110 | 606 | 90/294 |
| `screen_recorder/components/webcam_preview.py` | 32/611 | 579 | 0/154 |
| `screen_recorder/mixins/problem_logs.py` | 364/917 | 553 | 116/302 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 497/986 | 489 | 154/336 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 430 | 16/132 |
| `screen_recorder/mixins/recording_control.py` | 281/684 | 403 | 69/200 |
| `screen_recorder/mixins/dxcam_capture.py` | 21/359 | 338 | 4/116 |
| `screen_recorder/mixins/timing.py` | 52/372 | 320 | 10/142 |
| `screen_recorder/mixins/audio_devices.py` | 305/613 | 308 | 106/246 |
| `screen_recorder/mixins/segment_audio.py` | 342/630 | 288 | 88/224 |
| `screen_recorder/components/audio_loopback.py` | 240/488 | 248 | 79/172 |
| `screen_recorder/mixins/recording_session.py` | 321/548 | 227 | 56/112 |
| `screen_recorder/mixins/file_tools.py` | 126/346 | 220 | 24/108 |
| `screen_recorder/mixins/processes.py` | 366/566 | 200 | 91/158 |

diagnostic_analysis.py: 199/299 → 234/322 строк, 74/142 → 97/156 ветвей. Остальной smoothness mixin не изменён. Цель 60% не достигнута.

Доказательства: work/verification-rnz7mz3q/report.json, coverage.json, critical_exception_coverage.json и gui-source/gui_smoke_report.json. Синтетический NVENC, реальный изолированный Tk GUI; физические устройства NOT_VERIFIED.
