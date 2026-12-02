# Паспорт: история записей

- Вход: RecordingsUiMixin.load_recent_history, register_recent_recording, refresh_recent_recordings, forget_selected_recent_recording. UI остаётся в [ui_recordings.py](../../screen_recorder/mixins/ui_recordings.py).
- Хранилище: [history_repository.py](../../screen_recorder/history_repository.py), RecordingHistoryRepository(path, writer), RecordingHistory(entries, hidden). Хранилище не знает Tk и не удаляет медиа. Запись через atomic_write_text.
- Формат recent_recordings.json: прежний массив объектов path/saved_at/seconds/size; при скрытых файлах в конце служебный объект history_version=2, hidden=[нормализованные пути], без path. Старый читатель его игнорирует; при записи из старой версии исключения могут исчезнуть.
- Каждая повреждённая строка пропускается отдельно с диагностикой. Hide исключает файл из автосканирования после перезапуска, но не удаляет его. Явная регистрация новой записи с тем же путём снимает исключение. Внешнее создание файла с тем же именем не снимает исключение автоматически.
- Поток: [history_scan.py](../../screen_recorder/history_scan.py) сканирует папку и проверяет наличие в worker. GUI копирует entries/hidden и raw_folder, принимает result по generation token и текущей папке; один worker, повторные запросы coalesce. Скрытие/регистрация инвалидируют прежний результат. Сохранение небольшого JSON и первичная загрузка пока синхронны. Недоступный диск показывает неполный список, не скрывает ошибку. При отказе записи скрытия возвращаем состояние.
- Проверки: verify_history_integrity.py, verify_ui_responsiveness.py, verify_maintenance_v62.py. Не изменять реальные историю/видео при тесте.

Дополнительные проверки v63: verify_services_v63.py.

## v66

Владелец JSON — RecordingHistoryRepository. Предыдущий валидный снимок хранится в recent_recordings.json.bak. При восстановлении из валидной копии повреждённый оригинал архивируется байт-в-байт в recent_recordings.json.corrupt-*. Если резервной копии нет, неразборчивый оригинал не заменяется; список на экране может отражать обнаруженные файлы, но сохранённая история остаётся неизменной. Частично повреждённые строки при записи архивируются. При отказе сохранения register/forget восстанавливают предыдущие entries/hidden.

Удаление: recording_files.py проверяет абсолютный путь, расширение, обычный файл, отсутствие reparse points в пути и identity перед операцией. IFileOperation с recycle flags; только локальные фиксированные тома, без unlink fallback. При отказе файл и история сохраняются. Проверки: verify_data_safety_v66.py.

## v67

После отказа первичной загрузки _recent_history_loaded=False и _recent_history_load_failed=True; следующая операция повторяет чтение. До успешного чтения запись истории запрещена. Невалидные элементы массива hidden диагностируются, исходный JSON архивируется при записи и не заменяет хороший backup. Регрессии: verify_fault_paths_v67.py.

## v70

History refresh использует background_jobs.py с отдельным slot _recent_scan_job, очередью результатов на каждый Job и poll_ms=50. _recent_scan_generation и raw_folder остаются обязательными для применения результата. release_before_delivery=True освобождает завершённый slot до coalesced restart. При закрытии cancel_recent_scan инвалидирует generation и отменяет delivery; активное сканирование файловой системы не прерывается принудительно. После scheduler failure следующий запрос не запускает параллельный worker, пока отменённый job не завершён. Headless facade без _recent_scan_generation остаётся синхронным. Тесты verify_refresh_v70.py и verify_services_v63.py.
