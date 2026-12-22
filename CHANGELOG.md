# История изменений

## Unreleased

### 2026-12-22T18:34:15+03:00 - ZeTer Screen Recorder v108

Build 2026-12-22-recording-recovery-v108.

- [Сохранение и восстановление](Docs/contracts/recording.md) проверяют читаемые части оборванных MP4/MKV. Повреждение отмечается в результате. Исходные фрагменты при предупреждении остаются на диске. Фрагменты временного MP4 записываются с интервалом до секунды.
- Если уже восстановленный результат и его источники не менялись, программа пропускает повторное предложение. Для временных блокировок при выдаче готового файла добавлены [ограниченные повторы](Docs/contracts/processes.md). При сборке повторно используются сведения о потоках неизменённого файла.
- [Остановка звука](Docs/contracts/audio.md) согласована с остановкой видео. Позднее включение микрофона перед штатной остановкой учитывается отдельно. При восстановлении короткой дорожки проверяется её реальная длина до дополнения тишиной.
- При сбое DDA ReleaseFrame на старте программа может перейти на резервный захват, если нет записанных данных. После сохранения анализ кадров замечает повторы и при непрерывном движении. Настройки FPS и фильтры захвата сохранены.

Прошли все 70 этапов проверки с параметрами --full --nvenc --gui-smoke, включая [проверки v108](tests/verify_recovery_v108.py). На тестовом видеоряде при переключении источников совпали по 154 кадра и семь участков звука в сохранённом и восстановленном файлах. Плавность реального захвата 60/90 FPS, физические устройства, полноэкранные игры и EXE не проверены.

### 2026-12-22T14:48:01+03:00 - ZeTer Screen Recorder v107

Build 2026-12-22-recorder-ui-v107.

- В [главном окне](Docs/contracts/ui.md) можно выбрать монитор на схеме, увидеть границы области, сменить профиль и папку. Добавлены светлая, тёмная и системная темы, быстрые профили «Игры», «Уроки» и «Презентации». Уведомления плавно исчезают в режиме ожидания.
- «Проба 5 с» сохраняет короткое видео в выбранную папку. Паузы исключаются из отсчёта. Настройка автоостановки обычной записи сохраняется.
- Микрофон и звук компьютера можно переключать по отдельности во время записи в главном окне и на компактной панели. Шкалы с процентами используют записываемый сигнал. Если источник недоступен, панель предупреждает об этом и подстраивает ширину под статус.
- В [истории](Docs/contracts/history.md) карточка файла и действия следуют за выделением. Миниатюры видимых записей с локального диска загружаются по одной с пониженным приоритетом. При запуске записи загрузка отменяется. Схема мониторов не требует дополнительного захвата экрана.

Прошли все 69 этапов проверки с параметрами --full --nvenc --gui-smoke, включая [проверки v107](tests/verify_dashboard_v107.py). В отдельной пятисекундной пробе с тестовым видеорядом 160 × 96 при 60 кадрах/с совпали все 300 кадров по порядку и шесть участков звука с переключением обоих источников. Плавность захвата реального рабочего стола, физические устройства и EXE не проверены.

### 2026-12-22T13:55:11+03:00 - ZeTer Screen Recorder v106

Build 2026-12-22-live-audio-v106.

- В главном окне и на плавающей панели можно независимо включать и выключать микрофон и звук компьютера во время записи. В паузе переключатели задают состояние после продолжения. Списки устройств остаются заблокированными до остановки.
- Полоски и проценты показывают уровень записываемого сигнала. Отключённый источник даёт тишину. При повторном включении программа отсекает старые отсчёты из буфера.
- При первом включении источник открывается отдельно от видеозахвата. После выключения он может оставаться открытым до паузы или остановки. Временный WAV при 48 кГц занимает около 691 МБ в час на каждый открытый источник.
- При сохранении и восстановлении участки с разными наборами звука сводятся по времени первого видеокадра. Для MP4 видео копируется без повторного кодирования.

Прошли все 68 этапов `scripts/check_project.py --full --nvenc --gui-smoke`. В [проверке звука](tests/verify_live_audio_v106.py) совпали 154 кадра и семь участков с тестовыми тонами в каждом из двух файлов. Дополнительная проверка с подачей видео и звука в реальном времени при 60 кадрах/с подтвердила 354 кадра в исходном порядке после паузы и сохранения. Реальный рабочий стол, физические устройства и EXE не проверены.

### 2026-12-22T13:25:42+03:00 - ZeTer Screen Recorder v105

Build 2026-12-22-capture-stability-v105.

**Запись**

1. Резервный захват GDI проверяет продвижение видеокадров даже при продолжающемся звуке. Число попыток восстановления ограничено.
2. При окончательном обрыве системного звука индикатор предупреждает пользователя во время записи. Доступное видео остаётся в работе.
3. Ошибка файла журнала не останавливает чтение stderr FFmpeg, смешивание звука и сборку.
4. Устранено пересечение предварительного захвата с основной записью. При отставании FFmpeg откладываются дополнительные опросы нагрузки. Отчёт различает замедление и отсутствие новых кадров. Причина отставания 14 декабря не установлена.

**Сохранение**

5. Обрыв микрофона определяется до подмешивания системной дорожки и добавления тишины.
6. Отсутствие выбранного звука отражается в предупреждении. Исходные сегменты остаются доступными.
7. Пересборка повреждённого контейнера сохраняет параметры восстановления DXGI и связь с системным звуком.
8. Пока завершение записывающего процесса не подтверждено, сборка и новый запуск блокируются.
9. Для одного MP4 с небольшим избытком AAC-LC доступно копирование потоков без перекодирования. Если проверка не пройдена, используется прежнее выравнивание исходника.

**Отклик интерфейса**

10. Создание FFmpeg и проверка запуска выполняются в фоне при начале, продолжении и автоматическом восстановлении.
11. Медленные диагностические запросы вынесены из потока окна.
12. Окно настроек получает свободное место и оценку длительности из одного фонового запроса. Ответ для старой папки отбрасывается.
13. Индикаторы показывают последние значения текущего поколения. Одинаковые показания таймера не вызывают перерисовку.
14. Успешная сессия очищается в фоне по списку проверенных файлов. При предупреждении или сбое исходники остаются на диске.

Проверено 67 из 67 этапов `scripts/check_project.py --full --nvenc --gui-smoke`, включая 18 тестов [v105](tests/verify_capture_v105.py). На тестовой записи с двумя сценами и двумя тонами проверены пауза, продолжение и немедленная остановка. Исходные настройки качества, фильтры, частота кадров и битрейт сохранены. Реальные рабочий стол, устройства и EXE не проверялись.

### 2026-12-02T19:56:36+03:00 - ZeTer Screen Recorder v104

Build 2026-12-02-about-branding-v104.
- Changed: новое название в главном окне, трее и текстах диагностики.
- Changed: файл запуска `ZeTer Screen Recorder.py`, пути автозапуска и имя будущей сборки Windows.
- Added: отдельная вкладка «О программе» с версией, контактами и социальными сетями разработчика.

### 2026-12-02 - Automatic restart delivery ownership v103

Build 2026-12-02-restart-delivery-v103.
- Preserve worker completion in a one-shot token bound to GUI thread, generation, session and queue identity, even when all bounded queue publication attempts fail.
- Common GUI pump delivers pending restart completion if the specialized recurring poll cannot be scheduled; retire ownership before cancellation and reject stale/foreign claims.
- No media retry, no worker-side Tk, no changes to protected capture algorithms, recording_session, MRO or architecture contract.
- 3 RED -> GREEN; 15 targeted tests, 150 repeats, 455 neighboring, clean hidden Tk 6/6 and full 66/66 PASS twice.
- Acceptance: 985 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v103-build-piuosdas/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Automatic restart worker publication retry v102

Build 2026-12-02-restart-worker-v102.
- Preserve primary close/commit error before optional diagnostics.
- Bound result publication retry to three attempts; tolerate full/empty race and transient eviction or enqueue rejection.
- Do not retry media close, commit or start; GUI completion remains v101-gated.
- Preserve previous tests byte-for-byte; only _automatic_segment_restart_worker changed in production logic.
- 9 RED -> GREEN; 12 targeted tests, 120 repeated executions, 443 neighboring tests, hidden Tk restart worker 5/5, full 65/65 PASS twice.
- Acceptance: 970 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v102-build-0ipuamrz/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Automatic restart recurring poll ownership v101

Build 2026-12-02-restart-poll-v101.
- Gate recurring poll on generation, session, queue and live transition.
- Authorize only successfully scheduled callbacks; suppress duplicates and stale delivery, retry transient scheduling once.
- Preserve a selected result on queue read failure and deferred intent on total scheduling failure.
- Preserve previous tests byte-for-byte; only _poll_automatic_segment_restart_result changed in production logic.
- 13 RED -> GREEN; 16 targeted tests, 160 repeated executions, 427 neighboring tests, hidden Tk restart poll 4/4, full 64/64 PASS twice.
- Acceptance: 958 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v101-build-m8i5auan/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Automatic restart launch transaction v100

