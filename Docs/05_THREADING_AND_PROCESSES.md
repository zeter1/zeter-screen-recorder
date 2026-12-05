# 05. Потоки, Tkinter и дочерние процессы

## Главное правило Tkinter

Tkinter не является thread-safe.

Только GUI-поток может:

- читать и менять виджеты;
- вызывать `winfo_*`, `update`, `update_idletasks`;
- читать `StringVar`, `BooleanVar`, `IntVar`;
- показывать `messagebox`;
- создавать/закрывать окна.

Фоновый поток возвращает результат через очередь, которую читает GUI-поток.
Только GUI-поток планирует следующий callback через:

```python
self.root.after(0, callback)
```

Рабочий поток не вызывает `after()` и не обращается к виджетам.

Это правило относится и к диагностике. Фоновые потоки трея, горячей клавиши,
preflight и FFmpeg не должны читать `problem_logs_*_var`. Для лимита и настроек
логов они используют обычный словарь `self.settings`, синхронизируемый GUI-потоком.
Иначе возможна взаимная блокировка: поток держит файловый lock и ждёт Tkinter,
а GUI одновременно ждёт тот же файловый lock.

## Отзывчивость запуска и настроек

Поиск незавершённых записей и очистка логов выполняются в отдельных однократных
worker-потоках. Настройки и корни поиска снимаются в GUI до их запуска. Результаты
приходят через `hotkey_action_queue`; уникальный токен не допускает повторного
применения результата. Диалоги показываются только в GUI, пока приложение работает
и не занято запуском/записью/сохранением.

Очистка использует снимок сроков хранения. Повторный запрос не запускает вторую
очистку. При начале записи или выхода worker прекращает работу между объектами;
после подсчёта размера ещё раз проверяет состояние и активную папку перед удалением.
Сами правила распознавания логов, сроков хранения и подтверждения удаления сохранены.

Начальное ожидание фонового preflight ограничено 1.2 секунды и выполняется через
GUI `after()`, без `sleep` и вложенного `update`. Повторный старт блокируется;
остановка отменяет ожидание, выход выполняется после снятия `is_starting`.
Исходный момент клика сохраняется для измерения задержки первого кадра.

Обработчик TScale управляет всем жестом: нажатие, движение и отпускание. Координаты
значения вычисляет сам Tk; отключённый ползунок не меняется. Стрелки клавиатуры
сохраняют стандартную обработку. Регрессии: `python scripts/check_project.py --test verify_interaction_latency.py`
в изолированной копии по [контракту проверок](../agents/VERIFICATION_EXECUTION.md).
Тест создаёт только служебные Tk-виджеты без конструктора приложения и захвата устройств.

## Почему это критично в этом проекте

Ранее обращения к Tkinter из потока захвата или остановки приводили к:

- `Python не отвечает`;
- зависанию при старте/стопе из плавающей панели;
- незавершённому FFmpeg trailer;
- оставшимся `ffmpeg.exe`;
- заблокированным папкам.

## Runtime-снимки настроек

Во время обратного отсчёта `is_recording` уже установлен, но сегмент ещё не запущен.
Поэтому все входы паузы/продолжения и кнопка плавающей панели дополнительно проверяют
`is_starting`, `is_finalizing` и `is_pause_transitioning`. Только `is_recording`
недостаточно: ложная пауза до запуска заставляет остановку пропустить закрытие сегмента.

Запрос выхода при `is_starting` откладывается до снятия этого флага. Если запуск
отменён или завершился ошибкой без активной записи, `start_recording` единожды
планирует `exit_app` через `after_idle`. Если сегмент уже запущен, сохраняется
прежний путь: остановка и сохранение, затем выход. После отменённого запуска
аудиоиндикаторы не включаются заново и блокирующее окно ошибки не показывается.

Перед стартом записи значения Tkinter копируются в обычные поля, например:

```text
recording_requested_fps
recording_effective_fps
recording_refresh_hz
recording_cursor_visible
recording_cursor_size_percent
recording_cursor_highlight
recording_cursor_highlight_size
recording_settings_snapshot
```

Фоновые потоки должны использовать эти поля, а не Tkinter-переменные.

## Экспорт и штатное закрытие (v60)

Обрезка сначала читает фактическую длительность и кодек через зарегистрированный FFprobe в worker с тайм-аутом 10 с. GUI опрашивает очередь; только GUI показывает диалоги. Отмена/ошибка не запускают экспорт. При выходе зарегистрированный probe участвует в очистке дочерних процессов.

После штатного завершения записи exit_app останавливает GUI callbacks и передаёт ограниченные join и очистку процессов worker-потоку. GUI опрашивает сигнал завершения и только затем уничтожает root. Аварийный fallback остановки активного сегмента и некоторые UI cleanup операции ещё синхронные; не обещать нулевую задержку без live-теста.

## Managed subprocess

