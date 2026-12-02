# Навигация ИИ по задачам

Начни с [AGENTS.md](../AGENTS.md) и [AI_QUICK_START.md](AI_QUICK_START.md). Не загружай мегабайтный индекс целиком. Текущая сборка определяется APP_BUILD, а не датой старого отчёта.

## Команды (из корня проекта)

```powershell
python scripts/generate_code_map.py --check
python scripts/check_docs.py
python scripts/audit_silent_exceptions.py --check
python scripts/audit_silent_exceptions.py --category critical_path_review --limit 20
python scripts/inspect_project.py symbol start_recording
python scripts/inspect_project.py callers stop_recording --limit 20
python scripts/inspect_project.py state is_paused
python scripts/inspect_project.py subsystem audio
python scripts/inspect_project.py tests recording
python scripts/inspect_project.py impact recording_control.py
```

Команды возвращают компактный JSON: build, точные пути, строки, сигнатуры, callers, динамические обращения с литеральными именами и явные делегирования. По умолчанию не более 30 строк результатов, --limit 1..200. Код 1 — совпадений нет, код 2 — неверный запрос/файл. Если карта устарела, сначала сгенерируй её. Инструмент не запускает GUI и не импортирует приложение. AST не доказывает thread ownership, runtime callbacks, вычисляемые имена или корректность логики.

## Маршруты

| Задача | Запрос | Паспорт |
|---|---|---|
| История / скрыть запись | subsystem history | [История](contracts/history.md) |
| Захват / пауза / финализация | subsystem recording | [Запись](contracts/recording.md) |
| Аудио / рассинхронизация | subsystem audio | [Аудио](contracts/audio.md) |
| Завершение процессов / таймаут | subsystem processes | [Процессы](contracts/processes.md) |
| Логи / плавность | subsystem diagnostics | [Диагностика](contracts/diagnostics.md) |
| Сохранение и миграция настроек | subsystem settings | [Настройки](contracts/settings.md) |
| Выделение области / горячие клавиши | subsystem ui | [Интерфейс](contracts/ui.md) |
| Обрезка / GIF | subsystem export | [Экспорт](contracts/export.md) |

## Протокол изменения

