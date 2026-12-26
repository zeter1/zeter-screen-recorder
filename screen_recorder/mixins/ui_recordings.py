from textwrap import fill

from ..shared import *
from .. import background_jobs
from ..components.thumbnails import VisiblePosters
from ..history_scan import HistoryScan, scan_history
from ..recording_files import recording_identity, recycle_recording
from ..history_repository import RecordingHistory, RecordingHistoryRepository, history_key
from .settings import parse_setting_number
from ..components.recorder_theme import (
    BLUE,
    BLUE_SOFT,
    BORDER,
    GREEN,
    MUTED,
    PAPER,
    RED,
    SETTINGS_NAVY,
    SETTINGS_NAVY_MUTED,
    SETTINGS_NAVY_RULE,
    SETTINGS_RULE,
    TEXT,
    WINDOW,
    configure_recorder_styles,
)

# Сколько записей хранит история вкладки «Последние записи».
RECENT_HISTORY_LIMIT = 30


class RecordingsUiMixin:
    def create_recording_result_card(self, parent):
        self.result_panel = ttk.Frame(parent, style="Screen.TFrame")
        card = ttk.Frame(self.result_panel, style="ScreenCard.TFrame", padding=(14, 11))
        card.pack(fill="x")
        self.result_summary = tk.StringVar()
        self.result_metadata = tk.StringVar()
        self.result_indicator = tk.StringVar()
        self.result_detail = ""
        self._last_result_card = None
        self._latest_output_exists = False
        self._focus_result = False
        self.result_badge = ttk.Label(card, textvariable=self.result_indicator, style="ScreenGood.TLabel")
        self.result_badge.pack(fill="x", pady=(0, 7))
        line = ttk.Frame(card, style="ScreenWhite.TFrame")
        line.pack(fill="x")
        actions = ttk.Frame(line, style="ScreenWhite.TFrame")
        actions.pack(side="right", padx=(8, 0))
        description = ttk.Frame(line, style="ScreenWhite.TFrame")
        description.pack(fill="x", expand=True)
        self.result_label = ttk.Label(description, textvariable=self.result_summary,
                                      style="Section.TLabel", width=1)
        self.result_label.pack(fill="x")
        ttk.Label(description, textvariable=self.result_metadata, width=1,
                  style="ScreenDetail.TLabel").pack(fill="x", pady=(2, 0))

        def fit(event):
            compact = event.width < actions.winfo_reqwidth() + 310
            side = "bottom" if compact else "right"
            if actions.pack_info()["side"] != side:
                actions.pack_configure(side=side, anchor="w", pady=(7, 0) if compact else 0,
                                       padx=0 if compact else (8, 0))
        line.bind("<Configure>", fit)
        icons = self.root.recorder_icons
        self.open_video_button = ttk.Button(actions, text="  Открыть", image=icons.get("play"), compound="left",
                                            state="disabled", command=self.open_history_card, style="ScreenSoft.TButton",
                                            cursor="hand2")
        self.open_video_button.pack(side="left")
        self.open_output_folder_button = ttk.Button(actions, text="  Показать в папке", image=icons.get("folder"),
                                                     compound="left", state="disabled", command=self.reveal_history_card,
                                                     style="ScreenButton.TButton", cursor="hand2")
        self.open_output_folder_button.pack(side="left", padx=5)
        self.history_more = more = ttk.Menubutton(actions, text="Ещё", style="ScreenMenu.TMenubutton")
        more.pack(side="left")
        self.result_more_menu = tk.Menu(more, tearoff=0)
        more.configure(menu=self.result_more_menu)
        self.result_more_menu.add_command(label="Обрезать концы", state="disabled", command=self.trim_last_output_dialog)
        self.result_more_menu.add_command(label="Сделать GIF", state="disabled", command=self.make_gif_from_last_output)
        self.result_more_menu.add_command(label="Открыть журнал", state="disabled", command=self.open_last_log)
        self.result_more_menu.add_command(label="Подробности результата", state="disabled", command=self.show_result_detail)
        self.result_more_menu.add_command(label="Точная обрезка (MP4)", state="disabled", command=self.trim_last_output_precise_dialog)
        self.selection_menu = tk.Menu(more, tearoff=0)
        self.result_more_menu.add_separator()
        for menu in (self.result_more_menu, self.selection_menu):
            menu.add_command(label="Убрать из списка", command=self.forget_selected_recent_recording)
            menu.add_command(label="Переместить в корзину…", command=self.delete_selected_recent_recording)
        self.trim_button = self.make_gif_button = self.open_log_button = None
        self.result_has_video = False

    def create_recordings_tab(self, parent):
        """Вкладка «Последние записи»: карточка результата и список файлов."""
        self.recordings_tab = ttk.Frame(parent, padding=(14, 12), style="Screen.TFrame")
        header = ttk.Frame(self.recordings_tab, style="Screen.TFrame")
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="История записей", style="HistoryTitle.TLabel").pack(side="left")
        ttk.Button(header, text="  Новая запись", image=self.root.recorder_icons.get("record"),
                   compound="left", command=self.show_recording_setup, style="ScreenCanvasButton.TButton",
                   cursor="hand2").pack(side="right", padx=(8, 0))
        ttk.Button(
            header, text="  Открыть папку", image=self.root.recorder_icons.get("folder"), compound="left",
            command=self.open_recordings_folder, style="ScreenCanvasButton.TButton", cursor="hand2",
        ).pack(side="right")
        self.create_recording_result_card(self.recordings_tab)
        self.result_panel.pack(fill="x", pady=(0, 10))

        footer = ttk.Frame(self.recordings_tab, style="Screen.TFrame")
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.clear_history_button = ttk.Button(
            footer, text="Очистить все записи", command=self.clear_recent_history,
            style="ScreenCanvasButton.TButton", state="disabled", cursor="hand2",
        )
        self.clear_history_button.pack(side="right", padx=(8, 0))
        self.recent_hint = ttk.Label(footer, style="ScreenMuted.TLabel", width=1)
        self.recent_hint.pack(side="left", fill="x", expand=True)
        list_holder = ttk.Frame(self.recordings_tab, style="ScreenCard.TFrame", padding=(8, 6))
        list_holder.pack(fill="both", expand=True)
        self.recent_recordings = ttk.Treeview(
            list_holder, columns=("file", "duration", "time", "size"), show="tree headings",
            height=4, style="Recent.Treeview", selectmode="browse",
        )
        self.recent_recordings.column("#0", anchor="w", width=96, stretch=False)
        for key, text, width, anchor in (("file","Файл",250,"w"), ("duration","Длина",84,"center"),
                                          ("time","Дата",130,"center"), ("size","Размер",90,"center")):
            self.recent_recordings.heading(key, text=text, anchor=anchor)
            self.recent_recordings.column(key, anchor=anchor, width=width, stretch=key=="file")
        self.recent_recordings.tag_configure("missing", foreground=MUTED)
        self.recent_scroll = ttk.Scrollbar(
            list_holder, orient="vertical", command=self.recent_recordings.yview)
        self.posters = VisiblePosters(self)
        self.recent_recordings.configure(yscrollcommand=self.posters.scrolled)
        self.recent_recordings.pack(side="left", fill="both", expand=True)
        self.recent_scroll.pack(side="right", fill="y")
        self.recent_recordings.bind("<Double-1>", self.open_selected_recent_recording)
        self.recent_recordings.bind("<Return>", self.open_selected_recent_recording)
        self.recent_recordings.bind("<<TreeviewSelect>>", self.update_recent_actions)
        self.recent_recordings.bind("<Button-3>", self.show_recent_context_menu)
        self.recent_menu = tk.Menu(self.recordings_tab, tearoff=0)
        self.recent_menu.add_command(label="Открыть", command=self.open_selected_recent_recording)
        self.recent_menu.add_command(label="Показать в папке", command=self.reveal_selected_recent_recording)
        self.recent_menu.add_separator()
        self.recent_menu.add_command(label="Удалить файл…", command=self.delete_selected_recent_recording)
        self.recent_menu.add_command(label="Убрать из списка", command=self.forget_selected_recent_recording)
        self._recent_recording_paths = {}
        self._recent_history_loaded = False
        self.recent_history = []
        self._recent_scan_generation = 0
        self._recent_scan_busy = False

    def open_history_card(self):
        if self.selected_recent_recording() is not None:
            self.open_selected_recent_recording()
        elif self._last_result_card and self.result_has_video:
            self.open_recorded_video()

    def reveal_history_card(self):
        if self.selected_recent_recording() is not None:
            self.reveal_selected_recent_recording()
        elif self._last_result_card and self.result_has_video:
            self.open_last_output_folder()

    def open_recordings_folder(self):
        folder = resolve_recording_output_folder(self.output_folder.get())
        self.open_folder_with_explorer_fallback(folder)

    def _history_repository(self):
        return RecordingHistoryRepository(RECENT_RECORDINGS_PATH, atomic_write_text)

    def load_recent_history(self):
        """Read history once per launch, preserving valid rows after bad rows."""
        if getattr(self, "_recent_history_loaded", False):
            return self.recent_history
        self._recent_history_loaded = True
        self.recent_history = []
        self._recent_hidden_paths = set()
        try:
            state = self._history_repository().load(
                lambda exc: self.log_exception("load_recent_history_row", exc))
            self.recent_history = state.entries
            self._recent_hidden_paths = state.hidden
            self._recent_history_load_failed = False
        except Exception as exc:
            # Retry a transient read on the next request, but never persist a
            # reconstructed list based on a failed read.
            self._recent_history_loaded = False
            self._recent_history_load_failed = True
            self.log_exception("load_recent_history", exc)
        return self.recent_history

    def save_recent_history(self):
        if getattr(self, "_recent_history_load_failed", False):
            return False
        try:
            history = list(getattr(self, "recent_history", []) or [])[:RECENT_HISTORY_LIMIT]
            state = RecordingHistory(history, getattr(self, "_recent_hidden_paths", set()))
            self._history_repository().save(state, RECENT_HISTORY_LIMIT)
            self.recent_history = history
            return True
        except Exception as exc:
            self.log_exception("save_recent_history", exc)
            return False

    def _invalidate_recent_scan(self):
        if "posters" in vars(self):
            self.posters.cancel()
        if hasattr(self, '_recent_scan_generation'):
            self._recent_scan_generation += 1

    def register_recent_recording(self, path, seconds=0):
        """Запоминает запись в истории, чтобы она не исчезала из списка после удаления файла."""
        try:
            resolved = Path(path).expanduser().absolute()
        except Exception:
            return
        self._invalidate_recent_scan()
        history = self.load_recent_history()
        old_entries = list(history)
        old_hidden = set(getattr(self, "_recent_hidden_paths", set()))
        key = history_key(resolved)
        getattr(self, "_recent_hidden_paths", set()).discard(key)
        size = 0
        try:
            size = int(resolved.stat().st_size)
        except Exception:
            pass
        history[:] = [item for item in history if history_key(item.get("path", "")) != key]
        history.insert(0, {
            "path": str(resolved),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "seconds": max(0, int(seconds or 0)),
            "size": size,
        })
        del history[RECENT_HISTORY_LIMIT:]
        if self.save_recent_history():
            return True
        self.recent_history = old_entries
        self._recent_hidden_paths = old_hidden
        return False

    def refresh_recent_recordings(self):
        """Schedule one disk worker; apply only the current generation on Tk."""
        if getattr(self, "recent_recordings", None) is None or getattr(self, "_exiting", False):
            return
        # The synchronous path supports standalone/headless callers without a built UI.
        if not hasattr(self, "_recent_scan_generation"):
            folder = resolve_recording_output_folder(self.output_folder.get())
            result = scan_history(folder, self.load_recent_history(),
                                  getattr(self, "_recent_hidden_paths", set()), set(VIDEO_FORMATS), RECENT_HISTORY_LIMIT)
            self._apply_recent_scan(result)
            return
        self._invalidate_recent_scan()
        if "clear_history_button" in vars(self):
            self._recent_clear_folder = None
            self.clear_history_button.configure(state="disabled")
        if not background_jobs.busy(self, "_recent_scan_job", "_recent_scan_busy"):
            self._start_recent_scan()

    def cancel_recent_scan(self):
        self._invalidate_recent_scan()
        background_jobs.cancel(self, "_recent_scan_job", "_recent_scan_busy")

    def _start_recent_scan(self):
        generation = self._recent_scan_generation
        raw_folder = self.output_folder.get()
        entries = [dict(row) for row in self.load_recent_history()]
        hidden = set(getattr(self, "_recent_hidden_paths", set()))
        formats = set(VIDEO_FORMATS)

        def worker(job):
            job.check_active(self)
            folder = resolve_recording_output_folder(raw_folder)
            job.check_active(self)
            return scan_history(folder, entries, hidden, formats, RECENT_HISTORY_LIMIT)

        def deliver(result, error):
            if any(vars(self).get(name) is True for name in ("is_starting", "is_recording", "is_finalizing")):
                return
            if generation != self._recent_scan_generation or raw_folder != self.output_folder.get():
                self._start_recent_scan()
                return
            if error is not None:
                self.recent_hint.configure(text="Не удалось обновить список записей.")
                return
            self._apply_recent_scan(result)

        background_jobs.start(self, "_recent_scan_job", "_recent_scan_busy",
                              name="recent_history_scan", poll_ms=50, release_before_delivery=True,
                              prepare=lambda: self.recent_hint.configure(text="Обновляю список записей..."),
                              worker=worker, deliver=deliver,
                              failed=lambda exc: self.recent_hint.configure(text="Не удалось обновить список записей."))

    def _apply_recent_scan(self, result):
        tree = self.recent_recordings
        previous = self.selected_recent_recording() if getattr(self, "_recent_recording_paths", None) else None
        old_entries = self.recent_history
        history = list(result.entries)
        folder = result.folder
        self._recent_present_keys = result.present
        save_failed = False
        if result.changed and not result.error:
            self.recent_history = history
            if not self.save_recent_history():
                self.recent_history = old_entries
                save_failed = True
        if result.error:
            self.diagnostic_log("recent_scan_partial", {"folder": str(folder), "error": result.error}, level="WARN")
        try:
            tree.delete(*tree.get_children())
        except Exception:
            pass
        self._recent_recording_paths = {}
        self._history_metadata = {}
        if "posters" in vars(self):
            self.posters.images.clear()
        shown = 0
        missing = 0
        for item in history[:RECENT_HISTORY_LIMIT]:
            try:
                path = Path(item.get("path", ""))
            except Exception:
                continue
            exists = history_key(path) in result.present
            stamp = ""
            try:
                stamp = datetime.fromisoformat(str(item.get("saved_at") or "")).strftime("%d.%m.%Y %H:%M")
            except Exception:
                stamp = ""
            size_text = self.format_file_size(item.get("size") or 0)
            name = path.name or str(item.get("path") or "")
            total = max(0, int(item.get("seconds") or 0))
            duration = f"{total // 3600:02d}:{total // 60 % 60:02d}:{total % 60:02d}" if total else "—"
            title = name if exists else f"{name}  (недоступен)" if result.error else f"{name}  (удалён)"
            values = (title, duration, stamp, size_text if exists else "—")
            self._history_metadata[history_key(path)] = (duration, stamp, size_text)
            iid = tree.insert("", "end", values=values, tags=() if exists else ("missing",))
            self._recent_recording_paths[iid] = path
            shown += 1
            if not exists:
                missing += 1
        if shown:
            suffix = f"  ·  недоступно {missing}" if missing else ""
            self.recent_hint.configure(text=f"Записей {shown}{suffix}  ·  {folder}")
        else:
            self.recent_hint.configure(text=f"История пуста  ·  {folder}")
        if result.error:
            self.recent_hint.configure(text=f"Папка: {folder} · список может быть неполным")
        if save_failed:
            self.recent_hint.configure(text="Не удалось сохранить историю. Исходный файл не перезаписан.")
        if "clear_history_button" in vars(self):
            complete = not result.error and not getattr(self, "_recent_history_load_failed", False)
            self._recent_clear_folder = folder if complete and shown else None
            self.clear_history_button.configure(state="normal" if self._recent_clear_folder else "disabled")
        if "posters" in vars(self):
            self.select_history_row(previous)
            self.posters.request()
        self.update_recent_actions()

    def select_history_row(self, previous):
        tree = self.recent_recordings
        target = previous
        if self._focus_result:
            self._focus_result = False
            target = self.last_output_path if self.result_has_video else None
        rows = self._recent_recording_paths
        row = next((i for i, p in rows.items() if target and history_key(p) == history_key(target)), None)
        if not row and not self._last_result_card:
            row = next(iter(rows), None)
        if row:
            tree.selection_set(row)
            tree.focus(row)
            tree.see(row)

    def sync_history_card(self, path, exists):
        latest = self._last_result_card
        key = history_key(path) if path else None
        show_latest = bool(latest and (not key or latest[0] == key))
        menu = self.result_more_menu if show_latest else self.selection_menu
        if show_latest:
            _, title, details, status, style = latest
            if key and exists:
                details += "  ·  " + self._history_metadata[key][2]
            if key is None:
                exists = self.result_has_video and self._latest_output_exists
            if not exists and self.result_has_video:
                status, style = "Файл недоступен", "ScreenWarn.TLabel"
        elif path:
            duration, stamp, size = self._history_metadata[key]
            title = path.name
            details = f"{duration}  ·  {size}  ·  {stamp}" if exists else stamp
            status = "Выбрана запись" if exists else "Файл недоступен"
            style = "ScreenBusy.TLabel" if exists else "ScreenWarn.TLabel"
        else:
            title, details, status, style = "Записей пока нет", "Нажмите «Новая запись»", "", "ScreenBusy.TLabel"
        self.result_summary.set(title)
        self.result_metadata.set(details)
        self.result_indicator.set(status)
        self.result_badge.configure(style=style)
        if not status:
            self.result_badge.pack_forget()
        elif not self.result_badge.winfo_manager():
            parent = self.result_badge.master
            self.result_badge.pack(fill="x", pady=(0, 7), before=parent.pack_slaves()[0])
        state = "normal" if exists else "disabled"
        for button in (self.open_video_button, self.open_output_folder_button):
            button.configure(state=state)
        self.history_more.configure(menu=menu, state="normal" if path or show_latest else "disabled")
        offset = 6 if show_latest else 0
        menu.entryconfigure(offset, state="normal" if path else "disabled")
        menu.entryconfigure(offset + 1, state="normal" if path and exists else "disabled")
        for index in (0, 1, 3):
            self.recent_menu.entryconfigure(index, state=state)

    def selected_recent_recording(self):
        """Возвращает путь выбранной записи или None."""
        tree = getattr(self, "recent_recordings", None)
        if tree is None:
            return None
        try:
            selection = tree.selection()
        except Exception:
            return None
        if not selection:
            return None
        return getattr(self, "_recent_recording_paths", {}).get(selection[0])

    def update_recent_actions(self, _event=None):
        path = self.selected_recent_recording()
        exists = bool(path is not None and (history_key(path) in self._recent_present_keys
                     if hasattr(self, "_recent_present_keys") else Path(path).is_file()))
        if "history_more" in vars(self):
            self.sync_history_card(path, exists)
            return
        for button in (getattr(self, "recent_open_button", None), getattr(self, "recent_reveal_button", None),
                       getattr(self, "recent_delete_button", None)):
            if button is not None:
                button.configure(state="normal" if exists else "disabled")
        forget = getattr(self, "recent_forget_button", None)
        if forget is not None:
            forget.configure(state="normal" if path is not None else "disabled")

    def show_recent_context_menu(self, event):
        row = self.recent_recordings.identify_row(event.y)
        if not row:
            return
        self.recent_recordings.selection_set(row)
        self.update_recent_actions()
        try:
            self.recent_menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                self.recent_menu.grab_release()
            except Exception:
                pass

    def open_selected_recent_recording(self, _event=None):
        path = self.selected_recent_recording()
        if path is None:
            return
        if not Path(path).is_file():
            messagebox.showinfo(
                "Файл удалён",
                f"Этого файла больше нет на диске:\n{path}\n\n"
                "Запись осталась в истории. Уберите её из списка кнопкой «Убрать из списка».",
                parent=self.root,
            )
            return
        self.open_file_default_app(path)

    def reveal_selected_recent_recording(self, _event=None):
        path = self.selected_recent_recording()
        if path is None:
            return
        if not Path(path).is_file():
            messagebox.showinfo("Файл удалён", f"Этого файла больше нет на диске:\n{path}", parent=self.root)
            return
        self.reveal_in_file_manager(path)

    def clear_recent_history(self):
        """Hide this complete scan, including files beyond the visible row limit."""
        folder = getattr(self, "_recent_clear_folder", None)
        generation = getattr(self, "_recent_scan_generation", None)
        if not folder or getattr(self, "_recent_scan_busy", False):
            return
        if not messagebox.askyesno(
            "Очистить историю записей",
            "Убрать все записи из истории?\n\nВидеофайлы останутся на диске.",
            parent=self.root, default="no",
        ):
            return
        # The modal dialog runs a nested Tk loop. Never clear a newer selection.
        if (getattr(self, "_exiting", False) or generation != getattr(self, "_recent_scan_generation", None)
                or folder != resolve_recording_output_folder(self.output_folder.get())):
            return
        old_entries = self.recent_history
        old_hidden = self._recent_hidden_paths
        self.recent_history = []
        self._recent_hidden_paths = old_hidden.union(
            self._recent_present_keys, (history_key(row["path"]) for row in old_entries),
            (history_key(path) for path in self._recent_recording_paths.values()),
        )
        if not self.save_recent_history():
            self.recent_history = old_entries
            self._recent_hidden_paths = old_hidden
            messagebox.showerror("История записей", "Не удалось очистить историю. Список сохранён.", parent=self.root)
            return
        self._invalidate_recent_scan()
        self._last_result_card = None
        self._focus_result = False
        self._apply_recent_scan(HistoryScan(folder, (), frozenset(), False))

    def _forget_recent_path(self, path, *, hide=False):
        self._invalidate_recent_scan()
        history = self.load_recent_history()
        key = history_key(path)
        old_entries = list(history)
        old_hidden = set(getattr(self, "_recent_hidden_paths", set()))
        if hide:
            if not hasattr(self, "_recent_hidden_paths"):
                self._recent_hidden_paths = set()
            self._recent_hidden_paths.add(key)
        history[:] = [item for item in history if history_key(item.get("path", "")) != key]
        if self.save_recent_history():
            return True
        self.recent_history = old_entries
        self._recent_hidden_paths = old_hidden
        return False

    def delete_selected_recent_recording(self, _event=None):
        path = self.selected_recent_recording()
        if path is None:
            return
        target = Path(path)
        if not target.is_file():
            messagebox.showinfo("Файл уже удалён", f"Этого файла нет на диске:\n{target}", parent=self.root)
            return
        try:
            identity = recording_identity(target, set(VIDEO_FORMATS))
        except (OSError, ValueError) as exc:
            messagebox.showerror("Небезопасный путь", str(exc), parent=self.root)
            return
        if not messagebox.askyesno(
            "Удалить запись",
            f"Переместить запись в корзину Windows?\n\n{target.name}\n\nБезвозвратное удаление не выполняется.",
            parent=self.root,
        ):
            return
        try:
            recycle_recording(target, identity, set(VIDEO_FORMATS))
        except Exception as exc:
            self.log_exception("recycle_recording", exc)
            messagebox.showerror("Не удалось переместить в корзину", str(exc), parent=self.root)
            return
        if not self._forget_recent_path(target):
            messagebox.showwarning("История записей", "Файл перемещён в корзину, но историю сохранить не удалось.", parent=self.root)
        current = getattr(self, "last_output_path", None)
        if current and history_key(current) == history_key(target):
            self.last_output_path = None
            self.result_has_video = False
            self._last_result_card = None
            self.update_after_recording_buttons()
        self.refresh_recent_recordings()

    def forget_selected_recent_recording(self, _event=None):
        path = self.selected_recent_recording()
        if path is None:
            return
        if not self._forget_recent_path(path, hide=True):
            messagebox.showerror("История записей", "Не удалось сохранить изменение истории.", parent=self.root)
            return
        if vars(self).get("_last_result_card") and self._last_result_card[0] == history_key(path):
            self._last_result_card = None
        self.refresh_recent_recordings()

    @staticmethod
    def format_file_size(size_bytes):
        """Размер файла для списка записей: МБ, КБ или ГБ."""
        try:
            size = float(size_bytes)
        except (TypeError, ValueError):
            return "—"
        for limit, suffix in ((1024 ** 3, "ГБ"), (1024 ** 2, "МБ"), (1024, "КБ")):
            if size >= limit:
                return f"{size / limit:.1f} {suffix}"
        return f"{int(size)} Б"

    def open_recorded_video(self):
        path = self._last_output_or_warn()
        if path:
            self.open_file_default_app(path)

    def show_result_detail(self):
        if self.result_detail:
            messagebox.showinfo("Последняя запись", self.result_detail, parent=self.root)

    def show_recording_result(self, path, seconds, warning=""):
        self.result_has_video = path is not None
        self.result_available = True
        self.result_detail = warning
        if path is None:
            self.result_summary.set("Подробности доступны в меню «Ещё»")
            self.result_metadata.set("")
            self.result_indicator.set("Не удалось сохранить видео")
            self.result_badge.configure(style="ScreenError.TLabel")
        else:
            total = max(0, int(seconds))
            duration = f"{total // 3600:02d}:{total // 60 % 60:02d}:{total % 60:02d}"
            fps = self.recording_effective_fps
            metadata = f"{duration}  ·  {Path(path).suffix.lstrip('.').upper()}"
            stream = (vars(self).get("last_video_timing_summary") or {}).get("stream") or {}
            width, height = stream.get("width"), stream.get("height")
            if width and height:
                metadata += f"  ·  {width} × {height}"
            if fps:
                metadata += f"  ·  {fps} кадр/с"
            self.result_summary.set(Path(path).name)
            self.result_metadata.set(metadata)
            trial = vars(self).get("_trial_result_session")
            trial = trial and trial == self.recording_session_id
            saved = "✓  Пробная запись сохранена" if trial else "✓  Видео сохранено"
            self.result_indicator.set("Сохранено с предупреждением" if warning else saved)
            self.result_badge.configure(style="ScreenWarn.TLabel" if warning else "ScreenGood.TLabel")
            if self.register_recent_recording(path, seconds) is False:
                history_warning = "Видео сохранено, но не удалось обновить историю записей."
                self.result_detail = (warning + "\n" + history_warning).strip()
                self.result_indicator.set("Сохранено с предупреждением")
                self.result_badge.configure(style="ScreenWarn.TLabel")
        if "history_more" in vars(self):
            if path and warning:
                affected = [name for name in ("Микрофон", "Системный звук")
                            if name + " записан не полностью" in warning]
                if affected:
                    label = affected[0] + " записан" if len(affected) == 1 else "Оба источника звука записаны"
                    self.result_indicator.set("Видео сохранено. " + label + " не полностью.")
            self._last_result_card = (history_key(path) if path else None, self.result_summary.get(),
                                      self.result_metadata.get(), self.result_indicator.get(),
                                      self.result_badge.cget("style"))
            self._focus_result = True
            self.recent_recordings.selection_remove(*self.recent_recordings.selection())
        self.update_after_recording_buttons()
        if self._screenshot_in_progress:
            self.show_result_after_screenshot = True
            return
        self.show_latest_recording()

