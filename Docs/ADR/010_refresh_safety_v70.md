# ADR 010 — Refresh safety v70

Контекст: 8 неуспешных fault-injection сценариев v69, scheduler/hint failure оставляли history busy, Thread.start терял pending devices, сбой logger терял completion, ошибки одного вида устройств мешали другому.

Решение: история переиспользует Job lifecycle, проверяет generation/raw_folder и освобождает завершённый slot до перезапуска. Устройства сохраняют существующие pending/active/notice и dispatch протокол, non-daemon worker, bounded retry и независимую обработку видов. Не менять capture algorithms, process ownership и Tk threading.

Ограничения: cancellation cooperative; при отказе scheduler повторный запрос требуется после завершения отменённого job. Device retry зависит от действующего GUI pump; постоянная ошибка драйвера не означает successful refresh. Live hardware и native hooks требуют отдельных проверок. Тесты verify_refresh_v70.py, verify_services_v63.py, verify_ui_responsiveness.py.
