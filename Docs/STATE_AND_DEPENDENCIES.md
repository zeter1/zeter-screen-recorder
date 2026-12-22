# Состояния, потоки и зависимости

Назначение: точка входа для задач на гонки, переходы и зависания. Это карта существующего поведения, не обещание формальной машины состояний. Проверяй прямые вызовы по [индексу кода](generated/CODE_MAP.md).

## Состояния сессии

| Состояние | Условия / переход | Владелец |
|---|---|---|
| Idle | Нет is_starting, is_recording, is_finalizing | app.py, recording_session.py |
| Preparing/countdown | is_starting; is_recording может уже быть True | recording_session.py, instant_buffer.py |
| Recording | is_recording, не is_paused и не переход | recording_session.py, recording_control.py |
| Pause transition | is_pause_transitioning; закрытие сегмента в worker | recording_control.py |
| Paused | is_recording и is_paused; нет активного сегмента | recording_control.py |
| Resume | Флаг перехода удерживается до ответа потока запуска | recording_control.py, recording_session.py |
| Запуск сегмента | GUI готовит команду и получает результат через _segment_launch. Поток запуска создаёт FFmpeg и проверяет его готовность | recording_session.py, screenshots_hotkeys.py |
| Finalizing | is_finalizing; worker сохранения; UI опрашивает результат | recording_control.py, finalize.py |
| Recovery | Watchdog ожидает/восстанавливает capture, только в рамках текущей сессии | processes.py, recording_control.py |
| Exit pending | _exit_after_finalize; отмена старта или сохранение до выхода | lifecycle.py, recording_control.py |
| Exiting | _exiting, running=False; отмена callbacks; cleanup worker, затем root.destroy | lifecycle.py, main.py |

Не заменяй эти флаги одним enum в одной большой правке: они одновременно описывают разные аспекты (состояние записи, переход, жизненный цикл). Сначала выделяй типизированные read-only snapshots, проверяй переходы и только потом меняй источник истины.

## Типизированный снимок v61

В v62 can_start используется в start_recording без изменения старой логики. AppSettings описывает известные нормализованные ключи, ProcessRegistry обслуживает существующие lock/child set/metadata; никаких дополнительных источников истины. См. [настройки](contracts/settings.md), [процессы](contracts/processes.md), [запись](contracts/recording.md).

`recording_state.RecordingState` — frozen dataclass, принимает `RecordingFlags` Protocol. В GUI-потоке создаётся снимок пяти флагов; он не держит ссылку на приложение и не читает Tk vars. `RecordingPhase` — проекция для навигации и диагностики, не единственный источник истины. `can_toggle_pause / can_pause / can_resume` применяются в реальных методах recording_control. Проверены все 32 сочетания флагов; существующие поля и порядок изменения не заменялись. Не передавай этот снимок как разрешение на действие после асинхронного перехода: перечитай состояние.

## Контракты и владение

v63: recording_settings_snapshot — immutable Mapping, исходные Tk vars и persisted dict остаются владельцами настроек. История — one worker + generation token, Tk применяет только актуальный результат. child_processes_lock защищает одновременно spawn/register и shutdown gate; не держать его во время ожидания/terminate.

| Данные | Кто пишет | Кто читает | Граница |
|---|---|---|---|
| recording_session_id, segments | recording_session, recording_control, finalize | diagnostics, audio, process watchdog | Сессия: не применять результаты старых токенов |
| process, child_processes | processes, recording_session/control | lifecycle, watchdog | process_lock, child_processes_lock; проверять гонку регистрации при выходе |
| current_segment_media_seconds, progress samples | FFmpeg progress reader | timer, timing, recording_control | recording_progress_lock и токен текущего процесса |
| recorded_seconds / recorded_wall_seconds | recording_control, recording_session | timer, diagnostics | Счётчики медиа и wall clock не взаимозаменяемы |
| settings, runtime snapshot | settings, GUI | capture, audio, workers | GUI читает Tk vars; worker получает обычные значения |
| segment audio alignment | segment_audio / recording_control | finalize, diagnostics | Сверять сегмент и время; не скрывать отсутствие звука |
| trim metadata | file_tools worker | GUI poll и media_export | VideoMetadata: конечная положительная длительность и фактический codec |
| source manifest | shared / source_inventory | problem_logs, AI | Только main.py, launcher и screen_recorder/**/*.py |

## Направление зависимостей

```text
main -> app / mixins
GUI -> recording_session / recording_control -> capture_commands / processes / segment_audio
recording_control -> finalize / timing
diagnostics -> progress samples / timing / diagnostic_rules
file_tools -> media_export (pure) / managed process
shared -> source_inventory (pure)
```

