"""Two cached ttk themes within one Tk interpreter. No theme polling during capture."""
import os
import tkinter as tk
from tkinter import ttk

from . import recorder_theme as ui

THEMES = ("Системная", "Светлая", "Тёмная")
DARK = {
    ui.WINDOW: "#10192a", ui.PAPER: "#1a273c", ui.BORDER: "#354865", ui.TEXT: "#eff4ff",
    ui.MUTED: "#b1c2dc", ui.BLUE: "#91b8ff", ui.BLUE_SOFT: "#283f65", ui.GREEN: "#74dbad",
    ui.RED: "#c22c45", ui.SETTINGS_RULE: "#32425b",
    "#e8ebf3": "#263751", "#dde3f3": "#314a70", "#dfe5f0": "#486184",
    "#edeff4": "#233147", "#f1f4ff": "#293e5d", "#dce5ff": "#345381",
    "#f8fafd": "#152237", "#ebf0fc": "#253e64", "#fff3f4": "#462c38",
    "#fdf1f2": "#442737", "#8b2833": "#ffacb7", "#fbe8e9": "#522939",
    "#ffead2": "#4b3825", "#784819": "#ffd396", "#e4f0e7": "#1c423e",
}
LIGHT = {value: key for key, value in DARK.items()}


def windows_dark():
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except OSError:
            return False
    return False


def color(root, value):
    return DARK.get(value, value) if getattr(root, "dark_ui", False) else value


def paint_native(widget, dark, icons=None):
    """Update explicit Tk colours only inside application UI, never the drawing surface."""
    table = DARK if dark else LIGHT
    if isinstance(widget, (tk.Frame, tk.Label, tk.Canvas, tk.Listbox, tk.Toplevel, tk.Menu, ttk.Label)):
        options = {}
        for field in ("background", "foreground", "selectbackground", "selectforeground", "highlightbackground"):
            if field in widget.keys():
                value = str(widget.cget(field))
                if value in table:
                    options[field] = table[value]
        if options:
            widget.configure(**options)
    if icons and isinstance(widget, (ttk.Button, ttk.Label, tk.Label)):
        old = widget.cget("image")
        name = str(old[0]) if isinstance(old, tuple) and old else str(old)
        if name in icons:
            widget.configure(image=icons[name])
    if isinstance(widget, tk.Canvas) and hasattr(widget, "rebuild") and widget.winfo_ismapped():
        widget.rebuild()
    for child in widget.winfo_children():
        paint_native(child, dark, icons)


def activate(app):
    root = app.root
    requested = app.appearance_var.get()
    dark = windows_dark() if requested == THEMES[0] else requested == THEMES[2]
    if getattr(root, "dark_ui", None) == dark:
        return
    root.dark_ui = dark
    name = "zeter-night" if dark else "zeter-day"
    style = ttk.Style(root)
    if not hasattr(root, "theme_assets"):
        root.theme_assets = {}
    old = dict(getattr(root, "recorder_icons", {}))
    old["search"] = getattr(root, "settings_search_icon", None)
    if name not in root.theme_assets:
        style.theme_create(name, parent="clam")
        style.theme_use(name)
        app.setup_styles()
        root.theme_assets[name] = (root.recorder_style_images, root.recorder_icons,
                                   root.settings_summary_icons, root.settings_search_icon)
    else:
        style.theme_use(name)
        (root.recorder_style_images, root.recorder_icons,
         root.settings_summary_icons, root.settings_search_icon) = root.theme_assets[name]
    root.configure(background=color(root, ui.WINDOW))
    for prop, ink in (("background", ui.PAPER), ("foreground", ui.TEXT),
                      ("selectBackground", ui.BLUE_SOFT), ("selectForeground", ui.BLUE)):
        root.option_add("*TCombobox*Listbox." + prop, color(root, ink))
    if not hasattr(app, "body"):
        return
    replacements = {}
    for key, icon in {**root.recorder_icons, "search": root.settings_search_icon}.items():
        if old.get(key) and icon:
            source = old[key]
            replacements[str(source[0] if isinstance(source, tuple) else source)] = icon
    paint_native(app.body, dark, replacements)
    panel = getattr(app, "annotation_overlay", None)
    for window in (getattr(panel, "toolbar", None), getattr(panel, "bubble", None)):
        if window is not None and window.winfo_exists():
            paint_native(window, dark, replacements)
    app.recent_recordings.tag_configure("missing", foreground=color(root, ui.MUTED))
    app.source_diagram.redraw()
    app.update_navigation()

