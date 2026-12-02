# v66: критические исключения — triage

Все текущие контексты перечислены ниже по AST. Это инвентаризация для последовательного ручного анализа, не утверждение о безопасном обработчике. Целевой fault injection выявил потерю ownership у export/probe (finally, вне pass-инвентаря). Исправлено общим cleanup; другие контексты требуют индивидуального evidence.

| Файл:строка | Контекст | Вызовы | Статус |
|---|---|---|---|
| screen_recorder/components/audio_loopback.py:50 | WasapiLoopbackWaveRecorder.log | log_callback, str | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:82 | WasapiLoopbackWaveRecorder.stop | is_alive, join | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:219 | WasapiLoopbackWaveRecorder._merge_wav_parts | exists, unlink | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:226 | WasapiLoopbackWaveRecorder._merge_wav_parts | unlink | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:253 | WasapiLoopbackWaveRecorder._release_com | POINTER, WINFUNCTYPE, cast, getattr, release | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:606 | WasapiLoopbackWaveRecorder._run_capture_session | stop | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:619 | WasapiLoopbackWaveRecorder._run_capture_session | CoTaskMemFree | OPEN / static triage |
| screen_recorder/components/audio_loopback.py:628 | WasapiLoopbackWaveRecorder._run_capture_session | CoUninitialize | OPEN / static triage |
| screen_recorder/mixins/capture_commands.py:16 | CaptureCommandsMixin.get_virtual_screen_rect | GetSystemMetrics, int | OPEN / static triage |
| screen_recorder/mixins/capture_commands.py:418 | CaptureCommandsMixin.build_ffmpeg_command | flush, write | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:100 | FileToolsMixin.select_file_in_windows_explorer |  | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:112 | FileToolsMixin.select_file_in_windows_explorer | ILFree | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:117 | FileToolsMixin.select_file_in_windows_explorer | CoUninitialize | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:119 | FileToolsMixin.select_file_in_windows_explorer | CoInitialize, CoUninitialize, ILCreateFromPathW, ILFree, SHOpenFolderAndSelectItems, str | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:129 | FileToolsMixin.select_file_in_windows_explorer | ShellExecuteW, int, str | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:211 | FileToolsMixin.get_ffprobe_path | Path, append, str, with_name | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:482 | FileToolsMixin.update_after_recording_buttons | Path, bool, configure, entryconfigure, exists, getattr, is_file | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:488 | FileToolsMixin.update_after_recording_buttons | Path, bool, configure, exists | OPEN / static triage |
| screen_recorder/mixins/file_tools.py:493 | FileToolsMixin.update_after_recording_buttons | update_record_controls | OPEN / static triage |
| screen_recorder/mixins/finalize.py:15 | FinalizeMixin.normalize_audio_bitrate_value | fullmatch, group, int, str | OPEN / static triage |
| screen_recorder/mixins/finalize.py:36 | FinalizeMixin.recover_orphan_segments | append, get, resolve_recording_output_folder | OPEN / static triage |
| screen_recorder/mixins/finalize.py:145 | FinalizeMixin.orphan_recovery_worker | log_exception | OPEN / static triage |
| screen_recorder/mixins/finalize.py:340 | FinalizeMixin.assemble_recovered_session | rmtree | OPEN / static triage |
| screen_recorder/mixins/finalize.py:545 | FinalizeMixin.try_repair_invalid_segment | exists, unlink | OPEN / static triage |
| screen_recorder/mixins/processes.py:167 | ProcessMixin.get_input_desktop_state | close_desktop | OPEN / static triage |
| screen_recorder/mixins/processes.py:397 | ProcessMixin._request_ddagrab_capture_recovery | set | OPEN / static triage |
| screen_recorder/mixins/processes.py:457 | ProcessMixin.cancel_recording_watchdog | after_cancel | OPEN / static triage |
| screen_recorder/mixins/processes.py:544 | ProcessMixin._recording_watchdog_tick | set | OPEN / static triage |
| screen_recorder/mixins/processes.py:699 | ProcessMixin._recording_watchdog_tick | set | OPEN / static triage |
| screen_recorder/mixins/processes.py:819 | ProcessMixin.unregister_child_process | diagnostic_log, float, get, getattr, perf_counter, poll, round | OPEN / static triage |
| screen_recorder/mixins/processes.py:977 | ProcessMixin.terminate_process_tree | poll, unregister_child_process | OPEN / static triage |
| screen_recorder/mixins/processes.py:984 | ProcessMixin.terminate_process_tree | close | OPEN / static triage |
| screen_recorder/mixins/processes.py:986 | ProcessMixin.terminate_process_tree | close, getattr | OPEN / static triage |
| screen_recorder/mixins/processes.py:996 | ProcessMixin.terminate_process_tree | terminate, unregister_child_process, wait | OPEN / static triage |
| screen_recorder/mixins/processes.py:1009 | ProcessMixin.terminate_process_tree | creation_flags, float, max, min, run, str, subprocess_cwd | OPEN / static triage |
| screen_recorder/mixins/processes.py:1015 | ProcessMixin.terminate_process_tree | kill, poll | OPEN / static triage |
| screen_recorder/mixins/processes.py:1019 | ProcessMixin.terminate_process_tree | wait | OPEN / static triage |
| screen_recorder/mixins/processes.py:1101 | ProcessMixin.cleanup_stale_ffmpeg_processes_from_previous_runs | any, creation_flags, diagnostic_log, get, int, lower, run, str, subprocess_cwd | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:48 | RecordingControlMixin.get_current_segment_duration_counters | current_thread, getattr, is_alive, join, list | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:69 | RecordingControlMixin.get_current_segment_duration_counters | float, get, max, str | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:155 | RecordingControlMixin.pause_recording | configure, set, set_pause_button, set_rec_state, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:204 | RecordingControlMixin._finish_pause_recording | configure, set, set_pause_button, set_rec_state, showerror, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:216 | RecordingControlMixin._finish_pause_recording | configure, set, set_pause_button, set_rec_state, update_pause_button_text | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:233 | RecordingControlMixin.resume_recording | configure, set, set_pause_button, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:251 | RecordingControlMixin.resume_recording | configure, set_pause_button, update_pause_button_text | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:267 | RecordingControlMixin.resume_recording | configure, set, set_pause_button, set_rec_state, update_pause_button_text | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:300 | RecordingControlMixin.request_automatic_segment_restart | configure, set, set_pause_button, set_rec_state, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:445 | RecordingControlMixin._finish_automatic_segment_restart | set | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:475 | RecordingControlMixin._finish_automatic_segment_restart | configure, set, set_pause_button, set_rec_state, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:507 | RecordingControlMixin.stop_recording | set | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:647 | RecordingControlMixin._stop_recording_worker | stop_recording_performance_sampler | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:660 | RecordingControlMixin._stop_recording_worker | write_ai_problem_summary | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:839 | RecordingControlMixin.stop_current_segment | set | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:859 | RecordingControlMixin.stop_current_segment | flush, write | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:864 | RecordingControlMixin.stop_current_segment | close | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:869 | RecordingControlMixin.stop_current_segment | is_alive, join | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:880 | RecordingControlMixin.stop_current_segment | flush, write | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:888 | RecordingControlMixin.stop_current_segment | dumps, is_alive, perf_counter, write | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:901 | RecordingControlMixin.stop_current_segment | close, flush, write | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:947 | RecordingControlMixin.stop_current_segment | close, flush | OPEN / static triage |
| screen_recorder/mixins/recording_control.py:968 | RecordingControlMixin.copy_debug_log_to_output | Path, exists | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:76 | RecordingSessionMixin.start_recording | configure, set, set_pause_button, set_settings_window_enabled, update_idletasks, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:92 | RecordingSessionMixin.start_recording | configure, set | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:111 | RecordingSessionMixin.start_recording | set | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:120 | RecordingSessionMixin.start_recording | configure, set | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:148 | RecordingSessionMixin.start_recording | configure | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:159 | RecordingSessionMixin.start_recording | configure | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:174 | RecordingSessionMixin.start_recording | mkdir | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:235 | RecordingSessionMixin.start_recording | after_cancel | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:310 | RecordingSessionMixin.start_recording | close_recording_problem_log_session | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:314 | RecordingSessionMixin.start_recording | stop_recording_performance_sampler | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:329 | RecordingSessionMixin.start_recording | configure, set_pause_button, update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:374 | RecordingSessionMixin.start_recording | update_record_controls | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:417 | RecordingSessionMixin.start_new_segment | append_problem_error | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:476 | RecordingSessionMixin.start_new_segment | exists, unlink | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:494 | RecordingSessionMixin.start_new_segment | exists, unlink | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:521 | RecordingSessionMixin.start_new_segment | exists, unlink | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:539 | RecordingSessionMixin.start_new_segment | stop_python_loopback_for_current_segment | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:547 | RecordingSessionMixin.start_new_segment | close, flush | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:561 | RecordingSessionMixin.launch_checked_ffmpeg_segment | perf_counter, write | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:627 | RecordingSessionMixin.launch_checked_ffmpeg_segment | update_idletasks | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:635 | RecordingSessionMixin.launch_checked_ffmpeg_segment | close | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:672 | RecordingSessionMixin.launch_checked_ffmpeg_segment | flush, perf_counter, write | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:759 | RecordingSessionMixin.get_video_settings_for_ffmpeg | flush, write | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:766 | RecordingSessionMixin.get_video_settings_for_ffmpeg | set | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:773 | RecordingSessionMixin.get_video_settings_for_ffmpeg | set, str | OPEN / static triage |
| screen_recorder/mixins/recording_session.py:782 | RecordingSessionMixin.get_video_settings_for_ffmpeg | flush, write | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:33 | SegmentAudioMixin.calculate_python_loopback_mix_timeout | append, float, max | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:224 | SegmentAudioMixin.write_python_loopback_audio_sync_report | log_exception | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:241 | SegmentAudioMixin.mark_system_audio_incomplete | Path, setdefault, str, write_python_loopback_audio_sync_report | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:253 | SegmentAudioMixin.mark_system_audio_incomplete | problem_log_event | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:291 | SegmentAudioMixin.start_python_loopback_for_segment | flush, write | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:309 | SegmentAudioMixin.start_python_loopback_for_segment | flush, write | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:340 | SegmentAudioMixin.start_python_loopback_for_segment | set | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:478 | SegmentAudioMixin.stop_python_loopback_for_current_segment | Path, exists, flush, get, getattr, int, log_message, persist_loopback_recovery_anchor, pop, repr, stat, str, write | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:494 | SegmentAudioMixin.stop_python_loopback_for_current_segment | bool, getattr, int, problem_log_event, repr, write_python_loopback_audio_sync_report | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:891 | SegmentAudioMixin.probe_av_stream_timing.duration_from_stream | float, split | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:898 | SegmentAudioMixin.probe_av_stream_timing.duration_from_stream | float, int, split | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:1067 | SegmentAudioMixin.collect_audio_sources | set | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:1136 | SegmentAudioMixin.build_audio_input_args | log_message | OPEN / static triage |
| screen_recorder/mixins/segment_audio.py:1158 | SegmentAudioMixin.build_audio_input_args | log_message | OPEN / static triage |
| screen_recorder/mixins/settings.py:397 | SettingsMixin.save_settings | flash_settings_saved_badge | OPEN / static triage |
| screen_recorder/mixins/settings.py:426 | SettingsMixin.update_cursor_state_text | get, hasattr, int, normalize_recording_cursor_size_percent, set | OPEN / static triage |
| screen_recorder/mixins/settings.py:434 | SettingsMixin.update_auto_adjust_fps_text | get, hasattr, set | OPEN / static triage |
