import math
import stat

from ..shared import *
from ..components.recording_files import source_stamp
from ..recording_state import RecordingState
from .recording_session import _segment_transition
from ..gui_dispatch import PauseResultEvent, RecordingStopEvent, report_error


def _recording_identity(path, *, folder=False):
    info = path.lstat()
    regular = stat.S_ISDIR if folder else stat.S_ISREG
    if (not regular(info.st_mode) or not info.st_ino
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("Небезопасный путь к временным данным")
    identity = (info.st_dev, info.st_ino)
    return identity if folder else identity + (info.st_size, info.st_mtime_ns)


def _remove_recording_artifacts(directory, identity, files, published):
    """Только подтверждённые файлы этой сессии, без обхода содержимого каталога."""
    parents = tuple(reversed(directory.parents)) + (directory,)
    def check_directory():
        current = tuple(_recording_identity(p, folder=True) for p in parents)
        if current[-1] != identity:
            raise OSError("Временная папка заменена")
        return current

    tree = check_directory()
    for path, stamp in files:
        if path.parent != directory or (published and path == published[0]) or path.name in ("", ".", ".."):
            return
        if check_directory() != tree or _recording_identity(path) != stamp:
            return
        if not published or _recording_identity(published[0]) != published[1]:
            return
        path.unlink()
    if check_directory() == tree and not any(directory.iterdir()):
        directory.rmdir()


class _RecordingStopDelivery:
    """GUI-owned request, worker publishes immutable phase results, GUI claims once."""
    def __init__(self, session_id):
        self.session_id = session_id
        self.gui_ident = threading.get_ident()
        self.lock = threading.Lock()
        self.published = set()
        self.pending = {}
        self.fallback = set()

    def current(self, owner):
        return (vars(owner).get("_recording_stop_delivery") is self
                and owner.running and not getattr(owner, "_exiting", False)
                and owner.is_finalizing and owner.recording_session_id == self.session_id)

    def publish(self, owner, phase, result):
        with self.lock:
            if not self.current(owner) or phase in self.published:
                return
            self.published.add(phase)
            self.pending[phase] = result
        # The queue is only a wake-up hint; never hold the token lock across it.
        try:
            owner.hotkey_action_queue.put_nowait(RecordingStopEvent(self, phase))
        except Exception as exc:
            with self.lock:
                if phase in self.pending:
                    self.fallback.add(phase)
            report_error(owner, "recording_stop_delivery.queue", exc)

    def fallback_events(self):
        with self.lock:
            return tuple(RecordingStopEvent(self, phase) for phase in ("overlay", "finished")
                         if phase in self.fallback)

    def claim(self, phase):
        with self.lock:
            if phase not in self.pending:
                return ()
            # Terminal delivery must not overtake an undelivered overlay stop.
            phases = ("overlay", "finished") if phase == "finished" else (phase,)
            claimed = []
            for item in phases:
                if item in self.pending:
                    claimed.append((item, self.pending.pop(item)))
                    self.fallback.discard(item)
            return tuple(claimed)


class _PauseDelivery:
    """One pause attempt; worker publishes a result, only the GUI claims it."""
    def __init__(self, session_id):
        self.session_id = session_id
        self.gui_ident = threading.get_ident()
        self.lock = threading.Lock()
        self.published = False
        self.pending = None
        self.fallback = False

    def current(self, owner):
        return (vars(owner).get("_pause_delivery") is self
                and owner.running and not getattr(owner, "_exiting", False)
                and owner.is_recording and owner.is_pause_transitioning
                and not owner.is_paused and not owner.is_finalizing
                and not getattr(owner, "is_starting", False)
                and owner.recording_session_id == self.session_id)

    def publish(self, owner, result):
        with self.lock:
            if self.published or not self.current(owner):
                return
            self.published = True
            self.pending = result
        try:
            owner.hotkey_action_queue.put_nowait(PauseResultEvent(self))
        except Exception as exc:
            with self.lock:
                if self.pending is not None:
                    self.fallback = True
            report_error(owner, "pause_delivery.queue", exc)

    def fallback_event(self):
        with self.lock:
            return PauseResultEvent(self) if self.fallback else None

    def claim(self):
        with self.lock:
            result = self.pending
            self.pending = None
            self.fallback = False
            return result


class _RestartDelivery:
    """One GUI-owned restart; the queue is a hint, the result stays owned."""
    def __init__(self, session_id, generation, result_queue):
        self.session_id = session_id
        self.generation = generation
        self.result_queue = result_queue
        self.gui_ident = threading.get_ident()
        self.lock = threading.Lock()
        self.pending = None
        self.published = False

    def matches(self, owner):
        return (owner.recording_session_id == self.session_id
                and owner.automatic_segment_restart_generation == self.generation
                and owner.automatic_segment_restart_result_queue is self.result_queue
                and getattr(owner, "running", True)
                and not getattr(owner, "_exiting", False)
                and not vars(owner).get("_process_shutdown_started", False)
                and owner.is_recording and owner.is_pause_transitioning
                and not owner.is_paused and not owner.is_finalizing
                and not getattr(owner, "is_starting", False))

    def current(self, owner):
        return vars(owner).get("_restart_delivery") is self and self.matches(owner)

    def publish(self, result):
        with self.lock:
            if not self.published:
                self.published = True
                self.pending = result

    def claim(self):
        with self.lock:
            result = self.pending
            self.pending = None
            return result


class RecordingControlMixin:
    def _claim_restart_delivery(self, delivery):
        if (not isinstance(delivery, _RestartDelivery)
                or threading.get_ident() != delivery.gui_ident
                or not delivery.current(self)):
            return None
        result = delivery.claim()
        if result is None:
            return None
        # Retire before cancelling a timer or invoking feedback; a rejected
        # cancellation can leave a native callback, but not an owned one.
        self._restart_delivery = None
        handle = self.automatic_segment_restart_poll_job
        self.automatic_segment_restart_poll_job = None
        if handle is not None:
            try:
                self.root.after_cancel(handle)
            except Exception as exc:
                report_error(self, "automatic_segment_restart.cancel_delivery_poll", exc)
        if delivery.matches(self) and vars(self).get("_restart_delivery") is None:
            return result
        return None

    def _deliver_restart_fallback(self):
        delivery = vars(self).get("_restart_delivery")
        if (not isinstance(delivery, _RestartDelivery)
                or threading.get_ident() != delivery.gui_ident):
            return
        if not delivery.current(self):
            self._restart_delivery = None
            return
        result = self._claim_restart_delivery(delivery)
        if result is not None:
            self._finish_automatic_segment_restart(
                result["stop_ok"], result["reason_kind"],
                result["details"], result["error_text"])

    def _deliver_pause_event(self, event):
        token = event.token
        if not isinstance(token, _PauseDelivery) or threading.get_ident() != token.gui_ident:
            return
        if not token.current(self):
            if vars(self).get("_pause_delivery") is token:
                self._pause_delivery = None
            return
        result = token.claim()
        if result is None:
            return
        # Retire before feedback or a deferred stop can re-enter the GUI.
        self._pause_delivery = None
        self._finish_pause_recording(*result)

    def _deliver_pause_fallback(self):
        token = vars(self).get("_pause_delivery")
        if not isinstance(token, _PauseDelivery) or threading.get_ident() != token.gui_ident:
            return
        if not token.current(self):
            self._pause_delivery = None
            return
        event = token.fallback_event()
        if event is not None:
            self._deliver_pause_event(event)


    def _deliver_recording_stop_event(self, event):
        token = event.token
        if not isinstance(token, _RecordingStopDelivery) or threading.get_ident() != token.gui_ident:
            return
        if not token.current(self):
            if vars(self).get("_recording_stop_delivery") is token:
                self._recording_stop_delivery = None
            return
        for phase, result in token.claim(event.phase):
            if not token.current(self):
                return
            if phase == "overlay":
                try:
                    self.stop_cursor_highlight_overlay()
                except Exception as exc:
                    report_error(self, "recording_stop_delivery.overlay", exc)
            elif phase == "finished":
                self._recording_stop_delivery = None
                self._finish_stop_recording(*result)

    def _deliver_recording_stop_fallback(self):
        token = vars(self).get("_recording_stop_delivery")
        if not isinstance(token, _RecordingStopDelivery) or threading.get_ident() != token.gui_ident:
            return
        if not token.current(self):
            self._recording_stop_delivery = None
            return
        for event in token.fallback_events():
            self._deliver_recording_stop_event(event)


    def remember_capture_recovery_segment(self, signal):
        """Отмечает только подтверждённый DXGI-сбой, не обещая готовый stop-frame."""
        segment_key = str(signal["segment_path"])
        self.capture_recovery_segments.setdefault(segment_key, {
            "status": "pending_segment_close",
            "signal": dict(signal),
            "ffmpeg_args": list(getattr(self, "recording_ffmpeg_args", []) or []),
            "fps": getattr(self, "recording_effective_fps", None),
        })
        if not getattr(self, "recording_failure_reason", None):
            self.recording_failure_reason = (
                "Windows прервал захват рабочего стола (в том числе при открытии "
                "защищённого экрана). Недоступный интервал отмечен для восстановления."
            )

    def get_current_segment_duration_counters(self, segment_perf_end=None):
        """Возвращает (media_seconds, wall_seconds, source) для текущего сегмента.

        ``media_seconds`` берётся из ``-progress out_time`` и поэтому совпадает с
        длительностью, которую пользователь увидит в готовом файле. ``wall_seconds``
        сохраняется отдельно для диагностики дрейфа источника относительно часов ПК.
        Раньше одно wall-clock число одновременно использовалось как таймер файла и
        как доказательство потери кадров, из-за чего нормальная запись выглядела
        повреждённой.
        """
        try:
            end_perf = float(segment_perf_end) if segment_perf_end is not None else time.perf_counter()
        except Exception:
            end_perf = time.perf_counter()
        try:
            start_perf = float(self.segment_capture_started_perf or self.segment_started_at or end_perf)
        except Exception:
            start_perf = end_perf
        wall_seconds = max(0.0, end_perf - start_perf)

        # Дожидаемся чтения финального progress=end после process.wait().
        try:
            for thread in list(getattr(self, "recording_progress_threads", []) or [])[-2:]:
                if thread.is_alive() and thread is not threading.current_thread():
                    thread.join(timeout=0.35)
        except Exception:
            pass

        media_seconds = 0.0
        try:
            media_seconds = max(0.0, float(self.current_segment_media_seconds or 0.0))
        except Exception:
            media_seconds = 0.0

        # После process.wait() progress-поток обычно уже прочитал progress=end,
        # но на медленном диске он может дописать последнюю строку чуть позже.
        # Берём максимум из временного ряда текущего сегмента как страховку.
        try:
            current_path = str(self.segments[-1]) if self.segments else None
            with self.recording_progress_lock:
                for sample in self.recording_progress_samples:
                    if current_path and str(sample.get("segment_path")) != current_path:
                        continue
                    value = sample.get("out_time_seconds")
                    if value is not None:
                        media_seconds = max(media_seconds, max(0.0, float(value)))
        except Exception:
            pass

        source = "ffmpeg_progress_out_time"
        if getattr(self, "current_segment_video_stall_detected", False):
            try:
                last_video_seconds = max(
                    0.0,
                    float(self.current_segment_last_video_frame_out_time_seconds or 0.0),
                )
            except Exception:
                last_video_seconds = 0.0
            if last_video_seconds > 0.001:
                media_seconds = min(media_seconds, last_video_seconds)
                source = "last_advancing_video_frame_out_time"
        if media_seconds <= 0.001:
            media_seconds = wall_seconds
            source = "wall_clock_fallback_no_progress"
            # Помечаем, что медиа-счётчик получил wall-значение: итоговая
            # проверка не должна сравнивать его с длительностью файла как
            # настоящий медиатаймлайн.
            self._media_counter_has_wall_fallback = True
        return media_seconds, wall_seconds, source

    def commit_current_segment_duration(self, segment_perf_end=None, reason="segment_stop"):
        """Добавляет длительность сегмента в общий таймер и пишет объяснимый лог."""
        media_seconds, wall_seconds, source = self.get_current_segment_duration_counters(segment_perf_end)
        with self.recording_progress_lock:
            self._active_ffmpeg_progress_token = None
        segment_key = str(self.segments[-1]) if self.segments else None
        if segment_key and getattr(self, "segment_capture_started_perf", None) is not None:
            self.recording_segment_start_perfs[segment_key] = float(self.segment_capture_started_perf)
        recovery = (getattr(self, "capture_recovery_segments", {}) or {}).get(segment_key)
        if recovery is not None:
            recovery["committed_media_seconds"] = media_seconds
            recovery["committed_wall_seconds"] = wall_seconds
        self.recorded_seconds += max(0.0, media_seconds)
        self.recorded_wall_seconds += max(0.0, wall_seconds)
        payload = {
            "reason": reason,
            "segment_index": self.segment_index,
            "segment_path": str(self.segments[-1]) if self.segments else None,
            "duration_source": source,
            "segment_media_seconds": round(media_seconds, 6),
            "segment_wall_seconds": round(wall_seconds, 6),
            "segment_media_minus_wall_seconds": round(media_seconds - wall_seconds, 6),
            "total_media_seconds": round(self.recorded_seconds, 6),
            "total_wall_seconds": round(self.recorded_wall_seconds, 6),
        }
        self.problem_log_event("recording_segment_duration_committed", payload)
        self.segment_started_at = None
        self.segment_capture_started_perf = None
        self.current_segment_media_seconds = 0.0
        self.current_segment_last_progress_perf = None
        self.current_segment_last_video_frame_value = None
        self.current_segment_last_video_frame_advance_perf = None
        self.current_segment_last_video_frame_out_time_seconds = None
        self.current_segment_video_stall_detected = False
        return payload

    def toggle_pause(self):
        state = RecordingState.from_flags(self)
        if not state.can_toggle_pause:
            return
        if not state.paused:
            self.pause_recording()
        else:
            self.resume_recording()

    def pause_recording(self):
        if (vars(self).get("_pause_launch_active", False)
                or not RecordingState.from_flags(self).can_pause
                or not getattr(self, "running", True)
                or getattr(self, "_exiting", False)):
            return
        self._pause_launch_active = True

        def best_effort(context, callback):
            try:
                callback()
            except Exception as exc:
                report_error(self, "pause_recording." + context, exc)

        try:
            session_id = self.recording_session_id
            previous_thread = vars(self).get("pause_transition_thread")
            had_watchdog = bool(vars(self).get("recording_watchdog_job"))
            delivery = self._pause_delivery = _PauseDelivery(session_id)
            self.is_pause_transitioning = True

            best_effort("requested_log", lambda: self.diagnostic_log("pause_recording_requested", {
                "recording_session_id": session_id,
                "segments": [str(p) for p in self.segments],
                "recorded_seconds": self.recorded_seconds,
            }))
            for context, callback in (
                ("pause_button", lambda: self.set_pause_button("disabled", "⏳ Ставлю паузу...")),
                ("stop_button", lambda: self.stop_button.configure(state="disabled")),
                ("overlay", lambda: self.annotation_overlay.update_record_controls() if self.annotation_overlay else None),
                ("state", lambda: self.set_rec_state("saving")),
                ("status", lambda: self.status_var.set("Ставлю запись на паузу: корректно закрываю текущий сегмент FFmpeg...")),
            ):
                if not delivery.current(self):
                    return
                best_effort(context, callback)

            accepted = False
            for _attempt in range(2):
                if not delivery.current(self):
                    return
                # A start exception is not evidence that the worker never entered.
                # Entry and revocation arbitrate under the same token lock.
                gate = {"allowed": True, "entered": False}

                def enter(token, attempt=gate):
                    with token.lock:
                        if not attempt["allowed"] or attempt["entered"]:
                            return
                        attempt["entered"] = True
                    self._pause_recording_worker(token)

                try:
                    self.pause_transition_thread = threading.Thread(
                        target=enter, args=(delivery,), name="pause_recording_worker", daemon=True,
                    )
                    self.pause_transition_thread.start()
                    accepted = True
                except Exception as exc:
                    with delivery.lock:
                        accepted = gate["entered"]
                        if not accepted:
                            gate["allowed"] = False
                    report_error(self, "pause_recording.worker_launch", exc)
                if accepted:
                    break

            if accepted:
                if delivery.current(self):
                    best_effort("cancel_watchdog", lambda: self.cancel_recording_watchdog())
                return

            # Neither attempt entered: the current segment and process are intact.
            if not delivery.current(self):
                return
            self._pause_delivery = None
            self.pause_transition_thread = previous_thread
            self.is_pause_transitioning = False

            def restored():
                return (self.recording_session_id == session_id
                        and getattr(self, "running", True)
                        and not getattr(self, "_exiting", False)
                        and RecordingState.from_flags(self).can_pause)

            # Restore GUI only while this is still the same active recording.
            # The launch guard blocks recursive pause but not a new stop request.
            for context, callback in (
                ("restore_pause", lambda: self.set_pause_button("normal", "⏸ Пауза")),
                ("restore_stop", lambda: self.stop_button.configure(state="normal")),
                ("restore_overlay", lambda: self.annotation_overlay.update_record_controls() if self.annotation_overlay else None),
                ("restore_state", lambda: self.set_rec_state("recording")),
                ("launch_failed_status", lambda: self.status_var.set("Не удалось запустить паузу. Запись продолжается.")),
            ):
                if not restored():
                    return
                best_effort(context, callback)

            if not restored():
                return
            # Keep the original deadline. Rearm only a previously owned watchdog
            # consumed during the failed transition, not an absent watchdog.
            if had_watchdog and not vars(self).get("recording_watchdog_job"):
                best_effort("restore_watchdog", lambda: self.schedule_recording_watchdog())
            if not restored():
                return

            # Manual stop, auto-stop and exit requested during the transition
            # must not wait forever for a worker that was never launched.
            requested = bool(getattr(self, "_stop_after_transition_requested", False)
                             or getattr(self, "_exit_after_finalize", False))
            self._stop_after_transition_requested = False
            if not self.finish_pending_auto_stop() and requested and restored():
                self.stop_recording()
        finally:
            self._pause_launch_active = False

    def _pause_recording_worker(self, delivery):
        if not delivery.current(self):
            return
        ok = False
        error_text = None
        try:
            segment_perf_end = time.perf_counter()
            self.stop_current_segment()
            if self.segment_started_at is not None:
                self.commit_current_segment_duration(segment_perf_end, reason="pause")
            ok = True
        except Exception as exc:
            error_text = str(exc)
            report_error(self, "pause_recording_worker", exc)
        finally:
            delivery.publish(self, (ok, error_text))

    def _finish_pause_recording(self, ok, error_text=None):
        self.is_pause_transitioning = False
        if ok:
            self.is_paused = True
        if getattr(self, "_stop_after_transition_requested", False):
            self._stop_after_transition_requested = False
            if self.finish_pending_auto_stop():
                return
            self.stop_recording()
            return
        if not ok:
            if self.finish_pending_auto_stop():
                return
            self.schedule_recording_watchdog()
            try:
                self.set_pause_button("normal", "⏸ Пауза")
                self.stop_button.configure(state="normal")
                if self.annotation_overlay:
                    self.annotation_overlay.update_record_controls()
                self.set_rec_state("recording")
                messagebox.showerror("Ошибка паузы", error_text or "Не удалось корректно поставить запись на паузу.")
                self.status_var.set("Ошибка паузы. Лучше останови запись и проверь лог.")
            except Exception:
                pass
            return
        if self.finish_pending_auto_stop():
            return
        try:
            self.set_pause_button("normal", "▶ Продолжить")
            self.stop_button.configure(state="normal")
            if self.annotation_overlay:
                self.annotation_overlay.update_pause_button_text()
            self.set_rec_state("paused")
            self.status_var.set("Пауза. Нажми «Продолжить», чтобы писать дальше.")
        except Exception:
            pass

    @_segment_transition
    def resume_recording(self):
        if (vars(self).get("_resume_transition_active", False)
                or not RecordingState.from_flags(self).can_resume
                or not getattr(self, "running", True)
                or getattr(self, "_exiting", False)
                or vars(self).get("_process_shutdown_started", False)):
            return
        self._resume_transition_active = True

        def best_effort(context, callback):
            try:
                callback()
            except Exception as exc:
                report_error(self, "resume_recording." + context, exc)

        try:
            session_id = self.recording_session_id
            self.is_pause_transitioning = True

            def same_session():
                return (self.recording_session_id == session_id
                        and getattr(self, "running", True)
                        and not getattr(self, "_exiting", False)
                        and not vars(self).get("_process_shutdown_started", False)
                        and self.is_recording and not self.is_finalizing
                        and not getattr(self, "is_starting", False))

            def transitioning():
                return (same_session() and self.is_paused
                        and self.is_pause_transitioning)

            best_effort("requested_log", lambda: self.diagnostic_log("resume_recording_requested", {
                "recording_session_id": session_id,
                "segments_before_resume": [str(p) for p in self.segments],
            }))
            for context, callback in (
                ("pause_button", lambda: self.set_pause_button("disabled", "⏳ Продолжаю...")),
                ("stop_button", lambda: self.stop_button.configure(state="disabled")),
                ("overlay", lambda: self.annotation_overlay.update_record_controls() if self.annotation_overlay else None),
                ("status", lambda: self.status_var.set("Продолжаю запись: запускаю новый сегмент...")),
            ):
                if not transitioning():
                    return
                best_effort(context, callback)
            if not transitioning():
                return

            # start_new_segment owns media startup and its cleanup. Do not retry
            # or change process/segment ownership if it raises.
            error_text = None
            try:
                yield from (self.start_new_segment() or ())
            except Exception as exc:
                error_text = str(exc)
                report_error(self, "resume_recording.start_new_segment", exc)
            if not transitioning():
                return

            resumed = error_text is None
            self.is_paused = not resumed
            self.is_pause_transitioning = False

            def completed():
                return (same_session() and not self.is_pause_transitioning
                        and self.is_paused == (not resumed))

            # A stop requested while start_new_segment was pumping GUI feedback
            # must be delivered on either outcome, after committing the flags.
            # Coalesce the pending auto-stop, manual stop and save-before-exit.
            requested = bool(vars(self).get("_stop_after_transition_requested", False)
                             or vars(self).get("_exit_after_finalize", False))
            self._stop_after_transition_requested = False
            if self.finish_pending_auto_stop():
                return
            if not completed():
                return
            if requested:
                self.stop_recording()
                return

            if resumed:
                best_effort("watchdog", lambda: self.schedule_recording_watchdog())
            for context, callback in (
                ("restore_pause", lambda: self.set_pause_button(
                    "normal", "⏸ Пауза" if resumed else "▶ Продолжить")),
                ("restore_stop", lambda: self.stop_button.configure(state="normal")),
                ("restore_overlay", lambda: self.annotation_overlay.update_pause_button_text() if self.annotation_overlay else None),
                ("restore_state", lambda: self.set_rec_state("recording" if resumed else "paused")),
            ):
                if not completed():
                    return
                best_effort(context, callback)
            if not completed():
                return
            if resumed:
                best_effort("resumed_status", lambda: self.status_var.set("Запись продолжена..."))
            else:
                best_effort("failure_status", lambda: self.status_var.set("Не удалось продолжить запись. Проверь лог."))
                if completed():
                    best_effort("failure_dialog", lambda: messagebox.showerror("Ошибка продолжения записи", error_text))
        finally:
            self._resume_transition_active = False

    def request_automatic_segment_restart(self, reason_kind, details=None):
        if (vars(self).get("_restart_launch_active", False)
                or not self.is_recording or self.is_paused or self.is_finalizing
                or getattr(self, "is_pause_transitioning", False)
                or getattr(self, "is_starting", False)
                or not getattr(self, "running", True)
                or getattr(self, "_exiting", False)
                or vars(self).get("_process_shutdown_started", False)):
            return False

        payload = dict(details or {})
        reason_kind = str(reason_kind)
        payload["reason_kind"] = reason_kind
        self._restart_launch_active = True

        def best_effort(context, callback):
            try:
                callback()
            except Exception as exc:
                report_error(self, "automatic_segment_restart." + context, exc)

        try:
            self.is_pause_transitioning = True
            self.automatic_segment_restart_generation += 1
            restart_generation = self.automatic_segment_restart_generation
            restart_session_id = self.recording_session_id
            result_queue = self.automatic_segment_restart_result_queue
            delivery = self._restart_delivery = _RestartDelivery(
                restart_session_id, restart_generation, result_queue)
            poll_allowed = False

            def current():
                return (vars(self).get("_restart_delivery") is delivery
                        and self.recording_session_id == restart_session_id
                        and self.automatic_segment_restart_generation == restart_generation
                        and self.automatic_segment_restart_result_queue is result_queue
                        and getattr(self, "running", True)
                        and not getattr(self, "_exiting", False)
                        and not vars(self).get("_process_shutdown_started", False)
                        and self.is_recording and self.is_pause_transitioning
                        and not self.is_paused and not self.is_finalizing
                        and not getattr(self, "is_starting", False))

            def salvage(error):
                nonlocal poll_allowed
                poll_allowed = False
                if current():
                    handle = self.automatic_segment_restart_poll_job
                    self.automatic_segment_restart_poll_job = None
                    if handle is not None:
                        best_effort("cancel_initial_poll", lambda: self.root.after_cancel(handle))
                    if current():
                        # No restart worker entered: only the regular stop path
                        # may close or publish the current recording.
                        self._restart_delivery = None
                        self._finish_automatic_segment_restart(False, reason_kind, payload, error)
                return False

            try:
                while True:
                    try:
                        result_queue.get_nowait()
                    except queue.Empty:
                        break
            except Exception as exc:
                report_error(self, "automatic_segment_restart.drain", exc)
                return salvage(str(exc))

            for context, callback in (
                ("started_log", lambda: self.diagnostic_log(
                    "automatic_segment_restart_started", payload, level="WARN")),
                ("pause_button", lambda: self.set_pause_button("disabled", "⏳ Восстанавливаю...")),
                ("stop_button", lambda: self.stop_button.configure(state="disabled")),
                ("overlay", lambda: self.annotation_overlay.update_record_controls() if self.annotation_overlay else None),
                ("state", lambda: self.set_rec_state("saving")),
                ("status", lambda: self.status_var.set("Восстанавливаю захват: закрываю текущий сегмент и запускаю новый...")),
            ):
                if not current():
                    return False
                best_effort(context, callback)
            if not current():
                return False

            def initial_poll():
                nonlocal poll_allowed
                if poll_allowed and current():
                    poll_allowed = False
                    self._poll_automatic_segment_restart_result(restart_generation)

            # The GUI must own a result callback before media work can begin.
            # A scheduler that enqueues then raises does not authorize delivery.
            try:
                handle = self.root.after(50, initial_poll)
            except Exception as exc:
                report_error(self, "automatic_segment_restart.initial_poll", exc)
                return salvage(str(exc))
            if not current():
                best_effort("cancel_stale_initial_poll", lambda: self.root.after_cancel(handle))
                return False
            self.automatic_segment_restart_poll_job = handle
            poll_allowed = True

            accepted = False
            error = None
            for _attempt in range(2):
                if not current():
                    return False
                entry_lock = threading.Lock()
                gate = {"allowed": True, "entered": False}

                def enter(lock=entry_lock, attempt=gate):
                    with lock:
                        if not attempt["allowed"] or attempt["entered"]:
                            return
                        attempt["entered"] = True
                    self._automatic_segment_restart_worker(
                        reason_kind, payload, restart_generation,
                        restart_session_id, result_queue, delivery)

                try:
                    self.automatic_segment_restart_thread = threading.Thread(
                        target=enter, name="automatic_segment_restart_worker", daemon=True)
                    self.automatic_segment_restart_thread.start()
                    accepted = True
                except Exception as exc:
                    error = str(exc)
                    with entry_lock:
                        accepted = gate["entered"]
                        if not accepted:
                            gate["allowed"] = False
                    report_error(self, "automatic_segment_restart.worker_launch", exc)
                if accepted:
                    break
            if not accepted:
                return salvage(error)
            if current():
                best_effort("cancel_watchdog", lambda: self.cancel_recording_watchdog())
            return True
        finally:
            self._restart_launch_active = False

    def _automatic_segment_restart_worker(
        self,
        reason_kind,
        details,
        restart_generation,
        restart_session_id,
        result_queue,
        delivery=None,
    ):
        ok = False
        error_text = None
        try:
            segment_perf_end = time.perf_counter()
            self.stop_current_segment()
            if self.segment_started_at is not None:
                self.commit_current_segment_duration(
                    segment_perf_end,
                    reason=f"automatic_restart:{reason_kind}",
                )
            ok = True
        except Exception as exc:
            error_text = str(exc)
            report_error(self, "automatic_segment_restart_worker", exc)
        finally:
            result = {
                "restart_generation": int(restart_generation),
                "recording_session_id": restart_session_id,
                "stop_ok": bool(ok),
                "reason_kind": str(reason_kind),
                "details": dict(details or {}),
                "error_text": error_text,
            }
            # Retry publication only, never the media close or timing commit.
            for attempt in range(3):
                try:
                    result_queue.put_nowait(result)
                    break
                except queue.Full as exc:
                    if attempt == 2:
                        report_error(self, "automatic_segment_restart_worker.enqueue_result", exc)
                        break
                    try:
                        result_queue.get_nowait()
                    except queue.Empty:
                        # The GUI may have drained the queue since put_nowait.
                        pass
                    except Exception as eviction_error:
                        report_error(self, "automatic_segment_restart_worker.evict_result", eviction_error)
                except Exception as exc:
                    report_error(self, "automatic_segment_restart_worker.enqueue_result", exc)
            # Publish the detached result after all queue attempts, so GUI
            # completion cannot race the worker's remaining queue retries.
            if delivery is not None:
                delivery.publish(result)

    def _poll_automatic_segment_restart_result(self, restart_generation):
        """Главный Tk-поток принимает результат worker через очередь."""
        if int(restart_generation) != int(self.automatic_segment_restart_generation):
            return
        session_id = self.recording_session_id
        result_queue = self.automatic_segment_restart_result_queue
        delivery = vars(self).get("_restart_delivery")
        if (not isinstance(delivery, _RestartDelivery)
                or threading.get_ident() != delivery.gui_ident):
            return

        def current():
            return (
                delivery.current(self)
                and int(self.automatic_segment_restart_generation) == int(restart_generation)
                and self.recording_session_id == session_id
                and self.automatic_segment_restart_result_queue is result_queue
                and getattr(self, "running", True)
                and not getattr(self, "_exiting", False)
                and not vars(self).get("_process_shutdown_started", False)
                and self.is_recording and self.is_pause_transitioning
                and not self.is_finalizing
                and not getattr(self, "is_paused", False)
                and not getattr(self, "is_starting", False)
            )

        if not current():
            return
        self.automatic_segment_restart_poll_job = None
        while current():
            try:
                result = result_queue.get_nowait()
            except queue.Empty:
                break
            except Exception as exc:
                report_error(self, "automatic_segment_restart.poll_queue", exc)
                break
            try:
                # Preserve validation/diagnostics while draining queue hints.
                # Only the owned worker token can authorize completion.
                int(result.get("restart_generation", -1))
            except (AttributeError, TypeError, ValueError) as exc:
                report_error(self, "automatic_segment_restart.poll_result", exc)

        if not current():
            return
        selected = self._claim_restart_delivery(delivery)
        if selected is not None:
            self._finish_automatic_segment_restart(
                selected["stop_ok"], selected["reason_kind"],
                selected["details"], selected["error_text"])
            return

        for _attempt in range(2):
            if not current():
                return
            token = {"allowed": False, "handle": None}

            def deliver(owned=token):
                if (
                    not owned["allowed"] or not current()
                    or self.automatic_segment_restart_poll_job != owned["handle"]
                ):
                    return
                owned["allowed"] = False
                self._poll_automatic_segment_restart_result(restart_generation)

            try:
                handle = self.root.after(100, deliver)
            except Exception as exc:
                report_error(self, "automatic_segment_restart.recurring_poll", exc)
                continue
            if not current():
                try:
                    self.root.after_cancel(handle)
                except Exception as exc:
                    report_error(self, "automatic_segment_restart.cancel_poll", exc)
                return
            token["handle"] = handle
            self.automatic_segment_restart_poll_job = handle
            token["allowed"] = True
            return

    @_segment_transition
    def _finish_automatic_segment_restart(self, stop_ok, reason_kind, details, error_text=None):
        if (vars(self).get("_restart_completion_active", False)
                or not getattr(self, "is_pause_transitioning", False)
                or not getattr(self, "running", True)
                or getattr(self, "_exiting", False)
                or vars(self).get("_process_shutdown_started", False)
                or not self.is_recording or self.is_finalizing
                or getattr(self, "is_paused", False)
                or getattr(self, "is_starting", False)):
            return
        self._restart_completion_active = True

        def best_effort(context, callback):
            try:
                callback()
            except Exception as exc:
                report_error(self, "automatic_segment_restart." + context, exc)

        try:
            session_id = self.recording_session_id
            generation = vars(self).get("automatic_segment_restart_generation")
            self.automatic_segment_restart_thread = None

            def same_session():
                return (self.recording_session_id == session_id
                        and vars(self).get("automatic_segment_restart_generation") == generation
                        and getattr(self, "running", True)
                        and not getattr(self, "_exiting", False)
                        and not vars(self).get("_process_shutdown_started", False)
                        and self.is_recording and not self.is_finalizing
                        and not getattr(self, "is_paused", False)
                        and not getattr(self, "is_starting", False))

            def transitioning():
                return same_session() and self.is_pause_transitioning

            def completed():
                return same_session() and not self.is_pause_transitioning

            restart_ok = False
            previous_segment = str(self.segments[-1]) if self.segments else None
            if stop_ok:
                try:
                    yield from (self.start_new_segment() or ())
                    restart_ok = True
                except Exception as exc:
                    error_text = str(exc)
                    report_error(self, "automatic_segment_restart.start_new_segment", exc)
                if not transitioning():
                    return
                if restart_ok:
                    # Recovery bookkeeping is diagnostic, not media startup.
                    def link_recovery():
                        recovery = (getattr(self, "capture_recovery_segments", {}) or {}).get(previous_segment)
                        if recovery is not None:
                            recovery["resume_segment_path"] = str(self.segments[-1])
                    best_effort("link_recovery", link_recovery)
            if not transitioning():
                return

            if not restart_ok:
                reason = (
                    "Не удалось автоматически восстановить запись после сбоя сегмента"
                    + (f": {error_text}" if error_text else ".")
                )
                self.recording_failure_reason = reason
                failure_details = dict(details or {})
                failure_details.update({
                    "reason_kind": reason_kind,
                    "stop_ok": bool(stop_ok),
                    "error": error_text,
                    "reason": reason,
                })
                # Preserve the primary failure, even if diagnostics cannot write.
                best_effort("failure_log", lambda: self.diagnostic_log(
                    "automatic_segment_restart_failed", failure_details, level="ERROR"))
                if not transitioning():
                    return
                best_effort("problem_log", lambda: self.append_problem_error(
                    "automatic_segment_restart_failed", reason))
                if not transitioning():
                    return

            # Commit the transition before invoking stop, the timer or GUI traces.
            self.is_pause_transitioning = False
            requested = bool(vars(self).get("_stop_after_transition_requested", False)
                             or vars(self).get("_exit_after_finalize", False)
                             or not restart_ok)
            self._stop_after_transition_requested = False
            if not restart_ok:
                # A failure must still save even if an auto-stop trace cancels its timer.
                # Clear a consumed timer request; retain the failure-specific status.
                self._pending_auto_stop_generation = None
                best_effort("failure_status", lambda: self.status_var.set(reason + " Сохраняю доступные сегменты..."))
            else:
                if self.finish_pending_auto_stop():
                    return
            if not completed():
                return
            if requested:
                self.stop_recording()
                return

            success_details = dict(details or {})
            success_details.update({
                "reason_kind": reason_kind,
                "new_segment_index": self.segment_index,
                "new_segment_path": str(self.segments[-1]) if self.segments else None,
            })
            best_effort("success_log", lambda: self.diagnostic_log(
                "automatic_segment_restart_succeeded", success_details, level="WARN"))
            if not completed():
                return
            best_effort("watchdog", lambda: self.schedule_recording_watchdog())
            for context, callback in (
                ("pause_button", lambda: self.set_pause_button("normal", "⏸ Пауза")),
                ("stop_button", lambda: self.stop_button.configure(state="normal")),
                ("overlay", lambda: self.annotation_overlay.update_record_controls() if self.annotation_overlay else None),
                ("state", lambda: self.set_rec_state("recording")),
                ("status", lambda: self.status_var.set("Запись продолжается в новом сегменте: длинный WAV безопасно закрыт." if reason_kind == "coreaudio_wav_size_guard" else "Захват восстановлен. Запись продолжается в новом сегменте.")),
            ):
                if not completed():
                    return
                best_effort(context, callback)
        finally:
            self._restart_completion_active = False

    def stop_recording(self):
        """Останавливает запись без подвешивания GUI.

        Тяжёлая часть — остановка DXcam/FFmpeg, проверка сегментов и сборка
        итогового файла — выполняется в отдельном потоке. Tkinter остаётся
        отзывчивым, а FFmpeg получает корректный EOF вместо принудительного kill.
        """
        if vars(self).get("_stop_launch_active", False):
            return
        if getattr(self, "is_starting", False):
            # Startup pumps Tk events before publishing the process and segment.
            self._stop_after_start_requested = True
            return
        if not self.is_recording or self.is_finalizing:
            self.diagnostic_log("stop_recording_ignored", {
                "is_recording": self.is_recording,
                "is_finalizing": self.is_finalizing,
                "is_pause_transitioning": getattr(self, "is_pause_transitioning", False),
            }, level="WARN")
            return
        if getattr(self, "is_pause_transitioning", False):
            # Стоп во время паузы/продолжения/восстановления больше не теряется:
            # выполним его сразу после завершения перехода, без второго клика.
            self._stop_after_transition_requested = True
            self.diagnostic_log("stop_recording_deferred_until_transition_end", {
                "is_recording": self.is_recording,
                "is_finalizing": self.is_finalizing,
                "is_pause_transitioning": True,
            }, level="WARN")
            try:
                self.status_var.set("Останавливаю после завершения паузы/продолжения...")
            except Exception:
                pass
            return

        # Snapshot ordinary values on the GUI thread before claiming finalization.
        # Guard traces/callbacks that might re-enter stop during preparation or rollback.
        self._stop_launch_active = True

        def best_effort(context, callback):
            try:
                callback()
            except Exception as exc:
                report_error(self, "stop_recording." + context, exc)

        try:
            session_id = self.recording_session_id
            try:
                output_path = self.make_output_path_at_save_time()
                audio_bitrate = self.normalize_audio_bitrate_value(self.audio_bitrate_var.get())
                save_hevc = self.should_use_hevc()
            except Exception as exc:
                report_error(self, "stop_recording.snapshot", exc)
                best_effort("snapshot_status", lambda: self.status_var.set(
                    "Не удалось подготовить сохранение. Попробуй остановить запись ещё раз."))
                return

            def same_session():
                return (self.recording_session_id == session_id and self.is_recording
                        and not vars(self).get("_exiting", False)
                        and vars(self).get("running", True))

            if not same_session() or self.is_finalizing:
                return
            # A transition can start during a GUI snapshot callback.
            if getattr(self, "is_starting", False):
                self._stop_after_start_requested = True
                return
            if getattr(self, "is_pause_transitioning", False):
                self._stop_after_transition_requested = True
                return

            # Nothing has stopped yet. Keep the existing timers until launch is
            # accepted, and retain the prior save metadata for a failed launch.
            missing = object()
            fields = ("recording_stop_requested_perf", "recording_save_hevc",
                      "recording_audio_bitrate", "output_path", "finalize_thread")
            previous = {name: vars(self).get(name, missing) for name in fields}
            had_watchdog = bool(vars(self).get("recording_watchdog_job"))
            delivery = self._recording_stop_delivery = _RecordingStopDelivery(session_id)
            self.recording_stop_requested_perf = time.perf_counter()
            self.is_finalizing = True
            was_paused = bool(self.is_paused)
            self.recording_save_hevc = save_hevc
            self.recording_audio_bitrate = audio_bitrate
            self.output_path = output_path

            def current():
                return (same_session() and self.is_finalizing
                        and vars(self).get("_recording_stop_delivery") is delivery)

            best_effort("requested_log", lambda: self.diagnostic_log("stop_recording_requested", {
                "recording_session_id": session_id,
                "was_paused": was_paused,
                "output_path": self.output_path,
                "segments": [str(p) for p in self.segments],
                "recorded_media_seconds": self.recorded_seconds,
                "recorded_wall_seconds": self.recorded_wall_seconds,
                "settings": self.collect_settings_snapshot(),
            }))

            # Feedback is optional; no widget or log may prevent the save worker.
            # Do not stop overlays before the capture segment has actually stopped.
            for context, callback in (
                ("start_button", lambda: self.start_button.configure(state="disabled")),
                ("pause_button", lambda: self.set_pause_button("disabled", "⏸ Пауза")),
                ("stop_button", lambda: self.stop_button.configure(state="disabled")),
                ("settings", lambda: self.set_settings_window_enabled(False)),
                ("state", lambda: self.set_rec_state("saving")),
                ("status", lambda: self.status_var.set("Останавливаю запись и сохраняю файл...")),
            ):
                if not current():
                    return
                best_effort(context, callback)

            accepted = False
            for _attempt in range(2):
                if not current():
                    return
                # A start() exception can occur after entry. Arbitrate worker
                # entry vs revocation under one lock before any retry; a revoked
                # target may still run later, but it cannot touch media or Tk.
                gate = {"allowed": True, "entered": False}

                def enter(paused, token, attempt=gate):
                    with token.lock:
                        if not attempt["allowed"] or attempt["entered"]:
                            return
                        attempt["entered"] = True
                    self._stop_recording_worker(paused, token)

                try:
                    self.finalize_thread = threading.Thread(
                        target=enter, args=(was_paused, delivery), daemon=True,
                    )
                    self.finalize_thread.start()
                    accepted = True
                except Exception as exc:
                    with delivery.lock:
                        accepted = gate["entered"]
                        if not accepted:
                            gate["allowed"] = False
                    report_error(self, "stop_recording.worker_launch", exc)
                if accepted:
                    break

            if accepted:
                # The worker cannot call Tk. Cancel the existing timers only
                # after a launch has been accepted, and never for a new session.
                if current():
                    best_effort("cancel_auto_stop", lambda: self.cancel_auto_stop())
                if current():
                    best_effort("cancel_watchdog", lambda: self.cancel_recording_watchdog())
                return

            # Both attempts failed before entry. No worker owns the recording.
            # Restore the original snapshot, keep the segment/process intact,
            # and allow another explicit stop/exit request. Preserve exit intent.
            if not current():
                return
            self._recording_stop_delivery = None
            for name, value in previous.items():
                if value is missing:
                    vars(self).pop(name, None)
                else:
                    setattr(self, name, value)

            for context, callback in (
                ("restore_start", lambda: self.start_button.configure(state="disabled")),
                ("restore_pause", lambda: self.set_pause_button(
                    "normal", "▶ Продолжить" if was_paused else "⏸ Пауза")),
                ("restore_stop", lambda: self.stop_button.configure(state="normal")),
                ("restore_settings", lambda: self.set_settings_window_enabled(False)),
            ):
                if not same_session():
                    return
                best_effort(context, callback)
            if not same_session():
                return
            # The real indicator write trace reads is_finalizing to lay out
            # the controls. Commit rollback before that feedback, while the
            # launch guard still rejects recursive stop requests.
            self.is_finalizing = False
            best_effort("restore_state", lambda: self.set_rec_state("paused" if was_paused else "recording"))
            if not same_session():
                return
            best_effort("launch_failed_status", lambda: self.status_var.set(
                "Не удалось запустить сохранение. "
                + ("Запись на паузе." if was_paused else "Видео ещё не сохранено.")
                + " Нажми «Стоп» ещё раз."))
            # Restore only a previously owned watchdog consumed during launch.
            # Do not restart a consumed auto-stop or a watchdog that initiated
            # this stop request: permanent launch failure must not loop.
            if (same_session() and not was_paused and had_watchdog
                    and not vars(self).get("recording_watchdog_job")):
                best_effort("restore_watchdog", lambda: self.schedule_recording_watchdog())
        finally:
            self._stop_launch_active = False

    def _stop_recording_worker(self, was_paused, delivery=None):
        # Direct synthetic callers may use a token installed by their GUI fixture.
        if delivery is None:
            delivery = vars(self).get("_recording_stop_delivery")
        if not isinstance(delivery, _RecordingStopDelivery) or not delivery.current(self):
            return
        save_success = False
        self.pending_output_path = None
        error_text = None
        debug_log = None
        post_diagnostics_context = None
        try:
            self.diagnostic_log("stop_recording_worker_start", {
                "recording_session_id": self.recording_session_id,
                "was_paused": was_paused,
                "segments": [str(p) for p in self.segments],
                "output_path": self.output_path,
                "recording_failure_reason": self.recording_failure_reason,
            })
        except Exception as exc:
            report_error(self, "stop_recording_worker.initial_log", exc)
        try:
            if not was_paused:
                segment_perf_end = time.perf_counter()
                self.stop_current_segment()
                if self.segment_started_at is not None:
                    self.commit_current_segment_duration(segment_perf_end, reason="stop")

            writer = vars(self).get("_failed_start_process")
            if writer is not None and writer.poll() is None:
                raise RuntimeError("FFmpeg не завершён. Исходные сегменты оставлены для восстановления.")
            delivery.publish(self, "overlay", ())

            stamp = None
            if vars(self).get("_temp_identity"):
                try:
                    stamp = source_stamp(self.temp_dir)
                except (OSError, ValueError) as exc:
                    report_error(self, "recording.source_stamp", exc)
            candidate = self.prepare_recording_output()
            self.merge_segments()
            self.validate_media_file(candidate, label="итоговый файл")
            request_to_stop_seconds = None
            try:
                if self.recording_start_requested_perf is not None and self.recording_stop_requested_perf is not None:
                    request_to_stop_seconds = max(
                        0.0,
                        float(self.recording_stop_requested_perf) - float(self.recording_start_requested_perf),
                    )
            except Exception:
                request_to_stop_seconds = None
            self.stop_recording_performance_sampler()
            timing_summary = self.log_video_timing_summary(
                candidate,
                label="итоговый файл",
                expected_wall_seconds=self.recorded_wall_seconds,
                # Если медиа-счётчик местами был заполнен wall-clock fallback,
                # его сравнение с длительностью файла бессмысленно и даёт ложный
                # media_ratio warning. Валидация остаётся на реальных PTS файла.
                expected_media_seconds=(
                    None if getattr(self, "_media_counter_has_wall_fallback", False)
                    else self.recorded_seconds
                ),
                requested_wall_seconds=request_to_stop_seconds,
            )
            self.last_video_timing_summary = timing_summary
            if (timing_summary and "audio_video_timing" in timing_summary
                    and not timing_summary["audio_video_timing"]):
                self._check_requested_audio(candidate, {}, present=False)
            if self.should_skip_final_timing_validation(
                timing_summary,
                bool(self.get_ffprobe_path()),
            ):
                try:
                    self.diagnostic_log("final_timing_validation_skipped_no_ffprobe", {
                        "recording_session_id": self.recording_session_id,
                        "output_path": self.output_path,
                        "note_for_ai": (
                            "ffprobe отсутствует, поэтому итоговый тайминг не проверен. "
                            "Файл уже прошёл validate_media_file (контейнер, видеодорожка, "
                            "декодирование первого кадра) и публикуется с этим предупреждением."
                        ),
                    }, level="WARN")
                except Exception as exc:
                    report_error(self, "stop_recording_worker.timing_warning", exc)
                try:
                    self.problem_log_event("final_timing_validation_skipped_no_ffprobe", {
                        "recording_session_id": self.recording_session_id,
                        "output_path": self.output_path,
                    }, level="WARN")
                except Exception as exc:
                    report_error(self, "stop_recording_worker.timing_problem_log", exc)
            else:
                self.validate_final_timing_summary(timing_summary)
            self.publish_recording_output()
            save_success = True
            if stamp and self.recording_failure_reason and not vars(self).get("_unreadable_fragment"):
                self._mark_saved_session(self.temp_dir, self.output_path, stamp)
            if vars(self).get("_temp_identity") and not self.recording_failure_reason:
                try:
                    path = Path(self.output_path)
                    self._published_recording = (path, _recording_identity(path))
                except OSError as exc:
                    report_error(self, "recording_output_identity", exc)
            if timing_summary is not None:
                timing_summary["path"] = str(self.output_path)
            try:
                timing_path = getattr(self, "session_timing_detail_path", None)
                if timing_path and timing_summary is not None:
                    Path(timing_path).write_text(
                        json.dumps(timing_summary, ensure_ascii=False, indent=2), encoding="utf-8",
                    )
                post_diagnostics_context = self.build_post_save_diagnostics_context(
                    timing_summary,
                    outcome="saved",
                )
                # A report failure cannot revoke an already validated and published video.
                self.write_pending_post_diagnostics_report(post_diagnostics_context)
                debug_log = self.copy_debug_log_to_output()
            except Exception as exc:
                report_error(self, "stop_recording_worker.post_save_diagnostics", exc)
        except Exception as exc:
            error_text = str(exc)
            report_error(self, "stop_recording_worker", exc)
            try:
                incomplete_path = self.quarantine_incomplete_output()
            except Exception as quarantine_error:
                incomplete_path = None
                report_error(self, "stop_recording_worker.quarantine", quarantine_error)
            if incomplete_path:
                error_text += f"\nНеполный результат сохранён отдельно: {incomplete_path}"
        finally:
            try:
                self.stop_recording_performance_sampler()
            except Exception:
                pass
            try:
                if save_success and self.recording_failure_reason:
                    outcome = "Запись сохранена с предупреждением; доступная корректная часть сохранена."
                elif save_success:
                    outcome = "Файл успешно сохранён."
                else:
                    outcome = "Ошибка сохранения или сборки итогового видео."
                self.write_ai_problem_summary(
                    outcome=outcome,
                    error_text=error_text or self.recording_failure_reason,
                )
            except Exception:
                pass
            self._pending_post_diagnostics_context = post_diagnostics_context
            try:
                self.embed_recording_log_in_diagnostics(self.current_log_path, max_chars=20000)
            except Exception as exc:
                report_error(self, "stop_recording_worker.embed_log", exc)
            try:
                self.diagnostic_log("stop_recording_worker_finish", {
                    "recording_session_id": self.recording_session_id,
                    "save_success": save_success,
                    "error_text": error_text,
                    "debug_log": debug_log,
                    "output_path": self.output_path,
                    "recording_failure_reason": self.recording_failure_reason,
                    "incomplete_output_path": self.incomplete_output_path,
                }, level="WARN" if save_success and self.recording_failure_reason else ("INFO" if save_success else "ERROR"))
            except Exception as exc:
                report_error(self, "stop_recording_worker.final_log", exc)
            delivery.publish(self, "finished", (save_success, error_text, debug_log))



    def _finish_stop_recording(self, save_success, error_text, debug_log):
        # GUI completion is one-shot. Diagnostic callbacks may re-enter.
        if (vars(self).get("_finish_stop_active", False)
                or not self.is_finalizing or not self.running
                or getattr(self, "_exiting", False)):
            return
        self._finish_stop_active = True
        self._finalize_exit_token = None
        session_id = self.recording_session_id
        failure_reason = getattr(self, "recording_failure_reason", None)

        def current():
            return (self.running and not getattr(self, "_exiting", False)
                    and self.recording_session_id == session_id)

        def idle():
            return (current() and not self.is_recording and not self.is_finalizing
                    and not getattr(self, "is_starting", False)
                    and not self.is_pause_transitioning)

        def show_result():
            return idle() and not getattr(self, "_exit_after_finalize", False)

        def set_status(message):
            try:
                self.status_var.set(message)
            except Exception as exc:
                report_error(self, "finish_stop_recording.status", exc)

        try:
            self.diagnostic_log("finish_stop_recording_ui", {
                "recording_session_id": session_id,
                "save_success": save_success,
                "error_text": error_text,
                "debug_log": debug_log,
                "output_path": self.output_path,
                "exit_after_finalize": bool(getattr(self, "_exit_after_finalize", False)),
                "recording_failure_reason": failure_reason,
            }, level="INFO" if save_success else "ERROR")
        except Exception as exc:
            report_error(self, "finish_stop_recording.initial_log", exc)
        try:
            if not current():
                return
            self.is_recording = False
            self.is_paused = False
            self.is_finalizing = False
            self.is_pause_transitioning = False
            self._stop_after_transition_requested = False
            self.stop_keys_overlay()
            self.stop_cursor_highlight_overlay()
            if self.annotation_overlay and self.draw_enabled_var.get():
                self.annotation_overlay.reset_after_recording_stopped()
            else:
                self.close_annotation_overlay()
            self.annotation_toolbar_clean_frame = None
            self.start_button.configure(state="normal")
            self.set_pause_button("disabled", "⏸ Пауза")
            self.stop_button.configure(state="disabled")
            self.set_settings_window_enabled(True)
            self.set_rec_state("ready")
            self.timer_var.set("00:00:00")
            # DXcam-буфер в стабильной сборке отключён: повторный старт должен
            # идти через FFmpeg ddagrab/gdigrab без Python-DXcam singleton.

            if save_success:
                self.result_has_video = True
                try:
                    self.last_output_path = Path(self.output_path).resolve(strict=False)
                except Exception:
                    self.last_output_path = Path(self.output_path)
                self.last_debug_log_path = debug_log or self.current_session_log_dir or self.current_log_path
                self.update_after_recording_buttons()
                # Закрываем live-маршрут 01-файла сразу после успешного сохранения,
                # а не только при следующем старте: событие «сессия закрыта»
                # должно присутствовать в логах успешной записи.
                try:
                    self.close_recording_problem_log_session(
                        recording_session_id=self.recording_session_id,
                        reason="saved_successfully",
                    )
                except Exception as exc:
                    report_error(self, "finish_stop_recording.close_session_log", exc)
                try:
                    self.cleanup_temp_dir()
                except Exception as exc:
                    report_error(self, "cleanup_temp_dir", exc)
                logs_deleted_after_success = (
                    False if failure_reason else self.maybe_delete_successful_session_logs()
                )
                if logs_deleted_after_success:
                    debug_log = None
                    self.last_debug_log_path = None
                    self._pending_post_diagnostics_context = None
                    self.update_after_recording_buttons()
                if not logs_deleted_after_success:
                    try:
                        context = getattr(self, "_pending_post_diagnostics_context", None)
                        if context:
                            self.start_post_save_diagnostics(context)
                            self._pending_post_diagnostics_context = None
                    except Exception as exc:
                        report_error(self, "finish_stop_recording.start_post_save_diagnostics", exc)
                if failure_reason:
                    set_status(
                        f"Запись сохранена с предупреждением: {self.output_path}"
                    )
                else:
                    set_status(f"Готово. Файл сохранён: {self.output_path}")

                if show_result():
                    warning = failure_reason or ""
                    if warning:
                        warning += "\n\nВидео может содержать только доступную часть записи."
                    timing = self.last_video_timing_summary or {}
                    wall = timing.get("wall_clock_check") or {}
                    seconds = wall.get("video_duration_seconds") or wall.get("format_duration_seconds") or self.recorded_seconds
                    self.show_recording_result(self.last_output_path, seconds, warning)
                    if show_result() and self.open_folder_after_stop_var.get():
                        try:
                            self.reveal_in_file_manager(self.last_output_path)
                        except Exception as exc:
                            report_error(self, "open_folder_after_stop", exc)
            else:
                log_path = self.current_log_path or ""
                log_folder = self.current_session_log_dir or ""
                self.last_debug_log_path = Path(log_folder) if log_folder else (Path(log_path) if log_path else None)
                set_status("Не удалось сохранить видео.")
                if show_result():
                    message = str(error_text or "Не удалось собрать итоговый файл.")
                    self.show_recording_result(None, 0, message)
        finally:
            try:
                if not save_success and current():
                    try:
                        self.close_recording_problem_log_session(
                            recording_session_id=session_id,
                            reason="recording_failed_ui_completed",
                        )
                    except Exception as exc:
                        report_error(self, "finish_stop_recording.close_failed_session_log", exc)
            finally:
                self._finish_stop_active = False
            if idle():
                if getattr(self, "_exit_after_finalize", False):
                    self._schedule_finalize_exit(session_id)
                else:
                    self.start_audio_meters()

    def _schedule_finalize_exit(self, session_id):
        """Transfer exit intent to one GUI-owned idle callback, at most two attempts."""
        def idle():
            return (self.running and not getattr(self, "_exiting", False)
                    and self.recording_session_id == session_id
                    and not self.is_recording and not self.is_finalizing
                    and not getattr(self, "is_starting", False)
                    and not self.is_pause_transitioning)

        for _attempt in range(2):
            if not idle():
                return
            token = self._finalize_exit_token = object()
            registration = {"ready": False, "fired": False}

            def deliver(current=token, state=registration):
                if current is not vars(self).get("_finalize_exit_token"):
                    return
                if not state["ready"]:
                    state["fired"] = True
                    return
                self._finalize_exit_token = None
                if idle():
                    self.exit_app()

            try:
                self.root.after_idle(deliver)
            except Exception as exc:
                if token is vars(self).get("_finalize_exit_token"):
                    self._finalize_exit_token = None
                report_error(self, "finish_stop_recording.exit_after_finalize", exc)
                continue
            if token is vars(self).get("_finalize_exit_token") and idle():
                self._exit_after_finalize = False
                registration["ready"] = True
                if registration["fired"]:
                    deliver()
            elif token is vars(self).get("_finalize_exit_token"):
                self._finalize_exit_token = None
            return

    def stop_current_segment(self):
        with self.process_lock:
            process = self.process

        tracks = vars(self).get("live_audio_tracks")

        def signal_audio():
            for track in (tracks or {}).values():
                try:
                    track.request_stop()
                except Exception as exc:
                    report_error(self, "stop_current_segment.audio_signal", exc)

        if process is None or self.current_segment_engine == "dxcam":
            signal_audio()
        if process is None:
            if tracks is not None:
                self.stop_python_loopback_for_current_segment()
            # После успешного сохранения или при штатном закрытии программы активного
            # FFmpeg-процесса уже нет. Это не проблема записи, поэтому не пишем WARN,
            # чтобы папка «Логи проблем» не пугала ложным предупреждением. WARN
            # оставляем только для странной ситуации: программа считает, что запись
            # идёт, но процесса сегмента нет.
            idle_stop = bool(getattr(self, "_exiting", False) or not getattr(self, "is_recording", False) or getattr(self, "is_finalizing", False))
            self.diagnostic_log("stop_current_segment_no_active_process", {
                "recording_session_id": self.recording_session_id,
                "current_segment_engine": self.current_segment_engine,
                "is_recording": getattr(self, "is_recording", None),
                "is_paused": getattr(self, "is_paused", None),
                "is_finalizing": getattr(self, "is_finalizing", None),
                "is_exiting": getattr(self, "_exiting", None),
                "classification": "normal_idle_or_shutdown" if idle_stop else "unexpected_missing_process",
            }, level="INFO" if idle_stop else "WARN")
            if not idle_stop:
                self.problem_log_event("stop_current_segment_missing_process_unexpected", {
                    "recording_session_id": self.recording_session_id,
                    "current_segment_engine": self.current_segment_engine,
                    "is_recording": getattr(self, "is_recording", None),
                    "is_paused": getattr(self, "is_paused", None),
                    "is_finalizing": getattr(self, "is_finalizing", None),
                }, level="WARN")
            return

        segment_stop_started = time.perf_counter()
        self.diagnostic_log("stop_current_segment_start", {
            "recording_session_id": self.recording_session_id,
            "current_segment_engine": self.current_segment_engine,
            "pid": getattr(process, "pid", None),
            "segments": [str(p) for p in self.segments],
        })

        if self.current_segment_engine == "dxcam":
            stop_started = time.perf_counter()
            try:
                if self.dxcam_stop_event:
                    self.dxcam_stop_event.set()
            except Exception:
                pass

            # Даём потоку записи самому выйти и закрыть pipe. Если он завис на
            # записи кадра/обработке служебных окон, принудительно закрываем
            # stdin из GUI-потока: FFmpeg получает EOF, дописывает trailer и файл
            # остаётся открываемым вместо принудительного kill.
            thread_finished = True
            try:
                if self.dxcam_thread and self.dxcam_thread.is_alive():
                    self.dxcam_thread.join(timeout=2.0)
                thread_finished = not (self.dxcam_thread and self.dxcam_thread.is_alive())
            except Exception:
                thread_finished = False

            if not thread_finished:
                try:
                    if self.log_handle:
                        self.log_handle.write("\nDXCAM stop: capture thread did not finish in 2s; closing FFmpeg stdin from main thread.\n")
                        self.log_handle.flush()
                except Exception:
                    pass
                try:
                    if process.stdin:
                        process.stdin.close()
                except Exception:
                    pass
                try:
                    if self.dxcam_thread and self.dxcam_thread.is_alive():
                        self.dxcam_thread.join(timeout=2.0)
                except Exception:
                    pass

            try:
                process.wait(timeout=10)
                self.unregister_child_process(process)
            except subprocess.TimeoutExpired:
                try:
                    if self.log_handle:
                        self.log_handle.write("\nDXCAM stop: FFmpeg did not finish after stdin EOF; terminating process tree. File metadata may be incomplete.\n")
                        self.log_handle.flush()
                except Exception:
                    pass
                self.terminate_process_tree(process, timeout=2.0, name="dxcam_recording_ffmpeg")
            try:
                if self.log_handle:
                    self.log_handle.write(f"\n--- DXCAM STATS ---\n{json.dumps(self.dxcam_stats, ensure_ascii=False, indent=2)}\n")
                    self.log_handle.write(f"dxcam_thread_finished={not (self.dxcam_thread and self.dxcam_thread.is_alive())}\n")
                    self.log_handle.write(f"dxcam_stop_elapsed={time.perf_counter() - stop_started:.2f}s\n")
            except Exception:
                pass
            self.dxcam_stop_event = None
            self.dxcam_thread = None
            self.dxcam_camera = None
        else:
            # FFmpeg processes q between capture ticks. Keep the two audio
            # clocks running only for that bounded tail, never for a slow trailer.
            deadline = time.monotonic() + 30.0
            try:
                if process.stdin:
                    process.stdin.write(b"q\n")
                    process.stdin.flush()
                    process.stdin.close()
                    if tracks:
                        try:
                            process.wait(timeout=0.2)
                        except subprocess.TimeoutExpired:
                            pass  # The same owned process is awaited below.
            except (OSError, ValueError) as exc:
                report_error(self, "stop_current_segment.signal", exc)
            finally:
                signal_audio()

            try:
                # Длинная запись на медленном диске или занятом антивирусом
                # может писать trailer дольше нескольких секунд. Убивать FFmpeg
                # в этот момент — значит терять уже записанные данные. Даём
                # 30 секунд; если процесс всё же не успеет, повреждённый сегмент
                # попробует спасти try_repair_invalid_segment на финализации.
                return_code = process.wait(timeout=max(0.0, deadline - time.monotonic()))
                self.unregister_child_process(process)
                if return_code not in (0, None):
                    self.log_message(f"FFmpeg segment stopped with return code {return_code}; segment will be validated before final merge.")
            except subprocess.TimeoutExpired:
                self.log_message("FFmpeg segment did not finish after stdin EOF; terminating process tree. Segment will be validated before final merge.")
                try:
                    self.terminate_process_tree(process, timeout=2.0, name="ffmpeg_recording_segment")
                except Exception as exc:
                    report_error(self, "stop_current_segment.terminate", exc)
            except OSError as exc:
                report_error(self, "stop_current_segment.wait", exc)

        # Если terminate исчерпал лимит ожидания, файл всё ещё может меняться.
        # Сохраняем владельца для повторного Stop/выхода и запрещаем сборку.
        try:
            stopped = process.poll() is not None
        except Exception as exc:
            stopped = False
            report_error(self, "stop_current_segment.poll", exc)
        if not stopped:
            self._failed_start_process = process
            self.register_child_process(process)
            if self.is_finalizing:
                try:
                    self.stop_python_loopback_for_current_segment()
                finally:
                    if self.log_handle:
                        self.log_handle.close()
                        self.log_handle = None
            raise RuntimeError(
                "FFmpeg ещё пишет сегмент. Сборка остановлена, исходники сохранены. "
                "До завершения процесса новая запись недоступна."
            )
        with self.process_lock:
            if self.process is process:
                self.process = None
        if vars(self).get("_failed_start_process") is process:
            self._failed_start_process = None

        # stdout progress и stderr имеют собственных читателей. После выхода
        # процесса даём stderr-reader ограниченное время дочитать хвост и
        # закрыть принадлежащий ему файловый handle; бесконечного join нет.
        self.wait_for_ffmpeg_stderr_reader(process, timeout=1.0)

        # Стоп мог прийти раньше watchdog. Дочитанный stderr всё равно должен
        # пометить этот же сегмент; чужой session/generation/PID не принимается.
        capture_signal = self._consume_current_capture_signal(process)
        if capture_signal and capture_signal.get("kind") == "dxgi_access_lost":
            self.remember_capture_recovery_segment(capture_signal)
        segment_key = str(self.segments[-1]) if self.segments else None
        recovery = (getattr(self, "capture_recovery_segments", {}) or {}).get(segment_key)
        if recovery is not None:
            recovery.update({
                "status": "pending_finite_padding",
                "capture_start_perf": self.segment_capture_started_perf,
                "stop_requested_perf": segment_stop_started,
            })

        try:
            self.stop_python_loopback_for_current_segment()
        except Exception as exc:
            self.log_exception("stop_python_loopback_for_current_segment", exc)
            raise

        if self.log_handle:
            try:
                self.log_handle.flush()
                self.log_handle.close()
            except Exception:
                pass
            self.log_handle = None
        self.diagnostic_log("stop_current_segment_finish", {
            "recording_session_id": self.recording_session_id,
            "current_segment_engine": self.current_segment_engine,
            "elapsed_sec": round(time.perf_counter() - segment_stop_started, 3),
            "segments": [str(p) for p in self.segments],
        })

    def copy_debug_log_to_output(self):
        """Возвращает папку логов проблем текущей записи.

        Внутри папки лежит краткое резюме для нейросети, события, FFmpeg-вывод,
        подробный лог записи, ошибки и снимок настроек.
        """
        try:
            if self.current_session_log_dir and Path(self.current_session_log_dir).exists():
                return Path(self.current_session_log_dir)
            if self.current_log_path and Path(self.current_log_path).exists():
                return Path(self.current_log_path)
        except Exception:
            pass
        return None

    def begin_recording_artifacts(self):
        self._recording_artifacts = {}
        self._published_recording = None
        self._temp_identity = _recording_identity(self.temp_dir, folder=True)

    def remember_recording_artifact(self, path):
        files = vars(self).get("_recording_artifacts")
        path = Path(path)
        if files is not None and path.parent == self.temp_dir:
            try:
                files[path] = _recording_identity(path)
            except OSError as exc:
                report_error(self, "recording_artifact_identity", exc)

    def cleanup_temp_dir(self):
        if (self.is_recording or self.recording_failure_reason or self.process is not None
                or vars(self).get("_failed_start_process") is not None):
            return
        folder = self.temp_dir
        identity = vars(self).get("_temp_identity")
        published = vars(self).get("_published_recording")
        allowed = {TEMP_RECORDINGS_DIR, DATA_DIR / "recording_temp_local"}
        output = vars(self).get("recording_output_folder_snapshot")
        if output:
            allowed.add(Path(output) / ".recording_temp")
        if (not identity or not folder.is_absolute() or ".." in folder.parts
                or folder.parent not in allowed or folder.name != self.recording_session_id
                or not re.fullmatch(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-\d{3}", folder.name)):
            return
        files = tuple(self._recording_artifacts.items())
        if not published and (files or self.segments or not self.cancel_start_requested):
            return

        def cleanup():
            try:
                _remove_recording_artifacts(folder, identity, files, published)
            except OSError as exc:
                report_error(self, "cleanup_temp_dir", exc)

        self._temp_cleanup_thread = threading.Thread(target=cleanup, name="recording_cleanup", daemon=True)
        self._temp_cleanup_thread.start()

    def validate_media_file(self, path, label="видео"):
        """Проверяет контейнер, все пакеты и декодирование первого кадра.

        Раньше сегмент считался валидным, если его размер больше нуля. Но MP4/MOV
        или аварийно закрытый контейнер может быть непустым и при этом не
        открываться. Здесь используем ffprobe, а если его нет — ffmpeg -f null.
        """
        path = Path(path)
        self.diagnostic_log("validate_media_file_start", {"label": label, "path": path})
        if not path.exists() or path.stat().st_size <= 0:
            raise RuntimeError(f"{label}: файл пустой или не найден: {path}")

        ffprobe = self.get_ffprobe_path()
        probe_details = None
        if ffprobe:
            cmd = [
                ffprobe,
                "-v",
                "error",
                "-count_packets",
                "-show_entries",
                "format=duration:stream=index,codec_type,width,height,duration,nb_frames,nb_read_packets",
                "-of",
                "json",
                str(path),
            ]
            result = self.run_managed_process(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=300,
                creationflags=self.creation_flags(),
            )
            if result.returncode != 0 or (getattr(result, "stderr", None) or "").strip():
                raise RuntimeError(
                    f"{label}: FFprobe не смог прочитать файл {path}. "
                    f"{(result.stderr or '').strip()}"
                )
            try:
                probe_details = json.loads(result.stdout or "{}")
            except Exception as exc:
                raise RuntimeError(
                    f"{label}: FFprobe вернул повреждённое описание файла {path}: {exc}"
                ) from exc
            streams = probe_details.get("streams") or []
            video_streams = [item for item in streams if item.get("codec_type") == "video"]
            if not video_streams:
                raise RuntimeError(f"{label}: в файле нет видеодорожки: {path}")
            video_stream = video_streams[0]
            try:
                width = int(video_stream.get("width") or 0)
                height = int(video_stream.get("height") or 0)
            except Exception:
                width = height = 0
            if width < 1 or height < 1:
                raise RuntimeError(
                    f"{label}: видеодорожка имеет неверный размер {width}x{height}: {path}"
                )
            duration_value = (probe_details.get("format") or {}).get("duration")
            if duration_value in (None, "", "N/A"):
                duration_value = video_stream.get("duration")
            try:
                duration_seconds = float(duration_value)
            except Exception:
                duration_seconds = 0.0
            if not math.isfinite(duration_seconds) or duration_seconds <= 0.0:
                raise RuntimeError(f"{label}: длительность видео не определена или равна нулю: {path}")

        # FFprobe reads all packets and rejects stderr errors, but not every decoded frame.
        # Without ffprobe, scan the complete input with FFmpeg (bounded timeout).
        if not ffprobe:
            scan = [self.ffmpeg_path, "-v", "error", "-xerror", "-i", str(path),
                    "-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-f", "null", "-"]
            checked = self.run_managed_process(scan, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", timeout=300,
                    creationflags=self.creation_flags())
            if checked.returncode != 0 or (checked.stderr or "").strip():
                raise RuntimeError(f"{label}: повреждённый медиапоток: {path}. {(checked.stderr or '')[-2000:]}")

        # FFprobe проверяет контейнер и потоки, а эта короткая команда реально
        # декодирует первый видеокадр. Аудиофайл без видео здесь не пройдёт.
        cmd = [
            self.ffmpeg_path,
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-frames:v",
            "1",
            "-f",
            "null",
            "-",
        ]
        result = self.run_managed_process(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore", timeout=30, creationflags=self.creation_flags())
        if result.returncode != 0 or (result.stderr or "").strip():
            details = (result.stderr or "").strip()
            raise RuntimeError(f"{label}: FFmpeg не смог декодировать видеокадр {path}. {details}")
        self.remember_recording_artifact(path)
        counts = vars(self).get("_validated_video_packets")
        if ffprobe and counts is not None:
            count = str(video_stream.get("nb_read_packets") or "")
            if count.isdecimal() and int(count) > 0:
                counts[path] = int(count)
        self.diagnostic_log("validate_media_file_ok", {
            "label": label,
            "path": path,
            "validator": "ffprobe_packets_and_ffmpeg_frame" if ffprobe else "ffmpeg_packet_scan_and_frame",
            "probe": probe_details,
        })
        return True