1. Определи пользовательский вход и ожидаемый результат. Проверь [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
2. Найди symbol, callers, state, impact. Проверь прямые и косвенные вызовы в исходниках.
3. Прочитай паспорт и профильный документ; уточни поток, владельца состояния, путь сохранения и инварианты.
4. Зафиксируй RED до исправления. Для переноса кода проверь AST тела и сигнатуры фасада.
5. Запусти тематические проверки и полную изолированную проверку. Не повышай SYNTHETIC до LIVE.
6. Обнови карту, CHANGELOG, APP_BUILD и отчёт; не трогай чужие изменения, runtime, release bundles.

v64: для событий мыши и аннотаций ищи selector_events.py, для инициализации состояния selector_state.py. Для отказов логирования/очистки/legacy migration — verify_maintenance_v64.py и verify_settings_recovery.py. См. [EXCEPTION_REVIEW_V64.md](EXCEPTION_REVIEW_V64.md).

v65: при баге старта FFmpeg ищи ffmpeg_support.py:_ensure_preflight_worker и instant_buffer.py:preflight_worker. При зависании индикаторов — audio_devices.py:_register_meter_process/_retry_meter_cleanup, audio_meter_lock, глобальный child registry. При проблеме освобождения горячих клавиш — _remove_registered_hotkeys/_close_screenshot_hotkey_capture. Regression: verify_maintenance_v65.py.

## v66

`python scripts/inspect_project.py task register_recent_recording --limit 20` — сигнатуры, callers, прямые self references и подходящие маршруты/тесты одним компактным запросом. Статический список ссылок не доказывает владельца или поток; сверить с паспортом. History/recycle: recording_files.py; export ownership: _release_finished_media_process; regression: verify_data_safety_v66.py.

v67: audio stop → segment_audio.py:stop_python_loopback_for_current_segment; history load retry → ui_recordings.py:load_recent_history; metadata failure → file_tools.py:trim_last_output_dialog. Команда `task` возвращает и профильные паспорта history/audio/export. Regression: verify_fault_paths_v67.py.

v68: `python scripts/inspect_project.py subsystem dispatch`, `callers finish_device_refresh`, `task handle_record_hotkey` показывают literal GUI dispatch routes из нового сервиса. [Контракт](contracts/dispatch.md); архитектурный gate `python scripts/check_architecture.py`.

v69: export/trim lifecycle → background_jobs.py, FileToolsMixin.cancel_media_jobs, _run_export_in_thread, trim_last_output_dialog; shutdown → LifecycleMixin.exit_app. Контракты export/settings. verify_jobs_v69.py; GUI settings coverage через --gui-smoke.

v70: history scan → ui_recordings.py:refresh_recent_recordings, cancel_recent_scan, background_jobs.py; device refresh → audio_devices.py:start_pending_device_refresh/device_refresh_worker/finish_device_refresh, gui_dispatch.py. Тест verify_refresh_v70.py. Контракты history/audio.

v71: hotkey ownership → hotkey_lifecycle.py:release_keyboard_handles/diagnostic, screenshots_hotkeys.py:_remove_registered_hotkeys/register_hotkey/_start_native_screenshot_hotkey; stale capture → _on_screenshot_hotkey_capture_event/_finish_screenshot_hotkey_capture. verify_hotkeys_v71.py. Контракт dispatch.

v72: visual decode integrity → diagnostic_analysis.py:analyze_visual_frame_cadence/build_automatic_smoothness_verdict; verify_diagnostics_v72.py. [Контракт диагностики](contracts/diagnostics.md).

v73: cancel/timeout и pipe ownership → diagnostic_analysis.py:_RawFrameReader/_wait_visual_process; post-save lifecycle → smoothness_diagnostics.py:start_post_save_diagnostics; atomic reports → diagnostic_reports.py:write_post_diagnostic_text. Regression verify_diagnostic_jobs_v73.py.

v74: webcam preview lifecycle -> components/webcam_preview.py: start_capture_worker/capture_loop/capture_loop_opencv/capture_loop_ffmpeg/has_pending_resources; callers -> mixins/overlay_controls.py:toggle_webcam_preview и mixins/settings.py:on_webcam_device_changed. [UI contract](contracts/ui.md), verify_webcam_v74.py.

v75: webcam timeout/close -> components/webcam_preview.py:capture_loop_ffmpeg/has_pending_resources; annotation lifecycle and rect -> components/annotation_overlay.py:destroy/reset_after_recording_stopped/hide_layer/is_inside_controls_cached/move_draw_event/keep_controls_on_top. [UI contract](contracts/ui.md), verify_ui_edges_v75.py.

v76: annotation ownership -> mixins/overlay_controls.py:show_annotation_overlay/close_annotation_overlay, components/annotation_overlay.py:initialize_ui/destroy/release_owned_variable_traces/enqueue_escape_shortcut, gui_dispatch.py:dispatch_one. [UI contract](contracts/ui.md), [dispatch](contracts/dispatch.md); verify_annotation_v76.py.

v77: annotation geometry/activation/stroke -> components/annotation_overlay.py, virtual screen provider -> mixins/capture_commands.py; direct show_layer callers in region selection and screenshot flows. [UI contract](contracts/ui.md); verify_annotation_v77.py. Inspect actual caller and Tk mapping state, not just geometry string.

v78: toolbar start/pause/stop -> annotation_overlay.py:_queue_toolbar_record_action/_deliver_toolbar_record_action/_prepare_toolbar_stop; autohide -> _cancel_toolbar_hide/schedule_toolbar_hide/hide_toolbar_if_not_hovered; drawing reset -> clear_drawings. [UI contract](contracts/ui.md), [dispatch](contracts/dispatch.md); verify_annotation_v78.py, verify_recording_publication.py.

v79: problem logs lifecycle -> screen_recorder/mixins/problem_logs.py, verify_problem_logs_v79.py; [diagnostics contract](contracts/diagnostics.md), [dispatch contract](contracts/dispatch.md).

v80: log retention/deletion -> screen_recorder/mixins/problem_logs.py:_problem_log_folder_has_errors/_problem_log_root_identity/_problem_log_tree_snapshot/cleanup_problem_logs/maybe_delete_successful_session_logs; [diagnostics contract](contracts/diagnostics.md), verify_problem_log_deletion_v80.py.

v81: preflight -> screen_recorder/mixins/instant_buffer.py:preflight_worker/warm_ddagrab_capture/check_disk_space_or_warn, ffmpeg_support.py:_ensure_preflight_worker, processes.py:run_managed_process; [processes](contracts/processes.md), [recording](contracts/recording.md), verify_preflight_v81.py.

v82: Popen handle/registry -> screen_recorder/mixins/processes.py:start_managed_process/unregister_child_process, _spawn_owned_process remains unchanged; [processes](contracts/processes.md), verify_managed_popen_v82.py.

v83: managed process cleanup -> screen_recorder/mixins/processes.py:_run_owned_process/register_child_process/terminate_process_tree/force_shutdown_child_processes; [processes](contracts/processes.md), verify_process_cleanup_v83.py.

v84: FFmpeg capability cache -> screen_recorder/mixins/ffmpeg_support.py:_probe_ffmpeg_capability/ffmpeg_supports_encoder/ffmpeg_supports_encoder_option/ffmpeg_supports_filter/ffmpeg_supports_input_format; [processes](contracts/processes.md), verify_capabilities_v84.py.

v85: timers -> screen_recorder/mixins/instant_buffer.py:run_start_countdown/schedule_auto_stop/cancel_auto_stop/_auto_stop_trigger/finish_pending_auto_stop; [processes](contracts/processes.md), verify_timers_v85.py.

v86: screenshot lifecycle -> screen_recorder/mixins/screenshots_hotkeys.py, capture_region_ui.py, lifecycle.py; [dispatch](contracts/dispatch.md), [ui](contracts/ui.md), verify_screenshots_v86.py.

v87: hotkey delivery -> screen_recorder/mixins/screenshots_hotkeys.py: enqueue, record/pause handlers, temporary capture, register_hotkey, recovery; [dispatch](contracts/dispatch.md), verify_hotkey_delivery_v87.py.

v88: GUI poll -> screenshots_hotkeys.py, lifecycle.py, [dispatch](contracts/dispatch.md), verify_gui_poll_v88.py.

v89: shutdown cleanup -> lifecycle.py, [dispatch](contracts/dispatch.md), verify_shutdown_cleanup_v89.py.

v90: shutdown completion poll -> lifecycle.py, [dispatch](contracts/dispatch.md), verify_shutdown_poll_v90.py.

v91: deferred pause exit -> lifecycle.py, [dispatch](contracts/dispatch.md), verify_pause_exit_v91.py.

v92: finalization exit handoff -> recording_control.py:_finish_stop_recording/_schedule_finalize_exit, lifecycle.py:exit_app; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_finalize_exit_v92.py.

v93: worker save diagnostics -> recording_control.py:_stop_recording_worker, ffmpeg_support.py:publish_recording_output/quarantine_incomplete_output; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_worker_diagnostics_v93.py.

v94: worker GUI handoff -> recording_control.py:_RecordingStopDelivery/_deliver_recording_stop_event/_deliver_recording_stop_fallback/_stop_recording_worker, gui_dispatch.py:RecordingStopEvent, screenshots_hotkeys.py:process_hotkey_actions, lifecycle.py:exit_app; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_worker_handoff_v94.py.

v95: stop launch transaction -> recording_control.py:stop_recording; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_stop_launch_v95.py.

v96: pause worker GUI handoff -> recording_control.py:_PauseDelivery/pause_recording/_pause_recording_worker/_deliver_pause_event/_deliver_pause_fallback, gui_dispatch.py:PauseResultEvent, screenshots_hotkeys.py:process_hotkey_actions, lifecycle.py:exit_app; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_pause_handoff_v96.py.

v97: pause launch transaction -> recording_control.py:pause_recording; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_pause_launch_v97.py.

v98: resume transition completion -> recording_control.py:resume_recording; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_resume_transition_v98.py.

v99: automatic restart completion -> recording_control.py:_finish_automatic_segment_restart; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_restart_completion_v99.py.

v100: automatic restart launch -> recording_control.py:request_automatic_segment_restart; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_restart_launch_v100.py.

v101: recurring restart poll -> recording_control.py:_poll_automatic_segment_restart_result; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_restart_poll_v101.py.

v102: restart worker publication -> recording_control.py:_automatic_segment_restart_worker; [recording](contracts/recording.md), [dispatch](contracts/dispatch.md), verify_restart_worker_v102.py.

v103: restart result delivery -> recording_control.py:_RestartDelivery and _claim_restart_delivery; screenshots_hotkeys.py:process_hotkey_actions; lifecycle.py:exit_app; verify_restart_delivery_v103.py.