Build 2026-12-02-restart-launch-v100.
- Register initial GUI result poll before worker launch; bound launch attempts and suppress revoked late entry.
- Route total pre-entry failure into existing salvage; isolate optional diagnostic and control failures.
- Preserve all previous tests byte-for-byte; only request_automatic_segment_restart changed in production logic.
- 18 RED -> GREEN; 21 targeted tests, 210 repeated executions, 427 neighboring tests, hidden Tk restart launch 4/4, full 63/63 PASS twice.
- Acceptance: 942 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v100-build-htli6r2v/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Automatic segment restart completion v99

Build 2026-12-02-restart-completion-v99.
- Preserve available-segment salvage despite diagnostic, problem-log and primary startup logger failure.
- Commit flags before deferred stop/auto-stop/exit; isolate optional feedback and prevent recursive/stale completion from overwriting current session.
- Preserve media/process ownership and prior tests byte-for-byte; only _finish_automatic_segment_restart changed in production logic.
- 17 RED -> GREEN; 22 targeted tests, 220 repeated executions, 406 neighboring tests, hidden Tk restart completion 4/4, full 62/62 PASS twice.
- Acceptance: 921 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v99-build-n48ikigh/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Resume transition completion v98

Build 2026-12-02-resume-transition-v98.
- Preserve deferred Stop, auto-stop and save-before-exit intent on both resume success and failure.
- Claim transition before optional feedback; reject reentry and stale session completion, preserve primary startup error, restore controls.
- Preserve startup/media process ownership and all previous tests byte-for-byte; only resume_recording changed in production logic.
- 18 RED -> GREEN; 22 targeted tests, 220 repeated executions, 384 neighboring tests, hidden Tk resume transition 4/4, full 61/61 PASS twice.
- Acceptance: 899 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v98-build-ew16ojbl/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Pause worker launch transaction v97

Build 2026-12-02-pause-launch-v97.
- Bound pause-worker launch attempts; arbitrate worker entry versus revocation to prevent duplicate segment closure.
- Restore recording state and prior handle when no worker entered, preserve timers, and deliver pending stop/auto-stop/exit intent.
- Isolate optional diagnostic/widget/timer failures. Preserve all prior tests byte-for-byte; only pause_recording changed in production logic.
- 20 RED -> GREEN; 23 targeted tests, 230 repeated executions, 362 neighboring tests, hidden Tk pause launch 4/4, full 60/60 PASS twice.
- Acceptance: 877 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v97-build-x5f6qg5s/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Pause worker GUI handoff v96

Build 2026-12-02-pause-handoff-v96.
- Transfer pause completion through a session-owned one-shot GUI token instead of worker root.after.
- Preserve the result across ordinary queue publication failure, deduplicate replay and reject stale/shutdown callbacks; isolate worker error logging.
- Preserve prior pause completion, duration commit, auto-stop and save/exit behavior. Migrate one old fixture to explicit GUI delivery without changing its assertions.
- 12 RED -> GREEN; 15 targeted tests, 150 repeated executions, 339 neighboring tests, hidden Tk pause handoff 4/4, full 59/59 PASS twice.
- Acceptance: 854 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v96-build-4ttosy8r/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Recording stop launch v95

Build 2026-12-02-stop-launch-v95.
- Bound save-worker launch attempts; arbitrate worker entry versus revocation to prevent duplicate media work even if start raises after entry.
- Preserve recording/paused state, process, segments, save snapshot and exit intent when no worker entered; restore GUI for explicit retry.
- Isolate optional diagnostic, widget and timer failures; preserve pending timers until accepted launch, do not restart a consumed auto-stop or an initiating watchdog.
- 22 RED -> GREEN; 25 targeted tests, 250 repeated executions, 321 neighboring tests, hidden Tk stop launch 3/3, full 58/58 PASS twice.
- Acceptance: 839 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v95-build-2sc44b6e/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Recording stop worker GUI handoff v94

Build 2026-12-02-worker-handoff-v94.
- Transfer overlay stop and terminal save result through session-owned one-shot GUI delivery instead of worker root.after.
- Preserve result on ordinary queue publication failure, deduplicate replay and reject stale/shutdown callbacks; isolate overlay errors.
- Preserve all prior test methods and assertion ASTs while migrating four fixture files to explicit GUI delivery.
- 11 RED -> GREEN; 14 targeted tests, 140 repeated executions, 256 neighboring tests, hidden Tk worker handoff 3/3, full 57/57 PASS twice.
- Acceptance: 814 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v94-build-bsf5rbig/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Recording worker diagnostics v93

Build 2026-12-02-worker-diagnostics-v93.
- Isolate optional diagnostic exceptions around recording stop, timing warnings, publication cleanup, quarantine, and GUI result scheduling.
- Preserve successful atomic publication and genuine validation failures; preserve original segments and candidate on quarantine failure.
- 13 RED -> GREEN; 16 targeted tests, 160 repeated executions, 238 neighboring tests, full 56/56 PASS twice.
- Acceptance: 800 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v93-build-mdcdooac/FINAL_ACCEPTANCE.json.

### 2026-12-02 - Finalization exit handoff v92

Build 2026-12-02-finalize-exit-v92.
- Protect GUI finalization from duplicate/reentrant delivery and optional diagnostic/status failures. Defer real exit requests during completion feedback.
- Recheck exit intent, idle state and session ownership; one-shot after_idle registration, bounded retry, failed registration invalidation and no early delivery.
- 17 RED -> GREEN; 20 targeted tests, 200 repeated executions, 239 neighboring tests, hidden Tk finalization exit smoke PASS, full 55/55 PASS twice.
- Acceptance: 784 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v92-build-fs22i064/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Pause-transition exit lifecycle v91

Сборка 2026-12-02-pause-exit-v91.
- Deferred pause-transition exit owns a one-shot retry token. Invalidate before cancel; consumed or stale callbacks cannot repeat stop or schedule another chain.
- Recheck transition after status and scheduling; bounded retry, diagnostic isolation and reentry guard preserve the original save-before-exit contract. Manual exit retires old timer before ordinary stop/exit.
- 14 RED -> GREEN; 17 targeted tests, 170 repeated executions, 219 neighboring tests, hidden Tk pause exit smoke PASS, full 54/54 PASS twice.
- Приёмка: 764 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v91-build-9uyjmxop/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Shutdown poll lifecycle v90

Сборка 2026-12-02-shutdown-poll-v90.
- GUI completion poll uses one-shot tokens, bounded scheduling retry and a claim-before-destroy gate. Duplicate, stale and reentrant callbacks cannot create another poll chain or destroy twice.
- Worker only sets its existing completion Event; explicit GUI-side exit calls can recover a stranded completion poll, never start another worker. Ordinary Tk failures are reported best effort; a completed worker can finish immediately after a failed schedule.
- 10 RED -> GREEN; 15 targeted tests, 150 repeated executions, 202 neighboring tests, hidden Tk completion smoke PASS, full 53/53 PASS twice.
- Приёмка: 747 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v90-build-7px1vcrp/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Shutdown cleanup v89

Сборка 2026-12-02-shutdown-cleanup-v89.
- Idle exit claims shutdown before optional diagnostics; deferred recording exit rejects reentry and rechecks state before stopping. Failed stop remains retryable and does not force exit.
- Diagnostic failure and independent cancellation/cleanup failure cannot block later owned cleanup steps; screenshot joins and frozen-image release are independent.
- Status update failure no longer moves background cleanup onto GUI; actual worker-start failure retains the existing synchronous fallback.
- 20 RED -> GREEN; 24 targeted tests, 240 repeated executions, 187 neighboring tests, full 52/52 PASS twice.
- Приёмка: 732 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v89-build-re07g5gi/FINAL_ACCEPTANCE.json.

### 2026-12-02 — GUI poll lifecycle v88

Сборка 2026-12-02-gui-poll-lifecycle-v88.
- GUI owns a one-shot poll token; manual calls cancel and invalidate the old timer, consumed/stale callbacks cannot create another chain, nested entry cannot reorder FIFO dispatch.
- Poll scheduling retries once after an ordinary Tk.after failure; stale callbacks registered before a raised exception cannot claim a later retry. Shutdown invalidates the timer before other cleanup and rechecks state between GUI stages.
- 12 RED -> GREEN; 15 targeted tests, 150 repeated executions, 116 neighboring tests, hidden Tk poll PASS, full 51/51 PASS twice.
- Приёмка: 708 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v88-build-lnbwxy2f/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Hotkey delivery v87

Сборка 2026-12-02-hotkey-delivery-v87.
- Backend dedupe commits after successful queue insertion under the existing lock; diagnostics occur outside lock. Record/pause status cannot prevent action; state rechecked before delivery.
- Temporary capture owns hook before feedback, failed result publication permits retry in same generation, unhook failure retains handle, validation and feedback errors do not strand old registration.
- Raw inputs read before release, normalization after successful independent release. Startup recovery jobs are generation-gated and consumed once, each schedule failure isolated.
- 22 RED -> GREEN; 26 targeted tests, 260 repeated executions, 101 neighboring tests, full 50/50 PASS twice. Initial candidate rejected by v65 regression; unchanged v65 test passed in revised candidate.\n- Приёмка: 693 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v87-build-jrojwe8_/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Screenshot lifecycle v86

