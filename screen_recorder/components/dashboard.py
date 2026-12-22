"""Lightweight views driven by current Tk state, no screen capture or device polling."""
import math
import tkinter as tk
from tkinter import ttk

from ..shared import Image, ImageDraw, ImageTk
from . import recorder_theme as ui
from .appearance import color


def brand_mark(root):
    if ImageTk is None:
        return None
    image = Image.new("RGBA", (128, 128))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((1, 1, 126, 126), 28, fill=ui.SETTINGS_NAVY, outline="#4866a5", width=2)
    d.rounded_rectangle((22, 28, 106, 86), 10, fill="#263b60", outline="#c2d1ec", width=4)
    for x, y, dx, dy in ((36, 41, 12, 8), (92, 41, -12, 8), (36, 73, 12, -8), (92, 73, -12, -8)):
        d.line((x+dx, y, x, y, x, y+dy), fill="#8fb8ff", width=5)
    d.ellipse((52, 45, 76, 69), fill="#f0646f")
    d.line((64, 86, 64, 98), fill="#c2d1ec", width=4)
    d.line((44, 98, 84, 98), fill="#c2d1ec", width=4)
    return ImageTk.PhotoImage(image.resize((32, 32), Image.Resampling.LANCZOS), master=root)


class LevelMeter(tk.Canvas):
    """Reuse the existing peak. Hidden panels do zero canvas drawing per tick."""
    def __init__(self, parent, level, *, width=100):
        self.root = parent.winfo_toplevel()._root()
        super().__init__(parent, width=width, height=9, bg=color(self.root, ui.PAPER),
                         borderwidth=0, highlightthickness=0, takefocus=False)
        self.level = level
        self.bars = []
        self.position = 0
        self.trace_id = level.trace_add("write", self.refresh)
        self.bind("<Destroy>", self._release)
        self.bind("<Map>", self.rebuild)
        self.bind("<Configure>", self.rebuild)

    def _release(self, event):
        if event.widget is self and self.trace_id:
            self.level.trace_remove("write", self.trace_id)
            self.trace_id = None

    def rebuild(self, _event=None):
        self.delete("all")
        width = self.winfo_width()
        count = min(40, max(1, width // 6))
        self.base = color(self.root, "#e8ebf3")
        self.bars = [self.create_rectangle(round(i*width/count), 0, round((i+1)*width/count)-2,
                     self.winfo_height(), outline="", fill=self.base) for i in range(count)]
        self.position = 0
        self.refresh()

    def refresh(self, *_):
        if not self.bars or not self.winfo_ismapped():
            return
        count = len(self.bars)
        value = min(count, max(0, round(self.level.get() * count / 100)))
        for i in range(min(value, self.position), max(value, self.position)):
            paint = "#10ae82" if i < count*.73 else "#e4a126" if i < count*.9 else "#e44759"
            self.itemconfigure(self.bars[i], fill=paint if i < value else self.base)
        self.position = value


class SourceDiagram(tk.Canvas):
    """Schematic of Windows display rectangles. Never sample desktop pixels."""
    def __init__(self, parent, app):
        super().__init__(parent, width=1, height=98, bd=0, highlightthickness=1,
                         takefocus=True, cursor="hand2")
        self.app = app
        self.rects = []
        self.hits = []
        self.job = None
        self.signature = None
        self.bind("<Configure>", self.schedule)
        self.bind("<Map>", self.schedule)
        self.bind("<Destroy>", self.cancel)
        self.bind("<Button-1>", self.click)
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: self.choose())
        self.bind("<Left>", lambda e: self.step(-1))
        self.bind("<Right>", lambda e: self.step(1))

    def cancel(self, _=None):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None

    def schedule(self, _=None):
        if self.job is None:
            self.job = self.after(40, self.redraw) if self.signature else self.after_idle(self.redraw)

    def choose(self, index=None):
        if self.app.choose_source_button.instate(("disabled",)):
            return
        if index is None or self.app.capture_source == "area":
            self.app.choose_capture_source()
        else:
            self.app.monitor_index_var.set(str(index+1))

    def click(self, event):
        self.focus_set()
        for i, (x, y, w, h) in enumerate(self.hits):
            if x <= event.x <= x+w and y <= event.y <= y+h:
                self.choose(i)
                return
        if self.app.capture_source == "area":
            self.choose()

    def step(self, direction):
        if self.rects and self.app.capture_source != "area":
            self.choose((self.app.get_configured_monitor_index(len(self.rects))+direction) % len(self.rects))
        return "break"

    def redraw(self):
        self.cancel()
        app = self.app
        if not self.winfo_ismapped() or not self.rects or app._exiting:
            return
        area = app.capture_source == "area" or bool(app.is_recording and app.capture_region)
        region = app.capture_region if app.is_recording else app._pending_region
        selected = app.get_configured_monitor_index(len(self.rects))
        width, height = self.winfo_width()-2, self.winfo_height()-2
        dark = app.root.dark_ui
        signature = tuple(self.rects), selected, area, region, width, height, dark
        if signature == self.signature or min(width, height) < 24:
            return
        self.signature = signature
        left = min(rect[0] for rect in self.rects)
        top = min(rect[1] for rect in self.rects)
        right = max(x+w for x,y,w,h in self.rects)
        bottom = max(y+h for x,y,w,h in self.rects)
        stand = 15 if height >= 115 and not area else 0
        scale = min((width-32)/max(1,right-left), (height-18-stand)/max(1,bottom-top))
        ox = (width-(right-left)*scale)/2
        oy = (height-stand-(bottom-top)*scale)/2
        paper = "#132137" if dark else "#f2f6fc"
        self.configure(background=paper, highlightbackground=color(app.root, ui.SETTINGS_RULE),
                       highlightcolor=color(app.root, ui.BLUE))
        self.delete("all")
        self.hits = []
        if ImageTk is not None:
            k = 2
            image = Image.new("RGB", (width*k, height*k), paper)
            draw = ImageDraw.Draw(image)
            for x in range(6, width, 12):
                for y in range(6, height, 12):
                    draw.ellipse((x*k, y*k, x*k+2, y*k+2), fill="#344761" if dark else "#cedbec")
        for i, (x,y,w,h) in enumerate(self.rects):
            active = (not area and i == selected) or (area and region and
                      x < region[0]+region[2] and x+w > region[0] and
                      y < region[1]+region[3] and y+h > region[1])
            px, py = round(ox+(x-left)*scale)+5, round(oy+(y-top)*scale)+4
            sw, sh = max(6,round(w*scale)-10), max(6,round(h*scale)-9)
            self.hits.append((px,py,sw,sh))
            if ImageTk is not None:
                edge = "#3674ea" if active else ("#5a759e" if dark else "#879fc0")
                if stand and sw > 50:
                    center, base = px + sw // 2, py + sh + 2
                    foot = min(32, sw//4)
                    draw.rectangle(((center-8)*k, base*k, (center+8)*k, (base+12)*k), fill=edge)
                    draw.rounded_rectangle(((center-foot)*k, (base+11)*k, (center+foot)*k, (base+14)*k),
                                           2*k, fill=edge)
                draw.rounded_rectangle(((px-3)*k,(py-3)*k,(px+sw+3)*k,(py+sh+3)*k),
                                       7*k, fill=paper, outline=edge, width=2*k)
                palette = (("#233e97","#365fce","#3b81ef","#2856c3") if active else
                           ("#263e60","#324f74","#3f608b","#37547a") if dark else
                           ("#d9e5f6","#c6d6eb","#b9cce6","#aec4e0"))
                art = Image.new("RGB", (sw*k, sh*k), palette[0])
                d = ImageDraw.Draw(art)
                for n, fill in enumerate(palette[1:]):
                    pts = [(u, round(sh*k*(.36+.18*n+.18*math.sin(5.2*u/(sw*k)+n*2))))
                           for u in range(sw*k)]
                    d.polygon(pts+[(sw*k,sh*k),(0,sh*k)], fill=fill)
                mask = Image.new("L", art.size)
                ImageDraw.Draw(mask).rounded_rectangle((0,0,sw*k-1,sh*k-1), 4*k, fill=255)
                image.paste(art, (px*k,py*k), mask)
            else:
                self.create_rectangle(px,py,px+sw,py+sh,fill=ui.BLUE if active else ui.BORDER)
            if not (area and region) and min(sw,sh)>18:
                self.create_text(px+sw/2,py+sh/2,text=str(i+1),fill="white" if active or dark else ui.MUTED,
                                 font=("Segoe UI", min(18, max(9, sh//4)), "bold"))
                if active and sw>70 and sh>40:
                    self.create_oval(px+sw-23,py+6,px+sw-6,py+23,fill="white", outline="")
                    self.create_line(px+sw-19,py+14,px+sw-16,py+17,px+sw-10,py+11,fill=ui.BLUE,width=2)
        if ImageTk is not None:
            self.picture = ImageTk.PhotoImage(image.resize((width,height), Image.Resampling.LANCZOS), master=self)
            self.tag_lower(self.create_image(1,1,image=self.picture,anchor="nw"))
        if area and region:
            x,y,w,h=region
            x0,y0=ox+(x-left)*scale,oy+(y-top)*scale
            self.create_rectangle(x0,y0,x0+w*scale,y0+h*scale,outline="#ffffff",width=2)
            for xx in (x0,x0+w*scale):
                for yy in (y0,y0+h*scale):
                    self.create_rectangle(xx-3,yy-3,xx+3,yy+3,fill="white",outline=ui.BLUE)


class SummaryButton(ttk.Button):
    """Native focus, keyboard invocation and disabled state with a two-line caption."""
    def __init__(self, parent, root, icon, command):
        super().__init__(parent, style="Summary.TButton", command=command, cursor="hand2")
        self.columnconfigure(1, weight=1)
        self.title = ttk.Label(self, style="Caption.TLabel", width=1)
        self.details = ttk.Label(self, style="Small.TLabel", width=1)
        self.title.grid(row=0, column=1, sticky="ew", pady=(5,1))
        self.details.grid(row=1, column=1, sticky="ew", pady=(0,5))
        self.icon = ttk.Label(self, image=root.recorder_icons.get(icon), style="SummaryIcon.TLabel", padding=10)
        self.icon.grid(row=0,column=0,rowspan=2,padx=(9,10))
        self.arrow = ttk.Label(self,text="›",style="SummaryArrow.TLabel")
        self.arrow.grid(row=0,column=2,rowspan=2,padx=8)
        self.content = ("", "")
        self.bind("<Configure>", self.layout_text)
        self.bind("<Return>", lambda e:self.invoke())
        for child in self.winfo_children():
            child.bind("<ButtonRelease-1>", self.activate)

    def activate(self, event):
        w = event.widget
        if 0 <= event.x < w.winfo_width() and 0 <= event.y < w.winfo_height():
            self.invoke()

    def show(self, title, detail):
        self.content = title, detail
        self.layout_text()

    def layout_text(self, _=None):
        available = max(65, self.winfo_width()-self.icon.winfo_reqwidth()-self.arrow.winfo_reqwidth()-43)
        for widget, text in zip((self.title, self.details), self.content):
            face = ttk.Style(self).lookup(widget.cget("style"), "font")
            if self.tk.call("font", "measure", face, text)>available:
                lo, hi = 0, len(text)//2
                while lo < hi:
                    mid = (lo + hi + 1)//2
                    short = text[:mid]+"…"+text[-mid:]
                    if self.tk.call("font", "measure", face, short)<=available:
                        lo = mid
                    else:
                        hi = mid-1
                text = text[:lo]+"…"+text[-lo:] if lo else "…"
            widget.configure(text=text)


class Notice:
    """One brief fade inside an idle window. Never create an overlay in a movie."""
    def __init__(self, app):
        self.app = app
        self.label = tk.Label(app.body, bd=0, padx=14, pady=7, font=("Segoe UI", 10, "bold"))
        self.job = None
        self.label.bind("<Button-1>", self.cancel)
        self.label.bind("<Destroy>", self.cancel)

    def cancel(self, event=None):
        if self.job is not None:
            self.app.root.after_cancel(self.job)
            self.job = None
        if event is None or event.type != tk.EventType.Destroy:
            self.label.place_forget()

    def show(self, text):
        self.cancel()
        a = self.app
        if a.is_recording or a.is_starting or a.is_finalizing or a._exiting or not a.root.winfo_viewable():
            return
        self.label.configure(text=text, fg="white", wraplength=max(200, a.root.winfo_width()-110))
        self.label.place(relx=.5, y=54, anchor="n")
        self.label.lift()
        self.frame(0)

    def frame(self, i):
        self.job = None
        a = self.app
        if a.is_starting or a.is_recording or a.is_finalizing or a._exiting:
            self.cancel()
            return
        base = color(a.root, ui.WINDOW)
        fraction = i/5
        rgb = [round(int(base[j:j+2],16)*(1-fraction)+int(ui.SETTINGS_NAVY[j:j+2],16)*fraction)
               for j in (1,3,5)]
        self.label.configure(bg="#%02x%02x%02x"%tuple(rgb))
        self.job = a.root.after(28, self.frame, i+1) if i<5 else a.root.after(1800, self.cancel)

