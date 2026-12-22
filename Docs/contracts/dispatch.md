# Паспорт: GUI dispatcher и горячие клавиши

- [gui_dispatch.py](../../screen_recorder/gui_dispatch.py) — независимый сервис без Tk и runtime imports. ACTION_METHODS и RESULT_METHODS — явная таблица событий и методов; escape остаётся отдельной операцией overlay.
- [screenshots_hotkeys.py](../../screen_recorder/mixins/screenshots_hotkeys.py) — совместимый фасад enqueue_hotkey_action / process_hotkey_actions; backend WinAPI и keyboard остаются здесь. Регистрация и снятие выполняются согласно v65 ownership rules.
- Владелец hotkey_action_queue — App; producer worker помещает строку, HotkeyEvent или tuple результата. HotkeyEvent имеет generation, проверяемый и при enqueue, и при обработке на GUI. Незавершённый release сохраняет handle, старое поколение не должно выполнять действия после перерегистрации. При выборе новой клавиши generation-tagged действия игнорируются.
- GUI drain сохраняет FIFO, не более 20 событий за tick 75ms; exit прекращает обработку. Ошибка обработчика/логирования не отменяет последующие действия. Ошибка pending refresh не прекращает планирование tick. Tk только GUI.
- Screenshot dedupe: 300ms под существующим lock; старое поколение не расходует окно нового. Действия через обычные строки и tuple сохраняют обратную совместимость.
- Тесты: verify_dispatch_v68.py, verify_stress_v68.py, verify_architecture_v68.py. Физические клавиши и native message loop не проверяются этими синтетическими тестами.

## v71: владение регистрациями

[hotkey_lifecycle.py](../../screen_recorder/hotkey_lifecycle.py) освобождает только переданные owned handles через injected backend. При отказе release сохраняет конкретный handle и продолжает остальные; optional diagnostics не меняют результат и не отменяют message loop. Facade _remove_registered_hotkeys отключает tagged callbacks до release; register_hotkey открывает gate только после успешного release и нового registration generation. Ошибка release блокирует повторную регистрацию, даже если некоторые handles уже освобождены. Untagged worker/tray events не блокируются этим gate.

Временный capture hook имеет отдельный _hotkey_capture_generation: callback и queued screenshot_hotkey_captured проверяют его; при shutdown новые hook/registration запрещены. Native stop сохраняет живой thread для retry; при тайм-ауте late result не объявляется успехом, fallback запрещён пока native thread жив. UnregisterHotKey failure диагностируется, Windows release при завершении thread не доказывается mock. Нет изменения WinAPI flags, suppression и 300ms dedupe. Тест verify_hotkeys_v71.py; native system calls замещены mock, физические hooks не включены.

## v76 — Escape events annotation

AnnotationEscapeEvent(overlay, generation) — отдельное typed сообщение, не смешивается с registration generation screenshot/record. Producer только Python state и enqueue: current overlay, active pen, not destroyed/exiting. GUI rechecks identity, pen generation и active; activation/deactivation/reset/destroy invalidates stale queued event. Legacy string escape сохраняется для совместимости; реальный annotation callback больше не использует его. Failed remove retains handle and invalid owner until cleanup; no second owner. Physical hooks NOT_VERIFIED.

v77: deferred annotation geometry settle является GUI-only after job, не новым dispatcher event. Проверки identity/token/generation и отмена при hide/destroy не меняют очередь, физические hooks и debounce.

v78: toolbar Start/Pause/Stop use GUI-only after(0) requests with annotation owner identity, session id, pause snapshot and state rechecks. Single pending slot, stop priority, claim before delivery, duplicate/reentrant guard. No new hotkey dispatcher route; App transition methods unchanged. Autohide owns separate generation; after_cancel failure does not revive obsolete callback.

v79: size result carries operation token; GUI accepts only current pending token. Cleanup uses existing result route and GUI-owned pending state. Diagnostic failures are best effort; no new dispatcher route or worker Tk access.