Сборка 2026-12-02-screenshot-lifecycle-v86.
- Screenshot request phases and token gate stale callbacks, duplicate results and reentry during completion. Ownership transfers once; shutdown cancels undelivered image.
- Snapshot/copy outcome survives optional diagnostics and GUI failures; a per-request pending result provides fallback when queue publication fails. Selector terminal callback preserves original error.
- 31 RED -> GREEN; 33 targeted tests, 330 repeated executions, full 49/49 PASS twice. Synthetic PIL and mocked native capture/clipboard.\n- Приёмка: 667 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v86-build-jb0c0ypy/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Timer lifecycle v85

Сборка 2026-12-02-timer-lifecycle-v85.
- Auto-stop timer callback consumes scheduled ownership once, rejects stale generation and shutdown, and rechecks after synchronous Tk status traces. Pending transition delivery remains one-shot. Failed scheduling/cancel diagnostics are best effort; stale returned handle is cancelled.
- Countdown guards cancellation before creation, after layout and each update; cleanup in finally, best-effort withdraw if destruction fails. Existing synchronous countdown duration, visual styling, and optional nature unchanged.
- 14 original RED + 4 additional RED -> GREEN; 36 targeted tests, 360 repeated executions, neighboring suites 112/112 PASS, full 48/48 PASS twice. Four isolated real hidden Tk scenarios; no capture/hardware changes.
- Приёмка: 634 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v85-build-lk71718w/FINAL_ACCEPTANCE.json.

### 2026-12-02 — FFmpeg capability cache v84

Сборка 2026-12-02-capability-cache-v84.
- Exact encoder/filter/input-device and typed AVOption listing recognition; reject output-only devices, mismatched encoder help and nonzero or unrecognized output. Unknown results return False without negative cache; recognized successful negative results still cached.
- Shared capability probe retains GUI nonblocking policy and checks cooperative shutdown before probing and publishing. Optional diagnostic failures do not change probe outcome.
- Existing explicit encoder fallback preference, capture backend policy, audio fallback, preflight version-cache policy and recording commands unchanged.
- 12 original RED + 7 additional RED -> GREEN; 33 targeted tests, 330 repeated executions, neighboring suites 141/141 PASS, full 47/47 PASS twice. Real FFmpeg introspection only; hardware NOT_VERIFIED.
- Приёмка: 598 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v84-build-sb_pmw7j/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Managed process cleanup v83

Сборка 2026-12-02-process-cleanup-v83.
- _run_owned_process: primary CompletedProcess/exception is independent of secondary terminate/poll/unregister/pipe-close exceptions; each stream close attempted separately after observed exit.
- register_child_process, force_shutdown_child_processes, terminate_process_tree: optional diagnostics do not interrupt late registration or sweep of remaining children. Live/unknown children retain registry ownership.
- Recheck poll before PID-based taskkill fallback; skip PID-based command if child already exited or liveness unknown. Existing timeout/kill/registry scope unchanged, not an atomic PID identity guarantee.
- 9 original RED + 3 fallback RED -> GREEN; 25 targeted tests, 250 repeated executions, neighboring suites 131/131 PASS, full 46/46 PASS twice. Real bounded synthetic children plus injected failure paths; hardware NOT_VERIFIED.
- Приёмка: 565 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v83-build-qi_2tu8p/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Managed Popen ownership v82

Сборка 2026-12-02-managed-popen-v82.
- start_managed_process: optional diagnostics and formatting isolated from the real spawn and handle delivery. Original spawn exceptions preserved, independent logging attempts, metadata/kwargs/expected_returncodes contract retained.
- unregister_child_process: only confirmed exit removes child and metadata; live/unknown poll retains registry ownership; failed registry/log callbacks do not replace the primary result. Finish event is best effort after removal.
- _spawn_owned_process, registry lock, process shutdown gate, managed run, commands and physical capture/audio/MRO unchanged.
- 8 original RED + 3 registry RED -> GREEN; 29 targeted tests, 290 repeated executions, neighboring suites 136/136 PASS, full 45/45 PASS twice. Real bounded synthetic children plus injected failure paths; hardware NOT_VERIFIED.
- Приёмка: 540 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v82-build-2mnmgqqe/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Preflight resilience v81

Сборка 2026-12-02-preflight-resilience-v81.
- Независимая проверка FFmpeg version, H.264/HEVC, encoder options, ddagrab warmup и WASAPI; обе проверки encoder перед options, stop gates при завершении приложения.
- Отказ Thread constructor/start и optional logger оставляет retryable preflight. Поздний результат -version после замеченного shutdown не переписывает cache.
- run_managed_process: best-effort диагностические события до и после _run_owned_process; отдельные журналы, сохранение исходного CompletedProcess/исключения. Реестр, kwargs, expected_returncodes и команды не изменены.
- При отказе одного тома проверяется другой, известное low space требует решения пользователя; недоступная output folder блокирует старт независимо от logger. Неизвестная ёмкость без известного low space остаётся fail-open, с диагностикой.
- 9 исходных RED + 11 дополнительных RED -> GREEN; 46 tests; 10 x 46 повторов PASS; соседние тесты 121/121; full 44/44 PASS twice. DXcam выключен, physical capture/audio/MRO unchanged.
- Приёмка: 511 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v81-build-f06pf7ry/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Problem log deletion safety v80

Сборка 2026-12-02-problem-log-deletion-v80.
- Сохраняются текущая папка записи, активные diagnostic_log_paths, их родительские объекты и указатель при активной диагностике. Cleanup откладывается при известном работающем post-save worker.
- Проверки lstat корня и его предков, reparse points, containment, дерева и identity/size/mtime до удаления; несоответствие сохраняет объект. Не абсолютная защита TOCTOU.
- Классификация 04, legacy/current summary и JSONL до EOF, WARN/ERROR/CRITICAL/FATAL; при неизвестной классификации сохраняем объект, если разные политики хранения требуют классификации.
- Ссылки успешной сессии освобождаются только после подтверждённого отсутствия папки; частичный отказ сохраняет owner, refresh/diagnostics не меняют факт удаления.
- 7 RED -> GREEN, 32 tests, 10 повторов (320/320 PASS), соседние тесты 89/89, full 43/43 PASS twice. Capture/audio/MRO/schema unchanged.
- Приёмка: 465 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v80-build-65pf8qe9/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Problem log lifecycle v79

Сборка 2026-12-02-problem-log-lifecycle-v79.
- Размер: токен операции, rollback pending при ошибке Tk/Thread, устаревшие результаты игнорируются; ошибка worker доставляется как total=None.
- Очистка: constructor/start защищены, diagnostics best-effort, refresh не блокирует предупреждение о сбое, повторные запросы и shutdown проверяются.
- 6 RED -> GREEN, 28 tests, 10 повторов (280/280 PASS), 500 циклов на прогон. Full 42/42 PASS twice. Алгоритм удаления файлов, запись и звук не изменены.
- Приёмка: 433 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v79-build-4r7k6j2u/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Annotation toolbar lifecycle v78

Сборка 2026-12-02-toolbar-lifecycle-v78.

- Отложенные Start/Pause/Stop привязаны к текущему owner, recording_session_id и состоянию сессии. Один pending request, claim-before-delivery, повторные/stale callbacks игнорируются. Stop может вытеснить pending Pause, а native App stop сохраняет поддержку переходов.
- Stop сразу деактивирует карандаш и прерывает штрих, отменяет pending layer show, скрывает оба окна до after(0). Ошибка scheduler/diagnostics не должна вернуть перехват; восстановление controls, повторная команда разрешена. Failed native release остаётся у владельца.
- Autohide generation инвалидируется до отмены job, при hover/drag/pin/hide/destroy; устаревшие callbacks не сбрасывают новый job.
- Clear завершает штрих даже при отказе Canvas или diagnostics; ошибка сообщается, pen mode сохраняется.
- 6 RED -> GREEN, 29 tests, 10 повторов (290/290 PASS), 500 циклов stale/current action+hide на прогон; реальный isolated offscreen Tk stop fixture, actual recording mocked. Capture/audio/MRO unchanged.

- Приёмка: full regression 41/41 PASS twice, 405 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Evidence: work/v78-build-i5_fqprw/FINAL_ACCEPTANCE.json.

### 2026-12-02 — Annotation geometry v77

Сборка 2026-12-02-annotation-geometry-v77.

- Drawing overlay и mouse blocker используют один virtual-desktop rect; абсолютное размещение Tk с отрицательными координатами; Canvas получает локальные координаты.
- Перехватчик остаётся скрытым, пока Canvas не отображён с правильной геометрией. Bounded GUI retry, generation/token guards, отмена при hide/destroy/смене геометрии, fail closed при timeout или отказе alpha.
- При отказе transparency/withdraw/destroy сохраняется владение неосвобождённым окном; повторная активация не создаёт дубликат до cleanup.
- Пересечение отрезка с cached toolbar rect разрывает линию, включая касание границы; изменение origin перебазирует рисунок при повторной активации.
- 6 RED → GREEN, 23 tests, 10 повторов (230/230 PASS), synthetic stroke stress 500 cycles, real isolated Tk geometry/stroke fixture; physical multi-monitor/DPI and hooks NOT_VERIFIED. Full regression 40/40 PASS, 376 unittest; frozen GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact.

