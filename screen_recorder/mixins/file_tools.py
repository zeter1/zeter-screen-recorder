from ..shared import *
from .. import background_jobs
from ..media_export import VideoMetadata, build_trim_command, build_precise_trim_command
import math


class FileToolsMixin:
    def reveal_in_file_manager(self, path):
        """Открывает папку с видео и выделяет конкретный файл.

        Старый способ через subprocess.Popen(["explorer.exe", "/select,..."])
        на некоторых Windows 11 открывал «Документы», особенно когда путь был
        на другом диске, с пробелами или кириллицей. Поэтому для Windows сначала
        используется штатный Shell API SHOpenFolderAndSelectItems. Это именно
        API проводника для открытия папки и выбора файла.
        """
        try:
            if not path:
                messagebox.showinfo("Видео не найдено", "Сначала запиши и сохрани видео.")
                return False

            target = Path(path).expanduser()
            try:
                target = target.resolve(strict=False)
            except Exception:
                target = Path(path).expanduser()

            if os.name == "nt":
                if target.is_file():
                    return self.select_file_in_windows_explorer(target)
                if target.is_dir():
                    try:
                        os.startfile(str(target))
                        return True
                    except Exception:
                        return self.open_folder_with_explorer_fallback(target)
                messagebox.showinfo("Видео не найдено", f"Файл уже не найден:\n{target}")
                return False

            if sys.platform == "darwin":
                if target.is_file():
                    subprocess.Popen(["open", "-R", str(target)])
                    return True
                if target.is_dir():
                    subprocess.Popen(["open", str(target)])
                    return True
                messagebox.showinfo("Видео не найдено", f"Файл уже не найден:\n{target}")
                return False

            if target.is_file():
                subprocess.Popen(["xdg-open", str(target.parent)])
                return True
            if target.is_dir():
                subprocess.Popen(["xdg-open", str(target)])
                return True
            messagebox.showinfo("Видео не найдено", f"Файл уже не найден:\n{target}")
            return False
        except Exception as exc:
            messagebox.showerror("Не удалось открыть", str(exc))
            return False

    def select_file_in_windows_explorer(self, target):
        """Надёжно выделяет файл в Проводнике Windows.

        Возвращает True, если удалось хотя бы открыть нужную папку. Сначала
        пробуем SHOpenFolderAndSelectItems — это самый правильный путь. Если
        Shell API по какой-то причине недоступен, делаем fallback через
        ShellExecuteW, а затем просто открываем родительскую папку, чтобы Windows
        не уводил пользователя в «Документы».
        """
        target = Path(target)
        if not target.is_file():
            messagebox.showinfo("Видео не найдено", f"Файл уже не найден:\n{target}")
            return False

        # 1) Основной способ: Windows Shell API, без командной строки Explorer.
        try:
            shell32 = ctypes.windll.shell32
            ole32 = ctypes.windll.ole32
            co_initialized = False
            try:
                hr_init = ole32.CoInitialize(None)
                co_initialized = hr_init in (0, 1)
            except Exception:
                co_initialized = False

            pidl = None
            try:
                shell32.ILCreateFromPathW.argtypes = [wintypes.LPCWSTR]
                shell32.ILCreateFromPathW.restype = ctypes.c_void_p
                shell32.SHOpenFolderAndSelectItems.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint,
                    ctypes.c_void_p,
                    ctypes.c_uint,
                ]
                shell32.SHOpenFolderAndSelectItems.restype = ctypes.c_long
                try:
                    shell32.ILFree.argtypes = [ctypes.c_void_p]
                    shell32.ILFree.restype = None
                except Exception:
                    pass

                pidl = shell32.ILCreateFromPathW(str(target))
                if pidl:
                    hr = shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
                    if hr == 0:
                        return True
            finally:
                try:
                    if pidl:
                        shell32.ILFree(pidl)
                except Exception:
                    pass
                if co_initialized:
                    try:
                        ole32.CoUninitialize()
                    except Exception:
                        pass
        except Exception:
            pass

        # 2) Запасной способ: ShellExecuteW передаёт параметры Explorer корректнее,
        # чем subprocess с массивом аргументов.
        try:
            params = f'/select,"{str(target)}"'
            result = ctypes.windll.shell32.ShellExecuteW(None, "open", "explorer.exe", params, None, 1)
            if int(result) > 32:
                return True
        except Exception:
            pass

        # 3) Последний безопасный fallback: открываем именно родительскую папку
        # видео. Это лучше, чем попасть в «Документы».
        return self.open_folder_with_explorer_fallback(target.parent)

    def open_folder_with_explorer_fallback(self, folder):
        """Открывает конкретную папку в проводнике и не даёт провалиться в Документы."""
        try:
            folder = Path(folder)
            if not folder.exists() or not folder.is_dir():
                messagebox.showinfo("Папка не найдена", f"Папка уже не найдена:\n{folder}")
                return False
            if os.name == "nt":
                try:
                    os.startfile(str(folder))
                    return True
                except Exception:
                    result = ctypes.windll.shell32.ShellExecuteW(None, "open", str(folder), None, None, 1)
                    return int(result) > 32
            subprocess.Popen(["xdg-open", str(folder)])
            return True
        except Exception as exc:
            messagebox.showerror("Не удалось открыть папку", str(exc))
            return False

    def open_file_default_app(self, path):
        try:
            target = Path(path)
            if os.name == "nt":
                os.startfile(str(target))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return True
        except Exception as exc:
            messagebox.showerror("Не удалось открыть", str(exc))
            return False

    def open_last_output_folder(self):
        """Открывает папку с последним сохранённым видео и выделяет сам файл."""
        path = self.last_output_path
        if not path or not Path(path).exists() or not Path(path).is_file():
            messagebox.showinfo(
                "Видео не найдено",
                "Последнее сохранённое видео пока не найдено.\n\n"
                "Сначала останови запись и дождись сообщения «Файл сохранён»."
            )
            self.last_output_path = None
            self.update_after_recording_buttons()
            return
        self.reveal_in_file_manager(path)

    def open_last_log(self):
        if not self.should_write_problem_logs():
            messagebox.showinfo("Логи проблем", "Логи проблем сейчас выключены в настройках.")
            return
        path = self.last_debug_log_path or self.current_log_path
        if path and Path(path).exists():
            self.open_file_default_app(path)
        else:
            messagebox.showinfo("Лог", "Лог последней записи пока не найден.")

    def _last_output_or_warn(self):
        path = getattr(self, "last_output_path", None)
        if not path or not Path(path).is_file():
            messagebox.showinfo("Видео не найдено", "Сначала останови запись и дождись сообщения «Файл сохранён».")
            return None
        return Path(path)

    def get_ffprobe_path(self):
        """Находит bundled ffprobe, соседний с ffmpeg, либо системный ffprobe."""
        candidates = []
        bundled_probe = resolve_ffprobe_path()
        if bundled_probe:
            candidates.append(Path(bundled_probe))
        try:
            ffmpeg_path = Path(str(self.ffmpeg_path))
            probe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
            candidates.append(ffmpeg_path.with_name(probe_name))
        except Exception:
            pass
        probe_in_path = shutil.which("ffprobe")
        if probe_in_path:
            candidates.append(Path(probe_in_path))
        probe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
        candidates.extend([
            BUNDLE_DIR / probe_name,
            BUNDLE_DIR / "ffmpeg" / "bin" / probe_name,
            APP_DIR / probe_name,
            APP_DIR / "ffmpeg" / "bin" / probe_name,
        ])
        for candidate in candidates:
            try:
                if candidate.is_file():
                    return str(candidate)
            except Exception:
                continue
        return None

    def get_media_duration(self, path):
        ffprobe = self.get_ffprobe_path()
        if not ffprobe:
            return None
        try:
            result = self.run_managed_process(
                [ffprobe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="ignore", timeout=20, creationflags=self.creation_flags(),
            )
            duration = float((result.stdout or "").strip())
            return duration if result.returncode == 0 and math.isfinite(duration) and duration > 0 else None
        except Exception:
            return None

    def cancel_media_jobs(self):
        """Cancel GUI delivery; managed process shutdown retains ownership."""
        background_jobs.cancel(self, "_export_job", "_export_in_progress")
        background_jobs.cancel(self, "_trim_probe_job", "_trim_probe_in_progress")

    def _run_export_in_thread(self, command, out_path, busy_text, done_text):
        """Run export on an owned background job, publish only a validated candidate."""
        if background_jobs.busy(self, "_export_job", "_export_in_progress") or getattr(self, "_exiting", False):
            return
        desired = Path(out_path)
        command_snapshot = tuple(command)

        def worker(job):
            job.check_active(self)
            with tempfile.TemporaryDirectory(prefix=".export_", dir=desired.parent) as stage:
                candidate = Path(stage) / desired.name
                export_command = list(command_snapshot)
                export_command[-1] = str(candidate)
                process = self.start_managed_process(
                    export_command, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                    encoding="utf-8", errors="replace", creationflags=self.creation_flags(),
                )
                try:
                    job.check_active(self)
                    _, stderr = process.communicate(timeout=1800)
                except BaseException:
                    self.terminate_process_tree(process, name="export")
                    raise
                finally:
                    self._release_finished_media_process(process)
                if process.returncode != 0:
                    raise RuntimeError(f"FFmpeg завершился с ошибкой {process.returncode}: {(stderr or '')[-3000:]}")
                job.check_active(self)
                self.validate_media_file(candidate, label="результат экспорта")
                target = desired
                counter = 2
                while True:
                    job.check_active(self)
                    try:
                        if os.name == "nt":
                            os.rename(candidate, target)
                        else:
                            os.link(candidate, target)
                        break
                    except FileExistsError:
                        target = desired.with_name(f"{desired.stem} ({counter}){desired.suffix}")
                        counter += 1
                return target

        def deliver(published, error):
            if published is not None:
                self.status_var.set(done_text.replace(str(out_path), str(published)))
                self.reveal_in_file_manager(published)
            else:
                self.status_var.set("Не удалось выполнить экспорт.")
                messagebox.showerror("Ошибка экспорта", error or "FFmpeg не создал файл.")

        def failed(exc):
            self.status_var.set("Не удалось запустить или отследить экспорт.")
            messagebox.showerror("Ошибка экспорта", str(exc))

        background_jobs.start(self, "_export_job", "_export_in_progress",
                              name="media_export", prepare=lambda: self.status_var.set(busy_text),
                              worker=worker, deliver=deliver, failed=failed)

    def make_gif_from_last_output(self):
        if background_jobs.busy(self, "_trim_probe_job", "_trim_probe_in_progress"):
            return
        src = self._last_output_or_warn()
        if not src:
            return
        out_path = src.with_name(src.stem + ".gif")
        fps = 15
        # Двухпроходный палитровый GIF — заметно качественнее наивного.
        vf = (f"fps={fps},scale=640:-1:flags=lanczos,split[s0][s1];"
              f"[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3")
        command = [self.ffmpeg_path, "-y", "-hide_banner", "-loglevel", "warning",
                   "-i", str(src), "-vf", vf, "-loop", "0", str(out_path)]
        self._run_export_in_thread(command, out_path, "Делаю GIF...", f"GIF готов: {out_path}")

    def get_video_metadata(self, path: Path) -> VideoMetadata:
        """Worker-only probe with process ownership and a bounded timeout."""
        ffprobe = self.get_ffprobe_path()
        if not ffprobe or getattr(self, "_exiting", False):
            raise RuntimeError("FFprobe unavailable or application closing")
        process = self.start_managed_process(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
             "format=duration:stream=codec_name", "-of", "json", str(path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", creationflags=self.creation_flags(),
        )
        try:
            if getattr(self, "_exiting", False):
                raise RuntimeError("Application closing")
            stdout, stderr = process.communicate(timeout=10)
            if process.returncode != 0:
                raise RuntimeError((stderr or "FFprobe failed")[-2000:])
            return VideoMetadata.from_probe(json.loads(stdout))
        except BaseException:
            self.terminate_process_tree(process, name="trim_probe")
            raise
        finally:
            self._release_finished_media_process(process)

    def _release_finished_media_process(self, process):
        # Do not discard ownership/streams while termination is unconfirmed.
        if getattr(process, "returncode", None) is None:
            return
        self.unregister_child_process(process)
        for stream in (getattr(process, "stdout", None), getattr(process, "stderr", None)):
            if stream is not None:
                try:
                    stream.close()
                except OSError as exc:
                    self.log_exception("media_stream_close", exc)

    def trim_last_output_precise_dialog(self):
        return self.trim_last_output_dialog(precise=True)

    def trim_last_output_dialog(self, *, precise=False):
        if (background_jobs.busy(self, "_trim_probe_job", "_trim_probe_in_progress")
                or background_jobs.busy(self, "_export_job", "_export_in_progress")
                or getattr(self, "_exiting", False)):
            return
        src = self._last_output_or_warn()
        if not src:
            return

        def worker(job):
            job.check_active(self)
            metadata = self.get_video_metadata(src)
            job.check_active(self)
            return metadata

        def deliver(metadata, error):
            if metadata is None:
                self.status_var.set("Не удалось проверить видео.")
                messagebox.showerror("Обрезка", error or "Не удалось определить длительность и кодек.")
            elif precise:
                self._show_trim_dialog(src, metadata, precise=True)
            else:
                self._show_trim_dialog(src, metadata)

        def failed(exc):
            self.status_var.set("Не удалось запустить или отследить проверку видео.")
            messagebox.showerror("Обрезка", str(exc))

        background_jobs.start(self, "_trim_probe_job", "_trim_probe_in_progress",
                              name="trim_probe",
                              prepare=lambda: self.status_var.set("Проверяю длительность и кодек видео..."),
                              worker=worker, deliver=deliver, failed=failed)

    def _show_trim_dialog(self, src: Path, metadata: VideoMetadata, *, precise=False):
        from tkinter import simpledialog
        info = f"Длительность: {metadata.duration:.1f} сек.\n"
        if precise:
            info += "Точный режим: перекодирование в H.264/AAC MP4, может занять время.\n"
        head = simpledialog.askfloat("Обрезать концы", info + "Сколько секунд убрать с начала?",
                                     initialvalue=0, minvalue=0, parent=self.root)
        if head is None or getattr(self, "_exiting", False):
            self.status_var.set("Обрезка отменена.")
            return
        tail = simpledialog.askfloat("Обрезать концы", "Сколько секунд убрать с конца?" if precise else "Сколько секунд убрать с конца? (точность зависит от ключевых кадров)",
                                     initialvalue=0, minvalue=0, parent=self.root)
        if tail is None or getattr(self, "_exiting", False):
            self.status_var.set("Обрезка отменена.")
            return
        out_path = src.with_name(src.stem + (" (точная обрезка).mp4" if precise else " (обрезано)" + src.suffix))
        try:
            if precise:
                command = build_precise_trim_command(self.ffmpeg_path, src, out_path, metadata, head, tail)
            else:
                command = build_trim_command(self.ffmpeg_path, src, out_path, metadata,
                                             head, tail, self.MP4_VIDEO_TRACK_TIMESCALE)
        except ValueError:
            self.status_var.set("Обрезка отменена.")
            messagebox.showwarning("Обрезка", "Некорректные границы: после обрезки должно остаться видео.")
            return
        self._run_export_in_thread(command, out_path, "Обрезаю видео...", f"Готово: {out_path}")

    def update_after_recording_buttons(self):
        try:
            output_exists = bool(self.last_output_path and Path(self.last_output_path).is_file())
            result_menu = getattr(self, "result_more_menu", None)
            if result_menu is not None:
                output_exists = output_exists and self.result_has_video
                output_state = "normal" if output_exists else "disabled"
                self.open_video_button.configure(state=output_state)
                result_menu.entryconfigure(0, state=output_state)
                result_menu.entryconfigure(1, state=output_state)
                log_exists = self.last_debug_log_path and Path(self.last_debug_log_path).exists()
                result_menu.entryconfigure(2, state="normal" if log_exists else "disabled")
                result_menu.entryconfigure(3, state="normal" if self.result_detail else "disabled")
                result_menu.entryconfigure(4, state=output_state)
            if self.open_output_folder_button is not None:
                self.open_output_folder_button.configure(state="normal" if output_exists else "disabled")
            if "history_more" in vars(self):
                self._latest_output_exists = output_exists
                self.update_recent_actions()
            for btn in (self.make_gif_button, self.trim_button):
                if btn is not None:
                    btn.configure(state="normal" if output_exists else "disabled")
        except Exception:
            pass
        try:
            log_exists = bool(self.last_debug_log_path and Path(self.last_debug_log_path).exists())
            if self.open_log_button is not None:
                self.open_log_button.configure(state="normal" if log_exists else "disabled")
        except Exception:
            pass
        try:
            if self.annotation_overlay is not None:
                self.annotation_overlay.update_record_controls()
        except Exception:
            pass
