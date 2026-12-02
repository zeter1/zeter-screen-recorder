import ctypes
from ctypes import wintypes
import os

from ..shared import Image, ImageDraw, ImageTk, ttk


WINDOW = "#f2f4f8"
PAPER = "#ffffff"
BORDER = "#d4dbea"
TEXT = "#192336"
MUTED = "#47566f"
BLUE = "#294a93"
BLUE_SOFT = "#e8edff"
RED = "#a53641"
GREEN = "#315d42"
SETTINGS_NAVY = "#1b2c49"
SETTINGS_NAVY_TILE = "#263b60"
SETTINGS_NAVY_RULE = "#3a4e70"
SETTINGS_NAVY_MUTED = "#c2d1ec"
SETTINGS_RULE = "#e4e9f2"

# Размер исходной плитки для рамок ttk. ttk берёт размер картинки как
# естественный размер элемента, поэтому высота плитки кнопок и меток остаётся
# 22 px — иначе кнопки и строки вырастают. Ширина 64 px размер не увеличивает
# (кнопки и так шире), но сильно ускоряет заливку: Tk заполняет середину
# виджета копированием центральной части плитки, и при центре 2 px первый показ
# окна занимал секунды. У карточек размер задают контент и сетка, а не картинка,
# поэтому там берётся плитка 64x64 с центром 44 px. Внешний вид не меняется.
THEME_TILE_WIDTH = 64
THEME_TILE_HEIGHT = 22
THEME_CARD_TILE = 64
THEME_TILE_MAX_BORDER = 10


def round_floating_window(window, width, height, radius):
    if os.name != "nt" or width < 2 or height < 2:
        return
    hwnd = int(window.wm_frame(), 0)
    create_region = ctypes.windll.gdi32.CreateRoundRectRgn
    create_region.argtypes = (ctypes.c_int,) * 6
    create_region.restype = wintypes.HANDLE
    set_region = ctypes.windll.user32.SetWindowRgn
    set_region.argtypes = (wintypes.HWND, wintypes.HANDLE, wintypes.BOOL)
    set_region.restype = ctypes.c_int
    region = create_region(0, 0, width + 1, height + 1, 2 * radius, 2 * radius)
    if region and not set_region(hwnd, region, True):
        delete = ctypes.windll.gdi32.DeleteObject
        delete.argtypes = (wintypes.HANDLE,)
        delete(region)