### 2026-12-02 — Annotation ownership v76

Сборка 2026-12-02-annotation-ownership-v76.

- App публикует владельца AnnotationOverlay до создания Tk окон; partial startup failure идёт через cleanup. Shutdown gate, failed destroy retains owner for retry, no second owner until release confirmed.
- Escape callback передаёт AnnotationEscapeEvent с identity и generation карандаша; stale/inactive/destroyed events игнорируются при enqueue и GUI delivery. Legacy string route сохраняется.
- Destroy инвалидирует generation, пытается withdraw и destroy каждого окна независимо, сохраняет failed handles, освобождает Escape hook только после success; ошибки диагностики не мешают cleanup.
- Владение Tk write traces: trace handles сохраняются при failed removal, повторная очистка; удаляются только собственные ссылки extra_audio_combos. Реальный Tk fixture без hooks.
- 16 tests, 15 RED на v75; full regression 39/39 PASS, 353 unittest; 10 x 16 repeat checks PASS; queue stress 100 cycles/2000 events PASS; frozen general/settings GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Stable capture/audio unchanged.

### 2026-12-01 — UI edges v75

Сборка 2026-12-01-ui-edges-v75.

- Webcam FFmpeg: публикация результата конвертации атомарна относительно timeout, после timeout stale frame/status не публикуются. Отдельное владение stdout до подтверждения close даже после exit; ошибка close диагностируется владельцем, включая позднее завершение reader и отказ Thread.start.
- Annotation overlay: кэш hit test под lock, полуоткрытые bounds исключают пустые rect и правую/нижнюю границы; при попадании в control прерывается сегмент линии. Не рисовать мост при выходе из control.
- Destroy: отмена settle job, сброс cached rect, запрет устаревших layout/hide/periodic callbacks и webcam toggle старого владельца, включая reentrant destroy.
- Reset after recording: clear/hide/show/update независимы от отказов друг друга и logger; hide пытается withdraw обоих окон даже при отказе первого.
- 16 целевых тестов (14 RED на v74), 27 соседних webcam tests PASS. Full regression 38/38 PASS, 337 unittest; 10 x 16 repeat checks PASS; source webcam GUI fixture 7/7, frozen general/settings GUI 10/10; 60 embedded sources and FFmpeg/FFprobe exact. Capture/audio unchanged.

### 2026-12-01 — Webcam ownership v74

Сборка 2026-12-01-webcam-ownership-v74.

- Tk selection snapshot и bounded frame/status queues; GUI-only polling, отмена без native release/join в GUI.
- Блок повторного открытия при живом worker/неосвобождённом ресурсе; stale callbacks настроек не переключают новое окно.
- Ограничены подряд неудачные чтения OpenCV; ошибки conversion не публикуют неверные кадры. FFmpeg preview: отдельный reader, timeout, stop/cleanup, short frame/EOF не считаются успехом.
- 27 целевых проверок, первоначальные 10 RED -> GREEN. Реальный synthetic Python child для заблокированного stdout; native camera, hotplug и реальный драйвер NOT_VERIFIED.
- Стабильный захват и аудио не изменены. Полная регрессия 37/37 PASS, 321 unittest; GUI EXE 10/10, реальный изолированный Tk webcam fixture 7/7. 60 embedded sources и FFmpeg/FFprobe exact. Физические устройства NOT_VERIFIED.

### 2026-12-01 — Diagnostic jobs v73

Сборка 2026-12-01-diagnostic-jobs-v73.

- Отдельный bounded rawvideo reader (очередь 4 кадра), cooperative cancel/timeout при чтении и ожидании FFmpeg; при отказе terminate ownership остаётся в managed registry, не блокировать worker на close.
- Post-save worker: terminal status при cancel/start/analysis failure, busy не снимается запросом отмены; stale worker не снимает busy новой задачи. Detached decode сохраняет команду/stderr в собственном отчёте, не пишет в текущий 02.
- Атомарные post-diagnostic reports без воссоздания удалённых папок; независимые попытки записи, ошибки отражаются в primary report и frozen events, не объявляются success.
- 22 новых tests, 9 подтверждённых RED, 12 повторных таймаутов реальных синтетических дочерних процессов. Захват и аудио не изменены.

### 2026-12-01 — Diagnostic integrity v72

Сборка 2026-12-01-diagnostic-integrity-v72.

- Фоновый visual-анализ использует только переданные пути и FPS/тайминг своей сессии, не пишет в отчёты новой записи.
- Пустой и усечённый rawvideo больше не получают status ok; исходный ненулевой exit FFmpeg сохраняется при сбое optional log. Ошибка логирования фиксируется в результате.
- Отсутствующие PTS/DTS, dup/drop и progress не считаются положительными доказательствами. Предварительная отмена не запускает декодер.
- 12 целевых synthetic tests, 8 RED; 25 смен путей сессии. Стабильный захват и аудио не изменены.

### 2026-12-01 — Hotkey ownership v71

Сборка 2026-12-01-hotkey-ownership-v71.

- hotkey_lifecycle.py: независимое освобождение owned keyboard handles и best-effort диагностика; отказ logger не теряет handle и не останавливает release остальных.
- Запрет callback при снятии регистрации; после shutdown не запускать новые регистрации/временный hook. Устаревший callback или queued result выбора клавиши проверяется по отдельному generation.
- Native RegisterHotKey: отмена до регистрации, безопасная диагностика в message loop, timeout не становится success от late result, живой незавершённый native thread блокирует fallback.
- 16 целевых тестов (10 RED), mock WinAPI без регистрации реальных hooks. Стабильный захват и аудио не изменены.

### 2026-12-01 — Refresh safety v70

Сборка 2026-12-01-refresh-safety-v70.

- History refresh переведён на background_jobs: отдельная очередь на задачу, отмена при shutdown, release-before-delivery для coalesced generation restart. Ошибки scheduler и hint не блокируют дальнейшее обновление.
- Device refresh сохраняет pending/notice после отказа Thread.start, retry не чаще секунды через существующий GUI pump. Обработка audio/webcam изолирована как в worker, так и в GUI; отказ logger не отменяет completion.
- 13 regression tests, 8 исходных RED. Алгоритмы захвата и аудиозаписи не изменены.

### 2026-12-01 — Background jobs v69

Сборка 2026-12-01-background-jobs-v69.

- Общий GUI-owned job lifecycle для экспорта и FFprobe: начальное планирование до запуска worker, отдельный cancellation token, повторная попытка только после завершения отменённого worker, stale callbacks игнорируются. При закрытии отменяется GUI-доставка; процессы остаются в managed registry.
- Snapshot команды экспорта до worker; cancellation проверяется перед launch, после регистрации процесса, перед валидацией и каждой попыткой публикации без overwrite.
- 11 тестов verify_jobs_v69.py, включая 7 RED→GREEN и проверки гонок отмены/публикации.
- Расширен изолированный реальный GUI smoke: lazy tabs, поиск/переход, отсутствие результатов, lock/readonly, deferred numeric validation и проверка сохранённых настроек.
- Захват/синхронизация/кодеки не изменены.

### 2026-12-01 — Dispatch contracts v68

Сборка 2026-12-01-dispatch-contracts-v68.

- Вынесен независимый bounded GUI dispatcher; прежний mixin-фасад сохранён. Очередь доставляет действия до optional logging, сбои обработчиков и pending refresh не останавливают следующие события, shutdown не принимает старые действия.
- Физические backend callback получают generation регистрации; устаревшие события отбрасываются при enqueue и GUI dispatch. Дедупликация screenshot привязана к поколению.
- Добавлены stress tests очереди, дочерних процессов, реальных FFmpeg exports, отказа fsync и аварийного выхода дочернего Python. Не запускают реальный захват.
- Architecture contract (JSON/AST) и негативные проверки защищают capture, MRO, DXcam kill switch, чистые сервисы и маршруты dispatch.
- Опциональный --gui-smoke в runner с отдельным source-only copy, coverage учитывает только одинаковые относительные пути. Navigator индексирует literal dispatch routes.
- Закреплён наблюдаемый набор runtime/build зависимостей Windows x64/Python 3.13; Python 3.12 оставлен отдельной CI-матрицей.

### 2026-12-01 — Fault paths v67

Сборка 2026-12-01-fault-paths-v67.

- Ошибка записи диагностического лога больше не блокирует регистрацию WAV или очистку невалидного WAV при завершении loopback. Якорь восстановления сохраняется независимо от лога.
- История повторяет неудачную первичную загрузку и запрещает сохранение на основе неудачного чтения; невалидный элемент hidden не заменяет хороший backup.
- Ошибка trim probe доставляется GUI даже при отказе logger.
- Добавлен verify_fault_paths_v67.py и опциональный --coverage с отчётами строк и ветвей; CI настроен на сбор покрытия.

### 2026-12-01 — Data safety v66

Сборка 2026-12-01-data-safety-v66.

