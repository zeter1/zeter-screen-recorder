from ..shared import *
from .. import region_geometry, gui_dispatch
from ..components import capture_palette, selector_events
from ..components.selector_state import new_selector_state


class CaptureRegionUiMixin:
    def _region_label(self):
        r = getattr(self, "capture_region", None)
        if r and len(r) == 4:
            return f"Область {int(r[2])}×{int(r[3])} @ ({int(r[0])},{int(r[1])})"
        return "Весь экран"

    @staticmethod
    def normalize_capture_region_drag(start_x, start_y, end_x, end_y, minimum_size=16):
        """Нормализует выделение в координатах виртуального рабочего стола."""
        return region_geometry.normalize_capture_region_drag(start_x, start_y, end_x, end_y, minimum_size)

    def select_capture_region(
        self,
        on_done=None,
        allow_while_recording=False,
        hint_text=None,
        on_result=None,
        purpose="recording",
        background_image=None,
        screen_rect=None,
        enable_annotations=False,
    ):
        """Полноэкранный выбор прямоугольной области мышью.

        Старый callback on_done(region) сохраняется для совместимости.
        Новый on_result(region, details) дополнительно получает точную причину
        результата, координаты и длительность выбора для диагностики.
        Координаты берутся в пикселях виртуального рабочего стола, поэтому выбор
        работает и на мультимониторных конфигурациях, включая мониторы с
        отрицательными координатами Windows. Для скриншота выбор можно разрешить
        во время записи через allow_while_recording=True.
        """
        purpose = str(purpose or "recording")
        annotation_enabled = bool(enable_annotations and background_image is not None and purpose == "screenshot")
        selector_started = time.perf_counter()
        done_called = {"v": False}

        def finish(region=None, status="cancelled", details=None):
            if done_called["v"]:
                return
            done_called["v"] = True
            result = {
                "purpose": purpose,
                "status": str(status or "cancelled"),
                "region": list(region) if region else None,
                "elapsed_sec": round(time.perf_counter() - selector_started, 3),
            }
            if isinstance(details, dict):
                result.update(details)
                result["purpose"] = purpose
                result["status"] = str(status or details.get("status") or "cancelled")
                result["region"] = list(region) if region else None
            try:
                level = "WARN" if result["status"] in {"selector_error", "release_without_press"} else "INFO"
                log_result = dict(result)
                annotation_commands = log_result.pop("annotations", None)
                if annotation_commands is not None:
                    log_result["annotation_count"] = len(annotation_commands)
                    log_result["annotation_tools"] = sorted({
                        str(item.get("tool"))
                        for item in annotation_commands
                        if isinstance(item, dict) and item.get("tool")
                    })
                self.diagnostic_log("capture_region_selection_finished", log_result, level=level)
            except Exception as exc:
                gui_dispatch.report_error(self, "capture_region_selection_finished_log", exc)
            try:
                if on_result:
                    on_result(region, result)
                elif on_done:
                    on_done(region)
            except Exception as exc:
                gui_dispatch.report_error(self, "capture_region_result_callback", exc)

        if getattr(self, "is_recording", False) and not allow_while_recording:
            messagebox.showinfo("Область", "Нельзя менять область во время записи.")
            finish(status="blocked_while_recording")
            return

        sel = None
        try:
            sel = tk.Toplevel(self.root)
            if screen_rect is None:
                vx, vy, vw, vh = self.get_virtual_screen_rect()
            else:
                vx, vy, vw, vh = [int(value) for value in screen_rect]
            sel.overrideredirect(True)
            sel.geometry(f"{vw}x{vh}{vx:+d}{vy:+d}")
            if background_image is None:
                try:
                    sel.attributes("-alpha", 0.3)
                except Exception:
                    pass
            sel.attributes("-topmost", True)
            canvas = tk.Canvas(sel, cursor="cross", bg="gray20", highlightthickness=0)
            canvas.pack(fill="both", expand=True)
            background_mode = "live_transparent_overlay"
            if background_image is not None:
                if ImageTk is None or Image is None:
                    raise RuntimeError("Pillow ImageTk недоступен для показа сохранённого кадра.")
                display_image = background_image
                resized_display_image = None
                if tuple(background_image.size) != (int(vw), int(vh)):
                    resampling = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
                    resized_display_image = background_image.resize((int(vw), int(vh)), resampling)
                    display_image = resized_display_image
                try:
                    background_photo = ImageTk.PhotoImage(display_image, master=sel)
                finally:
                    if resized_display_image is not None:
                        resized_display_image.close()
                sel._capture_background_photo = background_photo
                canvas.create_image(0, 0, image=background_photo, anchor="nw")
                canvas.create_rectangle(
                    0,
                    0,
                    int(vw),
                    int(vh),
                    fill="black",
                    outline="",
                    stipple="gray50",
                )
                background_mode = "frozen_snapshot_before_selector_focus"
            # Подсказка и панель инструментов являются элементами Canvas, а не
            # отдельными окнами. Служебный интерфейс не попадает в итоговый кадр:
            # скриншот строится из background_image и списка аннотаций.
            hint_item = canvas.create_text(
                int(vw / 2),
                24,
                text=hint_text or "Выдели область для записи мышью.  Esc — отмена.",
                fill="white",
                font=("Segoe UI", 13, "bold"),
                anchor="n",
                justify="center",
                tags=("capture_hint",),
            )
            hint_background = None
            hint_bounds = canvas.bbox(hint_item)
            if hint_bounds:
                left, top, right, bottom = hint_bounds
                hint_background = canvas.create_rectangle(
                    left - 12,
                    top - 6,
                    right + 12,
                    bottom + 6,
                    fill="black",
                    outline="",
                    tags=("capture_hint",),
                )
                canvas.tag_lower(hint_background, hint_item)
            saved_settings = (
                self.settings
                if isinstance(getattr(self, "settings", None), dict)
                else {}
            )
            initial_draw_color = normalize_screenshot_annotation_color(
                saved_settings.get("screenshot_draw_color"),
            )
            initial_arrow_color = normalize_screenshot_annotation_color(
                saved_settings.get("screenshot_arrow_color"),
            )
            initial_draw_size = normalize_screenshot_annotation_size(
                saved_settings.get("screenshot_draw_size"),
                "draw",
            )
            initial_arrow_size = normalize_screenshot_annotation_size(
                saved_settings.get("screenshot_arrow_size"),
                "arrow",
            )
            state = new_selector_state(initial_draw_color, initial_arrow_color,
                                       initial_draw_size, initial_arrow_size)
            toolbar_buttons = []
            color_buttons = []
            size_buttons = []
            color_specs = SCREENSHOT_ANNOTATION_COLORS
            panel_x = 8
            panel_y = 64
            panel_width = 0
            panel_height = 42
            color_panel_height = 40
            size_panel_height = 40
            option_panel_gap = 4
            panel_position_source = "near_cursor"
            panel_position_clamped = False

            def annotation_details():
                return region_geometry.annotation_details(state["annotation_records"])

            def update_hint(text):
                canvas.itemconfigure(hint_item, text=text)
                bounds = canvas.bbox(hint_item)
                if hint_background is not None and bounds:
                    left, top, right, bottom = bounds
                    canvas.coords(
                        hint_background,
                        left - 12,
                        top - 6,
                        right + 12,
                        bottom + 6,
                    )

            if annotation_enabled:
                try:
                    pointer_root_x, pointer_root_y = sel.winfo_pointerxy()
                except Exception:
                    pointer_root_x, pointer_root_y = vx + int(vw / 2), vy + int(vh / 2)
                button_specs = (
                    ("move", "✥", 36),
                    ("select", "▣ Область", 82),
                    ("draw", "✎ Рисовать", 92),
                    ("arrow", "➜ Стрелка", 82),
                    ("undo", "↶ Назад", 72),
                    ("clear", "× Очистить", 84),
                )
                panel_width = sum(spec[2] for spec in button_specs) + (len(button_specs) - 1) * 4 + 12
                try:
                    if "screenshot_toolbar_x" not in saved_settings or "screenshot_toolbar_y" not in saved_settings:
                        raise KeyError("saved screenshot toolbar position is incomplete")
                    panel_x = int(saved_settings.get("screenshot_toolbar_x")) - int(vx)
                    panel_y = int(saved_settings.get("screenshot_toolbar_y")) - int(vy)
                    panel_position_source = "settings"
                except (TypeError, ValueError, OverflowError, KeyError):
                    panel_x = int(pointer_root_x - vx + 22)
                    panel_y = int(pointer_root_y - vy + 22)
                    panel_position_source = "near_cursor"
                requested_panel_position = [int(panel_x), int(panel_y)]
                panel_x = max(8, min(max(8, int(vw) - panel_width - 8), panel_x))
                options_height = color_panel_height + option_panel_gap + size_panel_height
                if panel_y + panel_height + options_height + 14 > int(vh):
                    panel_y = int(pointer_root_y - vy - panel_height - options_height - 22)
                panel_y = max(
                    8,
                    min(
                        max(8, int(vh) - panel_height - options_height - 14),
                        panel_y,
                    ),
                )
                panel_position_clamped = requested_panel_position != [int(panel_x), int(panel_y)]
                canvas.create_rectangle(
                    panel_x,
                    panel_y,
                    panel_x + panel_width,
                    panel_y + panel_height,
                    fill="#171717",
                    outline="#555555",
                    width=1,
                    tags=("capture_toolbar",),
                )
                button_x = panel_x + 6
                for action, label, button_width in button_specs:
                    bounds = (
                        button_x,
                        panel_y + 6,
                        button_x + button_width,
                        panel_y + panel_height - 6,
                    )
                    rect_item = canvas.create_rectangle(
                        *bounds,
                        fill="#303030",
                        outline="#555555",
                        width=1,
                        tags=("capture_toolbar", f"capture_tool_{action}"),
                    )
                    text_item = canvas.create_text(
                        int((bounds[0] + bounds[2]) / 2),
                        int((bounds[1] + bounds[3]) / 2),
                        text=label,
                        fill="white",
                        font=("Segoe UI", 9, "bold"),
                        tags=("capture_toolbar", f"capture_tool_{action}"),
                    )
                    toolbar_buttons.append({
                        "action": action,
                        "bounds": bounds,
                        "rect": rect_item,
                        "text": text_item,
                    })
                    button_x += button_width + 4

            def raise_selector_controls():
                if annotation_enabled:
                    canvas.tag_raise("capture_color_palette")
                    canvas.tag_raise("capture_size_palette")
                    canvas.tag_raise("capture_toolbar")
                canvas.tag_raise("capture_hint")

            def refresh_color_palette(hover_color_id=None):
                selected_color = state["tool_colors"].get(state["mode"])
                for color_button in color_buttons:
                    active = color_button["color"] == selected_color
                    hovered = color_button["id"] == hover_color_id
                    outline = "#ffffff" if active else ("#9ec5ff" if hovered else "#6b7280")
                    width = 3 if active else (2 if hovered else 1)
                    canvas.itemconfigure(color_button["swatch"], outline=outline, width=width)
                raise_selector_controls()

            def refresh_size_palette(hover_size=None):
                selected_size = state["tool_sizes"].get(state["mode"])
                for size_button in size_buttons:
                    active = size_button["size"] == selected_size
                    hovered = size_button["size"] == hover_size
                    fill = "#2563eb" if active else ("#454545" if hovered else "#303030")
                    outline = "#9ec5ff" if active else "#666666"
                    canvas.itemconfigure(
                        size_button["button"],
                        fill=fill,
                        outline=outline,
                        width=2 if active else 1,
                    )
                raise_selector_controls()

            def render_tool_option_palettes():
                return capture_palette.render_tool_option_palettes(
                    canvas, state, toolbar_buttons, color_buttons, size_buttons, color_specs,
                    vw, color_panel_height, size_panel_height, option_panel_gap,
                    raise_selector_controls, refresh_color_palette, refresh_size_palette,
                )

            def refresh_toolbar(hover_action=None):
                for button in toolbar_buttons:
                    action = button["action"]
                    active = action == state["mode"]
                    hovered = action == hover_action
                    fill = "#2563eb" if active else ("#454545" if hovered else "#303030")
                    outline = "#78a9ff" if active else "#555555"
                    canvas.itemconfigure(button["rect"], fill=fill, outline=outline)
                raise_selector_controls()

            def set_mode(mode, log_event=True):
                state["mode"] = mode
                state["pressed"] = False
                state["interaction"] = None
                state["active_item"] = None
                state["active_global_points"] = []
                state["active_local_points"] = []
                if mode == "draw":
                    # `cross` штатно поддерживается Tk на Windows. Имена вроде
                    # `pencil` зависят от платформы и могли дать TclError уже
                    # после нажатия кнопки рисования.
                    canvas.configure(cursor="cross")
                    update_hint("Рисуй мышью. Затем нажми «Область» и выдели итоговый снимок.")
                elif mode == "arrow":
                    canvas.configure(cursor="cross")
                    update_hint("Протяни мышью к острию стрелки. Затем нажми «Область».")
                else:
                    canvas.configure(cursor="cross")
                    update_hint("Выдели область или сначала добавь пометки.  Esc — отмена.")
                render_tool_option_palettes()
                refresh_toolbar(state.get("hover_action"))
                if log_event:
                    self.diagnostic_log("screenshot_annotation_tool_selected", {
                        "purpose": purpose,
                        "tool": mode,
                        "selected_color": state["tool_colors"].get(mode),
                        "selected_size": state["tool_sizes"].get(mode),
                        "color_palette_visible": mode in {"draw", "arrow"},
                        "size_palette_visible": mode in {"draw", "arrow"},
                        "annotation_count": len(state["annotation_records"]),
                    })

            def hit_toolbar(x, y):
                if not annotation_enabled:
                    return None
                button = region_geometry.hit_bounds(toolbar_buttons, x, y)
                if button is not None:
                    return button["action"]
                if panel_x <= x <= panel_x + panel_width and panel_y <= y <= panel_y + panel_height:
                    return "move"
                return None

            def hit_color_palette(x, y):
                if state["mode"] not in {"draw", "arrow"}:
                    return None
                return region_geometry.hit_bounds(color_buttons, x, y)

            def hit_size_palette(x, y):
                if state["mode"] not in {"draw", "arrow"}:
                    return None
                return region_geometry.hit_bounds(size_buttons, x, y)

            def persist_screenshot_tool_setting(key, value):
                if not isinstance(getattr(self, "settings", None), dict):
                    self.settings = {}
                self.settings[str(key)] = value
                schedule_save = getattr(self, "schedule_save_settings", None)
                if callable(schedule_save):
                    try:
                        schedule_save()
                    except Exception as exc:
                        self.diagnostic_log(
                            "screenshot_tool_setting_save_schedule_failed",
                            {"key": str(key), "error": repr(exc)},
                            level="WARN",
                        )

            def select_annotation_color(color_button):
                tool = state["mode"]
                if tool not in {"draw", "arrow"}:
                    return
                color_value = color_button["color"]
                state["tool_colors"][tool] = color_value
                persist_screenshot_tool_setting(f"screenshot_{tool}_color", color_value)
                refresh_color_palette(state.get("hover_color_id"))
                self.diagnostic_log("screenshot_annotation_color_selected", {
                    "purpose": purpose,
                    "tool": tool,
                    "color_id": color_button["id"],
                    "color": color_value,
                    "annotation_count": len(state["annotation_records"]),
                })

            def select_annotation_size(size_button):
                tool = state["mode"]
                if tool not in {"draw", "arrow"}:
                    return
                size_value = normalize_screenshot_annotation_size(size_button["size"], tool)
                state["tool_sizes"][tool] = size_value
                persist_screenshot_tool_setting(f"screenshot_{tool}_size", size_value)
                refresh_size_palette(state.get("hover_size"))
                self.diagnostic_log("screenshot_annotation_size_selected", {
                    "purpose": purpose,
                    "tool": tool,
                    "size": size_value,
                    "annotation_count": len(state["annotation_records"]),
                })

            def remove_annotation_record(record):
                for item in record.get("items", []):
                    try:
                        canvas.delete(item)
                    except Exception:
                        pass

            def clamp_toolbar_position(x, y):
                options_height = color_panel_height + option_panel_gap + size_panel_height
                return region_geometry.clamp_toolbar_position(x, y, vw, vh, panel_width, panel_height, options_height)

            def move_toolbar_to(x, y):
                nonlocal panel_x, panel_y
                new_x, new_y = clamp_toolbar_position(x, y)
                dx = new_x - panel_x
                dy = new_y - panel_y
                if not dx and not dy:
                    return False
                canvas.move("capture_toolbar", dx, dy)
                for button in toolbar_buttons:
                    left, top, right, bottom = button["bounds"]
                    button["bounds"] = (
                        left + dx,
                        top + dy,
                        right + dx,
                        bottom + dy,
                    )
                panel_x = new_x
                panel_y = new_y
                render_tool_option_palettes()
                refresh_toolbar(state.get("hover_action"))
                return True

            def persist_toolbar_position():
                global_x = int(vx) + int(panel_x)
                global_y = int(vy) + int(panel_y)
                persist_screenshot_tool_setting("screenshot_toolbar_x", global_x)
                persist_screenshot_tool_setting("screenshot_toolbar_y", global_y)
                self.diagnostic_log("screenshot_annotation_toolbar_moved", {
                    "purpose": purpose,
                    "global_position": [global_x, global_y],
                    "local_position": [int(panel_x), int(panel_y)],
                    "virtual_screen": [int(vx), int(vy), int(vw), int(vh)],
                    "visible_screen_clamp_enforced": True,
                })

            def handle_toolbar_action(action):
                if action in {"select", "draw", "arrow"}:
                    set_mode(action)
                    return
                if action == "undo":
                    if state["annotation_records"]:
                        record = state["annotation_records"].pop()
                        remove_annotation_record(record)
                        self.diagnostic_log("screenshot_annotation_undone", {
                            "purpose": purpose,
                            "tool": record["command"].get("tool"),
                            "annotation_count": len(state["annotation_records"]),
                        })
                    refresh_toolbar(state.get("hover_action"))
                    return
                if action == "clear":
                    removed = len(state["annotation_records"])
                    for record in state["annotation_records"]:
                        remove_annotation_record(record)
                    state["annotation_records"].clear()
                    self.diagnostic_log("screenshot_annotations_cleared", {
                        "purpose": purpose,
                        "removed": removed,
                    })
                    refresh_toolbar(state.get("hover_action"))

            def close(status="escape"):
                try:
                    sel.destroy()
                except Exception:
                    pass
                finish(status=status, details=annotation_details())

            def on_press(event):
                return selector_events.on_press(self, event, state, canvas, purpose, panel_x, panel_y, hit_color_palette, hit_size_palette, hit_toolbar, select_annotation_color, select_annotation_size, update_hint, handle_toolbar_action, raise_selector_controls)

            def on_drag(event):
                return selector_events.on_drag(event, state, canvas, panel_x, panel_y, move_toolbar_to, raise_selector_controls)

            def on_release(event):
                return selector_events.on_release(self, event, state, canvas, sel, annotation_enabled, purpose, persist_toolbar_position, set_mode, close, refresh_toolbar, annotation_details, finish)

            def on_motion(event):
                return selector_events.on_motion(event, state, annotation_enabled, hit_toolbar, refresh_toolbar, hit_color_palette, refresh_color_palette, hit_size_palette, refresh_size_palette)

            canvas.bind("<ButtonPress-1>", on_press)
            canvas.bind("<B1-Motion>", on_drag)
            canvas.bind("<ButtonRelease-1>", on_release)
            canvas.bind("<Motion>", on_motion)
            if annotation_enabled:
                set_mode("select", log_event=False)
            else:
                raise_selector_controls()
            sel.bind("<Escape>", lambda _event: close(status="escape"))
            sel.update_idletasks()
            self.diagnostic_log("capture_region_selector_opened", {
                "purpose": purpose,
                "virtual_screen": [int(vx), int(vy), int(vw), int(vh)],
                "minimum_size": 16,
                "hint_widget": "canvas_item",
                "mouse_event_surface": "fullscreen_canvas",
                "annotation_tools_enabled": annotation_enabled,
                "annotation_backend": "screenshot_canvas_v3" if annotation_enabled else None,
                "initial_tool": "select" if annotation_enabled else None,
                "available_annotation_tools": (
                    ["select", "draw", "arrow", "undo", "clear"]
                    if annotation_enabled else []
                ),
                "available_annotation_colors": (
                    [color_value for _color_id, color_value in color_specs]
                    if annotation_enabled else []
                ),
                "available_annotation_sizes": {
                    "draw": list(SCREENSHOT_DRAW_SIZES),
                    "arrow": list(SCREENSHOT_ARROW_SIZES),
                } if annotation_enabled else {},
                "initial_annotation_settings": {
                    "draw": {
                        "color": initial_draw_color,
                        "size": initial_draw_size,
                    },
                    "arrow": {
                        "color": initial_arrow_color,
                        "size": initial_arrow_size,
                    },
                } if annotation_enabled else {},
                "color_palette_behavior": (
                    "persistent_below_active_draw_or_arrow_tool"
                    if annotation_enabled else None
                ),
                "size_palette_behavior": (
                    "persistent_below_color_palette"
                    if annotation_enabled else None
                ),
                "toolbar_position": (
                    [int(vx) + int(panel_x), int(vy) + int(panel_y)]
                    if annotation_enabled else None
                ),
                "toolbar_position_source": panel_position_source if annotation_enabled else None,
                "toolbar_position_clamped": panel_position_clamped if annotation_enabled else False,
                "toolbar_drag_surface": "handle_and_panel_background" if annotation_enabled else None,
                "background_mode": background_mode,
                "background_image_size": (
                    [int(background_image.size[0]), int(background_image.size[1])]
                    if background_image is not None else None
                ),
                "focus_effect": (
                    "transient_panels_preserved_in_frozen_snapshot"
                    if background_image is not None else "live_desktop_may_change_on_focus"
                ),
            })
            try:
                overlay = getattr(self, "annotation_overlay", None)
                if overlay is not None:
                    overlay.make_window_not_recorded(sel)
            except Exception:
                pass
            try:
                sel.grab_set()
                sel.focus_force()
            except Exception:
                pass
        except Exception as exc:
            if sel is not None:
                try:
                    sel.destroy()
                except Exception:
                    pass
            gui_dispatch.report_error(self, "select_capture_region", exc)
            finish(status="selector_error", details={"error": repr(exc)})