def configure_recorder_styles(root):
    style = ttk.Style(root)
    style.configure("Screen.TFrame", background=WINDOW)
    style.configure("ScreenWhite.TFrame", background=PAPER)
    style.configure("ScreenModes.TFrame", background="#e8ebf3")
    style.configure("ScreenCard.TFrame", background=PAPER)
    style.configure("Screen.TLabel", background=WINDOW, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("ScreenMuted.TLabel", background=WINDOW, foreground=MUTED, font=("Segoe UI", 9))
    style.configure("ScreenTitle.TLabel", background=WINDOW, foreground=TEXT, font=("Segoe UI", 19, "bold"))
    style.configure("ScreenWhite.TLabel", background=PAPER, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("ScreenHeading.TLabel", background=PAPER, foreground=TEXT, font=("Segoe UI", 10, "bold"))
    style.configure("ScreenDetail.TLabel", background=PAPER, foreground=MUTED, font=("Segoe UI", 9))
    style.configure("ScreenGood.TLabel", background="#e4f0e7", foreground=GREEN, padding=(8, 5))
    style.configure("ScreenBusy.TLabel", background=BLUE_SOFT, foreground=BLUE, padding=(8, 5))
    style.configure("ScreenWarn.TLabel", background="#ffead2", foreground="#784819", padding=(8, 5))
    style.configure("ScreenError.TLabel", background="#fbe8e9", foreground="#8b2833", padding=(8, 5))
    style.configure("ScreenMenu.TMenubutton", background=PAPER, foreground=TEXT, bordercolor=BORDER, padding=(9, 5))
    style.map("ScreenMenu.TMenubutton", background=[("active", BLUE_SOFT)])
    style.configure("Screen.TCombobox", fieldbackground=PAPER, foreground=TEXT, bordercolor=BORDER, arrowcolor=MUTED, padding=(6, 3))
    style.map("Screen.TCombobox", fieldbackground=[("readonly", PAPER), ("disabled", WINDOW)],
              foreground=[("disabled", MUTED), ("readonly", TEXT)])
    style.configure("Screen.Horizontal.TProgressbar", troughcolor="#e8ebf3", background="#4a8a66",
                    bordercolor="#e8ebf3", lightcolor="#4a8a66", darkcolor="#4a8a66", thickness=6)
    # Список готовых записей на вкладке «Последние записи».
    style.configure("Recent.Treeview", background=PAPER, fieldbackground=PAPER, foreground=TEXT,
                    bordercolor=BORDER, rowheight=22, font=("Segoe UI", 9))
    style.configure("Recent.Treeview.Heading", background=WINDOW, foreground=MUTED,
                    font=("Segoe UI", 9, "bold"), relief="flat", padding=(6, 4))
    style.map("Recent.Treeview", background=[("selected", BLUE_SOFT)],
              foreground=[("selected", TEXT)])
    style.map("Recent.Treeview.Heading", background=[("active", "#e8ebf3")])

    images = []
    def tile(fill, edge, outside, radius=7, width=None, height=None):
        width = THEME_TILE_WIDTH if width is None else width
        height = THEME_TILE_HEIGHT if height is None else height
        scale = 3
        image = Image.new("RGB", (width * scale, height * scale), outside)
        ImageDraw.Draw(image).rounded_rectangle(
            (0, 0, width * scale - 1, height * scale - 1), radius=radius * scale,
            fill=fill, outline=edge, width=scale,
        )
        photo = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS), master=root)
        images.append(photo)
        return photo

    can_use_images = Image is not None and ImageDraw is not None and ImageTk is not None
    if can_use_images:
        # Ползунки: крупный «хват», который видно и легко схватить мышью.
        # Стандартный clam-slider слишком тонкий — попасть в него было трудно.
        def scale_slider_image(enabled=True):
            scale = 3
            width, height = 18, 24
            image = Image.new("RGB", (width * scale, height * scale), WINDOW)
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle(
                (scale // 2, scale // 2, width * scale - scale // 2 - 1, height * scale - scale // 2 - 1),
                radius=5 * scale, fill=PAPER, outline=BLUE if enabled else BORDER, width=scale,
            )
            for offset in (-3, 0, 3):
                x = width * scale // 2 + offset * scale
                draw.line(
                    (x, 6 * scale, x, 18 * scale),
                    fill=BLUE if enabled else MUTED,
                    width=scale,
                )
            photo = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS), master=root)
            images.append(photo)
            return photo

        style.element_create(
            "Screen.Scale.slider", "image", scale_slider_image(True),
            ("disabled", scale_slider_image(False)), border=(3, 0, 3, 0), sticky="",
        )
        style.layout("Screen.Horizontal.TScale", [
            ("Horizontal.Scale.trough", {"sticky": "nswe", "children": [
                ("Screen.Scale.slider", {"side": "left", "sticky": ""})
            ]})
        ])

        card = tile(PAPER, BORDER, WINDOW, radius=9, width=THEME_CARD_TILE, height=THEME_CARD_TILE)
        style.element_create("Screen.card", "image", card, border=10, padding=0, sticky="nsew")
        style.layout("ScreenCard.TFrame", [("Screen.card", {"sticky": "nsew"})])
        modes = tile("#e8ebf3", "#e8ebf3", PAPER, radius=8)
        style.element_create("Screen.modes", "image", modes, border=9, padding=0, sticky="nsew")
        style.layout("ScreenModes.TFrame", [("Screen.modes", {"sticky": "nsew"})])
        for state, fill in (("Good", "#e4f0e7"), ("Busy", BLUE_SOFT), ("Warn", "#ffead2"), ("Error", "#fbe8e9")):
            for surface, outside in (("", PAPER), ("Canvas", WINDOW)):
                label_style = f"Screen{state}{surface}.TLabel"
                if surface:
                    style.configure(label_style, padding=(8, 5), background=fill,
                                    foreground=style.lookup(f"Screen{state}.TLabel", "foreground"))
                element = f"Screen{state}{surface}.badge"
                badge = tile(fill, fill, outside, radius=6)
                style.element_create(element, "image", badge, border=8, padding=0, sticky="nsew")
                style.layout(label_style, [(element, {"sticky": "nsew", "children": [
                    ("Label.padding", {"sticky": "nsew", "children": [("Label.label", {"sticky": "nsew"})]})
                ]})])

    for name, fill, hover, ink, edge, outer in (
        ("ScreenButton", PAPER, "#f1f4ff", TEXT, BORDER, PAPER),
        ("ScreenCanvasButton", PAPER, "#f1f4ff", TEXT, BORDER, WINDOW),
        ("ScreenPrimary", RED, "#922a35", PAPER, RED, PAPER),
        ("ScreenSoft", BLUE_SOFT, "#dce5ff", BLUE, BLUE_SOFT, PAPER),
        ("ScreenMode", "#e8ebf3", "#dde3f3", MUTED, "#e8ebf3", "#e8ebf3"),
        ("ScreenModeOn", PAPER, PAPER, BLUE, "#dfe5f0", "#e8ebf3"),
    ):
        kind = f"{name}.TButton"
        style.configure(kind, background=fill, foreground=ink, bordercolor=edge, padding=(10, 6), font=("Segoe UI", 10))
        style.map(kind, foreground=[("disabled", MUTED)], background=[("active", hover), ("disabled", "#edeff4")])
        if can_use_images:
            normal = tile(fill, edge, outer)
            active = tile(hover, edge, outer)
            disabled = tile("#edeff4", BORDER, outer)
            element = f"{name}.border"
            style.element_create(element, "image", normal, ("disabled", disabled), ("active", active),
                                 border=9, padding=0, sticky="nsew")
            style.layout(kind, [(element, {"sticky": "nsew", "children": [
                ("Button.focus", {"sticky": "nsew", "children": [
                    ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})
                ]})
            ]})])

    style.configure("ScreenSwitch.TCheckbutton", background=PAPER, foreground=MUTED, padding=1)
    style.map("ScreenSwitch.TCheckbutton", background=[("active", PAPER)])
    if can_use_images:
        def switch(on):
            scale = 3
            width, height = 28, 16
            image = Image.new("RGB", (width * scale, height * scale), PAPER)
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle(
                (0, scale, width * scale - 1, (height - 1) * scale),
                radius=7 * scale, fill=BLUE_SOFT if on else "#e8ebf3",
                outline=BLUE if on else BORDER, width=scale,
            )
            x = 15 if on else 3
            draw.ellipse((x * scale, 4 * scale, (x + 8) * scale, 12 * scale), fill=BLUE if on else MUTED)
            photo = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS), master=root)
            images.append(photo)
            return photo

        off, on = switch(False), switch(True)
        style.element_create("ScreenSwitch.indicator", "image", off, ("selected", on), padding=(6, 0, 1, 0))
        style.layout("ScreenSwitch.TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("ScreenSwitch.indicator", {"side": "right", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"})
                ]})
            ]})
        ])
    style.layout("Settings.TNotebook.Tab", [])
    style.configure("Settings.TNotebook", background=WINDOW, bordercolor=WINDOW,
                    lightcolor=WINDOW, darkcolor=WINDOW, borderwidth=0, tabmargins=0)
    style.configure("SettingsSearch.TEntry", padding=(25, 4, 6, 4))
    style.configure("Settings.TCombobox", padding=(7, 4), fieldbackground="#f8fafd")
    style.map("Settings.TCombobox", fieldbackground=[("disabled", WINDOW), ("readonly", "#f8fafd")])
    style.configure("SettingsTitle.TLabel", background=PAPER, foreground=TEXT, font=("Segoe UI", 13, "bold"))
    style.configure("SettingsField.TLabel", background=PAPER, foreground=TEXT, font=("Segoe UI", 10, "bold"))
    style.configure("SettingsSaved.TLabel", background=WINDOW, foreground=GREEN, font=("Segoe UI", 9))
    style.configure("SettingsSaveError.TLabel", background=WINDOW, foreground=RED, font=("Segoe UI", 9))
    style.configure("SettingsExample.TLabel", background="#f8fafd", foreground=TEXT,
                    font=("Consolas", 10), bordercolor=BORDER, relief="solid", padding=(8, 6))
    style.configure("SettingsKey.TLabel", background="#f8fafd", foreground=TEXT,
                    font=("Consolas", 10), padding=(6, 3))
    style.configure("SettingsSummary.TFrame", background=SETTINGS_NAVY)
    style.configure("SettingsEstimate.TFrame", background=SETTINGS_NAVY_TILE)
    for name, background, foreground, size, weight in (
        ("SettingsSummaryTitle", SETTINGS_NAVY, PAPER, 13, "bold"),
        ("SettingsEstimateNote", SETTINGS_NAVY_TILE, SETTINGS_NAVY_MUTED, 9, "normal"),
        ("SettingsEstimateValue", SETTINGS_NAVY_TILE, PAPER, 13, "bold"),
    ):
        style.configure(f"{name}.TLabel", background=background, foreground=foreground,
                        font=("Segoe UI", size, weight))
    for name, fill, hover, ink, pad, size, weight in (
        ("SettingsTab", WINDOW, BLUE_SOFT, MUTED, (10, 7), 10, "bold"),
        ("SettingsTabOn", WINDOW, BLUE_SOFT, BLUE, (10, 7), 10, "bold"),
        ("SettingsLink", WINDOW, BLUE_SOFT, BLUE, (0, 5), 9, "normal"),
        ("SettingsCardLink", PAPER, BLUE_SOFT, BLUE, (6, 4), 9, "normal"),
        ("SettingsDisclosure", PAPER, "#f8fafd", TEXT, (3, 4), 10, "bold"),
        ("SettingsSummary", SETTINGS_NAVY, SETTINGS_NAVY_TILE, PAPER, (5, 3), 10, "bold"),
        ("SettingsAction", BLUE, "#1c3b7c", PAPER, (9, 6), 10, "bold"),
        ("SettingsDanger", "#fff3f4", "#fbe8e9", RED, (9, 6), 10, "bold"),
    ):
        kind = f"{name}.TButton"
        style.layout(kind, [
            ("Button.border", {"sticky": "nsew", "children": [
                ("Button.focus", {"sticky": "nsew", "children": [
                    ("Button.padding", {"sticky": "nsew", "children": [
                        ("Button.label", {"sticky": "nsew"}),
                    ]}),
                ]}),
            ]}),
        ])
        style.configure(kind, background=fill, foreground=ink, borderwidth=0, relief="flat", width=0,
                        focuscolor=ink, padding=pad, anchor="w", font=("Segoe UI", size, weight))
        style.map(kind, background=[("active", hover)], foreground=[("disabled", MUTED)])
    for kind in ("SettingsTab.TButton", "SettingsTabOn.TButton"):
        style.configure(f"Tight.{kind}", padding=(6, 7))
    for name, fill, edge, ink in (
        ("SettingsPreset", "#f8fafd", BORDER, TEXT),
        ("SettingsPresetOn", "#ebf0fc", BLUE, BLUE),
    ):
        kind = f"{name}.TButton"
        style.configure(kind, background=fill, foreground=ink, bordercolor=edge, padding=(7, 5), width=0,
                        anchor="w", font=("Segoe UI", 9, "bold"))
        style.map(kind, foreground=[("disabled", MUTED)], background=[("active", BLUE_SOFT)])
        if can_use_images:
            normal = tile(fill, edge, PAPER, radius=6)
            active = tile(BLUE_SOFT, edge, PAPER, radius=6)
            element = f"{name}.border"
            style.element_create(element, "image", normal, ("active", active), border=8,
                                 padding=0, sticky="nsew")
            style.layout(kind, [(element, {"sticky": "nsew", "children": [
                ("Button.focus", {"sticky": "nsew", "children": [
                    ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
                ]}),
            ]})])
    style.configure("SettingsSwitch.TCheckbutton", background=PAPER, foreground=TEXT,
                    padding=(0, 1), font=("Segoe UI", 10, "bold"))
    style.map("SettingsSwitch.TCheckbutton", background=[("active", PAPER)], foreground=[("disabled", MUTED)])
    if can_use_images:
        def settings_switch(fill, x):
            scale = 3
            width, height = 37, 20
            image = Image.new("RGBA", (width * scale, height * scale))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((0, 0, width * scale - 1, height * scale - 1),
                                   radius=10 * scale, fill=fill)
            draw.ellipse((x * scale, 3 * scale, (x + 14) * scale - 1, 17 * scale - 1), fill=PAPER)
            photo = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS), master=root)
            images.append(photo)
            return photo

        style.element_create("SettingsSwitch.indicator", "image",
                             settings_switch("#7787a3", 3),
                             ("disabled", "selected", settings_switch("#8799be", 20)),
                             ("disabled", settings_switch("#a5aec0", 3)),
                             ("selected", settings_switch(BLUE, 20)), padding=(8, 0, 0, 0))
        style.layout("SettingsSwitch.TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("SettingsSwitch.indicator", {"side": "right", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"}),
                ]}),
            ]}),
        ])
        summary_card = tile(SETTINGS_NAVY, SETTINGS_NAVY, WINDOW, radius=9,
                            width=THEME_CARD_TILE, height=THEME_CARD_TILE)
        style.element_create("SettingsSummary.card", "image", summary_card, border=10, sticky="nsew")
        style.layout("SettingsSummary.TFrame", [("SettingsSummary.card", {"sticky": "nsew"})])
    root.recorder_style_images = images
    root.recorder_icons = build_recorder_icons(root) if can_use_images else {}
    root.settings_summary_icons = (
        build_recorder_icons(root, ("monitor", "play", "speaker", "folder"), SETTINGS_NAVY_MUTED)
        if can_use_images else {}
    )
    root.settings_search_icon = (
        build_recorder_icons(root, ("search",), MUTED)["search"] if can_use_images else None
    )


