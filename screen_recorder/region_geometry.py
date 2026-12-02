"""Extracted implementation; public mixin facade keeps the existing signature."""


def normalize_capture_region_drag(start_x, start_y, end_x, end_y, minimum_size=16):
    """Нормализует выделение в координатах виртуального рабочего стола."""
    start_x = int(start_x)
    start_y = int(start_y)
    end_x = int(end_x)
    end_y = int(end_y)
    minimum_size = max(1, int(minimum_size))
    x = min(start_x, end_x)
    y = min(start_y, end_y)
    width = abs(end_x - start_x)
    height = abs(end_y - start_y)
    selected = width >= minimum_size and height >= minimum_size
    details = {
        "status": "selected" if selected else "too_small",
        "start": [start_x, start_y],
        "end": [end_x, end_y],
        "width": width,
        "height": height,
        "minimum_size": minimum_size,
    }
    region = [x, y, width, height] if selected else None
    return region, details


def hit_bounds(buttons, x, y):
    """First matching control; inclusive boundaries match the selector."""
    for button in buttons:
        left, top, right, bottom = button["bounds"]
        if left <= x <= right and top <= y <= bottom:
            return button
    return None


def clamp_toolbar_position(x, y, vw, vh, panel_width, panel_height, options_height):
    max_x = max(8, int(vw) - panel_width - 8)
    max_y = max(8, int(vh) - panel_height - options_height - 14)
    return (max(8, min(max_x, int(round(x)))), max(8, min(max_y, int(round(y)))))


def annotation_details(records):
    commands = [dict(record["command"]) for record in records]
    return {
        "annotations": commands,
        "annotation_count": len(commands),
        "annotation_tools": sorted({str(command.get("tool")) for command in commands if command.get("tool")}),
        "annotation_colors": sorted({str(command.get("color")) for command in commands if command.get("color")}),
        "annotation_sizes": sorted({int(command.get("width")) for command in commands if command.get("width")}),
    }
