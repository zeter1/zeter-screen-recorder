# Быстрый вход ИИ-агента в проект

1. Прочитай [AGENTS.md](../AGENTS.md): правила и запреты. Уточни текущую сборку в shared.py, не принимай старые логи за подтверждение текущей.
2. Открой [индекс документации](README.md) и нужный профильный документ. Не читай все исходники сразу.
3. Открой [сгенерированную карту](generated/CODE_MAP.md). Для конкретного метода/поля ищи в JSON или через поиск IDE; не загружай весь source_index.json в контекст.
4. Найди точный вход пользователя, callers, поля self, потоки, существующие тесты и invariant. Динамические обращения ищи отдельно.
5. Сохрани чужие изменения. Не используй git add . / git reset --hard / массовую перезапись. Не запускай live-приложение или тест из рабочего проекта без проверки side effects.
6. Воспроизведи ошибку на изолированной копии, добавь RED → GREEN. Для структурного переноса сравни AST/сигнатуру и соседние регрессии. Обнови build один раз для принятой группы изменений.
7. Выполни `python scripts/check_project.py --full` и `python scripts/generate_code_map.py`, затем `python scripts/generate_code_map.py --check`. Сохрани report.json, хеши, exit codes. PASS synthetic не равен LIVE hardware PASS.

## Маршрутизация

v63: history_scan.py, frame_analysis.py, capture_palette.py, immutable snapshot и owned Popen; silent handlers — [EXCEPTION_MAP](generated/EXCEPTION_MAP.md).

Для точной навигации используй [AI_TASK_ROUTER.md](AI_TASK_ROUTER.md) и python scripts/inspect_project.py symbol/callers/state/subsystem/tests/impact. Карта содержит literal dynamic refs и delegation candidates; не загружай весь JSON. Паспорт подсистемы определяет границы и обязательные тесты.

| Запрос | Сначала смотреть |
|---|---|
| Захват, FPS, NVENC | 03_RECORDING_PIPELINE.md, capture_commands.py, recording_session.py |
| Аудио/дрифт | 04_AUDIO_PIPELINE.md, segment_audio.py, audio_loopback.py |
| Пауза/выход/гонка | STATE_AND_DEPENDENCIES.md, 05_THREADING_AND_PROCESSES.md |
| Настройки/UI | settings.py, ui_settings.py, ui.py, recorder_theme.py, соответствующие verify*.py |
| История записей | ui_recordings.py, file_tools.py |
| Выбор области/оверлеи | capture_region_ui.py, capture_overlays.py; сохранён InstantBufferMixin facade |
| Guards паузы | recording_state.py, recording_control.py, verify_modular_contracts.py |
| Диагностика | 06_DIAGNOSTICS_AND_LOGS.md, problem_logs.py, diagnostic_rules.py, source_inventory.py |
| Обрезка/GIF | file_tools.py, media_export.py |
| Рефакторинг | 02_CODE_MAP.md, generated/CODE_MAP.md, ADR/001_incremental_refactoring.md |

## Правило доказательств

Отдельно сообщай STATIC (код/AST), SYNTHETIC (fixtures, реальный FFmpeg с искусственным входом), WINDOWS_UI (реальные Tk-виджеты) и LIVE (реальная запись/устройства). Не подменяй один другим. В каждом отчёте: build, точные команды, результаты, ограничения и способ отката.

v66: начни с `python scripts/inspect_project.py task <имя_метода>` (подставь имя без угловых скобок) и паспортов подсистем. История/корзина: recording_files.py, history_repository.py; fault injection: verify_data_safety_v66.py.
