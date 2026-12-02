# Известные ограничения и задачи

Этот файл отделяет воспроизведённые дефекты от технического долга.

| ID | Статус | Описание / доказательство |
|---|---|---|
| AUD-62-01 | исправлено в v62 | Повреждённая строка истории скрывала последующие; verify_history_integrity.py |
| AUD-62-02 | исправлено в v62 | Убрать из списка сразу возвращало файл; исключения переживают перезапуск, media не удаляется |
| AUD-62-03 | исправлен воспроизведённый случай | Усечённый MKV проходил проверку; теперь packet scan + stderr error + первый кадр. Полный decode не выполняется для каждого файла |
| DEBT-01 | исправлено в v63 | Сканирование папки и проверки наличия в worker; generation token, coalescing, тест медленного диска. Первичный JSON и его запись остаются небольшими синхронными операциями |
| DEBT-02 | частично | [EXCEPTION_MAP](generated/EXCEPTION_MAP.md): автоматическая triage-классификация по контексту, v64: [ревью критических контекстов](EXCEPTION_REVIEW_V64.md), четыре подтверждённых error-path дефекта исправлены. Не считать оставшиеся обработчики безопасными без индивидуальной проверки |
| DEBT-03 | частично | Точная обрезка H.264/AAC MP4 реализована и проверена; удаление в корзину отдельно |
| DEBT-04 | основная проблема исправлена в v63 | Оба managed process API используют единое владение и shutdown gate; immutable session settings snapshot. Миграция всех общих полей в самостоятельные сервисы не завершена |
| DEBT-05 | открыто | Нагрузочные аппаратные сценарии, hotplug, несколько мониторов, DPI и длительные записи |
| DEBT-06 | открыто | Пин версий всех зависимостей с повторной сборкой и проверкой обеих версий Python |
| DEBT-07 | открыто | Валидация всех декодированных кадров/аудио, адаптивная проверка огромных или медленных файлов |

| AUD-64-01 | исправлено | Ложное сообщение успешной миграции settings при отказе atomic_write_text; verify_settings_recovery.py |
| AUD-64-02 | исправлено | Ошибка diagnostic_log теряла горячую клавишу; verify_maintenance_v64.py |
| AUD-64-03 | исправлено | Сбой одного terminate прерывал очистку остальных; verify_maintenance_v64.py |
| AUD-64-04 | исправлено | Поздняя регистрация теряла ownership при отказе завершения; verify_maintenance_v64.py |

| AUD-65-01 | исправлено | Ненулевой FFmpeg -version в check_ffmpeg/preflight_worker считался успехом |
| AUD-65-02 | исправлено | Failed Thread.start preflight скрывал ошибку и оставлял thread reference |
| AUD-65-03 | исправлено | Ошибка remove_hotkey/unhook теряла handle и могла допустить новую регистрацию |
| AUD-65-04 | исправлено | Failed meter cleanup dispatch терял ссылку; теперь retry |
| AUD-65-05 | исправлено | Ошибка Thread.start одного meter source прерывала запуск второго; stale generation не может заменить актуальный процесс |

| ID | Статус | Описание |
|---|---|---|
| AUD-66-01 | исправлено в v66 | Неразборчивый JSON истории перезаписывался; backup и сохранение оригинала |
| AUD-66-02 | исправлено в v66 | Отказ записи изменял историю в памяти |
| AUD-66-03 | исправлено в v66 | Thread.start блокировал экспорт |
| AUD-66-04 | исправлено в v66 | Failed termination export/probe терял ownership |
| AUD-66-05 | изменение поведения | Корзина вместо unlink; ограничения локального тома и reparse paths |

| ID | Статус | Описание |
|---|---|---|
| AUD-67-01 | исправлено | Логирование могло пропустить обновление WAV mapping/sidecar |
| AUD-67-02 | исправлено | Временный отказ чтения истории мог привести к потере прежних записей |
| AUD-67-03 | исправлено | Невалидный hidden мог заменить хороший backup |
| AUD-67-04 | исправлено | При отказе logger ошибка probe могла не дойти до GUI |

| ID | Статус | Описание |
|---|---|---|
| AUD-68-01 | исправлено | Pending device refresh мог остановить GUI poller |
| AUD-68-02 | исправлено | Очередь могла обработать событие при shutdown |
| AUD-68-03 | исправлено | Двойной отказ логирования мог потерять callback или последующие события |
| AUD-68-04 | защита добавлена | Generation для событий старой регистрации и дедупликации |

