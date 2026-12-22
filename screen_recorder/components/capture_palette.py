"""Tk-only selector palette presentation. Explicit inputs and GUI callbacks."""
from ..shared import SCREENSHOT_ARROW_SIZES, SCREENSHOT_DRAW_SIZES


def render_tool_option_palettes(canvas, state, toolbar_buttons, color_buttons, size_buttons, color_specs,
                                vw, color_panel_height, size_panel_height, option_panel_gap,
                                raise_selector_controls, refresh_color_palette, refresh_size_palette):
    canvas.delete("capture_color_palette")
    canvas.delete("capture_size_palette")
    color_buttons.clear()
    size_buttons.clear()
    if state["mode"] not in {"draw", "arrow"}:
        state["hover_color_id"] = None
        state["hover_size"] = None
        raise_selector_controls()
        return
    active_button = next(
        (button for button in toolbar_buttons if button["action"] == state["mode"]),
        None,
    )
    if active_button is None:
        return
    swatch_size = 22
    swatch_gap = 4
    palette_width = 12 + len(color_specs) * swatch_size + (len(color_specs) - 1) * swatch_gap
    button_left, _button_top, button_right, button_bottom = active_button["bounds"]
    palette_x = int((button_left + button_right - palette_width) / 2)
    palette_x = max(8, min(max(8, int(vw) - palette_width - 8), palette_x))
    palette_y = int(button_bottom + 12)
    canvas.create_rectangle(
        palette_x,
        palette_y,
        palette_x + palette_width,
        palette_y + color_panel_height,
        fill="#171717",
        outline="#555555",
        width=1,
        tags=("capture_color_palette",),
    )
    swatch_x = palette_x + 6
    swatch_y = palette_y + int((color_panel_height - swatch_size) / 2)
    for color_id, color_value in color_specs:
        bounds = (
            swatch_x,
            swatch_y,
            swatch_x + swatch_size,
            swatch_y + swatch_size,
        )
        swatch = canvas.create_oval(
            *bounds,
            fill=color_value,
            outline="#6b7280",
            width=1,
            tags=("capture_color_palette", f"capture_color_{color_id}"),
        )
        color_buttons.append({
            "id": color_id,
            "color": color_value,
            "bounds": bounds,
            "swatch": swatch,
        })
        swatch_x += swatch_size + swatch_gap
    size_choices = (
        SCREENSHOT_ARROW_SIZES
        if state["mode"] == "arrow"
        else SCREENSHOT_DRAW_SIZES
    )
    size_panel_y = palette_y + color_panel_height + option_panel_gap
    canvas.create_rectangle(
        palette_x,
        size_panel_y,
        palette_x + palette_width,
        size_panel_y + size_panel_height,
        fill="#171717",
        outline="#555555",
        width=1,
        tags=("capture_size_palette",),
    )
    canvas.create_text(
        palette_x + 8,
        size_panel_y + int(size_panel_height / 2),
        text="Размер:",
        fill="white",
        font=("Segoe UI", 9, "bold"),
        anchor="w",
        tags=("capture_size_palette",),
    )
    size_button_width = 30
    size_button_gap = 4
    size_button_x = palette_x + 64
    size_button_y = size_panel_y + 6
    for size_value in size_choices:
        bounds = (
            size_button_x,
            size_button_y,
            size_button_x + size_button_width,
            size_button_y + size_panel_height - 12,
        )
        size_button = canvas.create_rectangle(
            *bounds,
            fill="#303030",
            outline="#666666",
            width=1,
            tags=("capture_size_palette", f"capture_size_{size_value}"),
        )
        canvas.create_text(
            int((bounds[0] + bounds[2]) / 2),
            int((bounds[1] + bounds[3]) / 2),
            text=str(size_value),
            fill="white",
            font=("Segoe UI", 9, "bold"),
            tags=("capture_size_palette", f"capture_size_{size_value}"),
        )
        size_buttons.append({
            "size": int(size_value),
            "bounds": bounds,
            "button": size_button,
        })
        size_button_x += size_button_width + size_button_gap
    refresh_color_palette(state.get("hover_color_id"))
    refresh_size_palette(state.get("hover_size"))