## v86 — screenshot request ownership

GUI owns request token and phase; worker publishes one result per phase through _ScreenshotDelivery under a lock, and the GUI consumes it once. Queue failure retains a fallback pending event for GUI polling. Cancellation closes an unclaimed snapshot, never a worker-owned image. Logging is optional and cannot change the primary outcome. Scheduled and selector callbacks carry the token; late/duplicate events are rejected. Shutdown stops new capture/copy entry and cancels pending delivery before existing worker joins. Native operation already running is not preempted; GUI poll scheduling failure and native hide/restore failure remain risks. Existing clipboard native code, crop geometry, annotation algorithm and recording pipeline unchanged.

Приёмка v86: 49/49 twice, 33 targeted tests, 330 repeated executions, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v86-build-jb0c0ypy/FINAL_ACCEPTANCE.json.

## v87 — hotkey delivery and recovery

Dedupe commits timestamp/generation only after successful put_nowait under the existing screenshot callback lock; logging occurs outside it. GUI record/pause actions recheck state after optional status effects. Temporary capture hook is installed before feedback; queue failure clears the result-sent reservation only for the current capture generation. Failed release retains handle and blocks new registration. Read raw input before release; normalize only after independent release succeeds, before enabling new registrations. Normalization failure leaves registrations disabled and retryable. Registration feedback is deferred until backend operations complete; old capture result cannot apply setting after shutdown. Startup recovery timer generation invalidates cancelled callbacks; each closure consumes its handle once; one schedule failure cannot skip other attempts. Native flags, suppression, timing, recording state transitions, screenshot delivery ownership unchanged. Physical keyboard/native capture NOT_VERIFIED.

Приёмка v87: 50/50 twice, 26 targeted tests, 260 repeated executions, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v87-build-jrojwe8_/FINAL_ACCEPTANCE.json.

## v88 — GUI poll timer ownership

The GUI owns _hotkey_poll_token and hotkey_poll_job. A one-shot closure consumes its token before dispatch. Direct calls invalidate and cancel the old owned timer before draining; _hotkey_poll_active rejects nested calls while processing or scheduling. Each tick still drains at most 20 FIFO events and uses the existing 75 ms delay. One retry follows ordinary after() failure; invalidated callbacks may physically survive failed cancellation but cannot dispatch or schedule. Shutdown invalidates before cancellation and rechecks running/exiting between queue, screenshot fallback, device refresh and reschedule. Total scheduler failure leaves the poller stopped, reports best effort, and permits explicit manual recovery; no worker-thread Tk or infinite retry. A live hidden Tk timer ownership smoke was also run.

Приёмка v88: 51/51 twice, 15 targeted tests, 150 repeated executions, isolated hidden Tk poll and frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v88-build-lnbwxy2f/FINAL_ACCEPTANCE.json.

## v89 — shutdown cleanup orchestration

Deferred recording exit preserves _exit_after_finalize, guards duplicate reentry while stop is requested, rechecks recording/finalizing/exiting before stop and releases the guard in finally. Idle shutdown sets _exiting and running before diagnostics. Diagnostic exceptions are best effort; watchdog cancellation and existing resource cleanup continue independently. Snapshot and crop worker joins use existing bounded timeouts independently; frozen-image cleanup still follows. GUI status is separated from worker creation; actual thread-start failure uses the existing synchronous fallback. Native process cleanup order and ownership checks unchanged. Completion notification is not proof every resource was released. Native hangs, failure of completion polling, failed actual stop and unreleased child processes remain separate risks.

Приёмка v89: 52/52 twice, 24 targeted tests, 240 repeated executions, isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v89-build-re07g5gi/FINAL_ACCEPTANCE.json.

## v90 — shutdown completion poll

