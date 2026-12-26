# Паспорт: процессы

## v108. Отказ захвата и блокировка результата

[Классификация](../../screen_recorder/mixins/processes.py) распознаёт DDA ReleaseFrame failed только для ddagrab. При запуске без записанного фрагмента [переход на gdigrab](../../screen_recorder/mixins/recording_session.py) возможен один раз. Если уже есть данные или процесс ещё не завершён, начатый фрагмент остаётся на диске. Во время записи действует штатный ограниченный механизм обработки потери захвата.

[Публикация](../../screen_recorder/components/recording_files.py) не перезаписывает существующий результат. Для кодов Windows 32 и 33 предусмотрено до четырёх повторов с общим ожиданием 750 мс в рабочем потоке. Отказ в доступе не считается временной блокировкой. Ошибка обычной публикации оставляет проверенный файл в папке .recording_save_*.

## Основные правила

- Входы: [processes.py](../../screen_recorder/mixins/processes.py) start_managed_process/run_managed_process, terminate_process_tree, force_shutdown_child_processes.
- [process_contracts.py](../../screen_recorder/process_contracts.py) содержит ManagedProcess Protocol и ProcessRegistry: register/unregister/snapshot под существующим child_processes_lock, без создания/завершения процессов. Владелец контейнеров остаётся App. Не создавать второй реестр.
- Метаданные процесса и идентификатор сессии не взаимозаменяемы; stale worker не должен менять новую запись.
- v63: _spawn_owned_process атомарно создаёт и регистрирует Popen под child_processes_lock, общий для start_managed_process и _run_owned_process. Последний возвращает CompletedProcess, поддерживает input/capture_output/check/timeout. force_shutdown_child_processes запечатывает регистрацию под тем же lock, прекращает только принадлежащие приложению процессы и не забывает неостановившиеся. _process_seq синхронизирован. Не удерживать lock во время communicate/terminate. cleanup_stale остаётся отдельным историческим Windows-механизмом; не расширять его scope.
- [05_THREADING_AND_PROCESSES.md](../05_THREADING_AND_PROCESSES.md) — обязательные правила потоков.
- Проверки: verify_ui_responsiveness.py, verify_recording_publication.py, verify_interaction_latency.py, verify_maintenance_v62.py.

Дополнительные проверки v63: verify_services_v63.py.

v64: late registration сохраняет ownership даже при неудачном завершении процесса; отказ одного terminate не отменяет очистку остальных. verify_maintenance_v64.py воспроизводит оба error path.

v65: _ensure_preflight_worker централизует запуск фоновой проверки из GUI/startup. При отказе запуска сбрасывает thread reference, логирует ошибку; при _exiting не запускает. FFmpeg -version считается исправным только при returncode == 0 в check_ffmpeg и preflight_worker. Не менять политику expected_returncodes остальных команд (например, DShow listing).

## v81 — preflight и managed run

GUI-owned preflight admission remains single-threaded; constructor/start failure releases the reference and diagnostics are best effort. A worker checks running/_exiting/_process_shutdown_started before version and between probes. A shutdown observed after version completion/failure prevents overwriting its cache; an already running probe is still controlled by the process registry and timeout. Both encoder probes precede their optional encoder options; each probe, warmup and WASAPI are independent. One ddagrab warmup attempt per session, same command/timeout, no new warmup after observed shutdown. run_managed_process sends optional start/finish/error/timeout events independently of execution; the returned CompletedProcess or original exception is not replaced by a failed diagnostic callback. Device stderr normalization failure omits the raw log text. The _run_owned_process and _spawn_owned_process contracts, expected_returncodes (logging classification, not a check=True substitute), managed Popen, registry ownership, subprocess kwargs and capture commands are unchanged. Thread admission and stop checks are cooperative rather than an atomic shutdown/cache guarantee. Tests verify_preflight_v81.py, real synthetic Python children and injected failures; no real desktop warmup or physical devices in QA.

Приёмка v81: 44/44 twice, 46 targeted tests, 460 repeated executions, real synthetic Python child execution/timeout/registry shutdown, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v81-build-f06pf7ry/FINAL_ACCEPTANCE.json.

## v82 — managed Popen ownership

