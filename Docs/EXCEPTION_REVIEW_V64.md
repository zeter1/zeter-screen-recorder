# Ревью исключений v64

В v63 было 423 обработчика с телом только pass. В v64 исправлены четыре воспроизводимых дефекта; число обработчиков само по себе не является метрикой качества. Исходные контексты проверялись на Windows в копии 128 файлов; см. backup и publication manifest в work/audit-v64-chatgpt. Не заменять молчаливый fallback механически на raise: это может сорвать сохранение видео, даже если отказ относится только к журналу или уже закрытому UI.

## Подтверждённые дефекты (RED → GREEN)

| Место | Отказ и эффект | Проверка |
|---|---|---|
| SettingsMixin.load_settings | PermissionError записи старых настроек; false-success, оригинал не изменён | verify_settings_recovery.py, test_failed_legacy_migration_is_not_reported_as_persisted |
| ScreenshotsHotkeysMixin.enqueue_hotkey_action | diagnostic_log raises OSError; событие не поступало в queue | verify_maintenance_v64.py, HotkeyQueue |
| ProcessMixin.force_shutdown_child_processes | отказ terminate одного child прерывал цикл | verify_maintenance_v64.py, ProcessCleanup |
| ProcessMixin.register_child_process | shutdown gate; поздний child не сохранялся при неудачном terminate | verify_maintenance_v64.py, ProcessCleanup |

## Результат чтения критических контекстов

Просмотрены 105 исходных broad/pass контекстов (104 остались в этой категории после правок). Группировка по поведению, не сертификация каждого except. Неопределённые пути остаются открытыми:

| Область | Количество в v63 | Наблюдение / следующая проверка |
|---|---:|---|
| audio_loopback | 8 | лог-callback не должен останавливать захват; COM stop/release/free и join — fault injection и аппаратный reconnect; unlink временных WAV проверить при file lock |
| capture_commands | 2 | GetSystemMetrics имеет fallback; логирование FFmpeg — best effort, не ломать GPU-команду |
| file_tools | 9 | Explorer COM/WinAPI имеют fallback; обновление кнопок требует отдельного teardown и недоступного файла; не смешивать его с результатом сохранения |
| finalize | 5 | нормализация битрейта и альтернативные roots; cleanup staging/repair должен сохранять source; отдельные тесты write/cleanup failure |
| processes | 14 | статус GUI не должен прерывать остановку; cancellation и terminate fallbacks требуют retain ownership; проверены новые shutdown и late registration сценарии |
| recording_control | 23 | pause/resume/restart UI best effort не равен сохранению; stop stdin/timeout/log close и diagnostics write требуют fault injection; стабильный capture path не переписывался |
| recording_session | 26 | ошибки GUI/start guards и вспомогательных логов не равны успешному запуску; особо проверить удаление failed segment и отказ stop loopback перед fallback |
| segment_audio | 14 | bitrate/duration fallback; mark_system_audio_incomplete и stop loopback требуют негативных тестов отчёта, metadata и WAV; не менять sync без реального аудиотеста |
| settings | 4 | migration false-success исправлен; flash badge и статусные labels не должны ломать запись settings |

Дополнительно просмотрены контексты audio_devices, ffmpeg_support, lifecycle, screenshots_hotkeys, tray_startup, ui_recordings и timing: отмена Tk callbacks, закрытие изображения/COM, опрос preflight, освобождение hook, остановка аудиометров и fallbacks парсинга. Приоритет следующего fault injection: stop_audio_meters (неудачный запуск cleanup worker), UnregisterHotKey/remove_hotkey, закрытие tray, preflight Thread.start failure. Это пока кандидаты, не подтверждённые баги.

## Навигация

Текущий полный индекс: [EXCEPTION_MAP](generated/EXCEPTION_MAP.md). Команды: python scripts/audit_silent_exceptions.py --module processes.py --limit 50; python scripts/audit_silent_exceptions.py --category critical_path_review --limit 200. Не интерпретировать все остальные строки как вручную проверенные или безопасные. Индивидуальная проверка всех оставшихся 421 контекстов и реальных отказов ещё не завершена.

## Продолжение v65

Закрыты fault-injection сценарии remove_hotkey, временного unhook, failed Thread.start preflight и meter cleanup. Добавлены проверки ненулевого exit code FFmpeg, старой generation аудиоиндикатора и независимого запуска двух источников. См. [ADR 005](ADR/005_resource_safety_v65.md), verify_maintenance_v65.py. Это восемь проверочных сценариев, а не утверждение, что все silent handlers теперь безопасны. COM/аппаратные сбои и оставшиеся контексты требуют отдельных доказательств.