LifecycleMixin.exit_app retains an explicit GUI-owned completion-resume closure while asynchronous cleanup is pending. A private one-shot token is consumed before delivery; an active guard excludes reentrant calls, even while scheduling. At most two after(100) attempts per pump; scheduler failures invalidate the attempt before diagnostic reporting, including callbacks registered before a raised exception. The worker only sets the existing completion Event. The GUI claims completion and clears the resume reference before attempting destruction. Repeated explicit GUI-side exit calls are inert while a valid timer is pending; after total scheduling failure they may rearm or finish once the worker has completed. Calls from other threads cannot resume Tk polling. Complete scheduler failure does not guarantee a reachable UI retry, native hangs or successful native destroy. Recording save deferral, pause-transition retry and cleanup ownership remain unchanged.

Приёмка v90: 53/53 twice, 15 targeted tests, 150 repeated executions, hidden Tk completion smoke and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v90-build-7px1vcrp/FINAL_ACCEPTANCE.json.

## v91 — deferred exit during pause transitions

The existing 250 ms deferred exit poll is GUI-owned by _exit_retry_token and _exit_retry_job. Consume before invoking exit; invalidation precedes native cancellation. _exit_pause_retry_active blocks nested feedback, cancellation and scheduling. Retry ordinary scheduler failure at most once; a stale callback registered before an exception cannot claim a later attempt. A transition ending during feedback or scheduling re-enters the existing save/exit state machine, never forces stop while transitioning. Manual exit after transition retires a prior retry. Permanent scheduling failure leaves the exit intent set and permits explicit manual retry; automatic recovery without a reachable UI retry is not guaranteed. Native transition/recording pipeline, v90 completion poll and child ownership unchanged.

Приёмка v91: 54/54 twice, 17 targeted tests, 170 repeated executions, hidden Tk pause exit smoke and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v91-build-9uyjmxop/FINAL_ACCEPTANCE.json.

## v92 - finalization exit handoff

The GUI completion guard _finish_stop_active prevents repeated or nested finish and defers real exit_app requests during finalization feedback. Optional diagnostics and status failures cannot block the exit handoff. Re-read exit intent before presenting results, revealing the output folder, or restarting meters. _finalize_exit_token owns the accepted after_idle callback; at most two registration attempts, invalidate a failed registration, consume before delivery, and check session identity, idle and shutdown state. A synchronous callback before registration returns is only recorded, not delivered before registration success. Transfer the pending intent to the token only after successful registration; total failure preserves intent and does not restart meters. Explicit user exit remains available if the GUI is responsive. Existing media publication, capture, native process ownership, pause and shutdown completion timers unchanged. Worker-to-GUI completion delivery, stale worker results, native hangs and physical hardware remain separate risks.

v92 acceptance: 55/55 twice, 20 targeted tests, 200 repeated executions, hidden Tk finalization exit smoke and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v92-build-fs22i064/FINAL_ACCEPTANCE.json.

## v93 - recording worker diagnostic isolation

The stop worker must stop the current segment and preserve the true save outcome regardless of exceptions from optional diagnostics. Initial, final, no-ffprobe warning, log embedding and error logging are independently best effort. A failure during post-publication reporting or staging-directory cleanup cannot invalidate an already committed file. Primary save errors retain their reason and staged data even if quarantine reporting or inspection fails. Strict media and timing validation, the existing explicit no-ffprobe policy, atomic collision-safe publication and process ownership remain unchanged. No new Tk calls. Worker-to-GUI scheduling failure, stale results and native hangs remain separate risks.

v93 acceptance: 56/56 twice, 16 targeted tests, 160 repeated executions and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v93-build-mdcdooac/FINAL_ACCEPTANCE.json.

## v94 - recording stop worker to GUI delivery

