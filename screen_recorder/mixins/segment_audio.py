import math
from ..shared import *
from .recording_session import _SegmentLog
from ..components.live_audio import FFmpegAudioTrack, LiveAudioTrack


class SegmentAudioMixin:
    @staticmethod
    def is_python_loopback_duration_incomplete(video_duration, loopback_duration, tolerance_seconds=1.0):
        try:
            video_seconds = max(0.0, float(video_duration))
            loopback_seconds = max(0.0, float(loopback_duration))
            tolerance = max(0.1, float(tolerance_seconds))
        except (TypeError, ValueError):
            return False
        return video_seconds > 0.0 and loopback_seconds + tolerance < video_seconds

    @staticmethod
    def is_segment_video_capture_truncated(video_duration, audio_duration, tolerance_seconds=10.0):
        try:
            video_seconds = max(0.0, float(video_duration))
            audio_seconds = max(0.0, float(audio_duration))
            tolerance = max(0.0, float(tolerance_seconds))
        except Exception:
            return False
        return video_seconds > 0.0 and audio_seconds > video_seconds + tolerance

    @staticmethod
    def calculate_python_loopback_mix_timeout(video_duration, loopback_duration):
        durations = []
        for value in (video_duration, loopback_duration):
            try:
                durations.append(max(0.0, float(value)))
            except Exception:
                pass
        longest = max(durations or [0.0])
        return int(min(1800.0, max(180.0, 120.0 + longest / 20.0)))

    @staticmethod
    def refine_loopback_video_anchor(first_anchor, samples, segment_key, session_id,
                                     process_pid, effective_fps):
        """Correct a delayed first progress report only with stable early CFR evidence."""
        fallback = (first_anchor, "ffmpeg_first_real_frame_estimate")
        if not segment_key or session_id is None or process_pid is None:
            return fallback
        try:
            first = float(first_anchor)
            fps = float(effective_fps)
            if not math.isfinite(first) or not math.isfinite(fps) or fps <= 0:
                return fallback
        except (TypeError, ValueError, OverflowError):
            return fallback

        startup = []
        first_sample_seen = False
        for row in samples or ():
            if (not isinstance(row, dict) or row.get("segment_path") != segment_key
                    or row.get("recording_session_id") != session_id
                    or row.get("ffmpeg_pid") != process_pid
                    or row.get("capture_backend") != "ddagrab"
                    or row.get("progress") != "continue"):
                continue
            try:
                now, elapsed, out, frame, speed = (float(row[k]) for k in (
                    "perf_counter", "elapsed_from_ffmpeg_launch_seconds",
                    "out_time_seconds", "frame", "speed"))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if (not all(math.isfinite(x) for x in (now, elapsed, out, frame, speed))
                    or not 0 <= elapsed <= 6 or frame <= 0 or out <= 0
                    or abs(frame / fps - out) > max(0.075, 3 / fps)):
                continue
            launch = now - elapsed
            anchor = max(launch, now - out)
            if not first_sample_seen:
                if abs(anchor - first) > 0.02:
                    return fallback
                first_sample_seen = True
                continue
            if out >= 1.0 and 0.95 <= speed <= 1.05:
                if startup and (now <= startup[-1][0] or out <= startup[-1][1]):
                    return fallback
                startup.append((now, out, anchor, launch))

        if len(startup) < 3 or startup[-1][0] - startup[0][0] < 1:
            return fallback
        anchors = [row[2] for row in startup]
        if max(anchors) - min(anchors) > 0.12:
            return fallback
        candidate = statistics.median(anchors)
        if candidate < max(row[3] for row in startup) - 0.002 or first - candidate < 0.15:
            return fallback
        return candidate, "ffmpeg_stable_startup_progress_estimate"

    @staticmethod
    def build_python_loopback_sync_plan(loopback_start_perf, video_start_perf, ignore_below_seconds=0.02):
        """Строит однозначный план выравнивания WAV относительно первого видеокадра."""
        try:
            loopback_start = float(loopback_start_perf)
            video_start = float(video_start_perf)
            threshold = max(0.0, float(ignore_below_seconds))
        except (TypeError, ValueError):
            return {
                "status": "unknown_missing_monotonic_anchor",
                "anchor_source": "ffmpeg_first_real_frame_estimate",
                "loopback_start_minus_video_start_seconds": None,
                "trim_loopback_start_seconds": 0.0,
                "delay_loopback_start_seconds": 0.0,
                "correction_action": "none_unknown_anchor",
            }

        offset = loopback_start - video_start
        trim_seconds = max(0.0, -offset)
        delay_seconds = max(0.0, offset)
        if abs(offset) <= threshold:
            trim_seconds = 0.0
            delay_seconds = 0.0
            action = "none_already_aligned"
            status = "aligned_within_threshold"
        elif trim_seconds > 0.0:
            action = "trim_early_loopback_audio"
            status = "correction_required"
        else:
            action = "delay_late_loopback_audio"
            status = "correction_required"
        return {
            "status": status,
            "anchor_source": "ffmpeg_first_real_frame_estimate",
            "loopback_start_minus_video_start_seconds": round(offset, 6),
            "trim_loopback_start_seconds": round(trim_seconds, 6),
            "delay_loopback_start_seconds": round(delay_seconds, 6),
            "correction_action": action,
            "ignore_below_seconds": round(threshold, 6),
        }

    @staticmethod
    def build_python_loopback_audio_filter(sync_plan):
        """Возвращает FFmpeg audio-filter с применением рассчитанного A/V-якоря."""
        sync_plan = sync_plan or {}
        try:
            trim_seconds = max(0.0, float(sync_plan.get("trim_loopback_start_seconds") or 0.0))
        except (TypeError, ValueError):
            trim_seconds = 0.0
        try:
            delay_seconds = max(0.0, float(sync_plan.get("delay_loopback_start_seconds") or 0.0))
        except (TypeError, ValueError):
            delay_seconds = 0.0
        parts = []
        if trim_seconds > 0.0:
            parts.append(f"atrim=start={trim_seconds:.6f}")
        parts.extend([
            "asetpts=PTS-STARTPTS",
            "aresample=48000:async=1:first_pts=0",
            "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo",
        ])
        if delay_seconds > 0.0:
            delay_ms = max(1, int(round(delay_seconds * 1000.0)))
            parts.append(f"adelay={delay_ms}|{delay_ms}")
        return ",".join(parts)

    def summarize_python_loopback_audio_sync(self):
        metadata = getattr(self, "python_loopback_sync_metadata", {}) or {}
        segments = [dict(value) for _key, value in sorted(metadata.items()) if isinstance(value, dict)]
        if not segments:
            return {
                "schema": "screen_recorder_coreaudio_sync_v1",
                "status": "not_used",
                "segment_count": 0,
                "recovery_path_exercised": False,
                "segments": [],
            }
        incomplete = [item for item in segments if item.get("status") in {"incomplete", "error"}]
        unverified = [item for item in segments if item.get("status") == "mixed_probe_failed"]
        corrected = [
            item for item in segments
            if (item.get("sync_plan") or {}).get("correction_action") in {
                "trim_early_loopback_audio", "delay_late_loopback_audio"
            }
        ]
        invalidations = sum(int(item.get("endpoint_invalidations") or 0) for item in segments)
        reconnect_attempts = sum(int(item.get("reconnect_attempts") or 0) for item in segments)
        reconnect_successes = sum(int(item.get("reconnect_successes") or 0) for item in segments)
        if incomplete:
            status = "incomplete"
        elif unverified:
            status = "alignment_applied_but_final_probe_failed"
        elif corrected:
            status = "aligned_with_applied_correction" if all(item.get("alignment_applied") for item in corrected) else "correction_pending"
        else:
            status = "aligned_or_anchor_unavailable"
        return {
            "schema": "screen_recorder_coreaudio_sync_v1",
            "status": status,
            "segment_count": len(segments),
            "corrected_segment_count": len(corrected),
            "incomplete_segment_count": len(incomplete),
            "endpoint_invalidation_observed": invalidations > 0,
            "endpoint_invalidation_count": invalidations,
            "recovery_path_exercised": reconnect_attempts > 0,
            "reconnect_attempts": reconnect_attempts,
            "reconnect_successes": reconnect_successes,
            "recovery_result": (
                "not_exercised_no_invalidation"
                if invalidations == 0 else
                "recovered"
                if reconnect_successes > 0 and not incomplete else
                "incomplete_or_failed"
            ),
            "segments": segments,
            "note_for_ai": (
                "Положительный loopback_start_minus_video_start означает поздний звук и требует delay; "
                "отрицательный означает ранний звук и требует trim. Статус not_exercised не проверяет recovery-путь."
            ),
        }

    def write_python_loopback_audio_sync_report(self):
        report = self.summarize_python_loopback_audio_sync()
        path = getattr(self, "session_audio_sync_path", None)
        if path:
            try:
                atomic_write_text(path, json.dumps(report, ensure_ascii=False, indent=2))
            except Exception as exc:
                try:
                    self.log_exception("write_python_loopback_audio_sync_report", exc)
                except Exception:
                    pass
        return report

    def _audio_requested(self, mic_only=False):
        if not mic_only and getattr(self, "python_loopback_audio_segments", None):
            return True
        settings = getattr(self, "recording_settings_snapshot", None) or {}
        keys = ("mic_device",) if mic_only else ("mic_device", "system_device")
        return any(settings.get(k) and settings[k] != NO_AUDIO for k in keys)

    def _check_requested_audio(self, segment, timing, *, mic_only=False, present=None):
        """Проверяем до amix/apad. Добавленная тишина не доказывает наличие записи."""
        if not self._audio_requested(mic_only):
            return
        if present is None:
            present = (timing.get("audio_stream_index") is not None
                       if timing else self.media_has_audio_stream(segment))
        source = "Микрофон" if mic_only else "Звук"
        timing = timing or {}
        video_end, audio_end = timing.get("video_end"), timing.get("audio_end")
        delay = (timing.get("audio_start") or 0) - (timing.get("video_start") or 0)
        if not present:
            message = f"{source} включён, но аудиодорожка отсутствует."
        elif video_end is None or audio_end is None:
            message = f"{source} записан, но полноту дорожки проверить не удалось."
        elif video_end - audio_end > 0.25:
            message = f"{source} обрывается за {video_end - audio_end:.2f} с до конца видео."
        elif delay > 0.10:
            message = f"{source} начинается на {delay:.2f} с позже видео."
        else:
            return
        existing = getattr(self, "recording_failure_reason", None) or ""
        if message not in existing:
            self.recording_failure_reason = f"{existing}\n{message}".strip()
        self.problem_log_event("recording_audio_incomplete", {
            "segment": str(segment), "message": message,
            "mic_only": mic_only, "video_end": video_end, "audio_end": audio_end,
        }, level="WARN")

    def mark_system_audio_incomplete(self, details, segment=None, *, source="system"):
        details = str(details or "неизвестная ошибка CoreAudio").strip()
        label = "Микрофон" if source == "mic" else "Системный звук"
        reason = f"{label} записан не полностью: {details}"
        existing = str(getattr(self, "recording_failure_reason", "") or "").strip()
        if reason not in existing:
            self.recording_failure_reason = f"{existing}\n{reason}".strip() if existing else reason
        if segment is not None:
            try:
                key = str(Path(segment))
                metadata = self.python_loopback_sync_metadata.setdefault(key, {"segment_path": key})
                metadata["status"] = "incomplete"
                metadata["error"] = details
                self.write_python_loopback_audio_sync_report()
            except Exception:
                pass
        try:
            self.problem_log_event("python_loopback_incomplete", {
                "segment_path": segment,
                "details": details,
                "recording_failure_reason": self.recording_failure_reason,
                "note_for_ai": (
                    "Видео и доступная часть звука сохраняются, но пользователь обязательно получает "
                    "предупреждение: обязательный системный звук неполный."
                ),
            }, level="ERROR")
        except Exception:
            pass
        self.log_message(reason)

    def should_capture_system_audio_with_python_loopback(self, system_choice=None):
        """True, если системный звук надо писать не через FFmpeg, а напрямую CoreAudio.

        На компьютере пользователя FFmpeg видит dshow, но не видит WASAPI. dshow
        показывает в основном входы записи, а не звук приложений. Поэтому для
        пункта «Звук компьютера по умолчанию» используем нативный Windows
        CoreAudio loopback в Python и затем подмешиваем WAV к видео.
        """
        if os.name != "nt":
            return False
        system = self.normalize_saved_audio_choice(system_choice or self.system_device_var.get(), "system")
        if not system or system == NO_AUDIO:
            return False
        if self.supports_wasapi_loopback():
            return False
        if system in (SYSTEM_AUDIO_DEFAULT, SYSTEM_AUDIO_COMMUNICATION, SYSTEM_AUDIO_WASAPI):
            return True
        if self.is_wasapi_render_choice(system):
            return True
        # Если в старых настройках остался вход вместо системного звука, всё равно
        # пишем default output через CoreAudio, чтобы не получить тишину.
        if not self.is_valid_dshow_system_audio_source(system):
            return True
        return False

    def start_segment_audio(self, segment_path):
        """Tk thread. An empty set still permits the first unmute mid-segment."""
        self.live_audio_tracks = {}
        self.current_python_loopback_segment = Path(segment_path)
        self.python_loopback_sync_metadata[str(segment_path)] = {
            "segment_path": str(segment_path), "live_audio": True, "status": "silent",
        }
        for spec in self.collect_audio_sources(for_live_capture=True):
            self._open_live_track(spec)

    def set_recording_audio(self, source, enabled):
        """Tk thread. No worker opens a device based on a later Tk value."""
        if self.is_paused:
            return  # the next segment snapshots the new selection
        tracks = getattr(self, "live_audio_tracks", None)
        if tracks is None:
            raise RuntimeError("Аудиозапись этого сегмента уже завершена.")
        track = tracks.get(source)
        if track is not None:
            if enabled and track.error is not None:
                raise RuntimeError(f"Источник недоступен. Повторите после паузы. {track.error}")
            track.set_enabled(enabled)
        elif enabled:
            for spec in self.collect_audio_sources(for_live_capture=True):
                if spec[0].startswith(source):
                    self._open_live_track(spec, late=True)
                    return
            raise RuntimeError("Не найден выбранный источник звука.")

    def _open_live_track(self, spec, *, late=False):
        kind, device, percent = spec
        source = "mic" if kind.startswith("mic") else "system"
        segment = self.current_python_loopback_segment
        path = segment.with_suffix(".microphone.wav" if source == "mic" else ".system_loopback.wav")
        volume = max(0, int(percent)) / 100
        if kind == "system_python_loopback":
            role = "communications" if device == SYSTEM_AUDIO_COMMUNICATION else "console"
            track = LiveAudioTrack(path, source, role=role, volume=volume, log_callback=self.log_message)
        else:
            ffmpeg = self.ffmpeg_path
            def command():
                # Driver enumeration may block. The input name and volume are
                # frozen here, all device resolution stays in the worker.
                args = self.build_audio_input_args(kind, device, for_meter=True)
                return [ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostats",
                        "-probesize", "32", *args, "-map", "0:a:0", "-af",
                        self._audio_source_filter(kind, volume), "-ar", "48000", "-ac", "2",
                        "-c:a", "pcm_s16le", "-f", "s16le", "-flush_packets", "1", "pipe:1"]
            track = FFmpegAudioTrack(path, source, self, command)
            track.opened_during_recording = late
        track.start(startup_wait=0.0, start_perf=time.perf_counter())
        self.live_audio_tracks[source] = track
        self.current_python_loopback_recorder = self.live_audio_tracks.get("system", track)
        self.current_python_loopback_path = self.current_python_loopback_recorder.output_path
        metadata = self.python_loopback_sync_metadata[str(segment)]
        metadata.update(status="recording", sources=list(self.live_audio_tracks))
        try:
            self.problem_log_event("recording_audio_started", {
                "segment_path": segment, "wav_path": path, "source": source, "kind": kind,
            })
        except Exception as exc:
            # The track is already sampling. A logger failure must never
            # roll the switch back to "off" while the gate is open.
            from ..gui_dispatch import report_error
            report_error(self, "recording_audio_started", exc)

    def stop_python_loopback_for_current_segment(self):
        tracks = getattr(self, "live_audio_tracks", None)
        self.live_audio_tracks = None
        recorder = self.current_python_loopback_recorder
        wav_path = self.current_python_loopback_path
        segment = self.current_python_loopback_segment
        self.current_python_loopback_recorder = None
        self.current_python_loopback_path = None
        self.current_python_loopback_segment = None
        if recorder is None:
            return None

        metadata = self.python_loopback_sync_metadata.setdefault(str(segment), {
            "segment_path": str(segment), "wav_path": str(wav_path),
        })
        if not tracks:
            return self._finish_audio_track(recorder, segment, wav_path, metadata)
        # Signal both before waiting for either worker. Keep the two independent
        # first-sample anchors, including when a source started much later.
        for track in tracks.values():
            track.request_stop()
        valid = []
        skipped = 0
        for source, track in tracks.items():
            item = {"source": source, "role": track.role,
                    "segment_path": str(segment), "wav_path": str(track.output_path)}
            path = self._finish_audio_track(track, segment, track.output_path, item)
            if path:
                valid.append(item)
            elif item.get("status") == "not_started":
                skipped += 1
        if not valid:
            self.python_loopback_audio_segments.pop(str(segment), None)
            metadata["status"] = "silent" if skipped == len(tracks) else "incomplete"
            return None
        primary = valid[0]
        incomplete = (metadata.get("status") == "incomplete" or len(valid) + skipped != len(tracks)
                      or any(item["status"] == "incomplete" for item in valid))
        metadata.update(primary)
        if incomplete:
            metadata["status"] = "incomplete"
        if len(valid) == 2:
            metadata["second_track"] = valid[1]
        wav_path = Path(primary["wav_path"])
        self.python_loopback_audio_segments[str(segment)] = wav_path
        self.write_python_loopback_audio_sync_report()
        return wav_path

    def _finish_audio_track(self, recorder, segment, wav_path, metadata):
        segment_key = str(segment) if segment is not None else None
        stop_error = None
        finished = False
        try:
            recorder.stop(timeout=10.0)
            try:
                finished = bool(getattr(recorder, "finished", None) and recorder.finished.wait(timeout=2.0))
            except Exception:
                finished = not (getattr(recorder, "thread", None) and recorder.thread.is_alive())
        except Exception as exc:
            stop_error = exc
            try:
                finished = bool(getattr(recorder, "finished", None) and recorder.finished.is_set())
            except Exception:
                finished = False
        if (finished and stop_error is None and not getattr(recorder, "error", None)
                and getattr(recorder, "stopped_before_first_sample", False) is True):
            metadata["status"] = "not_started"
            if wav_path and Path(wav_path).exists():
                self.remember_recording_artifact(wav_path)
            return None
        recorder_error = getattr(recorder, "error", None)
        if recorder_error is not None and stop_error is None:
            stop_error = recorder_error
        try:
            wav_validation = recorder.inspect_wav_file(wav_path) if wav_path else {
                "valid": False,
                "reason": "wav_path_missing",
            }
        except Exception as exc:
            wav_validation = {
                "valid": False,
                "reason": "wav_validation_failed",
                "error": repr(exc),
            }
        if not wav_validation.get("valid"):
            if stop_error is None:
                stop_error = RuntimeError(
                    "CoreAudio loopback создал некорректный WAV: "
                    f"{wav_validation.get('reason')}"
                )
            finished = False
        video_start_perf = getattr(self, "segment_capture_started_perf", None)
        progress_lock = getattr(self, "recording_progress_lock", None)
        samples = []
        if progress_lock is not None:
            with progress_lock:
                samples = list(getattr(self, "recording_progress_samples", ()) or ())
        video_start_perf, anchor_source = self.refine_loopback_video_anchor(
            video_start_perf, samples, segment_key,
            getattr(self, "recording_session_id", None),
            getattr(self, "recording_ffmpeg_pid", None),
            getattr(self, "recording_effective_fps", None),
        )
        sync_plan = self.build_python_loopback_sync_plan(
            getattr(recorder, "capture_start_perf", None),
            video_start_perf,
        )
        sync_plan["anchor_source"] = anchor_source
        if metadata is not None:
            audio_client_started_perf = getattr(recorder, "audio_client_started_perf", None)
            metadata.update({
                "status": "incomplete" if stop_error is not None else "captured_pending_mix",
                "loopback_capture_start_perf": getattr(recorder, "capture_start_perf", None),
                "audio_client_started_perf": audio_client_started_perf,
                "audio_client_ready_after_loopback_start_seconds": (
                    round(float(audio_client_started_perf) - float(recorder.capture_start_perf), 6)
                    if audio_client_started_perf is not None and recorder.capture_start_perf is not None else None
                ),
                "video_capture_start_perf": video_start_perf,
                "sync_plan": sync_plan,
                "endpoint_invalidations": int(getattr(recorder, "endpoint_invalidations", 0) or 0),
                "reconnect_attempts": int(getattr(recorder, "reconnect_attempts", 0) or 0),
                "reconnect_successes": int(getattr(recorder, "reconnect_successes", 0) or 0),
                "recovery_path_exercised": bool(getattr(recorder, "reconnect_attempts", 0)),
                "stop_error": repr(stop_error) if stop_error else None,
            })
            metadata["wav_validation"] = wav_validation
        try:
            size = Path(wav_path).stat().st_size if wav_path else 0
        except OSError as exc:
            size = 0
            if stop_error is None:
                stop_error = exc
            finished = False
        if metadata is not None:
            metadata["wav_size_bytes"] = int(size)
        # Publish the validated WAV mapping before optional logging. A full
        # log disk must never suppress otherwise usable audio.
        if segment and wav_path and finished and size > 44:
            self.python_loopback_audio_segments[str(Path(segment))] = Path(wav_path)
        elif segment:
            self.python_loopback_audio_segments.pop(str(Path(segment)), None)
        try:
            if self.log_handle:
                self.log_handle.write(
                    f"python_coreaudio_loopback_stop={wav_path}, size={size}, "
                    f"finished={finished}, error={repr(stop_error) if stop_error else ''}, "
                    f"endpoint_invalidations={getattr(recorder, 'endpoint_invalidations', 0)}, "
                    f"reconnect_attempts={getattr(recorder, 'reconnect_attempts', 0)}, "
                    f"reconnect_successes={getattr(recorder, 'reconnect_successes', 0)}, "
                    f"sync_action={sync_plan.get('correction_action')}, "
                    f"loopback_start_minus_video={sync_plan.get('loopback_start_minus_video_start_seconds')}\n"
                )
                self.log_handle.flush()
            if segment and not (wav_path and finished and size > 44):
                self.log_message(
                    f"CoreAudio loopback WAV is not complete; system audio will not be mixed for segment {segment}."
                )
        except Exception as exc:
            self.log_exception("loopback_stop_log", exc)
        try:
            self.problem_log_event("python_loopback_capture_stopped", {
                "segment_path": segment_key,
                "wav_path": wav_path,
                "finished": finished,
                "error": repr(stop_error) if stop_error else None,
                "sync_plan": sync_plan,
                "endpoint_invalidations": int(getattr(recorder, "endpoint_invalidations", 0) or 0),
                "reconnect_attempts": int(getattr(recorder, "reconnect_attempts", 0) or 0),
                "reconnect_successes": int(getattr(recorder, "reconnect_successes", 0) or 0),
                "recovery_path_exercised": bool(getattr(recorder, "reconnect_attempts", 0)),
                "wav_validation": wav_validation,
            }, level="ERROR" if stop_error else "INFO")
            self.write_python_loopback_audio_sync_report()
        except Exception:
            pass
        # Use the same observed size as the mapping decision above.
        if stop_error is not None:
            self.mark_system_audio_incomplete(
                f"Захват звука остановился с ошибкой: {stop_error}",
                segment=segment, source=metadata.get("source", "system"),
            )
            return wav_path if finished and size > 44 else None
        if not finished or size <= 44:
            self.mark_system_audio_incomplete(
                f"WAV не был корректно завершён: {wav_path}, finished={finished}, size={size}",
                segment=segment, source=metadata.get("source", "system"),
            )
            return None
        return wav_path

    def media_has_audio_stream(self, path):
        ffprobe = self.get_ffprobe_path()
        if ffprobe:
            try:
                result = self.run_managed_process(
                    [ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=12,
                    creationflags=self.creation_flags(),
                )
            except Exception as exc:
                raise RuntimeError(f"Не удалось проверить аудиодорожку {path}: {exc}") from exc
            if result.returncode != 0:
                raise RuntimeError(
                    f"FFprobe не проверил аудиодорожку {path}: {(result.stderr or '').strip()}"
                )
            return bool((result.stdout or "").strip())

        # FFprobe может отсутствовать в урезанной поставке FFmpeg. Проверяем
        # реальное отображение первого аудиопотока вместо опасного return True.
        try:
            result = self.run_managed_process(
                [
                    self.ffmpeg_path,
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-map",
                    "0:a:0",
                    "-frames:a",
                    "1",
                    "-f",
                    "null",
                    "-",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=12,
                creationflags=self.creation_flags(),
            )
        except Exception as exc:
            raise RuntimeError(f"Не удалось проверить аудиодорожку {path}: {exc}") from exc
        if result.returncode == 0:
            return True
        stderr_text = (result.stderr or "").lower()
        if "matches no streams" in stderr_text or "does not contain any stream" in stderr_text:
            return False
        raise RuntimeError(
            f"FFmpeg не проверил аудиодорожку {path}: {(result.stderr or '').strip()}"
        )

    def _audio_mux_args(self, tracks, embedded=False):
        """Mix the captured tracks once, leaving the video stream untouched."""
        inputs = []
        filters = []
        labels = []
        if embedded:
            filters.append("[0:a:0]aresample=48000:async=1:first_pts=0,"
                           "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a0]")
            labels.append("[a0]")
        for index, (path, plan) in enumerate(tracks, 1):
            inputs.extend(["-i", str(path)])
            labels.append(f"[a{index}]")
            filters.append(f"[{index}:a:0]{self.build_python_loopback_audio_filter(plan)}{labels[-1]}")
        if len(labels) > 1:
            filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:"
                           "dropout_transition=0:normalize=0,alimiter=limit=0.95,apad[out]")
        else:
            filters.append(f"{labels[0]}apad[out]")
        return inputs + ["-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[out]"]

    def _add_silent_audio(self, segment):
        output = segment.with_name(segment.stem + "_silent" + segment.suffix)
        command = [self.ffmpeg_path, "-n", "-nostdin", "-hide_banner", "-loglevel", "error",
                   "-i", str(segment), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                   "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                   "-b:a", self.get_recording_audio_bitrate_safe(), "-shortest", str(output)]
        result = self.run_managed_process(command, capture_output=True, text=True, timeout=1800,
                                          creationflags=self.creation_flags())
        if result.returncode:
            raise RuntimeError(f"Не удалось сохранить участок без звука. {result.stderr}")
        self.validate_media_file(output, label="сегмент с выключенным звуком")
        return output

    def prepare_segments_with_python_loopback_audio(self, segments):
        prepared = []
        for segment in segments:
            wav_path = self.python_loopback_audio_segments.get(str(Path(segment)))
            if not wav_path:
                metadata = getattr(self, "python_loopback_sync_metadata", {}).get(str(segment), {})
                if metadata.get("live_audio") and self.python_loopback_audio_segments:
                    # If other segments carry audio, concat needs a track even
                    # when the user explicitly muted this entire segment.
                    prepared.append(self._add_silent_audio(Path(segment)))
                else:
                    prepared.append(segment)
                continue
            if not Path(wav_path).is_file() or Path(wav_path).stat().st_size <= 44:
                raise RuntimeError(
                    f"Обязательный системный звук отсутствует или пуст: {wav_path}. "
                    "Сохранение остановлено. Исходные сегменты сохранены."
                )
            self.remember_recording_artifact(wav_path)
            candidate = getattr(self, "pending_output_path", None)
            live = self.python_loopback_sync_metadata.get(str(segment), {}).get("live_audio")
            if (live and len(segments) == 1 and candidate is not None
                    and candidate.suffix.lower() in (".mp4", ".mov", ".mkv")):
                mixed_path = candidate
            else:
                mixed_path = Path(segment).with_name(Path(segment).stem + "_with_system_audio" + Path(segment).suffix)
            try:
                self.mix_python_loopback_audio_into_segment(Path(segment), Path(wav_path), mixed_path)
                self.validate_media_file(mixed_path, label="сегмент с системным звуком")
                prepared.append(mixed_path)
            except Exception as exc:
                # Не выдаём пользователю «успешно» с незаметно потерянной частью видео.
                # Если системный звук должен был подмешаться, но muxing сломался,
                # останавливаем финальную сборку и оставляем временную папку для диагностики.
                self.log_exception(f"mix_python_loopback_audio_failed {segment}", exc)
                raise RuntimeError(
                    f"Не удалось подмешать системный звук в сегмент {segment}. "
                    f"Итоговый файл не собран, чтобы не сохранить видео с потерянным/съехавшим звуком."
                ) from exc
        return prepared

    @staticmethod
    def _recorded_wav_duration(path):
        """The PCM header is finalized before mixing, even without FFprobe."""
        try:
            with wave.open(str(path), "rb") as stream:
                frames = stream.getnframes()
                if frames <= 0:
                    raise RuntimeError("Звуковая дорожка пуста. Исходники сохранены.")
                return frames / stream.getframerate()
        except (OSError, EOFError, wave.Error) as exc:
            raise RuntimeError("Не удалось прочитать записанный WAV. Исходники сохранены.") from exc

    def mix_python_loopback_audio_into_segment(self, segment_path, wav_path, output_path):
        audio_bitrate = self.get_recording_audio_bitrate_safe()
        segment_key = str(Path(segment_path))
        metadata = self.python_loopback_sync_metadata.setdefault(segment_key, {
            "segment_path": segment_key,
            "wav_path": str(wav_path),
        })
        sync_plan = dict(metadata.get("sync_plan") or self.build_python_loopback_sync_plan(None, None))
        if metadata.get("live_audio"):
            plans = [sync_plan]
            if metadata.get("second_track"):
                plans.append(metadata["second_track"]["sync_plan"])
            if any(plan.get("status") == "unknown_missing_monotonic_anchor" for plan in plans):
                raise RuntimeError("Нет надёжной привязки звука к первому кадру. Исходники сохранены.")
        known_gap = bool(metadata.get("capture_access_lost"))
        if known_gap:
            # Keep full WAV originals. Only audio covered by real video goes
            # into the clip. Never silently relax the normal truncation guard.
            warning = "Звук за пределами доступных кадров остался в исходных WAV."
            reason = self.recording_failure_reason or ""
            if warning not in reason:
                self.recording_failure_reason = f"{reason}\n{warning}".strip()
        loopback_filter = self.build_python_loopback_audio_filter(sync_plan)
        mix_timeout_seconds = self.calculate_python_loopback_mix_timeout(None, None)

        # Сохраняем длительности ДО смешивания. В прошлых логах звук был длиннее
        # ускоренного видеопотока, а -shortest скрывал это, обрезая конец аудио.
        # Теперь такая ситуация остаётся видимой в JSONL даже если итоговый файл
        # после apad/-shortest формально имеет одинаковые границы дорожек.
        try:
            source_video_timing = self.probe_av_stream_timing(segment_path) or {}
        except Exception as exc:
            source_video_timing = {"probe_error": repr(exc)}
        has_segment_audio = (source_video_timing["audio_stream_index"] is not None
                             if "audio_stream_index" in source_video_timing
                             else self.media_has_audio_stream(segment_path))
        if not metadata.get("live_audio"):
            self._check_requested_audio(segment_path, source_video_timing,
                                        mic_only=True, present=has_segment_audio)
        source_loopback_duration = self._recorded_wav_duration(wav_path)
        try:
            video_duration_before = source_video_timing.get("video_duration")
            duration_difference_before = (
                float(source_loopback_duration) - float(video_duration_before)
                if source_loopback_duration is not None and video_duration_before is not None
                else None
            )
            source_audio_duration = source_video_timing.get("audio_duration")
            mix_timeout_seconds = self.calculate_python_loopback_mix_timeout(
                video_duration_before,
                source_loopback_duration,
            )
            trim_seconds = max(0.0, float(sync_plan.get("trim_loopback_start_seconds") or 0.0))
            delay_seconds = max(0.0, float(sync_plan.get("delay_loopback_start_seconds") or 0.0))
            effective_loopback_timeline_duration = (
                max(0.0, float(source_loopback_duration) - trim_seconds) + delay_seconds
                if source_loopback_duration is not None else None
            )
            truncated_sources = []
            if self.is_segment_video_capture_truncated(video_duration_before, source_audio_duration):
                truncated_sources.append("segment_audio")
            if self.is_segment_video_capture_truncated(video_duration_before, effective_loopback_timeline_duration):
                truncated_sources.append("coreaudio_loopback")
            if truncated_sources and not known_gap:
                failure_details = {
                    "segment_path": str(segment_path),
                    "wav_path": str(wav_path),
                    "video_duration_seconds": video_duration_before,
                    "segment_audio_duration_seconds": source_audio_duration,
                    "loopback_duration_seconds": source_loopback_duration,
                    "effective_loopback_timeline_duration_seconds": effective_loopback_timeline_duration,
                    "truncated_sources": truncated_sources,
                    "tolerance_seconds": 10.0,
                }
                metadata.update({
                    "status": "incomplete",
                    "video_capture_truncated": True,
                    "video_capture_truncation_details": failure_details,
                })
                self.problem_log_event(
                    "video_capture_truncated_before_audio_mix",
                    failure_details,
                    level="ERROR",
                )
                self.append_problem_error(
                    "video_capture_truncated_before_audio_mix",
                    "Видеопоток сегмента завершился значительно раньше аудио; "
                    "смешивание остановлено, чтобы не скрывать потерянную часть записи.",
                )
                raise RuntimeError(
                    "Видеозахват сегмента оборвался раньше аудио: "
                    f"video={float(video_duration_before):.3f} с, "
                    f"audio={max(float(value) for value in (source_audio_duration, source_loopback_duration) if value is not None):.3f} с."
                )
            if source_loopback_duration is not None and trim_seconds >= float(source_loopback_duration):
                raise RuntimeError(
                    "Рассчитанная обрезка начала CoreAudio исчерпывает WAV: "
                    f"trim={trim_seconds:.3f} с, wav={float(source_loopback_duration):.3f} с."
                )
            if self.is_python_loopback_duration_incomplete(
                video_duration_before,
                effective_loopback_timeline_duration,
                0.25 if metadata.get("live_audio") else 1.0,
            ):
                shortfall = float(video_duration_before) - float(effective_loopback_timeline_duration)
                self.mark_system_audio_incomplete(
                    f"выровненная шкала WAV короче видео на {shortfall:.3f} с "
                    f"({effective_loopback_timeline_duration:.3f} с против {video_duration_before:.3f} с)",
                    segment=segment_path, source=metadata.get("source", "system"),
                )
            metadata.update({
                "source_video_timing": source_video_timing,
                "source_loopback_duration_seconds": source_loopback_duration,
                "source_audio_minus_video_seconds": duration_difference_before,
                "effective_loopback_timeline_duration_seconds": effective_loopback_timeline_duration,
                "ffmpeg_loopback_filter": loopback_filter,
                "mix_timeout_seconds": mix_timeout_seconds,
            })
            self.problem_log_event("python_loopback_mix_timing_before", {
                "segment_path": segment_path,
                "wav_path": wav_path,
                "video_timing": source_video_timing,
                "loopback_wav_duration_seconds": source_loopback_duration,
                "audio_minus_video_seconds_before_mix": duration_difference_before,
                "effective_loopback_timeline_duration_seconds": effective_loopback_timeline_duration,
                "sync_plan": sync_plan,
                "ffmpeg_loopback_filter": loopback_filter,
                "mix_timeout_seconds": mix_timeout_seconds,
                "has_segment_audio": has_segment_audio,
                "mix_policy": (
                    "loopback is trimmed/delayed against the first-real-video-frame monotonic anchor, "
                    "then resampled, padded when short, and bounded by video with -shortest"
                ),
            })
        except RuntimeError:
            raise
        except Exception as exc:
            metadata["timing_probe_error"] = repr(exc)
            self.problem_log_event("python_loopback_mix_timing_before_probe_failed", {
                "segment_path": segment_path,
                "wav_path": wav_path,
                "error": repr(exc),
                "sync_plan": sync_plan,
            }, level="WARN")

        tracks = [(wav_path, sync_plan)]
        second = metadata.get("second_track")
        if second:
            path = Path(second["wav_path"])
            self.remember_recording_artifact(path)
            plan = second["sync_plan"]
            duration = self._recorded_wav_duration(path)
            effective = duration - plan["trim_loopback_start_seconds"] + plan["delay_loopback_start_seconds"]
            video_seconds = source_video_timing.get("video_duration")
            if (duration <= plan["trim_loopback_start_seconds"]
                    or (not known_gap and self.is_segment_video_capture_truncated(video_seconds, effective))):
                raise RuntimeError("Вторая звуковая дорожка не соответствует видео. Исходники сохранены.")
            if self.is_python_loopback_duration_incomplete(video_seconds, effective, 0.25):
                self.mark_system_audio_incomplete("Вторая дорожка прервалась до конца видео.",
                                                  segment=segment_path, source=second["source"])
            tracks.append((path, plan))
        direct = output_path == getattr(self, "pending_output_path", None)
        command = [self.ffmpeg_path, "-nostdin", "-n" if direct else "-y",
                   "-hide_banner", "-loglevel", "warning", "-i", str(segment_path)]
        command += self._audio_mux_args(tracks, embedded=has_segment_audio)
        command += ["-c:v", "copy", "-c:a", "aac", "-b:a", audio_bitrate,
                    "-ar", "48000", "-ac", "2", "-shortest"]
        if direct and output_path.suffix.lower() in (".mp4", ".mov"):
            command += ["-movflags", "+faststart", "-video_track_timescale", str(self.MP4_VIDEO_TRACK_TIMESCALE)]
            if getattr(self, "recording_save_hevc", False):
                command += ["-tag:v", "hvc1"]
        command.append(str(output_path))
        log_path = self.get_current_recording_log_path()
        with _SegmentLog(self, log_path) as log:
            log.write("\n\n--- MIX PYTHON COREAUDIO LOOPBACK ---\n")
            log.write(self.command_to_log_text(command) + "\n")
            log.flush()
        result = self.run_managed_process(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=mix_timeout_seconds,
            creationflags=self.creation_flags(),
        )
        if result.returncode != 0:
            raise RuntimeError(f"Не удалось подмешать системный звук CoreAudio. {(result.stderr or '').strip()}")
        try:
            mixed_timing = self.probe_av_stream_timing(output_path) or {}
            metadata.update({
                "status": "incomplete" if metadata.get("status") == "incomplete" else "mixed",
                "alignment_applied": True,
                "mixed_output_path": str(output_path),
                "mixed_timing": mixed_timing,
                "video_minus_audio_end_seconds": (
                    float(mixed_timing.get("video_end")) - float(mixed_timing.get("audio_end"))
                    if mixed_timing.get("video_end") is not None and mixed_timing.get("audio_end") is not None
                    else None
                ),
            })
            self.problem_log_event("python_loopback_mix_timing_after", {
                "output_path": output_path,
                "mixed_timing": mixed_timing,
                "video_minus_audio_end_seconds": (
                    float(mixed_timing.get("video_end")) - float(mixed_timing.get("audio_end"))
                    if mixed_timing.get("video_end") is not None and mixed_timing.get("audio_end") is not None
                    else None
                ),
                "sync_plan_applied": sync_plan,
            })
            self.write_python_loopback_audio_sync_report()
        except Exception as exc:
            metadata.update({
                "status": "incomplete" if metadata.get("status") == "incomplete" else "mixed_probe_failed",
                "alignment_applied": True,
                "mixed_output_path": str(output_path),
                "mixed_probe_error": repr(exc),
            })
            self.problem_log_event("python_loopback_mix_timing_after_probe_failed", {
                "output_path": output_path,
                "error": repr(exc),
            }, level="WARN")
            self.write_python_loopback_audio_sync_report()

    def probe_av_stream_timing(self, path):
        """Возвращает границы первой видео- и аудиодорожки через ffprobe."""
        cache = vars(self).get("_merge_timings")
        if cache is None:
            return self._probe_stream_timing(path)
        key = Path(path)
        def identity():
            info = key.stat()
            # Probing can itself update the access time.
            return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns
        before = identity()
        cached = cache.get(key)
        if cached and cached[0] == before:
            return dict(cached[1])
        timing = self._probe_stream_timing(path)
        if timing:
            after = identity()
            if before != after:
                raise RuntimeError("Видеофайл изменился во время проверки.")
            cache[key] = (after, dict(timing))
        return timing

    def _probe_stream_timing(self, path):
        ffprobe = self.get_ffprobe_path()
        if not ffprobe:
            return None
        result = self.run_managed_process(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=index,codec_type,codec_name,profile,start_time,duration,"
                "duration_ts,time_base,sample_rate,channels:stream_tags=DURATION",
                "-of",
                "json",
                str(path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=20,
            creationflags=self.creation_flags(),
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffprobe не прочитал тайминги {path}: {(result.stderr or '').strip()}")
        parsed = json.loads(result.stdout or "{}")
        streams = parsed.get("streams") or []
        video = next((item for item in streams if item.get("codec_type") == "video"), None)
        audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
        if video is None:
            raise RuntimeError(f"В сегменте отсутствует видеодорожка: {path}")

        def to_float(value):
            try:
                return float(value)
            except Exception:
                return None

        def duration_from_stream(stream):
            direct = to_float(stream.get("duration"))
            if direct is not None:
                return direct
            duration_ts = to_float(stream.get("duration_ts"))
            time_base = str(stream.get("time_base") or "")
            if duration_ts is not None and "/" in time_base:
                try:
                    numerator, denominator = time_base.split("/", 1)
                    denominator_value = float(denominator)
                    if denominator_value:
                        return duration_ts * float(numerator) / denominator_value
                except Exception:
                    pass
            tag_value = str((stream.get("tags") or {}).get("DURATION") or "").strip()
            if tag_value:
                try:
                    hours, minutes, seconds = tag_value.split(":", 2)
                    return int(hours) * 3600.0 + int(minutes) * 60.0 + float(seconds)
                except Exception:
                    pass
            return None

        format_duration = to_float((parsed.get("format") or {}).get("duration"))
        video_start = to_float(video.get("start_time")) or 0.0
        video_duration = duration_from_stream(video) or format_duration
        audio_start = (to_float(audio.get("start_time")) or 0.0) if audio else None
        audio_duration = duration_from_stream(audio) if audio else None
        return {
            "video_stream_index": video.get("index"),
            "video_codec": video.get("codec_name"),
            "audio_codec": (audio or {}).get("codec_name"),
            "aac_tail_copy_eligible": bool(
                len(streams) == 2 and audio and video.get("codec_name") in ("h264", "hevc")
                and audio.get("codec_name") == "aac" and audio.get("profile") == "LC"
                and audio.get("channels") == 2
                and str(audio.get("sample_rate")) == "48000"
                and to_float(video.get("start_time")) == to_float(audio.get("start_time")) == 0
                and duration_from_stream(video) is not None
            ),
            "audio_stream_index": audio.get("index") if audio else None,
            "video_start": video_start,
            "video_duration": video_duration,
            "video_end": (video_start + video_duration) if video_duration is not None else None,
            "audio_start": audio_start,
            "audio_duration": audio_duration,
            "audio_end": (audio_start + audio_duration) if audio_start is not None and audio_duration is not None else None,
        }

    def prepare_segments_with_aligned_audio(self, segments):
        """Выравнивает начало и конец аудио каждого сегмента по его видео."""
        prepared = []
        for segment in segments:
            timing = self.probe_av_stream_timing(segment)
            self._check_requested_audio(segment, timing)
            if not timing or timing.get("audio_stream_index") is None:
                prepared.append(segment)
                continue
            video_end = timing.get("video_end")
            audio_end = timing.get("audio_end")
            start_offset = (timing.get("audio_start") or 0.0) - (timing.get("video_start") or 0.0)
            end_gap = (video_end - audio_end) if video_end is not None and audio_end is not None else None
            if end_gap is not None and abs(end_gap) <= 0.08 and abs(start_offset) <= 0.08:
                prepared.append(segment)
                continue

            # Остаток до одного AAC-пакета не должен накапливаться на стыках.
            if (len(segments) == 1 and segment != getattr(self, "pending_output_path", None)
                    and timing.get("aac_tail_copy_eligible") and end_gap is not None
                    and -0.25 <= end_gap < -0.08 and Path(segment).suffix.lower() == ".mp4"):
                trimmed = self._copy_short_aac_tail(Path(segment), timing)
                if trimmed is not None:
                    prepared.append(trimmed)
                    continue
            aligned_path = Path(segment).with_name(Path(segment).stem + "_av_aligned" + Path(segment).suffix)
            self.align_segment_audio_to_video(Path(segment), aligned_path, timing)
            self.validate_media_file(aligned_path, label="сегмент с выровненным звуком")
            verified = self.probe_av_stream_timing(aligned_path)
            verified_gap = None
            verified_start_offset = None
            if verified:
                if verified.get("video_end") is not None and verified.get("audio_end") is not None:
                    verified_gap = verified["video_end"] - verified["audio_end"]
                verified_start_offset = (verified.get("audio_start") or 0.0) - (verified.get("video_start") or 0.0)
            if verified_gap is None or abs(verified_gap) > 0.12 or abs(verified_start_offset or 0.0) > 0.12:
                raise RuntimeError(
                    "Не удалось выровнять звук сегмента: "
                    f"{segment}; gap={verified_gap}, start_offset={verified_start_offset}"
                )
            self.diagnostic_log("segment_audio_aligned", {
                "source": segment,
                "output": aligned_path,
                "before": timing,
                "after": verified,
            })
            prepared.append(aligned_path)
        return prepared

    def _copy_short_aac_tail(self, source, timing):
        """Ограничение -t действует только на второй вход (звук). Видео целиком."""
        packets = getattr(self, "_validated_video_packets", {})
        before = packets.get(source)
        if not before:
            return None
        output = source.with_name(source.stem + "_av_trimmed.mp4")
        command = [
            self.ffmpeg_path, "-nostdin", "-n", "-v", "error", "-xerror",
            "-i", str(source), "-t", f"{timing['video_duration']:.9f}", "-i", str(source),
            "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
            "-video_track_timescale", str(self.MP4_VIDEO_TRACK_TIMESCALE),
        ]
        if timing["video_codec"] == "hevc":
            command += ["-tag:v", "hvc1"]
        command.append(str(output))
        try:
            result = self.run_managed_process(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="replace", timeout=600, creationflags=self.creation_flags(),
            )
            if result.returncode or (result.stderr or "").strip():
                raise RuntimeError((result.stderr or "FFmpeg failed")[-500:])
            self.validate_media_file(output, label="сегмент после копирования AAC")
            after = self.probe_av_stream_timing(output)
            if not (after and after.get("aac_tail_copy_eligible")
                    and after["video_codec"] == timing["video_codec"]
                    and packets.get(output) == before
                    and abs(after["video_end"] - timing["video_end"]) <= 1 / self.MP4_VIDEO_TRACK_TIMESCALE
                    and after["audio_end"] is not None
                    and -0.001 <= after["audio_end"] - after["video_end"] <= 0.022):
                raise RuntimeError("Не подтверждены все видеопакеты и границы дорожек")
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
            self.diagnostic_log("segment_audio_copy_fallback", {
                "source": source, "reason": str(exc),
            }, level="WARN")
            return None
        self.diagnostic_log("segment_audio_tail_copied", {
            "source": source, "output": output, "video_packets": before, "after": after,
        })
        return output

    def align_segment_audio_to_video(self, segment_path, output_path, timing=None):
        """Создаёт проверяемую копию сегмента с аудио точно по длине видео."""
        suffix = Path(output_path).suffix.lower()
        audio_bitrate = self.get_recording_audio_bitrate_safe()
        command = [
            self.ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-fflags",
            "+genpts",
            "-i",
            str(segment_path),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c:v",
            "copy",
            "-af",
            "aresample=48000:async=1:first_pts=0,apad",
        ]
        if suffix == ".avi":
            command += ["-c:a", "mp3", "-b:a", audio_bitrate, "-ar", "48000", "-ac", "2"]
        else:
            command += ["-c:a", "aac", "-b:a", audio_bitrate, "-ar", "48000", "-ac", "2"]
        command += ["-shortest", "-avoid_negative_ts", "make_zero"]
        if suffix in (".mp4", ".mov"):
            command += [
                "-movflags",
                "+faststart",
                "-video_track_timescale",
                str(self.MP4_VIDEO_TRACK_TIMESCALE),
            ]
            # Выравнивание выполняется в фоновом потоке финализации, поэтому
            # нельзя читать Tkinter-переменную encoder_var в этом методе.
            # Значение уже снято в главном потоке перед запуском воркера.
            if bool(getattr(self, "recording_save_hevc", False)):
                command += ["-tag:v", "hvc1"]
        command += [str(output_path)]

        self.append_ffmpeg_problem_log("align segment audio start", command=command, extra={
            "source": segment_path,
            "output": output_path,
            "timing_before": timing,
        })
        result = self.run_managed_process(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=600,
            creationflags=self.creation_flags(),
        )
        self.append_ffmpeg_problem_log("align segment audio finish", command=command, extra={
            "return_code": result.returncode,
            "stderr": (result.stderr or "")[-4000:],
            "output": output_path,
        })
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg не выровнял звук сегмента {segment_path}. {(result.stderr or '').strip()}"
            )

    def collect_audio_sources(self, *, for_live_capture=False):
        """Возвращает выбранные источники звука.

        Формат: (source_kind, device_name, volume_percent).
        Важно:
        - mic_default пишет микрофон Windows по умолчанию;
        - system_default пишет текущий звук компьютера через WASAPI loopback;
        - system_communication пишет устройство связи Windows для Telegram/звонков;
        - WASAPI loopback: <имя> пишет конкретный выход Windows.
        """
        # The video FFmpeg must never open the live track devices a second time.
        if not for_live_capture and getattr(self, "live_audio_tracks", None) is not None:
            return []
        audio_sources = []
        mic = self.normalize_saved_audio_choice(self.mic_device_var.get(), "mic")
        system = self.normalize_saved_audio_choice(self.system_device_var.get(), "system")

        if mic and mic != NO_AUDIO:
            if mic == MIC_AUDIO_DEFAULT:
                audio_sources.append(("mic_default", mic, self.mic_volume_var.get()))
            elif str(mic).startswith("WASAPI input: "):
                audio_sources.append(("mic_wasapi_device", str(mic).split(": ", 1)[1], self.mic_volume_var.get()))
            else:
                audio_sources.append(("mic", mic, self.mic_volume_var.get()))

        if system and system != NO_AUDIO:
            if self.should_capture_system_audio_with_python_loopback(system):
                audio_sources.append(("system_python_loopback", system, self.system_volume_var.get()))
            elif system in (SYSTEM_AUDIO_DEFAULT, SYSTEM_AUDIO_WASAPI):
                audio_sources.append(("system_default", system, self.system_volume_var.get()))
            elif system == SYSTEM_AUDIO_COMMUNICATION:
                audio_sources.append(("system_communication", system, self.system_volume_var.get()))
            elif self.is_wasapi_render_choice(system):
                audio_sources.append(("system_wasapi_device", self.strip_wasapi_render_prefix(system), self.system_volume_var.get()))
            elif system == mic:
                self.status_var.set("Микрофон и звук компьютера выбраны одним устройством. Для звука компьютера использую Windows default.")
                audio_sources.append(("system_default", SYSTEM_AUDIO_DEFAULT, self.system_volume_var.get()))
            elif self.is_valid_dshow_system_audio_source(system):
                audio_sources.append(("system", system, self.system_volume_var.get()))
            else:
                # Защита от старых сохранённых настроек: Focusrite Analogue 1+2,
                # микрофон и Line In — это не системный звук. Вместо тихой записи
                # автоматически берём WASAPI loopback по умолчанию.
                try:
                    self.system_device_var.set(SYSTEM_AUDIO_DEFAULT)
                except Exception:
                    pass
                self.status_var.set("Выбран вход вместо звука компьютера. Переключаю системный звук на Windows default.")
                audio_sources.append(("system_default", SYSTEM_AUDIO_DEFAULT, self.system_volume_var.get()))
        return audio_sources

    def build_wasapi_input_args(self, loopback=False, device_name="default"):
        device_name = str(device_name or "default").strip() or "default"
        args = [
            "-thread_queue_size",
            "2048",
            "-f",
            "wasapi",
        ]
        if loopback:
            args += ["-loopback", "1"]
        args += ["-i", device_name]
        return args

    def build_dshow_input_args(self, device_name, for_meter=False):
        args = [
            "-thread_queue_size",
            "2048",
            "-f",
            "dshow",
        ]
        if not for_meter:
            args += ["-audio_buffer_size", "200"]
        else:
            args += ["-audio_buffer_size", "50"]
        args += ["-i", f"audio={device_name}"]
        return args

    def build_audio_input_args(self, source_kind, device_name, for_meter=False):
        source_kind = str(source_kind or "")
        device_name = self.normalize_saved_audio_choice(device_name, "system" if "system" in source_kind else "mic")

        # Микрофон по умолчанию: сначала пробуем WASAPI default input.
        # Если FFmpeg без wasapi, откатываемся на найденный dshow-микрофон.
        if source_kind == "mic_default" or device_name == MIC_AUDIO_DEFAULT:
            if self.supports_wasapi_loopback():
                return self.build_wasapi_input_args(loopback=False, device_name="default")
            fallback = self.resolve_default_mic_dshow_device()
            if fallback and fallback != NO_AUDIO:
                return self.build_dshow_input_args(fallback, for_meter=for_meter)
            raise RuntimeError("Не найден микрофон по умолчанию.")

        if source_kind == "mic_wasapi_device":
            if self.supports_wasapi_loopback():
                return self.build_wasapi_input_args(loopback=False, device_name=device_name)
            raise RuntimeError("Выбран WASAPI-микрофон, но текущий FFmpeg не поддерживает wasapi.")

        # Конкретный WASAPI render endpoint. Это самый надёжный способ для
        # Bluetooth-наушников, Focusrite, Realtek и Telegram-звонков.
        if source_kind == "system_wasapi_device" or self.is_wasapi_render_choice(device_name):
            if self.is_wasapi_render_choice(device_name):
                device_name = self.strip_wasapi_render_prefix(device_name)
            if self.supports_wasapi_loopback():
                return self.build_wasapi_input_args(loopback=True, device_name=device_name)
            raise RuntimeError("Выбран WASAPI loopback-выход, но текущий FFmpeg не поддерживает wasapi.")

        # Звук компьютера по умолчанию: берём настоящее имя default render device
        # из Windows CoreAudio и передаём его в FFmpeg. Это надёжнее, чем просто
        # `-i default`, который на некоторых сборках FFmpeg даёт тишину.
        if source_kind in ("system_default", "system_wasapi") or device_name in (SYSTEM_AUDIO_DEFAULT, SYSTEM_AUDIO_WASAPI):
            if self.supports_wasapi_loopback():
                endpoint = self.resolve_default_wasapi_render_device("console") or "default"
                try:
                    self.log_message(f"System audio default Windows endpoint: {endpoint}; FFmpeg input: default")
                except Exception:
                    pass
                # Для пункта «по умолчанию Windows» используем именно default.
                # Это даёт FFmpeg актуальный render endpoint Windows даже после
                # переключения динамиков/наушников. Конкретные endpoints остаются
                # доступными отдельными пунктами WASAPI loopback.
                return self.build_wasapi_input_args(loopback=True, device_name="default")
            fallback = self.resolve_default_system_dshow_device()
            if fallback and fallback != NO_AUDIO:
                return self.build_dshow_input_args(fallback, for_meter=for_meter)
            raise RuntimeError(
                "Не найден источник системного звука. Для автозахвата нужен FFmpeg с wasapi "
                "или Stereo Mix / Стерео микшер / virtual-audio-capturer."
            )

        # Telegram и другие звонки иногда используют не обычное устройство вывода,
        # а Windows default communications render device. Даём отдельный пункт.
        if source_kind == "system_communication" or device_name == SYSTEM_AUDIO_COMMUNICATION:
            if self.supports_wasapi_loopback():
                endpoint = self.resolve_default_wasapi_render_device("communications") or self.resolve_default_wasapi_render_device("console") or "default"
                try:
                    self.log_message(f"System communication audio resolved to WASAPI endpoint: {endpoint}")
                except Exception:
                    pass
                return self.build_wasapi_input_args(loopback=True, device_name=endpoint)
            fallback = self.resolve_default_system_dshow_device()
            if fallback and fallback != NO_AUDIO:
                return self.build_dshow_input_args(fallback, for_meter=for_meter)
            raise RuntimeError("Не найдено устройство связи для системного звука.")

        return self.build_dshow_input_args(device_name, for_meter=for_meter)

    @staticmethod
    def _audio_source_filter(kind, volume):
        layout = "mono,pan=stereo|c0=c0|c1=c0" if kind.startswith("mic") else "stereo"
        return ("aresample=48000:async=1:first_pts=0,"
                f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts={layout},"
                f"volume={volume:.2f},alimiter=limit=0.95")

    def append_audio_inputs_and_filters(self, cmd, audio_sources, first_audio_input_index=1):
        # system_python_loopback пишется отдельным Python-потоком в WAV и
        # подмешивается после остановки сегмента. В FFmpeg-входы его не добавляем.
        audio_sources = [s for s in audio_sources if str(s[0]) != "system_python_loopback"]

        for source_kind, device_name, _ in audio_sources:
            cmd += self.build_audio_input_args(source_kind, device_name, for_meter=False)

        cmd += ["-map", "0:v:0"]

        if audio_sources:
            filter_parts = []
            mixed_labels = []
            for offset, (source_kind, _, volume_percent) in enumerate(audio_sources):
                index = first_audio_input_index + offset
                volume = max(0, int(volume_percent)) / 100
                label = f"a{offset + 1}"

                filter_parts.append(f"[{index}:a]{self._audio_source_filter(source_kind, volume)}[{label}]")
                mixed_labels.append(f"[{label}]")

            if len(audio_sources) == 1:
                filter_complex = filter_parts[0].replace("[a1]", "[aout]")
            else:
                filter_complex = ";".join(filter_parts)
                filter_complex += (
                    f";{''.join(mixed_labels)}"
                    f"amix=inputs={len(audio_sources)}:duration=longest:dropout_transition=0:normalize=0,"
                    f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[aout]"
                )

            cmd += ["-filter_complex", filter_complex, "-map", "[aout]"]

        return cmd
