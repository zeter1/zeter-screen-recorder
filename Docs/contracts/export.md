# Паспорт: экспорт

- [file_tools.py](../../screen_recorder/mixins/file_tools.py) — получение метаданных, асинхронный trim/GIF, публикация staging-кандидата.
- [media_export.py](../../screen_recorder/media_export.py) — VideoMetadata, чистая команда stream-copy trim. Быстрая обрезка зависит от ключевых кадров. Точная обрезка — отдельный пункт «Ещё → Точная обрезка (MP4)», FFmpeg accurate seek + libx264 CRF18/AAC 192k. Первый кадр и длительность проверены на реальном non-keyframe fixture; точность ограничена дискретностью кадров/аудиосэмплов. MP4 используется независимо от исходного контейнера; исходный файл не изменяется.
- [recording_control.py](../../screen_recorder/mixins/recording_control.py) — общая проверка медиа, теперь полный проход пакетов/первый кадр.
- Экспорт не должен перезаписать существующий файл. При отмене/ошибке сохранять исходное видео. Worker не должен читать Tk.
- Проверки: verify_trim_integration.py, verify_ai_maintenance.py, verify_history_integrity.py, verify_save_safety.py.

Дополнительные проверки v63: verify_services_v63.py.

## v66

FileToolsMixin владеет _export_in_progress и _trim_probe_in_progress на GUI-потоке. Ошибка Thread.start снимает busy. _release_finished_media_process освобождает registry и streams только при подтверждённом завершении; если terminate не подтвердил exit, процесс остаётся зарегистрированным для shutdown. Regression: verify_data_safety_v66.py.

## v67

Ошибка metadata probe доставляется через очередь до вызова необязательного logger; отказ логирования не оставляет GUI в busy. Regression: verify_fault_paths_v67.py.

## v69

[background_jobs.py](../../screen_recorder/background_jobs.py) — GUI-only owner slots _export_job / _trim_probe_job, совместимые busy flags, cancellation token и result queue. Планировать первый after до Thread.start; при отказе не запускать worker. При последующем отказе scheduler отменить доставку и запретить retry, пока отменённый worker не завершён. Stale callback не изменяет новый slot. Worker не вызывает Tk; результат публикуется независимо от logger. Команда FFmpeg копируется в tuple до запуска. Отмена проверяется до запуска, после регистрации процесса, перед валидацией и каждой попыткой atomic no-overwrite publication. Отмена при закрытии не удаляет уже опубликованный файл и не заменяет managed process cleanup. Если отмена происходит в уже выполняющемся communicate/validate, она кооперативна: ожидание ограничено существующими timeout, при shutdown процессы завершает registry. Нельзя гарантировать отмену после начала атомарной rename/link. Тесты: verify_jobs_v69.py, verify_stress_v68.py, verify_important_fixes.py.

v70: background_jobs.start допускает poll_ms (default 100) и release_before_delivery (default False). Только завершённые history scan jobs используют release_before_delivery=True для coalesced restart. Media jobs сохраняют прежнее поведение modal delivery и busy guard.