GIF/обрезка запускают зарегистрированный дочерний процесс, одновременно читают его
вывод через `communicate()` с тайм-аутом и передают результат через очередь.
Очередь опрашивает главный Tk-поток; рабочий поток экспорта не вызывает `after()`.
Экспорт сначала пишет в отдельную временную папку, проверяет результат и публикует
его без перезаписи существующего файла. При совпадении имени добавляется номер.

Очистка старых FFmpeg не использует общие фильтры astats/ametadata как признак
принадлежности программе. Текущие аудиоиндикаторы завершаются через реестр
дочерних процессов; принадлежность старого процесса нельзя выводить из имени фильтра.

Основной API:

```python
self.start_managed_process(command, ...)
self.run_managed_process(command, ...)
self.register_child_process(process)
self.unregister_child_process(process)
self.terminate_process_tree(process, ...)
```

Он обеспечивает:

- единую рабочую папку;
- регистрацию дочерних процессов;
- диагностические события старта/завершения;
- ожидаемые return codes;
- принудительную очистку при выходе.

## Почему нельзя голый `Popen`

Незарегистрированный процесс:

- не попадёт в `child_processes`;
- может пережить закрытие GUI;
- может держать папку или файл;
- не попадёт в централизованные логи;
- усложнит диагностику return code и времени работы.

Исключение допустимо только при обосновании и собственной гарантии регистрации/закрытия, но предпочтительно расширить managed API.

## Watchdog записи

`ProcessMixin` периодически проверяет активный FFmpeg.

Если процесс неожиданно завершён:

1. фиксируется причина;
2. событие пишется как ERROR;
3. пользователь получает статус;
4. вызывается обычный путь остановки;
5. программа пытается сохранить доступную корректную часть записи.

Не заменяй watchdog агрессивным polling в коротком цикле.

Живой процесс ещё не доказывает, что видео продолжается: микрофон может поддерживать
рост `out_time` после остановки Desktop Duplication. Поэтому watchdog отдельно следит за
ростом `frame` в progress. Дополнительно stderr FFmpeg непрерывно дренируется отдельным
потоком. Этот поток не вызывает `root.after()` и не трогает Tkinter: при
`DXGI_ERROR_ACCESS_LOST` он передаёт неизменяемый сигнал через ограниченную очередь.

Главный Tk-поток сверяет session/segment/process generation/PID, ждёт возврата входного
desktop `Default` и только после этого запускает штатный rollover сегмента. Результат
фонового stop-worker также возвращается через очередь, которую опрашивает Tk-поток.
Устаревший сигнал не может перезапустить новую запись.

Если ddagrab не дал первый кадр за 12 секунд или счётчик не менялся 6 секунд без
явного DXGI-маркера, остаётся резервный progress-watchdog. После трёх последовательных
неудачных восстановлений обычный путь остановки сохраняет доступные сегменты. Счётчик
попыток сбрасывается после трёх секунд здорового нового сегмента, поэтому отдельные
переходы `Ctrl+Alt+Delete` в длинной записи не суммируются как один бесконечный сбой.

## Правильная остановка

Живой фильтр не должен генерировать бесконечный хвост после EOF: `tpad:stop=-1`
в v25 мешал `q` завершить FFmpeg и приводил к принудительному завершению через
12 секунд. Особенно короткий fragmented MP4 мог остаться размером 28 байт без
`moov`. Увеличение timeout не исправляет эту причину. В v26 конечный stop-frame
создаётся из закрытого файла в потоке финализации; `q` снова завершает захват.

Остановка программы во время записи не должна мгновенно убивать FFmpeg и оставлять обычное имя повреждённого MP4.

`LifecycleMixin.exit_app()`:

- откладывает выход при старте/паузе/finalize;
- сначала сохраняет активную запись;
- останавливает аудиометры;
- закрывает overlay и webcam;
- удаляет hotkeys;
- завершает процессы;
- останавливает tray;
- уничтожает root.

Не обходи этот путь через прямой `root.destroy()`.

## Долгие операции

В фоновом потоке должны выполняться:

- запуск/остановка тяжёлого FFmpeg;
- merge/finalize;
- ffprobe больших файлов;
- анализ кадров;
- экспорт GIF;
- обрезка;
- `taskkill` и ожидание процессов;
- тяжёлое сканирование логов.

GUI должен обновлять статус и блокировать конфликтующие кнопки.

## Тайм-ауты

Для subprocess обязательно выбирать разумный тайм-аут по типу операции:

- probe устройств: секунды;
- ffprobe: десятки секунд;
- завершение процесса: 0.5–3 секунды с escalation;
- merge/encode: минуты;
- длинный экспорт: до десятков минут, но не бесконечно.

После timeout:

1. записать контекст;
2. завершить дерево процессов;
3. сохранить stderr;
4. не удалять полезные temp-файлы до диагностики.

## Проверка после изменений потоков