- История: резервная копия последнего валидного предыдущего JSON, сохранение повреждённого оригинала при восстановлении, запрет перезаписи неразборчивого JSON без резервной копии. При отказе записи возвращается предыдущее состояние; UI предупреждает.
- Корзина Windows: отдельный адаптер recording_files.py, проверка абсолютного пути, расширения, reparse points и идентичности файла; при отказе нет fallback на unlink.
- Экспорт: отказ Thread.start снимает busy; при неподтверждённом завершении FFmpeg/FFprobe сохраняется владение процессом.
- Новые fault-injection тесты verify_data_safety_v66.py, объединённый запрос task в inspect_project.py.
- Не изменены алгоритмы захвата, синхронизации звука и кодирования.

### 2026-12-01 — Resource safety v65

Сборка 2026-12-01-resource-safety-v65.

- Постоянные/временные keyboard hooks: не забывать handle при отказе освобождения; не регистрировать новые, пока старые не сняты; shutdown продолжает очистку при исключении.
- FFmpeg: ненулевой exit code проверки версии больше не считается успешным; единая функция запуска preflight, ошибка Thread.start логируется и допускает повтор.
- Индикаторы звука: защита generation/registry под lock, сбой запуска одного источника не прерывает запуск другого, сбой dispatch cleanup сохраняет child для повторной попытки.
- Отдельный непрерывный синтетический аппаратный сценарий --continuous в scripts/check_live_recording.py. Не изменены алгоритмы захвата, записи аудио и финализации.
- Восемь целевых regression tests (verify_maintenance_v65.py); контракты и evidence matrix обновлены.


### 2026-12-01 — Desktop audit v64

Сборка 2026-12-01-desktop-audit-v64.

- Четыре подтверждённых error-path дефекта: migration settings, доставка hotkey при ошибке лога, изоляция ошибок shutdown, поздняя регистрация дочернего процесса.
- Четыре обработчика событий выделения области вынесены с AST-идентичными телами; SelectorState TypedDict и независимые mutable collections.
- Изолированный desktop smoke с реальным keyboard-hook и tray, отдельным marker и mutex, проверкой foreground перед отправкой тестовых клавиш, без записи экрана/звука и autorun. Реальные действия записи и скриншота заменены тестовыми endpoints.
- Опциональный scripts/check_live_recording.py для синтетического полноэкранного теста без звука (20–3600 секунд); не запускать без явного согласия на временное окно.
- Ревью критических silent handlers, negative tests, актуализация карты и паспортов. Остальные silent handlers и аппаратные сценарии не помечены автоматически безопасными.


### 2026-12-01 — Сервисы, точный экспорт и отзывчивость v63

Сборка 2026-12-01-services-v63.

- History: сканирование папки и stat в одном worker; GUI generation token, coalescing, игнорирование устаревших результатов, предупреждение о неполном сканировании.
- Export: отдельная точная обрезка H.264/AAC MP4, прежняя быстрая обрезка сохранена.
- Processes: единый атомарный managed Popen registry, таймаут/закрытие, запрет запуска после shutdown gate, сохранение ownership при отказе terminate.
- Diagnostics/UI: чистые frame_analysis и region_geometry helpers, AST-идентичный перенос отрисовки capture_palette; stderr в temp file, явное освобождение ресурсов и логирование отказов отчёта.
- State: immutable RecordingSettingsSnapshot без изменения JSON и источников recording flags.
- Tooling: triage-инвентаризация silent except, новый verify_services_v63.py, opt-in GUI smoke в изолированной копии EXE, сборка без UPX. Исправлен teardown старого теста Tkinter (GC на owner thread).
- Stable: команды захвата, CFR, аудиоконвейер и алгоритм финализации не менялись. Результаты проверок — Docs/TEST_MATRIX.md.


### 2026-12-01 — Аудит v62, контракты и навигация

Сборка 2026-12-01-audit-maintenance-v62.

- Fixed: независимая валидация строк истории; скрытые файлы не возвращаются после refresh/restart. Массив JSON и читаемость старой версией сохранены.
- Fixed: повреждённый усечённый MKV отклоняется; FFprobe сканирует пакеты, проверяются stderr и конечная положительная длительность; первый кадр декодируется строго. Полный decode всех кадров не выполняется.
- Refactor: 15 реализаций анализа, отчётов, правил hotkey и геометрии вынесены с AST-идентичными телами; фасады сохранены.
- Contracts: AppSettings TypedDict и правила, can_start, ProcessRegistry на существующих контейнерах.
- Tooling: inspect_project.py, literal dynamic refs/delegations, паспорта, известные проблемы, CI Python 3.12/3.13 и полный gate EXE. Новые негативные и нагрузочные тесты.
- Стабильные команды захвата, CFR, кодеки, DXcam kill-switch не менялись.
- Verification: фактические результаты v62 отдельно в Docs/TEST_MATRIX.md.

### 2026-12-01 — Разделение GUI, контракты состояния и аппаратная проверка

Сборка 2026-12-01-modular-contracts-v61.

- Refactor: UiMixin делегирует историю и настройки двум новым mixin; InstantBufferMixin — выбор области и оверлеи. 91 перенесённый метод AST-идентичен; старые фасады и API сохранены.
- Typed contract: frozen RecordingState, RecordingFlags Protocol и RecordingPhase; три guards паузы используют снимок, 32 сочетания флагов покрыты тестом. Существующие флаги остаются источником истины.
- Tooling: C3 MRO в AST-карте, тематические тесты архитектуры и негативные проверки аудиовосстановления.
- Stable: команды захвата, CFR, кодирование, CoreAudio, настройки и финализация не изменены; в recording_control изменены только условия трёх guards паузы.
- Verification: фактические результаты в Docs/TEST_MATRIX.md (v61).

### 2026-12-01 — Диагностика, экспорт, отзывчивость и навигация ИИ

Сборка 2026-12-01-ai-maintenance-v60.

- Fixed: manifest/snapshot включают только активные runtime-исходники, исключают work, резервные копии, окружения и проверочные скрипты.
- Fixed: проверка длительности/кодека обрезаемого видео выполняется в worker; ошибки FFprobe блокируют экспорт, HEVC-тег зависит от исходного кодека, а не настроек записи.
- Fixed: до первого media progress таймер не показывает неподтверждённое wall-clock время. После сохранения idle-таймер остаётся на нуле. Фактические media/wall counters не изменены.
- Fixed: штатный GUI-выход ждёт screenshot/finalize/diagnostic workers и очищает процессы в отдельном worker, затем уничтожает root.
- Refactor: выделены source_inventory, media_export (frozen VideoMetadata) и diagnostic_rules (три неизменённых AST тела); публичные методы сохранены.
- Tooling: изолированный check_project.py, отчёт с SHA-256 и статусами, генератор AST-карты, инструкции для ИИ и матрица проверок. Runtime history/work исключены из Git; release inputs сохранены.
- Stable: команды захвата, CFR, кодирование NVENC, DXcam kill-switch и аудиоконвейер не изменены.
- Verification: Windows Python 3.13.6: 16 verify-скриптов, compileall, isolation и хеши PASS, включая synthetic H.264/H.265 NVENC. Контролируемый live-захват ddagrab/NVENC H.264 (320x240, 30 FPS, два сегмента, пауза, итог 6.200 с), обрезка до 5.200 с, idle-таймер 00:00:00, manifest 37 файлов, 0 оставшихся дочерних процессов. Физический звук, полный экран, долгий тест, глобальные hotkeys, автозапуск, трей и EXE не подтверждены.

### 2026-12-01 — Защита области записи и совместимость настроек

Сборка 2026-12-01-audit-safety-v59.

- Fixed: некорректная область прерывает подготовку команды вместо записи всего экрана; нормальная область и полный экран не изменены.
- Fixed: пустой, повреждённый или неполный файл не затирает более полную исправную резервную копию; пустой основной файл восстанавливается из backup.
- Fixed: типы и диапазоны известных настроек нормализуются, неизвестные поля сохраняются, координаты проверяются независимо. Сброс включает параметры инструментов скриншота. Отключённая клавиша записи сохраняется; повреждённые составные значения сроков хранения не запускают преждевременное удаление.
- CI: все verify*.py, включая интеграционный FFmpeg-тест без обязательного GPU, запускаются при проверке проекта.
- Fixed: при задержке первого FFmpeg progress стартовый якорь системного звука уточняется по согласованным ранним CFR-отсчётам того же сегмента; без достаточных данных исходный якорь сохраняется.
- Stable: формирование FPS, wall-clock CFR, NVENC, кодеки и DXcam kill-switch не изменены.

### 2026-12-01T18:09:49+03:00 — Надёжность настроек записи и отображение в узком окне

Сборка 2026-12-01-settings-reliability-v58.

- Fixed: сводка, проверка диска и сохранение используют один путь. Пустое поле выбирает стандартную папку, недоступная папка блокирует старт с объяснением.
- Fixed: настройки отсчёта, показа клавиш и открытия папки сохраняются сразу после изменения. Ошибка записи настроек заменяет предыдущую отметку «Сохранено».
- Fixed: конфликтующие горячие клавиши отклоняются до сохранения. Сброс обновляет поле снимка, а список мониторов отражает доступные экраны.
- Fixed: сводка прокручивается отдельно и оставляет место текущему разделу. Вкладки, профили и поиск подстраиваются под крупный текст, а длинные названия аудиоустройств полностью видны в списке при достаточной ширине экрана.
- Fixed: поиск понимает «автостоп», а открытие папки настроек работает до создания settings.json.
- Verification: настройки проверены в изолированном Windows/Tkinter при обычном размере текста и двукратном увеличении. Запись экрана, физические устройства, глобальные клавиши Windows и EXE не проверялись.

