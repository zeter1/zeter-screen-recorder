# Покрытие тестами v67 — измеренный baseline

Сборка: 2026-12-01-fault-paths-v67. Python 3.13.6, Coverage.py 7.18.0, полный изолированный suite с --nvenc --coverage. 27 этапов PASS; хеши совпали.

Строки: 6662/16995 (39,2%). Ветви: 1649/5022 (32,8%). Это покрытие Python-кода, не процент исправности и не доказательство live-аудио/захвата. Не учитываются внешние subprocess.

## Модули с наибольшим количеством непокрытых строк

| Модуль | Строки выполнены / всего | Пропущено | Ветви выполнены / всего |
|---|---:|---:|---:|
| `screen_recorder/mixins/ui_settings.py` | 65/1072 | 1007 | 0/294 |
| `screen_recorder/mixins/screenshots_hotkeys.py` | 266/1019 | 753 | 79/368 |
| `screen_recorder/mixins/smoothness_diagnostics.py` | 276/929 | 653 | 76/256 |
| `screen_recorder/mixins/problem_logs.py` | 266/917 | 651 | 85/302 |
| `screen_recorder/components/annotation_overlay.py` | 504/1110 | 606 | 90/294 |
| `screen_recorder/components/webcam_preview.py` | 32/611 | 579 | 0/154 |
| `screen_recorder/mixins/instant_buffer.py` | 74/528 | 454 | 10/132 |
| `screen_recorder/mixins/recording_control.py` | 281/684 | 403 | 69/200 |
| `screen_recorder/app.py` | 30/417 | 387 | 0/22 |
| `screen_recorder/mixins/dxcam_capture.py` | 21/359 | 338 | 4/116 |
| `screen_recorder/mixins/ui.py` | 119/450 | 331 | 24/108 |
| `screen_recorder/mixins/audio_devices.py` | 269/590 | 321 | 98/248 |
| `screen_recorder/mixins/timing.py` | 52/372 | 320 | 10/142 |
| `screen_recorder/mixins/segment_audio.py` | 342/630 | 288 | 88/224 |
| `screen_recorder/packaging_gui_smoke.py` | 0/254 | 254 | 0/92 |

## Следующие задачи

- Начинать с сценариев потери данных, владения ресурсами и отказа записи, а не с механического достижения процента.
- Проверять media/UI контракты реальными fixtures, негативные сценарии — fault injection.
- Ветка, выполненная тестом, не обязательно имеет проверяемый результат.
- Полные доказательства этого прогона: work/verification-lp0p_h8c/coverage.json, report.json и журналы.
