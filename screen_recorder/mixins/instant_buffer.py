from ..shared import *
from .. import gui_dispatch


from .capture_region_ui import CaptureRegionUiMixin
from .capture_overlays import CaptureOverlaysMixin


class InstantBufferMixin(CaptureRegionUiMixin, CaptureOverlaysMixin):
    def cleanup_dxcam_references(self):
        """Даёт Python шанс удалить старые DXcam-объекты перед новым стартом.

        В dxcam есть внутренний singleton на device/output. Если старый объект ещё
        жив хотя бы по одной ссылке, новый dxcam.create() возвращает тот же
        instance. Само по себе это не ошибка, но после stop/release старый объект
        иногда остаётся в промежуточном состоянии и может подвесить grab/start.
        """
        try:
            gc.collect()
        except Exception:
            pass

    def release_dxcam_camera_safely(self, camera, label="dxcam_camera"):
        """Останавливает и освобождает DXcam-камеру без зависания GUI.

        DXcam иногда зависает внутри camera.stop()/release() на старом
        singleton-объекте. Если вызвать это из Tkinter-потока, всё окно Windows
        помечает как «Не отвечает». Поэтому GUI-поток только отдаёт освобождение
        отдельному daemon-потоку; реальные DXcam-вызовы выполняются не в UI.
        """
        if camera is None:
            return
        try:
            gui_ident = getattr(self, "gui_thread_ident", None)
            if gui_ident is not None and threading.get_ident() == gui_ident:
                threading.Thread(
                    target=self._release_dxcam_camera_worker,
                    args=(camera, label),
                    name=f"release_{label}",
                    daemon=True,
                ).start()
                return
        except Exception:
            pass
        self._release_dxcam_camera_worker(camera, label)

    def _release_dxcam_camera_worker(self, camera, label="dxcam_camera"):
        if camera is None:
            return
        try:
            with self.dxcam_camera_io_lock:
                try:
                    camera.stop()
                except Exception as exc:
                    self.log_message(f"{label}.stop ignored: {exc}")
                try:
                    camera.release()
                except Exception as exc:
                    self.log_message(f"{label}.release ignored: {exc}")
        except Exception as exc:
            self.log_exception(f"{label}.release_dxcam_camera_safely", exc)
        finally:
            try:
                del camera
            except Exception:
                pass
            self.cleanup_dxcam_references()

    def create_dxcam_camera_safely(self):
        self.cleanup_dxcam_references()
        with self.dxcam_camera_io_lock:
            return dxcam.create(output_color="BGR")

    def safe_start_dxcam_camera(self, camera_obj, fps_int):
        """Старт DXcam без падения, если singleton уже запущен буфером."""
        with self.dxcam_camera_io_lock:
            try:
                camera_obj.start(target_fps=fps_int, video_mode=True)
                return True
            except Exception as exc:
                message = str(exc).lower()
                if "already running" in message or "capture is already running" in message:
                    self.log_message("DXcam camera is already running; reusing active capture instead of starting it twice.")
                    return True
                raise

    def get_dxcam_frame_safely(self, camera, allow_grab=False):
        """Берёт один кадр DXcam под общим lock. Возвращает None при ошибке."""
        if camera is None:
            return None
        with self.dxcam_camera_io_lock:
            frame = None
            try:
                frame = camera.get_latest_frame()
            except Exception as exc:
                self.log_message(f"DXcam get_latest_frame ignored: {exc}")
                frame = None
            if frame is None and allow_grab:
                try:
                    frame = camera.grab()
                except Exception as exc:
                    self.log_message(f"DXcam grab ignored: {exc}")
                    frame = None
            return frame

    def get_dxcam_recording_frame_fast(self, camera):
        """Быстро берёт кадр в потоке записи без глобального lifecycle-lock.

        Рывки в сохранённом видео появлялись, когда поток записи на каждом
        кадре ждал общий dxcam_camera_io_lock. Этот же lock мог держать фоновый
        release/stop старой DXcam-камеры после предыдущего старта. В итоге
        get_latest_frame() задерживался рывками, а rawvideo-поток получал кадры
        неравномерно. После передачи камеры записи она принадлежит только
        dxcam_capture_loop, поэтому читать latest frame можно напрямую.
        """
        if camera is None:
            return None
        try:
            return camera.get_latest_frame()
        except Exception as exc:
            try:
                self.log_message(f"DXcam recording get_latest_frame ignored: {exc}")
            except Exception:
                pass
            return None

    def wait_for_dxcam_frame(self, camera, timeout=0.8):
        """Ждёт первый кадр у уже запущенной DXcam-камеры без camera.grab().

        grab() на некоторых системах подвисает на старом singleton-объекте DXcam.
        Для видеорежима достаточно дождаться get_latest_frame(), поэтому старт
        больше не блокирует GUI на неопределённое время.
        """
        deadline = time.perf_counter() + max(0.05, float(timeout or 0.8))
        frame = None
        while time.perf_counter() < deadline:
            frame = self.get_dxcam_frame_safely(camera, allow_grab=False)
            if frame is not None:
                return frame
            time.sleep(0.015)
        return None

    def ensure_frame_is_copy(self, frame):
        if frame is None:
            return None
        try:
            return frame.copy()
        except Exception:
            return frame

    def append_timing_guard_frame(self, frames, click_perf, handoff_perf, fallback_frame=None):
        """Не даёт первым секундам схлопнуться, если буфер был пустой/разреженный.

        FFmpeg получает rawvideo с постоянным FPS. Если после клика есть только
        один кадр, а подготовка заняла 1–2 секунды, без guard-кадра видео сразу
        перескакивает к живому кадру и выглядит так, будто начало не записалось.
        Добавляем последний известный кадр с timestamp handoff — цикл записи
        восстановит длительность дублированием по timestamp.
        """
        try:
            fps_int = self.get_recording_fps_int()
        except Exception:
            fps_int = 60
        frame_interval = 1.0 / max(1, fps_int)
        handoff_perf = float(handoff_perf or time.perf_counter())
        click_perf = float(click_perf or handoff_perf)
        if not frames:
            if fallback_frame is None:
                return []
            frames = [(click_perf, fallback_frame, self.get_cursor_position())]
        try:
            first_ts = float(frames[0][0])
            last_ts = float(frames[-1][0])
        except Exception:
            first_ts = click_perf
            last_ts = click_perf
        expected_span = max(0.0, handoff_perf - click_perf)
        actual_span = max(0.0, last_ts - first_ts)
        if expected_span > max(0.25, frame_interval * 3) and actual_span + frame_interval * 2 < expected_span:
            last_frame = frames[-1][1] if frames else fallback_frame
            last_cursor = frames[-1][2] if frames else self.get_cursor_position()
            if last_frame is not None:
                frames = list(frames)
                frames.append((handoff_perf, last_frame, last_cursor))
        return frames

    def start_background_preparation(self):
        """Прогрев FFmpeg в фоне, без DXcam-буфера.

        DXcam-буфер специально не запускаем: именно он создавал второй поток,
        который держал singleton-камеру и затем мог подвесить старт записи.
        """
        if not self.running:
            return
        self._ensure_preflight_worker()

    def _preflight_should_stop(self):
        return bool(getattr(self, "_exiting", False) or not getattr(self, "running", True)
                    or getattr(self, "_process_shutdown_started", False))

    def _preflight_diagnostic(self, event, data=None, level="INFO"):
        """Optional logging must not change a probe result or suppress later probes."""
        try:
            self.diagnostic_log(event, data, level=level)
        except Exception as exc:
            gui_dispatch.report_error(self, event, exc)

    def preflight_worker(self):
        """Probe FFmpeg capabilities independently; no new probe after shutdown."""
        if self._preflight_should_stop():
            return
        self._preflight_diagnostic("preflight_worker_start")
        if self._preflight_should_stop():
            return
        try:
            result = self.run_managed_process([self.ffmpeg_path, "-version"], capture_output=True, text=True, timeout=5, creationflags=self.creation_flags())
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg -version returned {result.returncode}")
        except Exception as exc:
            if not self._preflight_should_stop():
                self._ffmpeg_ok_cache = False
                self._preflight_diagnostic("preflight_worker_ffmpeg_failed",
                                           {"ffmpeg_path": self.ffmpeg_path, "error": repr(exc)}, level="ERROR")
            return
        if self._preflight_should_stop():
            return
        self._ffmpeg_ok_cache = True

        supported_encoders = []
        for encoder_name in ("h264_nvenc", "hevc_nvenc"):
            if self._preflight_should_stop():
                return
            try:
                if self.ffmpeg_supports_encoder(encoder_name):
                    supported_encoders.append(encoder_name)
            except Exception as exc:
                gui_dispatch.report_error(self, f"preflight_encoder_{encoder_name}", exc)
        # Keep the original probe ordering: both encoders before optional settings.
        for encoder_name in supported_encoders:
            for option in ("spatial-aq", "temporal-aq"):
                if self._preflight_should_stop():
                    return
                try:
                    self.ffmpeg_supports_encoder_option(encoder_name, option)
                except Exception as exc:
                    gui_dispatch.report_error(self, f"preflight_option_{encoder_name}_{option}", exc)
        if self._preflight_should_stop():
            return
        try:
            ddagrab_ok = bool(self.ffmpeg_supports_filter("ddagrab"))
        except Exception as exc:
            gui_dispatch.report_error(self, "preflight_filter_ddagrab", exc)
            ddagrab_ok = False
        if self._preflight_should_stop():
            return
        if ddagrab_ok:
            try:
                self.warm_ddagrab_capture()
            except Exception as exc:
                gui_dispatch.report_error(self, "preflight_ddagrab_warmup", exc)
        if self._preflight_should_stop():
            return
        try:
            self.ffmpeg_supports_input_format("wasapi")
        except Exception as exc:
            gui_dispatch.report_error(self, "preflight_input_wasapi", exc)
        if self._preflight_should_stop():
            return
        try:
            self._preflight_diagnostic("preflight_worker_finish", {
                "ffmpeg_ok": self._ffmpeg_ok_cache,
                "encoder_support_cache": dict(self._encoder_support_cache),
                "encoder_option_support_cache": {
                    f"{encoder}:{option}": supported
                    for (encoder, option), supported in self._encoder_option_support_cache.items()
                },
                "filter_support_cache": dict(self._filter_support_cache),
                "input_format_support_cache": dict(self._input_format_support_cache),
            })
        except Exception as exc:
            gui_dispatch.report_error(self, "preflight_worker_finish_snapshot", exc)

    def wait_for_preflight_caches(self, timeout=0.4):
        """Коротко ждёт фоновые проверки FFmpeg, не замораживая окно.

        Если пользователь нажал «Запись» сразу после запуска программы, кэш
        поддержки NVENC/WASAPI/ddagrab может ещё быть пустым. Раньше в такой
        момент программа могла ошибочно перейти на CPU-кодирование или Python
        CoreAudio loopback. Здесь даём preflight небольшой шанс закончиться.

        Важно: НЕ вызываем root.update(). Реентрантный update() внутри
        обработчика кнопки «Начать запись» повторно обрабатывает клики и
        таймеры Tk: кнопка могла срабатывать повторно, а окно на секунды
        выглядело зависшим. update_idletasks() только перерисовывает интерфейс,
        не запуская вложенную обработку событий. Если preflight ещё не готов,
        запись стартует с уже залогированным CPU-fallback; следующий старт
        использует прогретый кэш.
        """
        try:
            if self._preflight_thread is None or not self._preflight_thread.is_alive():
                return
            deadline = time.perf_counter() + max(0.0, float(timeout or 0.0))
            while time.perf_counter() < deadline and self._preflight_thread.is_alive():
                try:
                    self.root.update_idletasks()
                except Exception:
                    break
                time.sleep(0.015)
        except Exception as exc:
            self.log_exception("wait_for_preflight_caches", exc)

    def warm_ddagrab_capture(self):
        """Коротко прогревает Desktop Duplication в фоне, чтобы первый реальный старт был ровнее."""
        if os.name != "nt" or self._ddagrab_warm_done or self._preflight_should_stop():
            return False
        self._ddagrab_warm_done = True
        command = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "ddagrab=framerate=60:draw_mouse=0:output_idx=0:dup_frames=1",
            "-vf",
            "hwdownload,format=bgra",
            "-frames:v",
            "2",
            "-f",
            "null",
            "-",
        ]
        try:
            self._preflight_diagnostic("ddagrab_warmup_start", {"command": self.command_to_log_text(command)})
        except Exception as exc:
            gui_dispatch.report_error(self, "ddagrab_warmup_command_log", exc)
        self._ddagrab_warming = True
        try:
            if (self._preflight_should_stop() or getattr(self, "is_starting", False)
                    or getattr(self, "is_recording", False) or getattr(self, "is_finalizing", False)):
                self._ddagrab_warm_done = False
                return False
            result = self.run_managed_process(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=6,
                creationflags=self.creation_flags(),
                expected_returncodes=(0,),
            )
        except Exception as exc:
            self._preflight_diagnostic("ddagrab_warmup_failed", {
                "error": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
            }, level="WARN")
            return False
        finally:
            self._ddagrab_warming = False
        ok = result.returncode == 0
        self._preflight_diagnostic(
            "ddagrab_warmup_finish",
            {"returncode": result.returncode, "stderr": (result.stderr or "").strip()},
            level="INFO" if ok else "WARN",
        )
        return ok

    def disable_dxcam_for_session(self, reason=""):
        """Отключает DXcam до перезапуска программы после зависания/гонки.

        У dxcam есть внутренний singleton. Если он однажды застрял между
        фоновым буфером и стартом записи, самый безопасный путь — больше не
        трогать его в этой сессии и использовать FFmpeg-захват.
        """
        self.dxcam_disabled_for_session = True
        self.dxcam_disabled_reason = str(reason or "DXcam временно отключён из-за сбоя старта.")
        try:
            self.log_message(f"DXcam disabled for this session: {self.dxcam_disabled_reason}")
        except Exception:
            pass
        try:
            self.stop_instant_dxcam_buffer(release_camera=True, join_timeout=0.03)
        except Exception:
            pass

    def get_safe_ffmpeg_fallback_backend(self):
        """Возвращает безопасный FFmpeg-захват без долгой проверки в GUI."""
        try:
            if self._filter_support_cache.get("ddagrab") is True:
                return "ddagrab"
        except Exception:
            pass
        # gdigrab старее и медленнее, но почти всегда доступен в Windows-FFmpeg
        # и не требует DXcam singleton. Это аварийный стабильный путь.
        return "gdigrab"

    def should_keep_instant_dxcam_buffer(self):
        # Stable build: never start the DXcam warm buffer. Even an idle DXcam
        # singleton can keep a stale capture object and freeze the next Start.
        return False

    def start_instant_dxcam_buffer(self):
        """DXcam warm buffer is disabled in the stable build."""
        try:
            if self.instant_buffer_stop_event:
                self.instant_buffer_stop_event.set()
        except Exception:
            pass
        return

    def stop_instant_dxcam_buffer(self, release_camera=True, join_timeout=0.25):
        """Останавливает горячий DXcam-буфер без блокировки GUI.

        Важный момент: если поток буфера ещё жив, нельзя отцеплять и release()
        его камеру из другого потока. Иначе получалась гонка: один поток висит в
        get_latest_frame(), второй пытается stop/release того же singleton — после
        этого повторный старт с плавающей панели мог подвесить Tkinter.
        """
        try:
            if self.instant_buffer_stop_event:
                self.instant_buffer_stop_event.set()
        except Exception:
            pass

        thread = self.instant_buffer_thread
        gui_thread = False
        try:
            gui_ident = getattr(self, "gui_thread_ident", None)
            gui_thread = gui_ident is not None and threading.get_ident() == gui_ident
        except Exception:
            gui_thread = False

        # Из GUI-потока не ждём DXcam вообще: максимум даём микрошанс на быстрый
        # выход. Всё остальное буферный поток сделает сам в finally.
        effective_timeout = float(join_timeout or 0.0)
        if gui_thread:
            effective_timeout = min(effective_timeout, 0.03)

        if thread is not None and thread.is_alive() and effective_timeout > 0:
            try:
                thread.join(timeout=effective_timeout)
            except Exception:
                pass

        thread_alive = bool(thread is not None and thread.is_alive())
        if thread_alive:
            try:
                self.log_message("Instant DXcam buffer stop requested; thread is still finishing in background.")
            except Exception:
                pass
            return

        self.instant_buffer_thread = None
        self.instant_buffer_stop_event = None

        if release_camera:
            with self.instant_buffer_lock:
                camera = self.instant_buffer_camera
                self.instant_buffer_camera = None
                self.instant_buffer_ready = False
                self.instant_buffer_frames = []
            self.release_dxcam_camera_safely(camera, label="instant_buffer_camera")
        else:
            with self.instant_buffer_lock:
                self.instant_buffer_ready = False
                self.instant_buffer_frames = []

    def instant_dxcam_buffer_loop(self, stop_event):
        camera = None
        try:
            fps_int = self.get_recording_fps_int()
            camera = self.create_dxcam_camera_safely()
            self.safe_start_dxcam_camera(camera, fps_int)
            with self.instant_buffer_lock:
                self.instant_buffer_camera = camera
                self.instant_buffer_ready = True
                self.instant_buffer_last_error = None
                self.instant_buffer_frames = []

            frame_interval = 1.0 / max(1, fps_int)
            while not stop_event.is_set() and self.should_keep_instant_dxcam_buffer():
                loop_started = time.perf_counter()
                frame = self.get_dxcam_frame_safely(camera, allow_grab=False)

                if frame is not None:
                    # Копия нужна обязательно: DXcam может переиспользовать буфер кадра.
                    if not frame.flags["C_CONTIGUOUS"]:
                        frame = frame.copy()
                    else:
                        frame = frame.copy()
                    cursor_pos = self.get_cursor_position()
                    now = time.perf_counter()
                    with self.instant_buffer_lock:
                        self.instant_buffer_frames.append((now, frame, cursor_pos))
                        self.prune_instant_buffer_frames_locked(now, latest_frame=frame)

                spent = time.perf_counter() - loop_started
                time.sleep(max(0.001, min(0.02, frame_interval - spent)))
        except Exception as exc:
            with self.instant_buffer_lock:
                self.instant_buffer_last_error = str(exc)
                self.instant_buffer_ready = False
        finally:
            # Если камера была передана записи, self.instant_buffer_camera уже не она —
            # тогда не останавливаем её здесь, запись сама освободит камеру.
            should_release = False
            with self.instant_buffer_lock:
                if self.instant_buffer_camera is camera:
                    self.instant_buffer_camera = None
                    self.instant_buffer_ready = False
                    should_release = True
            if should_release and camera is not None:
                self.release_dxcam_camera_safely(camera, label="instant_buffer_finally_camera")

    def get_instant_buffer_snapshot(self):
        with self.instant_buffer_lock:
            camera = self.instant_buffer_camera
            frames = list(self.instant_buffer_frames)
            ready = self.instant_buffer_ready
            error = self.instant_buffer_last_error
        return camera, frames, ready, error

    def take_instant_buffer_for_recording(self):
        """Безопасно передаёт прогретую DXcam-камеру записи.

        Если буферный поток не завершился быстро, камеру НЕ используем для
        записи. Это важнее мгновенного DXcam-старта: зависший/полуживой поток
        DXcam мог держать внутренний lock/singleton, и повторный старт с
        плавающей панели превращался в «Python не отвечает». В такой ситуации
        start_dxcam_segment поднимет fallback на ddagrab/gdigrab.
        """
        stop_event = self.instant_buffer_stop_event
        try:
            if stop_event:
                stop_event.set()
        except Exception as exc:
            self.log_exception("take_instant_buffer_for_recording.set_stop", exc)

        # Сначала отсоединяем камеру от self.instant_buffer_camera, чтобы finally
        # буферного потока не освободил её, если поток успел корректно выйти.
        with self.instant_buffer_lock:
            camera = self.instant_buffer_camera
            frames = list(self.instant_buffer_frames)
            self.instant_buffer_camera = None
            self.instant_buffer_ready = False
            self.instant_buffer_frames = []

        thread = self.instant_buffer_thread
        thread_alive = False
        if thread is not None and thread.is_alive():
            try:
                thread.join(timeout=0.25)
            except Exception as exc:
                self.log_exception("take_instant_buffer_for_recording.join", exc)
            thread_alive = bool(thread.is_alive())

        if thread_alive:
            self.log_message("Instant DXcam buffer did not stop fast enough; refusing to reuse its camera and falling back safely.")

            def release_later(cam=camera, th=thread):
                try:
                    th.join(timeout=5.0)
                except Exception:
                    pass
                try:
                    if th.is_alive():
                        self.log_message("Instant DXcam buffer thread is still stuck; camera release skipped to avoid deadlock.")
                        return
                except Exception:
                    pass
                self.release_dxcam_camera_safely(cam, label="instant_buffer_handoff_aborted_camera")

            if camera is not None:
                try:
                    threading.Thread(target=release_later, name="release_aborted_dxcam_handoff", daemon=True).start()
                except Exception:
                    pass
            return None, frames

        self.instant_buffer_thread = None
        self.instant_buffer_stop_event = None
        return camera, frames

    def prune_instant_buffer_frames_locked(self, now, latest_frame=None):
        """Ограничивает горячий DXcam-буфер по времени, кадрам и памяти.

        Функция вызывается уже под self.instant_buffer_lock. В обычном режиме
        буфер хранит короткую историю. В момент запуска записи важно не удалить
        кадры, снятые сразу после клика, пока FFmpeg ещё открывается, поэтому
        ориентируемся на recording_start_requested_perf и оставляем окно от
        клика до текущего момента, но при нехватке памяти прореживаем кадры
        равномерно, а не просто выбрасываем самое старое начало.
        """
        frames = self.instant_buffer_frames
        if not frames:
            return
        try:
            fps_int = self.get_recording_fps_int()
        except Exception:
            fps_int = 60
        click_perf = None
        try:
            if self.recording_start_requested_perf and (now - self.recording_start_requested_perf) <= 6.0:
                click_perf = float(self.recording_start_requested_perf)
        except Exception:
            click_perf = None

        cutoff = now - float(getattr(self, "instant_buffer_max_seconds", 3.0))
        if click_perf is not None:
            cutoff = min(cutoff, click_perf - (1.0 / max(1, fps_int)))
        while frames and frames[0][0] < cutoff:
            frames.pop(0)

        max_frames = int(getattr(self, "instant_buffer_max_frames", 120) or 120)
        try:
            frame_bytes = int(getattr(latest_frame, "nbytes", 0) or (frames[-1][1].nbytes if frames else 0))
            max_bytes = int(getattr(self, "instant_buffer_max_bytes", 420 * 1024 * 1024) or 0)
            if frame_bytes > 0 and max_bytes > 0:
                max_frames = min(max_frames, max(6, max_bytes // frame_bytes))
        except Exception:
            pass
        max_frames = max(6, int(max_frames))

        if len(frames) <= max_frames:
            return
        if click_perf is None:
            del frames[:-max_frames]
            return

        # При старте записи прореживаем равномерно, чтобы не потерять именно
        # первые кадры после клика. Поток записи потом восстановит длительность
        # дублированием ближайших кадров по их timestamp.
        n = len(frames)
        if max_frames <= 1:
            self.instant_buffer_frames = [frames[-1]]
            return
        keep = sorted({round(i * (n - 1) / (max_frames - 1)) for i in range(max_frames)})
        self.instant_buffer_frames = [frames[i] for i in keep]

    def select_frames_from_click(self, buffered_frames, click_perf, fallback_frame=None):
        """Берём из буфера кадры начиная максимально близко к нажатию Start."""
        if not buffered_frames:
            if fallback_frame is None:
                return []
            return [(click_perf, fallback_frame, self.get_cursor_position())]
        fps_int = self.get_recording_fps_int()
        tolerance = 0.5 / max(1, fps_int)
        selected = [item for item in buffered_frames if item[0] >= click_perf - tolerance]
        if selected:
            return selected
        before = [item for item in buffered_frames if item[0] < click_perf]
        if before:
            return [before[-1]]
        return [buffered_frames[-1]]

    def check_disk_space_or_warn(self, min_minutes=2):
        """Preserve known low-space results even when another check fails."""
        try:
            output_folder = resolve_recording_output_folder(self.output_folder.get())
            output_folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=output_folder, prefix=".recording_write_test_"):
                pass
        except (OSError, ValueError, RuntimeError) as exc:
            gui_dispatch.report_error(self, "check_recording_output_folder", exc)
            messagebox.showerror(
                "Папка сохранения недоступна",
                "Не удалось записать файл в выбранную папку. Выберите доступную папку в настройках «Файл».",
                parent=self.root,
            )
            return False

        try:
            mbps = normalize_video_bitrate_mbps(self.video_bitrate_var.get(), default=16)
            audio_k = 192
            try:
                audio_k = int(re.sub(r"\D", "", self.audio_bitrate_var.get()) or "192")
            except Exception as exc:
                gui_dispatch.report_error(self, "disk_space_audio_bitrate", exc)
            bytes_per_min = (mbps * 1_000_000 + audio_k * 1000) / 8 * 60
            need = bytes_per_min * min_minutes
        except Exception as exc:
            gui_dispatch.report_error(self, "disk_space_estimate_failed", exc)
            return True

        unknown = []
        low_space = []
        targets = []
        try:
            targets.append(("временные сегменты", Path(self.get_recording_temp_root())))
        except Exception as exc:
            unknown.append("временные сегменты")
            self._preflight_diagnostic("disk_space_check_failed",
                                       {"target": "временные сегменты", "error": repr(exc)}, level="WARN")
        targets.append(("готовое видео", output_folder))
        checked_volumes = set()
        for label, folder in targets:
            try:
                folder.mkdir(parents=True, exist_ok=True)
                try:
                    volume_key = Path(folder.resolve(strict=False)).anchor.lower() or str(folder)
                except Exception:
                    volume_key = str(folder)
                if volume_key in checked_volumes:
                    continue
                free = shutil.disk_usage(folder).free
                checked_volumes.add(volume_key)
                if free < need:
                    low_space.append((label, folder, free))
            except Exception as exc:
                unknown.append(label)
                self._preflight_diagnostic("disk_space_check_failed",
                                           {"target": label, "path": str(folder), "error": repr(exc)}, level="WARN")

        if not low_space:
            return True  # Preserve fail-open for unknown capacity; do not claim a successful measurement.
        need_mb = int(need / (1024 * 1024))
        details = "\n".join(
            f"• {label}: {folder} — свободно ~{int(free / (1024 * 1024))} МБ"
            for label, folder, free in low_space
        )
        if unknown:
            details += "\nНе удалось проверить: " + ", ".join(unknown)
        return messagebox.askyesno(
            "Мало места на диске",
            f"Недостаточно места для записи:\n{details}\n\n"
            f"При битрейте ~{mbps} Мбит/с для {min_minutes} мин нужно минимум ~{need_mb} МБ.\n\n"
            "Всё равно начать запись?",
        )

    def run_start_countdown(self, seconds=3):
        """Own the countdown window until its final cleanup, even on cancellation."""
        def cancelled():
            if self._preflight_should_stop():
                self.cancel_start_requested = True
            return getattr(self, "cancel_start_requested", False)

        if cancelled():
            return
        try:
            if not self.countdown_enabled_var.get():
                return
        except Exception as exc:
            gui_dispatch.report_error(self, "countdown_enabled", exc)
            return
        if cancelled():
            return
        top = None
        try:
            top = tk.Toplevel(self.root)
            top.overrideredirect(True)
            top.attributes("-topmost", True)
            try:
                top.attributes("-alpha", 0.85)
            except Exception as exc:
                gui_dispatch.report_error(self, "countdown_alpha", exc)
            lbl = tk.Label(top, text=str(seconds), font=("Segoe UI", 110, "bold"), fg="white", bg="black")
            lbl.pack(padx=60, pady=30)
            top.update_idletasks()
            if cancelled():
                return
            sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
            w, h = top.winfo_width(), top.winfo_height()
            top.geometry(f"+{(sw - w) // 2}+{(sh - h) // 3}")
            for n in range(seconds, 0, -1):
                if cancelled():
                    return
                lbl.config(text=str(n))
                end = time.perf_counter() + 1.0
                while time.perf_counter() < end:
                    if cancelled():
                        return
                    top.update()
                    if cancelled():
                        return
                    time.sleep(0.02)
        except Exception as exc:
            gui_dispatch.report_error(self, "run_start_countdown", exc)
        finally:
            if top is not None:
                try:
                    top.destroy()
                except Exception as exc:
                    gui_dispatch.report_error(self, "countdown_destroy", exc)
                    # Hide a window whose native destruction is unconfirmed.
                    try:
                        top.withdraw()
                    except Exception as hide_exc:
                        gui_dispatch.report_error(self, "countdown_withdraw", hide_exc)

    def _sync_trial_timer(self, state):
        """One session, five active seconds. A paused or obsolete timer cannot stop a later capture."""
        session = vars(self).get("_trial_session")
        if not session or session != self.recording_session_id:
            return
        started = vars(self).get("_trial_tick")
        if state != "recording":
            if started is not None:
                self._trial_remaining = max(0.0, self._trial_remaining - (time.perf_counter() - started))
                self._trial_tick = None
                self.cancel_auto_stop()
            if state == "ready":
                self._trial_session = None
            return
        if started is not None or not self.is_recording or self.is_finalizing:
            return
        self.rec_indicator_var.set("● Проба 5 с")
        generation = self._auto_stop_generation
        if not self._auto_stop_delivery_allowed(generation):
            return
        self._trial_tick = time.perf_counter()
        try:
            self._auto_stop_after_id = self.root.after(
                max(1, round(1000 * self._trial_remaining)), lambda: self._auto_stop_trigger(generation))
        except (RuntimeError, tk.TclError, ValueError) as exc:
            self._trial_session = self._trial_tick = None
            self.status_var.set("Не удалось запустить таймер пробы. Останавливаю запись.")
            gui_dispatch.report_error(self, "trial_timer", exc)
            self.stop_recording()

    def schedule_auto_stop(self):
        self.cancel_auto_stop()
        request_time = vars(self).pop("_trial_start_perf", None)
        self._trial_session = None
        # An asynchronous preflight keeps the original click timestamp. A later
        # ordinary click always has its own timestamp even after a failed trial.
        if (vars(self).get("_trial_requesting") is True or
                request_time is not None and request_time is vars(self).get("recording_start_requested_perf")):
            self._trial_session = self._trial_result_session = self.recording_session_id
            self._trial_remaining = 5.0
            self._trial_tick = None
            self._sync_trial_timer("recording")
            return
        generation = self._auto_stop_generation
        if self._preflight_should_stop():
            return
        try:
            raw = str(self.auto_stop_minutes_var.get()).strip().replace(",", ".")
            minutes = float(raw or "0")
        except Exception as exc:
            gui_dispatch.report_error(self, "auto_stop_minutes", exc)
            return
        if not minutes > 0 or generation != self._auto_stop_generation or self._preflight_should_stop():
            return
        try:
            after_id = self.root.after(
                int(minutes * 60_000), lambda: self._auto_stop_trigger(generation)
            )
        except Exception as exc:
            gui_dispatch.report_error(self, "auto_stop_schedule", exc)
            return
        # A reentrant cancellation must not restore ownership of an old timer.
        if generation != self._auto_stop_generation or self._preflight_should_stop():
            try:
                self.root.after_cancel(after_id)
            except Exception as exc:
                gui_dispatch.report_error(self, "auto_stop_stale_schedule_cancel", exc)
            return
        self._auto_stop_after_id = after_id

    def cancel_auto_stop(self):
        self._auto_stop_generation = getattr(self, "_auto_stop_generation", 0) + 1
        self._pending_auto_stop_generation = None
        after_id = getattr(self, "_auto_stop_after_id", None)
        self._auto_stop_after_id = None
        if after_id:
            try:
                self.root.after_cancel(after_id)
            except Exception as exc:
                gui_dispatch.report_error(self, "auto_stop_cancel", exc)

    def _auto_stop_delivery_allowed(self, generation):
        return (generation == getattr(self, "_auto_stop_generation", 0)
                and self.is_recording and not self.is_finalizing
                and not self._preflight_should_stop())

    def _deliver_auto_stop(self, generation):
        if not self._auto_stop_delivery_allowed(generation):
            return False
        if getattr(self, "is_pause_transitioning", False):
            self._pending_auto_stop_generation = generation
            return False
        try:
            self.status_var.set("Авто-остановка по таймеру.")
        except Exception as exc:
            gui_dispatch.report_error(self, "auto_stop_status", exc)
        # Tk variable traces may synchronously cancel or start a transition.
        if not self._auto_stop_delivery_allowed(generation):
            return False
        if getattr(self, "is_pause_transitioning", False):
            self._pending_auto_stop_generation = generation
            return False
        self.stop_recording()
        return True

    def _auto_stop_trigger(self, generation=None):
        current = getattr(self, "_auto_stop_generation", 0)
        if generation is not None and generation != current:
            return
        if getattr(self, "_auto_stop_after_id", None) is None:
            return
        # Consume the scheduled owner before status traces or stop callbacks.
        self._auto_stop_after_id = None
        # A failed save can restore "recording". It must not re-arm an expired trial.
        if vars(self).get("_trial_session"):
            self._trial_session = self._trial_tick = None
        self._deliver_auto_stop(current)

    def finish_pending_auto_stop(self):
        generation = getattr(self, "_pending_auto_stop_generation", None)
        if generation is None:
            return False
        if not self._auto_stop_delivery_allowed(generation):
            self._pending_auto_stop_generation = None
            return False
        if getattr(self, "is_pause_transitioning", False):
            return False
        self._pending_auto_stop_generation = None
        return self._deliver_auto_stop(generation)