def build_recorder_icons(root, kinds=("monitor", "area", "folder", "camera", "play", "settings",
                                     "mic", "speaker", "pen", "pause", "stop"), foreground=None):
    icons = {}
    scale = 3
    for kind in kinds:
        image = Image.new("RGBA", (16 * scale, 16 * scale))
        drawing = ImageDraw.Draw(image)
        ink = foreground or (PAPER if kind == "stop" else BLUE if kind in ("area", "play") else TEXT)

        def coords(values):
            return tuple(value * scale for value in values)

        def line(*points):
            drawing.line(coords(points), fill=ink, width=scale)

        def box(x0, y0, x1, y1, radius=2):
            drawing.rounded_rectangle(coords((x0, y0, x1, y1)), radius=radius * scale, outline=ink, width=scale)

        def ring(x0, y0, x1, y1):
            drawing.ellipse(coords((x0, y0, x1, y1)), outline=ink, width=scale)

        if kind == "monitor":
            box(1, 2, 15, 11)
            line(8, 11, 8, 14)
            line(5, 14, 11, 14)
        elif kind == "area":
            for x, y, dx, dy in ((2, 2, 1, 1), (14, 2, -1, 1), (14, 14, -1, -1), (2, 14, 1, -1)):
                line(x, y + 3 * dy, x, y, x + 3 * dx, y)
        elif kind == "folder":
            line(1, 13, 1, 3, 6, 3, 8, 5, 15, 5, 15, 13, 1, 13)
        elif kind == "camera":
            box(1, 4, 15, 13)
            line(5, 4, 6, 2, 10, 2, 11, 4)
            ring(5, 6, 11, 12)
        elif kind == "play":
            line(4, 2, 14, 8, 4, 14, 4, 2)
        elif kind == "search":
            ring(2, 2, 11, 11)
            line(10, 10, 15, 15)
        elif kind == "settings":
            ring(2, 2, 14, 14)
            ring(6, 6, 10, 10)
            for x0, y0, x1, y1 in ((8, 0, 8, 3), (0, 8, 3, 8), (13, 8, 16, 8), (8, 13, 8, 16)):
                line(x0, y0, x1, y1)
        elif kind == "mic":
            box(6, 1, 10, 10)
            drawing.arc(coords((3, 4, 13, 13)), start=0, end=180, fill=ink, width=scale)
            line(8, 13, 8, 15)
            line(5, 15, 11, 15)
        elif kind == "speaker":
            line(1, 6, 4, 6, 8, 3, 8, 13, 4, 10, 1, 10, 1, 6)
            drawing.arc(coords((7, 3, 16, 13)), -62, 62, fill=ink, width=scale)
        elif kind == "pen":
            line(2, 10, 10, 2, 14, 6, 6, 14, 1, 15, 2, 10)
            line(8, 4, 12, 8)
        elif kind == "pause":
            # Две сплошные полосы: тонкий контур на светлой кнопке терялся.
            # Рисуем сразу в 16x16, чтобы на маленьком размере не было размытия
            # от сжатия картинки 3x.
            icon = Image.new("RGBA", (16, 16))
            crisp = ImageDraw.Draw(icon)
            crisp.rectangle((4, 4, 6, 14), fill=ink)
            crisp.rectangle((9, 4, 11, 14), fill=ink)
            icons[kind] = ImageTk.PhotoImage(icon, master=root)
            continue
        else:
            box(3, 3, 13, 13)
        icons[kind] = ImageTk.PhotoImage(_fit_icon(image), master=root)
    # Иконка «Стоп» на выключенной кнопке была белой и на светлом фоне почти
    # не читалась. ttk умеет брать отдельную картинку для состояния disabled:
    # на красной кнопке остаётся белый контур, у выключенной — тёмный.
    if "stop" in icons:
        icons["stop"] = (icons["stop"], "disabled", build_stop_icon(root, MUTED))
    return icons


def _fit_icon(image, size=16, content=14, top=2):
    """Вписывает иконку 16x16 так, чтобы она стояла на уровне текста.

    ttk центрирует картинку по строке текста, а видимый центр букв без выносных
    элементов («Стоп», «Пауза») выше центра строки. Из-за этого значки казались
    приподнятыми над надписью. Слегка уменьшенная и опущенная картинка ставит
    иконку и текст на одну линию.
    """
    icon = Image.new("RGBA", (size, size))
    icon.paste(image.resize((content, content), Image.Resampling.LANCZOS), ((size - content) // 2, top))
    return icon


def build_stop_icon(root, ink):
    """Контур квадрата «Стоп» нужным цветом (16x16, рисуется в 3x и сжимается)."""
    scale = 3
    image = Image.new("RGBA", (16 * scale, 16 * scale))
    ImageDraw.Draw(image).rounded_rectangle(
        (3 * scale, 3 * scale, 13 * scale, 13 * scale),
        radius=2 * scale, outline=ink, width=scale,
    )
    return ImageTk.PhotoImage(_fit_icon(image), master=root)
