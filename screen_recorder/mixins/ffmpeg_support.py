from ..shared import *
from .. import gui_dispatch


class FfmpegSupportMixin:
    @staticmethod
    def bitrate_to_bufsize(video_bitrate):
        return video_bitrate_to_bufsize(video_bitrate)

    def make_output_path_at_save_time(self):
        folder = resolve_recording_output_folder(self.output_folder.get())
        # Незнакомый контейнер из settings.json не должен ронять финализацию:
        # расширение приводится к VIDEO_FORMATS с fallback на MKV.
        ext = normalize_output_format(self.format_var.get(), "mkv")
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        base = f"Запись экрана {stamp}"
        # No destination I/O before the capture process has been stopped.
        return folder / f"{base}.{ext}"

    def prepare_recording_output(self):
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=".recording_save_", dir=self.output_path.parent))
        self.pending_output_path = stage / f"{self.output_path.stem}.pending{self.output_path.suffix}"
        return self.pending_output_path

    def publish_recording_output(self):
        source = self.pending_output_path
        desired = self.output_path
        target = desired
        counter = 2
        while True:
            try:
                if os.name == "nt":
                    # Same-volume Windows rename refuses even a late collision.
                    os.rename(source, target)
                else:
                    os.link(source, target)
                break
            except FileExistsError:
                target = desired.with_name(f"{desired.stem} ({counter}){desired.suffix}")
                counter += 1
        self.output_path = target
        self.pending_output_path = None
        try:
            if os.name != "nt":
                source.unlink()
            source.parent.rmdir()
        except OSError as exc:
            gui_dispatch.report_error(self, "publish_recording_output.cleanup", exc)
        return target

    def quarantine_incomplete_output(self):
        """Retain only this save's staged file; never touch the public destination."""
        path = getattr(self, "pending_output_path", None)
        if not path or not path.exists():
            return None
        self.incomplete_output_path = path
        try:
            self.diagnostic_log("incomplete_output_quarantined", {"source": path, "target": path}, level="WARN")
        except Exception as exc:
            gui_dispatch.report_error(self, "quarantine_incomplete_output.log", exc)
        return path

    def _ensure_preflight_worker(self):
        """Start the one GUI-owned preflight worker; failed starts remain retryable."""
        if (getattr(self, "_exiting", False) or not getattr(self, "running", True)
                or getattr(self, "_process_shutdown_started", False)):
            return False
        thread = getattr(self, "_preflight_thread", None)
        if thread is not None and thread.is_alive():
            return True
        try:
            self._preflight_thread = threading.Thread(target=self.preflight_worker, daemon=True)
            self._preflight_thread.start()
            return True
        except Exception as exc:
            self._preflight_thread = None
            gui_dispatch.report_error(self, "preflight_thread_start", exc)
            return False

    def check_ffmpeg(self):
        # Раньше при каждом старте записи выполнялся ffmpeg -version. Даже если
        # это 0.2–0.5 секунды, пользователь видел задержку. Теперь проверка
        # кэшируется и заранее прогревается после запуска программы.
        if self._ffmpeg_ok_cache is True:
            return True
        if self._ffmpeg_ok_cache is False:
            messagebox.showerror(
                "FFmpeg не найден",
                "Нужно установить FFmpeg и добавить ffmpeg.exe в PATH.\n\n"
                "Без FFmpeg качественная запись экрана, микрофона и системного звука работать не будет."
            )
            return False
        if self.is_gui_thread():
            # Дешёвая проверка, что исполняемый файл FFmpeg вообще существует,
            # чтобы пользователь не проходил отсчёт 3-2-1 ради мгновенной ошибки
            # Popen. Тяжёлый «ffmpeg -version» в GUI-потоке по-прежнему не
            # запускаем: его выполняет фоновый preflight.
            try:
                candidate = Path(str(self.ffmpeg_path))
                if not candidate.is_file() and shutil.which(str(self.ffmpeg_path)) is None:
                    self._ffmpeg_ok_cache = False
                    messagebox.showerror(
                        "FFmpeg не найден",
                        "Файл FFmpeg не найден рядом с программой и в PATH.\n\n"
                        "Установи FFmpeg и добавь ffmpeg.exe в PATH или положи "
                        "ffmpeg.exe рядом с программой. Без FFmpeg запись экрана "
                        "работать не будет."
                    )
                    return False
            except Exception:
                pass
            # Не блокируем окно проверкой ffmpeg -version. Если preflight ещё не
            # успел заполнить кэш, пробуем стартовать; реальная ошибка запуска
            # будет поймана при Popen/проверке сегмента. Важно: здесь НЕ запускаем
            # DXcam-буфер, чтобы не создавать новую DXcam-гонку во время старта.
            self._ensure_preflight_worker()
            return True
        try:
            result = self.run_managed_process([self.ffmpeg_path, "-version"], capture_output=True, text=True, timeout=5, creationflags=self.creation_flags())
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg -version returned {result.returncode}")
            self._ffmpeg_ok_cache = True
            return True
        except Exception:
            self._ffmpeg_ok_cache = False
            messagebox.showerror(
                "FFmpeg не найден",
                "Нужно установить FFmpeg и добавить ffmpeg.exe в PATH.\n\n"
                "Без FFmpeg качественная запись экрана, микрофона и системного звука работать не будет."
            )
            return False

    def _probe_ffmpeg_capability(self, cache, key, args, parse):
        """Cache only a recognized successful listing; unknown is retryable."""
        if self._preflight_should_stop():
            return False
        if key in cache:
            return bool(cache[key])
        if self.is_gui_thread():
            self._ensure_preflight_worker()
            return False
        try:
            result = self.run_managed_process(
                [self.ffmpeg_path, "-hide_banner", *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=8,
                creationflags=self.creation_flags(),
            )
            if self._preflight_should_stop():
                return False
            if result.returncode != 0:
                raise RuntimeError(f"Capability probe {args!r} returned {result.returncode}")
            output = (result.stdout or "") + "\n" + (result.stderr or "")
            supported = parse(output)
            if supported is None:
                raise ValueError(f"Unrecognized capability listing for {args!r}")
            if self._preflight_should_stop():
                return False
            cache[key] = supported
            return supported
        except Exception as exc:
            gui_dispatch.report_error(self, "ffmpeg_capability_probe", exc)
            return False

    def ffmpeg_supports_encoder(self, encoder_name):
        """Recognize exact encoder names in FFmpeg's structured listing."""
        key = str(encoder_name).lower()
        def parse(output):
            names = re.findall(r"(?m)^[ \t]*[VAS][F.][S.][X.][B.][D.][ \t]+([\w.-]+)(?=[ \t\r\n]|$)", output)
            return key in {name.lower() for name in names} if names else None
        return self._probe_ffmpeg_capability(self._encoder_support_cache, key, ["-encoders"], parse)

    def ffmpeg_supports_encoder_option(self, encoder_name, option_name):
        """Recognize exact typed AVOptions for the requested encoder."""
        encoder_key = str(encoder_name or "").strip().lower()
        option_key = str(option_name or "").strip().lower().lstrip("-")
        cache = getattr(self, "_encoder_option_support_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self._encoder_option_support_cache = cache
        key = (encoder_key, option_key)
        if not encoder_key or not option_key:
            return False

        def parse(output):
            headers = re.findall(r"(?im)^[ \t]*Encoder[ \t]+([\w.-]+)[ \t]+\[", output)
            if headers and any(name.lower() != encoder_key for name in headers):
                return None
            # A typed AVOption is distinct from generic usage and enum choices.
            names = re.findall(r"(?m)^[ \t]*-([\w.-]+)[ \t]+<[^>\r\n]+>[ \t]+[A-Z.]{4,}(?=[ \t\r\n]|$)", output)
            return option_key in {name.lower() for name in names} if names else None

        return self._probe_ffmpeg_capability(cache, key, ["-h", f"encoder={encoder_key}"], parse)

    def ffmpeg_supports_filter(self, filter_name):
        """Recognize exact filter names, not names in descriptions."""
        key = str(filter_name).lower()
        def parse(output):
            names = re.findall(r"(?m)^[ \t]*[T.][S.][C.]?[ \t]+([\w.-]+)[ \t]+[AVN|]+->[AVN|]+(?=[ \t\r\n]|$)", output)
            return key in {name.lower() for name in names} if names else None
        return self._probe_ffmpeg_capability(self._filter_support_cache, key, ["-filters"], parse)

    def ffmpeg_supports_input_format(self, format_name):
        """Require a demuxing device flag; mux-only devices are not inputs."""
        key = str(format_name).lower()
        def parse(output):
            entries = re.findall(r"(?m)^[ \t]*(D[.E]?|\.?E)[ \t]+([\w.-]+(?:,[\w.-]+)*)(?=[ \t\r\n]|$)", output)
            if not entries:
                return None
            return any(flags.startswith("D") and key in names.lower().split(",") for flags, names in entries)
        return self._probe_ffmpeg_capability(self._input_format_support_cache, key, ["-devices"], parse)

    def supports_wasapi_loopback(self):
        return bool(os.name == "nt" and self.ffmpeg_supports_input_format("wasapi"))

    def validate_encoder_choice_before_recording(self):
        """Не молчим, если пользователь явно выбрал NVENC, а FFmpeg его не видит."""
        try:
            choice = self.encoder_var.get()
        except Exception:
            return
        if choice == "NVIDIA NVENC" and not self.ffmpeg_supports_encoder("h264_nvenc"):
            self.encoder_var.set("CPU x264")
            messagebox.showwarning(
                "NVENC недоступен",
                "Ты выбрал NVIDIA NVENC, но текущий FFmpeg не видит кодировщик h264_nvenc.\n\n"
                "Запись будет запущена через CPU x264, чтобы программа не упала молча. "
                "Для NVENC установи сборку FFmpeg с поддержкой NVIDIA и актуальный драйвер видеокарты."
            )
            self.log_message("NVENC was explicitly selected but h264_nvenc is unavailable; switched to CPU x264.")
        if choice == "NVIDIA NVENC H.265 (HEVC)" and not self.ffmpeg_supports_encoder("hevc_nvenc"):
            self.encoder_var.set("CPU x265 (HEVC)")
            messagebox.showwarning(
                "NVENC HEVC недоступен",
                "Ты выбрал NVIDIA NVENC H.265, но текущий FFmpeg не видит hevc_nvenc.\n\n"
                "Запись пойдёт через CPU x265 (HEVC). Это медленнее, но даёт тот же кодек."
            )
            self.log_message("hevc_nvenc explicitly selected but unavailable; switched to CPU x265.")

    def should_use_hevc(self):
        """True, если выбран кодек H.265/HEVC."""
        choice = str(self.encoder_var.get())
        return "HEVC" in choice or "H.265" in choice or "x265" in choice

    def should_use_nvenc(self):
        """Возвращает True только если NVENC реально доступен.

        Важно: при пустом кэше проверка в GUI-потоке невозможна, и раньше
        программа молча выбирала x264/x265. Теперь такое переключение
        обязательно фиксируется в логе, чтобы пользователь не думал, что
        запись шла через NVENC.
        """
        choice = self.encoder_var.get()
        if choice in ("CPU x264", "CPU x265 (HEVC)"):
            return False
        if self.should_use_hevc():
            if "hevc_nvenc" not in self._encoder_support_cache:
                self.log_message(
                    "hevc_nvenc ещё не проверен preflight; эта запись пойдёт через libx265. "
                    "Следующий старт после прогрева кэша снова попробует NVENC."
                )
                return False
            ok = self.ffmpeg_supports_encoder("hevc_nvenc")
            if not ok:
                self.log_message("hevc_nvenc unavailable; using libx265.")
            return ok
        if choice in ("Авто — NVIDIA NVENC", "NVIDIA NVENC"):
            if "h264_nvenc" not in self._encoder_support_cache:
                self.log_message(
                    "h264_nvenc ещё не проверен preflight; эта запись пойдёт через libx264. "
                    "Следующий старт после прогрева кэша снова попробует NVENC."
                )
                return False
            ok = self.ffmpeg_supports_encoder("h264_nvenc")
            if not ok:
                self.log_message("h264_nvenc unavailable; using libx264.")
            return ok
        return False

    def choose_capture_backend(self):
        """Выбираем стабильный способ захвата без DXcam.

        На этой машине зависание происходит именно в момент старта записи,
        когда выбран DXcam и библиотека пытается работать со своим singleton-
        объектом камеры. Поэтому даже если в старом settings.json сохранён DXcam,
        фактически используем FFmpeg Desktop Duplication (ddagrab), а если он
        недоступен — gdigrab. Это убирает зависание Tkinter на "Запускаю запись...".
        """
        choice = self.capture_method_var.get()

        if choice == "Старый GDI / gdigrab":
            return "gdigrab"

        # Один ddagrab-вход захватывает только один output. Если пользователь
        # выделил прямоугольник сразу на двух мониторах, берём виртуальный
        # рабочий стол через gdigrab, иначе часть области была бы потеряна.
        if self.capture_region_spans_multiple_monitors():
            try:
                self.status_var.set(
                    "Область пересекает несколько мониторов. Использую GDI для точного захвата."
                )
            except Exception:
                pass
            return "gdigrab"

        # Старые и новые DXcam/Auto-значения считаем запросом на стабильный
        # Desktop Duplication через FFmpeg, а не на Python-DXcam.
        if "DXcam" in str(choice):
            try:
                self.status_var.set("DXcam отключён из-за зависаний. Использую Desktop Duplication / ddagrab.")
            except Exception:
                pass
            return "ddagrab" if self._filter_support_cache.get("ddagrab") is not False else "gdigrab"

        if choice in ("Desktop Duplication / ddagrab", "Авто — ddagrab, потом GDI"):
            # Если preflight ещё не успел проверить ddagrab, пробуем его сразу:
            # запуск FFmpeg ниже сам проверит ошибку и откатится на gdigrab.
            return "ddagrab" if self._filter_support_cache.get("ddagrab") is not False else "gdigrab"

        return "ddagrab" if self._filter_support_cache.get("ddagrab") is not False else "gdigrab"

    def get_recording_temp_root(self):
        """Возвращает безопасную папку для временных сегментов записи.

        По умолчанию временные сегменты лежат рядом с будущим видео: это даёт
        быстрое сохранение без копирования гигабайтов. Но если папка сохранения
        похожа на облачную/синхронизируемую папку, пишем временные файлы в
        локальную служебную папку. Так меньше риск рывков, блокировок и ошибок
        из-за OneDrive/Google Drive/Dropbox/Яндекс.Диска во время записи.
        """
        try:
            folder = resolve_recording_output_folder(self.output_folder.get())
            folder.mkdir(parents=True, exist_ok=True)
            folder_text = str(folder).lower()
            cloud_markers = (
                "onedrive",
                "google drive",
                "google дис",
                "dropbox",
                "yandexdisk",
                "яндексдиск",
                "icloud",
            )
            if any(marker in folder_text for marker in cloud_markers):
                temp_root = DATA_DIR / "recording_temp_local"
                temp_root.mkdir(parents=True, exist_ok=True)
                try:
                    self.log_message(
                        f"Output folder looks cloud-synced; using local recording temp folder: {temp_root}"
                    )
                except Exception:
                    pass
                return temp_root
            temp_root = folder / ".recording_temp"
            temp_root.mkdir(parents=True, exist_ok=True)
            return temp_root
        except Exception:
            TEMP_RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
            return TEMP_RECORDINGS_DIR

    def get_segment_extension(self):
        """Возвращает контейнер временного сегмента записи.

        Этот метод нужен при старте каждого сегмента. Без него start_new_segment()
        падал с ошибкой:
        'ScreenRecorderProWin11' object has no attribute 'get_segment_extension'.

        Логика:
        - итоговый MKV пишем во временный MKV;
        - итоговые MP4/MOV пишем во временный фрагментированный MP4;
        - AVI и неизвестные форматы пишем во временный MKV, а при сохранении
          программа уже конвертирует/ремультиплексирует в нужный итоговый формат.

        Так старт записи не зависит от выбранного пользователем контейнера и
        не ломается из-за отсутствующего метода.
        """
        try:
            ext = str(self.format_var.get() or "mkv").lower().strip().lstrip(".")
        except Exception:
            ext = "mkv"

        if ext == "mkv":
            return "mkv"
        if ext in ("mp4", "mov"):
            # Временный MP4 пишется как fragmented MP4 через
            # append_segment_container_options(): это безопаснее обычного MP4,
            # если запись остановлена неидеально.
            return "mp4"
        # Для AVI надёжнее писать временный MKV, а финальный AVI получать на
        # этапе finalize/merge. Так сегменты меньше рискуют повредиться.
        return "mkv"