### 2026-12-01T17:38:16+03:00 — Исправления настроек после проверки

Сборка 2026-12-01-settings-audit-v57.

- Fixed: выбор монитора сразу ставится на автосохранение, даже если пользователь больше ничего не меняет.
- Fixed: ошибочный ввод в полях автоостановки и логов сохраняет последнее принятое значение. Дробные минуты и размер лога можно вводить с запятой.
- Fixed: сроки хранения принимаются после завершения ввода. Промежуточные цифры не влияют на очистку. При загрузке старых файлов сохраняются прежние фактические сроки, включая бессрочное хранение.
- Verification: дефекты воспроизведены на v56. Изолированный запуск Windows/Tkinter на v57 подтвердил шесть вкладок, поиск, пять профилей, смену формата, блокировку, сброс, посимвольный ввод срока, параметры очистки с тестовой заглушкой, быстрый выход и восстановление настроек после запуска. Прошли compileall, verify_project.py и 43 профильных теста. Физические устройства, глобальные клавиши, реальные записи и EXE не проверялись.

### 2026-12-01T17:18:03+03:00 — Новый дизайн шести вкладок настроек

Сборка 2026-12-01-settings-layout-v56.

- Changed: настройки оформлены по утверждённому макету. Общая сводка записи показывает источник, видео, звук, папку и оценку размера. В узком окне сводка сворачивается в строку.
- Changed: видео и управление собраны в раскрывающиеся блоки, звук разделён на карточки микрофона и компьютера. Поиск раскрывает нужный блок и переводит фокус к полю.
- Changed: пять профилей с подсказками сами выбирают частоту кадров, битрейт и кодер. Сохранённые значения применяются до выбора нового профиля или сброса.
- Verification: Изолированный запуск Windows/Tkinter через main.py при 860×480, 660×470 и 1160×740. Проверены шесть вкладок, поиск с прокруткой и фокусом, пять профилей и параметры подготовки FFmpeg, резервный кодер, автосохранение JSON, отмена сброса и блокировка при записи. Прошли compileall, verify_project.py, verify_ui_responsiveness.py, verify_settings_recovery.py и verify_recorder_redesign.py. Живая запись, устройства и EXE не проверялись.

### 2026-12-01T16:05:00+03:00 — Переработанные настройки: обзор, пресеты, поиск, валидация, сброс и пауза

Сборка 2026-12-01-settings-redesign-v55.

- Added: новая первая вкладка настроек «Обзор» — чипы-сводка «что получится в файле» (монитор и разрешение, FPS/кодер/формат, звук, примерный размер минуты и свободное место на диске); клик по чипу открывает нужный раздел. Быстрые пресеты качества одним кликом: Экономный (30 FPS / 6 Мбит/с / x264), Стандартный (60 / 16 / NVENC — по умолчанию), Максимальный (120 / 40 / NVENC H.265). Пресет меняет только FPS, битрейт и кодирование; в settings.json пишутся сами поля, имя пресета не хранится.
- Added: поиск по настройкам — поле «Найти настройку» над вкладками показывает совпадения с указанием раздела, клик открывает вкладку и ставит фокус на найденное поле; Esc очищает.
- Added: видимая валидация числовых полей: битрейт 1–100, авто-остановка ≥ 0, дни хранения логов 0–3650, максимум файла лога 0.2–20 МБ. Неверное значение — красная рамка и подсказка с фактическим значением; ввод сохраняется через штатные нормализаторы.
- Added: «Сбросить вкладку» в каждой вкладке и «Опасная зона» на вкладке «Управление»: «Сбросить всё» с подтверждением, пути settings.json и «Логи проблем» с кнопками открытия. Дефолты собраны в единый `build_default_settings()` и совпадают с `app.py`.
- Added: бейдж «Сохранено ✓» в заголовке настроек после записи settings.json; баннер с объяснением, когда параметры заблокированы во время записи/сохранения (вкладку теперь можно открывать и во время записи — поля неактивны).
- Added: горячая клавиша «Пауза / продолжить» (по умолчанию ctrl+alt+p) — отдельная настройка `pause_hotkey`, регистрируется вместе с клавишами записи и скриншота, проверка конфликтов, обработка только во время записи.
- Changed: вкладки настроек — «Обзор», «Файл» (бывшая «Сохранение»; добавлены свободное место, оценка размера и пример имени файла), «Видео» (качество + курсор + вебкамера), «Звук» (добавлены «Проверить звук» и компактное предупреждение), «Управление» (объединяет бывшие «Скриншот» и «Дополнительно» + опасная зона), «Логи».
- Changed: длинные пояснения о ddagrab/NVENC и WASAPI/loopback свёрнуты в раскрывающиеся «Почему?».
- Fixed: авто-остановка по таймеру теперь сохраняется автоматически, как остальные настройки (раньше её изменение не запускало сохранение).
- Fixed: после окончания записи поле клавиши скриншота снова оставалось редактируемым (блокировка настроек ставила «normal» вместо «readonly»).
- Fixed: сброс вкладки больше не сообщает о ложных изменениях, когда строковое значение совпадает с числовым дефолтом (например, размер курсора «100» против 100).
- Fixed: первый поиск достраивает ещё не открытые вкладки, поэтому результаты покрывают все настройки программы.
- Verification: `python verify_project.py` (добавлена секция 3г: целостность пресетов, оценка размера, дефолты и их переменные, регистрация/снятие/обработка клавиши паузы, баннер блокировки, стиль Error.TEntry, readonly-восстановление и полнота поиска), `python -m compileall .`, импорт класса/версии и живой smoke-прогон интерфейса без записи (23 проверки: вкладки, сводка, пресеты, валидация, поиск, баннер, сброс). Реальную запись и регистрацию хоткеев на Windows не запускал — ручной тест описан в отчёте.

### 2026-12-01T15:31:00+03:00 — Убрана кнопка «К записи» из настроек

Сборка 2026-12-01-settings-cleanup-v54.

- Changed: на вкладке «Настройки» убрана кнопка «К записи» — возврат к записи выполняется вкладкой «Запись экрана» в верхнем ряду, дублирующая кнопка больше не нужна. Заголовок «Настройки» остался, разделы настроек не менялись.
- Verification: живой прогон — вкладка настроек открывается, `settings_notebook` выбран на «Сохранение», кнопки «К записи» на странице нет; `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок.

### 2026-12-01T15:26:00+03:00 — Настройки во вкладке главного окна и в стиле программы

Сборка 2026-12-01-settings-tab-v53.

- Changed: отдельное окно настроек убрано. Настройки открываются третьей вкладкой главного окна рядом с «Запись экрана» и «Последние записи»; туда ведут меню «Файл», кнопка на плавающей панели и кнопка вкладки. Заголовок «Screen Recorder Pro» и отдельная полоса шапки удалены — содержимое начинается с вкладок, вкладка «Настройки» сразу под рукой.
- Changed: оформление настроек в стиле программы: разделы («Файл», «Качество видео», «Устройства и громкость» и т. д.) показаны белыми карточками со скруглением, как в главном окне, кнопки используют программный стиль, заголовки и подсказки — общие стили приложения.
- Fixed: проверка «видна ли вкладка Звук» больше не привязана к отдельному окну (`settings_window`), поэтому индикаторы и автообновление устройств работают так же, как раньше.
- Verification: живой прогон — настройки открываются вкладкой, `settings_window is None`, вкладка «Звук» включает `is_audio_settings_visible()`, возврат на «Запись экрана» выключает; снимки вкладок; `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Живую запись не запускал.

### 2026-12-01T15:14:00+03:00 — «Записать область» сразу начинает запись

Сборка 2026-12-01-area-autostart-v52.

- Changed: нажатие «Записать область» на плавающей панели теперь выбирает прямоугольник и сразу запускает запись именно этой области — отдельно нажимать «Запись» больше не нужно. Отмена выделения ничего не запускает, главное окно на время выбора и старта не показывается. Выбор области в главном окне по-прежнему только подготавливает запись.
- Verification: живой прогон с подменённым выделением — после «Записать область» выставляются `_pending_region` и `capture_source="area"`, вызывается старт записи; при отмене старта нет; 3 новых регрессионных теста (25 в `verify_ui_responsiveness.py`), `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Реальную запись области не запускал.

### 2026-12-01T15:10:00+03:00 — «Записать область» рядом с кнопкой записи

Сборка 2026-12-01-region-button-v51.

- Changed: кнопка «Область» на плавающей панели переименована в «Записать область» и стоит теперь сразу после кнопки «Запись», перед «Главное окно». Во время записи кнопка скрывается, а после неё возвращается на то же место (раньше она возвращалась в конец ряда).
- Verification: живая проверка порядка кнопок в ряду до, во время и после записи; снимок панели; `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Живую запись не запускал.

### 2026-12-01T15:01:00+03:00 — Вкладки «Запись экрана» и «Последние записи»

