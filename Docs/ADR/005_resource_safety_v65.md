# ADR 005 — Resource safety v65

Статус: принято, 2026-12-01.

Контекст: в v64 после классификации silent handlers обнаружены воспроизводимые отказы: nonzero FFmpeg -version считался успехом, failed Thread.start оставлял preflight reference, потеря hook/child reference при неудачном освобождении, отмена запуска второго индикатора из-за ошибки первого. Stale meter worker мог зарегистрировать процесс после смены generation.

Решение: централизовать _ensure_preflight_worker, проверять returncode версии, хранить неснятые hook handles, не регистрировать новые до cleanup. audio_meter_lock защищает только generation/state/registry индикаторов; GUI передаёт terminate в worker. При отказе dispatch сохранить child в pending и повторить при следующем GUI poll/stop; Popen остаётся под глобальным registry. Новая generation отклоняет stale process. Изолировать старт каждого источника. Lifecycle не прерывает cleanup при исключении unregister.

Альтернативы: переписать весь audio pipeline или менять capture FFmpeg commands; не принято, потому что дефекты локальные и риск регрессии выше.

Границы: микрофон и CoreAudio запись не менялись, отказы симулированы; фактическое снятие hooks отдельно проверяется desktop smoke. Pending cleanup повторяет неудачный dispatch, не обещает гарантированное завершение неисправного Windows process; retain ownership и глобальный shutdown остаются страховкой. Полная миграция App state и индивидуальный аудит каждого silent handler не завершены.