`launch_checked_ffmpeg_segment()` отвечает за процесс с момента его создания.
Ошибка запуска читателя stdout/stderr или сборщика нагрузки завершает этот FFmpeg,
отзывает его progress-токен и освобождает каналы до резервной попытки захвата.
Если завершение процесса не подтверждено, резервный и повторный запуск блокируются,
а процесс остаётся зарегистрированным для завершения при выходе.

Перед запуском потока сохранения `stop_recording()` фиксирует признак HEVC
в обычном поле `recording_save_hevc`. Сборка одного сегмента и склейка MP4/MOV
используют это поле, не обращаясь к `encoder_var` из фонового потока.

- GUI реагирует во время запуска и сохранения;
- двойной клик Start не создаёт второй процесс;
- Stop во время запуска обрабатывается безопасно;
- Exit во время записи сначала сохраняет файл;
- pause/resume не запускаются параллельно;
- после полного выхода нет лишних FFmpeg;
- traceback фонового потока попадает в логи.

v82: managed Popen returns the owned process independently of optional logging; failure preserves the original spawn error. unregister_child_process retains live or unconfirmed children and metadata. No extra GUI operations, no lock held around poll/logging, no change to atomic shutdown admission. A caller that loses its local reference can still leave an owned child for global shutdown; caller-specific recovery is separate.

v83: managed-run cleanup keeps primary outcome independent of ordinary secondary exceptions, attempts each stream after confirmed exit, and leaves unconfirmed child ownership intact. Shutdown sweeps continue across one failed child or logger. PID fallback requires a fresh live observation; this does not remove PID reuse race. No new GUI waits or physical capture commands.

v84: capability GUI cache misses use existing background preflight. Unknown result (nonzero/exception/unrecognized listing) is not cached; recognized positive/negative result is cached after cooperative stop checks. No change to physical capture/audio paths or atomic shutdown admission.

v85: auto-stop is one-shot per scheduled handle and generation, including transition-pending delivery. Recheck state after status trace. Countdown checks cancellation before creation and between Tk updates and releases the local Toplevel in finally, with best-effort hide on native destroy failure. Synchronous countdown remains; no physical capture change.

v86: screenshot delivery is token/phase gated; pending image ownership protected by lock, shutdown cancels pending publication, GUI polls fallback after queue error. No Tk calls in worker.

v87: dedupe commits only with queue acceptance; no GUI access under callback lock. Capture result reservation can retry on publication failure. Recovery timer cancellation invalidates generation.

v88: single GUI-owned poll token, claim-before-dispatch, manual invalidation, one bounded schedule retry, no worker Tk access.

v89: independent screenshot joins and best-effort shutdown diagnostics; status failure does not force synchronous cleanup; actual thread start failure retains existing fallback and existing native ownership.

v90: cleanup completion Event is unchanged; GUI-only one-shot completion polling and bounded retry, no worker Tk access, no duplicate cleanup launch.

v91: GUI-owned pause retry token and bounded scheduling retry; no new worker or change to recording ownership.

v92: GUI-only finalization guard and one-shot idle callback; no new worker or change to media publication or process ownership.

v93: optional diagnostic failures cannot abort the save transaction or the final GUI delivery attempt. Existing worker Tk scheduling is separate debt; no new Tk calls.

v94: stop worker publishes overlay/finished phase results using a GUI-created token; no direct worker root.after for those phases. The GUI poll alone applies results and checks fallback; bounded FIFO limit and delay unchanged.

v95: GUI stop launch uses per-attempt entry/revocation gate under existing delivery lock; at most two attempts and no synchronous fallback. Entered worker owns handle, revoked target cannot run media operations. Restore only prior snapshot and UI if no worker entered.

v96: pause worker publishes result through PauseResultEvent and GUI-owned _PauseDelivery. Existing GUI poll applies one-shot completion or fallback; worker no longer calls root.after for pause completion. Existing segment closure and duration commit unchanged.

v97: pause launch uses a per-attempt entry/revocation gate under the v96 delivery lock. Two bounded attempts, no synchronous fallback; rollback only before worker entry, then preserve deferred stop intent.

v98: GUI resume claims transition before feedback, preserves start_new_segment ownership, commits flags before deferred stop and rechecks session before feedback. No extra startup attempt.

v99: GUI restart completion isolates failure diagnostics from salvage, checks session and generation around feedback, and commits flags before deferred stop. Existing worker launch and poll transport unchanged.

v100: initial restart poll precedes worker launch; at most two attempts, entry/revocation lock; total pre-entry failure invokes existing salvage.

v101: recurring restart poll callbacks carry one-shot authorization, session/generation/queue and handle identity; schedule retries once.

v102: restart worker retries result publication only (at most three puts), not media close or duration commit; optional logger failure cannot erase primary error.

v103: restart worker publishes an owned one-shot result after bounded queue retry, common GUI pump fallback, no extra media calls or worker Tk.