Сборка 2026-12-01-recent-records-v50.

- Added: главное окно разделено на две вкладки — «Запись экрана» и «Последние записи». После сохранения записи окно само открывает «Последние записи»; вернуться к настройке можно кнопкой вкладки.
- Added: на вкладке «Последние записи» есть карточка последнего видео и список недавних записей с кнопками «Открыть», «Показать в папке», «Удалить…», «Убрать из списка» и контекстным меню по правой кнопке; двойной клик или Enter открывает запись.
- Fixed: удалённый с диска файл больше не исчезает из списка — история хранится в `recent_recordings.json` (`RECENT_RECORDINGS_PATH`), такая запись показывается с пометкой «удалён», кнопки открытия и удаления для неё заблокированы, а «Убрать из списка» очищает запись истории.
- Verification: живой прогон — регистрация записей, удаление файла вне программы (строка осталась с пометкой), «Убрать из списка», удаление через список с подтвреждением; 3 новых регрессионных теста в `verify_ui_responsiveness.py`, `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Живую запись не запускал.

### 2026-12-01T14:51:00+03:00 — «Настройки» открываются с плавающей панели

Сборка 2026-12-01-panel-settings-v49.

- Added: в ряд кнопок плавающей панели добавлена кнопка «  Настройки» со значком. Она открывает то же окно настроек, что и главное окно, поэтому не нужно искать его на экране. Во время записи кнопка блокируется вместе с остальными настройками.
- Verification: живые проверки — панель 779x107, кнопка открывает окно «Настройки записи», состояние normal → disabled во время записи → normal после; проверена и при скрытом главном окне. `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Живую запись не запускал.

### 2026-12-01T14:48:00+03:00 — Звук на плавающей панели: выбор устройств и уровни

Сборка 2026-12-01-panel-audio-v48.

- Added: сверху плавающей панели появился блок звука — микрофон и звук компьютера с переключателем «Вкл.», списком устройств и полосками уровня. Списки те же, что в главном окне, и обновляются вместе с ним; во время записи переключатели и списки блокируются.
- Changed: полоски уровня продублированы на панели и остаются живыми ещё несколько секунд после её закрытия, поэтому при следующем наведении значения уже готовы (процессы не перезапускаются на каждое наведение).
- Verification: живые замеры — панель 656x107, уровень микрофона 11–55% и звука компьютера 76–90%, выбор устройства из списка меняет `mic_device_var`, выключение переключателем даёт «Не записывать» и метку «выкл.», на время записи элементы заблокированы; снимки панели, `verify_project.py`, `python -m compileall .`, импорт класса/версии и 13 профильных проверок (новый тест на обновление списков устройств на панели). Живую запись не запускал.
- Docs: раздел «Индикаторы уровня» в `Docs/04_AUDIO_PIPELINE.md` дополнен описанием панели.

### 2026-12-01T14:37:00+03:00 — Индикаторы звука работают постоянно

Сборка 2026-12-01-live-level-meters-v47.

