from ..shared import *
from .. import diagnostic_reports
from .. import diagnostic_views
from .. import diagnostic_analysis
from .. import diagnostic_rules


class SmoothnessDiagnosticsMixin:
    def collect_smoothness_environment_snapshot(self):
        """Одноразовый снимок окружения, влияющего на плавность записи."""
        snapshot = {
            "collected_at": datetime.now().isoformat(timespec="milliseconds"),
            "cpu_logical_count": os.cpu_count(),
            "monitor_count": detect_monitor_count(),
            "primary_refresh_hz": detect_primary_refresh_hz(),
            "capture_region": getattr(self, "capture_region", None),
            "psutil_available": PSUTIL_AVAILABLE,
        }
        try:
            snapshot["monitor_rects"] = self.get_monitor_rects()
            snapshot["virtual_screen_rect"] = self.get_virtual_screen_rect()
            snapshot["ddagrab_selected_monitor_rect"] = self.get_selected_monitor_rect_for_ddagrab()
        except Exception as exc:
            snapshot["monitor_geometry_error"] = repr(exc)
        try:
            if os.name == "nt":
                user32 = ctypes.windll.user32
                try:
                    snapshot["system_dpi"] = int(user32.GetDpiForSystem())
                except Exception:
                    pass
                snapshot["remote_session"] = bool(user32.GetSystemMetrics(0x1000))
        except Exception:
            pass
        return snapshot

    def complete_smoothness_environment_snapshot(self, snapshot, output_root):
        """Медленные системные запросы. Все данные Tk уже сняты в GUI."""
        if PSUTIL_AVAILABLE:
            try:
                vm = psutil.virtual_memory()
                snapshot["memory"] = {
                    "total_bytes": int(vm.total),
                    "available_bytes": int(vm.available),
                    "percent": vm.percent,
                }
            except Exception:
                pass
            try:
                snapshot["cpu_frequency"] = self._safe_log_value(psutil.cpu_freq())
            except Exception:
                pass
            try:
                proc = psutil.Process(os.getpid())
                snapshot["python_process_priority"] = proc.nice()
            except Exception:
                pass
        try:
            usage = shutil.disk_usage(output_root)
            snapshot["output_disk"] = {
                "path": str(output_root),
                "free_bytes": int(usage.free),
                "used_bytes": int(usage.used),
                "total_bytes": int(usage.total),
            }
        except Exception as exc:
            snapshot["output_disk_error"] = repr(exc)

        def version_line(executable):
            try:
                result = self._run_owned_process(
                    [str(executable), "-version"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=4,
                    creationflags=self.creation_flags(),
                    cwd=self.subprocess_cwd(),
                )
                lines = (result.stdout or result.stderr or "").splitlines()
                return {
                    "returncode": result.returncode,
                    "first_lines": lines[:8],
                }
            except Exception as exc:
                return {"error": repr(exc)}

        snapshot["ffmpeg_version"] = version_line(self.ffmpeg_path)
        ffprobe = self.get_ffprobe_path()
        snapshot["ffprobe_version"] = version_line(ffprobe) if ffprobe else {"available": False}
        snapshot["nvidia_gpu_start"] = self._nvidia_smi_snapshot()

        if os.name == "nt":
            try:
                power = self._run_owned_process(
                    ["powercfg", "/getactivescheme"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=4,
                    creationflags=self.creation_flags(),
                    cwd=self.subprocess_cwd(),
                )
                snapshot["windows_active_power_plan"] = {
                    "returncode": power.returncode,
                    "stdout": (power.stdout or "").strip(),
                    "stderr": (power.stderr or "").strip(),
                }
            except Exception as exc:
                snapshot["windows_active_power_plan"] = {"error": repr(exc)}
            try:
                import winreg
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers",
                ) as key:
                    try:
                        value, value_type = winreg.QueryValueEx(key, "HwSchMode")
                        snapshot["windows_hardware_accelerated_gpu_scheduling"] = {
                            "registry_value": value,
                            "registry_type": value_type,
                            "interpretation": {
                                1: "forced_off",
                                2: "forced_on",
                            }.get(value, "system_default_or_unknown"),
                        }
                    except FileNotFoundError:
                        snapshot["windows_hardware_accelerated_gpu_scheduling"] = {
                            "registry_value": None,
                            "interpretation": "system_default",
                        }
            except Exception as exc:
                snapshot["windows_hardware_accelerated_gpu_scheduling"] = {"error": repr(exc)}
        return snapshot

    def _append_specialized_jsonl(self, path, payload, max_bytes=12_000_000):
        """Пишет одну JSON-строку без падения записи при ошибке диска/лога."""
        try:
            if not path:
                return
            safe_payload = self._safe_log_value(payload, max_text=20000)
            line = json.dumps(safe_payload, ensure_ascii=False, separators=(",", ":")) + "\n"
            self.append_limited_text_file(path, line, max_bytes=max_bytes)
        except Exception:
            pass

    @staticmethod
    def _progress_number(value, integer=False):
        try:
            raw = str(value or "").strip()
            if not raw or raw.upper() == "N/A":
                return None
            if raw.endswith("x"):
                raw = raw[:-1]
            return int(float(raw)) if integer else float(raw)
        except Exception:
            return None

    def start_ffmpeg_progress_reader(self, process, segment_path, capture_backend, process_launch_perf):
        """Читает `-progress pipe:1` и сохраняет временной ряд FFmpeg.

        Это главный лог для рывков: он показывает, в какую секунду просели fps или
        speed, перестал расти out_time, появились dup/drop либо FFmpeg долго не
        получал новый кадр. Чтение идёт в отдельном daemon-потоке и не блокирует GUI.
        """
        if process is None or getattr(process, "stdout", None) is None:
            return

        with self.recording_progress_lock:
            reader_token = object()
            self._active_ffmpeg_progress_token = reader_token
            session_id = self.recording_session_id
            segment_index = self.segment_index
            progress_path = self.session_ffmpeg_progress_path
            record_button_perf = self.recording_start_requested_perf
            effective_fps = self.recording_effective_fps
        events_path = (getattr(self, "session_events_path", None)
                       if getattr(self, "_session_log_accepts_live_events", False)
                       and self.should_write_problem_logs() else None)
        diagnostic_started_perf = getattr(self, "diagnostic_started_perf", process_launch_perf)

        def log_reader_event(event, data):
            # Frozen destination and identity; disk I/O must not hold the state lock.
            self._append_specialized_jsonl(events_path, {
                "time": datetime.now().isoformat(timespec="milliseconds"),
                "uptime_sec": round(time.perf_counter() - diagnostic_started_perf, 3),
                "level": "INFO", "event": event,
                "thread": threading.current_thread().name,
                "recording_session_id": session_id, "data": data,
            })

        def worker():
            current = {}
            first_sample_for_process = True
            progress_origin = None
            last_file_write_perf = 0.0
            last_sample_perf = 0.0
            last_written_dup = None
            last_written_drop = None
            anomaly_detail_until = 0.0
            try:
                while True:
                    raw = process.stdout.readline()
                    if not raw:
                        break
                    try:
                        line = raw.decode("utf-8", errors="replace").strip()
                    except Exception:
                        line = str(raw).strip()
                    if not line or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    current[key.strip()] = value.strip()
                    if key.strip() != "progress":
                        continue

                    now_perf = time.perf_counter()
                    frame = self._progress_number(current.get("frame"), integer=True)
                    out_time_us = self._progress_number(current.get("out_time_us"), integer=True)
                    out_time_ms = self._progress_number(current.get("out_time_ms"), integer=True)
                    out_time_seconds = None
                    if out_time_us is not None:
                        out_time_seconds = out_time_us / 1_000_000.0
                    elif out_time_ms is not None:
                        # В разных сборках FFmpeg out_time_ms фактически хранит микросекунды.
                        out_time_seconds = out_time_ms / 1_000_000.0
                    sample = {
                        "event": "ffmpeg_progress",
                        "wall_time": datetime.now().isoformat(timespec="milliseconds"),
                        "perf_counter": round(now_perf, 6),
                        "elapsed_from_record_button_seconds": round(
                            now_perf - float(record_button_perf or now_perf), 6
                        ),
                        "elapsed_from_ffmpeg_launch_seconds": round(now_perf - process_launch_perf, 6),
                        "recording_session_id": session_id,
                        "segment_index": segment_index,
                        "segment_path": str(segment_path),
                        "capture_backend": capture_backend,
                        "ffmpeg_pid": getattr(process, "pid", None),
                        "frame": frame,
                        "fps": self._progress_number(current.get("fps")),
                        "stream_0_0_q": self._progress_number(current.get("stream_0_0_q")),
                        "bitrate_text": current.get("bitrate"),
                        "total_size_bytes": self._progress_number(current.get("total_size"), integer=True),
                        "out_time_seconds": round(out_time_seconds, 6) if out_time_seconds is not None else None,
                        "out_time_text": current.get("out_time"),
                        "dup_frames": self._progress_number(current.get("dup_frames"), integer=True),
                        "drop_frames": self._progress_number(current.get("drop_frames"), integer=True),
                        "speed": self._progress_number(current.get("speed")),
                        "progress": current.get("progress"),
                    }
                    if out_time_seconds is not None:
                        if progress_origin is None:
                            progress_origin = now_perf - out_time_seconds
                        sample["progress_lag_seconds"] = round(
                            max(0.0, now_perf - out_time_seconds - progress_origin), 6)
                    first_frame_payload = None
                    with self.recording_progress_lock:
                        if getattr(self, "_active_ffmpeg_progress_token", None) is not reader_token:
                            # Keep draining the old pipe, but never credit it to a new segment.
                            current = {}
                            continue
                        # Use every update for the watchdog but retain the previous
                        # sampling budget on long recordings. Preserve start anchors.
                        keep_sample = (first_sample_for_process or now_perf - process_launch_perf <= 6.0
                                       or now_perf - last_sample_perf >= 0.45
                                       or current.get("progress") == "end"
                                       or sample["dup_frames"] != self.recording_progress_latest.get("dup_frames")
                                       or sample["drop_frames"] != self.recording_progress_latest.get("drop_frames"))
                        if keep_sample:
                            self.recording_progress_samples.append(sample)
                            last_sample_perf = now_perf
                        # Ограничиваем RAM, сам JSONL остаётся полным до файлового лимита.
                        if len(self.recording_progress_samples) > 30000:
                            del self.recording_progress_samples[:5000]
                        self.recording_progress_latest = dict(sample)
                        if out_time_seconds is not None:
                            try:
                                self.current_segment_media_seconds = max(
                                    float(self.current_segment_media_seconds or 0.0),
                                    max(0.0, float(out_time_seconds)),
                                )
                                self.current_segment_last_progress_perf = now_perf
                            except Exception:
                                pass

                        if frame is not None and frame > 0:
                            previous_frame = self.current_segment_last_video_frame_value
                            if previous_frame is None or int(frame) > int(previous_frame):
                                self.current_segment_last_video_frame_value = int(frame)
                                self.current_segment_last_video_frame_advance_perf = now_perf
                                if out_time_seconds is not None:
                                    self.current_segment_last_video_frame_out_time_seconds = max(
                                        0.0,
                                        float(out_time_seconds),
                                    )
                        if frame is not None and frame > 0:
                            # `-progress` приходит периодически, поэтому момент чтения
                            # первой строки позже первого кадра. Оцениваем реальный
                            # старт как now - уже накопленный out_time. Это устраняет
                            # ложные ошибки 16.0 сек wall-clock против 14.7 сек файла.
                            elapsed_video = out_time_seconds
                            if elapsed_video is None:
                                try:
                                    elapsed_video = frame / float(effective_fps or 60)
                                except Exception:
                                    elapsed_video = 0.0
                            try:
                                elapsed_video = max(0.0, float(elapsed_video or 0.0))
                            except Exception:
                                elapsed_video = 0.0
                            estimated_capture_start_perf = max(
                                process_launch_perf,
                                now_perf - elapsed_video,
                            )
                            if self.recording_first_frame_perf is None:
                                self.recording_first_frame_perf = estimated_capture_start_perf
                            self.recording_last_frame_perf = now_perf
                            if self.segment_capture_started_perf is None:
                                self.segment_capture_started_perf = estimated_capture_start_perf
                                self.segment_first_progress_out_time = out_time_seconds
                                first_frame_payload = {
                                    "segment_path": str(segment_path),
                                    "segment_index": segment_index,
                                    "ffmpeg_pid": getattr(process, "pid", None),
                                    "progress_observed_after_launch_seconds": round(now_perf - process_launch_perf, 6),
                                    "estimated_capture_start_after_launch_seconds": round(
                                        estimated_capture_start_perf - process_launch_perf, 6
                                    ),
                                    "estimated_capture_start_after_record_button_seconds": round(
                                        estimated_capture_start_perf - float(
                                            record_button_perf or estimated_capture_start_perf
                                        ), 6
                                    ),
                                    "frame": frame,
                                    "out_time_seconds": out_time_seconds,
                                }
                    if first_frame_payload is not None:
                        log_reader_event("ffmpeg_first_real_frame", first_frame_payload)
                    # В файл пишем адаптивно: старт и аномалии подробно, обычный
                    # устойчивый участок примерно раз в 2 секунды. В RAM оставляем
                    # исходные progress samples для итоговых агрегатов.
                    try:
                        elapsed_launch = float(sample.get("elapsed_from_ffmpeg_launch_seconds") or 0.0)
                        speed_value = sample.get("speed")
                        fps_value = sample.get("fps")
                        dup_value = int(sample.get("dup_frames") or 0)
                        drop_value = int(sample.get("drop_frames") or 0)
                        target_value = float(effective_fps or 0.0)
                        counter_changed = (
                            (last_written_dup is not None and dup_value != last_written_dup)
                            or (last_written_drop is not None and drop_value != last_written_drop)
                        )
                        anomaly = bool(
                            (speed_value is not None and float(speed_value) < 0.95)
                            or (target_value and fps_value is not None and elapsed_launch > 2.0 and float(fps_value) < target_value * 0.90)
                            or counter_changed
                        )
                        if anomaly:
                            anomaly_detail_until = max(anomaly_detail_until, now_perf + 10.0)
                        should_write_file = bool(
                            first_sample_for_process
                            or current.get("progress") == "end"
                            or counter_changed
                            or ((elapsed_launch <= 10.0 or anomaly or now_perf <= anomaly_detail_until)
                                and now_perf - last_file_write_perf >= 0.45)
                            or now_perf - last_file_write_perf >= 2.0
                        )
                    except Exception:
                        should_write_file = True
                        dup_value = sample.get("dup_frames")
                        drop_value = sample.get("drop_frames")
                    if should_write_file:
                        self._append_specialized_jsonl(progress_path, sample)
                        last_file_write_perf = now_perf
                        last_written_dup = dup_value
                        last_written_drop = drop_value
                    if first_sample_for_process:
                        first_sample_for_process = False
                        log_reader_event("ffmpeg_progress_started", sample)
                    current = {}
            except Exception as exc:
                self.log_exception("ffmpeg_progress_reader", exc)
            finally:
                end_payload = {
                    "event": "ffmpeg_progress_reader_finished",
                    "wall_time": datetime.now().isoformat(timespec="milliseconds"),
                    "segment_path": str(segment_path),
                    "ffmpeg_pid": getattr(process, "pid", None),
                    "returncode": process.poll(),
                }
                end_payload.update(recording_session_id=session_id, segment_index=segment_index)
                try:
                    self._append_specialized_jsonl(progress_path, end_payload)
                finally:
                    process.stdout.close()

        thread = threading.Thread(
            target=worker,
            name=f"ffmpeg_progress_reader_{getattr(process, 'pid', 'unknown')}",
            daemon=True,
        )
        self.recording_progress_threads.append(thread)
        thread.start()

    def _get_psutil_process(self, pid):
        if not PSUTIL_AVAILABLE or not pid:
            return None
        try:
            pid = int(pid)
            proc = self._psutil_processes.get(pid)
            if proc is None or not proc.is_running():
                proc = psutil.Process(pid)
                try:
                    proc.cpu_percent(None)
                except Exception:
                    pass
                self._psutil_processes[pid] = proc
            return proc
        except Exception:
            return None

    def _process_metrics(self, pid):
        proc = self._get_psutil_process(pid)
        if proc is None:
            return {"pid": pid, "available": False}
        result = {"pid": pid, "available": True}
        try:
            result["cpu_percent"] = proc.cpu_percent(None)
        except Exception:
            result["cpu_percent"] = None
        try:
            mem = proc.memory_info()
            result.update({
                "rss_bytes": int(mem.rss),
                "vms_bytes": int(mem.vms),
            })
        except Exception:
            pass
        try:
            io_data = proc.io_counters()
            result.update({
                "read_bytes_total": int(io_data.read_bytes),
                "write_bytes_total": int(io_data.write_bytes),
                "read_count_total": int(io_data.read_count),
                "write_count_total": int(io_data.write_count),
            })
        except Exception:
            pass
        try:
            result["thread_count"] = int(proc.num_threads())
        except Exception:
            pass
        try:
            result["status"] = proc.status()
        except Exception:
            pass
        return result

    def _nvidia_smi_snapshot(self):
        """Редкий GPU-снимок. Запускается не чаще раза в 15 секунд, чтобы диагностика не влияла на захват."""
        try:
            path = self._cached_nvidia_smi_path
            if path is None:
                path = shutil.which("nvidia-smi") or ""
                self._cached_nvidia_smi_path = path
            if not path:
                return None
            query = (
                "index,name,driver_version,pstate,utilization.gpu,utilization.memory,"
                "utilization.encoder,memory.used,memory.total,temperature.gpu,"
                "clocks.current.graphics,clocks.current.memory,power.draw,power.limit"
            )
            result = self._run_owned_process(
                [path, f"--query-gpu={query}", "--format=csv,noheader,nounits"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=2.5,
                creationflags=self.creation_flags(),
                cwd=self.subprocess_cwd(),
            )
            if result.returncode != 0:
                return {"available": False, "error": (result.stderr or "").strip()[:1000]}
            fields = [
                "index", "name", "driver_version", "pstate", "gpu_util_percent",
                "memory_controller_util_percent", "encoder_util_percent", "memory_used_mb",
                "memory_total_mb", "temperature_c", "graphics_clock_mhz", "memory_clock_mhz",
                "power_draw_w", "power_limit_w",
            ]
            gpus = []
            for line in (result.stdout or "").splitlines():
                values = [part.strip() for part in line.split(",")]
                item = {fields[i]: values[i] if i < len(values) else None for i in range(len(fields))}
                for key in (
                    "index", "gpu_util_percent", "memory_controller_util_percent",
                    "encoder_util_percent", "memory_used_mb", "memory_total_mb",
                    "temperature_c", "graphics_clock_mhz", "memory_clock_mhz",
                    "power_draw_w", "power_limit_w",
                ):
                    value = item.get(key)
                    try:
                        item[key] = float(value) if "." in str(value) else int(value)
                    except Exception:
                        pass
                gpus.append(item)
            return {"available": True, "gpus": gpus}
        except Exception as exc:
            return {"available": False, "error": repr(exc)}

    def _prime_cpu_process_attribution(self):
        """Сбрасывает окно attribution; тяжёлый обход процессов во время старта не выполняется."""
        self._performance_process_cpu_handles = {}
        self._performance_process_cpu_last_snapshot_perf = time.perf_counter()

    def _capture_high_cpu_process_attribution(
        self,
        system_cpu_percent,
        consecutive_high_samples,
        now_perf=None,
    ):
        """Редкий Windows PDH-снимок top CPU без чтения command line и без полного psutil-обхода."""
        if os.name != "nt":
            return {"status": "windows_pdh_unavailable_on_this_platform"}
        query = None
        capture_started = time.perf_counter()
        try:
            import win32pdh

            query = win32pdh.OpenQuery()
            add_counter = getattr(win32pdh, "AddEnglishCounter", win32pdh.AddCounter)
            cpu_counter = add_counter(query, r"\Process(*)\% Processor Time")
            pid_counter = add_counter(query, r"\Process(*)\ID Process")
            win32pdh.CollectQueryData(query)
            # PDH rate counter needs two samples. Wait runs only in the diagnostics
            # worker after sustained overload; GUI and FFmpeg threads are not blocked.
            stop_event = getattr(self, "recording_performance_stop_event", None)
            if stop_event is not None:
                stop_event.wait(0.25)
            else:
                time.sleep(0.25)
            win32pdh.CollectQueryData(query)
            cpu_values = dict(win32pdh.GetFormattedCounterArray(cpu_counter, win32pdh.PDH_FMT_DOUBLE))
            pid_values = dict(win32pdh.GetFormattedCounterArray(pid_counter, win32pdh.PDH_FMT_LONG))
            logical_cpu_count = int(psutil.cpu_count(logical=True) or 1) if PSUTIL_AVAILABLE else int(os.cpu_count() or 1)
            process_rows = []
            for instance_name, raw_cpu_percent in cpu_values.items():
                try:
                    if instance_name in {"_Total", "Idle"}:
                        continue
                    pid = int(pid_values.get(instance_name) or 0)
                    if pid <= 0:
                        continue
                    raw_cpu_percent = max(0.0, float(raw_cpu_percent or 0.0))
                    process_rows.append({
                        "pid": pid,
                        "name": str(instance_name)[:120],
                        "cpu_percent_one_logical_cpu_basis": round(raw_cpu_percent, 3),
                        "cpu_percent_of_machine_capacity": round(raw_cpu_percent / logical_cpu_count, 3),
                    })
                except Exception:
                    continue
            process_rows.sort(
                key=lambda item: float(item.get("cpu_percent_one_logical_cpu_basis") or 0.0),
                reverse=True,
            )
            top_processes = process_rows[:8]
            if PSUTIL_AVAILABLE:
                for item in top_processes:
                    try:
                        proc = psutil.Process(int(item["pid"]))
                        item["rss_bytes"] = int(proc.memory_info().rss)
                        item["status"] = str(proc.status())
                    except Exception:
                        item["rss_bytes"] = None
                        item["status"] = "unavailable_process_exited_or_access_denied"
            return {
                "status": "ok",
                "backend": "windows_pdh_wildcard_process_counters",
                "captured_at": datetime.now().isoformat(timespec="milliseconds"),
                "system_cpu_percent": round(float(system_cpu_percent), 3),
                "consecutive_samples_at_or_above_95_percent": int(consecutive_high_samples),
                "pdh_sampling_window_seconds": 0.25,
                "collection_elapsed_seconds": round(time.perf_counter() - capture_started, 3),
                "logical_cpu_count": logical_cpu_count,
                "visible_process_count": len(process_rows),
                "top_processes": top_processes,
                "privacy": "Сохраняются только имя instance, PID, CPU, RSS и status; command line и пользовательские данные не читаются.",
                "interpretation": (
                    "cpu_percent_one_logical_cpu_basis может быть выше 100 для многопоточного процесса; "
                    "для сопоставления с общей загрузкой используй cpu_percent_of_machine_capacity."
                ),
            }
        except Exception as exc:
            return {
                "status": "collection_failed",
                "backend": "windows_pdh_wildcard_process_counters",
                "error": repr(exc),
                "system_cpu_percent": system_cpu_percent,
                "collection_elapsed_seconds": round(time.perf_counter() - capture_started, 3),
            }
        finally:
            if query is not None:
                try:
                    win32pdh.CloseQuery(query)
                except Exception:
                    pass

    def collect_recording_performance_sample(self):
        now_perf = time.perf_counter()
        sample = {
            "event": "system_performance_sample",
            "wall_time": datetime.now().isoformat(timespec="milliseconds"),
            "perf_counter": round(now_perf, 6),
            "elapsed_from_record_button_seconds": round(
                now_perf - float(self.recording_start_requested_perf or now_perf), 6
            ),
            "recording_session_id": self.recording_session_id,
            "is_recording": bool(self.is_recording),
            "is_paused": bool(self.is_paused),
            "is_finalizing": bool(self.is_finalizing),
            "python_thread_count": threading.active_count(),
            "latest_ffmpeg_progress": dict(getattr(self, "recording_progress_latest", {}) or {}),
        }
        latest = sample["latest_ffmpeg_progress"]
        defer_probes = (not latest or latest.get("ffmpeg_pid") != self.recording_ffmpeg_pid
                        or (latest.get("progress_lag_seconds") or 0) >= 0.5
                        or now_perf - (latest.get("perf_counter") or now_perf) >= 1.5)
        if defer_probes:
            sample["optional_probes_deferred"] = True
        if PSUTIL_AVAILABLE:
            cpu_measurement_index = int(getattr(self, "_performance_cpu_measurement_count", 0) or 0)
            sample["system_cpu_measurement_warmup"] = cpu_measurement_index == 0
            self._performance_cpu_measurement_count = cpu_measurement_index + 1
            try:
                sample["system_cpu_percent"] = psutil.cpu_percent(None)
            except Exception:
                sample["system_cpu_percent"] = None
            try:
                sample["system_cpu_per_core_percent"] = [
                    float(value) for value in psutil.cpu_percent(None, percpu=True)
                ]
            except Exception:
                sample["system_cpu_per_core_percent"] = None
            try:
                vm = psutil.virtual_memory()
                sample["memory"] = {
                    "percent": vm.percent,
                    "available_bytes": int(vm.available),
                    "used_bytes": int(vm.used),
                    "total_bytes": int(vm.total),
                }
                try:
                    swap = psutil.swap_memory()
                    sample["swap"] = {
                        "percent": float(swap.percent),
                        "used_bytes": int(swap.used),
                        "free_bytes": int(swap.free),
                        "total_bytes": int(swap.total),
                        "sin_bytes_total": int(getattr(swap, "sin", 0) or 0),
                        "sout_bytes_total": int(getattr(swap, "sout", 0) or 0),
                    }
                except Exception:
                    pass
            except Exception:
                pass
            try:
                disk = psutil.disk_io_counters()
                if disk:
                    sample["disk_io_total"] = {
                        "read_bytes": int(disk.read_bytes),
                        "write_bytes": int(disk.write_bytes),
                        "read_count": int(disk.read_count),
                        "write_count": int(disk.write_count),
                        "read_time_ms": int(disk.read_time),
                        "write_time_ms": int(disk.write_time),
                    }
            except Exception:
                pass
            sample["python_process"] = self._process_metrics(os.getpid())
            sample["ffmpeg_process"] = self._process_metrics(self.recording_ffmpeg_pid)
            try:
                cpu_value = sample.get("system_cpu_percent")
                if sample.get("system_cpu_measurement_warmup") or cpu_value is None:
                    self._performance_high_cpu_consecutive = 0
                elif float(cpu_value) >= 95.0:
                    self._performance_high_cpu_consecutive = int(
                        getattr(self, "_performance_high_cpu_consecutive", 0) or 0
                    ) + 1
                else:
                    self._performance_high_cpu_consecutive = 0
                consecutive = int(getattr(self, "_performance_high_cpu_consecutive", 0) or 0)
                snapshot_count = int(getattr(self, "_performance_high_cpu_snapshot_count", 0) or 0)
                last_snapshot_perf = float(
                    getattr(self, "_performance_high_cpu_last_snapshot_perf", 0.0) or 0.0
                )
                if (
                    not defer_probes and consecutive >= 5
                    and snapshot_count < 3
                    and now_perf - last_snapshot_perf >= 20.0
                ):
                    sample["high_cpu_process_attribution"] = self._capture_high_cpu_process_attribution(
                        cpu_value,
                        consecutive,
                        now_perf=now_perf,
                    )
                    self._performance_high_cpu_snapshot_count = snapshot_count + 1
                    self._performance_high_cpu_last_snapshot_perf = now_perf
            except Exception as exc:
                sample["high_cpu_process_attribution"] = {
                    "status": "collection_failed",
                    "error": repr(exc),
                }
        else:
            sample["psutil_available"] = False

        try:
            output_root = Path(self.recording_output_folder_snapshot or os.getcwd())
            usage = shutil.disk_usage(output_root)
            sample["output_disk"] = {
                "path": str(output_root),
                "free_bytes": int(usage.free),
                "used_bytes": int(usage.used),
                "total_bytes": int(usage.total),
            }
        except Exception:
            pass

        if not defer_probes and now_perf - float(self._last_gpu_sample_perf or 0.0) >= 15.0:
            self._last_gpu_sample_perf = now_perf
            sample["nvidia_gpu"] = self._nvidia_smi_snapshot()
        return sample

    def start_recording_performance_sampler(self):
        if not self.should_write_problem_logs():
            return
        thread = getattr(self, "recording_performance_thread", None)
        if thread is not None and thread.is_alive():
            return
        self.recording_performance_stop_event.clear()

        def worker():
            detailed_until = 0.0
            try:
                if PSUTIL_AVAILABLE:
                    try:
                        psutil.cpu_percent(None)
                        psutil.cpu_percent(None, percpu=True)
                    except Exception:
                        pass
                    self._prime_cpu_process_attribution()
                while not self.recording_performance_stop_event.is_set():
                    started = time.perf_counter()
                    sample = self.collect_recording_performance_sample()
                    with self.recording_performance_lock:
                        self.recording_performance_samples.append(sample)
                        if len(self.recording_performance_samples) > 20000:
                            del self.recording_performance_samples[:3000]
                    self._append_specialized_jsonl(self.session_performance_path, sample)
                    # Первые 10 секунд и периоды высокой нагрузки — раз в секунду.
                    # В нормальном состоянии достаточно одного sample раз в 3 сек.
                    try:
                        elapsed = float(sample.get("elapsed_from_record_button_seconds") or 0.0)
                        cpu = float(sample.get("system_cpu_percent") or 0.0)
                        memory = float(((sample.get("memory") or {}).get("percent")) or 0.0)
                        speed = (sample.get("latest_ffmpeg_progress") or {}).get("speed")
                        anomalous = bool(
                            cpu >= 90.0
                            or memory >= 90.0
                            or (speed is not None and float(speed) < 0.95)
                        )
                        if anomalous:
                            detailed_until = max(detailed_until, started + 10.0)
                        interval = 1.0 if elapsed <= 10.0 or started <= detailed_until else 3.0
                    except Exception:
                        interval = 2.0
                    wait_time = max(0.1, interval - (time.perf_counter() - started))
                    self.recording_performance_stop_event.wait(wait_time)
            except Exception as exc:
                self.log_exception("recording_performance_sampler", exc)

        self.recording_performance_thread = threading.Thread(
            target=worker,
            name="recording_performance_sampler",
            daemon=True,
        )
        self.recording_performance_thread.start()

    def stop_recording_performance_sampler(self):
        try:
            self.recording_performance_stop_event.set()
        except Exception:
            pass
        thread = getattr(self, "recording_performance_thread", None)
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            try:
                thread.join(timeout=2.0)
            except Exception:
                pass
        self.recording_performance_thread = None
        for thread in list(getattr(self, "recording_progress_threads", []) or []):
            try:
                if thread.is_alive() and thread is not threading.current_thread():
                    thread.join(timeout=0.3)
            except Exception:
                pass

    @staticmethod
    def _numeric_values(items, key):
        values = []
        for item in items or []:
            try:
                value = item.get(key)
                if value is not None:
                    values.append(float(value))
            except Exception:
                pass
        return values

    def summarize_ffmpeg_progress(self):
        with self.recording_progress_lock:
            samples = list(self.recording_progress_samples)
        if not samples:
            return {"sample_count": 0, "status": "no_progress_samples"}

        fps_values = self._numeric_values(samples, "fps")
        speed_values = self._numeric_values(samples, "speed")
        steady_speed_values = []
        target_fps = float(self.recording_effective_fps or 0) or None
        stalls = []
        low_speed_samples = []
        low_fps_samples = []
        cadence_counter_changes = []
        per_process = {}
        previous = None

        for sample in samples:
            pid_key = (sample.get("ffmpeg_pid"), sample.get("segment_index"), sample.get("segment_path"))
            proc = per_process.setdefault(pid_key, {
                "ffmpeg_pid": sample.get("ffmpeg_pid"),
                "segment_path": sample.get("segment_path"),
                "capture_backend": sample.get("capture_backend"),
                "sample_count": 0,
                "first_sample": sample,
                "last_sample": sample,
                "max_dup_frames": 0,
                "max_drop_frames": 0,
            })
            proc["sample_count"] += 1
            proc["last_sample"] = sample
            first = proc["first_sample"]
            if all(row.get(k) is not None for row in (sample, first)
                   for k in ("perf_counter", "out_time_seconds")):
                elapsed = sample["perf_counter"] - first["perf_counter"]
                progress = sample["out_time_seconds"] - first["out_time_seconds"]
                lag = round(max(0.0, elapsed - progress), 6)
                proc["end_progress_lag_seconds"] = lag
                proc["max_progress_lag_seconds"] = max(lag, proc.get("max_progress_lag_seconds", 0))
            try:
                proc["max_dup_frames"] = max(proc["max_dup_frames"], int(sample.get("dup_frames") or 0))
                proc["max_drop_frames"] = max(proc["max_drop_frames"], int(sample.get("drop_frames") or 0))
            except Exception:
                pass

            try:
                speed = sample.get("speed")
                elapsed_for_speed = float(sample.get("elapsed_from_ffmpeg_launch_seconds") or 0.0)
                if speed is not None and elapsed_for_speed >= 3.0:
                    steady_speed_values.append(float(speed))
                if speed is not None and float(speed) < 0.95:
                    low_speed_samples.append({
                        "wall_time": sample.get("wall_time"),
                        "video_time_seconds": sample.get("out_time_seconds"),
                        "ffmpeg_pid": sample.get("ffmpeg_pid"),
                        "frame": sample.get("frame"),
                        "fps": sample.get("fps"),
                        "speed": speed,
                    })
            except Exception:
                pass
            try:
                fps = sample.get("fps")
                elapsed = float(sample.get("elapsed_from_ffmpeg_launch_seconds") or 0)
                if target_fps and elapsed > 2.0 and fps is not None and float(fps) < target_fps * 0.90:
                    low_fps_samples.append({
                        "wall_time": sample.get("wall_time"),
                        "video_time_seconds": sample.get("out_time_seconds"),
                        "ffmpeg_pid": sample.get("ffmpeg_pid"),
                        "frame": sample.get("frame"),
                        "fps": fps,
                        "target_fps": target_fps,
                        "speed": sample.get("speed"),
                    })
            except Exception:
                pass

            same_process_as_previous = (
                previous is not None
                and previous.get("ffmpeg_pid") == sample.get("ffmpeg_pid")
                and previous.get("segment_path") == sample.get("segment_path")
                and previous.get("segment_index") == sample.get("segment_index")
            )
            if same_process_as_previous:
                try:
                    wall_delta = float(sample["perf_counter"]) - float(previous["perf_counter"])
                    out_now = sample.get("out_time_seconds")
                    out_prev = previous.get("out_time_seconds")
                    frame_now = sample.get("frame")
                    frame_prev = previous.get("frame")
                    out_delta = None if out_now is None or out_prev is None else float(out_now) - float(out_prev)
                    frame_delta = None if frame_now is None or frame_prev is None else int(frame_now) - int(frame_prev)
                    if wall_delta >= 0.35 and (
                        (out_delta is not None and out_delta < wall_delta * 0.45)
                        or (frame_delta is not None and frame_delta <= 1)
                    ):
                        stalls.append({
                            "wall_time": sample.get("wall_time"),
                            "video_time_seconds": out_now,
                            "ffmpeg_pid": sample.get("ffmpeg_pid"),
                            "wall_delta_seconds": round(wall_delta, 4),
                            "out_time_delta_seconds": round(out_delta, 4) if out_delta is not None else None,
                            "frame_delta": frame_delta,
                            "fps": sample.get("fps"),
                            "speed": sample.get("speed"),
                            "dup_frames": sample.get("dup_frames"),
                            "drop_frames": sample.get("drop_frames"),
                        })
                    dup_delta = int(sample.get("dup_frames") or 0) - int(previous.get("dup_frames") or 0)
                    drop_delta = int(sample.get("drop_frames") or 0) - int(previous.get("drop_frames") or 0)
                    if dup_delta > 0 or drop_delta > 0:
                        cadence_counter_changes.append({
                            "wall_time": sample.get("wall_time"),
                            "video_time_seconds": sample.get("out_time_seconds"),
                            "ffmpeg_pid": sample.get("ffmpeg_pid"),
                            "dup_delta": dup_delta,
                            "drop_delta": drop_delta,
                            "dup_total": sample.get("dup_frames"),
                            "drop_total": sample.get("drop_frames"),
                            "fps": sample.get("fps"),
                            "speed": sample.get("speed"),
                        })
                except Exception:
                    pass
            previous = sample

        process_summaries = list(per_process.values())
        total_dup = sum(int(item.get("max_dup_frames") or 0) for item in process_summaries)
        total_drop = sum(int(item.get("max_drop_frames") or 0) for item in process_summaries)
        last = samples[-1]
        frame_values = self._numeric_values(samples, "frame")
        out_times = self._numeric_values(samples, "out_time_seconds")
        return {
            "sample_count": len(samples),
            "process_count": len(process_summaries),
            "per_process": process_summaries,
            "first_sample": samples[0],
            "last_sample": last,
            "fps_min": min(fps_values) if fps_values else None,
            "fps_max": max(fps_values) if fps_values else None,
            "fps_mean": statistics.fmean(fps_values) if fps_values else None,
            "fps_median": statistics.median(fps_values) if fps_values else None,
            "speed_min": min(speed_values) if speed_values else None,
            "speed_max": max(speed_values) if speed_values else None,
            "speed_mean": statistics.fmean(speed_values) if speed_values else None,
            "speed_median": statistics.median(speed_values) if speed_values else None,
            "steady_speed_min_after_3s": min(steady_speed_values) if steady_speed_values else None,
            "steady_speed_mean_after_3s": statistics.fmean(steady_speed_values) if steady_speed_values else None,
            "steady_speed_median_after_3s": statistics.median(steady_speed_values) if steady_speed_values else None,
            "last_frame_value_seen": int(frame_values[-1]) if frame_values else None,
            "last_out_time_value_seen_seconds": out_times[-1] if out_times else None,
            "total_dup_frames_across_segments": total_dup,
            "total_drop_frames_across_segments": total_drop,
            "cadence_counter_change_events_count": len(cadence_counter_changes),
            "cadence_counter_change_events_first_200": cadence_counter_changes[:200],
            "possible_progress_stalls_count": len(stalls),
            "unchanged_frame_intervals": sum(row["frame_delta"] == 0 for row in stalls),
            "slower_but_advancing_intervals": sum((row["frame_delta"] or 0) > 0 for row in stalls),
            "possible_progress_stalls_first_200": stalls[:200],
            "speed_below_0_95_count": len(low_speed_samples),
            "speed_below_0_95_first_200": low_speed_samples[:200],
            "fps_below_90_percent_of_target_count": len(low_fps_samples),
            "fps_below_90_percent_of_target_first_200": low_fps_samples[:200],
            "interpretation": (
                "Progress FFmpeg показывает способность обрабатывать поток в реальном времени. "
                "Он не доказывает, что источник ddagrab отдавал новое изображение на каждом кадре."
            ),
        }

    def summarize_capture_clock_alignment(self):
        """Сравнивает медиатаймлайн FFmpeg с монотонными часами по каждому сегменту.

        Это ключевая диагностика для длинных записей. Она исключает задержку запуска
        и завершения: сравниваются только первый и последний пригодные progress-сэмплы
        внутри одного FFmpeg-процесса. Результат не объявляет потерю кадров сам по
        себе, а показывает устойчивый дрейф, который надо сопоставлять с визуальным
        анализом и счётчиками dup/drop.
        """
        with self.recording_progress_lock:
            samples = list(self.recording_progress_samples)
        grouped = {}
        for sample in samples:
            try:
                if sample.get("frame") is None or sample.get("out_time_seconds") is None:
                    continue
                if sample.get("perf_counter") is None:
                    continue
                key = (str(sample.get("ffmpeg_pid")), str(sample.get("segment_path")))
                grouped.setdefault(key, []).append(sample)
            except Exception:
                pass

        segments = []
        total_wall_span = 0.0
        total_media_span = 0.0
        total_frame_span = 0
        for (_pid, _path), items in grouped.items():
            try:
                items.sort(key=lambda item: float(item.get("perf_counter") or 0.0))
                valid = [item for item in items if float(item.get("out_time_seconds") or 0.0) >= 0.0]
                if len(valid) < 2:
                    continue
                # Первый progress-сэмпл иногда содержит почти нулевой out_time и
                # сильнее зависит от старта. По возможности начинаем с >=0.5 сек.
                first = next(
                    (item for item in valid if float(item.get("out_time_seconds") or 0.0) >= 0.5),
                    valid[0],
                )
                last = valid[-1]
                wall_span = float(last.get("perf_counter")) - float(first.get("perf_counter"))
                media_span = float(last.get("out_time_seconds")) - float(first.get("out_time_seconds"))
                frame_span = int(last.get("frame") or 0) - int(first.get("frame") or 0)
                if wall_span <= 0.25 or media_span < 0:
                    continue
                media_to_wall_ratio = media_span / wall_span
                delivery_fps_wall = frame_span / wall_span if frame_span > 0 else None
                encoded_fps_media = frame_span / media_span if frame_span > 0 and media_span > 0 else None
                drift_percent = (1.0 - media_to_wall_ratio) * 100.0
                if wall_span < 5.0:
                    classification = "short_segment_insufficient_for_drift_conclusion"
                elif media_to_wall_ratio < 0.985:
                    classification = "media_timeline_lags_wall_clock"
                elif media_to_wall_ratio > 1.015:
                    classification = "media_timeline_leads_wall_clock"
                else:
                    classification = "media_and_wall_clocks_aligned"
                item = {
                    "ffmpeg_pid": first.get("ffmpeg_pid"),
                    "segment_path": first.get("segment_path"),
                    "capture_backend": first.get("capture_backend"),
                    "first_sample": first,
                    "last_sample": last,
                    "wall_span_seconds": round(wall_span, 6),
                    "media_span_seconds": round(media_span, 6),
                    "frame_span": frame_span,
                    "media_to_wall_ratio": round(media_to_wall_ratio, 6),
                    "timeline_lag_vs_wall_percent": round(drift_percent, 4),
                    "media_minus_wall_seconds": round(media_span - wall_span, 6),
                    "frame_delivery_fps_per_wall_second": round(delivery_fps_wall, 6) if delivery_fps_wall is not None else None,
                    "encoded_fps_per_media_second": round(encoded_fps_media, 6) if encoded_fps_media is not None else None,
                    "classification": classification,
                }
                segments.append(item)
                total_wall_span += wall_span
                total_media_span += media_span
                total_frame_span += max(0, frame_span)
            except Exception:
                continue

        aggregate_ratio = total_media_span / total_wall_span if total_wall_span > 0 else None
        aggregate = {
            "segment_count": len(segments),
            "total_wall_span_seconds": round(total_wall_span, 6) if segments else None,
            "total_media_span_seconds": round(total_media_span, 6) if segments else None,
            "total_frame_span": total_frame_span if segments else None,
            "media_to_wall_ratio": round(aggregate_ratio, 6) if aggregate_ratio is not None else None,
            "timeline_lag_vs_wall_percent": round((1.0 - aggregate_ratio) * 100.0, 4) if aggregate_ratio is not None else None,
            "frame_delivery_fps_per_wall_second": round(total_frame_span / total_wall_span, 6)
            if total_wall_span > 0 and total_frame_span > 0 else None,
            "encoded_fps_per_media_second": round(total_frame_span / total_media_span, 6)
            if total_media_span > 0 and total_frame_span > 0 else None,
        }
        if aggregate_ratio is None:
            status = "insufficient_progress_samples"
        elif aggregate_ratio < 0.985:
            status = "persistent_timeline_lag_detected"
        elif aggregate_ratio > 1.015:
            status = "persistent_timeline_lead_detected"
        else:
            status = "clocks_aligned"
        return {
            "status": status,
            "method": "first_to_last_ffmpeg_progress_samples_per_process",
            "aggregate": aggregate,
            "segments": segments,
            "media_counter_total_committed_seconds": round(float(self.recorded_seconds or 0.0), 6),
            "wall_counter_total_committed_seconds": round(float(self.recorded_wall_seconds or 0.0), 6),
            "interpretation": (
                "encoded_fps_per_media_second показывает FPS готового таймлайна; "
                "frame_delivery_fps_per_wall_second показывает число выходных кадров FFmpeg за секунду "
                "реального времени. В сборке ddagrab-wallclock-poll-v8 media_to_wall_ratio должен быть близок "
                "к 1.0: устойчивое отличие более 1.5% считается регрессией временной шкалы."
            ),
            "not_proof_by_itself": (
                "Дрейф часов не доказывает визуальные рывки. Проверять вместе с содержимым кадров, "
                "dup/drop, progress stalls и нагрузкой системы."
            ),
        }

    @staticmethod
    def summarize_resource_pressure(values, threshold=95.0):
        return diagnostic_rules.summarize_resource_pressure(values, threshold)

    @staticmethod
    def summarize_visual_diagnostic_coverage(frame_content_analysis):
        return diagnostic_rules.summarize_visual_diagnostic_coverage(frame_content_analysis)

    def summarize_performance_samples(self):
        with self.recording_performance_lock:
            samples = list(self.recording_performance_samples)
        if not samples:
            return {"sample_count": 0, "status": "no_performance_samples"}

        def nested_value(sample, path):
            value = sample
            for key in path:
                if not isinstance(value, dict):
                    return None
                value = value.get(key)
            return value

        def nested_values(path):
            result = []
            for sample in samples:
                try:
                    value = nested_value(sample, path)
                    if value is not None:
                        result.append(float(value))
                except Exception:
                    pass
            return result

        def stats(values):
            if not values:
                return None
            return {
                "min": min(values),
                "max": max(values),
                "mean": statistics.fmean(values),
                "median": statistics.median(values),
            }

        def peak_sample(path):
            best = None
            best_value = None
            for sample in samples:
                try:
                    value = nested_value(sample, path)
                    if value is None:
                        continue
                    value = float(value)
                    if best_value is None or value > best_value:
                        best_value = value
                        best = sample
                except Exception:
                    pass
            return {"value": best_value, "sample": best} if best is not None else None

        cpu = []
        cpu_warmup_samples_excluded = 0
        per_core_peak_percent = []
        for sample in samples:
            if sample.get("system_cpu_measurement_warmup"):
                cpu_warmup_samples_excluded += 1
                continue
            try:
                value = sample.get("system_cpu_percent")
                if value is not None:
                    cpu.append(float(value))
            except Exception:
                pass
            try:
                per_core = list(sample.get("system_cpu_per_core_percent") or [])
                while len(per_core_peak_percent) < len(per_core):
                    per_core_peak_percent.append(None)
                for index, value in enumerate(per_core):
                    value = float(value)
                    current = per_core_peak_percent[index]
                    per_core_peak_percent[index] = value if current is None else max(current, value)
            except Exception:
                pass
        ram = nested_values(["memory", "percent"])
        swap_percent = nested_values(["swap", "percent"])
        swap_used = nested_values(["swap", "used_bytes"])
        py_cpu = nested_values(["python_process", "cpu_percent"])
        ff_cpu = nested_values(["ffmpeg_process", "cpu_percent"])
        ff_rss = nested_values(["ffmpeg_process", "rss_bytes"])
        free_disk = nested_values(["output_disk", "free_bytes"])
        gpu_util = []
        encoder_util = []
        gpu_mem = []
        peak_gpu_sample = None
        peak_gpu_value = None
        peak_encoder_sample = None
        peak_encoder_value = None
        for sample in samples:
            try:
                gpu = sample.get("nvidia_gpu") or {}
                for item in gpu.get("gpus") or []:
                    if item.get("gpu_util_percent") is not None:
                        value = float(item["gpu_util_percent"])
                        gpu_util.append(value)
                        if peak_gpu_value is None or value > peak_gpu_value:
                            peak_gpu_value = value
                            peak_gpu_sample = {"sample": sample, "gpu": item}
                    if item.get("encoder_util_percent") is not None:
                        value = float(item["encoder_util_percent"])
                        encoder_util.append(value)
                        if peak_encoder_value is None or value > peak_encoder_value:
                            peak_encoder_value = value
                            peak_encoder_sample = {"sample": sample, "gpu": item}
                    if item.get("memory_used_mb") is not None:
                        gpu_mem.append(float(item["memory_used_mb"]))
            except Exception:
                pass

        disk_read_rates = []
        disk_write_rates = []
        ffmpeg_write_rates = []
        previous = None
        for sample in samples:
            if previous is not None:
                try:
                    dt = float(sample.get("perf_counter")) - float(previous.get("perf_counter"))
                except Exception:
                    dt = 0.0
                if dt > 0:
                    for path, target in (
                        (["disk_io_total", "read_bytes"], disk_read_rates),
                        (["disk_io_total", "write_bytes"], disk_write_rates),
                        (["ffmpeg_process", "write_bytes_total"], ffmpeg_write_rates),
                    ):
                        try:
                            current = nested_value(sample, path)
                            old = nested_value(previous, path)
                            if current is not None and old is not None:
                                rate = max(0.0, (float(current) - float(old)) / dt)
                                target.append({
                                    "bytes_per_second": rate,
                                    "wall_time": sample.get("wall_time"),
                                    "video_time_seconds": (sample.get("latest_ffmpeg_progress") or {}).get("out_time_seconds"),
                                    "sample": sample,
                                })
                        except Exception:
                            pass
            previous = sample

        peak_disk_read_rate = max(disk_read_rates, key=lambda x: x["bytes_per_second"]) if disk_read_rates else None
        peak_disk_rate = max(disk_write_rates, key=lambda x: x["bytes_per_second"]) if disk_write_rates else None
        peak_ffmpeg_rate = max(ffmpeg_write_rates, key=lambda x: x["bytes_per_second"]) if ffmpeg_write_rates else None
        cpu_pressure = self.summarize_resource_pressure(cpu, threshold=95.0)
        high_cpu_attribution_snapshots = [
            sample.get("high_cpu_process_attribution")
            for sample in samples
            if isinstance(sample.get("high_cpu_process_attribution"), dict)
        ][:3]
        swap_in_delta = None
        swap_out_delta = None
        try:
            first_sin = nested_value(samples[0], ["swap", "sin_bytes_total"])
            last_sin = nested_value(samples[-1], ["swap", "sin_bytes_total"])
            first_sout = nested_value(samples[0], ["swap", "sout_bytes_total"])
            last_sout = nested_value(samples[-1], ["swap", "sout_bytes_total"])
            if first_sin is not None and last_sin is not None:
                swap_in_delta = max(0, int(last_sin) - int(first_sin))
            if first_sout is not None and last_sout is not None:
                swap_out_delta = max(0, int(last_sout) - int(first_sout))
        except Exception:
            pass
        return {
            "sample_count": len(samples),
            "sampling_interval_strategy": "1s during first 10s/anomalies, 3s during steady recording",
            "cpu_measurement_warmup_samples_excluded": cpu_warmup_samples_excluded,
            "system_cpu_percent": stats(cpu),
            "system_cpu_pressure": cpu_pressure,
            "system_cpu_per_core_peak_percent": per_core_peak_percent,
            "high_cpu_process_attribution_snapshots": high_cpu_attribution_snapshots,
            "memory_percent": stats(ram),
            "swap_percent": stats(swap_percent),
            "swap_used_bytes": stats(swap_used),
            "swap_in_bytes_during_recording": swap_in_delta,
            "swap_out_bytes_during_recording": swap_out_delta,
            "python_cpu_percent": stats(py_cpu),
            "ffmpeg_cpu_percent": stats(ff_cpu),
            "ffmpeg_rss_bytes": stats(ff_rss),
            "nvidia_gpu_util_percent": stats(gpu_util),
            "nvidia_encoder_util_percent": stats(encoder_util),
            "nvidia_memory_used_mb": stats(gpu_mem),
            "minimum_output_disk_free_bytes": min(free_disk) if free_disk else None,
            "system_disk_read_bytes_per_second": stats([item["bytes_per_second"] for item in disk_read_rates]),
            "system_disk_write_bytes_per_second": stats([item["bytes_per_second"] for item in disk_write_rates]),
            "ffmpeg_write_bytes_per_second": stats([item["bytes_per_second"] for item in ffmpeg_write_rates]),
            "peak_system_cpu_sample": peak_sample(["system_cpu_percent"]),
            "peak_memory_sample": peak_sample(["memory", "percent"]),
            "peak_swap_sample": peak_sample(["swap", "percent"]),
            "peak_ffmpeg_cpu_sample": peak_sample(["ffmpeg_process", "cpu_percent"]),
            "peak_nvidia_gpu_sample": peak_gpu_sample,
            "peak_nvidia_encoder_sample": peak_encoder_sample,
            "peak_system_disk_read_rate": peak_disk_read_rate,
            "peak_system_disk_write_rate": peak_disk_rate,
            "peak_ffmpeg_write_rate": peak_ffmpeg_rate,
            "first_sample": samples[0],
            "last_sample": samples[-1],
        }

    @staticmethod
    def classify_visual_motion_window(update_indexes, transition_count, fps):
        return diagnostic_rules.classify_visual_motion_window(update_indexes, transition_count, fps)

    def analyze_visual_frame_cadence(
        self,
        path,
        max_frames=30000,
        cancel_event=None,
        frame_content_path=None,
        auto_stutter_path=None,
        effective_fps=None,
        timing_summary=None,
        update_shared_state=True,
    ):
        """Ищет визуальные замирания по разнице соседних декодированных кадров.

        Контейнер может иметь идеальные PTS, а изображение — повторяться. Поэтому
        после сохранения FFmpeg декодирует видео в очень маленькие grayscale-кадры
        160x90, а Python считает среднюю абсолютную разницу пикселей. Анализ запускается
        только после сохранения файла, в фоне, и отменяется при старте новой записи.
        """
        return diagnostic_analysis.analyze_visual_frame_cadence(self, path, max_frames, cancel_event, frame_content_path, auto_stutter_path, effective_fps, timing_summary, update_shared_state)

    @staticmethod
    def _visual_diagnostic_targets(frame_content_analysis, max_items=30):
        return diagnostic_views._visual_diagnostic_targets(frame_content_analysis, max_items)

    @staticmethod
    def _candidate_technical_correlation_signals(progress_near, performance_near, target_fps=None):
        return diagnostic_views._candidate_technical_correlation_signals(progress_near, performance_near, target_fps)

    def _automatic_evidence_around_candidates(self, frame_content_analysis):
        """Сопоставляет автоматические кандидаты с FFmpeg и нагрузкой системы."""
        candidates = self._visual_diagnostic_targets(frame_content_analysis, max_items=30)
        with self.recording_progress_lock:
            progress = list(self.recording_progress_samples)
        with self.recording_performance_lock:
            performance = list(self.recording_performance_samples)
        evidence = []
        for candidate in candidates:
            try:
                target = float(candidate.get("center_seconds_estimated"))
            except Exception:
                continue
            progress_near = []
            performance_near = []
            for sample in progress:
                try:
                    video_time = float(sample.get("out_time_seconds"))
                    delta = video_time - target
                    if abs(delta) <= 1.0:
                        item = {
                            key: sample.get(key)
                            for key in (
                                "wall_time", "out_time_seconds", "frame", "fps", "speed",
                                "dup_frames", "drop_frames", "progress", "elapsed_from_ffmpeg_launch_seconds"
                            )
                        }
                        item["seconds_from_candidate"] = round(delta, 6)
                        progress_near.append(item)
                except Exception:
                    pass
            for sample in performance:
                try:
                    latest = sample.get("latest_ffmpeg_progress") or {}
                    video_time = float(latest.get("out_time_seconds"))
                    delta = video_time - target
                    if abs(delta) <= 1.0:
                        gpu_samples = ((sample.get("nvidia_gpu") or {}).get("gpus") or [])
                        item = {
                            "wall_time": sample.get("wall_time"),
                            "seconds_from_candidate": round(delta, 6),
                            "system_cpu_percent": sample.get("system_cpu_percent"),
                            "memory_percent": (sample.get("memory") or {}).get("percent"),
                            "swap_percent": (sample.get("swap") or {}).get("percent"),
                            "swap_in_bytes_total": (sample.get("swap") or {}).get("sin_bytes_total"),
                            "swap_out_bytes_total": (sample.get("swap") or {}).get("sout_bytes_total"),
                            "ffmpeg_cpu_percent": (sample.get("ffmpeg_process") or {}).get("cpu_percent"),
                            "gpu_util_percent": max(
                                [float(gpu.get("gpu_util_percent") or 0.0) for gpu in gpu_samples] or [0.0]
                            ),
                            "encoder_util_percent": max(
                                [float(gpu.get("encoder_util_percent") or 0.0) for gpu in gpu_samples] or [0.0]
                            ),
                            "latest_ffmpeg_progress": {
                                key: latest.get(key)
                                for key in ("out_time_seconds", "fps", "speed", "dup_frames", "drop_frames")
                            },
                        }
                        performance_near.append(item)
                except Exception:
                    pass
            evidence.append({
                "candidate": candidate,
                "ffmpeg_progress_within_1_second": progress_near,
                "system_performance_within_1_second": performance_near,
                "technical_correlation_signals": self._candidate_technical_correlation_signals(
                    progress_near,
                    performance_near,
                    (frame_content_analysis or {}).get("fps_used_for_estimated_timestamps"),
                ),
            })
        return evidence

    @staticmethod
    def _summary_stat_max(summary, key):
        return diagnostic_views._summary_stat_max(summary, key)

    def build_automatic_smoothness_verdict(
        self,
        timing_summary,
        frame_content_analysis,
        progress_summary,
        performance_summary,
        clock_alignment=None,
        candidate_evidence=None,
    ):
        """Короткий машинный вывод с разделением фактов и наблюдений."""
        return diagnostic_analysis.build_automatic_smoothness_verdict(self, timing_summary, frame_content_analysis, progress_summary, performance_summary, clock_alignment, candidate_evidence)

    @staticmethod
    def _compact_progress_summary(summary):
        return diagnostic_views._compact_progress_summary(summary)

    @staticmethod
    def _compact_performance_summary(summary):
        return diagnostic_views._compact_performance_summary(summary)

    @staticmethod
    def _compact_timing_summary(summary):
        return diagnostic_views._compact_timing_summary(summary)

    @staticmethod
    def _read_jsonl_samples(path, max_lines=12000):
        samples = []
        try:
            path = Path(path)
            if not path.exists():
                return samples
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()[-int(max_lines):]:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                if isinstance(item, dict):
                    samples.append(item)
        except Exception:
            pass
        return samples

    def _automatic_evidence_from_log_files(self, frame_content_analysis, progress_path, performance_path):
        """Ищет контекст кандидатов по сохранённым адаптивным JSONL, не по mutable self-state."""
        candidates = self._visual_diagnostic_targets(frame_content_analysis, max_items=20)
        progress = self._read_jsonl_samples(progress_path)
        performance = self._read_jsonl_samples(performance_path)
        evidence = []
        for candidate in candidates:
            try:
                target = float(candidate.get("center_seconds_estimated"))
            except Exception:
                continue
            progress_near = []
            performance_near = []
            for sample in progress:
                try:
                    video_time = float(sample.get("out_time_seconds"))
                    delta = video_time - target
                    if abs(delta) <= 1.5:
                        item = {
                            key: sample.get(key)
                            for key in (
                                "wall_time", "out_time_seconds", "frame", "fps", "speed", "dup_frames",
                                "drop_frames", "elapsed_from_ffmpeg_launch_seconds"
                            )
                        }
                        item["seconds_from_candidate"] = round(delta, 6)
                        progress_near.append(item)
                except Exception:
                    pass
            for sample in performance:
                try:
                    latest = sample.get("latest_ffmpeg_progress") or {}
                    video_time = float(latest.get("out_time_seconds"))
                    delta = video_time - target
                    if abs(delta) <= 1.5:
                        item = {
                            "wall_time": sample.get("wall_time"),
                            "seconds_from_candidate": round(delta, 6),
                            "system_cpu_percent": sample.get("system_cpu_percent"),
                            "memory_percent": (sample.get("memory") or {}).get("percent"),
                            "swap_percent": (sample.get("swap") or {}).get("percent"),
                            "ffmpeg_cpu_percent": (sample.get("ffmpeg_process") or {}).get("cpu_percent"),
                            "swap_in_bytes_total": (sample.get("swap") or {}).get("sin_bytes_total"),
                            "swap_out_bytes_total": (sample.get("swap") or {}).get("sout_bytes_total"),
                            "gpu_util_percent": max(
                                [float(gpu.get("gpu_util_percent") or 0.0) for gpu in ((sample.get("nvidia_gpu") or {}).get("gpus") or [])]
                                or [0.0]
                            ),
                            "encoder_util_percent": max(
                                [float(gpu.get("encoder_util_percent") or 0.0) for gpu in ((sample.get("nvidia_gpu") or {}).get("gpus") or [])]
                                or [0.0]
                            ),
                            "latest_ffmpeg_progress": {
                                key: latest.get(key)
                                for key in ("out_time_seconds", "fps", "speed", "dup_frames", "drop_frames")
                            },
                        }
                        performance_near.append(item)
                except Exception:
                    pass
            evidence.append({
                "candidate": candidate,
                "ffmpeg_progress_near": progress_near[:8],
                "system_performance_near": performance_near[:6],
                "technical_correlation_signals": self._candidate_technical_correlation_signals(
                    progress_near,
                    performance_near,
                    (frame_content_analysis or {}).get("fps_used_for_estimated_timestamps"),
                ),
            })
        return evidence

    def build_post_save_diagnostics_context(self, timing_summary, outcome="saved", error_text=None):
        """Замораживает данные завершённой сессии до возможного старта следующей."""
        clock_alignment = self.summarize_capture_clock_alignment()
        context = {
            "recording_session_id": self.recording_session_id,
            "output_path": str(self.output_path) if self.output_path else None,
            "summary_path": str(self.session_summary_path) if self.session_summary_path else None,
            "events_path": str(self.session_events_path) if self.session_events_path else None,
            "ai_report_path": str(self.session_ai_smoothness_path) if self.session_ai_smoothness_path else None,
            "progress_path": str(self.session_ffmpeg_progress_path) if self.session_ffmpeg_progress_path else None,
            "performance_path": str(self.session_performance_path) if self.session_performance_path else None,
            "frame_content_path": str(self.session_frame_content_path) if self.session_frame_content_path else None,
            "auto_stutter_path": str(self.session_auto_stutter_path) if self.session_auto_stutter_path else None,
            "clock_alignment_path": str(self.session_clock_alignment_path) if self.session_clock_alignment_path else None,
            "timing_detail_path": str(getattr(self, "session_timing_detail_path", None) or ""),
            "audio_sync_path": str(getattr(self, "session_audio_sync_path", None) or ""),
            "source_manifest_path": str(getattr(self, "session_source_manifest_path", None) or ""),
            "source_snapshot_path": str(self.session_source_snapshot_path) if self.session_source_snapshot_path else None,
            "timing_summary": timing_summary or {},
            "progress_summary": self.summarize_ffmpeg_progress(),
            "performance_summary": self.summarize_performance_samples(),
            "clock_alignment": clock_alignment,
            "audio_sync": self.write_python_loopback_audio_sync_report(),
            "outcome": outcome,
            "error_text": error_text,
            "capture_backend": self.recording_capture_backend,
            "requested_fps": self.recording_requested_fps,
            "effective_fps": self.recording_effective_fps,
            "monitor_refresh_hz": self.recording_refresh_hz,
            "ddagrab_poll_fps": self.recording_ddagrab_poll_fps,
            "capture_region": self.capture_region,
            "settings": dict(self.recording_settings_snapshot or {}),
            "recorded_media_seconds": self.recorded_seconds,
            "recorded_wall_seconds": self.recorded_wall_seconds,
            "created_at": datetime.now().isoformat(timespec="milliseconds"),
            "app_build": APP_BUILD,
            "diagnostic_schema": DIAGNOSTIC_SCHEMA,
        }
        try:
            if context["clock_alignment_path"]:
                Path(context["clock_alignment_path"]).write_text(
                    json.dumps(clock_alignment, ensure_ascii=False, indent=2), encoding="utf-8"
                )
        except Exception:
            pass
        return context

    def write_pending_post_diagnostics_report(self, context, status="pending", error_text=None):
        """Маленький отчёт сразу после сохранения, пока тяжёлый анализ ещё идёт в фоне."""
        try:
            path = context.get("ai_report_path")
            if not path:
                return
            report = {
                "schema": DIAGNOSTIC_SCHEMA,
                "app_build": APP_BUILD,
                "status": ("saved_post_visual_analysis_pending" if status == "pending" else f"post_visual_analysis_{status}"),
                "generated_at": datetime.now().isoformat(timespec="milliseconds"),
                "session": {
                    "recording_session_id": context.get("recording_session_id"),
                    "output_path": context.get("output_path"),
                    "capture_backend": context.get("capture_backend"),
                    "requested_fps": context.get("requested_fps"),
                    "effective_fps": context.get("effective_fps"),
                    "monitor_refresh_hz": context.get("monitor_refresh_hz"),
                },
                "timing": self._compact_timing_summary(context.get("timing_summary")),
                "clock_alignment": {
                    "status": (context.get("clock_alignment") or {}).get("status"),
                    "aggregate": (context.get("clock_alignment") or {}).get("aggregate"),
                },
                "ffmpeg_progress": self._compact_progress_summary(context.get("progress_summary")),
                "performance": self._compact_performance_summary(context.get("performance_summary")),
                "system_audio_sync": context.get("audio_sync") or {"status": "not_used"},
                "post_visual_analysis": {
                    "status": "pending_background" if status == "pending" else status,
                    "note": ("Видео уже сохранено и проверено; визуальный анализ выполняется отдельно и не задерживает UI."
                             if status == "pending" else "Видео сохранено; визуальная проверка не завершена успешно."),
                    "error": error_text,
                },
                "raw_log_files": {
                    "progress": context.get("progress_path"),
                    "performance": context.get("performance_path"),
                    "frame_content": context.get("frame_content_path"),
                    "audio_sync": context.get("audio_sync_path"),
                    "candidates": context.get("auto_stutter_path"),
                    "clock_alignment": context.get("clock_alignment_path"),
                    "timing_detail": context.get("timing_detail_path"),
                    "source_manifest": context.get("source_manifest_path"),
                },
            }
            diagnostic_reports.write_post_diagnostic_text(path, json.dumps(report, ensure_ascii=False, indent=2))
            return True
        except Exception as exc:
            self._append_post_context_event(context, "post_save_diagnostics_report_write_failed",
                                            {"target": "ai_report_path", "status": status, "error": repr(exc)},
                                            level="WARN")
            return False

    def _append_post_context_event(self, context, event, data=None, level="INFO"):
        try:
            path = context.get("events_path")
            if not path:
                return
            payload = {
                "time": datetime.now().isoformat(timespec="milliseconds"),
                "level": str(level).upper(),
                "event": event,
                "thread": threading.current_thread().name,
                "recording_session_id": context.get("recording_session_id"),
            }
            if data is not None:
                payload["data"] = self._safe_log_value(data, max_text=2000)
            self.append_limited_text_file(path, json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
        except Exception:
            pass

    def _write_completed_post_diagnostics(self, context, frame_content_analysis):
        return diagnostic_reports._write_completed_post_diagnostics(self, context, frame_content_analysis)

    def cancel_post_save_diagnostics(self, reason="cancelled"):
        event = getattr(self, "post_diagnostics_cancel_event", None)
        if event is not None:
            try:
                event.set()
            except Exception:
                pass
        # A cancellation request is not proof that the worker has finished.

    def start_post_save_diagnostics(self, context):
        """Запускает тяжёлый анализ уже после показа пользователю сохранённого файла."""
        if not context or not context.get("output_path") or not context.get("frame_content_path"):
            return
        self.cancel_post_save_diagnostics(reason="replace_previous")
        cancel_event = threading.Event()
        self.post_diagnostics_cancel_event = cancel_event
        self.post_diagnostics_running = True
        self.write_pending_post_diagnostics_report(context)
        self._append_post_context_event(context, "post_save_diagnostics_started", {
            "output_path": context.get("output_path"),
            "runs_in_background": True,
        })

        def worker():
            close_reason = "post_save_diagnostics_completed"
            try:
                frame_analysis = self.analyze_visual_frame_cadence(
                    context.get("output_path"),
                    cancel_event=cancel_event,
                    frame_content_path=context.get("frame_content_path"),
                    auto_stutter_path=context.get("auto_stutter_path"),
                    effective_fps=context.get("effective_fps"),
                    timing_summary=context.get("timing_summary"),
                    update_shared_state=False,
                )
                if cancel_event.is_set() or (frame_analysis or {}).get("status") == "cancelled":
                    close_reason = "post_save_diagnostics_cancelled"
                    self.write_pending_post_diagnostics_report(context, status="cancelled")
                    self._append_post_context_event(context, "post_save_diagnostics_cancelled", {
                        "reason": "new_recording_or_application_exit",
                    })
                    return
                if (frame_analysis or {}).get("status") != "ok":
                    close_reason = "post_save_diagnostics_failed"
                report = self._write_completed_post_diagnostics(context, frame_analysis)
                if isinstance(report, dict) and report.get("report_write_errors"):
                    close_reason = "post_save_diagnostics_failed"
                    self._append_post_context_event(context, "post_save_diagnostics_report_write_failed",
                                                    {"errors": report["report_write_errors"]}, level="WARN")
                self._append_post_context_event(context, close_reason, {
                    "visual_status": (frame_analysis or {}).get("status"),
                    "candidate_count": len(list((frame_analysis or {}).get("suspected_freeze_candidates") or [])),
                })
            except Exception as exc:
                close_reason = "post_save_diagnostics_failed"
                self.write_pending_post_diagnostics_report(context, status="failed", error_text=repr(exc))
                self._append_post_context_event(context, "post_save_diagnostics_failed", {
                    "error": repr(exc),
                    "traceback": traceback.format_exc(),
                }, level="WARN")
            finally:
                try:
                    self.close_recording_problem_log_session(
                        recording_session_id=context.get("recording_session_id"),
                        reason=close_reason,
                    )
                except Exception as exc:
                    self._append_post_context_event(context, "post_save_diagnostics_close_failed",
                                                    {"error": repr(exc)}, level="WARN")
                finally:
                    if self.post_diagnostics_cancel_event is cancel_event:
                        self.post_diagnostics_running = False

        try:
            thread = threading.Thread(
                target=worker,
                name=f"post_save_diagnostics_{context.get('recording_session_id')}",
                daemon=True,
            )
            self.post_diagnostics_thread = thread
            thread.start()
        except Exception as exc:
            cancel_event.set()
            if self.post_diagnostics_cancel_event is cancel_event:
                self.post_diagnostics_thread = None
                self.post_diagnostics_running = False
            self.write_pending_post_diagnostics_report(context, status="failed", error_text=repr(exc))
            self._append_post_context_event(context, "post_save_diagnostics_failed",
                                            {"error": repr(exc), "traceback": traceback.format_exc()}, level="WARN")
            try:
                self.close_recording_problem_log_session(
                    recording_session_id=context.get("recording_session_id"),
                    reason="post_save_diagnostics_failed",
                )
            except Exception as close_exc:
                self._append_post_context_event(context, "post_save_diagnostics_close_failed",
                                                {"error": repr(close_exc)}, level="WARN")

    def write_ai_smoothness_report(

        self,
        timing_summary=None,
        frame_content_analysis=None,
        outcome=None,
        error_text=None,
    ):
        """Пишет единый JSON, рассчитанный на прямой разбор ChatGPT 5.6 SOL."""
        return diagnostic_reports.write_ai_smoothness_report(self, timing_summary, frame_content_analysis, outcome, error_text)