| ID | Статус | Описание |
|---|---|---|
| AUD-69-01 | исправлено | Initial after failure запускал export/probe без работающего poller |
| AUD-69-02 | исправлено | Repoll failure оставлял busy, устаревшие callbacks могли открыть UI |
| AUD-69-03 | исправлено | Status widget failure оставлял busy |
| AUD-69-04 | исправлено | Mutable export command могла измениться после запуска |
| AUD-69-05 | исправлено | При закрытии export poller не снимал busy |

| ID | Статус | Описание |
|---|---|---|
| AUD-70-01 | исправлено | Initial/re-poll scheduler failure мог оставить history scan busy |
| AUD-70-02 | исправлено | Hint failure мог оставить history scan busy |
| AUD-70-03 | защита добавлена | Cancel history scan при shutdown |
| AUD-70-04 | исправлено | Thread.start failure терял device refresh pending |
| AUD-70-05 | исправлено | Logger failure мог потерять completion устройства |
| AUD-70-06 | исправлено | Webcam parser или audio GUI failure мешали другому независимому результату |

| ID | Статус | Описание |
|---|---|---|
| AUD-71-01 | исправлено | Logger failure мог потерять успешно установленный backup handle |
| AUD-71-02 | исправлено | Logger failure прерывал освобождение остальных handles или native stop |
| AUD-71-03 | исправлено | После release могли исполняться queued callbacks прежнего поколения |
| AUD-71-04 | исправлено | Callback и результат предыдущего выбора клавиши могли завершить новый выбор |
| AUD-71-05 | исправлено | Native timeout мог оставить конфликтующий fallback |
| AUD-71-06 | защита добавлена | Новая регистрация и capture hook при shutdown запрещены |

| ID | Статус | Описание |
|---|---|---|
| AUD-72-01 | исправлено в v72 | Detached visual worker мог записать candidates в другую сессию и использовать её FPS |
| AUD-72-02 | исправлено в v72 | Пустой или усечённый rawvideo ошибочно считался успешным |
| AUD-72-03 | исправлено в v72 | Ошибка FFmpeg log меняла decode status или скрывала исходный exit |
| AUD-72-04 | исправлено в v72 | Отсутствие timing/progress считалось положительным измерением |
| AUD-72-05 | исправлено в v72 | Уже отменённая visual job запускала FFmpeg |
| DEBT-72-01 | исправлено в v73 | Отмена при заблокированном stdout.read/ожидании, Thread.start failure, terminal status при отмене; отказ terminate отмечается отдельно |

| ID | Статус | Описание |
|---|---|---|
| AUD-73-01 | исправлено | Cancel во время rawvideo read и ожидания процесса |
| AUD-73-02 | исправлено | Thread.start/worker/close failure и отмена оставляли busy или pending report |
| AUD-73-03 | исправлено | Detached decoder писал в активный FFmpeg log |
| AUD-73-04 | исправлено | Отказ записи основного/вспомогательного отчёта объявлялся успехом |
| DEBT-73-01 | открыто | OS-level отказ terminate не гарантирует остановку процесса; managed registry сохраняет ownership, reader daemon может ждать OS EOF. Проверены реальные synthetic child и injected failure, не зависший аппаратный драйвер. |

| AUD-74-01 | исправлено в v74 | Worker Tk access, GUI release/join, потеря владения при failed release, повторное открытие и stale callbacks; verify_webcam_v74.py |
| AUD-74-02 | исправлено в v74 | Бесконечные неудачные чтения OpenCV, cancelled frames, partial/EOF FFmpeg; bounded status/frame, reader supervisor и cancellation |
| DEBT-74-01 | открыто | Native OpenCV constructor/read/release может зависнуть без ограничения ОС. GUI закрывается, новый owner блокируется; для принудительной остановки необходима процессная изоляция. Физический hotplug, device mapping, реальная камера и OS-level termination NOT_VERIFIED. При неосвобождённом ресурсе может понадобиться перезапуск. |

