from collections import Counter

from ..shared import *
from .. import hotkey_rules, gui_dispatch, hotkey_lifecycle


def _screenshot_attempt(owner, context, action):
    """Optional UI/diagnostic action must not own the screenshot outcome."""
    try:
        action()
    except Exception as exc:
        gui_dispatch.report_error(owner, context, exc)


class _ScreenshotDelivery:
    """One request's terminal publication, with a GUI-polled fallback.

    Only the worker publishes; GUI claims once. Cancel closes an unclaimed
    image, even if a queue event survives shutdown. No Tk calls under lock.
    """
    def __init__(self):
        self.lock = threading.Lock()
        self.pending = None
        self.fallback = False
        self.cancelled = False

    def publish(self, owner, result):
        error = None
        with self.lock:
            if self.cancelled or getattr(owner, "_exiting", False) or not owner.running:
                return False
            self.pending = result
            try:
                owner.hotkey_action_queue.put_nowait((*result, self))
            except Exception as exc:
                self.fallback = True
                error = exc
        if error is not None:
            gui_dispatch.report_error(owner, "screenshot_result_queue", error)
        return True

    def claim(self, event):
        with self.lock:
            if self.cancelled or self.pending is None or self.pending[0] != event:
                return False
            self.pending = None
            self.fallback = False
            return True

    def fallback_event(self):
        with self.lock:
            if self.fallback and not self.cancelled and self.pending is not None:
                return (*self.pending, self)
        return None

    def cancel(self, owner):
        with self.lock:
            self.cancelled = True
            pending, self.pending = self.pending, None
            self.fallback = False
        if pending and pending[0] == "screenshot_snapshot_ready" and pending[2] is not None:
            _screenshot_attempt(owner, "screenshot_undelivered_image_close", pending[2].close)


