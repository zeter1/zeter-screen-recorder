# Паспорт: аудиозахват

- Входы: [audio_devices.py](../../screen_recorder/mixins/audio_devices.py) перечисляет устройства и индикаторы; [audio_loopback.py](../../screen_recorder/components/audio_loopback.py) захватывает CoreAudio; [segment_audio.py](../../screen_recorder/mixins/segment_audio.py) завершает сегмент и выравнивает звук.
- GUI фиксирует устройства и громкость до worker. Микрофон DShow, системный loopback — разные источники; не подменять отсутствие звука тишиной без явного статуса.
- Контракты времени: [04_AUDIO_PIPELINE.md](../04_AUDIO_PIPELINE.md). Сохранять якоря начала, преобразование PCM и политику восстановления endpoint.
- Проверки: verify_audio_recovery.py, verify_loopback_conversion.py, verify_audit_regressions.py, verify_save_safety.py. Синтетический сигнал не доказывает акустический lip-sync или физический hotplug.

v65: индикаторы звука (не аудиопоток записи) используют audio_meter_lock для атомарной проверки generation, публикации и удаления ссылки на FFmpeg. stop инвалидирует generation и отсоединяет карту под тем же lock; terminate выполняется вне lock, GUI только запускает cleanup worker. При невозможности его запуска _pending_meter_cleanup сохраняет процесс для retry в GUI poll/stop; глобальный child registry остаётся владельцем. Thread.start одного источника не должен мешать второму. verify_maintenance_v65.py проверяет stale generation, отказ запуска и cleanup.

## v67

Регистрация валидного WAV и удаление ссылки на непригодный WAV выполняются до optional diagnostic logging. Сбой log_handle.write/flush не может отменить audio mapping и sidecar. При отсутствии валидного WAV обязательный звук маркируется неполным. Проверка verify_fault_paths_v67.py использует WAV fixture и отказ логирования.

## v70: обнаружение устройств

Device refresh оставляет shared DirectShow probe, non-daemon worker и событие device_probe_finished. При Thread.start failure активный список сбрасывается, pending/notice сохраняются, _device_probe_retry_at ограничивает попытки до одного раза в секунду через существующий GUI pump. Каждый вид устройства обрабатывается отдельно; сбой парсера webcam не отменяет успешный audio result, и наоборот. GUI применяет только текущее поколение с непустым active; при записи откладывает запросы. Worker completion в finally независимо от logger, кроме shutdown. Ошибочный/неполный audio probe не подменяет валидный выбор пустым списком. Тест verify_refresh_v70.py; физические hotplug и захват не проверены.