| AUD-75-01 | исправлено в v75 | FFmpeg timeout/conversion race and lost stdout ownership on failed/late close; verify_ui_edges_v75.py |
| AUD-75-02 | исправлено в v75 | Annotation empty rect, right/bottom edge, bridge through control, stale periodic/layout/toolbar callbacks and reset cleanup failures |
| DEBT-75-01 | открыто | Native OpenCV isolation, failed annotation Escape unhook ownership/stale escape delivery, multi-monitor overlay geometry, DPI, complete window destroy failures and undo semantics; hardware NOT_VERIFIED. |

| AUD-76-RED | исправлено в v76 | Failed Escape unhook loses handle/owner, stale queued/callback Escape, failed window destroy loses handle, failed show drops owner without cleanup. 6/6 RED на точной v75; work/v75-ui-edges-5b1872xx/NEXT_ESCAPE_RED.log. |

| AUD-76-01 | исправлено в v76 | 12 исходных Escape/annotation ownership failures + 3 реальных Tk trace/combo repro; verify_annotation_v76.py |
| DEBT-76-01 | открыто | Native unhook и simultaneous withdraw/destroy failure, virtual desktop geometry/DPI, stale untagged legacy Escape, прочие deferred toolbar commands; physical hooks NOT_VERIFIED. |

| AUD-77-RED | исправлено в v77 | Overlay and blocker use primary screen extent; global coordinates not translated to canvas; failed transparency + destroy loses window; alpha failure leaves pen active; rapid stroke jumps across controls. 6/6 RED на точной v76; work/v76-annotation-owner-h_6pz669/NEXT_GEOMETRY_RED.log. |

| AUD-77-01 | исправлено в v77 | Canvas может оставаться 1x1 до обработки событий Tk; bounded GUI retry, stale token protection, blocker activates only after mapped correct geometry. 23 tests. |
| DEBT-77-01 | открыто | Mixed-DPI physical monitors/hotplug/full-screen input interception, simultaneous native window failures, remaining drawing/undo/cleanup and legacy Escape. No native release guarantee. |

| AUD-78-RED | исправлено в v78 | Clear failure leaves stroke; deferred stop and scheduler failure leave mouse blocker; stale start/pause callbacks target replaced owner; failed autohide cancellation lets old callback drop new job. Six failures on exact v77, all actions mocked. work/v77-geometry-wi4zv9wh/NEXT_ANNOTATION_RED.log. |

| AUD-78-01 | исправлено в v78 | Deferred Start/Pause/Stop owner+session+state guards and duplicate delivery, Stop priority, independent hide before scheduler, autohide generation, clear failure; verify_annotation_v78.py. |
| DEBT-78-01 | открыто | Native simultaneous withdraw/destroy failure, physical hooks/multi-monitor/DPI and full-screen input interception, remaining layout/feedback callbacks; problem log lifecycle and native OpenCV isolation separate. |

| AUD-79-RED | исправлено в v79 | Problem log size pending survives status/Thread.start failure; size worker loses terminal result on logger failure; cleanup Thread constructor failure leaves token; cleanup worker loses error result on logger failure; cleanup completion refresh failure skips warning. Six failures on exact v78, all operations mocked. work/v78-toolbar-zci87t4b/NEXT_PROBLEM_LOGS_RED.log. |

| AUD-79-01 | исправлено в v79 | Pending rollback, stale size token, cleanup constructor/start failure, best-effort diagnostics and independent refresh/notification; verify_problem_logs_v79.py. |
| DEBT-79-01 | открыто | Audit deletion ownership, junction/reparse points, retention/error classification, successful-session deletion confirmation; queue transport failure and hung filesystem I/O not covered by v79. |

| AUD-80-RED | исправлено в v80 | 7 failures on exact v79: active diagnostic retention/delete-all, late ERROR, legacy/current summary, redirected root, false successful deletion; 1 positive control. work/v80-deletion-q843x7dj/RED.log. |
| AUD-80-01 | исправлено в v80 | Checked root/ancestors/tree/identity, active paths, full JSONL scan, error classification, confirmed removal, partial retry and refresh independence; verify_problem_log_deletion_v80.py. |
| DEBT-80-01 | открыто | Path validation is check-before-use, not atomic Windows handle-relative deletion; hostile TOCTOU, concurrent other app instances, untracked detached old post-save workers, hung filesystem calls and queue failures not fully protected. Names are heuristic ownership; manual delete-all intentionally includes foreign regular items inside safe root. Corrupt evidence preserved when retention policies differ and classification is needed. |