The GUI creates _RecordingStopDelivery before starting the save worker and passes the token explicitly. It carries session identity, GUI thread identity, and locked one-shot pending overlay/finished phase results. The worker no longer calls root.after directly for overlay stop or terminal completion. RecordingStopEvent is a typed queue hint, handled by gui_dispatch; the existing GUI poll also checks bounded fallback for put_nowait exceptions (including enqueue-then-raise). No lock is held during queue publication or GUI callbacks. Terminal claim also takes any pending overlay stop before applying the result; optional overlay errors do not suppress terminal delivery. Claims check token identity, session, finalizing, running/exiting, and GUI thread. True exit invalidates ownership; duplicate, stale and shutdown results are ignored. Prior validation, publication, v92 exit deferral and v93 diagnostic behavior remain unchanged. A functioning GUI poll or explicit GUI pump is necessary; total scheduler failure, queue hangs, native hangs, launch failures before a worker runs and other worker/Tk paths are not solved. Physical devices NOT_VERIFIED.

v94 acceptance: 57/57 twice, 14 targeted tests, 140 repeated executions, hidden Tk worker handoff 3/3 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v94-build-bsf5rbig/FINAL_ACCEPTANCE.json.

## v95 - recording stop launch transaction

GUI stop_recording guards reentry during snapshot, launch and rollback. Read required output/encoder/audio values before claiming finalization, recheck session and any new pause/start transition. Isolate optional diagnostic/widget/timer errors. Create the v94 delivery token before launch. At most two constructor/start attempts: a per-attempt entry/revocation gate under the token lock distinguishes pre-entry failure from an exception after worker entry. A revoked late callback is inert, and an entered worker retains its handle and is never retried. No lock is held across Thread.start, worker media operations, logs or GUI callbacks. Cancel existing timers only after accepted launch. If both attempts fail before entry, preserve process, segments and recording/paused flags, restore prior save snapshot and previous thread handle, retire the delivery token, restore controls and commit is_finalizing=False before the indicator trace. Preserve exit intent. Do not restart a consumed auto-stop or an initiating watchdog; only rearm a previously owned watchdog consumed during launch. Manual stop/exit retry is available if GUI remains responsive; no synchronous save and no new forced termination. Native thread hangs, other worker launch/dispatch paths, complete GUI poll failure and native control restoration failure remain separate risks. Physical devices NOT_VERIFIED.

v95 acceptance: 58/58 twice, 25 targeted tests, 250 repeated executions, hidden Tk stop launch 3/3 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v95-build-2sc44b6e/FINAL_ACCEPTANCE.json.

## v96 - pause worker GUI handoff

The GUI creates a unique _PauseDelivery for each pause transition before worker launch, and passes it explicitly to the worker. It carries session identity, GUI thread identity, and a lock-protected one-shot result. The worker does not call root.after for pause completion; it publishes PauseResultEvent as a queue hint. If put_nowait raises (including enqueue-then-raise), the existing bounded GUI poll checks the pending fallback. No lock is held during queue operations or GUI callbacks. Only the GUI owner can claim the result; check token identity, recording/session/transition flags, startup/finalization/shutdown and paused state before admission. Retire the token before applying the existing completion method or deferred stop; true exit invalidates it. Preserve primary close/commit error before optional logging; no new success on failure. Existing duration commit, pause completion, auto-stop, save-before-exit, v94 stop transport and v95 stop launch semantics are unchanged. No physical capture changes. Pause thread construction/start errors, other worker paths, total GUI poll failure, queue hangs, partial media close errors and native hangs remain separate risks. Physical devices NOT_VERIFIED.

v96 acceptance: 59/59 twice, 15 targeted tests, 150 repeated executions, hidden Tk pause handoff 4/4 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v96-build-4ttosy8r/FINAL_ACCEPTANCE.json.

## v97 - pause worker launch transaction

