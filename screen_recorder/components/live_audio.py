"""Independent, clocked audio tracks. Workers have no Tk or UI queue access."""
import math
import subprocess
import threading
import time
import wave

from .audio_loopback import WasapiLoopbackWaveRecorder


class LiveAudioTrack(WasapiLoopbackWaveRecorder):
    """Gate stereo PCM before it reaches any WAV, including CoreAudio reconnect parts."""

    def __init__(self, path, source, **kwargs):
        super().__init__(path, **kwargs)
        self.source = source
        self._lock = threading.Lock()
        self._enabled = True
        self._enabled_since = 0.0
        self._peak = 0
        self._last_packet = None
        self._last_level = 0
        self._fresh = False
        self._part_start = None
        self.error_reported = False

    def request_stop(self):
        self.stop_event.set()

    def set_enabled(self, enabled):
        with self._lock:
            if self._enabled != enabled:
                self._enabled = enabled
                self._enabled_since = time.perf_counter()
                self._last_level = self._peak = 0
                self._last_packet = None
                self._fresh = False

    def level(self):
        with self._lock:
            if not self._enabled:
                return 0
            if self.error is not None:
                return None
            if self._last_packet is None or time.perf_counter() - self._last_packet > 0.3:
                self._peak = 0
                return 0
            if not self._fresh:
                return self._last_level
            self._fresh = False
            if self._peak:
                db = 20 * math.log10(self._peak / 32768)
                self._last_level = max(0, min(100, int((db + 60) * 100 / 60)))
                self._peak = 0
            else:
                self._last_level = 0
            return self._last_level

    def _run_capture_session(self, output_path, capture_start_perf, session_index=0):
        self._part_start = capture_start_perf
        super()._run_capture_session(output_path, capture_start_perf, session_index)

    def _write_wav_pcm_with_limit(self, wav_file, pcm):
        if not pcm:
            return
        rate = wav_file.getframerate()
        start = (self._part_start or self.capture_start_perf) + wav_file.tell() / rate
        with self._lock:
            if not self._enabled:
                pcm = bytes(len(pcm))
            else:
                # A driver can deliver a buffered packet after OFF -> ON.
                # Never expose samples from the muted interval on re-enable.
                skip = max(0, min(len(pcm), 4 * math.ceil((self._enabled_since - start) * rate)))
                if skip:
                    pcm = bytes(skip) + pcm[skip:]
                samples = memoryview(pcm).cast("h")
                self._peak = max(self._peak, max(samples), -min(samples))
                self._last_packet = time.perf_counter()
                self._fresh = True
        super()._write_wav_pcm_with_limit(wav_file, pcm)


class FFmpegAudioTrack(LiveAudioTrack):
    """One managed DirectShow/WASAPI input. The video process never waits for it."""

    def __init__(self, path, source, owner, command):
        super().__init__(path, source, log_callback=owner.log_message)
        self.owner = owner
        self.command = command
        self.output_sample_rate = 48000
        self._process = None
        self._stderr = bytearray()
        self._stop_lock = threading.Lock()
        self._quit_sent = False
        self._stop_perf = None
        self.opened_during_recording = False
        self._open_perf = None
        self.stopped_before_first_sample = False

    def start(self, startup_wait=0.0, start_perf=None):
        self.capture_start_perf = start_perf if start_perf is not None else time.perf_counter()
        self._open_perf = self.capture_start_perf
        self.thread = threading.Thread(target=self._run, name="recording_audio_" + self.source, daemon=True)
        self.thread.start()

    def _read_errors(self, pipe):
        with pipe:
            while chunk := pipe.read1(4096):
                self._stderr.extend(chunk)
                del self._stderr[:-8192]

    def request_stop(self):
        with self._stop_lock:
            if self._stop_perf is None:
                self._stop_perf = time.perf_counter()
            self.stop_event.set()
            process = self._process
            if process is None or self._quit_sent:
                return
            self._quit_sent = True
        if process.poll() is None:
            try:
                process.stdin.write(b"q\n")
                process.stdin.flush()
            except (OSError, ValueError) as exc:
                self.log(f"audio stop {self.source}: {exc}")

    def stop(self, timeout=3.0):
        self.request_stop()
        self.thread.join(min(timeout, 1.5))
        process = self._process
        if self.thread.is_alive() and process is not None and process.poll() is None:
            self.owner.terminate_process_tree(process, timeout=1.0, name="recording_audio")
        return super().stop(timeout=max(0.1, timeout - 1.5))

    def _run(self):
        try:
            self._capture_pcm()
        except Exception as exc:
            self.error = exc
            self.owner.log_exception("recording_audio." + self.source, exc)
        finally:
            self.finished.set()

    def _late_stop(self):
        return (self.opened_during_recording and self.stop_event.is_set()
                and self._stop_perf is not None and self._open_perf is not None
                and 0 <= self._stop_perf - self._open_perf <= 0.4)

    def _capture_pcm(self):
        command = self.command()
        if self.stop_event.is_set():
            if self._late_stop():
                self.stopped_before_first_sample = True
                return
            raise RuntimeError("Источник не успел запуститься до остановки.")
        # Earliest possible time of sample zero, independent of a late first
        # read from the pipe. Use this conservative bound for unmute only.
        self._part_start = time.perf_counter()
        process = self.owner.start_managed_process(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, creationflags=self.owner.creation_flags(),
        )
        reader = None
        try:
            reader = threading.Thread(target=self._read_errors, args=(process.stderr,),
                                      name="audio_stderr_" + self.source, daemon=True)
            reader.start()
            self._process = process
            if self.stop_event.is_set():
                self.request_stop()
            with self.output_path.open("xb") as file, wave.open(file, "wb") as wav:
                wav.setparams((2, 2, self.output_sample_rate, 0, "NONE", ""))
                tail = b""
                while chunk := process.stdout.read1(32768):
                    data = tail + chunk
                    size = len(data) - len(data) % 4
                    tail = data[size:]
                    if not size:
                        continue
                    if not self.started.is_set():
                        now = time.perf_counter()
                        self.audio_client_started_perf = now
                        self.capture_start_perf = max(self.capture_start_perf, now - size / 192000)
                        self.started.set()
                    # Some inputs deliver a burst ahead of wall time. Do not
                    # commit those samples until their gate state is known.
                    # Only this audio worker waits, Stop interrupts the wait.
                    end = self.capture_start_perf + (wav.tell() + size // 4) / self.output_sample_rate
                    ahead = end - time.perf_counter()
                    if ahead > 0:
                        self.stop_event.wait(ahead)
                    if self._stop_perf is not None:
                        limit = int((self._stop_perf - self.capture_start_perf) * self.output_sample_rate)
                        size = min(size, 4 * max(0, limit - wav.tell()))
                    self._write_wav_pcm_with_limit(wav, data[:size])
                frames = wav.tell()
            code = process.wait(timeout=2.0)
            reader.join(1.0)
            if not code and not frames and not tail and self._late_stop():
                self.stopped_before_first_sample = True
                return
            if code or not self.stop_event.is_set() or not frames or tail:
                detail = self._stderr.decode("utf-8", "replace")[-800:]
                raise RuntimeError(f"FFmpeg ({self.source}) завершён, код {code}, отсчётов {frames}. {detail}")
        finally:
            if process.poll() is None:
                self.owner.terminate_process_tree(process, timeout=1.0, name="recording_audio")
            self.owner.unregister_child_process(process)
            if reader is None or reader.ident is None:
                process.stderr.close()
            else:
                reader.join(1.0)
            process.stdout.close()
            process.stdin.close()
            self._process = None
