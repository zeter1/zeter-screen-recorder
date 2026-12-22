"""Tk owner-thread selector event handlers; adapters provide current state and callbacks."""
import tkinter as tk
from .selector_state import SelectorState

def on_press(self, event, state: SelectorState, canvas, purpose, panel_x, panel_y, hit_color_palette, hit_size_palette, hit_toolbar, select_annotation_color, select_annotation_size, update_hint, handle_toolbar_action, raise_selector_controls):
    color_button = hit_color_palette(event.x, event.y)
    if color_button:
        state["toolbar_press"] = True
        state["pressed"] = False
        select_annotation_color(color_button)
        return "break"
    size_button = hit_size_palette(event.x, event.y)
    if size_button:
        state["toolbar_press"] = True
        state["pressed"] = False
        select_annotation_size(size_button)
        return "break"
    toolbar_action = hit_toolbar(event.x, event.y)
    if toolbar_action:
        if toolbar_action == "move":
            state["toolbar_press"] = False
            state["pressed"] = False
            state["panel_dragging"] = True
            state["panel_drag_start"] = [int(event.x), int(event.y)]
            state["panel_drag_origin"] = [int(panel_x), int(panel_y)]
            state["panel_drag_moved"] = False
            update_hint("Перемести панель и отпусти мышь — позиция сохранится.")
            return "break"
        state["toolbar_press"] = True
        state["pressed"] = False
        handle_toolbar_action(toolbar_action)
        return "break"
    state["toolbar_press"] = False
    state["sx"], state["sy"] = event.x_root, event.y_root
    state["cx"], state["cy"] = event.x, event.y
    state["pressed"] = True
    state["interaction"] = state["mode"]
    if state["mode"] == "select":
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(
            event.x,
            event.y,
            event.x,
            event.y,
            outline="#ff3b3b",
            width=2,
            tags=("capture_selection_rect",),
        )
        self.diagnostic_log("capture_region_selection_started", {
            "purpose": purpose,
            "start": [int(event.x_root), int(event.y_root)],
            "minimum_size": 16,
            "annotation_count": len(state["annotation_records"]),
        })
    elif state["mode"] == "draw":
        state["active_color"] = state["tool_colors"]["draw"]
        state["active_size"] = state["tool_sizes"]["draw"]
        state["active_global_points"] = [[int(event.x_root), int(event.y_root)]]
        state["active_local_points"] = [[int(event.x), int(event.y)]]
        state["active_item"] = canvas.create_line(
            event.x,
            event.y,
            event.x + 1,
            event.y + 1,
            fill=state["active_color"],
            width=state["active_size"],
            capstyle=tk.ROUND,
            joinstyle=tk.ROUND,
            tags=("capture_annotation",),
        )
    elif state["mode"] == "arrow":
        state["active_color"] = state["tool_colors"]["arrow"]
        state["active_size"] = state["tool_sizes"]["arrow"]
        arrow_size = int(state["active_size"])
        state["active_item"] = canvas.create_line(
            event.x,
            event.y,
            event.x,
            event.y,
            fill=state["active_color"],
            width=arrow_size,
            arrow=tk.LAST,
            arrowshape=(
                max(12, arrow_size * 4),
                max(16, arrow_size * 5),
                max(6, arrow_size * 2),
            ),
            tags=("capture_annotation",),
        )
    raise_selector_controls()
    return "break"


def on_drag(event, state: SelectorState, canvas, panel_x, panel_y, move_toolbar_to, raise_selector_controls):
    if state["panel_dragging"]:
        drag_start = state["panel_drag_start"] or [int(event.x), int(event.y)]
        drag_origin = state["panel_drag_origin"] or [int(panel_x), int(panel_y)]
        moved = move_toolbar_to(
            drag_origin[0] + int(event.x) - drag_start[0],
            drag_origin[1] + int(event.y) - drag_start[1],
        )
        state["panel_drag_moved"] = bool(state["panel_drag_moved"] or moved)
        return "break"
    if not state["pressed"]:
        return "break"
    if state["interaction"] == "select" and state["rect"]:
        canvas.coords(state["rect"], state["cx"], state["cy"], event.x, event.y)
    elif state["interaction"] == "draw" and state["active_item"]:
        points = state["active_local_points"]
        if points and abs(event.x - points[-1][0]) + abs(event.y - points[-1][1]) < 2:
            return "break"
        points.append([int(event.x), int(event.y)])
        state["active_global_points"].append([int(event.x_root), int(event.y_root)])
        canvas.coords(state["active_item"], *[value for point in points for value in point])
    elif state["interaction"] == "arrow" and state["active_item"]:
        canvas.coords(state["active_item"], state["cx"], state["cy"], event.x, event.y)
    raise_selector_controls()
    return "break"