- Fixed: индикаторы микрофона и системного звука показывали 0%, пока не нажать «Проверить звук», поэтому при реальном звуке полоски стояли пустыми. Теперь уровни работают автоматически, пока окно видно: в главном окне и на вкладке «Звук» в настройках.
- Changed: индикаторы выключаются на время записи, снимка экрана, при сворачивании и в трее и включаются снова, когда окно вернули; кнопка «Проверить звук» теперь перепроверяет список устройств и перезапускает индикаторы вместо включения/выключения проверки.
- Verification: живые замеры с реальным звуком — без нажатия кнопки уровень доходил до 58–81%, в настройках до 56–81%, при скрытом окне процессы гасли и уровни сбрасывались в 0%, после возврата окна снова 72%; 6 новых регрессионных тестов в `verify_ui_responsiveness.py`, `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Микрофон на этой машине молчит (0%) — проверить с рабочим микрофоном отдельно.
- Docs: раздел «Индикаторы уровня» в `Docs/04_AUDIO_PIPELINE.md`.

### 2026-12-01T12:46:00+03:00 — «Готово к записи» убрано с плавающей панели

Сборка 2026-12-01-panel-status-v46.

- Changed: на плавающей панели подпись «● Готово к записи» больше не показывается — в покое панель начинается сразу с таймера. Состояния «● Запись», «⏸ Пауза» и «Сохраняю видео» по-прежнему появляются слева от таймера, как только запись началась, и исчезают после её завершения.
- Verification: проверка на живом окне (label в покое скрыт, при «● Запись» появляется и после сброса снова скрывается), снимки панели в покое и во время записи, `verify_project.py`, `python -m compileall .`, импорт класса/версии и профильные UI-проверки. Живая запись и EXE отдельно не проверялись.

### 2026-12-01T12:41:00+03:00 — Значки на одной линии с подписями

Сборка 2026-12-01-icon-alignment-v45.

- Fixed: текст в кнопках стоял ниже значков. ttk центрирует картинку по строке текста, а видимый центр букв без выносных элементов выше центра строки. Теперь значки рисуются чуть компактнее (14 px в поле 16 px) и опущены на 1 px: у кнопки «Стоп» центры значка и подписи совпадают (0 px вместо 1,5 px).
- Changed: кнопка «Пауза» получила значок картинкой вместо символа «⏸» из шрифта — этот символ тоже вставал выше строки. В состоянии паузы значок меняется на «▶» вместе с подписью «Продолжить»; подписи и размеры прежние, ширина кнопки стала как у «Стоп» (119 px вместо 99 px).
- Verification: замеры центров значков и подписей по пикселям до/после, снимки кнопок в состояниях «покой / запись / пауза», `verify_project.py`, `python -m compileall .`, импорт класса/версии и профильные UI-проверки. Живая запись и EXE отдельно не проверялись.

### 2026-12-01T12:35:00+03:00 — Иконка «Стоп» видна у выключенной кнопки

Сборка 2026-12-01-stop-icon-v44.

- Fixed: у выключенной кнопки «Стоп» белый контур квадрата почти не читался на светлом фоне. Теперь у иконки две картинки: белая для красной активной кнопки и тёмная (`MUTED`, как цвет текста выключенной кнопки) для состояния `disabled`. Размеры и остальное оформление не менялись.
- Verification: снимки кнопок в выключенном и включённом состоянии (иконка читается в обоих), `verify_project.py`, `python -m compileall .`, импорт класса/версии и профильные UI-проверки. Живая запись и EXE отдельно не проверялись.

### 2026-12-01T12:32:00+03:00 — Окно рисуется быстро, кнопки прежнего размера

Сборка 2026-12-01-compact-theme-v43.

- Fixed: первый показ главного окна занимал 4–5 секунд, и всё это время приложение не реагировало на нажатия. Причина — плитка рамок в теме интерфейса: при рамке 10 px её ровная середина была всего 2 px, и Tk заполнял каждую карточку и кнопку сотнями мелких копий.
- Changed: плитка кнопок, меток и переключателей стала 64x22 px вместо 22x22 (`THEME_TILE_WIDTH`/`THEME_TILE_HEIGHT`). Высота 22 px сохраняет прежние размеры элементов, ширина 64 px ускоряет заливку, потому что кнопки и так шире. Карточки используют плитку 64x64 (`THEME_CARD_TILE`): их размер задают контент и сетка. Скругления, цвета и отступы не менялись.
- Fixed: первый показ окна — 4,2–5,7 с → 0,39–0,40 с; изменение размера окна — 4–16 с → 0,45–0,56 с; замирание цикла событий сразу после запуска — 2,5–4,7 с → ~0,2 с. Размеры элементов прежние: кнопки 31 px высотой, карточки 426x242 и 378x242, окно 860x480. Отличие снимка окна от прежнего варианта — 28 пикселей из 412 800 в нижней кромке окна.
- Verification: замеры на живом приложении до/после, посимвольное сравнение снимков, размеры всех кнопок главного окна и настроек до/после, `verify_project.py`, `python -m compileall .`, импорт класса/версии и 12 профильных проверок. Новая проверка в `verify_ui_responsiveness.py` держит высоту плитки 22 px и широкий центр карточной плитки. Живая запись, звук, EXE и масштаб DPI 150% отдельно не проверялись.

### 2026-12-01T12:04:00+03:00 — Убраны лишние подписи в главном окне

Сборка 2026-12-01-clean-header-v41.

- Changed: из шапки главного окна убран бейдж «● Готово к записи». Он постоянно висел рядом с заголовком «Запись экрана» и в состоянии покоя ничего не сообщал. Состояние записи осталось видно по таймеру и подписи хода записи в главном окне и по индикатору на плавающей панели; тексты индикатора («● Запись», «⏸ Пауза», «Сохраняю видео») не изменились.
- Changed: из строки папки сохранения убрана надпись «MP4 · FPS автоматически» — там остался только путь к папке. Формат и режим FPS по-прежнему выбираются и отображаются в настройках и продолжают участвовать в команде FFmpeg.
- Verification: `verify_project.py`, `python -m compileall .` и импорт класса/версии прошли (`APP_BUILD` 2026-12-01-clean-header-v41). Живой запуск `python main.py` подтвердил: в шапке нет бейджа, в нижней строке нет формата и FPS. Запись, звук и EXE в этой правке не затрагивались и не проверялись.

### 2026-12-01T11:44:28+03:00 — Компактная панель рисования и явный карандаш

Сборка 2026-12-01-drawing-tools-v40.

- Changed: «Инструменты» собраны в две строки: отдельная кнопка «Карандаш» с состоянием, палитра с выделением выбранного цвета, толщина с числом в px. Переключатели камеры и нескрытия панели выровнены с подписями и отделены масштабируемым отступом 8 px.
- Changed: выбор цвета сам по себе не включает перехват мыши. Выключение карандаша и Esc скрывают рисунки до следующего включения; «Очистить рисунки» стирает линии, сохраняя режим карандаша. При остановке записи рисунки сбрасываются.
- Fixed: единственная кнопка «Главное окно» остаётся доступной во время записи и переходов. Переключатель камеры отражает фактическое состояние окна предпросмотра.
- Fixed: отказ прозрачности слоя освобождает ссылку на уничтоженное окно, показывает ошибку и позволяет повторить включение карандаша.
- Verification: 26 регрессионных unittest, verify_project, compileall и импорт класса/версии прошли в отдельной копии с проверкой путей состояния. Проверены отрисовка и границы контролов при масштабе шрифтов Tk 100% и 150%; независимая проверка подтвердила восстановление после отказа и время жизни изображений переключателей. Живая запись, глобальный Esc, камера, смена системного DPI и EXE отдельно не проверены.

### 2026-12-01T11:14:09+03:00 — Отзывчивые ползунки и фоновые проверки запуска

Сборка 2026-12-01-responsive-controls-v39.

- Fixed: ползунки настроек обрабатывают нажатие, перетаскивание и отпускание как один жест. Крайние значения совпадают с реальной дорожкой Tk, отключённые элементы не изменяются; управление стрелками сохранено.
- Fixed: поиск незавершённых записей и очистка логов выполняются в фоне, без файлового обхода в обработчике Tk. Повторные запросы не создают вторую задачу, поздние результаты не показывают диалоги после закрытия или во время записи. Очистка повторно защищает активную папку и прекращается при начале записи/выходе.
- Fixed: ожидание фоновой готовности FFmpeg перед записью переведено на `after()`. Во время ожидания работают остановка и выход; повторный старт блокируется. Диагностика сохраняет исходный момент клика.
- Changed: повторные снимки состояния используют кэш сведений об ОС, процессоре и PATH; текущий путь FFmpeg обновляется отдельно.
- Verification: регрессии ползунков на настоящих Tk-виджетах, фоновые операции с искусственными задержками, отмена/выход и сохранность активных логов; независимая проверка очереди через настоящий `mainloop`. Исправлен устаревший trigger теста остановки записи. Выполнены регрессии сохранения с искусственными FFmpeg-входами. Полное время запуска, реальные устройства/захват и EXE отдельно не проверены.

### 2026-12-01T10:34:00+03:00 — Плавный старт записи, кнопки, ползунки и светлые настройки

Сборка 2026-12-01-ui-freeze-fixes-v38.

- Fixed: из обработчика «Начать запись» убраны реентрантные `root.update()`-циклы
  (ожидание preflight и проверка старта FFmpeg). Вложенная обработка кликов и
  таймеров внутри нажатия кнопки давала повторные срабатывания, «неживые» кнопки
  и ощущение зависания окна на несколько секунд. Теперь циклы только перерисовывают
  интерфейс (`update_idletasks`), а ожидание preflight сокращено до 0.4 с; при
  неготовом кэше запись стартует с залогированным CPU-fallback.
- Fixed: изменение размера главного окна больше не «залипает»: `<Configure>`
  приходил потоком при каждом шаге растягивания, и каждая пара событий
  пересчитывала переносы надписей и перекомпоновывала окно. Пересчёт выполняется
  один раз после короткой паузы.
- Fixed: плавающая панель не закрывалась под курсором: автоскрытие увеличено до
  1 секунды, возврат мыши на индикатор отменяет уже запланированное скрытие.
- Fixed: кнопки «Пауза» и «Стоп» больше не исчезают и не появляются между
  записями — они всегда на панели и включаются только во время записи.
- Changed: окно настроек переведено с тёмной темы (#1e1e1e) на светлую палитру
  главного окна — единое оформление, читаемый текст и одинаковые кнопки.
- Changed: ползунки получили крупный «хват» (высота 24 px вместо тонкой полоски),
  а клик по дорожке сразу ставит точное значение под курсором — не нужно долго
  перетаскивать. Это касается громкости микрофона и системного звука, размера
  подсветки курсора, размера плавающей кнопки и толщины карандаша на панели.
- Changed: на кликабельные кнопки и ползунки добавлен курсор-рука.

### 2026-12-01T10:19:31+03:00 — Ускорен запуск окна и открытие настроек

Сборка 2026-12-01-responsive-startup-v37.

- Главное окно становится видимым после размещения кнопок. Опрос устройств и ожидание трея выполняются без блокировки окна.
- Плавающая панель и окна рисования создаются по обращению. Настройки строят вкладки при первом открытии.
- Перечисление устройств использует один запрос DirectShow для звука и камеры. При сбое опроса сохраняется текущий выбор.
- Подсчёт объёма логов выполняется в фоне по запросу вкладки. При автоочистке содержимое читается только там, где тип лога влияет на срок хранения.

### 2026-12-01T09:37:19+03:00 — Новый интерфейс записи экрана

Сборка 2026-12-01-recorder-ui-v36.

- Светлые экраны подготовки и результата, компактная плавающая панель и кнопка в том же стиле. Панель раскрывается с зазором и учитывает границы монитора.
- Источники микрофона и звука компьютера выбираются отдельно. Под каждым списком есть горизонтальная шкала, в том числе для системного звука через Windows CoreAudio.
- Область подтверждается отдельным запуском записи. Готовое видео, папка, обрезка, GIF и доступные логи открываются с экрана результата.

### 2026-09-21T14:12:36+03:00 — Надёжный запуск FFmpeg и сохранение из фонового потока

- Fixed: ошибка запуска читателей FFmpeg или сборщика нагрузки завершает созданный
  процесс до резервного захвата; если завершение не подтверждено, повторный запуск
  блокируется, процесс остаётся под контролем приложения.
- Fixed: сборка MP4/MOV получает признак HEVC до старта worker и больше не читает
  Tkinter-переменную кодека из фонового потока.
- Added: регрессии verify_start_save_failures.py и контракт изоляции проверок.
- Verification: 51 unit-тест, 13 проверок сохранения с FFmpeg, verify_project,
  compileall и импорт; три инъекции ошибок запуска настоящего FFmpeg подтвердили
  завершение процесса и освобождение каналов. Живой захват, устройства и EXE
  отдельно не проверялись.

### Ранее внесённые изменения без указанной даты

- Запоздавший progress предыдущего FFmpeg больше не меняет таймер, счётчик кадров
  и временные якоря нового сегмента или новой записи. Читатель продолжает освобождать
  свой канал, а диагностические события сохраняют исходную принадлежность.
- Ошибка ffprobe, пустой список временных меток или отсутствующий/повреждённый
  итоговый отчёт больше не обходят проверку перед сохранением. Исходники и кандидат
  остаются для восстановления; прежние готовые записи не перезаписываются.
- Обычная склейка отклоняет сегменты с разным наличием аудиодорожки: FFmpeg мог
  молча потерять звук последующих частей, если первая часть была без звука.

- Некорректная громкость в настройках больше не срывает запуск: восстанавливается
  допустимое значение, остальные параметры сохраняются. Старый JSON неправильного
  типа не переносится из AppData; повреждённые значения не затирают исправный backup.
- Запрос выхода во время запуска выполняется и при последующей ошибке FFmpeg
  или раннем отказе запуска. Программа не остаётся работать со скрытым отложенным
  выходом и не включает заново аудиоиндикаторы перед закрытием.
- Пауза и продолжение запрещены во время запуска и сохранения записи. Плавающая
  панель больше не включает паузу при обратном отсчёте: раннее нажатие не оставляет
  ложное состояние паузы, из-за которого остановка могла пропустить живой FFmpeg.
- CoreAudio смешивает каналы 5.1/7.1 в стерео по маске устройства: центральный
  и окружающие каналы больше не теряются. PCM 24/32 бит преобразуется и без NumPy;
  неподдерживаемый формат или повреждённый пакет вызывает явную ошибку вместо
  подмены звука тишиной.
- При пропаже или обнулении зарегистрированной дорожки системного звука сохранение
  останавливается с ошибкой, исходные сегменты остаются для восстановления.
- GIF и обрезанное видео создаются отдельно, проверяются перед публикацией и не
  перезаписывают прежние файлы. Ошибка/тайм-аут FFmpeg не объявляются успехом.
  Процесс экспорта регистрируется для завершения при выходе; интерфейс получает
  результат через очередь в главном потоке.
- Очистка старых FFmpeg больше не считает общие фильтры astats/ametadata
  признаком принадлежности программе и не завершает чужие процессы по этим словам.

История в этом файле начинается с этих исправлений; прежние изменения не реконструированы.