| AUD-81-RED | исправлено в v81 | 9 original failures + 11 additional failures of managed-run diagnostics/shutdown on exact v80; work/v81-preflight-fix-frsye3au/RED_all.log. |
| AUD-81-01 | исправлено в v81 | Independent preflight probes, stop gates, retryable thread admission, actual run result/exception independent of logging, independent disk checks; verify_preflight_v81.py. |
| DEBT-81-01 | открыто | start_managed_process Popen logging, capability parsers/cache semantics (negative or transient results), non-atomic preflight stop/cache boundary, countdown and auto-stop delivery, same-anchor volume identity heuristic, GUI synchronous disk I/O, unknown capacity fail-open; no hardware verification. |

| AUD-82-RED | исправлено в v82 | 8 original Popen failures + 3 registry failures reproduced on exact v81; work/v82-popen-fix-oq_9p0jq/RED_all.log. |
| AUD-82-01 | исправлено в v82 | Best-effort Popen diagnostics preserve spawn handle/exception, release registry only after confirmed poll exit; verify_managed_popen_v82.py. |
| DEBT-82-01 | открыто | Caller-specific logging before/after managed Popen, OS-level poll/terminate exceptions and shutdown sweep logger failure, atomic preflight cache publication, capability parser/cache semantics, countdown/auto-stop and synchronous disk checks; hardware NOT_VERIFIED. |

| AUD-83-RED | исправлено в v83 | 9 cleanup failures + 3 PID fallback failures reproduced on exact v82; work/v83-cleanup-fix-kj1okj3k/RED_all.log. |
| AUD-83-01 | исправлено в v83 | Preserve primary managed-run outcome, isolate cleanup/logging per stream and child, recheck liveness before PID fallback, retain unknown child; verify_process_cleanup_v83.py. |
| DEBT-83-01 | открыто | OS-level termination/pipe close may still fail or hang; failed pipe close after confirmed exit is logged, not retried. PID check-before-use is not atomic; process identity race remains. Registry insertion failures and caller-specific paths separate; capability cache, preflight stop/cache boundary, countdown/auto-stop and disk I/O remain. |

| AUD-84-RED | исправлено в v84 | 12 original + 7 additional capability failures reproduced on exact v83; work/v84-capability-fix-nmojoy6e/RED_all.log. |
| AUD-84-01 | исправлено в v84 | Exact capability rows, successful return code, retryable unknown, cooperative shutdown and independent diagnostics; verify_capabilities_v84.py. |
| DEBT-84-01 | открыто | Parser recognizes documented/tested listing shapes, not a proof of complete or untruncated output; other FFmpeg dialects and stale caches after binary change remain. Explicit encoder fallback preference and auto retry admission, version-cache failure, atomic shutdown/cache boundary, countdown/auto-stop and synchronous disk checks separate. Hardware NOT_VERIFIED. |

| AUD-85-RED | исправлено в v85 | 14 original + 4 additional timer failures reproduced on exact v84; work/v85-timers-fix-h_igoq30/RED_all.log. |
| AUD-85-01 | исправлено в v85 | Once-only scheduled/pending auto-stop, shutdown and generation checks across status trace, countdown finally cleanup; verify_timers_v85.py. |
| DEBT-85-01 | открыто | Countdown still uses synchronous Tk update/sleep; native destroy/withdraw failure cannot guarantee window removal. Failed actual stop not automatically retried; timer is consumed before stop. No new automatic retries, no hardware verification. |

| AUD-86-RED | исправлено в v86 | 12 original + 19 additional failures reproduced on exact v85; work/v86-delivery-red-wg8mrhur/RED.log. |
| AUD-86-01 | исправлено в v86 | Screenshot token, result ownership, fallback, diagnostics and GUI restoration; verify_screenshots_v86.py. |
| DEBT-86-01 | открыто | Native operation already running cannot be preempted; total GUI poll scheduling failure, native window/clipboard failure and physical devices NOT_VERIFIED. |

| AUD-87-RED | исправлено в v87 | 22 reproduced failures, 4 controls; work/v87-hotkey-red-expanded-5g4gmxdz/RED.log. |
| AUD-87-01 | исправлено в v87 | Hotkey delivery, temporary capture, registration feedback and startup recovery; verify_hotkey_delivery_v87.py. |
| DEBT-87-01 | открыто | Native WinAPI registration waits remain synchronous; global poll scheduler failure and physical hooks NOT_VERIFIED. |