start_managed_process separates optional command/name/stream/ID formatting and log callbacks from the one real _spawn_owned_process call. On spawn failure the original exception is reraised after independent diagnostic attempts; on success the registered Popen is returned even if started logging fails. Same metadata fields, kwargs, expected_returncodes (logging classification), process registry and atomic shutdown admission. unregister_child_process calls poll before unregister; None or a polling exception retains child and metadata, allowing later cleanup. Confirmed exit releases both; finish logging is independent of release and uses the observed return code. This is not a guarantee of OS termination or success of every caller's later work, and there is no new polling loop. Poll is outside the registry lock; an exited Popen cannot become live again. Tests: verify_managed_popen_v82.py, real bounded synthetic children, rejected spawn, real missing executable and injected failures. No capture/audio changes.

Приёмка v82: 45/45 twice, 29 targeted tests, 290 repeated executions, real synthetic Python child execution/registry retention/shutdown, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v82-build-2mnmgqqe/FINAL_ACCEPTANCE.json.

## v83 — cleanup isolation

_run_owned_process retains the original result or exception if ordinary secondary cleanup raises. After observed exit it attempts unregister and each owned stream close independently; if poll is unknown, it retains the registry and does not close pipes in this finally. Failed close is reported, not automatically retried; no guarantee of releasing an OS-level failed stream. BaseException cancellation from the main operation is reraised. register_child_process returns the existing owned handle despite secondary diagnostic failure; real registry insertion failure remains separate. force_shutdown_child_processes seals the registry first and independently attempts bounded termination of each owned child. Before the existing PID-based fallback, poll is rechecked: no taskkill for observed exit or poll failure, only for observed live child. Final poll failure retains ownership and is logged best effort. PID check-before-use is not atomic; no new taskkill scope, no physical command changes, no MRO or registry admission change. Tests: verify_process_cleanup_v83.py; actual bounded synthetic children and mocked PID fallback.

Приёмка v83: 46/46 twice, 25 targeted tests, 250 repeated executions, real synthetic Python child execution/cleanup/shutdown, mocked PID fallback, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v83-build-qi_2tu8p/FINAL_ACCEPTANCE.json.

## v84 — capability parsing and cache

ffmpeg_supports_encoder, ffmpeg_supports_filter, ffmpeg_supports_input_format and ffmpeg_supports_encoder_option share _probe_ffmpeg_capability. A recognized returncode==0 listing is parsed as exact tokens (encoder flags, filter flags and signature, device demux flag and aliases, typed AVOption rows; mismatched encoder help rejected). A nonzero result, exception, or unrecognized/empty listing returns False without inserting a negative cache; recognized successful negative results remain cached. GUI cache misses only request existing preflight worker; no synchronous FFmpeg probe. Cooperative stop checks before probe and after result/parsing avoid publication after observed shutdown, not an atomic publication guarantee. Optional logging cannot replace result. Existing FFmpeg path/version cache, user encoder-choice fallback, capture/audio command construction and MRO unchanged. Recognition cannot prove completeness of a partially emitted listing; other binary formats and identity invalidation remain separate. Tests verify_capabilities_v84.py, mocked faults and real bounded CLI introspection only (no physical devices).

Приёмка v84: 47/47 twice, 33 targeted tests, 330 repeated executions, real bounded FFmpeg introspection, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v84-build-sb_pmw7j/FINAL_ACCEPTANCE.json.

## v85 — GUI timer lifecycle

Auto-stop generation and scheduled after_id are GUI-owned. cancel_auto_stop clears both scheduled/pending ownership before cancelling the native callback. A valid callback consumes the scheduled handle before calling status/stop, then rechecks generation, application state and transition status. A transition defers one generation until finish_pending_auto_stop consumes it. Scheduling failure leaves no deliverable handle; reentrant cancellation during after prevents stale handle restoration. Actual stop exceptions remain primary and are not automatically retried. Countdown uses existing synchronous GUI loop and styling, checks cancellation before creating the window, after layout and each update; finally attempts destroy, then best-effort withdraw if native destroy fails. Optional logging cannot prevent cleanup. No change to physical capture/audio/MRO. Tests verify_timers_v85.py, injected faults and four real hidden Tk cases.

Приёмка v85: 48/48 twice, 36 targeted tests, 360 repeated executions, four real hidden Tk timer/countdown scenarios, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v85-build-lk71718w/FINAL_ACCEPTANCE.json.

## v105 — защита записи от сбоев журнала

При ошибке открытия или записи журнала читатель stderr продолжает опустошать канал и искать сигнал DXGI. Старое поколение не подменяет текст ошибки текущего запуска. Отказ текстового журнала не блокирует смешивание звука и сборку. После тайм-аута требуется подтверждение завершения процесса. При неопределённом исходе сборка и новый запуск блокируются, процесс остаётся у владельца до завершения. При выходе за ним следит фоновый поток очистки. См. [контракт записи](recording.md).