Это концептуальная карта; не импортируй mixins друг из друга. Реальные ссылки, сигнатуры, MRO и прямые self-вызовы ищи в [source_index.json](generated/source_index.json). AST не видит всех динамических вызовов, callback, getattr и внешних API. Проверяй конкретных callers.

## Проверки

- `verify_recording_publication.py`: выход при неудачном старте, переходы, watchdog.
- `verify_interaction_latency.py`, `verify_ui_responsiveness.py`: задержки/GUI.
- `verify_ai_maintenance.py`: источник диагностических файлов, экспорт, таймер, очистка.
- Полный gate: `python scripts/check_project.py --full`; аппаратная проверка отдельно в [07](07_DEVELOPMENT_AND_TESTING.md).

v65: audio_meter_lock (RLock) защищает согласованность audio_meters_running/audio_meter_generation/audio_meter_processes/_pending_meter_cleanup. GUI управляет переходами start/stop, workers публикуют только актуальную generation. Pending cleanup — очередь повторного dispatch, не второй глобальный owner. Не ждать процесс под lock. Preflight thread reference управляется _ensure_preflight_worker; горячие клавиши сохраняют failed handles до подтверждённого освобождения.

v72: detached post-save visual worker получает session paths/FPS/timing через context; запрещён fallback к активной сессии при update_shared_state=False. Отсутствующие измерения не подтверждают норму. Managed process ownership не менялся.

v73: _RawFrameReader owns stdout and bounded queue; analyzer owns process cleanup through managed registry. Post-save cancel token signals, latest worker updates busy only at completion. Frozen sidecar writes use same-directory atomic staging, no mkdir; write failures recorded separately from visual decode.

v74: App хранит закрытый WebcamPreviewWindow до завершения worker и освобождения capture/managed child/reader. Tk snapshot создаётся GUI, worker/reader публикуют bounded queues под коротким delivery lock; GUI polling и callbacks не меняют чужого владельца. Managed process registry остаётся основным владельцем дочернего FFmpeg. Native capture.release выполняется только worker.

v75: FFmpeg preview reader owns stdout separately from managed process, close success clears stream ref; failed close retains ref and logs even if supervisor already finished. Timeout/publish atomic under delivery lock. Annotation _destroyed marks invalid owner before cancel, cached rect cleared under lock, stale periodic/layout work drops. Recording reset attempts independent operations.

v76: AnnotationOverlay lifecycle is GUI-owned, invalid owner retained on cleanup failure; App attaches owner before initialize_ui. _pen_generation guards AnnotationEscapeEvent across activation/reset/destroy; producer reads ordinary fields only, GUI checks identity/generation. Destroy tracks owned windows, Escape handle, variable trace IDs and own audio combo refs; failures remain retryable and block duplicate owner.

v77: AnnotationOverlay владеет pending activation token, GUI after job, virtual rect и windows; readiness проверяется в GUI. Drawing coordinates преобразуются относительно actual Canvas root; cached control rects остаются глобальными. Failed cleanup сохраняет handles; no duplicate owner. Capture/audio dependencies unchanged.

v78: AnnotationOverlay owns _toolbar_record_action/_toolbar_record_job and _toolbar_record_running (GUI only); App remains owner of recording_session_id and transition flags. _toolbar_hide_generation protects timer cancellation/replacement. Stop invalidates pen/layer generation before queueing and leaves failed native window handles owned. No changes to worker state or capture dependencies.

v79: problem log size pending/token and cleanup pending are GUI-owned; workers deliver completion through existing queue. Start failures release claims, stale results ignored. Retention snapshot and recording/shutdown checks precede cleanup launch. Filesystem ownership and deletion rules unchanged.

v80: cleanup worker snapshots active path ownership and rechecks current active paths before deletion. Known post_diagnostics_running cancels cleanup; old detached worker registry not introduced. Successful-session cleanup remains GUI-side, requires closed live route and unchanged session owner; clears references after confirmed removal, independent of status refresh.

v81: preflight_thread is admitted by GUI-only _ensure_preflight_worker; _preflight_should_stop observes running, _exiting and process registry shutdown. _ffmpeg_ok_cache is written only after nonzero/zero -version outcome when shutdown has not been observed. Optional process diagnostics do not own execution or child references; _run_owned_process/_spawn_owned_process still own registry lifecycle. Disk checks run before recording, preserve known low-space result across other volume failures.

v82: start_managed_process logs independently from _spawn_owned_process; child_processes/_process_meta ownership is released only after confirmed process.poll() != None. _process_shutdown_started remains the lock-protected admission gate. Failure of optional diagnostic callbacks cannot change spawn outcome or remove registry references.

v83: _run_owned_process observes exit before cleanup; child registry is retained on uncertain poll and each confirmed-exit stream close is independent. force_shutdown_child_processes seals registration then attempts each child without holding the registry lock across termination/logging. PID fallback uses fresh poll observation; no atomic identity guarantee.

