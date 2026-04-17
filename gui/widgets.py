"""
Widgets con tema rosa/neón — sin duplicados de kwargs para Python 3.14+
"""
import tkinter as tk
from tkinter import ttk
from core.config import C

BG     = C["bg_panel"]
BG_D   = C["bg_deep"]
BG_C   = C["bg_card"]
BG_H   = C["bg_hover"]
BG_IN  = C["bg_input"]
ACCENT = C["accent"]
ACC2   = C["accent2"]
TEXT1  = C["text1"]
TEXT2  = C["text2"]
TEXT3  = C["text3"]
BORDER = C["border"]
BORDER2= C["border2"]
GREEN  = C["green"]
RED    = C["red"]
YELLOW = C["yellow"]
CYAN   = C["cyan"]
PURPLE = C["purple"]

def apply_theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",
        background=BG, foreground=TEXT1,
        fieldbackground=BG_IN, bordercolor=BORDER,
        selectbackground=ACCENT, selectforeground=TEXT1,
        font=("Segoe UI", 10),
    )
    style.configure("TFrame",    background=BG)
    style.configure("TLabel",    background=BG, foreground=TEXT1)
    style.configure("TEntry",    fieldbackground=BG_IN, foreground=TEXT1,
                    insertcolor=TEXT1, borderwidth=1)
    style.configure("TCombobox", fieldbackground=BG_IN, background=BG_C,
                    foreground=TEXT1, arrowcolor=ACCENT, selectbackground=BG_C)
    style.map("TCombobox",
        fieldbackground=[("readonly", BG_IN)],
        selectbackground=[("readonly", BG_C)],
        selectforeground=[("readonly", TEXT1)],
        arrowcolor=[("active", ACCENT)],
    )
    style.configure("Vertical.TScrollbar",
        background=BG_C, troughcolor=BG_D, arrowcolor=ACCENT,
        borderwidth=0, width=8)
    style.configure("TProgressbar",
        background=ACCENT, troughcolor=BG_D, borderwidth=0, thickness=5)
    style.configure("Treeview",
        background=C["bg_table"], foreground=TEXT1,
        fieldbackground=C["bg_table"], borderwidth=0,
        rowheight=26, font=("Segoe UI", 9))
    style.configure("Treeview.Heading",
        background=C["bg_deep"], foreground=ACCENT,
        relief="flat", font=("Segoe UI", 9, "bold"))
    style.map("Treeview",
        background=[("selected", C["table_sel"])],
        foreground=[("selected", ACCENT)])
    style.map("Treeview.Heading",
        background=[("active", BG_D)])


class DFrame(tk.Frame):
    def __init__(self, parent, bg=BG, **kw):
        super().__init__(parent, bg=bg, **kw)

class DLabel(tk.Label):
    def __init__(self, parent, text="", fg=TEXT1, bg=BG, font=("Segoe UI",10), **kw):
        super().__init__(parent, text=text, fg=fg, bg=bg, font=font, **kw)

class DSep(tk.Frame):
    def __init__(self, parent, orient="h", color=BORDER, **kw):
        if orient == "h":
            super().__init__(parent, bg=color, height=1, **kw)
        else:
            super().__init__(parent, bg=color, width=1, **kw)

class DCard(tk.Frame):
    def __init__(self, parent, bg=BG_C, border=BORDER2, hover_border=ACCENT, hover=False, **kw):
        super().__init__(parent, bg=bg,
            highlightthickness=1, highlightbackground=border, **kw)
        if hover:
            self.bind("<Enter>", lambda e: self.config(highlightbackground=hover_border))
            self.bind("<Leave>", lambda e: self.config(highlightbackground=border))

class DEntry(tk.Entry):
    """Entry con placeholder — extrae 'bg' de kw para evitar duplicados."""
    def __init__(self, parent, placeholder="", show_char="", **kw):
        bg_color = kw.pop("bg", BG_IN)
        super().__init__(parent,
            bg=bg_color, fg=TEXT1, insertbackground=TEXT1,
            relief="flat", bd=0, font=("Segoe UI", 10),
            highlightthickness=1, highlightbackground=BORDER2,
            highlightcolor=ACCENT, show=show_char, **kw)
        self._ph = placeholder
        self._has_ph = False
        if placeholder:
            self._show_ph()
            self.bind("<FocusIn>",  self._on_in)
            self.bind("<FocusOut>", self._on_out)

    def _show_ph(self):
        self.insert(0, self._ph)
        self.config(fg=TEXT3)
        self._has_ph = True

    def _on_in(self, e):
        if self._has_ph:
            self.delete(0, tk.END)
            self.config(fg=TEXT1)
            self._has_ph = False

    def _on_out(self, e):
        if not self.get():
            self._show_ph()

    def get_value(self):
        return "" if self._has_ph else self.get()


