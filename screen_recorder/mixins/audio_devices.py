from ..shared import *
from ..gui_dispatch import report_error
from ..components.audio_peak import default_render_peak_reader
from math import log10


class AudioDevicesMixin:
    @staticmethod
    def normalize_saved_audio_choice(value, kind):
        """Мягкая миграция старых настроек к новым пунктам «по умолчанию»."""
        value = str(value or "").strip()
        if not value:
            return MIC_AUDIO_DEFAULT if kind == "mic" else SYSTEM_AUDIO_DEFAULT
        if kind == "system" and value == SYSTEM_AUDIO_WASAPI:
            return SYSTEM_AUDIO_DEFAULT
        return value

    @staticmethod
    def is_wasapi_render_choice(value):
        return str(value or "").startswith(WASAPI_RENDER_PREFIX)

    @staticmethod
    def strip_wasapi_render_prefix(value):
        value = str(value or "").strip()
        if value.startswith(WASAPI_RENDER_PREFIX):
            return value[len(WASAPI_RENDER_PREFIX):].strip()
        return value

    def refresh_audio_devices(self, silent=False):
        self.request_device_refresh("audio", silent=silent)

    def request_device_refresh(self, *kinds, silent=True):
        if not self.running or self._exiting:
            return
        if not silent:
            self.device_probe_notice.update(kinds)
        self.device_probe_pending.update(kind for kind in kinds if kind not in self.device_probe_active)
        self.start_pending_device_refresh()

    def start_pending_device_refresh(self):
        if (self.device_probe_active or not self.device_probe_pending
                or not self.running or self._exiting
                or self.is_starting or self.is_recording or self.is_finalizing
                or time.monotonic() < getattr(self, "_device_probe_retry_at", 0.0)):
            return
        kinds = tuple(sorted(self.device_probe_pending))
        self.device_probe_pending.clear()
        self.device_probe_active = kinds
        self.device_probe_generation += 1
        try:
            worker = threading.Thread(
                target=self.device_refresh_worker, args=(self.device_probe_generation, kinds),
                name="recorder-device-refresh", daemon=False,
            )
            worker.start()
        except Exception as exc:
            self.device_probe_active = ()
            self.device_probe_pending.update(kinds)
            # The existing 75ms GUI pump retries; bound failures to once per second.
            self._device_probe_retry_at = time.monotonic() + 1.0
            report_error(self, "device_refresh_start", exc)
            if self.device_probe_notice.intersection(kinds):
                try:
                    self.status_var.set("Не удалось запустить обновление устройств. Повторю попытку.")
                except Exception as status_exc:
                    report_error(self, "device_refresh_start_ui", status_exc)
        else:
            self._device_probe_retry_at = 0.0

    def device_refresh_worker(self, generation, kinds):
        """Probe drivers and always return completion; isolate independent kinds."""
        results = {}
        try:
            listing = self.get_dshow_device_listing()
            if self._exiting or listing is None:
                return
            if "webcam" in kinds:
                try:
                    results["webcam"] = (tuple(self.parse_dshow_video_devices(listing)),)
                except Exception as exc:
                    report_error(self, "device_refresh_webcam", exc)
            if "audio" in kinds and not self._exiting:
                try:
                    wasapi = self.get_wasapi_audio_devices()
                    if wasapi is not None:
                        capture, render = wasapi
                        results["audio"] = (tuple(self.parse_dshow_audio_devices(listing)), tuple(capture), tuple(render))
                except Exception as exc:
                    report_error(self, "device_refresh_audio", exc)
        except Exception as exc:
            report_error(self, "device_refresh_worker", exc)
        finally:
            if not self._exiting:
                self.hotkey_action_queue.put(("device_probe_finished", generation, results))

    def finish_device_refresh(self, generation, results):
        if (not self.running or self._exiting or generation != self.device_probe_generation
                or not self.device_probe_active):
            return
        finished = self.device_probe_active
        self.device_probe_active = ()
        if self.is_starting or self.is_recording or self.is_finalizing:
            self.device_probe_pending.update(finished)
            return
        for kind in finished:
            silent = kind not in self.device_probe_notice
            self.device_probe_notice.discard(kind)
            try:
                result = results.get(kind)
                if result is None:
                    if not silent:
                        self.status_var.set("Не удалось обновить список устройств.")
                elif kind == "audio":
                    self.apply_audio_device_results(*result, silent=silent)
                elif kind == "webcam":
                    self.apply_webcam_device_results(*result, silent=silent)
            except Exception as exc:
                report_error(self, "device_refresh_apply." + kind, exc)
        try:
            if "audio" in finished and self.audio_meters_visible():
                self.start_audio_meters()
        except Exception as exc:
            report_error(self, "device_refresh_meters", exc)
        self.start_pending_device_refresh()

    def apply_audio_device_results(self, dshow_devices, wasapi_capture, wasapi_render, *, silent):
        dshow_devices = list(dshow_devices)
        self.dshow_audio_devices = dshow_devices
        self.wasapi_capture_devices = list(wasapi_capture)
        self.wasapi_render_devices = list(wasapi_render)

        old_mic = self.normalize_saved_audio_choice(self.mic_device_var.get(), "mic")
        old_system = self.normalize_saved_audio_choice(self.system_device_var.get(), "system")

        # Для микрофона оставляем понятный пункт Windows default + реальные dshow-устройства.
        # WASAPI input тоже добавляем, если FFmpeg смог их перечислить.
        mic_wasapi = []
        for name in wasapi_capture:
            choice = f"WASAPI input: {name}"
            if choice not in mic_wasapi:
                mic_wasapi.append(choice)
        self.mic_audio_devices = [NO_AUDIO, MIC_AUDIO_DEFAULT] + mic_wasapi + dshow_devices

        # Для звука компьютера dshow обычно НЕ показывает обычные наушники/динамики.
        # Поэтому добавляем настоящие WASAPI render endpoint'ы: так можно выбрать именно
        # HUAWEI/Realtek/Focusrite и писать то, что играет в этом выходе Windows.
        render_choices = []
        for name in wasapi_render:
            choice = f"{WASAPI_RENDER_PREFIX}{name}"
            if choice not in render_choices:
                render_choices.append(choice)
        dshow_system_sources = [name for name in dshow_devices if self.is_valid_dshow_system_audio_source(name)]
        self.system_audio_devices = [NO_AUDIO, SYSTEM_AUDIO_DEFAULT, SYSTEM_AUDIO_COMMUNICATION] + render_choices + dshow_system_sources
        self.audio_devices = self.system_audio_devices

        # Комбобоксы есть только когда открыто окно «Настройки».
        # После закрытия окна ссылки сбрасываются, чтобы автообновление устройств не падало.
        try:
            if self.mic_combo is not None and self.mic_combo.winfo_exists():
                self.mic_combo.configure(values=self.mic_audio_devices)
        except Exception:
            pass
        try:
            if self.system_combo is not None and self.system_combo.winfo_exists():
                self.system_combo.configure(values=self.system_audio_devices)
        except Exception:
            pass

        if getattr(self, "main_audio_combos", None):
            self.refresh_main_audio_choices()

        if old_mic not in self.mic_audio_devices:
            self.mic_device_var.set(MIC_AUDIO_DEFAULT)
        elif old_mic != self.mic_device_var.get():
            self.mic_device_var.set(old_mic)

        if old_system not in self.system_audio_devices:
            # Старые версии могли сохранить обычный вход Focusrite/микрофон как
            # «звук компьютера». Такой выбор не пишет Telegram/YouTube/игры,
            # поэтому автоматически возвращаем системный звук на Windows default.
            self.system_device_var.set(SYSTEM_AUDIO_DEFAULT)
        elif old_system != self.system_device_var.get():
            self.system_device_var.set(old_system)

        if not silent:
            self.status_var.set(f"Списки аудиоустройств обновлены. Микрофон: {len(self.mic_audio_devices) - 1} вариантов, системный звук: {len(self.system_audio_devices) - 1} вариантов.")

        self.diagnostic_log("audio_devices_refreshed", {
            "silent": silent,
            "dshow_devices": dshow_devices,
            "wasapi_capture_devices": wasapi_capture,
            "wasapi_render_devices": wasapi_render,
            "selected_mic": self.mic_device_var.get(),
            "selected_system": self.system_device_var.get(),
            "mic_choices": self.mic_audio_devices,
            "system_choices": self.system_audio_devices,
        })

    def is_audio_settings_visible(self):
        """Проверка звука работает в видимом главном окне или на вкладке «Звук»."""
        if getattr(self, "main_audio_check_active", False) is True and self.root.state() in ("normal", "zoomed"):
            return True
        try:
            if not getattr(self, "settings_page_visible", False):
                return False
            notebook = getattr(self, "settings_notebook", None)
            audio_tab = getattr(self, "settings_audio_tab", None)
            return bool(
                notebook is not None
                and audio_tab is not None
                and str(self.root.state()) in ("normal", "zoomed")
                and notebook.select() == str(audio_tab)
            )
        except Exception:
            return False

    def audio_meters_visible(self):
        """Индикаторы уровня нужны, только когда их видно на экране.

        Раньше уровни включались лишь кнопкой «Проверить звук», поэтому в покое
        индикаторы показывали 0%, даже если звук был. Теперь они работают, пока
        видно главное окно, вкладку «Звук» или плавающую панель (у неё есть свои
        индикаторы), и выключаются на время записи, в трее и на снимке экрана —
        чтобы не конкурировать с записью.
        """
        if not getattr(self, "running", False) or getattr(self, "_exiting", False):
            return False
        if (getattr(self, "is_starting", False) or getattr(self, "is_recording", False)
                or getattr(self, "is_finalizing", False)):
            return False
        try:
            if self.root.state() in ("normal", "zoomed") and self.root.winfo_viewable():
                return True
        except Exception:
            pass
        # Плавающая панель показывает уровни, пока была открыта: короткое
        # «окно доверия» избавляет от перезапуска процессов на каждое наведение.
        try:
            if time.monotonic() < float(getattr(self, "_audio_meters_grace_until", 0.0)):
                return True
        except Exception:
            pass
        return self.is_audio_settings_visible()

    def touch_audio_meters(self, grace_seconds=6.0):
        """Даёт индикаторам поработать: плавающая панель показывает уровни."""
        if not getattr(self, "running", False) or getattr(self, "_exiting", False):
            return
        if (getattr(self, "is_recording", False) or getattr(self, "is_starting", False)
                or getattr(self, "is_finalizing", False)):
            return
        try:
            self._audio_meters_grace_until = time.monotonic() + max(0.0, float(grace_seconds))
        except Exception:
            return
        if not self.audio_meters_running:
            self.start_audio_meters()

    def sync_audio_meters(self):
        """Держит индикаторы включёнными, пока их видно, и гасит в остальное время."""
        if getattr(self, "_exiting", False) or not getattr(self, "running", False):
            return
        if getattr(self, "_pending_meter_cleanup", None):
            self._retry_meter_cleanup(self.is_gui_thread())
        if (getattr(self, "is_recording", False) or getattr(self, "is_starting", False)
                or getattr(self, "is_finalizing", False)):
            if self.audio_meters_running:
                self.stop_audio_meters(join_timeout=0.02)
            return
        if self.audio_meters_visible():
            if not self.audio_meters_running and not getattr(self, "meter_restart_job", None):
                self.schedule_meter_restart()
        elif self.audio_meters_running:
            self.stop_audio_meters(join_timeout=0.02)

    def cancel_audio_device_refresh(self):
        job = getattr(self, "audio_device_refresh_job", None)
        self.audio_device_refresh_job = None
        if job:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass

    def schedule_audio_device_refresh(self, delay_ms=90000):
        """Планирует редкий probe только пока открыты настройки.

        Раньше `ffmpeg -list_devices` запускался каждые 15 секунд даже в трее.
        Теперь в фоне probe отсутствует; окно настроек обновляется при открытии,
        вручную кнопкой и страховочно раз в 90 секунд пока остаётся открытым.
        """
        self.cancel_audio_device_refresh()
        if not getattr(self, "running", False) or not self.is_audio_settings_visible():
            return
        try:
            self.audio_device_refresh_job = self.root.after(
                max(15000, int(delay_ms)),
                self.auto_refresh_audio_devices,
            )
        except Exception:
            self.audio_device_refresh_job = None

    def auto_refresh_audio_devices(self):
        self.audio_device_refresh_job = None
        if not getattr(self, "running", False) or not self.is_audio_settings_visible():
            return
        # Во время записи настройки и так заблокированы; probe FFmpeg не должен
        # конкурировать с основным захватом.
        if not self.is_recording and not self.is_finalizing:
            self.refresh_audio_devices(silent=True)
        self.schedule_audio_device_refresh(90000)

    def run_device_probe(self, input_format):
        # Use the same ownership as recording so exit can terminate a stuck driver probe.
        if getattr(self, "_exiting", False):
            return None
        command = [self.ffmpeg_path, "-nostdin", "-hide_banner", "-list_devices", "true", "-f", input_format, "-i", "dummy"]
        allowed_codes = (0, 1, -22, 0xFFFFFFEA) if input_format == "wasapi" else (0, 1)
        process = None
        try:
            process = self.start_managed_process(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="ignore", creationflags=self.creation_flags(),
                expected_returncodes=allowed_codes,
            )
            if getattr(self, "_exiting", False):
                return None
            stdout, stderr = process.communicate(timeout=10)
            if getattr(self, "_exiting", False):
                return None
            listing = (stderr or "") + "\n" + (stdout or "")
            if input_format == "wasapi" and "unknown input format" in listing.lower():
                return listing
            listing_reported = self.device_probe_reported_list(input_format, listing)
            if process.returncode not in (0, 1) or not listing_reported:
                self.diagnostic_log("device_probe_failed", {
                    "format": input_format, "returncode": process.returncode,
                }, level="WARN")
                return None
            return listing
        except (OSError, subprocess.SubprocessError) as exc:
            self.log_exception(f"device_probe.{input_format}", exc)
            return None
        finally:
            if process is not None:
                if process.poll() is None:
                    self.terminate_process_tree(process, timeout=0.4, name=f"device_probe.{input_format}")
                else:
                    self.unregister_child_process(process)
                if process.poll() is not None:
                    for stream in (process.stdout, process.stderr):
                        if stream is not None:
                            stream.close()

    def get_dshow_device_listing(self):
        return self.run_device_probe("dshow") if os.name == "nt" else ""

    @staticmethod
    def device_probe_reported_list(input_format, listing):
        lower = listing.lower()
        if input_format == "dshow":
            return bool(re.search(
                r'\((?:audio|video)\)|directshow (?:audio|video) devices|could not (?:enumerate|find) (?:audio|video) devices',
                lower,
            ))
        return any(
            name.lower() not in ("dummy", "") and "error" not in line.lower()
            for line in listing.splitlines() if "[wasapi" in line.lower()
            for name in re.findall(r'"([^"]+)"', line)
        )

    def get_dshow_audio_devices(self):
        return self.parse_dshow_audio_devices(self.get_dshow_device_listing() or "")

    @staticmethod
    def parse_dshow_audio_devices(text):
        devices = []
        for line in text.splitlines():
            match = re.search(r'"(.+?)"\s*\(audio\)', line)
            if match:
                name = match.group(1).strip()
                if name and name not in devices:
                    devices.append(name)
        return devices

    def get_wasapi_audio_devices(self):
        """Возвращает (capture_devices, render_devices), которые видит FFmpeg WASAPI.

        dshow часто показывает только устройства записи, поэтому для системного
        звука обычные динамики/наушники надо брать именно из WASAPI render list.
        """
        if os.name != "nt" or self._input_format_support_cache.get("wasapi") is False:
            return [], []
        raw_text = self.run_device_probe("wasapi")
        if raw_text is None:
            return None
        if "unknown input format" in raw_text.lower():
            self._input_format_support_cache["wasapi"] = False
            return [], []

        capture_devices = []
        render_devices = []
        all_devices = []
        for line in raw_text.splitlines():
            match = re.search(r'"(.+?)"', line)
            if not match:
                continue
            name = match.group(1).strip()
            if not name or name.lower() in ("default", "dummy"):
                continue
            low = line.lower()
            if name not in all_devices:
                all_devices.append(name)
            if any(word in low for word in ("render", "output", "вывод", "playback", "speaker", "headphone", "динамик", "науш")):
                if name not in render_devices:
                    render_devices.append(name)
            elif any(word in low for word in ("capture", "input", "record", "микроф", "microphone", "ввод")):
                if name not in capture_devices:
                    capture_devices.append(name)

        # Разные сборки FFmpeg печатают список WASAPI по-разному. Если тип не
        # удалось понять, считаем список render-кандидатами: для loopback это
        # полезнее, чем вообще не показывать устройства вывода.
        if not render_devices and all_devices:
            render_devices = list(all_devices)
        return capture_devices, render_devices

    @staticmethod
    def normalize_device_name_for_match(name):
        return re.sub(r"\s+", " ", str(name or "").lower()).strip()

    def get_cached_wasapi_render_devices(self):
        devices = list(getattr(self, "wasapi_render_devices", []) or [])
        if not devices:
            result = self.get_wasapi_audio_devices()
            if result is not None:
                _capture, devices = result
                self.wasapi_render_devices = list(devices)
        return devices

    def get_windows_default_render_device_name(self, role="console"):
        """Читает имя текущего устройства вывода Windows через CoreAudio.

        Это нужно потому, что `-f wasapi -loopback 1 -i default` на некоторых
        сборках FFmpeg либо пишет не тот endpoint, либо даёт тишину. Надёжнее
        получить реальное имя устройства вывода Windows и передать его в FFmpeg.
        """
        if os.name != "nt":
            return None
        try:
            import uuid

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

                @classmethod
                def from_string(cls, value):
                    return cls.from_buffer_copy(uuid.UUID(value).bytes_le)

            class PROPERTYKEY(ctypes.Structure):
                _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

            class PROPVARIANT(ctypes.Structure):
                _fields_ = [
                    ("vt", wintypes.USHORT),
                    ("wReserved1", wintypes.USHORT),
                    ("wReserved2", wintypes.USHORT),
                    ("wReserved3", wintypes.USHORT),
                    ("p", ctypes.c_void_p),
                    ("p2", ctypes.c_void_p),
                ]

            def release_com(ptr):
                try:
                    if ptr:
                        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
                        release(ptr)
                except Exception:
                    pass

            role_map = {
                "console": 0,
                "multimedia": 1,
                "communications": 2,
                "communication": 2,
            }
            role_value = role_map.get(str(role or "console").lower(), 0)
            e_render = 0
            stgm_read = 0
            clsctx_inproc_server = 0x1
            vt_lpwstr = 31

            ole32 = ctypes.OleDLL("ole32")
            initialized = False
            try:
                hr_init = ole32.CoInitialize(None)
                initialized = hr_init in (0, 1)
            except Exception:
                initialized = False

            p_enumerator = ctypes.c_void_p()
            p_device = ctypes.c_void_p()
            p_store = ctypes.c_void_p()
            try:
                clsid = GUID.from_string("BCDE0395-E52F-467C-8E3D-C4579291692E")
                iid = GUID.from_string("A95664D2-9614-4F35-A746-DE8DB63617E6")
                hr = ole32.CoCreateInstance(
                    ctypes.byref(clsid),
                    None,
                    clsctx_inproc_server,
                    ctypes.byref(iid),
                    ctypes.byref(p_enumerator),
                )
                if hr != 0 or not p_enumerator.value:
                    return None

                enum_vtbl = ctypes.cast(p_enumerator, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                get_default = ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.POINTER(ctypes.c_void_p),
                )(enum_vtbl[4])
                hr = get_default(p_enumerator, e_render, role_value, ctypes.byref(p_device))
                if hr != 0 or not p_device.value:
                    return None

                dev_vtbl = ctypes.cast(p_device, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                open_store = ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    wintypes.DWORD,
                    ctypes.POINTER(ctypes.c_void_p),
                )(dev_vtbl[4])
                hr = open_store(p_device, stgm_read, ctypes.byref(p_store))
                if hr != 0 or not p_store.value:
                    return None

                store_vtbl = ctypes.cast(p_store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                get_value = ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    ctypes.POINTER(PROPERTYKEY),
                    ctypes.POINTER(PROPVARIANT),
                )(store_vtbl[5])
                key = PROPERTYKEY(GUID.from_string("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)
                prop = PROPVARIANT()
                hr = get_value(p_store, ctypes.byref(key), ctypes.byref(prop))
                if hr == 0 and prop.vt == vt_lpwstr and prop.p:
                    name = ctypes.wstring_at(prop.p).strip()
                    try:
                        ctypes.OleDLL("ole32").PropVariantClear(ctypes.byref(prop))
                    except Exception:
                        pass
                    return name or None
                return None
            finally:
                release_com(p_store)
                release_com(p_device)
                release_com(p_enumerator)
                if initialized:
                    try:
                        ole32.CoUninitialize()
                    except Exception:
                        pass
        except Exception as exc:
            try:
                self.log_message(f"CoreAudio default render lookup failed ({role}): {exc}")
            except Exception:
                pass
            return None

    def match_wasapi_render_device(self, preferred_name):
        devices = self.get_cached_wasapi_render_devices()
        if not preferred_name:
            return None
        target = self.normalize_device_name_for_match(preferred_name)
        for name in devices:
            if self.normalize_device_name_for_match(name) == target:
                return name
        for name in devices:
            low = self.normalize_device_name_for_match(name)
            if target and (target in low or low in target):
                return name
        return None

    def resolve_default_wasapi_render_device(self, role="console"):
        preferred = self.get_windows_default_render_device_name(role=role)
        matched = self.match_wasapi_render_device(preferred)
        if matched:
            return matched
        return preferred

    @staticmethod
    def find_default_mic(devices):
        for name in devices:
            low = name.lower()
            if "microphone" in low or "mic" in low or "микроф" in low:
                return name
        return devices[0] if devices else NO_AUDIO

    @staticmethod
    def is_valid_dshow_system_audio_source(name):
        """True только для dshow-источников, которые реально могут писать звук ПК.

        Обычные dshow-устройства вроде Focusrite Analogue 1+2, микрофона или
        линейного входа — это ВХОДЫ, а не звук компьютера. Если их оставить в
        выпадающем списке «Звук компьютера», пользователь выбирает их логично,
        но в записи получается тишина от приложений. Для системного звука через
        dshow оставляем только настоящие loopback/virtual capture endpoints.
        """
        low = str(name or "").lower()
        positive_keywords = [
            "stereo mix",
            "стерео микшер",
            "what u hear",
            "wave out",
            "loopback",
            "virtual-audio-capturer",
            "cable output",          # VB-Audio Cable recording endpoint
            "vb-audio virtual cable",
            "virtual output",
        ]
        negative_keywords = [
            "microphone",
            "микроф",
            "analogue",
            "analog",
            "line in",
            "focusrite",
        ]
        if any(k in low for k in negative_keywords) and not any(k in low for k in positive_keywords):
            return False
        return any(k in low for k in positive_keywords)

    @classmethod
    def find_default_system_audio_device(cls, devices):
        """Возвращает первый настоящий источник системного звука dshow.

        Метод является classmethod, потому что использует другой метод класса.
        В модульной версии здесь раньше ошибочно использовался ``self`` внутри
        ``@staticmethod``, из-за чего старт записи падал с NameError.
        """
        for name in devices:
            if cls.is_valid_dshow_system_audio_source(name):
                return name
        return NO_AUDIO

    @staticmethod
    def find_default_system_audio(devices, wasapi_available=False):
        # Для интерфейса всегда возвращаем понятный пункт «по умолчанию».
        # Реальный способ захвата выбирается ниже: WASAPI loopback, либо dshow fallback.
        return SYSTEM_AUDIO_DEFAULT

    def get_cached_dshow_audio_devices(self):
        devices = list(getattr(self, "dshow_audio_devices", []) or [])
        if not devices:
            devices = self.get_dshow_audio_devices()
            self.dshow_audio_devices = list(devices)
        return devices

    def resolve_default_mic_dshow_device(self):
        return self.find_default_mic(self.get_cached_dshow_audio_devices())

    def resolve_default_system_dshow_device(self):
        return self.find_default_system_audio_device(self.get_cached_dshow_audio_devices())

    def schedule_meter_restart(self):
        if self.initializing or not self.running or not self.audio_meters_visible():
            return
        if self.meter_restart_job:
            try:
                self.root.after_cancel(self.meter_restart_job)
            except Exception:
                pass
        self.meter_restart_job = self.root.after(800, self.start_audio_meters)

    def start_audio_meters(self):
        # Перезапуск индикаторов должен сначала полностью убить старые ffmpeg.
        # Раньше старый поток мог не успеть выйти, флаг снова становился True,
        # и в системе копились несколько ffmpeg.exe.
        self.meter_restart_job = None
        self.stop_audio_meters(join_timeout=0.35, cancel_restart=False)
        if (
            not self.running
            or self.is_recording
            or self.is_finalizing
            or not self.audio_meters_visible()
        ):
            return

        with self.audio_meter_lock:
            self.audio_meters_running = True
            self.audio_meter_generation += 1
            generation = self.audio_meter_generation

        selections = {
            "mic": self.mic_device_var.get(),
            "system": self.system_device_var.get(),
        }
        for source, device in selections.items():
            self.meter_queue.put((generation, source, 0))
            if device and device != NO_AUDIO:
                try:
                    thread = threading.Thread(
                        target=self.audio_meter_loop,
                        args=(source, device, generation),
                        daemon=True,
                    )
                    thread.start()
                    self.audio_meter_threads[source] = thread
                except Exception as exc:
                    self.log_exception(f"audio_meter_start.{source}", exc)
                    self.meter_queue.put((generation, source, None))

    def _register_meter_process(self, source, process, generation):
        """Check generation and publish the process under the stop lock."""
        with self.audio_meter_lock:
            if (not self.running or not self.audio_meters_running
                    or generation != self.audio_meter_generation):
                return False
            self.audio_meter_processes[source] = process
            return True

    def _retry_meter_cleanup(self, gui_thread):
        with self.audio_meter_lock:
            pending = getattr(self, "_pending_meter_cleanup", None)
            if not pending:
                return
            processes = tuple(pending)
            pending.clear()
        for process in processes:
            try:
                if gui_thread:
                    threading.Thread(
                        target=self.terminate_process_tree,
                        args=(process, 0.35, "audio_meter_ffmpeg"),
                        name="stop_audio_meter_ffmpeg",
                        daemon=True,
                    ).start()
                else:
                    self.terminate_process_tree(process, timeout=0.8, name="audio_meter_ffmpeg")
            except Exception as exc:
                with self.audio_meter_lock:
                    pending.add(process)
                self.log_exception("audio_meter_cleanup_dispatch", exc)

    def stop_audio_meters(self, join_timeout=0.8, cancel_restart=True):
        with self.audio_meter_lock:
            self.audio_meters_running = False
            self.audio_meter_generation += 1
            pending = getattr(self, "_pending_meter_cleanup", None)
            if pending is None:
                pending = self._pending_meter_cleanup = set()
            pending.update(self.audio_meter_processes.values())
            self.audio_meter_processes.clear()

        if cancel_restart and self.meter_restart_job:
            try:
                self.root.after_cancel(self.meter_restart_job)
            except Exception:
                pass
            self.meter_restart_job = None

        # The global process registry still owns every FFmpeg child.
        gui_thread = self.is_gui_thread()
        self._retry_meter_cleanup(gui_thread)

        current = threading.current_thread()
        threads = list(self.audio_meter_threads.values())
        if not gui_thread:
            for thread in threads:
                try:
                    if thread is not current and thread.is_alive():
                        thread.join(timeout=join_timeout)
                except Exception:
                    pass
        # Из GUI-потока не ждём meter-потоки: они daemon и сами выйдут после
        # смены generation/audio_meters_running.
        self.audio_meter_threads.clear()
        self.meter_queue.put((self.audio_meter_generation, "mic", 0))
        self.meter_queue.put((self.audio_meter_generation, "system", 0))

    def audio_meter_loop(self, source, device_name, generation):
        def meter_should_run():
            return bool(
                self.running
                and self.audio_meters_running
                and generation == self.audio_meter_generation
            )

        def publish(level):
            self.meter_queue.put((generation, source, level))

        if source == "system" and self.should_capture_system_audio_with_python_loopback(device_name):
            try:
                with default_render_peak_reader(communications=device_name == SYSTEM_AUDIO_COMMUNICATION) as peak:
                    while meter_should_run():
                        raw = peak()
                        level = 0 if raw <= 0 else int(max(0, min(100, (20 * log10(raw) + 60) / 60 * 100)))
                        publish(level)
                        time.sleep(0.06)
            except (OSError, RuntimeError) as exc:
                self.log_exception("audio_meter_loop.coreaudio", exc)
                publish(None)
            return

        cmd = [
            self.ffmpeg_path,
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "info",
        ]
        try:
            kind = source
            if source == "mic" and device_name.startswith("WASAPI input: "):
                kind = "mic_wasapi_device"
                device_name = device_name.removeprefix("WASAPI input: ")
            cmd += self.build_audio_input_args(kind, device_name, for_meter=True)
        except Exception:
            publish(None)
            return
        cmd += [
            "-filter_complex",
            "asetnsamples=n=4800:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
            "-metadata",
            f"comment={APP_NAME}",
            "-f",
            "null",
            "-",
        ]
        process = None
        try:
            process = self.start_managed_process(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="ignore",
                expected_returncodes=(0, 1),
                creationflags=self.creation_flags(),
            )
            if not self._register_meter_process(source, process, generation):
                self.terminate_process_tree(process, timeout=0.5, name="audio_meter_ffmpeg_cancelled")
                return
        except Exception:
            publish(None)
            return

        try:
            for line in process.stderr:
                if not meter_should_run():
                    break
                match = re.search(r"RMS_level=([-+]?inf|-?\d+(?:\.\d+)?)", line)
                if not match:
                    continue
                raw = match.group(1).lower()
                if "inf" in raw:
                    level = 0
                else:
                    db = float(raw)
                    level = int(max(0, min(100, (db + 60) / 60 * 100)))
                publish(level)
        except Exception:
            pass
        finally:
            if meter_should_run():
                publish(None)
            try:
                with self.audio_meter_lock:
                    if self.audio_meter_processes.get(source) is process:
                        self.audio_meter_processes.pop(source, None)
            except Exception as exc:
                self.log_exception("audio_meter_unregister", exc)
            self.terminate_process_tree(process, timeout=0.8, name="audio_meter_ffmpeg_finally")

    def update_audio_levels_from_queue(self):
        # Один снимок очереди за тик. Производитель не может удерживать Tk
        # внутри цикла, а устаревшие измерения не вызывают перерисовку.
        latest = {}
        for _ in range(self.meter_queue.qsize()):
            try:
                generation, source, level = self.meter_queue.get_nowait()
            except queue.Empty:
                break
            if generation == self.audio_meter_generation and source in ("mic", "system"):
                latest[source] = level
        recording = getattr(self, "is_recording", False)
        if recording:
            # One current track per source. Never reopen devices or let the old
            # preview generation overwrite a recording level, even when hidden.
            tracks = getattr(self, "live_audio_tracks", None) or {}
            paused = self.is_paused or self.is_pause_transitioning or self.is_finalizing
            latest = {key: (tracks[key].level() if not paused and key in tracks else 0)
                      for key in ("mic", "system")}
        for source, level in latest.items():
            value = 0 if level is None else level
            label = "—" if level is None else f"{int(level)}%"
            if recording and getattr(self, source + "_device_var").get() == NO_AUDIO:
                label, value = "выкл.", 0
            bar = getattr(self, source + "_level_var")
            caption = getattr(self, source + "_level_text")
            if bar.get() != value:
                bar.set(value)
            if caption.get() != label:
                caption.set(label)

        if self.running:
            # Раз в тик сверяем индикаторы с тем, видно ли их: так они гаснут после
            # закрытия плавающей панели и включаются, когда окно вернули.
            try:
                self.sync_audio_meters()
            except Exception:
                pass
            self.root.after(100, self.update_audio_levels_from_queue)
