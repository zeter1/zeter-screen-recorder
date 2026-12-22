from ..shared import *
from .. import background_jobs
from ..gui_dispatch import report_error


class LifecycleMixin:
    def choose_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_folder.set(folder)

    def on_close(self):
        # Крестик окна НЕ закрывает программу, а сворачивает её в системный трей.
        # Полное закрытие доступно через трей и через ПКМ по плавающей кнопке.
        # Именно exit_app() при закрытии из трея останавливает запись, индикаторы
        # звука и принудительно добивает все дочерние ffmpeg.exe.
        self.minimize_to_tray()
        return "break"

    def exit_app(self):
        # Реальное закрытие программы. Должно гарантированно убрать все дочерние
        # ffmpeg.exe, даже если закрытие пришло из трея или во время записи.
        if getattr(self, "_exiting", False):
            # Only the Tk owner may resume a stranded completion poll.
            resume = vars(self).get("_exit_completion_resume")
            if resume is not None and getattr(self, "gui_thread_ident", None) == threading.get_ident():
                resume()
            return "break"

        # Final media is published, but the GUI handoff still owns completion.
        if vars(self).get("_finish_stop_active", False):
            self._exit_after_finalize = True
            return "break"

        # Guard reentry during pause retry feedback and cancellation.
        if vars(self).get("_exit_pause_retry_active", False):
            return "break"

        def retire_pause_retry():
            # Invalidate first; a failed native cancellation cannot revive delivery.
            self._exit_retry_token = None
            job = vars(self).get("_exit_retry_job")
            self._exit_retry_job = None
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except Exception as exc:
                    report_error(self, "exit_app.cancel_pause_retry", exc)

        if (getattr(self, "is_starting", False)
                or not getattr(self, "is_pause_transitioning", False)):
            self._exit_pause_retry_active = True
            try:
                retire_pause_retry()
            finally:
                self._exit_pause_retry_active = False

        # Закрытие во время старта/записи/сборки теперь сначала безопасно
        # завершает текущую операцию. Так в папке назначения не останется
        # оборванный MP4 под обычным именем готового файла.
        if getattr(self, "is_starting", False):
            self.cancel_start_requested = True
            self._exit_after_finalize = True
            try:
                self.status_var.set("Отменяю запуск записи и закрываю программу...")
            except Exception:
                pass
            return "break"

        if getattr(self, "is_pause_transitioning", False):
            self._exit_after_finalize = True
            self._exit_pause_retry_active = True

            def transition_pending():
                return (not getattr(self, "_exiting", False)
                        and not getattr(self, "is_starting", False)
                        and getattr(self, "is_pause_transitioning", False))

            try:
                try:
                    self.status_var.set("Завершаю паузу, затем сохраню запись и закрою программу...")
                except Exception as exc:
                    report_error(self, "exit_app.pause_retry_status", exc)
                if transition_pending() and vars(self).get("_exit_retry_token") is not None:
                    return "break"
                for _attempt in range(2):
                    if not transition_pending():
                        break
                    token = self._exit_retry_token = object()

                    def retry_exit(current=token):
                        if current is not vars(self).get("_exit_retry_token"):
                            return
                        self._exit_retry_token = None
                        self._exit_retry_job = None
                        self.exit_app()

                    try:
                        job = self.root.after(250, retry_exit)
                    except Exception as exc:
                        self._exit_retry_token = None
                        report_error(self, "exit_app.schedule_pause_retry", exc)
                        continue
                    if token is vars(self).get("_exit_retry_token") and transition_pending():
                        self._exit_retry_job = job
                        return "break"
                    self._exit_retry_job = job
                    retire_pause_retry()
                if transition_pending():
                    return "break"
                retire_pause_retry()
            finally:
                self._exit_pause_retry_active = False
            # Transition may have completed during feedback or scheduling.
            # Re-evaluate the ordinary save/exit state, never force a stop.
            return self.exit_app()

        if self.is_recording and not self.is_finalizing:
            self._exit_after_finalize = True
            if getattr(self, "_exit_recording_request_active", False) is True:
                return "break"
            self._exit_recording_request_active = True
            try:
                try:
                    self.diagnostic_log("exit_deferred_until_recording_saved", {
                        "recording_session_id": self.recording_session_id,
                        "is_paused": self.is_paused,
                    })
                except Exception as exc:
                    report_error(self, "exit_app.deferred_recording_log", exc)
                try:
                    self.status_var.set("Сохраняю запись, затем программа полностью закроется...")
                except Exception as exc:
                    report_error(self, "exit_app.deferred_recording_status", exc)
                if (not getattr(self, "_exiting", False)
                        and self.is_recording and not self.is_finalizing):
                    self.stop_recording()
            finally:
                self._exit_recording_request_active = False
            return "break"

        if self.is_finalizing:
            self._exit_after_finalize = True
            try:
                self.diagnostic_log("exit_deferred_until_finalize", {
                    "recording_session_id": self.recording_session_id,
                    "output_path": self.output_path,
                })
            except Exception as exc:
                report_error(self, "exit_app.deferred_finalize_log", exc)
            try:
                self.status_var.set("Дожидаюсь безопасного сохранения и затем закрываю программу...")
            except Exception:
                pass
            return "break"

        self._exiting = True
        self.running = False
        self._recording_stop_delivery = None
        self._pause_delivery = None
        self._restart_delivery = None
        try:
            self.diagnostic_log("exit_app_start", {
                "is_recording": self.is_recording,
                "is_finalizing": self.is_finalizing,
                "segments": [str(p) for p in self.segments],
                "child_processes": len(getattr(self, "child_processes", [])),
            })
        except Exception as exc:
            report_error(self, "exit_app.start_log", exc)
        try:
            self._cancel_hotkey_poll()
        except Exception as exc:
            report_error(self, "exit_app.cancel_hotkey_poll", exc)
        try:
            self._cancel_screenshot_delivery()
        except Exception as exc:
            report_error(self, "exit_app.cancel_screenshot_delivery", exc)
        try:
            self.cancel_media_jobs()
        except Exception as exc:
            report_error(self, "exit_app.cancel_media_jobs", exc)
        background_jobs.cancel(self, "_settings_space_job", "_settings_space_busy")
        try:
            self.cancel_recent_scan()
        except Exception as exc:
            report_error(self, "exit_app.cancel_recent_scan", exc)
        try:
            self.cancel_recording_watchdog()
        except Exception as exc:
            report_error(self, "exit_app.cancel_recording_watchdog", exc)
        try:
            self.cancel_post_save_diagnostics(reason="application_exit")
        except Exception:
            pass
        try:
            self.cancel_audio_device_refresh()
        except Exception:
            pass

        for job_name in ("save_job", "hotkey_job", "meter_restart_job", "startup_ui_job", "tray_setup_job",
                         "settings_overview_refresh_job", "disk_refresh_id", "_resize_job"):
            try:
                job = getattr(self, job_name, None)
                if job:
                    self.root.after_cancel(job)
                    setattr(self, job_name, None)
            except Exception:
                pass

        try:
            self._cancel_hotkey_recovery_jobs()
        except Exception:
            pass

        try:
            self._close_screenshot_hotkey_capture(restore_hotkeys=False)
        except Exception as exc:
            report_error(self, "exit_app.close_screenshot_hotkey_capture", exc)

        try:
            self.save_settings()
        except Exception:
            pass

        try:
            self.close_annotation_overlay()
        except Exception:
            pass

        try:
            self.close_webcam_preview()
        except Exception as exc:
            report_error(self, "exit_app.close_webcam_preview", exc)

        # Сначала выключаем фоновые индикаторы звука — это самые частые висящие ffmpeg.
        try:
            self.stop_audio_meters(join_timeout=1.0)
        except Exception as exc:
            report_error(self, "exit_app.stop_audio_meters", exc)

        try:
            self.stop_instant_dxcam_buffer(release_camera=True, join_timeout=1.5)
        except Exception as exc:
            report_error(self, "exit_app.stop_instant_dxcam_buffer", exc)

        try:
            self._remove_registered_hotkeys()
        except Exception as exc:
            report_error(self, "exit_app.remove_registered_hotkeys", exc)

        # До этого места доходим только после безопасного завершения записи и
        # финальной сборки. Проверка ниже остаётся страховкой от несогласованного
        # состояния старой/аварийной сессии.
        active_process = None
        try:
            with self.process_lock:
                active_process = self.process
            if active_process is None:
                self.diagnostic_log("exit_app_no_active_recording_process", {
                    "is_recording": self.is_recording,
                    "is_paused": self.is_paused,
                    "is_finalizing": self.is_finalizing,
                    "recording_session_id": self.recording_session_id,
                    "note_for_ai": "Штатное закрытие: активного FFmpeg-сегмента уже нет, значит stop_current_segment не нужен.",
                }, level="INFO")
        except Exception as exc:
            report_error(self, "exit_app.stop_current_segment", exc)

        # Tkinter stays on its owner thread. Potentially slow joins and process
        # cleanup run in one worker; root destruction happens only after it finishes.
        cleanup_done = threading.Event()

        def cleanup_worker():
            try:
                if active_process is not None and active_process is not vars(self).get("_failed_start_process"):
                    try:
                        self.stop_current_segment()
                    except Exception as exc:
                        report_error(self, "exit_app.stop_remaining_segment", exc)
                for name in ("screenshot_prepare_thread", "screenshot_thread", "_temp_cleanup_thread"):
                    try:
                        worker = getattr(self, name, None)
                        if worker is not None and worker.is_alive():
                            worker.join(timeout=2.0)
                    except Exception as exc:
                        report_error(self, "exit_app." + name, exc)
                try:
                    self._clear_screenshot_frozen_image()
                except Exception as exc:
                    report_error(self, "exit_app.clear_screenshot_image", exc)

                try:
                    if self.finalize_thread and self.finalize_thread.is_alive():
                        self.finalize_thread.join(timeout=2.0)
                except Exception:
                    pass

                try:
                    post_thread = getattr(self, "post_diagnostics_thread", None)
                    if post_thread is not None and post_thread.is_alive():
                        post_thread.join(timeout=1.5)
                except Exception:
                    pass

                self.force_shutdown_child_processes()
                self.cleanup_stale_ffmpeg_processes_from_previous_runs()

            except Exception as exc:
                report_error(self, "exit_app.background_cleanup", exc)
            finally:
                cleanup_done.set()

        # GUI-owned one-shot callback identity. The worker only sets the Event.
        pending = None
        active = False
        finished = False

        def finish_exit():
            nonlocal pending, active, finished
            if (finished or active or pending is not None
                    or getattr(self, "gui_thread_ident", None) != threading.get_ident()):
                return
            active = True
            try:
                for _attempt in range(2):
                    if cleanup_done.is_set():
                        break
                    token = pending = object()

                    def deliver(current=token):
                        nonlocal pending
                        if (current is not pending
                                or getattr(self, "gui_thread_ident", None) != threading.get_ident()):
                            return
                        pending = None
                        finish_exit()

                    try:
                        self.root.after(100, deliver)
                    except Exception as exc:
                        # Even a callback registered before after() raised is inert.
                        pending = None
                        report_error(self, "exit_app.schedule_completion", exc)
                        continue
                    if pending is token:
                        return
                    # A reentrant backend consumed the callback before returning.
                    # Retry within the same bounded budget, never recursively.
                    report_error(self, "exit_app.schedule_completion",
                                 RuntimeError("completion callback consumed during scheduling"))
                if cleanup_done.is_set():
                    finished = True
                    self._exit_completion_resume = None
                    self._finish_exit_ui()
                # Otherwise no callback owns completion. A later explicit GUI
                # exit request may retry, without starting a second worker.
            finally:
                active = False

        if getattr(self, "gui_thread_ident", None) == threading.get_ident():
            try:
                self.status_var.set("Закрываю программу и освобождаю ресурсы...")
            except Exception as exc:
                report_error(self, "exit_app.cleanup_status", exc)
            try:
                threading.Thread(target=cleanup_worker, name="recorder_shutdown", daemon=True).start()
            except Exception as exc:
                report_error(self, "exit_app.start_cleanup", exc)
                cleanup_worker()
            self._exit_completion_resume = finish_exit
            finish_exit()
        else:
            # Synchronous path for non-GUI test harnesses.
            cleanup_worker()
            self._finish_exit_ui()
        return "break"

    def _finish_exit_ui(self):
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            self.tray_icon = None

        try:
            self.root.destroy()
        except Exception:
            pass
        try:
            self.diagnostic_log("exit_app_finish", {
                "child_processes": len(getattr(self, "child_processes", [])),
                "diagnostic_logs": [str(p) for p in getattr(self, "diagnostic_log_paths", [])],
            })
        except Exception as exc:
            report_error(self, "exit_app.finish_log", exc)
        return "break"