| AUD-88-RED | исправлено в v88 | 12 reproduced failures, 3 controls; work/v88-poll-red-expanded-28pwwgr7/RED.log. |
| AUD-88-01 | исправлено в v88 | GUI poll token, reentry, cancellation, bounded retry and shutdown gates; verify_gui_poll_v88.py. |
| DEBT-88-01 | открыто | Complete scheduler failure leaves poll stopped; explicit manual recovery supported, automatic recovery not guaranteed. Native Tk failure and physical devices NOT_VERIFIED. |

| AUD-89-RED | исправлено в v89 | 20 reproduced failures, 4 controls; work/v89-shutdown-red-expanded-u7x7nh1d/RED.log. |
| AUD-89-01 | исправлено в v89 | Shutdown cleanup orchestration and diagnostic isolation; verify_shutdown_cleanup_v89.py. |
| DEBT-89-01 | открыто | Shutdown finish scheduler lifecycle, native hangs, unresolved child cleanup failures; hardware NOT_VERIFIED. |

| AUD-90-RED | исправлено в v90 | 10 reproduced failures, 5 controls; work/v90-shutdown-poll-red-expanded-ln708g4p/RED.log. |
| AUD-90-01 | исправлено в v90 | GUI-owned completion poll token, claim, bounded retry and explicit recovery; verify_shutdown_poll_v90.py. |
| DEBT-90-01 | открыто | Pause-transition retry lifecycle, native destroy failure, total scheduler failure without reachable GUI retry, native hangs; hardware NOT_VERIFIED. |

| AUD-91-RED | исправлено в v91 | 14 reproduced failures, 3 controls; work/v91-pause-exit-red-expanded-h082zqja/RED.log. |
| AUD-91-01 | исправлено в v91 | GUI-owned deferred pause exit token, bounded retry, cancellation and state recheck; verify_pause_exit_v91.py. |
| DEBT-91-01 | открыто | Complete scheduler failure, native transition hangs, deferred finalization handoff and native destroy failure; hardware NOT_VERIFIED. |

| AUD-92-RED | fixed in v92 | 17 reproduced failures, 3 controls; work/v92-finalize-exit-red-verified-ytels7ha/RED.log. |
| AUD-92-01 | fixed in v92 | GUI finalization guard, exit intent and idle token ownership, diagnostic isolation; verify_finalize_exit_v92.py. |
| DEBT-92-01 | open | Complete scheduler failure, stale worker-to-GUI completion delivery, native hangs and native destroy failure; hardware NOT_VERIFIED. |

| AUD-93-RED | fixed in v93 | 13 reproduced failures, 3 controls; work/v93-worker-diagnostics-red-b8ozi7uj/RED.log. |
| AUD-93-01 | fixed in v93 | Worker diagnostics no longer invalidate published output or block delivery attempt; preserve primary save errors and staged data; verify_worker_diagnostics_v93.py. |
| DEBT-93-01 | open | Worker-to-GUI Tk scheduling and stale session delivery, native hangs, filesystem quarantine failures requiring recovery; hardware NOT_VERIFIED. |

| AUD-94-RED | fixed in v94 | 11 reproduced failures, 3 controls; work/v94-worker-handoff-red-expanded-byvzai3v/RED.log. |
| AUD-94-01 | fixed in v94 | Stop worker overlay/terminal GUI handoff, queue fallback, session ownership and one-shot claim; verify_worker_handoff_v94.py. |
| DEBT-94-01 | open | Full GUI poll scheduler failure, queue/native hangs, worker launch failure and other worker Tk paths; physical hardware NOT_VERIFIED. |

| AUD-95-RED | fixed in v95 | 22 reproduced failures, 3 controls; work/v95-stop-launch-red-expanded-fgjk9gur/RED.log. |
| AUD-95-01 | fixed in v95 | Stop worker launch transaction with bounded retry and entry ownership; preserve process/segments and retryable state on pre-entry failure; verify_stop_launch_v95.py. |
| DEBT-95-01 | open | Full GUI poll failure, native hangs, other worker launch/dispatch paths, control restoration failures, manual retry after both attempts fail; physical hardware NOT_VERIFIED. |