class DProgressBar(tk.Frame):
    def __init__(self, parent, h=5, fill=ACCENT, bg=BG_D, **kw):
        super().__init__(parent, bg=bg, height=h, **kw)
        self._fill = fill
        self._bar  = tk.Frame(self, bg=fill, height=h)
        self._bar.place(x=0, y=0, relheight=1, relwidth=0)

    def set(self, v):
        self._bar.place(relwidth=max(0.0, min(1.0, float(v))))

    def set_pct(self, p):
        self.set(p / 100.0)


class DToggle(tk.Canvas):
    """Toggle switch — extrae 'bg' y 'command' de kw para evitar duplicados."""
    def __init__(self, parent, variable=None, command=None, **kw):
        bg_color = kw.pop("bg", BG)   # extrae bg antes de pasarlo
        super().__init__(parent, width=44, height=24,
            bg=bg_color, bd=0, highlightthickness=0, cursor="hand2", **kw)
        self._var = variable if variable is not None else tk.BooleanVar(value=False)
        self._cmd = command
        self._bg  = bg_color
        self._draw()
        self.bind("<Button-1>", self._toggle)
        self._var.trace_add("write", lambda *a: self._draw())

    def _draw(self):
        self.delete("all")
        on  = self._var.get()
        trk = ACCENT if on else BORDER2
        self._rr(0, 0, 44, 24, 12, fill=trk, outline="")
        kx = 23 if on else 2
        self.create_oval(kx, 2, kx + 20, 22, fill="white", outline="")

    def _rr(self, x1, y1, x2, y2, r, **kw):
        pts = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r, x2,y2-r,
               x2,y2, x2-r,y2, x1+r,y2, x1,y2, x1,y2-r, x1,y1+r, x1,y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _toggle(self, e=None):
        self._var.set(not self._var.get())
        if self._cmd:
            self._cmd()


class DNotification(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG_C,
            highlightthickness=1, highlightbackground=BORDER2)
        self._icon  = tk.Label(self, text="", fg=ACCENT, bg=BG_C,
                               font=("Segoe UI", 11), padx=8, pady=8)
        self._icon.pack(side="left")
        self._label = tk.Label(self, text="", fg=TEXT1, bg=BG_C,
                               font=("Segoe UI", 9), padx=8, pady=8)
        self._label.pack(side="left")
        self._aid = None
        self.place_forget()

    def show(self, msg, kind="info", ms=3000):
        icons  = {"success": "✓", "error": "✕", "info": "ℹ", "warn": "⚠"}
        colors = {"success": GREEN, "error": RED, "info": CYAN, "warn": YELLOW}
        c = colors.get(kind, ACCENT)
        self._icon.config(text=icons.get(kind, "ℹ"), fg=c)
        self._label.config(text=msg)
        self.config(highlightbackground=c)
        try:
            p  = self.master
            pw = p.winfo_width()
            ph = p.winfo_height()
            w  = max(280, min(len(msg) * 9 + 80, pw - 40))
            self.place(x=(pw - w) // 2, y=ph - 68, width=w)
            self.lift()
        except Exception:
            pass
        if self._aid:
            try:
                self.master.after_cancel(self._aid)
            except Exception:
                pass
        self._aid = self.master.after(ms, self.place_forget)


def scrollable_frame(parent, bg=BG):
    """Devuelve (outer, inner, canvas) con scroll vertical eficiente."""
    outer  = tk.Frame(parent, bg=bg)
    canvas = tk.Canvas(outer, bg=bg, bd=0, highlightthickness=0)
    sb     = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    inner  = tk.Frame(canvas, bg=bg)

    inner.bind("<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw", tags="inner")
    canvas.configure(yscrollcommand=sb.set)
    canvas.bind("<Configure>",
        lambda e: canvas.itemconfig("inner", width=e.width))

    def _wheel(e):
        try:
            if canvas.winfo_exists():
                canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        except Exception:
            pass

    canvas.bind_all("<MouseWheel>", _wheel)
    # Desregistrar el bind cuando el canvas se destruya
    canvas.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))
    sb.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    return outer, inner, canvas
