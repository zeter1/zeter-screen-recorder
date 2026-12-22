import stat
from ..shared import *
from .. import diagnostic_reports, gui_dispatch


class ProblemLogsMixin:
    def _read_problem_log_setting(self, setting_key, var_name, default):
        """Читает Tk-переменную только из GUI-потока, иначе обычный dict."""
        gui_thread_ident = getattr(self, "gui_thread_ident", None)
        is_gui_thread = gui_thread_ident is None or threading.get_ident() == gui_thread_ident
        if is_gui_thread:
            try:
                var = getattr(self, var_name, None)
                if var is not None:
                    value = var.get()
                    settings = getattr(self, "settings", None)
                    if isinstance(settings, dict):
                        settings[setting_key] = value
                    return value
            except Exception:
                pass
        try:
            settings = getattr(self, "settings", None)
            if isinstance(settings, dict) and setting_key in settings:
                return settings.get(setting_key, default)
        except Exception:
            pass
        try:
            if SETTINGS_PATH.exists():
                raw_settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                if setting_key in raw_settings:
                    return raw_settings.get(setting_key, default)
        except Exception:
            pass
        return default

    def should_write_problem_logs(self):
        """Главный переключатель логов проблем.

        До создания Tk-переменных пытаемся прочитать settings.json напрямую.
        Это важно для самого раннего старта, когда setup_diagnostic_logging()
        вызывается раньше load_settings().
        """
        return bool(self._read_problem_log_setting(
            "problem_logs_enabled",
            "problem_logs_enabled_var",
            True,
        ))

    @staticmethod
    def _coerce_number(value, default, minimum, maximum, allow_float=False):
        try:
            raw = str(value).strip().replace(",", ".")
            match = re.search(r"-?\d+(?:\.\d+)?", raw)
            number = float(match.group(0)) if match else float(default)
        except Exception:
            number = float(default)
        if number < minimum:
            number = minimum
        if number > maximum:
            number = maximum
        return float(number) if allow_float else int(round(number))

    def get_problem_logs_retention_days(self):
        return self._coerce_number(
            self._read_problem_log_setting(
                "problem_logs_retention_days",
                "problem_logs_retention_days_var",
                "120",
            ),
            default=120,
            minimum=0,
            maximum=3650,
        )

    def get_problem_logs_error_retention_days(self):
        return self._coerce_number(
            self._read_problem_log_setting(
                "problem_logs_error_retention_days",
                "problem_logs_error_retention_days_var",
                "120",
            ),
            default=120,
            minimum=0,
            maximum=3650,
        )

    def get_problem_log_file_limit_bytes(self):
        mb = self._coerce_number(
            self._read_problem_log_setting(
                "problem_logs_max_file_mb",
                "problem_logs_max_file_mb_var",
                "2",
            ),
            default=2.0,
            minimum=0.2,
            maximum=20.0,
            allow_float=True,
        )
        return int(float(mb) * 1024 * 1024)

    def keep_successful_problem_logs(self):
        return bool(self._read_problem_log_setting(
            "problem_logs_keep_successful",
            "problem_logs_keep_successful_var",
            True,
        ))

    def get_current_recording_log_path(self):
        """Путь для подробного лога текущей записи.

        Если логи проблем выключены, возвращаем os.devnull. Так существующая
        логика записи FFmpeg не ломается, но реальные .txt-файлы не создаются.
        """
        if not self.should_write_problem_logs():
            return os.devnull
        return self.current_log_path or (LOGS_DIR / "recording_log.txt")

    def on_problem_logs_setting_changed(self, *_args):
        try:
            self._session_log_max_file_bytes = self.get_problem_log_file_limit_bytes()
            self.update_problem_logs_status_text()
        except Exception:
            pass
        self.schedule_save_settings()

    def update_problem_logs_status_text(self):
        if (not hasattr(self, "problem_logs_status_var") or not self.running
                or self._exiting or self.problem_log_size_pending):
            return
        enabled = "включены" if self.should_write_problem_logs() else "выключены"
        self.problem_logs_status_var.set(f"Логи {enabled}.")
        notebook = getattr(self, "settings_notebook", None)
        if (notebook is None or notebook.select() != str(self.settings_logs_tab)
                or not self.running or self._exiting or self.problem_log_size_pending):
            return
        token = object()
        self._problem_log_size_token = token
        self.problem_log_size_pending = True
        try:
            self.problem_logs_status_var.set(f"Логи {enabled}. Подсчитываю объём…")
            if self._exiting or not self.running:
                self._problem_log_size_token = None
                self.problem_log_size_pending = False
                return
            threading.Thread(target=self.measure_problem_log_size, args=(token,),
                             name="recorder-log-size", daemon=True).start()
        except Exception as exc:
            self._problem_log_size_token = None
            self.problem_log_size_pending = False
            gui_dispatch.report_error(self, "start_problem_log_size", exc)
            if self.running and not self._exiting:
                try:
                    self.problem_logs_status_var.set(f"Логи {enabled}. Не удалось подсчитать объём.")
                except Exception as status_exc:
                    gui_dispatch.report_error(self, "problem_log_size_status", status_exc)

    def measure_problem_log_size(self, token=None):
        count = total = 0
        try:
            if LOGS_DIR.is_dir():
                for item in LOGS_DIR.iterdir():
                    count += 1
                    total += self._path_size_bytes(item)
        except Exception as exc:
            total = None
            gui_dispatch.report_error(self, "measure_problem_log_size", exc)
        self.hotkey_action_queue.put(("problem_log_size", count, total, token))

    def apply_problem_log_size(self, count, total, token=None):
        if (not self.problem_log_size_pending
                or token is not getattr(self, "_problem_log_size_token", None)):
            return
        self._problem_log_size_token = None
        self.problem_log_size_pending = False
        if self._exiting or not self.running:
            return
        enabled = "включены" if self.should_write_problem_logs() else "выключены"
        if total is None:
            self.problem_logs_status_var.set(f"Логи {enabled}. Не удалось подсчитать объём.")
            return
        self.problem_logs_status_var.set(
            f"Логи {enabled}. Объектов: {count}. Примерный размер: {total / (1024 * 1024):.2f} МБ."
        )

    def open_problem_logs_folder(self):
        try:
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            self.open_folder_with_explorer_fallback(LOGS_DIR)
            self.update_problem_logs_status_text()
        except Exception as exc:
            messagebox.showerror("Логи проблем", f"Не удалось открыть папку логов:\n{exc}")

    def cleanup_problem_logs_on_start(self):
        try:
            if not self.should_write_problem_logs():
                return
            if not bool(self._read_problem_log_setting(
                "problem_logs_cleanup_on_start",
                "problem_logs_cleanup_on_start_var",
                True,
            )):
                return
            self.start_problem_log_cleanup(reason="auto_start")
        except Exception as exc:
            try:
                self.diagnostic_log("cleanup_problem_logs_on_start_failed", {"error": repr(exc)}, level="WARN")
            except Exception:
                pass

    def cleanup_problem_logs_manual(self):
        self.start_problem_log_cleanup(reason="manual")

    def start_problem_log_cleanup(self, reason="manual", delete_all=False):
        if self.problem_log_cleanup_should_stop():
            return
        if getattr(self, "_problem_log_cleanup_token", None) is not None:
            return
        # Снимок Tk-настроек принадлежит GUI. Worker не читает переменные Tk.
        retention = (self.get_problem_logs_retention_days(), self.get_problem_logs_error_retention_days())
        if self.problem_log_cleanup_should_stop() or getattr(self, "_problem_log_cleanup_token", None) is not None:
            return
        token = object()
        self._problem_log_cleanup_token = token
        try:
            worker = threading.Thread(target=self.problem_log_cleanup_worker,
                                      args=(token, reason, delete_all, retention),
                                      name="recorder-log-cleanup", daemon=True)
            self._problem_log_cleanup_thread = worker
            worker.start()
        except Exception as exc:
            self._problem_log_cleanup_token = None
            self._problem_log_cleanup_thread = None
            gui_dispatch.report_error(self, "start_problem_log_cleanup", exc)
            if reason != "auto_start" and self.running and not self._exiting:
                messagebox.showerror("Логи проблем", "Не удалось запустить очистку логов.")

    def problem_log_cleanup_worker(self, token, reason, delete_all, retention):
        try:
            stats = self.cleanup_problem_logs(reason=reason, delete_all=delete_all,
                                             retention_days=retention, stop_if_busy=True)
        except Exception as exc:
            stats = {"errors": 1}
            gui_dispatch.report_error(self, "problem_log_cleanup_worker", exc)
        self.hotkey_action_queue.put(("problem_log_cleanup_finished", token, reason, stats))

    def finish_problem_log_cleanup(self, token, reason, stats):
        if token is None or getattr(self, "_problem_log_cleanup_token", None) is not token:
            return
        self._problem_log_cleanup_token = None
        self._problem_log_cleanup_thread = None
        if getattr(self, "_exiting", False) or not self.running:
            return
        try:
            self.update_problem_logs_status_text()
        except Exception as exc:
            gui_dispatch.report_error(self, "finish_problem_log_cleanup_status", exc)
        if reason == "auto_start" or self._exiting or not self.running:
            return
        if stats.get("errors"):
            messagebox.showwarning("Логи проблем", "Очистка завершена с ошибками. Часть логов могла остаться.")
        elif stats.get("cancelled"):
            messagebox.showinfo("Логи проблем", "Очистка прервана, чтобы не мешать записи или диагностике. Оставшиеся логи сохранены.")
        else:
            messagebox.showinfo(
                "Логи проблем",
                "Очистка старых логов завершена.\n\n"
                f"Удалено объектов: {stats.get('deleted', 0)}\n"
                f"Освобождено: {stats.get('freed_mb', 0.0):.2f} МБ\n"
                f"Оставлено объектов: {stats.get('kept', 0)}"
            )

    def delete_all_problem_logs_prompt(self):
        try:
            if not LOGS_DIR.exists():
                messagebox.showinfo("Логи проблем", "Папка логов пока не создана.")
                return
            if not messagebox.askyesno(
                "Удалить все логи?",
                "Удалить все файлы и папки внутри «Логи проблем»?\n\n"
                "Текущая активная запись, если она есть, не удаляется."
            ):
                return
            self.start_problem_log_cleanup(reason="manual_delete_all", delete_all=True)
        except Exception as exc:
            messagebox.showerror("Логи проблем", f"Не удалось удалить логи:\n{exc}")

    def _path_size_bytes(self, path):
        try:
            path = Path(path)
            if path.is_file():
                return path.stat().st_size
            total = 0
            if path.is_dir():
                for child in path.rglob("*"):
                    try:
                        if child.is_file():
                            total += child.stat().st_size
                    except Exception:
                        pass
            return total
        except Exception:
            return 0

    def _problem_log_item_age_days(self, path):
        """Возраст лог-объекта в днях: сначала дата из имени, потом mtime."""
        try:
            name = Path(path).name
            match = re.search(r"(\d{4}-\d{2}-\d{2})[_ -](\d{2})-(\d{2})-(\d{2})", name)
            if match:
                dt = datetime.strptime(
                    f"{match.group(1)} {match.group(2)}:{match.group(3)}:{match.group(4)}",
                    "%Y-%m-%d %H:%M:%S",
                )
                return max(0.0, (datetime.now() - dt).total_seconds() / 86400.0)
        except Exception:
            pass
        try:
            return max(0.0, (time.time() - Path(path).stat().st_mtime) / 86400.0)
        except Exception:
            return 0.0

    def _problem_log_folder_has_errors(self, folder):
        """True for error/warning evidence, False for clean, raise on unreadable evidence."""
        folder = Path(folder)
        # 04 has a known descriptive header followed by actual error sections.
        error_file = folder / "04_ошибки_и_трейсы.txt"
        try:
            self._problem_log_path_info(error_file)
        except FileNotFoundError:
            pass
        else:
            unknown = False
            with error_file.open(encoding="utf-8-sig") as stream:
                for line in stream:
                    line = line.strip()
                    if not line or line == "Ошибки, исключения и предупреждения, которые важны для исправления программы.":
                        continue
                    if (line.startswith("context=") and line[8:].strip()
                            or any(word in line.casefold() for word in
                                   ("traceback", "exception", "error", "ошиб", "не удалось", "failed", "timeout"))):
                        return True
                    unknown = True
            if unknown:
                raise ValueError("Unrecognized error file contents")

        summary = folder / "00_прочитать_нейросети_сначала.txt"
        try:
            self._problem_log_path_info(summary)
        except FileNotFoundError:
            pass
        else:
            # Current format: prose header, JSON object, prose instructions.
            with summary.open(encoding="utf-8-sig") as stream:
                text = stream.read(2_000_001)
            if len(text) > 2_000_000:
                raise ValueError("Oversized log summary: classification unknown")
            start = re.search(r"(?m)^\s*\{", text)
            if start:
                data, end = json.JSONDecoder().raw_decode(text, start.end()-1)
                tail = text[end:].strip()
                if tail and not tail.startswith("ПРАВИЛА ДЛЯ CHATGPT:"):
                    raise ValueError("Unexpected content after session summary")
                session = data.get("session")
                health = data.get("health")
                if not isinstance(session, dict) or not isinstance(health, dict):
                    raise ValueError("Invalid session summary")
                error = session.get("error_text")
                count = health.get("error_or_warning_sections_in_04")
                outcome = session.get("outcome", "")
                if not isinstance(error, str) or type(count) is not int or count < 0 or not isinstance(outcome, str):
                    raise ValueError("Invalid error evidence in session summary")
                if error.strip() or count or any(word in outcome.casefold() for word in
                                                ("ошиб", "не удалось", "failed", "error", "warning", "предупрежд")):
                    return True
                recent = data.get("important_recent_events", [])
                if not isinstance(recent, list):
                    raise ValueError("Invalid recent event summary")
                for event in recent:
                    if not isinstance(event, dict) or not isinstance(event.get("level"), str):
                        raise ValueError("Invalid recent event")
                    if event["level"].upper() in {"WARN", "WARNING", "ERROR", "CRITICAL", "FATAL"}:
                        return True
                    if event["level"].upper() not in {"INFO", "DEBUG", "TRACE"}:
                        raise ValueError("Unknown recent event level")
            else:
                # Legacy plain text: an empty field never overrides other evidence.
                matches = re.findall(r"(?im)^\s*error_text\s*:[ \t]*(.*)$", text)
                if any(value.strip() for value in matches):
                    return True
                remaining = re.sub(r"(?im)^\s*error_text\s*:[ \t]*$", "", text)
                if any(word in remaining.casefold() for word in
                       ("ошибка сохранения", "не удалось", "exception", "failed", "timeout")):
                    return True
                if not matches:
                    raise ValueError("Unrecognized log summary")

        events = folder / "01_события_записи.jsonl"
        try:
            self._problem_log_path_info(events)
        except FileNotFoundError:
            return False
        # Stream to EOF; malformed/truncated records are not a clean classification.
        with events.open(encoding="utf-8-sig") as stream:
            for line in stream:
                if not line.strip():
                    continue
                entry = json.loads(line)
                if not isinstance(entry, dict) or not isinstance(entry.get("level"), str):
                    raise ValueError("Invalid log event")
                level = entry["level"].upper()
                if level in {"WARN", "WARNING", "ERROR", "CRITICAL", "FATAL"}:
                    return True
                if level not in {"DEBUG", "INFO", "TRACE"}:
                    raise ValueError("Unknown log level")
        return False

    @staticmethod
    def _problem_log_path_info(path):
        """Reject every reparse point, symlink, and non-regular filesystem object."""
        info = Path(path).lstat()
        if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))):
            raise OSError(f"Unsafe problem log path: {path}")
        return info

    @staticmethod
    def _problem_log_identity(info):
        return (info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode))

    def _problem_log_root_identity(self, root):
        root = Path(root)
        if not root.is_absolute() or ".." in root.parts:
            raise OSError("Unsafe problem log root")
        # A non-reparse leaf alone is insufficient if an ancestor redirects it.
        for path in (*reversed(root.parents), root):
            info = self._problem_log_path_info(path)
            if not stat.S_ISDIR(info.st_mode):
                raise OSError(f"Problem log root is not a directory: {path}")
        return self._problem_log_identity(info)

    def _problem_log_tree_snapshot(self, root, root_identity, path):
        """Validate direct containment and all descendants before any deletion."""
        if self._problem_log_root_identity(root) != root_identity:
            raise OSError("Problem log root changed")
        path = Path(path)
        if path.parent != root or path == root:
            raise OSError(f"Path outside problem log root: {path}")
        pending = [path]
        seen = {}
        while pending:
            item = pending.pop()
            if item != path and self._problem_log_identity(self._problem_log_path_info(item.parent)) != seen[item.parent]:
                raise OSError(f"Problem log parent changed: {item.parent}")
            info = self._problem_log_path_info(item)
            if info.st_dev != root_identity[0]:
                raise OSError(f"Problem log volume changed: {item}")
            ident = self._problem_log_identity(info)
            if stat.S_ISDIR(info.st_mode):
                seen[item] = ident
                for child in item.iterdir():
                    pending.append(child)
                    if len(seen) + len(pending) > 100_000:
                        raise OSError("Problem log tree exceeds validation limit")
            else:
                seen[item] = (*ident, info.st_size, info.st_mtime_ns)
        if self._problem_log_root_identity(root) != root_identity:
            raise OSError("Problem log root changed during scan")
        return seen

    def _problem_log_protected_paths(self, include_current=True):
        active = list(getattr(self, "diagnostic_log_paths", ()) or ())
        if active:
            active.append(Path(LOGS_DIR) / "diagnostic_latest.txt")
        if include_current and getattr(self, "current_session_log_dir", None):
            active.append(self.current_session_log_dir)
        result = set()
        for value in active:
            path = Path(value).absolute()
            result.add(path)
            result.add(path.resolve(strict=False))
        return result

    @staticmethod
    def _problem_log_path_is_protected(path, protected):
        if not protected:
            return False
        resolved = path.resolve(strict=False)
        return any(candidate == active or candidate in active.parents
                   for candidate in (path, resolved) for active in protected)

    def _remove_checked_problem_log(self, root, root_identity, path, snapshot):
        """Last identity check; success requires confirmed disappearance."""
        if self._problem_log_root_identity(root) != root_identity:
            raise OSError("Problem log root changed before deletion")
        info = self._problem_log_path_info(path)
        stamp = self._problem_log_identity(info)
        if stat.S_ISREG(info.st_mode):
            stamp = (*stamp, info.st_size, info.st_mtime_ns)
        if stamp != snapshot[path]:
            raise OSError(f"Problem log identity changed before deletion: {path}")
        if snapshot[path][2] == stat.S_IFDIR:
            shutil.rmtree(path)
        else:
            path.unlink()
        try:
            path.lstat()
        except FileNotFoundError:
            return
        raise OSError(f"Problem log still exists after deletion: {path}")

    @staticmethod
    def _is_owned_problem_log_item(path):
        """Разрешает автоочистке только имена, создаваемые этой программой."""
        path = Path(path)
        name = path.name
        try:
            if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
                return False
        except Exception:
            return False
        if path.is_dir():
            return bool(re.fullmatch(
                r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?: \(\d+\))?",
                name,
            ))
        if name in {"diagnostic_latest.txt", "recording_log.txt"}:
            return True
        return bool(re.fullmatch(
            r"diagnostic_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-\d{3}_pid\d+\.txt",
            name,
        ))

    def cleanup_problem_logs(self, reason="manual", delete_all=False, retention_days=None, stop_if_busy=False):
        """Retention/delete-all only inside the validated local log root."""
        stats = {
            "reason": reason, "delete_all": bool(delete_all),
            "deleted": 0, "kept": 0, "skipped_unrecognized": 0,
            "skipped_unrecognized_names": [], "errors": 0, "error_details": [],
            "freed_bytes": 0, "freed_mb": 0.0,
        }
        def should_stop():
            # The known post-save worker may still be writing an older session.
            return (getattr(self, "post_diagnostics_running", False)
                    or (stop_if_busy and self.problem_log_cleanup_should_stop()))

        def record_error(path, exc):
            stats["errors"] += 1
            if len(stats["error_details"]) < 20:
                stats["error_details"].append({"path": str(path), "error": repr(exc)})

        root = Path(LOGS_DIR).absolute()
        try:
            try:
                root.lstat()
            except FileNotFoundError:
                return stats
            root_identity = self._problem_log_root_identity(root)
            protected = self._problem_log_protected_paths()
            normal_days, error_days = retention_days if retention_days is not None else (
                self.get_problem_logs_retention_days(), self.get_problem_logs_error_retention_days())
            stats["normal_retention_days"] = normal_days
            stats["error_retention_days"] = error_days

            for path in list(root.iterdir()):
                if should_stop():
                    stats["cancelled"] = True
                    break
                try:
                    if self._problem_log_path_is_protected(path, protected | self._problem_log_protected_paths()):
                        stats["kept"] += 1
                        continue
                    if not delete_all:
                        if not self._is_owned_problem_log_item(path):
                            stats["kept"] += 1
                            stats["skipped_unrecognized"] += 1
                            if len(stats["skipped_unrecognized_names"]) < 20:
                                stats["skipped_unrecognized_names"].append(path.name)
                            continue
                        if path.name == "diagnostic_latest.txt":
                            stats["kept"] += 1
                            continue
                        age_days = self._problem_log_item_age_days(path)
                        keep_normal = normal_days <= 0 or age_days <= normal_days
                        keep_error = error_days <= 0 or age_days <= error_days
                        # Validate before reading error evidence or calculating size.
                        if keep_normal and keep_error:
                            stats["kept"] += 1
                            continue
                    snapshot = self._problem_log_tree_snapshot(root, root_identity, path)
                    if not delete_all:
                        keep = keep_normal
                        if keep_normal != keep_error and snapshot[path][2] == stat.S_IFDIR:
                            keep = keep_error if self._problem_log_folder_has_errors(path) else keep_normal
                        if keep:
                            stats["kept"] += 1
                            continue
                    size = self._path_size_bytes(path)
                    if should_stop():
                        stats["cancelled"] = True
                        break
                    if self._problem_log_tree_snapshot(root, root_identity, path) != snapshot:
                        raise OSError(f"Problem log changed before deletion: {path}")
                    if self._problem_log_path_is_protected(path, protected | self._problem_log_protected_paths()):
                        stats["kept"] += 1
                        continue
                    if should_stop():
                        stats["cancelled"] = True
                        break
                    self._remove_checked_problem_log(root, root_identity, path, snapshot)
                    stats["deleted"] += 1
                    stats["freed_bytes"] += size
                except Exception as exc:
                    record_error(path, exc)
        except Exception as exc:
            record_error(root, exc)
        stats["freed_mb"] = stats["freed_bytes"] / (1024 * 1024)
        try:
            self.diagnostic_log("cleanup_problem_logs_finish", stats, level="WARN" if stats["errors"] else "INFO")
        except Exception as exc:
            gui_dispatch.report_error(self, "cleanup_problem_logs_diagnostics", exc)
        return stats

    def problem_log_cleanup_should_stop(self):
        return bool(getattr(self, "_exiting", False) or not getattr(self, "running", True)
                    or getattr(self, "is_starting", False) or getattr(self, "is_recording", False)
                    or getattr(self, "is_finalizing", False))

    def maybe_delete_successful_session_logs(self):
        """Release log ownership only after confirmed deletion of the session folder."""
        try:
            if self.keep_successful_problem_logs() or getattr(self, "_session_log_accepts_live_events", False):
                return False
            folder = self.current_session_log_dir
            if not folder:
                return False
            original_owner = getattr(self, "_session_log_owner_id", None)
            folder = Path(folder).absolute()
            root = Path(LOGS_DIR).absolute()
            if folder.parent != root:
                raise OSError("Session log outside log root")
            root_identity = self._problem_log_root_identity(root)
            if self._problem_log_path_is_protected(folder, self._problem_log_protected_paths(include_current=False)):
                raise OSError("Session log contains active diagnostic paths")
            try:
                folder.lstat()
            except FileNotFoundError:
                pass
            else:
                if not self._is_owned_problem_log_item(folder):
                    raise OSError("Unrecognized session log folder")
                snapshot = self._problem_log_tree_snapshot(root, root_identity, folder)
                if snapshot[folder][2] != stat.S_IFDIR:
                    raise OSError("Session log is not a directory")
                if self._problem_log_tree_snapshot(root, root_identity, folder) != snapshot:
                    raise OSError("Session log changed before deletion")
                if (Path(self.current_session_log_dir).absolute() != folder
                        or getattr(self, "_session_log_owner_id", None) != original_owner
                        or getattr(self, "_session_log_accepts_live_events", False)
                        or self._problem_log_path_is_protected(folder, self._problem_log_protected_paths(include_current=False))):
                    raise OSError("Session log ownership changed")
                self._remove_checked_problem_log(root, root_identity, folder, snapshot)
            if (Path(self.current_session_log_dir).absolute() != folder
                    or getattr(self, "_session_log_owner_id", None) != original_owner):
                return False
            self.current_session_log_dir = None
            self.session_summary_path = None
            self.session_events_path = None
            self.session_ffmpeg_path = None
            self.session_errors_path = None
            self.session_settings_path = None
            self.session_ai_smoothness_path = None
            self.session_ffmpeg_progress_path = None
            self.session_performance_path = None
            self.session_frame_content_path = None
            self.session_auto_stutter_path = None
            self.session_source_manifest_path = None
            self.session_source_snapshot_path = None
            self.session_ai_prompt_path = None
            self.session_clock_alignment_path = None
            self.session_timing_detail_path = None
            self.session_audio_sync_path = None
            self.current_log_path = None
            self.last_debug_log_path = None
            self._session_log_accepts_live_events = False
            self._session_log_owner_id = None
        except Exception as exc:
            gui_dispatch.report_error(self, "maybe_delete_successful_session_logs", exc)
            return False
        try:
            self.update_problem_logs_status_text()
        except Exception as exc:
            gui_dispatch.report_error(self, "deleted_problem_logs_status", exc)
        return True

    def setup_diagnostic_logging(self):
        """Создаёт компактный общий лог запуска в папке «Логи проблем»."""
        try:
            if getattr(self, "_diagnostic_logging_initialized", False):
                return
            self._diagnostic_logging_initialized = True
            # На самом раннем старте self.settings ещё не загружен, поэтому
            # читаем settings.json напрямую. Если пользователь выключил логи,
            # общий diagnostic_*.txt тоже не создаём.
            try:
                if SETTINGS_PATH.exists():
                    raw_settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                    if raw_settings.get("problem_logs_enabled") is False:
                        self.diagnostic_log_paths = []
                        return
            except Exception:
                pass
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            latest = LOGS_DIR / "diagnostic_latest.txt"
            archived = LOGS_DIR / f"diagnostic_{self.diagnostic_session_id}.txt"
            # Полный лог храним только один раз. Раньше latest и archived были
            # идентичными копиями и удваивали вес каждой сессии.
            self.diagnostic_log_paths = [archived]
            # В v9 текстовый header строился выражением с соседними строковыми
            # литералами и `* 90`; из-за приоритета операций весь блок мог
            # повториться десятки раз. Теперь файл от первой строки — чистый JSONL.
            first_entry = {
                "time": datetime.now().isoformat(timespec="milliseconds"),
                "level": "INFO",
                "uptime_sec": 0.0,
                "thread": threading.current_thread().name,
                "event": "diagnostic_session_start",
                "data": {
                    "session_id": self.diagnostic_session_id,
                    "app_name": APP_NAME,
                    "app_build": APP_BUILD,
                    "diagnostic_schema": DIAGNOSTIC_SCHEMA,
                    "started_from_windows_startup": getattr(self, "started_from_windows_startup", False),
                    "arguments": [str(arg) for arg in sys.argv[1:]],
                    "log_folder": str(LOGS_DIR),
                    "problem_logs_folder_name": PROBLEM_LOGS_FOLDER_NAME,
                    "ai_hint": (
                        "Сначала ERROR/WARN, затем hotkey_*, screenshot_*, capture_region_* "
                        "и последние события перед сбоем."
                    ),
                },
            }
            with open(archived, "w", encoding="utf-8", errors="ignore") as log:
                log.write(json.dumps(first_entry, ensure_ascii=False, separators=(",", ":")) + "\n")
            latest.write_text(
                f"{APP_TITLE} — УКАЗАТЕЛЬ ПОСЛЕДНЕГО ДИАГНОСТИЧЕСКОГО ЛОГА\n"
                f"current_log={archived.name}\n"
                f"session_id={self.diagnostic_session_id}\n"
                f"app_build={APP_BUILD}\n"
                "Полный лог хранится только в current_log, чтобы не удваивать размер папки.\n",
                encoding="utf-8",
            )
        except Exception:
            pass

    @staticmethod
    def safe_log_folder_name(value):
        """Безопасное имя папки/файла для Windows с сохранением даты и смысла."""
        try:
            text = str(value or "").strip()
            text = re.sub(r'[<>:"/\\|?*]+', "-", text)
            text = re.sub(r"\s+", " ", text).strip(" .")
            return text[:150] or datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        except Exception:
            return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    def create_recording_problem_log_folder(self):
        """Создаёт папку логов конкретной записи и базовые файлы для нейросети."""
        # До первого обращения к диску исключаем запись в файлы прошлой сессии.
        self._session_log_accepts_live_events = False
        self._session_log_owner_id = None
        self.current_session_log_dir = None
        self.session_summary_path = None
        self.session_events_path = None
        self.session_ffmpeg_path = None
        self.current_log_path = None
        self.session_errors_path = None
        self.session_settings_path = None
        self.session_ai_smoothness_path = None
        self.session_ffmpeg_progress_path = None
        self.session_performance_path = None
        self.session_frame_content_path = None
        self.session_auto_stutter_path = None
        self.session_source_manifest_path = None
        self.session_source_snapshot_path = None
        self.session_ai_prompt_path = None
        self.session_clock_alignment_path = None
        self.session_timing_detail_path = None
        self.session_audio_sync_path = None
        if not self.should_write_problem_logs():
            return None
        base_name = self.safe_log_folder_name(self.recording_session_id or datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
        root = LOGS_DIR
        root.mkdir(parents=True, exist_ok=True)
        folder = root / base_name
        counter = 2
        while folder.exists():
            folder = root / f"{base_name} ({counter})"
            counter += 1
        folder.mkdir(parents=True, exist_ok=True)

        self.current_session_log_dir = folder
        self.session_summary_path = folder / "00_прочитать_нейросети_сначала.txt"
        self.session_events_path = folder / "01_события_записи.jsonl"
        self.session_ffmpeg_path = folder / "02_ffmpeg_команды_и_вывод.txt"
        self.current_log_path = folder / "03_подробный_лог_записи.txt"
        self.session_errors_path = folder / "04_ошибки_и_трейсы.txt"
        self.session_settings_path = folder / "05_настройки_и_окружение.json"
        self.session_ai_smoothness_path = folder / "06_отчет_плавности_для_ChatGPT_5.6_SOL.json"
        self.session_ffmpeg_progress_path = folder / "07_ffmpeg_progress_по_времени.jsonl"
        self.session_performance_path = folder / "08_нагрузка_системы_по_времени.jsonl"
        self.session_frame_content_path = folder / "09_анализ_одинаковых_кадров.json"
        self.session_auto_stutter_path = folder / "10_автоматические_кандидаты_рывков.json"
        self.session_source_manifest_path = folder / "11_версия_исходников.json"
        self.session_source_snapshot_path = folder / "11_исходный_код_только_при_ошибке.py"
        self.session_ai_prompt_path = folder / "12_готовый_промпт_для_ChatGPT_5.6_SOL.txt"
        self.session_clock_alignment_path = folder / "13_сводка_времени_и_дрейфа.json"
        self.session_timing_detail_path = folder / "14_детальный_тайминг_видео.json"
        self.session_audio_sync_path = folder / "15_синхронизация_системного_звука.json"
        self._session_log_owner_id = str(self.recording_session_id or base_name)
        self._session_log_accepts_live_events = True
        self._session_events_truncated = False
        self._session_ffmpeg_truncated = False
        self._session_errors_truncated = False
        self._source_snapshot_written_for_error = False

        try:
            snapshot = {
                "purpose": "Снимок настроек и окружения на момент старта записи. Передавать нейросети вместе с остальными логами.",
                "recording_session_id": self.recording_session_id,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "runtime": self.collect_basic_runtime_info(),
                "settings": self.collect_settings_snapshot(),
                "audio_devices": {
                    "dshow": getattr(self, "dshow_audio_devices", []),
                    "wasapi_capture": getattr(self, "wasapi_capture_devices", []),
                    "wasapi_render": getattr(self, "wasapi_render_devices", []),
                    "mic_choices": getattr(self, "mic_audio_devices", []),
                    "system_choices": getattr(self, "system_audio_devices", []),
                },
                "webcam_devices": getattr(self, "webcam_devices", []),
                "monitor_count": detect_monitor_count(),
                "primary_refresh_hz": detect_primary_refresh_hz(),
                "smoothness_environment": self.collect_smoothness_environment_snapshot(),
            }
            snapshot = self._safe_log_value(snapshot, max_text=4000)
            destination = self.session_settings_path
            session_id = self.recording_session_id
            output = resolve_recording_output_folder(self.output_folder.get())
            destination.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

            def collect_environment():
                environment = self.complete_smoothness_environment_snapshot(
                    snapshot["smoothness_environment"], output)
                snapshot["smoothness_environment"] = self._safe_log_value(environment, max_text=4000)
                if (self.recording_session_id == session_id and self.session_settings_path == destination
                        and destination.is_file()):
                    atomic_write_text(destination, json.dumps(snapshot, ensure_ascii=False, indent=2))

            self._pending_environment_probe = collect_environment
        except Exception as exc:
            gui_dispatch.report_error(self, "recording_settings_snapshot", exc)

        try:
            self.session_events_path.write_text("", encoding="utf-8")
            self.session_ffmpeg_path.write_text(
                "FFmpeg/FFprobe команды и важный вывод. Длинный вывод автоматически обрезается, чтобы логи не разрастались.\n\n",
                encoding="utf-8",
            )
            self.session_errors_path.write_text(
                "Ошибки, исключения и предупреждения, которые важны для исправления программы.\n\n",
                encoding="utf-8",
            )
            self.session_ffmpeg_progress_path.write_text("", encoding="utf-8")
            self.session_performance_path.write_text("", encoding="utf-8")
            self.session_auto_stutter_path.write_text(
                json.dumps({
                    "status": "pending",
                    "purpose": (
                        "После сохранения здесь появятся автоматически найденные кандидаты "
                        "на замирания изображения внутри движущихся участков."
                    ),
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.session_frame_content_path.write_text(
                json.dumps({
                    "status": "pending",
                    "purpose": "После сохранения здесь появится анализ визуально одинаковых кадров.",
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.session_ai_smoothness_path.write_text(
                json.dumps({
                    "schema": DIAGNOSTIC_SCHEMA,
                    "status": "recording_in_progress",
                    "ai_target": "ChatGPT 5.6 Thinking / SOL",
                    "app_build": APP_BUILD,
                    "timing_strategy": (
                        "ddagrab arrival-wallclock rebase + one fps filter + "
                        "container timescale 39600 + fps_mode passthrough"
                    ),
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.session_clock_alignment_path.write_text(
                json.dumps({
                    "status": "pending",
                    "purpose": (
                        "После сохранения здесь появится сравнение медиатаймлайна FFmpeg "
                        "с реальным временем по монотонным часам без смешивания со стартовой задержкой."
                    ),
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.session_timing_detail_path.write_text(
                json.dumps({
                    "status": "pending",
                    "purpose": "После сохранения здесь появится полный timing summary без раздувания 01/diagnostic JSONL.",
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.session_audio_sync_path.write_text(
                json.dumps({
                    "schema": "screen_recorder_coreaudio_sync_v1",
                    "status": "not_used_yet",
                    "purpose": (
                        "Для каждого сегмента показывает монотонные якоря начала видео/CoreAudio, "
                        "применённый trim/delay, итоговые границы дорожек и факт проверки recovery-пути."
                    ),
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            # В обычной успешной сессии сохраняем только SHA-256/размеры исходников.
            # Полный ограниченный snapshot создаётся лениво только при реальной ошибке.
            write_modular_source_manifest(self.session_source_manifest_path)
            self.session_ai_prompt_path.write_text(
                f"""Проанализируй папку «Логи проблем» {APP_TITLE} как инженер по Python/Windows/FFmpeg.

Главная цель: найти реальные баги, сбои, зависания, гонки запуска, проблемы горячих клавиш,
записи/сохранения и места, где программу можно сделать надёжнее. Не ограничивай анализ только плавностью видео.

Порядок анализа:
1. Сначала прочитай 00_прочитать_нейросети_сначала.txt.
2. Затем 04_ошибки_и_трейсы.txt и 01_события_записи.jsonl.
3. Проверь 05_настройки_и_окружение.json и последовательность событий перед проблемой.
4. Для проблем FFmpeg используй 02 и 03. Для рывков/плавности дополнительно используй 06–10, 13 и 14.
5. Для системного звука и A/V-синхронизации обязательно используй 15 и события python_loopback_* в 01.
6. Файл 11_версия_исходников.json — SHA-256 и размеры файлов конкретной версии.
   11_исходный_код_только_при_ошибке.py появляется только если в сессии была реальная ошибка.

Для каждой найденной проблемы дай:
- симптом;
- конкретные строки/события лога, которые это подтверждают;
- наиболее вероятную первопричину;
- уверенность 0–100%;
- какие данные опровергают альтернативные причины;
- минимальное безопасное исправление;
- какие файлы/функции программы надо проверить или изменить;
- как проверить исправление после правки.

Особые правила:
- ERROR/WARN важнее повторяющихся INFO.
- repeated_events_suppressed_since_previous_entry означает, что одинаковые штатные события были агрегированы, а не потеряны.
- expected_device_probe=true — штатное перечисление устройств FFmpeg; его stderr специально не сохраняется целиком.
- Для скриншотов сопоставляй hotkey_registration_*, hotkey_callback_received, screenshot_requested,
  native_screenshot_hotkey_ready, native_screenshot_hotkey_failed, native_screenshot_hotkey_stop_result,
  screenshot_snapshot_started, screenshot_snapshot_ready или screenshot_snapshot_failed,
  capture_region_selector_opened, screenshot_annotation_tool_selected,
  screenshot_annotation_color_selected, screenshot_annotation_size_selected,
  screenshot_annotation_toolbar_moved, screenshot_annotation_added,
  screenshot_annotation_undone, screenshot_annotations_cleared,
  capture_region_selection_started, capture_region_selection_finished
  и screenshot_copied_to_clipboard. Исправный снимок временных меню имеет capture_stage=before_selector_focus,
  background_mode=frozen_snapshot_before_selector_focus и итоговый source=frozen_snapshot_before_selector_focus.
  Для собственной панели пометок ожидается annotation_backend=screenshot_canvas_v3;
  сравни annotation_count, annotation_colors и annotation_sizes при завершении выбора и после
  копирования в буфер. toolbar_position_source=settings подтверждает восстановление позиции.
  Для Print Screen на Windows ожидаемый screenshot_backend=windows_register_hotkey, native_registered=true
  и native_thread_alive=true. keyboard_fallback означает неуспешный RegisterHotKey; читай windows_error.
  Если регистрация есть, но callback отсутствует после реального
  нажатия — проблема до очереди GUI, в глобальном keyboard-hook/Windows. Если callback есть,
  точная причина выбора находится в status события capture_region_selection_finished.
- Не называй предположение доказанным фактом.
- Низкий visual update FPS без технической корреляции считай наблюдением, а не доказанным рывком записи.
- diagnostic_coverage.visual_motion_test.status=insufficient_continuous_motion означает, что плавность по содержимому NOT VERIFIED.
- system_cpu_pressure.status=sustained_saturation анализируй вместе с bounded high_cpu_process_attribution_snapshots.
- recording_problem_log_session_closed — граница live-событий; более поздние обычные события в этом 01-файле являются нарушением изоляции.
- recovery_path_exercised=false означает, что обычная запись прошла, но переключение аудиоустройства в этой сессии не проверялось.
- Не предлагай большой рефакторинг, если проблему можно исправить локально.
- Если нужного участка исходников нет в ограниченном файле 11, укажи точный файл/функцию, которую надо запросить из архива программы.
""",
                encoding="utf-8",
            )
        except Exception:
            pass

        self.write_ai_problem_summary(outcome="Запись запущена, итоговый результат ещё неизвестен.")
        self.problem_log_event("recording_problem_log_folder_created", {
            "folder": folder,
            "summary_file": self.session_summary_path,
            "events_file": self.session_events_path,
            "ffmpeg_file": self.session_ffmpeg_path,
            "recording_log_file": self.current_log_path,
            "errors_file": self.session_errors_path,
            "settings_file": self.session_settings_path,
            "ai_smoothness_report": self.session_ai_smoothness_path,
            "ffmpeg_progress_file": self.session_ffmpeg_progress_path,
            "performance_file": self.session_performance_path,
            "frame_content_file": self.session_frame_content_path,
            "automatic_stutter_candidates_file": self.session_auto_stutter_path,
            "source_manifest_file": self.session_source_manifest_path,
            "source_snapshot_file": self.session_source_snapshot_path,
            "ai_prompt_file": self.session_ai_prompt_path,
            "clock_alignment_file": self.session_clock_alignment_path,
            "timing_detail_file": self.session_timing_detail_path,
            "audio_sync_file": self.session_audio_sync_path,
        })
        return folder

    def append_limited_text_file(self, path, text, max_bytes=None, truncated_attr=None):
        """Дописывает текст с ограничением размера и сохранением свежего хвоста.

        Для потоковых логов (01/03/07/08) после достижения лимита больше не
        прекращаем запись навсегда: оставляем короткое начало + свежий хвост и
        продолжаем писать. Так длинная запись не теряет последние секунды перед
        ошибкой — обычно именно они важнее всего для диагностики.
        """
        try:
            if not self.should_write_problem_logs():
                return False
            if not path:
                return False
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            limit = int(max_bytes or self.get_problem_log_file_limit_bytes())
            # Разным типам логов нужен разный объём. Ограничиваем самые шумные
            # технические потоки жёстче, сохраняя больший запас для ошибок.
            name = path.name.lower()
            smart_caps = {
                "01_": 450_000,
                "02_": 550_000,
                "03_": 650_000,
                "04_": 700_000,
                "07_": 500_000,
                "08_": 500_000,
            }
            for prefix, cap in smart_caps.items():
                if name.startswith(prefix):
                    limit = min(limit, cap)
                    break
            with getattr(self, "_problem_log_file_lock", threading.RLock()):
                incoming = str(text)
                current_size = path.stat().st_size if path.exists() else 0
                incoming_size = len(incoming.encode("utf-8", errors="ignore"))
                stream_log = name.startswith(("01_", "03_", "07_", "08_"))
                if current_size + incoming_size > limit:
                    if stream_log and path.exists():
                        # Компактация идёт по целым UTF-8 строкам. Для JSONL это
                        # принципиально: нельзя обрезать строку посередине и тем
                        # самым делать файл нечитаемым для анализатора/ChatGPT.
                        existing_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
                        head_budget = max(4096, int(limit * 0.10))
                        tail_budget = max(16_384, int(limit * 0.58))

                        head_lines = []
                        head_size = 0
                        for line in existing_lines:
                            size = len(line.encode("utf-8", errors="ignore"))
                            if head_lines and head_size + size > head_budget:
                                break
                            head_lines.append(line)
                            head_size += size

                        tail_lines_rev = []
                        tail_size = 0
                        for line in reversed(existing_lines):
                            size = len(line.encode("utf-8", errors="ignore"))
                            if tail_lines_rev and tail_size + size > tail_budget:
                                break
                            tail_lines_rev.append(line)
                            tail_size += size
                        tail_lines = list(reversed(tail_lines_rev))

                        if name.startswith(("01_", "07_", "08_")):
                            marker = json.dumps({
                                "event": "stream_log_compacted",
                                "level": "INFO",
                                "reason": "file_size_limit",
                                "limit_bytes": limit,
                                "note_for_ai": (
                                    "Средняя штатная часть потока удалена; сохранены начало и свежий хвост. "
                                    "Это штатная экономия размера, а не потеря из-за сбоя."
                                ),
                            }, ensure_ascii=False, separators=(",", ":")) + "\n"
                        else:
                            marker = (
                                "\n--- STREAM LOG COMPACTED ---\n"
                                f"Предыдущая середина удалена после достижения лимита {limit} байт; "
                                "сохранены начало и последние события, запись лога продолжается.\n"
                            )

                        with open(path, "w", encoding="utf-8", errors="ignore") as log:
                            log.writelines(head_lines)
                            if head_lines and not head_lines[-1].endswith("\n"):
                                log.write("\n")
                            log.write(marker)
                            log.writelines(tail_lines)
                            if tail_lines and not tail_lines[-1].endswith("\n"):
                                log.write("\n")
                        if truncated_attr:
                            setattr(self, truncated_attr, True)
                    else:
                        if truncated_attr and not getattr(self, truncated_attr, False):
                            setattr(self, truncated_attr, True)
                            with open(path, "a", encoding="utf-8", errors="ignore") as log:
                                log.write("\n--- ЛОГ ДОСТИГ ЛИМИТА ---\n")
                                log.write(
                                    f"Файл ограничен {limit} байт. Новые обычные записи не добавляются; "
                                    "ошибки сохраняются в отдельном 04-файле.\n"
                                )
                        return False
                with open(path, "a", encoding="utf-8", errors="ignore") as log:
                    log.write(incoming)
            return True
        except Exception:
            return False

    def ensure_error_source_snapshot(self):
        """Создаёт ограниченный snapshot кода один раз и только при реальной ошибке."""
        try:
            if getattr(self, "_source_snapshot_written_for_error", False):
                return getattr(self, "session_source_snapshot_path", None)
            path = getattr(self, "session_source_snapshot_path", None)
            if (
                not path
                or not self.should_write_problem_logs()
                or not getattr(self, "_session_log_accepts_live_events", False)
            ):
                return None
            self._source_snapshot_written_for_error = True
            write_modular_source_snapshot(path, max_bytes=300_000)
            self.problem_log_event("source_snapshot_created_for_error", {
                "path": path,
                "max_bytes": 300_000,
            }, level="INFO")
            return path
        except Exception:
            return None

    def close_recording_problem_log_session(self, recording_session_id=None, reason="completed"):
        """Закрывает live-маршрут 01-файла, не мешая замороженному post-save context."""
        try:
            owner_id = getattr(self, "_session_log_owner_id", None)
            expected_id = str(recording_session_id) if recording_session_id is not None else None
            if expected_id and owner_id and expected_id != str(owner_id):
                return False
            if not getattr(self, "_session_log_accepts_live_events", False):
                return False

            closed_at = datetime.now().isoformat(timespec="milliseconds")
            try:
                self.problem_log_event(
                    "recording_problem_log_session_closed",
                    {
                        "recording_session_id": owner_id,
                        "reason": str(reason),
                        "closed_at": closed_at,
                        "note_for_ai": (
                            "После этого события обычные события приложения больше не должны "
                            "попадать в 01-файл этой записи. Post-save worker пишет только через "
                            "замороженный context конкретной сессии."
                        ),
                    },
                )
            except Exception:
                pass
            self._session_log_accepts_live_events = False
            return True
        except Exception:
            return False

    def problem_log_event(self, event, data=None, level="INFO"):
        """Компактный JSONL-журнал событий записи, удобный для анализа нейросетью."""
        try:
            if not self.should_write_problem_logs():
                return
            if not getattr(self, "_session_log_accepts_live_events", False):
                return
            if not getattr(self, "session_events_path", None):
                return
            now = datetime.now().isoformat(timespec="milliseconds")
            try:
                uptime = round(time.perf_counter() - float(getattr(self, "diagnostic_started_perf", time.perf_counter())), 3)
            except Exception:
                uptime = 0.0
            entry = {
                "time": now,
                "uptime_sec": uptime,
                "level": str(level).upper(),
                "event": str(event),
                "thread": threading.current_thread().name,
                "recording_session_id": getattr(self, "recording_session_id", None),
            }
            if data is not None:
                entry["data"] = self._safe_log_value(data, max_text=2500)
            line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
            self.append_limited_text_file(self.session_events_path, line, truncated_attr="_session_events_truncated")
        except Exception:
            pass

    def append_problem_error(self, context, details=None):
        """Отдельный файл только с ошибками/трейсами, чтобы нейросеть быстро нашла проблему."""
        try:
            if not self.should_write_problem_logs():
                return
            if not getattr(self, "_session_log_accepts_live_events", False):
                return
            if not getattr(self, "session_errors_path", None):
                return
            text = (
                "\n" + "=" * 70 + "\n"
                f"time={datetime.now().isoformat(timespec='seconds')}\n"
                f"context={context}\n"
                f"recording_session_id={getattr(self, 'recording_session_id', None)}\n"
                f"details:\n{self._safe_log_value(details or '', max_text=8000)}\n"
            )
            self.append_limited_text_file(self.session_errors_path, text, truncated_attr="_session_errors_truncated")
        except Exception:
            pass

    def is_ffmpeg_related_command(self, command):
        try:
            if isinstance(command, (list, tuple)) and command:
                name = Path(str(command[0])).name.lower()
                return name in ("ffmpeg", "ffmpeg.exe", "ffprobe", "ffprobe.exe") or "ffmpeg" in name or "ffprobe" in name
            low = str(command).lower()
            return "ffmpeg" in low or "ffprobe" in low
        except Exception:
            return False

    def is_expected_ffmpeg_device_probe_command(self, command):
        """True для штатного перечисления устройств FFmpeg через dummy input.

        FFmpeg при `-list_devices true -i dummy` почти всегда пишет строки вида
        `Error opening input file dummy`. Это не сбой записи, а нормальный способ
        завершить команду перечисления устройств. Помечаем такие команды отдельно,
        чтобы логи проблем не пугали нейросеть ложной ошибкой.
        """
        try:
            if not isinstance(command, (list, tuple)):
                parts = str(command).split()
            else:
                parts = [str(item) for item in command]
            low_parts = [part.lower() for part in parts]
            text = " ".join(low_parts)
            return (
                "-list_devices" in low_parts
                and "true" in low_parts
                and "dummy" in low_parts
                and ("-f dshow" in text or "-f wasapi" in text or "dshow" in low_parts or "wasapi" in low_parts)
            )
        except Exception:
            return False

    def expected_ffmpeg_probe_note(self, command=None):
        return (
            "Это штатная проверка/перечисление аудио- или видео-устройств FFmpeg. "
            "Строки про 'dummy' и 'Error opening input file dummy' ожидаемы для `-list_devices true`; "
            "они не означают проблему записи и не должны считаться ошибкой сохранения видео."
        )

    def normalize_expected_ffmpeg_probe_stderr(self, stderr):
        """Добавляет понятное пояснение к stderr от FFmpeg device probe.

        Сами строки устройств оставляем, потому что они полезны для диагностики.
        Но в начало добавляем классификацию, чтобы следующий раз нейросеть сразу
        понимала: это ожидаемый вывод проверки устройств, а не падение записи.
        """
        if not stderr:
            return stderr
        try:
            text = stderr.decode("utf-8", errors="replace") if isinstance(stderr, (bytes, bytearray)) else str(stderr)
        except Exception:
            text = str(stderr)
        marker = "[ОЖИДАЕМЫЙ ВЫВОД ПРОВЕРКИ УСТРОЙСТВ]"
        if marker in text:
            return text
        return marker + "\n" + self.expected_ffmpeg_probe_note() + "\n\n" + text

    def append_ffmpeg_problem_log(self, title, command=None, stdout=None, stderr=None, extra=None):
        """Отдельный компактный лог FFmpeg/FFprobe без повторов больших команд/проб."""
        try:
            if not self.should_write_problem_logs():
                return
            if not getattr(self, "_session_log_accepts_live_events", False):
                return
            if not getattr(self, "session_ffmpeg_path", None):
                return

            expected_device_probe = self.is_expected_ffmpeg_device_probe_command(command) if command is not None else False
            extra = dict(extra) if isinstance(extra, dict) else ({} if extra is None else {"details": extra})

            # `-list_devices true` возвращает большой stderr со списком устройств и
            # ожидаемой строкой про dummy. Полный список уже попадает в событие
            # audio_devices_refreshed, поэтому второй раз хранить его в 02-файле нет смысла.
            if expected_device_probe:
                extra.setdefault("expected_device_probe", True)
                extra.setdefault("note_for_ai", self.expected_ffmpeg_probe_note(command))
                extra.setdefault("raw_probe_output_omitted", True)
                stdout = None
                stderr = None

            command_text = self.command_to_log_text(command) if command is not None else None
            now_perf = time.perf_counter()
            duplicate_command = False
            if command_text:
                previous = getattr(self, "_ffmpeg_problem_last_command", None)
                previous_perf = getattr(self, "_ffmpeg_problem_last_command_perf", 0.0) or 0.0
                duplicate_command = bool(previous == command_text and (now_perf - previous_perf) <= 2.0)
                if not duplicate_command:
                    self._ffmpeg_problem_last_command = command_text
                    self._ffmpeg_problem_last_command_perf = now_perf
                else:
                    extra.setdefault("command_deduplicated", True)
                    extra.setdefault("command_reference", "same_as_previous_ffmpeg_entry")

            chunks = ["\n" + "=" * 80 + "\n", f"{datetime.now().isoformat(timespec='seconds')} | {title}\n"]
            if expected_device_probe:
                chunks.append("classification: EXPECTED_DEVICE_PROBE_NOT_RECORDING_ERROR\n")
                chunks.append(self.expected_ffmpeg_probe_note(command) + "\n")
            if command_text:
                chunks.append("command:\n")
                if duplicate_command:
                    chunks.append("<та же команда, что в предыдущей FFmpeg-записи; повтор удалён>\n")
                else:
                    chunks.append(command_text + "\n")
            if extra:
                chunks.append("extra:\n")
                chunks.append(json.dumps(self._safe_log_value(extra, max_text=4000), ensure_ascii=False, indent=2) + "\n")
            if stdout:
                chunks.append("stdout_truncated:\n")
                chunks.append(str(self._safe_log_value(stdout, max_text=4000)) + "\n")
            if stderr:
                chunks.append("stderr_truncated:\n")
                chunks.append(str(self._safe_log_value(stderr, max_text=4000)) + "\n")
            self.append_limited_text_file(self.session_ffmpeg_path, "".join(chunks), truncated_attr="_session_ffmpeg_truncated")
        except Exception:
            pass

    def write_ai_problem_summary(self, outcome=None, error_text=None):
        """Пишет короткую AI-карту сессии без копирования больших отчётов."""
        return diagnostic_reports.write_ai_problem_summary(self, outcome, error_text)

    def _safe_log_value(self, value, depth=0, max_text=8000):
        if depth > 5:
            return "<max-depth>"
        try:
            if isinstance(value, Path):
                return str(value)
            if isinstance(value, (str, int, float, bool)) or value is None:
                text = str(value) if isinstance(value, str) else value
                if isinstance(text, str) and len(text) > max_text:
                    return text[: max_text // 2] + "\n...<truncated>...\n" + text[-max_text // 2 :]
                return text
            if isinstance(value, bytes):
                text = value.decode("utf-8", errors="replace")
                return self._safe_log_value(text, depth=depth + 1, max_text=max_text)
            if isinstance(value, dict):
                result = {}
                for index, (key, item) in enumerate(value.items()):
                    if index >= 120:
                        result["<truncated>"] = f"{len(value) - index} more keys"
                        break
                    result[str(key)] = self._safe_log_value(item, depth=depth + 1, max_text=max_text)
                return result
            if isinstance(value, (list, tuple, set)):
                items = list(value)
                result = [self._safe_log_value(item, depth=depth + 1, max_text=max_text) for item in items[:120]]
                if len(items) > 120:
                    result.append(f"<truncated: {len(items) - 120} more items>")
                return result
            return self._safe_log_value(repr(value), depth=depth + 1, max_text=max_text)
        except Exception:
            try:
                return repr(value)
            except Exception:
                return "<unrepresentable>"

    def command_to_log_text(self, command):
        try:
            if isinstance(command, (list, tuple)):
                return subprocess.list2cmdline([str(item) for item in command])
            return str(command)
        except Exception:
            return repr(command)

    def stream_to_log_text(self, stream):
        if stream is None:
            return "None"
        if stream is subprocess.PIPE:
            return "PIPE"
        if stream is subprocess.DEVNULL:
            return "DEVNULL"
        if stream is subprocess.STDOUT:
            return "STDOUT"
        try:
            name = getattr(stream, "name", None)
            if name:
                return f"file:{name}"
        except Exception:
            pass
        return type(stream).__name__

    def diagnostic_log(self, event, data=None, level="INFO"):
        """Компактный структурированный лог запуска, оптимизированный для AI."""
        try:
            if not self.should_write_problem_logs() or not getattr(self, "diagnostic_log_paths", None):
                return
            now_perf = time.perf_counter()
            try:
                uptime = now_perf - float(getattr(self, "diagnostic_started_perf", now_perf))
            except Exception:
                uptime = 0.0
            safe_data = self._safe_log_value(data, max_text=3000) if data is not None else None

            # Самые шумные штатные события не теряем полностью, а агрегируем.
            noisy_interval = None
            dedupe_key = None
            if str(level).upper() not in {"WARN", "ERROR", "CRITICAL"}:
                if event == "audio_devices_refreshed":
                    noisy_interval = 30.0
                    dedupe_key = json.dumps(safe_data, ensure_ascii=False, sort_keys=True, default=str)
                elif event in {"subprocess_run_start", "subprocess_run_finish"} and isinstance(safe_data, dict) and safe_data.get("expected_device_probe"):
                    noisy_interval = 30.0
                    dedupe_key = json.dumps({
                        "event": event,
                        "command": safe_data.get("command"),
                        "returncode": safe_data.get("returncode"),
                        "expected": safe_data.get("expected_returncode"),
                    }, ensure_ascii=False, sort_keys=True, default=str)
            if noisy_interval and dedupe_key is not None:
                state_map = getattr(self, "_diagnostic_noise_state", None)
                if not isinstance(state_map, dict):
                    state_map = {}
                    self._diagnostic_noise_state = state_map
                key = (event, dedupe_key)
                state = state_map.get(key)
                if state and now_perf - state.get("last_written", 0.0) < noisy_interval:
                    state["suppressed"] = int(state.get("suppressed", 0)) + 1
                    return
                suppressed = int(state.get("suppressed", 0)) if state else 0
                state_map[key] = {"last_written": now_perf, "suppressed": 0}
                if suppressed and isinstance(safe_data, dict):
                    safe_data = dict(safe_data)
                    safe_data["repeated_events_suppressed_since_previous_entry"] = suppressed

            entry = {
                "time": datetime.now().isoformat(timespec="milliseconds"),
                "level": str(level).upper(),
                "uptime_sec": round(uptime, 3),
                "thread": threading.current_thread().name,
                "event": str(event),
            }
            if safe_data is not None:
                entry["data"] = safe_data
            entry_text = json.dumps(entry, ensure_ascii=False, separators=(",", ":"), default=str) + "\n"
            with self.diagnostic_log_lock:
                for path in list(self.diagnostic_log_paths):
                    try:
                        path = Path(path)
                        limit = min(int(self.get_problem_log_file_limit_bytes()), 750_000)
                        if path.exists() and path.stat().st_size + len(entry_text.encode("utf-8")) >= limit:
                            # Общий diagnostic тоже должен сохранять конец долгой
                            # сессии. Переписываем его валидными JSONL-строками:
                            # стартовый контекст + свежий хвост + marker compaction.
                            try:
                                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
                                valid_lines = [line for line in lines if line.lstrip().startswith("{")]
                                head = valid_lines[:16]
                                tail_budget = max(48_000, int(limit * 0.58))
                                tail = []
                                used = 0
                                for line in reversed(valid_lines[16:]):
                                    size = len((line + "\n").encode("utf-8", errors="ignore"))
                                    if tail and used + size > tail_budget:
                                        break
                                    tail.append(line)
                                    used += size
                                tail.reverse()
                                marker = json.dumps({
                                    "time": datetime.now().isoformat(timespec="milliseconds"),
                                    "level": "INFO",
                                    "event": "diagnostic_log_compacted",
                                    "data": {
                                        "limit_bytes": limit,
                                        "preserved_head_lines": len(head),
                                        "preserved_tail_lines": len(tail),
                                        "note_for_ai": "Середина штатного diagnostic удалена, конец продолжает записываться.",
                                    },
                                }, ensure_ascii=False, separators=(",", ":"))
                                with open(path, "w", encoding="utf-8", errors="ignore") as log:
                                    for line in head:
                                        log.write(line + "\n")
                                    log.write(marker + "\n")
                                    for line in tail:
                                        log.write(line + "\n")
                            except Exception:
                                pass
                        with open(path, "a", encoding="utf-8", errors="ignore") as log:
                            log.write(entry_text)
                    except Exception:
                        pass
            try:
                self.problem_log_event(event, safe_data, level=level)
            except Exception:
                pass
        except Exception:
            pass

    def collect_basic_runtime_info(self):
        cached = getattr(self, "_basic_runtime_info_cache", None)
        if cached is not None:
            # OS/CPU/PATH не нужно повторно опрашивать при каждом UI-снимке.
            return dict(cached, cwd=Path.cwd(), ffmpeg_path=getattr(
                self, "ffmpeg_path", cached["ffmpeg_in_path"] or "ffmpeg"))
        ffmpeg_in_path = shutil.which("ffmpeg")
        info = {
            "app_name": APP_NAME,
            "app_build": APP_BUILD,
            "diagnostic_schema": DIAGNOSTIC_SCHEMA,
            "app_dir": APP_DIR,
            "data_dir": DATA_DIR,
            "settings_path": SETTINGS_PATH,
            "logs_dir": LOGS_DIR,
            "problem_logs_folder_name": PROBLEM_LOGS_FOLDER_NAME,
            "temp_recordings_dir": TEMP_RECORDINGS_DIR,
            "cwd": Path.cwd(),
            "python_executable": sys.executable,
            "python_version": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "os_name": os.name,
            "pid": os.getpid(),
            "frozen": bool(getattr(sys, "frozen", False)),
            "ffmpeg_path": getattr(self, "ffmpeg_path", ffmpeg_in_path or "ffmpeg"),
            "ffmpeg_in_path": ffmpeg_in_path,
            "dxcam_available": DXCAM_AVAILABLE,
            "dxcam_capture_enabled": DXCAM_CAPTURE_ENABLED,
            "numpy_available": NUMPY_AVAILABLE,
            "psutil_available": PSUTIL_AVAILABLE,
            "pil_available": PIL_AVAILABLE,
            "screenshot_available": bool(PIL_AVAILABLE and ImageGrab is not None),
            "hotkey_available": HOTKEY_AVAILABLE,
            "tray_available": TRAY_AVAILABLE,
        }
        self._basic_runtime_info_cache = info
        return dict(info)

    def collect_settings_snapshot(self):
        def safe_get(name, default=None):
            try:
                value = getattr(self, name)
                return value.get() if hasattr(value, "get") else value
            except Exception:
                return default

        raw_settings = getattr(self, "settings", {})
        if not isinstance(raw_settings, dict):
            raw_settings = {"<non_dict_settings>": raw_settings}

        return {
            "settings_file_exists": SETTINGS_PATH.exists(),
            "raw_settings_keys": sorted(list(raw_settings.keys())),
            "output_folder": safe_get("output_folder"),
            "format": safe_get("format_var"),
            "fps": safe_get("fps_var"),
            "auto_adjust_fps": safe_get("auto_adjust_fps_var"),
            "video_bitrate_mbps": safe_get("video_bitrate_var"),
            "capture_method": safe_get("capture_method_var"),
            "encoder": safe_get("encoder_var"),
            "mic_device": safe_get("mic_device_var"),
            "system_device": safe_get("system_device_var"),
            "mic_volume": safe_get("mic_volume_var"),
            "system_volume": safe_get("system_volume_var"),
            "audio_bitrate": safe_get("audio_bitrate_var"),
            "monitor_index": safe_get("monitor_index_var"),
            "auto_stop_minutes": safe_get("auto_stop_minutes_var"),
            "countdown_enabled": safe_get("countdown_enabled_var"),
            "show_keys_overlay": safe_get("show_keys_overlay_var"),
            "cursor_visible": safe_get("cursor_visible_var"),
            "cursor_size_percent": safe_get("cursor_size_percent_var"),
            "cursor_highlight": safe_get("cursor_highlight_var"),
            "cursor_highlight_size": safe_get("cursor_highlight_size_var"),
            "open_folder_after_stop": safe_get("open_folder_after_stop_var"),
            "hotkey": safe_get("hotkey_var"),
            "screenshot_hotkey": safe_get("screenshot_hotkey_var"),
            "problem_logs_enabled": safe_get("problem_logs_enabled_var"),
            "problem_logs_retention_days": safe_get("problem_logs_retention_days_var"),
            "problem_logs_error_retention_days": safe_get("problem_logs_error_retention_days_var"),
            "problem_logs_max_file_mb": safe_get("problem_logs_max_file_mb_var"),
            "problem_logs_cleanup_on_start": safe_get("problem_logs_cleanup_on_start_var"),
            "problem_logs_keep_successful": safe_get("problem_logs_keep_successful_var"),
        }

    def log_startup_snapshot(self, stage):
        self.diagnostic_log(stage, {
            "runtime": self.collect_basic_runtime_info(),
            "settings": self.collect_settings_snapshot(),
            "audio_devices": {
                "dshow": getattr(self, "dshow_audio_devices", []),
                "wasapi_capture": getattr(self, "wasapi_capture_devices", []),
                "wasapi_render": getattr(self, "wasapi_render_devices", []),
                "mic_choices": getattr(self, "mic_audio_devices", []),
                "system_choices": getattr(self, "system_audio_devices", []),
            },
            "webcam_devices": getattr(self, "webcam_devices", []),
            "monitor_count": detect_monitor_count(),
            "primary_refresh_hz": detect_primary_refresh_hz(),
        })

    def install_exception_hooks(self):
        try:
            self._original_sys_excepthook = sys.excepthook

            def sys_hook(exc_type, exc, tb):
                self.log_uncaught_exception("sys.excepthook", exc_type, exc, tb)
                try:
                    if self._original_sys_excepthook and self._original_sys_excepthook is not sys_hook:
                        self._original_sys_excepthook(exc_type, exc, tb)
                except Exception:
                    pass

            sys.excepthook = sys_hook
        except Exception:
            pass

        try:
            self._original_threading_excepthook = getattr(threading, "excepthook", None)

            def thread_hook(args):
                self.log_uncaught_exception(
                    f"threading.excepthook thread={getattr(args.thread, 'name', None)}",
                    args.exc_type,
                    args.exc_value,
                    args.exc_traceback,
                )
                try:
                    if self._original_threading_excepthook and self._original_threading_excepthook is not thread_hook:
                        self._original_threading_excepthook(args)
                except Exception:
                    pass

            if hasattr(threading, "excepthook"):
                threading.excepthook = thread_hook
        except Exception:
            pass

        try:
            def tk_exception_hook(exc_type, exc, tb):
                self.log_uncaught_exception("tkinter_callback", exc_type, exc, tb)

            self.root.report_callback_exception = tk_exception_hook
        except Exception:
            pass

    def log_uncaught_exception(self, context, exc_type, exc, tb):
        try:
            details = "".join(traceback.format_exception(exc_type, exc, tb))
        except Exception:
            details = f"{exc_type}: {exc}"
        self.ensure_error_source_snapshot()
        self.diagnostic_log("uncaught_exception", {"context": context, "traceback": details}, level="ERROR")
        try:
            if self.log_handle:
                self.log_handle.write(f"\n--- UNCAUGHT ERROR: {context} ---\n{details}\n")
                self.log_handle.flush()
        except Exception:
            pass

    def embed_recording_log_in_diagnostics(self, log_path, max_chars=50000):
        """Оставляет в общем diagnostic только ссылку на лог записи.

        Раньше сюда встраивалось до десятков тысяч символов из 03-файла, хотя
        исходник уже лежит рядом. Это раздувало diagnostic и дублировало данные.
        """
        try:
            if not log_path:
                return
            path = Path(log_path)
            if not path.exists():
                return
            self.diagnostic_log("recording_log_reference", {
                "path": path,
                "size_bytes": path.stat().st_size,
                "content_embedded": False,
                "reason": "03-файл не дублируется в общем diagnostic; читать его напрямую при необходимости",
            })
        except Exception as exc:
            self.diagnostic_log("recording_log_reference_failed", {"path": str(log_path), "error": repr(exc)}, level="WARN")

    def log_message(self, message):
        """Безопасно пишет диагностическое сообщение в текущий и общий лог."""
        text = str(message).rstrip()
        wrote_current = False
        try:
            if self.log_handle:
                self.log_handle.write(text + "\n")
                self.log_handle.flush()
                wrote_current = True
        except Exception:
            pass
        try:
            self.diagnostic_log("message", {"text": text})
            low = text.lower()
            if any(marker in low for marker in ("error", "ошибка", "failed", "timeout", "warning", "warn", "не удалось")):
                self.append_problem_error("log_message", text)
        except Exception:
            pass
        if not wrote_current and self.should_write_problem_logs():
            try:
                LOGS_DIR.mkdir(parents=True, exist_ok=True)
                fallback = LOGS_DIR / "screen_recorder_runtime.log"
                with open(fallback, "a", encoding="utf-8", errors="ignore") as log:
                    log.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [no-recording-log] {text}\n")
            except Exception:
                pass

    def log_exception(self, context, exc=None):
        """Пишет исключение в лог вместо полного молчания через except: pass."""
        try:
            self.ensure_error_source_snapshot()
            if exc is None:
                details = traceback.format_exc()
            else:
                if getattr(exc, "__traceback__", None):
                    details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                else:
                    details = f"{type(exc).__name__}: {exc}"
            self.log_message(f"--- ERROR: {context} ---\n{details}")
            self.append_problem_error(context, details)
            self.diagnostic_log("exception", {"context": context, "traceback": details}, level="ERROR")
        except Exception:
            pass
