# Покрытие тестами v68 — измеренный baseline

Сборка: 2026-12-01-dispatch-contracts-v68. Python 3.13.6; полный изолированный suite с --nvenc --coverage --gui-smoke. 31 этап PASS, хеши совпали.

Строки: 8084/17010 (47.5%). Ветви: 1916/5012 (38.2%). Сравнение с v67 учитывает расширение scope: отдельный реальный Tk smoke, а не только новые unit tests.

Критические except/pass: 104; executed: 4, not executed: 100, unknown: 0. Выполнение строки не подтверждает корректность обработки ошибки.

| Модуль | Строки выполнены / всего | Пропущено | Ветви выполнены / всего |
|---|---:|---:|---:|
| `screen_recorder/mixins/screenshots_hotkeys.py` | 306/984 | 678 | 100/334 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 281/929 | 648 | 77/256 |
| `screen_recorder/mixins/ui_settings.py` | 427/1072 | 645 | 87/294 |
| `screen_recorder/components/annotation_overlay.py` | 504/1110 | 606 | 90/294 |
| `screen_recorder/components/webcam_preview.py` | 32/611 | 579 | 0/154 |
| `screen_recorder/mixins/problem_logs.py` | 349/917 | 568 | 111/302 |
| `screen_recorder/mixins/instant_buffer.py` | 98/528 | 430 | 16/132 |
| `screen_recorder/mixins/recording_control.py` | 281/684 | 403 | 69/200 |
| `screen_recorder/mixins/dxcam_capture.py` | 21/359 | 338 | 4/116 |
| `screen_recorder/mixins/timing.py` | 52/372 | 320 | 10/142 |
| `screen_recorder/mixins/audio_devices.py` | 283/590 | 307 | 105/248 |
| `screen_recorder/mixins/segment_audio.py` | 342/630 | 288 | 88/224 |
| `screen_recorder/components/audio_loopback.py` | 240/488 | 248 | 79/172 |
| `screen_recorder/mixins/file_tools.py` | 156/387 | 231 | 30/118 |
| `screen_recorder/mixins/recording_session.py` | 321/548 | 227 | 56/112 |

Следующий этап: реальные проверки настроек/поиска и lazy tabs, очередь ошибок native backend, экспорт/trim cancellation и диагностика, с проверяемыми outcomes. Цель 60% не достигнута.

Доказательства: work/verification-_2b4vnww/report.json, coverage.json, critical_exception_coverage.json и gui-source/gui_smoke_report.json.