GUI pause_recording uses _pause_launch_active to guard recursive pause requests through admission, launch and rollback. It installs the v96 session-owned delivery token before optional feedback. At most two constructor/start attempts: per-attempt entry/revocation state protected by the token lock distinguishes pre-entry failure from an exception after entry; revoked late targets are inert, an entered worker retains its handle and is never retried. No lock is held across Thread.start, worker media operations, logs or GUI callbacks. Optional diagnostic/widget/timer failures cannot skip launch; the recording watchdog is cancelled only after accepted launch. If both attempts fail before entry, preserve the current segment, process, recording flags and prior thread handle; retire token, clear transition before UI feedback, and restore controls. Preserve original auto-stop deadline, rearm only a previously owned watchdog consumed during launch; consume pending auto-stop or deferred stop/exit intent once, without waiting for a nonexistent worker. No synchronous segment closure. Pause worker and its v96 result delivery, v95 stop launch, media and timing remain unchanged. Other launch paths, total GUI poll failure, queue/native hangs, partial media closure, and native control restoration failures remain risks. Physical devices NOT_VERIFIED.

v97 acceptance: 60/60 twice, 23 targeted tests, 230 repeated executions, hidden Tk pause launch 4/4 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v97-build-x5f6qg5s/FINAL_ACCEPTANCE.json.

## v98 - resume transition completion

GUI resume_recording claims the existing pause transition before optional feedback, with _resume_transition_active preventing recursive resume. Session, recording state and shutdown gates are rechecked before startup and before committing completion; stale feedback does not update a replacement session or overwrite finalization. start_new_segment is invoked once and retains all media startup and cleanup responsibilities; no retry or process ownership changes. Preserve the primary startup exception independently of optional logging. Commit is_paused and is_pause_transitioning before delivering any pending stop, timer or save-before-exit intent; coalesce pending auto-stop with deferred manual stop/exit on both success and failure. On ordinary failure retain paused state and restore controls; ordinary success restores active state and watchdog. Optional GUI/log/watchdog errors are isolated; feedback rechecks state before subsequent steps. Existing v94/v95 stop worker and v96/v97 pause semantics remain unchanged. Real startup is still synchronous with its existing idle pumping. A failed native startup cleanup may retain a process and remains separately owned; native hangs, other worker paths, full poll failure, failed deferred stop launch and watchdog scheduling failure remain risks. Physical devices NOT_VERIFIED.

v98 acceptance: 61/61 twice, 22 targeted tests, 220 repeated executions, hidden Tk resume transition 4/4 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v98-build-ew16ojbl/FINAL_ACCEPTANCE.json.

## v99 - automatic segment restart completion

GUI _finish_automatic_segment_restart isolates optional failure diagnostics and problem logging from the mandatory salvage path. Capture session and restart generation before startup and check state/session/shutdown again after optional feedback and startup. _restart_completion_active guards recursive completion; calls outside an active restart transition are inert. Preserve the primary close or startup error. start_new_segment is called at most once in an admitted completion and remains responsible for media startup and cleanup; optional recovery-link bookkeeping cannot reclassify a successful media start as failure. Commit transition flags before stop/timer/feedback. On failed recovery, mandatory salvage consumes pending auto-stop intent and retains failure-specific status; on successful recovery coalesce deferred manual stop, pending auto-stop and save-before-exit. Preserve existing failure reason, segment ownership, timing and CoreAudio rollover success status. Isolate optional GUI/log/watchdog errors and stop applying feedback if state or session changes. No change to restart worker launch, result queue or poll transport; stale same-session callback ownership at transport, full scheduler failure, failed actual stop launch, native partial close/startup cleanup and watchdog scheduling failure remain risks. Physical devices NOT_VERIFIED.

v99 acceptance: 62/62 twice, 22 targeted tests, 220 repeated executions, hidden Tk restart completion 4/4 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v99-build-n48ikigh/FINAL_ACCEPTANCE.json.

## v100 - automatic restart launch transaction

