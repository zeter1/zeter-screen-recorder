from ..shared import *
from .recording_session import _SegmentLog


class FinalizeMixin:
    @staticmethod
    def normalize_audio_bitrate_value(value, default="192k"):
        try:
            m = re.fullmatch(r"\s*(\d+)\s*k?\s*", str(value or ""), re.IGNORECASE)
            if m:
                kbps = int(m.group(1))
                if 32 <= kbps <= 512:
                    return f"{kbps}k"
        except Exception:
            pass
        return default

    def get_recording_audio_bitrate_safe(self):
        # Валидируем значение из settings.json: оно уходит прямо в -b:a FFmpeg.
        # Принимаем только "<число>k" в разумном диапазоне, иначе 192k.
        return self.normalize_audio_bitrate_value(getattr(self, "recording_audio_bitrate", "192k"))

    def merge_segments(self):
        # Only reuse a probe for an unchanged input within this single merge.
        self._merge_timings = {}
        self._expected_video_packets = None
        try:
            self._merge_recorded_parts()
        finally:
            self._merge_timings = None

    def _merge_recorded_parts(self):
        self._validated_video_packets = {}
        valid_segments = []
        invalid_segments = []
        for path in self.segments:
            try:
                self.validate_media_file(path, label="сегмент записи")
                valid_segments.append(path)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                self.remember_recording_artifact(path)
                invalid_segments.append((path, str(exc)))
                self.log_exception(f"invalid segment {path}", exc)

        if invalid_segments:
            details = "\n".join(f"{p}: {err}" for p, err in invalid_segments)
            self.append_problem_error("invalid_segments_before_merge", details)
        if not valid_segments:
            raise RuntimeError(f"Нет читаемых сегментов. Исходники сохранены. Лог: {self.current_log_path}")
        if invalid_segments:
            names = ", ".join(Path(path).name for path, _ in invalid_segments)
            warning = "Запись неполная. Не удалось прочитать фрагменты: " + names
            self.recording_failure_reason = ((self.recording_failure_reason or "") + "\n" + warning).strip()
            self.output_path = Path(self.output_path).with_name("Неполная запись — " + Path(self.output_path).name)

        # Count original video packets before any audio work. AVI re-encodes.
        ffprobe_available = bool(self.get_ffprobe_path())
        if ffprobe_available and self.output_path.suffix.lower() != ".avi":
            counts = [self._validated_video_packets.get(Path(path)) for path in valid_segments]
            if not all(counts):
                raise RuntimeError("Не удалось проверить число видеопакетов. Исходники сохранены.")
            self._expected_video_packets = sum(counts)

        mixed = self.prepare_segments_with_python_loopback_audio(valid_segments)
        valid_segments = self.prepare_segments_with_aligned_audio(mixed)
        if len(valid_segments) == 1:
            candidate = getattr(self, "pending_output_path", None)
            if candidate is not None and mixed[0] == candidate:
                # The single live mix already produced the private final container.
                # A separately validated alignment, if necessary, supersedes it.
                if valid_segments[0] != candidate:
                    Path(valid_segments[0]).replace(candidate)
                return
            self.finalize_single_segment(valid_segments[0])
            return

        # Concat takes its stream layout from the first file. Never discard
        # audio that starts after a pause, even on an FFmpeg-only installation.
        audio_presence = set()
        for segment in valid_segments:
            if ffprobe_available:
                timing = self.probe_av_stream_timing(segment)
                if not timing:
                    raise RuntimeError("Не удалось проверить аудиодорожки перед склейкой. Исходники сохранены.")
                audio_presence.add(timing.get("audio_stream_index") is not None)
            else:
                audio_presence.add(self.media_has_audio_stream(segment))
        if len(audio_presence) != 1:
            raise RuntimeError(
                "Набор аудиодорожек сегментов различается. Склейка остановлена, "
                "чтобы не потерять записанный звук. Исходные видео и звук сохранены."
            )

        list_path = self.temp_dir / "segments.txt"
        with open(list_path, "w", encoding="utf-8") as file:
            for segment in valid_segments:
                # Экранируем апостроф по правилам concat-демиксера: ' -> '\''
                safe_path = str(segment).replace("\\", "/").replace("'", "'\\''")
                file.write(f"file '{safe_path}'\n")

        self.remember_recording_artifact(list_path)
        ext = self.output_path.suffix.lower().replace(".", "")
        # +genpts на входе concat и -avoid_negative_ts на выходе убирают разрыв
        # PTS на стыке сегментов (каждый сегмент стартует с PTS≈0 — пауза/resume).
        command = [self.ffmpeg_path, "-y", "-hide_banner", "-loglevel", "warning",
                   "-fflags", "+genpts", "-f", "concat", "-safe", "0", "-i", str(list_path)]

        if ext == "avi":
            command += ["-c:v", "mpeg4", "-q:v", "3", "-c:a", "mp3", "-b:a", self.get_recording_audio_bitrate_safe(), "-ac", "2"]
        elif ext in ("mp4", "mov"):
            # Для MP4/MOV обязательно пересобираем контейнер и переносим moov в начало,
            # чтобы файл нормально открывался в проигрывателях Windows.
            command += [
                "-c", "copy",
                "-movflags", "+faststart",
                "-video_track_timescale", str(self.MP4_VIDEO_TRACK_TIMESCALE),
                "-avoid_negative_ts", "make_zero",
            ]
            if getattr(self, "recording_save_hevc", False):
                command += ["-tag:v", "hvc1"]  # иначе HEVC в MP4 не играет в плеерах Windows/Apple
        else:
            command += ["-c", "copy", "-avoid_negative_ts", "make_zero"]

        command += [str(self.output_path)]
        self.run_merge_command(command)

    def finalize_single_segment(self, segment):
        ext = self.output_path.suffix.lower().replace(".", "")

        # Надёжное сохранение важнее скорости: даже MKV теперь ремультиплексируем
        # через FFmpeg. Так финальный файл получает заново записанный контейнер,
        # а не просто переименованный временный сегмент с возможными проблемами
        # таймингов/trailer после аварийной остановки.
        command = [self.ffmpeg_path, "-y", "-hide_banner", "-loglevel", "warning", "-fflags", "+genpts", "-i", str(segment)]

        if ext == "avi":
            command += ["-c:v", "mpeg4", "-q:v", "3", "-c:a", "mp3", "-b:a", self.get_recording_audio_bitrate_safe(), "-ac", "2"]
        elif ext in ("mp4", "mov"):
            command += [
                "-c", "copy",
                "-movflags", "+faststart",
                "-video_track_timescale", str(self.MP4_VIDEO_TRACK_TIMESCALE),
                "-avoid_negative_ts", "make_zero",
            ]
            if getattr(self, "recording_save_hevc", False):
                command += ["-tag:v", "hvc1"]
        else:
            command += ["-c", "copy"]

        command += [str(self.output_path)]
        self.run_merge_command(command)

    def run_merge_command(self, command):
        command = list(command)
        candidate = getattr(self, "pending_output_path", None)
        if candidate is not None:
            command[-1] = str(candidate)
            command = ["-n" if arg == "-y" else arg for arg in command]
        if "-nostdin" not in command:
            command.insert(1, "-nostdin")
        merge_output = Path(command[-1])
        log_path = self.get_current_recording_log_path()
        merge_timeout = 1800
        self.append_ffmpeg_problem_log("merge command start", command=command, extra={
            "output_path": merge_output,
            "segments": [str(p) for p in self.segments],
            "timeout_sec": merge_timeout,
        })
        self.diagnostic_log("merge_command_start", {
            "command": self.command_to_log_text(command),
            "output_path": merge_output,
            "segments": [str(p) for p in self.segments],
            "timeout_sec": merge_timeout,
        })
        with _SegmentLog(self, log_path) as log:
            log.write("\n\n--- MERGE ---\n")
            log.write(self.command_to_log_text(command) + "\n")
            log.write(f"merge_timeout_sec={merge_timeout}\n")
            log.flush()
            merge_started = time.perf_counter()
            process = self.start_managed_process(
                command,
                stdout=subprocess.DEVNULL,
                stderr=log.stream if log.stream is not None else subprocess.DEVNULL,
                creationflags=self.creation_flags(),
            )
            try:
                return_code = process.wait(timeout=merge_timeout)
            except subprocess.TimeoutExpired as exc:
                log.write(f"merge_timeout_after={merge_timeout}s; terminating FFmpeg process tree\n")
                log.flush()
                self.terminate_process_tree(process, timeout=3.0, name="ffmpeg_merge")
                self.diagnostic_log("merge_command_timeout", {
                    "timeout_sec": merge_timeout,
                    "command": self.command_to_log_text(command),
                    "output_path": merge_output,
                }, level="ERROR")
                raise RuntimeError(
                    f"FFmpeg завис при финальной сборке дольше {merge_timeout} секунд. "
                    f"Итоговый файл не считается сохранённым. Лог: {log_path}"
                ) from exc
            finally:
                self.unregister_child_process(process)
            log.write(f"merge_elapsed={time.perf_counter() - merge_started:.2f}s\n")
        self.append_ffmpeg_problem_log("merge command finish", command=command, extra={"return_code": return_code, "elapsed_sec": round(time.perf_counter() - merge_started, 3), "output_path": merge_output})
        if return_code != 0:
            self.diagnostic_log("merge_command_failed", {
                "return_code": return_code,
                "command": self.command_to_log_text(command),
                "output_path": merge_output,
            }, level="ERROR")
            self.append_problem_error("merge_command_failed", f"return_code={return_code}\ncommand={self.command_to_log_text(command)}\nlog={log_path}")
            raise RuntimeError(f"FFmpeg завершился с кодом {return_code}. Лог: {log_path}")
        self.diagnostic_log("merge_command_finish", {
            "return_code": return_code,
            "output_path": merge_output,
            "exists": merge_output.exists(),
            "size_bytes": merge_output.stat().st_size if merge_output.exists() else None,
        })
