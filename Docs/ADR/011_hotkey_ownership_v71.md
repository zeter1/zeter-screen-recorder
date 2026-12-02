# ADR 011 — Hotkey ownership v71

Контекст: 10 fault-injection RED: optional logging могло остановить release, потерять backup handle, прервать native stop или регистрацию. Stale capture callback и queued result могли завершить новый сеанс выбора; stale registered callback мог исполниться после release.

Решение: выделить pure release/diagnostic helpers с injected backend. Registration gate блокирует tagged события до завершения release и смены поколения. Capture generation отдельно передаётся callback и GUI result. Native stop не отправляет WM_QUIT заведомо мёртвому thread, сохраняет живой thread и блокирует fallback до его завершения. Отменённая регистрация до RegisterHotKey не выполняется; timeout не меняется от позднего результата.

Ограничения: native calls остаются в mixin; wait/join bounded, но не переведены в asynchronous GUI lifecycle. Mock WinAPI подтверждает control flow, не физическую доставку клавиш, отсутствие Windows suppression или фактический release ОС. Тест verify_hotkeys_v71.py, прежние v65/v68 regressions. Capture/audio timing не изменять.
