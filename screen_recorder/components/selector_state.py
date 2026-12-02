"""Single Tk-thread owner of mutable selector state; no widget references."""
from typing import TypedDict, Literal

ToolMode = Literal["select", "draw", "arrow"]
Point = list[int]


class AnnotationCommand(TypedDict, total=False):
    tool: str
    points: list[Point]
    start: Point
    end: Point
    color: str
    width: int


class AnnotationRecord(TypedDict):
    command: AnnotationCommand
    items: list[int | None]


class SelectorState(TypedDict):
    sx: int
    sy: int
    cx: int
    cy: int
    rect: int | None
    pressed: bool
    interaction: ToolMode | None
    mode: ToolMode
    toolbar_press: bool
    active_item: int | None
    active_global_points: list[Point]
    active_local_points: list[Point]
    active_color: str
    active_size: int
    annotation_records: list[AnnotationRecord]
    hover_action: str | None
    hover_color_id: str | None
    hover_size: int | None
    panel_dragging: bool
    panel_drag_start: Point | None
    panel_drag_origin: Point | None
    panel_drag_moved: bool
    tool_colors: dict[str, str]
    tool_sizes: dict[str, int]


def new_selector_state(initial_draw_color: str, initial_arrow_color: str,
                       initial_draw_size: int, initial_arrow_size: int) -> SelectorState:
    return {
        "sx": 0,
        "sy": 0,
        "cx": 0,
        "cy": 0,
        "rect": None,
        "pressed": False,
        "interaction": None,
        "mode": "select",
        "toolbar_press": False,
        "active_item": None,
        "active_global_points": [],
        "active_local_points": [],
        "active_color": initial_draw_color,
        "active_size": initial_draw_size,
        "annotation_records": [],
        "hover_action": None,
        "hover_color_id": None,
        "hover_size": None,
        "panel_dragging": False,
        "panel_drag_start": None,
        "panel_drag_origin": None,
        "panel_drag_moved": False,
        "tool_colors": {
            "draw": initial_draw_color,
            "arrow": initial_arrow_color,
        },
        "tool_sizes": {
            "draw": initial_draw_size,
            "arrow": initial_arrow_size,
        },
    }