GUI request_automatic_segment_restart claims transition before feedback and checks session, generation, queue identity and shutdown before launch. The initial result poll is registered before any restart worker enters; rejected scheduler callbacks cannot authorize media work. At most two constructor/start attempts; a lock-protected entry/revocation gate suppresses late or duplicate entry and never retries an entered worker. Pre-entry total failure cancels the owned initial callback, invalidates late initial callbacks and invokes v99 failure completion to salvage via normal stop. No synchronous segment closure or process ownership changes. Optional diagnostic/widget/watchdog errors are isolated. Existing worker result publication and recurring poll transport remain unchanged; full scheduler failure, queue publication failures, stale recurring callback ownership, native hangs, and actual stop launch failure remain risks. Physical devices NOT_VERIFIED.

v100 acceptance: 63/63 twice, 21 targeted tests, 210 repeated executions, hidden Tk restart launch 4/4 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v100-build-htli6r2v/FINAL_ACCEPTANCE.json.

## v101 - automatic restart recurring poll ownership

GUI _poll_automatic_segment_restart_result rejects stale generation before clearing handles, captures session and queue identity, and gates processing on the current active transition and shutdown state. A recurring callback is authorized only after registration returns and consumes its per-attempt authorization once; failed scheduling retries once, including enqueue-then-raise. Stale callbacks cannot clear another session's handle or consume its queue. Ordinary read failures and malformed generation entries are diagnosed without discarding already selected valid results. Both scheduling attempts failing preserves deferred stop/exit intent but does not restore delivery; worker publication failures, malformed matching payloads, native hangs, and actual stop launch failures remain open. No media or worker ownership change. Physical devices NOT_VERIFIED.

v101 acceptance: 64/64 twice, 16 targeted tests, 160 repeated executions, hidden Tk restart poll 4/4 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v101-build-m8i5auan/FINAL_ACCEPTANCE.json.

## v102 - automatic restart worker publication retry

The automatic restart worker preserves the primary close or duration-commit error before optional logging. It retries only result publication (at most three put_nowait attempts), not segment closure or timing commit. Full queue eviction, concurrent empty queue, transient eviction/publication failure and enqueue-then-raise are handled; the v101 GUI poll still selects only the current generation/session and applies completion once. No new worker-to-Tk call or media ownership change. All attempts failing can still lose delivery; complete recurring scheduler failure, malformed matching payloads, native hangs and actual stop launch failure remain open. Physical devices NOT_VERIFIED.

v102 acceptance: 65/65 twice, 12 targeted tests, 120 repeated executions, hidden Tk restart worker 5/5 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v102-build-0ipuamrz/FINAL_ACCEPTANCE.json.

## v103 - automatic restart result ownership and fallback

Restart result belongs to a one-shot token capturing generation, recording session, result queue and GUI thread. Worker retains primary outcome and publishes token after bounded queue retries return; the queue is a hint, not independent authority. Specialized poll and common GUI pump claim the same token; retirement precedes timer cancellation and identity is rechecked afterward. Old generation/session/queue and non-GUI claims are rejected; true exit retires ownership. No worker Tk calls, protected media/start/close/commit unchanged. A functioning common GUI pump or explicit GUI-thread invocation is required when the specialized scheduler fails; native hangs and total loss of all GUI scheduling without a reachable invocation remain open. Physical devices NOT_VERIFIED.

v103 acceptance: 66/66 twice, 15 targeted tests, 150 repeated executions, hidden Tk restart delivery 6/6 and isolated frozen GUI 10/10. Physical devices NOT_VERIFIED. Evidence: work/v103-build-piuosdas/FINAL_ACCEPTANCE.json.

## v105 — доставка результата запуска

Общий цикл `process_hotkey_actions` проверяет также однократный ответ `_segment_launch`. Поток не регистрирует callbacks Tk. GUI освобождает очередь перед продолжением и проверяет сессию. При ошибке запуска потока право входа отзывается только до фактического начала работы. Подробнее в [контракте записи](recording.md).