| AUD-96-RED | fixed in v96 | 12 reproduced failures, 3 controls; work/v96-pause-handoff-red-oh5jahbd/RED.log. |
| AUD-96-01 | fixed in v96 | Pause result handoff, queue fallback, session ownership, one-shot delivery and primary error retention; verify_pause_handoff_v96.py. |
| DEBT-96-01 | open | Pause worker construction/start failure, other worker dispatch, full GUI poll failure, queue/native hangs, partial close failures; physical hardware NOT_VERIFIED. |

| AUD-97-RED | fixed in v97 | 20 reproduced failures, 3 controls; work/v97-pause-launch-red-sik1o4ao/RED.log. |
| AUD-97-01 | fixed in v97 | Pause launch transaction, entry ownership and retryable recording state; deferred stop/auto-stop/exit delivery; verify_pause_launch_v97.py. |
| DEBT-97-01 | open | Other launch/dispatch paths, full poll failure, queue/native hangs, partial close failures, native control restoration; physical hardware NOT_VERIFIED. |

| AUD-98-RED | fixed in v98 | 18 reproduced failures, 4 controls; work/v98-resume-transition-red-5fw3n9uv/RED.log. |
| AUD-98-01 | fixed in v98 | Resume transition completion, stale/reentrant admission, primary startup error, deferred stop/auto-stop/exit delivery; verify_resume_transition_v98.py. |
| DEBT-98-01 | open | Existing synchronous segment startup and native cleanup, failed deferred stop launch, watchdog scheduling failure, other worker paths, full poll failure; physical hardware NOT_VERIFIED. |

| AUD-99-RED | fixed in v99 | 17 reproduced failures, 5 controls; work/v99-restart-completion-red-verified-hir6nnii/RED.log. |
| AUD-99-01 | fixed in v99 | Automatic segment restart completion preserves mandatory salvage across optional diagnostic failure; coalesces pending stop/auto-stop/exit; verify_restart_completion_v99.py. |
| DEBT-99-01 | open | Restart worker launch, queue and poll transport, stale callback ownership at transport, full scheduler failure, native partial close/startup cleanup and failed actual stop launch; physical hardware NOT_VERIFIED. |

| AUD-100-RED | fixed in v100 | 18 reproduced failures, 3 controls; work/v100-restart-launch-red-hj9z3c8d/RED.log. |
| AUD-100-01 | fixed in v100 | Restart launch transaction, initial poll ownership and pre-entry salvage; verify_restart_launch_v100.py. |
| DEBT-100-01 | open | Recurring poll and worker result publication, stale recurring callbacks, complete scheduler failure, native hangs and actual stop launch failure; physical hardware NOT_VERIFIED. |

| AUD-101-RED | fixed in v101 | 13 reproduced failures, 3 controls; work/v101-restart-poll-red-verified-eqzttvbp/RED.log. |
| AUD-101-01 | fixed in v101 | Recurring restart poll ownership, one-shot scheduling, queue read recovery; verify_restart_poll_v101.py. |
| DEBT-101-01 | open | Worker result publication, complete scheduler failure without delivery, malformed matching payloads, native hangs and actual stop launch failure; physical hardware NOT_VERIFIED. |

| AUD-102-RED | fixed in v102 | 9 reproduced failures, 3 controls; work/v102-restart-worker-red-19y_9sai/RED.log. |
| AUD-102-01 | fixed in v102 | Bounded restart worker result publication retry and primary diagnostic error preservation; verify_restart_worker_v102.py. |
| DEBT-102-01 | open | Permanent queue rejection and complete scheduler failure without delivery, malformed matching payloads, native hangs and actual stop launch failure; physical hardware NOT_VERIFIED. |

| AUD-103-RED | fixed in v103 | Three reproduced failures and two controls in separate RED_PUBLICATION.log and RED_SCHEDULER.log under work/v103-restart-delivery-red-mlqulec8. |
| AUD-103-01 | fixed in v103 | Session-owned restart result plus common GUI pump fallback covers permanent queue rejection and total recurring specialized poll rejection; verify_restart_delivery_v103.py. |
| DEBT-103-01 | open | Supersedes delivery loss portion of DEBT-102-01; simultaneous loss of all GUI schedulers without reachable GUI retry, native queue/media hangs, partial close/start cleanup, actual stop launch failure and physical hardware NOT_VERIFIED. |