class ScreenshotsHotkeysMixin:
    def take_screenshot(self):
        """Скрывает служебный интерфейс и запускает выбор области снимка."""
        if getattr(self, "_exiting", False) or not getattr(self, "running", True):
            _screenshot_attempt(self, "screenshot_request_ignored", lambda: self.diagnostic_log(
                "screenshot_request_ignored", {"reason": "application_exiting"}, level="WARN"))
            return
        if getattr(self, "_screenshot_finishing", False):
            return
        if getattr(self, "capture_selection_active", False) is True:
            return
        if self._screenshot_in_progress:
            self.screenshot_status_var.set("Выбор области или копирование скриншота уже выполняется...")
            self.diagnostic_log("screenshot_request_ignored", {
                "reason": "already_in_progress",
                "snapshot_worker_alive": bool(
                    self.screenshot_prepare_thread and self.screenshot_prepare_thread.is_alive()
                ),
                "worker_alive": bool(self.screenshot_thread and self.screenshot_thread.is_alive()),
            }, level="WARN")
            return
        if not PIL_AVAILABLE or ImageGrab is None or Image is None or ImageTk is None:
            error_text = "Скриншоты недоступны: установи Pillow (pip install pillow)."
            self.screenshot_status_var.set(error_text)
            self.status_var.set(error_text)
            self.diagnostic_log("screenshot_unavailable", {
                "pil_available": bool(PIL_AVAILABLE),
                "image_grab_available": ImageGrab is not None,
                "image_available": Image is not None,
                "image_tk_available": ImageTk is not None,
            }, level="ERROR")
            if self.annotation_overlay is not None:
                self.annotation_overlay.show_screenshot_feedback(success=False)
            return

        self._screenshot_in_progress = True
        token = self._screenshot_request_token = _ScreenshotDelivery()
        self._screenshot_phase = "scheduled"
        self._clear_screenshot_frozen_image()
        _screenshot_attempt(self, "screenshot_request_status", lambda: self.screenshot_status_var.set(
            "Подготавливаю снимок экрана..."))
        _screenshot_attempt(self, "screenshot_requested", lambda: self.diagnostic_log("screenshot_requested", {
            "hotkey": self.screenshot_hotkey_var.get().strip(),
        }))
        try:
            if getattr(self, "_exiting", False) or not self.running:
                self._finish_screenshot_capture(False, None, "application_exiting")
                return
            self._hide_ui_for_screenshot()
            # Capture before the selector takes focus; claim the scheduled token once.
            self.root.after(100, lambda: self._start_screenshot_snapshot_worker(token))
        except Exception as exc:
            gui_dispatch.report_error(self, "schedule_screenshot_snapshot", exc)
            self._finish_screenshot_capture(False, None, str(exc))

    def _clear_screenshot_frozen_image(self):
        image = getattr(self, "_screenshot_frozen_image", None)
        self._screenshot_frozen_image = None
        self._screenshot_frozen_screen_rect = None
        self._screenshot_snapshot_captured_perf = None
        if image is not None:
            try:
                image.close()
            except Exception:
                pass

    def _start_screenshot_snapshot_worker(self, token=None):
        if token is not None:
            if (token is not getattr(self, "_screenshot_request_token", None)
                    or getattr(self, "_screenshot_phase", None) != "scheduled"):
                return
            self._screenshot_phase = "snapshot"
        if getattr(self, "_exiting", False) or not self.running:
            self._finish_screenshot_capture(False, None, "application_exiting")
            return
        try:
            screen_rect = tuple(int(value) for value in self.get_virtual_screen_rect())
            if len(screen_rect) != 4 or screen_rect[2] < 1 or screen_rect[3] < 1:
                raise ValueError("Invalid virtual screen rectangle")
            _screenshot_attempt(self, "screenshot_snapshot_started", lambda: self.diagnostic_log(
                "screenshot_snapshot_started", {
                    "virtual_screen": list(screen_rect),
                    "capture_stage": "before_selector_focus",
                }))
            if getattr(self, "_exiting", False) or not self.running:
                self._finish_screenshot_capture(False, None, "application_exiting")
                return
            self.screenshot_prepare_thread = threading.Thread(
                target=self._capture_screenshot_snapshot_worker,
                args=(screen_rect,) if token is None else (screen_rect, token),
                daemon=True,
                name="ScreenshotSnapshotWorker",
            )
            self.screenshot_prepare_thread.start()
        except Exception as exc:
            gui_dispatch.report_error(self, "start_screenshot_snapshot_worker", exc)
            self._finish_screenshot_capture(False, None, str(exc))

    def _capture_screenshot_snapshot_worker(self, screen_rect, token=None):
        started = time.perf_counter()
        image = None
        try:
            if getattr(self, "_exiting", False) or not self.running:
                return
            if os.name == "nt":
                image = ImageGrab.grab(all_screens=True)
            else:
                image = ImageGrab.grab()
            if image.size[0] < 1 or image.size[1] < 1:
                raise RuntimeError("Не удалось получить предварительный снимок экрана.")
            captured_perf = time.perf_counter()
            try:
                expected_width = int(screen_rect[2])
                expected_height = int(screen_rect[3])
                size_matches = tuple(image.size) == (expected_width, expected_height)
                self.diagnostic_log("screenshot_snapshot_ready", {
                    "virtual_screen": list(screen_rect),
                    "snapshot_size": [int(image.size[0]), int(image.size[1])],
                    "size_matches_virtual_screen": size_matches,
                    "coordinate_scale": [
                        round(image.size[0] / float(expected_width), 6) if expected_width else None,
                        round(image.size[1] / float(expected_height), 6) if expected_height else None,
                    ],
                    "elapsed_sec": round(captured_perf - started, 3),
                    "capture_stage": "before_selector_focus",
                }, level="INFO" if size_matches else "WARN")
            except Exception as exc:
                gui_dispatch.report_error(self, 'screenshot_snapshot_ready_log', exc)
            result = ("screenshot_snapshot_ready", True, image, list(screen_rect), captured_perf, None)
            if token is None:
                self.hotkey_action_queue.put(result)
                image = None
            elif token.publish(self, result):
                image = None  # Ownership transferred to the pending GUI result.
        except Exception as exc:
            gui_dispatch.report_error(self, "capture_screenshot_snapshot", exc)
            error_text = str(exc)
            _screenshot_attempt(self, "screenshot_snapshot_failed", lambda: self.diagnostic_log("screenshot_snapshot_failed", {
                "virtual_screen": list(screen_rect),
                "elapsed_sec": round(time.perf_counter() - started, 3),
                "error": repr(exc),
                "capture_stage": "before_selector_focus",
            }, level="ERROR"))
            result = ("screenshot_snapshot_ready", False, None, list(screen_rect), None, error_text)
            if token is None:
                self.hotkey_action_queue.put(result)
            else:
                token.publish(self, result)
        finally:
            if image is not None:
                try:
                    image.close()
                except Exception:
                    pass

    def _hide_ui_for_screenshot(self):
        """Скрывает окна программы до получения снимка."""
        self._screenshot_restore_main_window = self.root.state() in ("normal", "zoomed")
        if self._screenshot_restore_main_window:
            self.stop_inline_audio_check()
            self.root.withdraw()
        self._screenshot_restore_settings_window = False
        settings_window = getattr(self, "settings_window", None)
        try:
            if settings_window is not None and settings_window.winfo_exists() and settings_window.state() != "withdrawn":
                self._screenshot_restore_settings_window = True
                settings_window.withdraw()
        except Exception:
            self._screenshot_restore_settings_window = False

        overlay = getattr(self, "annotation_overlay", None)
        if overlay is None:
            return
        for window in (overlay.input_blocker, overlay.overlay, overlay.toolbar, overlay.bubble):
            try:
                if window is not None:
                    window.withdraw()
            except Exception:
                pass
        overlay.toolbar_visible = False
        try:
            overlay.update_control_rects_now()
        except Exception:
            pass

    def _restore_ui_after_screenshot(self, success=None):
        restore_main = getattr(self, "_screenshot_restore_main_window", False) is True
        restore_settings = getattr(self, "_screenshot_restore_settings_window", False) is True
        show_result = getattr(self, "show_result_after_screenshot", False) is True
        self._screenshot_restore_main_window = False
        self._screenshot_restore_settings_window = False
        self.show_result_after_screenshot = False

        def restore(context, action):
            if self.running and not getattr(self, "_exiting", False):
                _screenshot_attempt(self, context, action)

        overlay = getattr(self, "annotation_overlay", None)
        if overlay is not None:
            restore("screenshot_restore_overlay", lambda: (
                overlay.show_layer() if overlay.pen_active else overlay.show_bubble_only()))
            if getattr(overlay, "toolbar_pinned", False) is True:
                restore("screenshot_restore_toolbar", overlay.show_toolbar)
            if success is not None:
                restore("screenshot_feedback", lambda: overlay.show_screenshot_feedback(success=bool(success)))
        if restore_main:
            restore("screenshot_restore_main", lambda: self.root.deiconify())
            restore("screenshot_restore_main_lift", lambda: self.root.lift())
        if restore_settings:
            settings_window = getattr(self, "settings_window", None)
            def settings_action(name):
                if settings_window is not None and settings_window.winfo_exists():
                    getattr(settings_window, name)()
            for name in ("deiconify", "lift", "focus_force"):
                restore("screenshot_restore_settings_" + name, lambda: settings_action(name))
        if show_result:
            restore("screenshot_restore_result", self.show_latest_recording)

    def _handle_screenshot_snapshot_ready(self, success, image, screen_rect, captured_perf,
                                          error_text, token=None):
        if token is not None:
            if (token is not getattr(self, "_screenshot_request_token", None)
                    or getattr(self, "_screenshot_phase", None) != "snapshot"
                    or not token.claim("screenshot_snapshot_ready")):
                return
        self.screenshot_prepare_thread = None
        if getattr(self, "_exiting", False) or not self.running or not success or image is None:
            if image is not None:
                _screenshot_attempt(self, "screenshot_failed_image_close", image.close)
            self._finish_screenshot_capture(False, None,
                error_text or "не удалось сохранить экран до открытия рамки")
            return
        self._clear_screenshot_frozen_image()
        self._screenshot_frozen_image = image
        try:
            self._screenshot_frozen_screen_rect = [int(value) for value in screen_rect]
            self._screenshot_snapshot_captured_perf = float(captured_perf or time.perf_counter())
            self._screenshot_phase = "selecting"
            _screenshot_attempt(self, "screenshot_selector_status", lambda: self.screenshot_status_var.set(
                "Выдели нужную область мышью. Esc — отмена."))
            self._open_screenshot_region_selector()
        except Exception as exc:
            gui_dispatch.report_error(self, "open_screenshot_region_selector", exc)
            # A synchronous selector callback can already have completed or
            # transferred the image. Never release a later worker's claim.
            if token is None or (token is getattr(self, "_screenshot_request_token", None)
                    and getattr(self, "_screenshot_phase", None) == "selecting"):
                self._finish_screenshot_capture(False, None, str(exc))

    def _open_screenshot_region_selector(self):
        if getattr(self, "_exiting", False) or not self.running:
            self._finish_screenshot_capture(False, None, "application_exiting")
            return
        frozen_image = getattr(self, "_screenshot_frozen_image", None)
        frozen_screen_rect = getattr(self, "_screenshot_frozen_screen_rect", None)
        if frozen_image is None or not frozen_screen_rect:
            self._finish_screenshot_capture(False, None, "предварительный снимок экрана потерян")
            return
        token = getattr(self, "_screenshot_request_token", None)
        self.select_capture_region(
            allow_while_recording=True,
            hint_text="Выдели область или сначала добавь пометки.  Esc — отмена.",
            on_result=lambda region, info=None: self._after_screenshot_region_selected(region, info, token),
            purpose="screenshot",
            background_image=frozen_image,
            screen_rect=frozen_screen_rect,
            enable_annotations=True,
        )

    def _after_screenshot_region_selected(self, region, selection_info=None, token=None):
        if token is not None:
            if (token is not getattr(self, "_screenshot_request_token", None)
                    or getattr(self, "_screenshot_phase", None) != "selecting"):
                return
            self._screenshot_phase = "selection_result"
        if getattr(self, "_exiting", False) or not self.running:
            self._finish_screenshot_capture(False, None, "application_exiting")
            return
        try:
            selection_info = dict(selection_info or {})
        except Exception as exc:
            self._finish_screenshot_capture(False, None, str(exc))
            return
        if not region:
            reason = str(selection_info.get("status") or "cancelled")
            if reason == "too_small":
                try:
                    message = (
                        "Скриншот не создан: выделенная область слишком мала "
                        f"({int(selection_info.get('width', 0))}×{int(selection_info.get('height', 0))}). "
                        f"Минимум — {int(selection_info.get('minimum_size', 16))}×"
                        f"{int(selection_info.get('minimum_size', 16))}."
                    )
                except (TypeError, ValueError, OverflowError):
                    message = "Скриншот не создан: выделенная область слишком мала."
            elif reason == "selector_error":
                self._finish_screenshot_capture(
                    False,
                    None,
                    str(selection_info.get("error") or "ошибка окна выбора области"),
                )
                return
            else:
                message = "Создание скриншота отменено."
            self._screenshot_finishing = True
            try:
                self._cancel_screenshot_delivery()
                self._clear_screenshot_frozen_image()
                _screenshot_attempt(self, "screenshot_cancelled_status", lambda: self.screenshot_status_var.set(message))
                _screenshot_attempt(self, "screenshot_cancelled_main_status", lambda: self.status_var.set(message))
                _screenshot_attempt(self, "screenshot_cancelled_log", lambda: self.diagnostic_log("screenshot_cancelled", {
                    "reason": reason,
                    "start": selection_info.get("start"),
                    "end": selection_info.get("end"),
                    "width": selection_info.get("width"),
                    "height": selection_info.get("height"),
                    "minimum_size": selection_info.get("minimum_size"),
                    "selector_elapsed_sec": selection_info.get("elapsed_sec"),
                }, level="WARN" if reason == "release_without_press" else "INFO"))
                self._screenshot_in_progress = False
                self._restore_ui_after_screenshot()
            finally:
                self._screenshot_in_progress = False
                self._screenshot_finishing = False
            return
        try:
            x, y, width, height = [int(value) for value in region]
            if width < 1 or height < 1:
                raise ValueError("Выбрана пустая область.")
            region = [x, y, width, height]
        except Exception as exc:
            self._finish_screenshot_capture(False, None, str(exc))
            return

        try:
            annotations = list(selection_info.get("annotations") or [])
        except Exception as exc:
            self._finish_screenshot_capture(False, None, str(exc))
            return
        _screenshot_attempt(self, "screenshot_copy_status", lambda: self.screenshot_status_var.set(
            "Копирую выбранную область в буфер обмена..."))
        # Повторно экран не читаем: копируем область из кадра, сохранённого до
        # того, как окно выбора забрало фокус у браузера или панели стикеров.
        self._start_screenshot_worker(region, annotations=annotations)

    def _start_screenshot_worker(self, region, annotations=None):
        if getattr(self, "_exiting", False) or not self.running:
            self._finish_screenshot_capture(False, None, "application_exiting")
            return
        snapshot = getattr(self, "_screenshot_frozen_image", None)
        screen_rect = getattr(self, "_screenshot_frozen_screen_rect", None)
        captured_perf = getattr(self, "_screenshot_snapshot_captured_perf", None)
        self._screenshot_frozen_image = None
        self._screenshot_frozen_screen_rect = None
        self._screenshot_snapshot_captured_perf = None
        if snapshot is None or not screen_rect:
            if snapshot is not None:
                _screenshot_attempt(self, "screenshot_missing_rect_close", snapshot.close)
            self._finish_screenshot_capture(False, None, "предварительный снимок экрана потерян")
            return
        try:
            token = getattr(self, "_screenshot_request_token", None)
            self._screenshot_phase = "copying"
            args = (region, snapshot, list(screen_rect), captured_perf, list(annotations or []))
            self.screenshot_thread = threading.Thread(
                target=self._take_screenshot_worker,
                args=args if token is None else (*args, token),
                daemon=True,
                name="ScreenshotWorker",
            )
            self.screenshot_thread.start()
        except Exception as exc:
            try:
                snapshot.close()
            except Exception:
                pass
            gui_dispatch.report_error(self, "start_screenshot_worker", exc)
            self._finish_screenshot_capture(False, None, str(exc))

    @staticmethod
    def get_screenshot_snapshot_crop_box(region, screen_rect, image_size):
        """Переводит область виртуального экрана в пиксели сохранённого кадра."""
        x, y, width, height = [int(value) for value in region]
        vx, vy, virtual_width, virtual_height = [int(value) for value in screen_rect]
        image_width, image_height = [int(value) for value in image_size]
        if width < 1 or height < 1 or virtual_width < 1 or virtual_height < 1:
            raise ValueError("Некорректный размер области или виртуального экрана.")
        if image_width < 1 or image_height < 1:
            raise ValueError("Предварительный снимок экрана пуст.")
        scale_x = image_width / float(virtual_width)
        scale_y = image_height / float(virtual_height)
        left = max(0, min(image_width, int(round((x - vx) * scale_x))))
        top = max(0, min(image_height, int(round((y - vy) * scale_y))))
        right = max(0, min(image_width, int(round((x + width - vx) * scale_x))))
        bottom = max(0, min(image_height, int(round((y + height - vy) * scale_y))))
        if right <= left or bottom <= top:
            raise ValueError("Выбранная область находится вне сохранённого экрана.")
        return left, top, right, bottom

    @staticmethod
    def apply_screenshot_annotations(image, annotations, screen_rect):
        """Наносит карандаш и стрелки на сохранённый кадр до обрезки области."""
        if image is None or ImageDraw is None or not annotations:
            return 0
        vx, vy, virtual_width, virtual_height = [int(value) for value in screen_rect]
        image_width, image_height = [int(value) for value in image.size]
        if virtual_width < 1 or virtual_height < 1 or image_width < 1 or image_height < 1:
            raise ValueError("Некорректная геометрия кадра для аннотаций.")
        scale_x = image_width / float(virtual_width)
        scale_y = image_height / float(virtual_height)
        width_scale = max(0.25, (scale_x + scale_y) / 2.0)
        painter = ImageDraw.Draw(image)

        def map_point(point):
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                return None
            try:
                x, y = point[:2]
                return (
                    int(round((float(x) - vx) * scale_x)),
                    int(round((float(y) - vy) * scale_y)),
                )
            except (TypeError, ValueError, OverflowError):
                return None

        applied = 0
        for command in list(annotations)[:1000]:
            if not isinstance(command, dict):
                continue
            tool = str(command.get("tool") or "")
            color = str(command.get("color") or "#ff3b30")
            try:
                width = max(1, min(96, int(round(float(command.get("width", 5)) * width_scale))))
            except (TypeError, ValueError, OverflowError):
                width = max(1, int(round(5 * width_scale)))
            if tool == "draw":
                raw_points = command.get("points") or []
                if not isinstance(raw_points, (list, tuple)):
                    continue
                points = []
                for raw_point in raw_points[:20000]:
                    point = map_point(raw_point)
                    if point is not None:
                        points.append(point)
                if not points:
                    continue
                if len(points) == 1:
                    x, y = points[0]
                    radius = max(1, width // 2)
                    painter.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)
                else:
                    painter.line(points, fill=color, width=width, joint="curve")
                applied += 1
            elif tool == "arrow":
                start = map_point(command.get("start"))
                end = map_point(command.get("end"))
                if start is None or end is None:
                    continue
                dx = float(end[0] - start[0])
                dy = float(end[1] - start[1])
                length = (dx * dx + dy * dy) ** 0.5
                if length < 2.0:
                    continue
                painter.line((start, end), fill=color, width=width)
                ux, uy = dx / length, dy / length
                head_length = min(length * 0.45, max(12.0 * width_scale, width * 3.5))
                wing = head_length * 0.48
                base_x = end[0] - ux * head_length
                base_y = end[1] - uy * head_length
                perp_x, perp_y = -uy, ux
                painter.polygon(
                    (
                        end,
                        (int(round(base_x + perp_x * wing)), int(round(base_y + perp_y * wing))),
                        (int(round(base_x - perp_x * wing)), int(round(base_y - perp_y * wing))),
                    ),
                    fill=color,
                )
                applied += 1
        return applied

    def _take_screenshot_worker(self, region, snapshot, screen_rect, captured_perf=None, annotations=None, token=None):
        started = time.perf_counter()
        image = None
        try:
            if getattr(self, "_exiting", False) or not self.running:
                return
            annotation_count = self.apply_screenshot_annotations(snapshot, annotations or [], screen_rect)
            crop_box = self.get_screenshot_snapshot_crop_box(region, screen_rect, snapshot.size)
            image = snapshot.crop(crop_box)
            if image.size[0] < 1 or image.size[1] < 1:
                raise RuntimeError("Не удалось получить изображение выбранной области.")
            if getattr(self, "_exiting", False) or not self.running:
                return
            self._copy_image_to_windows_clipboard(image)

            try:
                self.diagnostic_log("screenshot_copied_to_clipboard", {
                    "region": region,
                    "snapshot_crop_box": list(crop_box),
                    "captured_width": image.size[0],
                    "captured_height": image.size[1],
                    "elapsed_sec": round(time.perf_counter() - started, 3),
                    "source": "frozen_snapshot_before_selector_focus",
                    "annotation_backend": "screenshot_canvas_v3",
                    "annotation_count": annotation_count,
                    "annotation_tools": sorted({
                        str(item.get("tool")) for item in (annotations or []) if isinstance(item, dict)
                    }),
                    "annotation_colors": sorted({
                        str(item.get("color"))
                        for item in (annotations or [])
                        if isinstance(item, dict) and item.get("color")
                    }),
                    "annotation_sizes": sorted({
                        int(item.get("width"))
                        for item in (annotations or [])
                        if isinstance(item, dict) and item.get("width")
                    }),
                    "snapshot_size": [int(snapshot.size[0]), int(snapshot.size[1])],
                    "snapshot_age_sec": (
                        round(max(0.0, time.perf_counter() - float(captured_perf)), 3)
                        if captured_perf is not None else None
                    ),
                })
            except Exception as exc:
                gui_dispatch.report_error(self, 'screenshot_copied_to_clipboard_log', exc)
            result = ("screenshot_finished", True, region, None)
        except Exception as exc:
            gui_dispatch.report_error(self, "take_screenshot", exc)
            result = ("screenshot_finished", False, region, str(exc))
        finally:
            if image is not None:
                try:
                    image.close()
                except Exception:
                    pass
            if snapshot is not image:
                _screenshot_attempt(self, "screenshot_snapshot_close", snapshot.close)
        if token is None:
            self.hotkey_action_queue.put(result)
        else:
            token.publish(self, result)

    @staticmethod
    def _copy_image_to_windows_clipboard(image):
        """Кладёт PIL-изображение в буфер Windows как CF_DIB без временного файла."""
        if os.name != "nt":
            raise RuntimeError("Копирование изображения в буфер реализовано только для Windows.")

        converted = image.convert("RGB")
        try:
            with io.BytesIO() as bmp_stream:
                converted.save(bmp_stream, format="BMP")
                bmp_data = bmp_stream.getvalue()
        finally:
            converted.close()
        if len(bmp_data) <= 14:
            raise RuntimeError("Не удалось подготовить изображение для буфера обмена.")
        dib_data = bmp_data[14:]

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_DIB = 8
        GMEM_MOVEABLE = 0x0002
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.restype = wintypes.BOOL
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.restype = ctypes.c_void_p
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL

        memory_handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_data))
        if not memory_handle:
            raise MemoryError("Windows не выделил память для скриншота.")
        ownership_transferred = False
        try:
            memory_pointer = kernel32.GlobalLock(memory_handle)
            if not memory_pointer:
                raise OSError("Windows не заблокировал память буфера обмена.")
            try:
                ctypes.memmove(memory_pointer, dib_data, len(dib_data))
            finally:
                kernel32.GlobalUnlock(memory_handle)

            clipboard_open = False
            for _attempt in range(12):
                if user32.OpenClipboard(None):
                    clipboard_open = True
                    break
                time.sleep(0.05)
            if not clipboard_open:
                raise OSError("Буфер обмена Windows занят другой программой.")
            try:
                if not user32.EmptyClipboard():
                    raise OSError("Windows не очистил буфер обмена.")
                if not user32.SetClipboardData(CF_DIB, memory_handle):
                    raise OSError("Windows не принял изображение в буфер обмена.")
                ownership_transferred = True
            finally:
                user32.CloseClipboard()
        finally:
            if not ownership_transferred and memory_handle:
                kernel32.GlobalFree(memory_handle)

    def _cancel_screenshot_delivery(self):
        token = getattr(self, "_screenshot_request_token", None)
        self._screenshot_request_token = None
        self._screenshot_phase = None
        if isinstance(token, _ScreenshotDelivery):
            token.cancel(self)

    def _deliver_screenshot_fallback(self):
        token = getattr(self, "_screenshot_request_token", None)
        if isinstance(token, _ScreenshotDelivery):
            event = token.fallback_event()
            if event is not None:
                gui_dispatch.dispatch_one(self, event)

    def _finish_screenshot_capture(self, success, region=None, error_text=None, token=None):
        if token is not None:
            if (token is not getattr(self, "_screenshot_request_token", None)
                    or getattr(self, "_screenshot_phase", None) != "copying"
                    or not token.claim("screenshot_finished")):
                return
        if getattr(self, "_screenshot_finishing", False):
            return
        self._screenshot_finishing = True
        self._cancel_screenshot_delivery()
        self.screenshot_prepare_thread = None
        self.screenshot_thread = None
        try:
            self._clear_screenshot_frozen_image()
            if self.running and not getattr(self, "_exiting", False):
                if success:
                    width = int(region[2]) if region and len(region) == 4 else 0
                    height = int(region[3]) if region and len(region) == 4 else 0
                    size_text = f" ({width}×{height})" if width and height else ""
                    message = f"Скриншот{size_text} скопирован в буфер обмена. Вставка: Ctrl+V."
                else:
                    message = f"Не удалось скопировать скриншот: {error_text or 'неизвестная ошибка'}"
                _screenshot_attempt(self, "screenshot_finish_status", lambda: self.screenshot_status_var.set(message))
                _screenshot_attempt(self, "screenshot_finish_main_status", lambda: self.status_var.set(message))
                if not success:
                    _screenshot_attempt(self, "screenshot_finish_notification", lambda: (
                        self.tray_icon.notify(message, APP_TITLE)
                        if self.tray_icon is not None and hasattr(self.tray_icon, "notify") else None))
        finally:
            self._screenshot_in_progress = False
            try:
                self._restore_ui_after_screenshot(success=success)
            finally:
                self._screenshot_finishing = False

    def enqueue_hotkey_action(self, action, callback_backend=None, *, generation=None):
        """Поток keyboard только кладёт действие в очередь и не обращается к Tk."""
        if not gui_dispatch.generation_current(self, generation):
            return False
        # The queue is the delivery contract; logging must not precede it.
        try:
            item = action if generation is None else gui_dispatch.HotkeyEvent(action, generation)
            self.hotkey_action_queue.put_nowait(item)
        except Exception as exc:
            gui_dispatch.report_error(self, "enqueue_hotkey_action", exc)
            return False
        self._note_hotkey_callback(action, callback_backend)
        return True

    def _note_hotkey_callback(self, action, callback_backend=None):
        try:
            if isinstance(action, str) and action in {"record", "pause", "screenshot"}:
                try:
                    counts = getattr(self, "hotkey_callback_counts", None)
                    if not isinstance(counts, dict):
                        counts = {"record": 0, "pause": 0, "screenshot": 0}
                        self.hotkey_callback_counts = counts
                    counts[action] = int(counts.get(action, 0)) + 1
                    self.hotkey_last_callback_perf = time.perf_counter()
                except Exception:
                    pass
                self.diagnostic_log("hotkey_callback_received", {
                    "action": action,
                    "registration_generation": getattr(self, "hotkey_registration_generation", None),
                    "backend": (
                        callback_backend or getattr(self, "screenshot_hotkey_backend", None)
                        if action == "screenshot" else "keyboard"
                    ),
                    "native_thread_id": (
                        getattr(self, "native_screenshot_hotkey_thread_id", None)
                        if action == "screenshot" else None
                    ),
                })
        except Exception as exc:
            gui_dispatch.report_error(self, "hotkey_callback_diagnostic", exc)

    def _enqueue_screenshot_hotkey_from_backend(self, backend, *, generation=None):
        """Deduplicate successfully published actions, not failed queue attempts."""
        if not gui_dispatch.generation_current(self, generation):
            return False
        now_perf = time.perf_counter()
        duplicate = False
        elapsed_ms = None
        try:
            lock = getattr(self, "screenshot_hotkey_callback_lock", None)
            if lock is None:
                lock = threading.Lock()
                self.screenshot_hotkey_callback_lock = lock
            with lock:
                if not gui_dispatch.generation_current(self, generation):
                    return False
                previous = getattr(self, "screenshot_hotkey_last_accepted_callback_perf", None)
                if generation is not None and getattr(self, "_screenshot_callback_generation", None) != generation:
                    previous = None
                if previous is not None:
                    elapsed_ms = max(0.0, (now_perf - float(previous)) * 1000.0)
                    duplicate = elapsed_ms < 300.0
                if not duplicate:
                    event = "screenshot" if generation is None else gui_dispatch.HotkeyEvent("screenshot", generation)
                    self.hotkey_action_queue.put_nowait(event)
                    self.screenshot_hotkey_last_accepted_callback_perf = now_perf
                    self._screenshot_callback_generation = generation
        except Exception as exc:
            gui_dispatch.report_error(self, "screenshot_hotkey_dedupe", exc)
            return False
        if duplicate:
            hotkey_lifecycle.diagnostic(self, "hotkey_callback_duplicate_ignored", {
                "action": "screenshot",
                "backend": backend,
                "elapsed_since_accepted_ms": round(elapsed_ms, 1) if elapsed_ms is not None else None,
                "dedupe_window_ms": 300,
            })
            return False
        self._note_hotkey_callback("screenshot", backend)
        return True

    def _cancel_hotkey_poll(self):
        """Invalidate the owned callback before asking Tk to cancel it."""
        self._hotkey_poll_token = None
        job = getattr(self, "hotkey_poll_job", None)
        self.hotkey_poll_job = None
        if job is not None:
            _screenshot_attempt(self, "cancel_hotkey_poll", lambda: self.root.after_cancel(job))

    def _schedule_hotkey_poll(self):
        """One GUI-owned successor; at most one retry of a failed after()."""
        for _attempt in range(2):
            if not self.running or getattr(self, "_exiting", False):
                return
            token = self._hotkey_poll_token = object()

            def deliver(current=token):
                if current is not getattr(self, "_hotkey_poll_token", None):
                    return
                self._hotkey_poll_token = None
                self.hotkey_poll_job = None
                self.process_hotkey_actions()

            try:
                job = self.root.after(75, deliver)
            except Exception as exc:
                # A backend may have registered the callback before raising.
                # It must never own a later successful retry.
                if token is getattr(self, "_hotkey_poll_token", None):
                    self._hotkey_poll_token = None
                gui_dispatch.report_error(self, "schedule_hotkey_poll", exc)
                continue
            if (token is not getattr(self, "_hotkey_poll_token", None)
                    or not self.running or getattr(self, "_exiting", False)):
                if token is getattr(self, "_hotkey_poll_token", None):
                    self._hotkey_poll_token = None
                _screenshot_attempt(self, "cancel_stale_hotkey_poll", lambda: self.root.after_cancel(job))
                return
            self.hotkey_poll_job = job
            return

    def process_hotkey_actions(self):
        """GUI-only bounded FIFO pump; direct calls replace the owned timer."""
        if getattr(self, "_hotkey_poll_active", False):
            return
        self._hotkey_poll_active = True
        try:
            self._cancel_hotkey_poll()
            if not self.running or getattr(self, "_exiting", False):
                return
            try:
                gui_dispatch.drain(self)
            except Exception as exc:
                gui_dispatch.report_error(self, "hotkey_queue_drain", exc)
            if self.running and not getattr(self, "_exiting", False):
                try:
                    self._deliver_screenshot_fallback()
                except Exception as exc:
                    gui_dispatch.report_error(self, "screenshot_fallback_delivery", exc)
            if self.running and not getattr(self, "_exiting", False):
                try:
                    if vars(self).get("_recording_stop_delivery") is not None:
                        self._deliver_recording_stop_fallback()
                except Exception as exc:
                    gui_dispatch.report_error(self, "recording_stop_delivery.fallback", exc)
            if self.running and not getattr(self, "_exiting", False):
                try:
                    if vars(self).get("_pause_delivery") is not None:
                        self._deliver_pause_fallback()
                except Exception as exc:
                    gui_dispatch.report_error(self, "pause_delivery.fallback", exc)
            if self.running and not getattr(self, "_exiting", False):
                try:
                    if vars(self).get("_segment_launch") is not None:
                        self._deliver_segment_launch()
                except Exception as exc:
                    gui_dispatch.report_error(self, "segment_launch.delivery", exc)
            if self.running and not getattr(self, "_exiting", False):
                try:
                    if vars(self).get("_restart_delivery") is not None:
                        self._deliver_restart_fallback()
                except Exception as exc:
                    gui_dispatch.report_error(self, "restart_delivery.fallback", exc)
            if self.running and not getattr(self, "_exiting", False):
                try:
                    if getattr(self, "device_probe_pending", None):
                        self.start_pending_device_refresh()
                except Exception as exc:
                    gui_dispatch.report_error(self, "pending_device_refresh", exc)
            self._schedule_hotkey_poll()
        finally:
            self._hotkey_poll_active = False

    def handle_record_hotkey(self):
        """Одна клавиша: начать запись либо остановить и сохранить её."""
        if not getattr(self, "running", True) or getattr(self, "_exiting", False):
            return
        now = time.monotonic()
        if now - self.last_record_toggle_hotkey_time < 0.8:
            return
        self.last_record_toggle_hotkey_time = now
        if getattr(self, "is_starting", False) or self.is_finalizing:
            return
        was_recording = self.is_recording
        message = ("Горячая клавиша нажата: останавливаю и сохраняю запись..." if was_recording
                   else "Горячая клавиша нажата: начинаю запись...")
        _screenshot_attempt(self, "record_hotkey_status", lambda: self.status_var.set(message))
        if (not getattr(self, "running", True) or getattr(self, "_exiting", False)
                or getattr(self, "is_starting", False) or self.is_finalizing
                or self.is_recording != was_recording):
            return
        if was_recording:
            self.stop_recording()
        else:
            self.start_recording()

    def handle_pause_hotkey(self):
        """Пауза/продолжение только во время активной записи."""
        if not getattr(self, "running", True) or getattr(self, "_exiting", False):
            return
        now = time.monotonic()
        if now - getattr(self, "last_pause_hotkey_time", 0.0) < 0.8:
            return
        self.last_pause_hotkey_time = now
        if getattr(self, "is_starting", False) or self.is_finalizing:
            return
        if not self.is_recording:
            _screenshot_attempt(self, "pause_hotkey_inactive_status", lambda: self.status_var.set(
                "Пауза доступна только во время записи."))
            return
        was_paused = getattr(self, "is_paused", False)
        _screenshot_attempt(self, "pause_hotkey_status", lambda: self.status_var.set(
            "Горячая клавиша нажата: пауза / продолжение..."))
        if (getattr(self, "running", True) and not getattr(self, "_exiting", False)
                and not getattr(self, "is_starting", False) and not self.is_finalizing
                and self.is_recording and getattr(self, "is_paused", False) == was_paused):
            self.toggle_pause()

    def handle_screenshot_hotkey(self):
        now = time.monotonic()
        if now - self.last_screenshot_hotkey_time < 0.8:
            return
        self.last_screenshot_hotkey_time = now
        self.take_screenshot()

    @staticmethod
    def _normalize_screenshot_capture_key_name(name):
        """Приводит названия keyboard к форме, пригодной для add_hotkey()."""
        return hotkey_rules._normalize_screenshot_capture_key_name(name)

    @staticmethod
    def hotkey_uses_print_screen(hotkey):
        """Определяет Print Screen в одиночной клавише или сочетании."""
        return hotkey_rules.hotkey_uses_print_screen(hotkey)

    @staticmethod
    def parse_native_print_screen_hotkey(hotkey):
        """Готовит Print Screen и его модификаторы для WinAPI RegisterHotKey."""
        parts = [
            ScreenshotsHotkeysMixin._normalize_screenshot_capture_key_name(part)
            for part in str(hotkey or "").split("+")
            if str(part).strip()
        ]
        if not parts:
            return None
        modifier_flags = {
            "alt": 0x0001,
            "ctrl": 0x0002,
            "shift": 0x0004,
            "windows": 0x0008,
        }
        modifiers = 0
        main_keys = []
        normalized_parts = []
        for part in parts:
            if part in modifier_flags:
                modifiers |= modifier_flags[part]
                normalized_parts.append(part)
            else:
                main_keys.append(part)
        if len(main_keys) != 1 or main_keys[0] != "print screen":
            return None
        normalized_parts.append("print screen")
        return {
            "modifiers": modifiers,
            "virtual_key": 0x2C,  # VK_SNAPSHOT
            "normalized_hotkey": "+".join(normalized_parts),
        }

    def _is_native_screenshot_hotkey_healthy(self):
        thread = getattr(self, "native_screenshot_hotkey_thread", None)
        return bool(
            getattr(self, "native_screenshot_hotkey_registered", False)
            and thread is not None
            and thread.is_alive()
            and getattr(self, "native_screenshot_hotkey_thread_id", None)
        )

    def _is_screenshot_hotkey_registered(self):
        backend = str(getattr(self, "screenshot_hotkey_backend", "") or "")
        if backend == "windows_register_hotkey":
            return self._is_native_screenshot_hotkey_healthy()
        return getattr(self, "screenshot_hotkey_handle", None) is not None

    def _native_screenshot_hotkey_worker(
        self,
        config,
        ready_event,
        stop_event,
        result,
        source,
        generation,
    ):
        """Отдельная очередь Windows-сообщений для надёжного глобального Print Screen."""
        registered = False
        hotkey_id = 0x5343
        WM_HOTKEY = 0x0312
        WM_QUIT = 0x0012
        PM_NOREMOVE = 0x0000
        MOD_NOREPEAT = 0x4000
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.UnregisterHotKey.restype = wintypes.BOOL
            user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.GetMessageW.restype = wintypes.BOOL
            user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
            user32.PeekMessageW.restype = wintypes.BOOL
            kernel32.GetCurrentThreadId.argtypes = []
            kernel32.GetCurrentThreadId.restype = wintypes.DWORD

            message = wintypes.MSG()
            # Создаём очередь до публикации thread_id, чтобы PostThreadMessageW
            # при остановке не попал в ещё не готовый поток.
            user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)
            thread_id = int(kernel32.GetCurrentThreadId())
            self.native_screenshot_hotkey_thread_id = thread_id

            if stop_event.is_set():
                result.update({"registered": False, "reason": "cancelled_before_register"})
                ready_event.set()
                return
            ctypes.set_last_error(0)
            registered = bool(user32.RegisterHotKey(
                None,
                hotkey_id,
                int(config["modifiers"]) | MOD_NOREPEAT,
                int(config["virtual_key"]),
            ))
            windows_error = int(ctypes.get_last_error()) if not registered else 0
            self.native_screenshot_hotkey_registered = registered
            result.update({
                "registered": registered,
                "thread_id": thread_id,
                "windows_error": windows_error,
            })
            ready_event.set()
            hotkey_lifecycle.diagnostic(self, 
                "native_screenshot_hotkey_ready" if registered else "native_screenshot_hotkey_failed",
                {
                    "source": source,
                    "generation": generation,
                    "hotkey": config["normalized_hotkey"],
                    "thread_id": thread_id,
                    "registered": registered,
                    "windows_error": windows_error,
                    "windows_error_text": (
                        ctypes.FormatError(windows_error).strip() if windows_error else ""
                    ),
                    "backend": "windows_register_hotkey",
                },
                level="INFO" if registered else "ERROR",
            )
            if not registered:
                return

            while not stop_event.is_set():
                message_result = int(user32.GetMessageW(ctypes.byref(message), None, 0, 0))
                if message_result == 0 or stop_event.is_set() or int(message.message) == WM_QUIT:
                    break
                if message_result == -1:
                    error_code = int(ctypes.get_last_error())
                    raise OSError(error_code, ctypes.FormatError(error_code))
                if int(message.message) == WM_HOTKEY and int(message.wParam) == hotkey_id:
                    self._enqueue_screenshot_hotkey_from_backend("windows_register_hotkey", generation=generation)
        except Exception as exc:
            result.setdefault("registered", False)
            result["error"] = repr(exc)
            self.native_screenshot_hotkey_registered = False
            if not ready_event.is_set():
                ready_event.set()
            gui_dispatch.report_error(self, "native_screenshot_hotkey_worker", exc)
        finally:
            if registered:
                try:
                    if not user32.UnregisterHotKey(None, hotkey_id):
                        error_code = int(ctypes.get_last_error())
                        raise OSError(error_code, ctypes.FormatError(error_code))
                except Exception as exc:
                    gui_dispatch.report_error(self, "native_screenshot_hotkey_unregister", exc)
            self.native_screenshot_hotkey_registered = False
            hotkey_lifecycle.diagnostic(self, "native_screenshot_hotkey_stopped", {
                "source": source,
                "generation": generation,
                "hotkey": config.get("normalized_hotkey"),
                "stop_requested": stop_event.is_set(),
                "backend": "windows_register_hotkey",
            })

    def _stop_native_screenshot_hotkey(self, reason="reconfigure", join_timeout=1.5):
        thread = getattr(self, "native_screenshot_hotkey_thread", None)
        thread_id = getattr(self, "native_screenshot_hotkey_thread_id", None)
        stop_event = getattr(self, "native_screenshot_hotkey_stop_event", None)
        existed = thread is not None
        if stop_event is not None:
            stop_event.set()
        post_result = None
        windows_error = 0
        if os.name == "nt" and thread_id and thread is not None and thread.is_alive():
            try:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                user32.PostThreadMessageW.restype = wintypes.BOOL
                ctypes.set_last_error(0)
                post_result = bool(user32.PostThreadMessageW(int(thread_id), 0x0012, 0, 0))
                if not post_result:
                    windows_error = int(ctypes.get_last_error())
            except Exception as exc:
                gui_dispatch.report_error(self, "stop_native_screenshot_hotkey.post_quit", exc)
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=max(0.0, float(join_timeout)))
        thread_alive = bool(thread is not None and thread.is_alive())
        if existed:
            hotkey_lifecycle.diagnostic(self, "native_screenshot_hotkey_stop_result", {
                "reason": reason,
                "thread_id": thread_id,
                "post_quit_result": post_result,
                "windows_error": windows_error,
                "thread_alive_after_join": thread_alive,
            }, level="WARN" if thread_alive else "INFO")
        if not thread_alive:
            self.native_screenshot_hotkey_thread = None
            self.native_screenshot_hotkey_thread_id = None
            self.native_screenshot_hotkey_ready_event = None
            self.native_screenshot_hotkey_stop_event = None
            self.native_screenshot_hotkey_registered = False
        return not thread_alive

    def _start_native_screenshot_hotkey(self, hotkey, source, generation):
        config = self.parse_native_print_screen_hotkey(hotkey)
        if os.name != "nt" or not config:
            return False, {"reason": "unsupported_hotkey_or_platform"}
        if not self._stop_native_screenshot_hotkey(reason="before_register"):
            return False, {"reason": "previous_native_thread_still_alive"}
        try:
            ready_event = threading.Event()
            stop_event = threading.Event()
            result = {}
            thread = threading.Thread(
                target=self._native_screenshot_hotkey_worker,
                args=(config, ready_event, stop_event, result, source, generation),
                daemon=True,
                name="NativeScreenshotHotkey",
            )
            self.native_screenshot_hotkey_ready_event = ready_event
            self.native_screenshot_hotkey_stop_event = stop_event
            self.native_screenshot_hotkey_thread = thread
            thread.start()
        except Exception as exc:
            self.native_screenshot_hotkey_thread = None
            self.native_screenshot_hotkey_ready_event = None
            self.native_screenshot_hotkey_stop_event = None
            self.native_screenshot_hotkey_last_result = {
                "registered": False,
                "reason": "thread_start_failed",
                "error": repr(exc),
            }
            gui_dispatch.report_error(self, "start_native_screenshot_hotkey_thread", exc)
            return False, dict(self.native_screenshot_hotkey_last_result)
        ready = ready_event.wait(timeout=1.5)
        if not ready:
            self._stop_native_screenshot_hotkey(reason="registration_timeout")
            # A late worker update must not turn a timed-out registration into success.
            result = {**result, "registered": False, "reason": "registration_timeout"}
        elif not result.get("registered"):
            self._stop_native_screenshot_hotkey(reason="registration_failed")
        self.native_screenshot_hotkey_last_result = dict(result)
        return bool(ready and result.get("registered") and self._is_native_screenshot_hotkey_healthy()), result

    def _remove_registered_hotkeys(self):
        """Release only owned registrations, retaining failed handles for retry."""
        # Invalidate queued and in-flight registration callbacks even on failed release.
        self._hotkey_registrations_enabled = False
        success = hotkey_lifecycle.release_keyboard_handles(self, (
            "hotkey_handle",
            "pause_hotkey_handle",
            "screenshot_hotkey_handle",
            "screenshot_hotkey_backup_handle",
        ), keyboard.remove_hotkey if HOTKEY_AVAILABLE else None)
        if not self._stop_native_screenshot_hotkey(reason="remove_registered_hotkeys"):
            success = False
        if success:
            self.screenshot_hotkey_backend = None
            self.native_screenshot_hotkey_last_result = None
        return success

    def on_screenshot_hotkey_field_clicked(self, _event=None):
        """Начинает выбор, когда пользователь нажал прямо на поле клавиши."""
        if not getattr(self, "screenshot_hotkey_capture_active", False):
            self.root.after_idle(self.begin_screenshot_hotkey_capture)
        return "break"

    def begin_screenshot_hotkey_capture(self):
        """Install the owned capture hook before optional UI feedback."""
        if getattr(self, "_exiting", False) or not getattr(self, "running", True):
            return
        if not HOTKEY_AVAILABLE:
            message = "Выбор нажатием недоступен: установи pip install keyboard"
            _screenshot_attempt(self, "hotkey_capture_unavailable", lambda: self.screenshot_status_var.set(message))
            _screenshot_attempt(self, "hotkey_capture_unavailable_main", lambda: self.status_var.set(message))
            return
        if getattr(self, "screenshot_hotkey_capture_active", False):
            return
        if (getattr(self, "screenshot_hotkey_capture_hook", None) is not None
                and not self._close_screenshot_hotkey_capture(restore_hotkeys=False)):
            return
        if not self._remove_registered_hotkeys():
            _screenshot_attempt(self, "hotkey_capture_release_failed", lambda: self.screenshot_status_var.set(
                "Не удалось освободить прежние горячие клавиши. Повтори попытку."))
            return
        with self.screenshot_hotkey_capture_lock:
            generation = getattr(self, "_hotkey_capture_generation", 0) + 1
            self._hotkey_capture_generation = generation
            self.screenshot_hotkey_capture_active = True
            self.screenshot_hotkey_capture_pressed = []
            self.screenshot_hotkey_capture_result_sent = False
        try:
            # suppress=True prevents Windows Snipping Tool during Print Screen selection.
            self.screenshot_hotkey_capture_hook = keyboard.hook(
                lambda event: self._on_screenshot_hotkey_capture_event(event, generation=generation),
                suppress=True,
            )
        except Exception as exc:
            if self._close_screenshot_hotkey_capture(restore_hotkeys=False):
                self.register_hotkey()
            _screenshot_attempt(self, "hotkey_capture_restore_display", lambda: self.screenshot_hotkey_display_var.set(
                self.screenshot_hotkey_var.get()))
            message = f"Не удалось включить выбор клавиши: {exc}"
            _screenshot_attempt(self, "hotkey_capture_failed_status", lambda: self.screenshot_status_var.set(message))
            _screenshot_attempt(self, "hotkey_capture_failed_main", lambda: self.status_var.set(message))
            hotkey_lifecycle.diagnostic(self, "screenshot_hotkey_capture_failed", {"error": repr(exc)}, level="ERROR")
            return
        _screenshot_attempt(self, "hotkey_capture_display", lambda: self.screenshot_hotkey_display_var.set(
            "Нажмите клавишу…  Esc — отмена"))
        if (self.screenshot_hotkey_capture_active and not getattr(self, "_exiting", False)
                and generation == getattr(self, "_hotkey_capture_generation", None)):
            _screenshot_attempt(self, "hotkey_capture_wait_status", lambda: self.screenshot_status_var.set(
                "Ожидаю нажатие клавиши для скриншота..."))

    def _on_screenshot_hotkey_capture_event(self, event, *, generation=None):
        """Callback keyboard-потока: собирает сочетание и отправляет его GUI."""
        name = self._normalize_screenshot_capture_key_name(getattr(event, "name", ""))
        event_type = str(getattr(event, "event_type", "")).lower()
        if not name or event_type not in {"down", "up"}:
            return

        modifier_order = ("ctrl", "shift", "alt", "windows")
        result = None
        should_send = False
        with self.screenshot_hotkey_capture_lock:
            active_generation = getattr(self, "_hotkey_capture_generation", None)
            if (not self.screenshot_hotkey_capture_active or self.screenshot_hotkey_capture_result_sent
                    or getattr(self, "_exiting", False) or not getattr(self, "running", True)
                    or (generation is not None and generation != active_generation)):
                return

            if event_type == "up":
                if name in modifier_order:
                    self.screenshot_hotkey_capture_pressed = [
                        item for item in self.screenshot_hotkey_capture_pressed if item != name
                    ]
                return

            if name == "esc":
                self.screenshot_hotkey_capture_result_sent = True
                should_send = True
            elif name in modifier_order:
                if name not in self.screenshot_hotkey_capture_pressed:
                    self.screenshot_hotkey_capture_pressed.append(name)
                return
            else:
                names = [item for item in modifier_order if item in self.screenshot_hotkey_capture_pressed]
                names.append(name)
                try:
                    result = str(keyboard.get_hotkey_name(names) or "").strip().lower()
                except Exception:
                    result = "+".join(names)
                if not result:
                    result = "+".join(names)
                self.screenshot_hotkey_capture_result_sent = True
                should_send = True

        if should_send:
            delivered = self.enqueue_hotkey_action(("screenshot_hotkey_captured", result, None, generation))
            if not delivered:
                with self.screenshot_hotkey_capture_lock:
                    if (self.screenshot_hotkey_capture_active
                            and active_generation == getattr(self, "_hotkey_capture_generation", None)):
                        self.screenshot_hotkey_capture_result_sent = False

    def _close_screenshot_hotkey_capture(self, restore_hotkeys=True):
        """Снимает временный keyboard-hook и закрывает окно выбора."""
        with self.screenshot_hotkey_capture_lock:
            self.screenshot_hotkey_capture_active = False
            self.screenshot_hotkey_capture_pressed = []
            self.screenshot_hotkey_capture_result_sent = False

        hook = self.screenshot_hotkey_capture_hook
        if hook is not None:
            try:
                if not HOTKEY_AVAILABLE:
                    raise RuntimeError("keyboard backend unavailable")
                keyboard.unhook(hook)
            except Exception as exc:
                gui_dispatch.report_error(self, "close_screenshot_hotkey_capture.unhook", exc)
                _screenshot_attempt(self, "hotkey_capture_unhook_status", lambda: self.screenshot_status_var.set(
                    "Не удалось снять перехват клавиш. Повтори попытку или закрой программу."))
                return False
            self.screenshot_hotkey_capture_hook = None

        if restore_hotkeys and not getattr(self, "_exiting", False):
            self.register_hotkey()
        return True

    def cancel_screenshot_hotkey_capture(self):
        if not getattr(self, "screenshot_hotkey_capture_active", False):
            return
        if not self._close_screenshot_hotkey_capture(restore_hotkeys=True):
            return
        if getattr(self, "_exiting", False):
            return
        def feedback():
            current = self.screenshot_hotkey_var.get().strip()
            _screenshot_attempt(self, "hotkey_capture_cancel_display", lambda: self.screenshot_hotkey_display_var.set(current))
            self.screenshot_status_var.set(
                f"Выбор отменён. Текущая клавиша скриншота: {current or 'не назначена'}")
        _screenshot_attempt(self, "hotkey_capture_cancel_feedback", feedback)

    def _finish_screenshot_hotkey_capture(self, hotkey, error_text=None, generation=None):
        """GUI consumes a current capture result; feedback cannot own registration."""
        if (getattr(self, "_exiting", False) or not getattr(self, "running", True)
                or not getattr(self, "screenshot_hotkey_capture_active", False)
                or (generation is not None and generation != getattr(self, "_hotkey_capture_generation", None))):
            return
        def restore_display():
            _screenshot_attempt(self, "hotkey_capture_result_display", lambda: self.screenshot_hotkey_display_var.set(
                self.screenshot_hotkey_var.get()))
        def show_message(message):
            _screenshot_attempt(self, "hotkey_capture_result_status", lambda: self.screenshot_status_var.set(message))
            _screenshot_attempt(self, "hotkey_capture_result_main", lambda: self.status_var.set(message))
        if not self._close_screenshot_hotkey_capture(restore_hotkeys=False):
            restore_display()
            return
        if getattr(self, "_exiting", False):
            return
        if error_text or not hotkey:
            self.register_hotkey()
            restore_display()
            if error_text:
                show_message(f"Не удалось распознать клавишу: {error_text}")
            else:
                _screenshot_attempt(self, "hotkey_capture_cancel_status", lambda: self.screenshot_status_var.set(
                    f"Выбор отменён. Текущая клавиша скриншота: {self.screenshot_hotkey_var.get().strip() or 'не назначена'}"))
            return
        try:
            message = self.hotkey_validation_error("screenshot", hotkey)
            if not message:
                self.screenshot_hotkey_var.set(str(hotkey).strip().lower())
        except Exception as exc:
            gui_dispatch.report_error(self, "hotkey_capture_apply", exc)
            self.register_hotkey()
            restore_display()
            show_message(f"Не удалось применить клавишу: {exc}")
            return
        if message:
            self.register_hotkey()
            restore_display()
            show_message(message)
            return
        if (getattr(self, "_exiting", False)
                or (generation is not None and generation != getattr(self, "_hotkey_capture_generation", None))):
            return
        if self.hotkey_job:
            try:
                self.root.after_cancel(self.hotkey_job)
            except Exception:
                pass
            self.hotkey_job = None
        self.register_hotkey()
        self.schedule_save_settings()
        restore_display()
        _screenshot_attempt(self, "hotkey_capture_completed_log", lambda: hotkey_lifecycle.diagnostic(
            self, "screenshot_hotkey_captured", {
                "hotkey": self.screenshot_hotkey_var.get().strip(),
                "print_screen_suppressed": self.hotkey_uses_print_screen(hotkey),
            }))

    @staticmethod
    def hotkey_identity(value):
        text = str(value).strip().lower()
        if not text:
            return ()
        if len(text) == 1:
            return ((text,),)
        normalize_name = getattr(keyboard, "normalize_name", None) if HOTKEY_AVAILABLE else None
        aliases = {"control": "ctrl", "escape": "esc", "win": "windows", "spacebar": "space"}

        def normalize(key):
            name = key.strip()
            return normalize_name(name) if name and normalize_name is not None else aliases.get(name, name)

        return tuple(tuple(sorted(normalize(key) for key in stroke.split("+"))) for stroke in text.split(","))

    @staticmethod
    def hotkey_identities_overlap(first, second):
        return hotkey_rules.hotkey_identities_overlap(first, second)

    def hotkey_validation_error(self, action, value):
        candidate = self.hotkey_identity(value)
        if not candidate:
            return "Введите сочетание клавиш."
        for name, title, var in (
            ("record", "записи", self.hotkey_var),
            ("pause", "паузы", self.pause_hotkey_var),
            ("screenshot", "скриншота", self.screenshot_hotkey_var),
        ):
            if name != action and self.hotkey_identities_overlap(candidate, self.hotkey_identity(var.get())):
                return f"Это сочетание уже назначено для {title}. Выберите другое."
        return ""

    def _cancel_hotkey_recovery_jobs(self):
        jobs = list(getattr(self, "hotkey_recovery_jobs", []) or [])
        self._hotkey_recovery_generation = getattr(self, "_hotkey_recovery_generation", 0) + 1
        self.hotkey_recovery_jobs = []
        for job in jobs:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass

    def schedule_startup_hotkey_recovery(self):
        """Повторно поднимает global hook после входа в Windows.

        При автозапуске Explorer, Ножницы, оверлеи и драйверы клавиатуры ещё
        могут инициализироваться. Одна ранняя регистрация keyboard.add_hotkey()
        иногда остаётся формально успешной, но фактически не получает Print Screen.
        Уже подтверждённый Windows RegisterHotKey не пересоздаём: остановка его
        потока сообщений может ждать Windows и на это время блокировать Tkinter.
        """
        self._cancel_hotkey_recovery_jobs()
        if (not getattr(self, "started_from_windows_startup", False) or not HOTKEY_AVAILABLE
                or getattr(self, "_exiting", False) or not getattr(self, "running", True)):
            return
        generation = self._hotkey_recovery_generation

        def current():
            return (generation == self._hotkey_recovery_generation
                    and not getattr(self, "_exiting", False) and getattr(self, "running", True))

        def schedule(delay, action):
            claimed = False
            handle = None

            def deliver():
                nonlocal claimed
                if claimed or not current():
                    return
                claimed = True
                if handle in self.hotkey_recovery_jobs:
                    self.hotkey_recovery_jobs.remove(handle)
                try:
                    action()
                except Exception as exc:
                    gui_dispatch.report_error(self, "startup_hotkey_recovery", exc)

            if not current():
                return
            try:
                handle = self.root.after(delay, deliver)
            except Exception as exc:
                claimed = True
                gui_dispatch.report_error(self, "schedule_hotkey_recovery", exc)
                return
            if claimed or not current():
                _screenshot_attempt(self, "cancel_stale_hotkey_recovery", lambda: self.root.after_cancel(handle))
            else:
                self.hotkey_recovery_jobs.append(handle)

        delays = (3000, 10000, 30000)
        for attempt, delay_ms in enumerate(delays, start=1):
            def retry(current_attempt=attempt, current_delay=delay_ms):
                try:
                    if (
                        getattr(self, "screenshot_hotkey_backend", None) == "windows_register_hotkey"
                        and self._is_native_screenshot_hotkey_healthy()
                    ):
                        hotkey_lifecycle.diagnostic(self, "hotkey_startup_recovery_skipped_healthy", {
                            "recovery_attempt": current_attempt,
                            "scheduled_delay_ms": current_delay,
                            "generation": getattr(self, "hotkey_registration_generation", 0),
                            "screenshot_backend": "windows_register_hotkey",
                            "native_thread_id": getattr(self, "native_screenshot_hotkey_thread_id", None),
                            "reason": "healthy_native_registration_is_kept_to_avoid_gui_thread_wait",
                        })
                        return
                    self.register_hotkey(
                        source="windows_startup_recovery",
                        recovery_attempt=current_attempt,
                    )
                except Exception as exc:
                    gui_dispatch.report_error(self, "startup_hotkey_recovery", exc)
            schedule(delay_ms, retry)

        def write_startup_health_summary():
            if getattr(self, "_exiting", False) or not getattr(self, "running", True):
                return
            explorer_ready = None
            if os.name == "nt":
                try:
                    # Обход всех процессов через psutil здесь выполнялся в
                    # Tkinter-потоке. На проблемном автозапуске лог обрывался
                    # прямо перед этой проверкой, а панель и трей переставали
                    # отвечать. GetShellWindow даёт нужный диагностический
                    # ответ одним быстрым вызовом WinAPI без обхода процессов.
                    user32 = ctypes.WinDLL("user32", use_last_error=True)
                    user32.GetShellWindow.argtypes = []
                    user32.GetShellWindow.restype = wintypes.HWND
                    explorer_ready = bool(user32.GetShellWindow())
                except Exception:
                    explorer_ready = None
            screenshot_registered = self._is_screenshot_hotkey_registered()
            native_registration_reused = bool(
                getattr(self, "screenshot_hotkey_backend", None) == "windows_register_hotkey"
                and self._is_native_screenshot_hotkey_healthy()
            )
            hotkey_lifecycle.diagnostic(self, "startup_hotkey_health_summary", {
                "started_from_windows_startup": True,
                "registration_generation": getattr(self, "hotkey_registration_generation", 0),
                "expected_generation_after_recovery": (
                    getattr(self, "hotkey_registration_generation", 0)
                    if native_registration_reused else 4
                ),
                "record_registered": getattr(self, "hotkey_handle", None) is not None,
                "screenshot_registered": screenshot_registered,
                "screenshot_backend": getattr(self, "screenshot_hotkey_backend", None),
                "native_thread_id": getattr(self, "native_screenshot_hotkey_thread_id", None),
                "native_thread_alive": bool(
                    getattr(self, "native_screenshot_hotkey_thread", None)
                    and self.native_screenshot_hotkey_thread.is_alive()
                ),
                "native_registered": bool(getattr(self, "native_screenshot_hotkey_registered", False)),
                "screenshot_hotkey": self.screenshot_hotkey_var.get().strip(),
                "print_screen_suppressed": self.hotkey_uses_print_screen(self.screenshot_hotkey_var.get()),
                "callback_counts_since_start": dict(getattr(self, "hotkey_callback_counts", {}) or {}),
                "explorer_ready": explorer_ready,
                "note_for_ai": (
                    "Для backend=windows_register_hotkey registered=true означает успешный ответ WinAPI "
                    "и живой поток сообщений; здоровая нативная регистрация при автозапуске не пересоздаётся. "
                    "Для keyboard окончательная проверка — hotkey_callback_received."
                ),
            }, level="INFO" if screenshot_registered else "WARN")
            if not screenshot_registered and self.screenshot_hotkey_var.get().strip():
                hotkey_lifecycle.diagnostic(self, "startup_hotkey_health_repair_requested", {
                    "registration_generation": getattr(self, "hotkey_registration_generation", 0),
                    "screenshot_backend": getattr(self, "screenshot_hotkey_backend", None),
                    "native_last_result": getattr(self, "native_screenshot_hotkey_last_result", None),
                }, level="WARN")
                self.register_hotkey(source="startup_health_repair", recovery_attempt=4)

        schedule(32000, write_startup_health_summary)
        hotkey_lifecycle.diagnostic(self, "hotkey_startup_recovery_scheduled", {
            "delays_ms": list(delays),
            "health_summary_delay_ms": 32000,
            "screenshot_hotkey": self.screenshot_hotkey_var.get().strip(),
            "started_from_windows_startup": True,
        })

    def register_hotkey(self, source="normal", recovery_attempt=None):
        if self.initializing or getattr(self, "_exiting", False):
            return False
        if getattr(self, "screenshot_hotkey_capture_active", False):
            hotkey_lifecycle.diagnostic(self, "hotkey_registration_skipped", {
                "source": source,
                "reason": "screenshot_hotkey_capture_active",
                "recovery_attempt": recovery_attempt,
            }, level="WARN")
            return False
        if not HOTKEY_AVAILABLE:
            message = "Горячие клавиши недоступны: установи pip install keyboard"
            _screenshot_attempt(self, "hotkey_registration_status", lambda: self.status_var.set(message))
            _screenshot_attempt(self, "hotkey_registration_screenshot_status", lambda: self.screenshot_status_var.set(message))
            hotkey_lifecycle.diagnostic(self, "hotkey_registration_unavailable", {"source": source}, level="ERROR")
            return False

        try:
            record_hotkey = self.hotkey_var.get().strip()
            pause_hotkey = self.pause_hotkey_var.get().strip()
            screenshot_hotkey = self.screenshot_hotkey_var.get().strip()
        except Exception as exc:
            gui_dispatch.report_error(self, "hotkey_registration_input", exc)
            return False
        if getattr(self, "_exiting", False):
            return False
        self.hotkey_registration_generation = int(getattr(self, "hotkey_registration_generation", 0)) + 1
        generation = self.hotkey_registration_generation
        started = time.perf_counter()
        hotkey_lifecycle.diagnostic(self, "hotkey_registration_start", {
            "source": source,
            "recovery_attempt": recovery_attempt,
            "generation": generation,
            "record_hotkey": record_hotkey,
            "pause_hotkey": pause_hotkey,
            "screenshot_hotkey": screenshot_hotkey,
            "started_from_windows_startup": getattr(self, "started_from_windows_startup", False),
        })

        if (getattr(self, "screenshot_hotkey_capture_hook", None) is not None
                and not self._close_screenshot_hotkey_capture(restore_hotkeys=False)):
            return False
        if not self._remove_registered_hotkeys():
            message = "Не удалось освободить прежние горячие клавиши. Повтори попытку."
            _screenshot_attempt(self, "hotkey_registration_status", lambda: self.status_var.set(message))
            _screenshot_attempt(self, "hotkey_registration_screenshot_status", lambda: self.screenshot_status_var.set(message))
            return False
        try:
            normalized_record = self.hotkey_identity(record_hotkey)
            normalized_pause = self.hotkey_identity(pause_hotkey)
            normalized_screenshot = self.hotkey_identity(screenshot_hotkey)
            record_pause_conflict = self.hotkey_identities_overlap(normalized_record, normalized_pause)
            record_screenshot_conflict = self.hotkey_identities_overlap(normalized_record, normalized_screenshot)
            pause_screenshot_conflict = self.hotkey_identities_overlap(normalized_pause, normalized_screenshot)
        except Exception as exc:
            gui_dispatch.report_error(self, "hotkey_registration_normalize", exc)
            _screenshot_attempt(self, "hotkey_registration_normalize_status", lambda: self.status_var.set(
                "Не удалось проверить сочетания горячих клавиш. Повтори попытку."))
            return False
        self._hotkey_registrations_enabled = True
        self.native_screenshot_hotkey_last_result = None
        messages = []
        failures = []
        screenshot_status = None

        if record_hotkey:
            try:
                self.hotkey_handle = keyboard.add_hotkey(
                    record_hotkey,
                    lambda: self.enqueue_hotkey_action("record", generation=generation),
                )
                messages.append(f"запись — {record_hotkey}")
            except Exception as exc:
                failures.append("record")
                messages.append(f"ошибка клавиши записи «{record_hotkey}»: {exc}")
                hotkey_lifecycle.diagnostic(self, "record_hotkey_registration_failed", {
                    "hotkey": record_hotkey, "error": repr(exc), "source": source,
                    "recovery_attempt": recovery_attempt, "generation": generation,
                }, level="ERROR")

        if record_pause_conflict:
            failures.append("pause_conflict")
            message = "Клавиша паузы совпадает с клавишей записи. Выбери другое сочетание."
            messages.append(message)
        elif pause_screenshot_conflict:
            failures.append("pause_conflict")
            message = "Клавиша паузы совпадает с клавишей скриншота. Выбери другое сочетание."
            messages.append(message)
        elif pause_hotkey:
            try:
                self.pause_hotkey_handle = keyboard.add_hotkey(
                    pause_hotkey,
                    lambda: self.enqueue_hotkey_action("pause", generation=generation),
                )
                messages.append(f"пауза — {pause_hotkey}")
            except Exception as exc:
                failures.append("pause")
                messages.append(f"ошибка клавиши паузы «{pause_hotkey}»: {exc}")
                hotkey_lifecycle.diagnostic(self, "pause_hotkey_registration_failed", {
                    "hotkey": pause_hotkey, "error": repr(exc), "source": source,
                    "recovery_attempt": recovery_attempt, "generation": generation,
                }, level="ERROR")

        if record_screenshot_conflict:
            failures.append("screenshot_conflict")
            message = "Клавиша скриншота совпадает с клавишей записи. Выбери другое сочетание."
            screenshot_status = message
            messages.append(message)
        elif pause_screenshot_conflict:
            failures.append("screenshot_conflict")
            message = "Клавиша скриншота совпадает с клавишей паузы. Выбери другое сочетание."
            screenshot_status = message
            messages.append(message)
        elif screenshot_hotkey:
            try:
                suppress = self.hotkey_uses_print_screen(screenshot_hotkey)
                native_result = None
                native_success = False
                if suppress and os.name == "nt":
                    native_success, native_result = self._start_native_screenshot_hotkey(
                        screenshot_hotkey,
                        source,
                        generation,
                    )
                if native_success:
                    self.screenshot_hotkey_backend = "windows_register_hotkey"
                    try:
                        # Сторонняя программа записи экрана может поглотить
                        # Print Screen своим low-level hook до доставки WM_HOTKEY.
                        # Резервный несупрессивный hook получает ту же клавишу,
                        # а дедупликация не даёт создать два снимка.
                        self.screenshot_hotkey_backup_handle = keyboard.add_hotkey(
                            screenshot_hotkey,
                            lambda: self._enqueue_screenshot_hotkey_from_backend("keyboard_backup", generation=generation),
                            suppress=False,
                        )
                        hotkey_lifecycle.diagnostic(self, "screenshot_hotkey_backup_ready", {
                            "source": source,
                            "generation": generation,
                            "hotkey": screenshot_hotkey,
                            "primary_backend": "windows_register_hotkey",
                            "backup_backend": "keyboard",
                            "suppress": False,
                        })
                    except Exception as backup_exc:
                        self.screenshot_hotkey_backup_handle = None
                        hotkey_lifecycle.diagnostic(self, "screenshot_hotkey_backup_failed", {
                            "source": source,
                            "generation": generation,
                            "hotkey": screenshot_hotkey,
                            "error": repr(backup_exc),
                        }, level="WARN")
                else:
                    native_thread = getattr(self, "native_screenshot_hotkey_thread", None)
                    if native_thread is not None and native_thread.is_alive():
                        raise RuntimeError("Предыдущий поток WinAPI ещё не остановлен.")
                    self.screenshot_hotkey_handle = keyboard.add_hotkey(
                        screenshot_hotkey,
                        lambda: self._enqueue_screenshot_hotkey_from_backend("keyboard_fallback", generation=generation),
                        suppress=suppress,
                    )
                    self.screenshot_hotkey_backend = (
                        "keyboard_fallback" if suppress and os.name == "nt" else "keyboard"
                    )
                    if native_result is not None:
                        hotkey_lifecycle.diagnostic(self, "native_screenshot_hotkey_fallback", {
                            "source": source,
                            "generation": generation,
                            "hotkey": screenshot_hotkey,
                            "native_result": native_result,
                            "fallback_backend": "keyboard",
                        }, level="WARN")
                screenshot_status = f"Горячая клавиша скриншота: {screenshot_hotkey}"
                messages.append(f"скриншот — {screenshot_hotkey}")
            except Exception as exc:
                failures.append("screenshot")
                message = f"Не удалось назначить клавишу скриншота «{screenshot_hotkey}»: {exc}"
                screenshot_status = message
                messages.append(message)
                hotkey_lifecycle.diagnostic(self, "screenshot_hotkey_registration_failed", {
                    "hotkey": screenshot_hotkey, "error": repr(exc), "source": source,
                    "recovery_attempt": recovery_attempt, "generation": generation,
                }, level="ERROR")

        self.hotkey_last_registration_perf = time.perf_counter()
        success = not failures
        if screenshot_status is not None:
            _screenshot_attempt(self, "hotkey_registration_screenshot_status", lambda: self.screenshot_status_var.set(screenshot_status))
        if not getattr(self, "_exiting", False):
            _screenshot_attempt(self, "hotkey_registration_status", lambda: self.status_var.set(
                "Горячие клавиши: " + ("; ".join(messages) if messages else "не назначены")))
        _screenshot_attempt(self, "hotkey_registration_summary", lambda: hotkey_lifecycle.diagnostic(
            self, "hotkey_registration_success" if success else "hotkey_registration_partial", {
            "source": source,
            "recovery_attempt": recovery_attempt,
            "generation": generation,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
            "record_hotkey": record_hotkey,
            "record_registered": self.hotkey_handle is not None,
            "screenshot_hotkey": screenshot_hotkey,
            "screenshot_registered": self._is_screenshot_hotkey_registered(),
            "screenshot_backend": getattr(self, "screenshot_hotkey_backend", None),
            "screenshot_backup_registered": getattr(self, "screenshot_hotkey_backup_handle", None) is not None,
            "native_thread_id": getattr(self, "native_screenshot_hotkey_thread_id", None),
            "native_thread_alive": bool(
                getattr(self, "native_screenshot_hotkey_thread", None)
                and self.native_screenshot_hotkey_thread.is_alive()
            ),
            "native_registered": bool(getattr(self, "native_screenshot_hotkey_registered", False)),
            "native_last_result": getattr(self, "native_screenshot_hotkey_last_result", None),
            "print_screen_suppressed": self.hotkey_uses_print_screen(screenshot_hotkey),
            "failures": failures,
            "note_for_ai": (
                "Print Screen в Windows использует RegisterHotKey с отдельным потоком сообщений. "
                "При автозапуске здоровая нативная регистрация сохраняется; "
                "fallback backend повторно проверяется через 3/10/30 секунд."
            ),
        }, level="INFO" if success else "WARN"))
        return success