def on_release(self, event, state: SelectorState, canvas, sel, annotation_enabled, purpose, persist_toolbar_position, set_mode, close, refresh_toolbar, annotation_details, finish):
    if state["panel_dragging"]:
        state["panel_dragging"] = False
        state["panel_drag_start"] = None
        state["panel_drag_origin"] = None
        persist_toolbar_position()
        set_mode(state["mode"], log_event=False)
        return "break"
    if state["toolbar_press"]:
        state["toolbar_press"] = False
        return "break"
    if not state["pressed"]:
        if annotation_enabled:
            self.diagnostic_log("capture_region_release_ignored", {
                "purpose": purpose,
                "reason": "release_without_canvas_press",
            })
            return "break"
        close(status="release_without_press")
        return "break"
    state["pressed"] = False
    interaction = state["interaction"]
    state["interaction"] = None
    if interaction == "draw":
        points = state["active_global_points"]
        item = state["active_item"]
        if points:
            command = {
                "tool": "draw",
                "points": [list(point) for point in points],
                "color": state["active_color"],
                "width": state["active_size"],
            }
            state["annotation_records"].append({"command": command, "items": [item]})
            self.diagnostic_log("screenshot_annotation_added", {
                "purpose": purpose,
                "tool": "draw",
                "color": state["active_color"],
                "size": state["active_size"],
                "point_count": len(points),
                "annotation_count": len(state["annotation_records"]),
            })
        state["active_item"] = None
        state["active_global_points"] = []
        state["active_local_points"] = []
        refresh_toolbar(state.get("hover_action"))
        return "break"
    if interaction == "arrow":
        start = [int(state["sx"]), int(state["sy"])]
        end = [int(event.x_root), int(event.y_root)]
        item = state["active_item"]
        if abs(end[0] - start[0]) + abs(end[1] - start[1]) >= 8:
            command = {
                "tool": "arrow",
                "start": start,
                "end": end,
                "color": state["active_color"],
                "width": state["active_size"],
            }
            state["annotation_records"].append({"command": command, "items": [item]})
            self.diagnostic_log("screenshot_annotation_added", {
                "purpose": purpose,
                "tool": "arrow",
                "color": state["active_color"],
                "size": state["active_size"],
                "start": start,
                "end": end,
                "annotation_count": len(state["annotation_records"]),
            })
        elif item:
            canvas.delete(item)
        state["active_item"] = None
        refresh_toolbar(state.get("hover_action"))
        return "break"
    region, details = self.normalize_capture_region_drag(
        state["sx"],
        state["sy"],
        event.x_root,
        event.y_root,
        minimum_size=16,
    )
    details.update(annotation_details())
    try:
        sel.destroy()
    except Exception:
        pass
    finish(region, status=details["status"], details=details)
    return "break"


def on_motion(event, state: SelectorState, annotation_enabled, hit_toolbar, refresh_toolbar, hit_color_palette, refresh_color_palette, hit_size_palette, refresh_size_palette):
    if not annotation_enabled or state["pressed"] or state["panel_dragging"]:
        return
    hover_action = hit_toolbar(event.x, event.y)
    if hover_action != state["hover_action"]:
        state["hover_action"] = hover_action
        refresh_toolbar(hover_action)
    color_button = hit_color_palette(event.x, event.y)
    hover_color_id = color_button["id"] if color_button else None
    if hover_color_id != state["hover_color_id"]:
        state["hover_color_id"] = hover_color_id
        refresh_color_palette(hover_color_id)
    size_button = hit_size_palette(event.x, event.y)
    hover_size = size_button["size"] if size_button else None
    if hover_size != state["hover_size"]:
        state["hover_size"] = hover_size
        refresh_size_palette(hover_size)