v84: _encoder_support_cache, _encoder_option_support_cache, _filter_support_cache and _input_format_support_cache distinguish unknown (key absent) from recognized supported/unsupported results (True/False). _probe_ffmpeg_capability performs no process work from GUI and avoids publication after observed shutdown. Other existing writers, e.g. WASAPI unknown-input handling, unchanged.

v85: _auto_stop_after_id is consumed once before delivery, _pending_auto_stop_generation is separately consumed after transition, and _auto_stop_generation invalidates stale work before native cancellation. No new application state fields. Countdown owns local Toplevel until finally; native window failure remains unconfirmed.

v86: _screenshot_request_token owns _ScreenshotDelivery.pending; _screenshot_phase is GUI-owned (scheduled, snapshot, selecting, selection_result, copying); _screenshot_finishing prevents reentry during restoration. No change to recording ownership.

v87: _hotkey_recovery_generation is GUI-owned and invalidates closures before native cancel. Callback timestamp/generation commit only on successful put; temporary capture result-sent reset is generation-checked. No change to recording ownership.

v88: _hotkey_poll_token / hotkey_poll_job are GUI-owned; _hotkey_poll_active guards drain and scheduling. Exit invalidates before native cancellation. No change to recording ownership.

v89: _exit_recording_request_active guards duplicate deferred stop; idle _exiting/running claimed before logging; native ownership unchanged.

v90: _exit_completion_resume is GUI-owned, cleared before destruction; private pending token, active and finished guards own completion delivery; worker only sets Event.

v91: _exit_retry_token and _exit_retry_job are GUI-owned; _exit_pause_retry_active guards feedback, cancellation and scheduling. Existing save-before-exit flags preserved.

v92: _finish_stop_active guards UI feedback and deferred exit; _finalize_exit_token identifies the accepted idle callback. Session, idle and shutdown checks precede delivery. Existing save-before-exit flags preserved.

v93: save_success changes only after successful atomic publication. Primary error_text is captured before best-effort exception logging; quarantine failure preserves staged data and original error. Existing state fields and process ownership unchanged.

v94: _recording_stop_delivery is GUI-owned, captures session and GUI thread identity; worker publishes phase results under token lock. GUI claims once, checks current state before delivery, and retires token on terminal completion or true exit. No media state or process ownership changes.

v95: _stop_launch_active is GUI-owned and excludes recursive stop during snapshot/launch/rollback. Per-attempt allowed/entered values under delivery.lock arbitrate entry and retry. Existing is_finalizing, process and segment ownership retained; commit rollback before indicator trace. Deferred exit intent preserved.

v96: _pause_delivery is GUI-owned and unique to each pause attempt; session and GUI identity gate result consumption, token lock protects publication/claim. True exit invalidates token. Existing transition flags, deferred stop and auto-stop behavior retained.

v97: _pause_launch_active is GUI-owned and excludes recursive pause during admission/launch/rollback; entry/revocation under delivery.lock. Restore prior thread handle, retire token and clear transition on total pre-entry failure. Media ownership unchanged.

v98: _resume_transition_active is GUI-owned and excludes recursive resume during admission/startup/completion. Session/shutdown/recording gates protect completion. Deferred stop/auto-stop/exit intent delivered once on both outcomes; paused state retained on startup failure.

v99: _restart_completion_active is GUI-owned and excludes recursive completion. Snapshot restart generation/session before startup, gate feedback after state changes. Failed recovery always requests salvage, pending timer consumed; successful recovery coalesces timer, stop and exit.

v100: _restart_launch_active is GUI-owned; session/generation/queue gate protects admission; initial poll callback authorized once; worker gate prevents revoked entry.

v101: recurring restart polling only consumes current session queue; stale callbacks cannot clear a newer handle; total schedule failure preserves deferred intent.

v102: restart worker uses existing result queue and generation/session payload; transient failures retried, permanent rejection remains open.

v103: restart delivery ownership binds generation, session, queue and GUI thread; one-shot claim and retirement before cancellation. Protected recording_session unchanged.

## v106 — состояние звука в сегменте

`live_audio_tracks` содержит только открытые источники текущего сегмента. Tk выбирает источник и громкость, обработчик захвата получает обычные значения. Блокировка источника защищает переключение, отсечение старых отсчётов и пик уровня. Потоки не пишут в Tk. При паузе или остановке обработчик завершения отсоединяет карту, дожидается потоков и регистрирует каждый WAV с его привязкой к видео. Сведения о втором источнике остаются вместе с основной записью при восстановлении видеосегмента. Подробности в [паспорте звука](contracts/audio.md).
