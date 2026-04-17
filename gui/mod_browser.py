"""
Página de búsqueda de mods desde Modrinth.
Permite buscar, ver detalles y agregar mods a un perfil con un clic.
"""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import webbrowser
from typing import Optional, List, Callable

from core.config import C
from core.modrinth import (
    search_mods_async, get_mod_versions, download_mod,
    ModResult, ModVersion, POPULAR_CATEGORIES, LOADERS,
)
from core.mods_manager import ModProfile, load_profiles, save_profiles
from gui.widgets import (
    DFrame, DSep, DEntry, DProgressBar, DCard, scrollable_frame,
    BG, BG_D, BG_C, BG_H, BG_IN, ACCENT, ACC2, TEXT1, TEXT2, TEXT3,
    BORDER, BORDER2, GREEN, RED, YELLOW, CYAN, PURPLE,
)


class ModBrowserPage(tk.Frame):
    """
    Página completa de búsqueda de mods.
    Se incrusta en el contenido principal del launcher.
    """
    def __init__(self, parent, profiles: List[ModProfile],
                 on_profiles_changed: Callable,
                 selected_mc_version: str = "",
                 on_notify: Callable = None):
        super().__init__(parent, bg=BG_D)
        self._profiles          = profiles
        self._on_profiles_changed = on_profiles_changed
        self._mc_version        = selected_mc_version
        self._on_notify         = on_notify or (lambda m, k="info": None)
        self._results: List[ModResult] = []
        self._selected_mod: Optional[ModResult] = None
        self._selected_version: Optional[ModVersion] = None
        self._searching = False
        self._search_job = None
        self._dl_progress_bar: Optional[DProgressBar] = None
        self._build()

    def set_mc_version(self, version: str):
        self._mc_version = version

    def set_profiles(self, profiles: List[ModProfile]):
        self._profiles = profiles
        self._refresh_profile_selector()

    # ── Build ─────────────────────────────────────────────────────────────────
    def _build(self):
        # ── Toolbar de búsqueda ──────────────────────────────────────────────
        search_bar = tk.Frame(self, bg=C["bg_card"], height=50)
        search_bar.pack(fill="x")
        search_bar.pack_propagate(False)

        tk.Label(search_bar, text="🔍", fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI", 14)).pack(side="left", padx=(12, 4))

        # Campo de búsqueda
        self._search_var = tk.StringVar()
        search_e = tk.Entry(search_bar,
            textvariable=self._search_var,
            bg=BG_IN, fg=TEXT1, insertbackground=TEXT1,
            relief="flat", bd=0, font=("Segoe UI", 11),
            highlightthickness=1, highlightbackground=BORDER2,
            highlightcolor=ACCENT)
        search_e.pack(side="left", fill="x", expand=True, ipady=6, pady=10, padx=(0, 8))
        search_e.insert(0, "Buscar mods en Modrinth...")
        search_e.config(fg=TEXT3)

        def _on_focus_in(e):
            if search_e.get() == "Buscar mods en Modrinth...":
                search_e.delete(0, tk.END)
                search_e.config(fg=TEXT1)
        def _on_focus_out(e):
            if not search_e.get():
                search_e.insert(0, "Buscar mods en Modrinth...")
                search_e.config(fg=TEXT3)

        search_e.bind("<FocusIn>",  _on_focus_in)
        search_e.bind("<FocusOut>", _on_focus_out)
        search_e.bind("<Return>",   lambda e: self._do_search())
        self._search_var.trace_add("write", self._on_search_change)

        # Botón buscar
        tk.Button(search_bar, text="Buscar",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9, "bold"), padx=14, pady=6,
            command=self._do_search).pack(side="left", pady=10, padx=(0, 8))

        # Filtro loader
        tk.Label(search_bar, text="Loader:", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 8)).pack(side="left", padx=(4, 2))
        self._loader_var = tk.StringVar(value="fabric")
        loader_cb = ttk.Combobox(search_bar,
            textvariable=self._loader_var,
            values=["", "fabric", "forge", "quilt", "neoforge"],
            state="readonly", width=9, font=("Segoe UI", 9))
        loader_cb.pack(side="left", pady=10, padx=(0, 8))
        loader_cb.bind("<<ComboboxSelected>>", lambda e: self._do_search())

        # Filtro categoría
        tk.Label(search_bar, text="Cat:", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 8)).pack(side="left", padx=(0, 2))
        self._cat_var = tk.StringVar(value="")
        cat_opts = [""] + [label for _, label in POPULAR_CATEGORIES]
        cat_cb = ttk.Combobox(search_bar,
            textvariable=self._cat_var,
            values=cat_opts,
            state="readonly", width=12, font=("Segoe UI", 9))
        cat_cb.pack(side="left", pady=10, padx=(0, 8))
        cat_cb.bind("<<ComboboxSelected>>", lambda e: self._do_search())

        DSep(self, color=BORDER2).pack(fill="x")

        # ── Body: lista + detalle ────────────────────────────────────────────
        body = tk.Frame(self, bg=BG_D)
        body.pack(fill="both", expand=True)

        # Lista de resultados (izquierda)
        list_outer = tk.Frame(body, bg=BG_D, width=320)
        list_outer.pack(side="left", fill="y")
        list_outer.pack_propagate(False)

        # Status de búsqueda
        self._status_lbl = tk.Label(list_outer,
            text="Escribe para buscar mods",
            fg=TEXT3, bg=BG_D, font=("Segoe UI", 9))
        self._status_lbl.pack(anchor="w", padx=12, pady=(8, 4))

        # Lista scrollable
        self._list_canvas = tk.Canvas(list_outer, bg=BG_D, bd=0, highlightthickness=0)
        list_sb = ttk.Scrollbar(list_outer, orient="vertical",
                                command=self._list_canvas.yview)
        self._list_inner = tk.Frame(self._list_canvas, bg=BG_D)
        self._list_inner.bind("<Configure>",
            lambda e: self._list_canvas.configure(
                scrollregion=self._list_canvas.bbox("all")))
        self._list_canvas.create_window((0,0), window=self._list_inner,
                                         anchor="nw", tags="inner")
        self._list_canvas.configure(yscrollcommand=list_sb.set)
        self._list_canvas.bind("<Configure>",
            lambda e: self._list_canvas.itemconfig("inner", width=e.width))
        self._list_canvas.bind_all("<MouseWheel>",
            lambda e: self._list_canvas.yview_scroll(-1*(e.delta//120), "units"))

        list_sb.pack(side="right", fill="y")
        self._list_canvas.pack(side="left", fill="both", expand=True)

        # Separador
        tk.Frame(body, bg=BORDER2, width=1).pack(side="left", fill="y")

        # Panel de detalle (derecha)
        self._detail_panel = tk.Frame(body, bg=BG_D)
        self._detail_panel.pack(side="left", fill="both", expand=True)

        # Mostrar pantalla de bienvenida
        self._show_welcome()

        # Buscar mods populares al abrir
        self.after(300, lambda: self._search_popular())

    # ── Búsqueda ──────────────────────────────────────────────────────────────
    def _on_search_change(self, *args):
        query = self._search_var.get().strip()
        if query == "Buscar mods en Modrinth..." or len(query) < 2:
            return
        if self._search_job:
            try: self.after_cancel(self._search_job)
            except Exception: pass
        self._search_job = self.after(500, self._do_search)

    def _do_search(self):
        query = self._search_var.get().strip()
        if query == "Buscar mods en Modrinth...":
            query = ""

        loader = self._loader_var.get().strip()

        # Mapear categoría display → slug
        cat_display = self._cat_var.get().strip()
        cat_slug = ""
        for slug, label in POPULAR_CATEGORIES:
            if label == cat_display:
                cat_slug = slug
                break

        if self._searching:
            return
        self._searching = True
        self._status_lbl.config(text="🔍 Buscando...", fg=CYAN)
        self._clear_list()

        def _done(result):
            self._searching = False
            if not self.winfo_exists():
                return
            self.after(0, lambda: self._on_search_done(result))

        search_mods_async(
            query=query,
            mc_version=self._mc_version,
            loader=loader,
            limit=25,
            category=cat_slug,
            done_cb=_done,
        )

    def _search_popular(self):
        """Carga mods populares de optimización al abrir."""
        self._searching = True
        self._status_lbl.config(text="🔍 Cargando mods populares...", fg=CYAN)

        def _done(result):
            self._searching = False
            if not self.winfo_exists():
                return
            self.after(0, lambda: self._on_search_done(result))

        search_mods_async(
            query="",
            loader=self._loader_var.get(),
            limit=25,
            category="optimization",
            done_cb=_done,
        )

    def _on_search_done(self, result: dict):
        error = result.get("error")
        hits  = result.get("hits", [])
        total = result.get("total", 0)

        if error:
            self._status_lbl.config(
                text=f"⚠ {error}", fg=YELLOW)
            self._show_error_screen(error)
            return

        self._results = hits
        self._status_lbl.config(
            text=f"{total} mods encontrados" if hits else "Sin resultados",
            fg=TEXT2)

        self._clear_list()
        for mod in hits:
            self._mod_list_item(mod)

        if not hits:
            tk.Label(self._list_inner,
                text="Sin resultados.\nIntenta con otra búsqueda.",
                fg=TEXT3, bg=BG_D,
                font=("Segoe UI", 9), justify="center").pack(pady=30)

    # ── Lista de resultados ───────────────────────────────────────────────────
    def _clear_list(self):
        for w in self._list_inner.winfo_children():
            w.destroy()

    def _mod_list_item(self, mod: ModResult):
        is_sel = self._selected_mod and self._selected_mod.project_id == mod.project_id
        bg = BG_H if is_sel else BG_C

        card = tk.Frame(self._list_inner, bg=bg,
                        highlightthickness=1,
                        highlightbackground=ACCENT if is_sel else BORDER2,
                        cursor="hand2")
        card.pack(fill="x", padx=6, pady=2)

        inner = tk.Frame(card, bg=bg)
        inner.pack(fill="x", padx=10, pady=8)

        # Título + autor
        title_row = tk.Frame(inner, bg=bg)
        title_row.pack(fill="x")
        tk.Label(title_row, text=mod.title[:32],
                 fg=ACCENT if is_sel else TEXT1, bg=bg,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(side="left")
        tk.Label(title_row, text=f"↓{mod.downloads_str}",
                 fg=GREEN, bg=bg,
                 font=("Segoe UI", 8)).pack(side="right")

        tk.Label(inner, text=f"por {mod.author}",
                 fg=TEXT3, bg=bg,
                 font=("Segoe UI", 8), anchor="w").pack(fill="x")

        # Descripción corta
        desc = mod.description[:70] + "..." if len(mod.description) > 70 else mod.description
        if desc:
            tk.Label(inner, text=desc,
                     fg=TEXT2, bg=bg,
                     font=("Segoe UI", 8), anchor="w",
                     wraplength=280, justify="left").pack(fill="x", pady=(2, 0))

        # Categorías
        if mod.categories:
            cat_f = tk.Frame(inner, bg=bg)
            cat_f.pack(fill="x", pady=(3, 0))
            for cat in mod.categories[:3]:
                tk.Label(cat_f, text=cat,
                         fg=PURPLE, bg=BG_D,
                         font=("Segoe UI", 7, "bold"),
                         padx=4, pady=1).pack(side="left", padx=(0, 3))

        def _click(m=mod, c=card):
            self._select_mod(m)

        card.bind("<Button-1>", lambda e, m=mod: _click(m))
        for w in self._walk_widgets(card):
            try:
                w.bind("<Button-1>", lambda e, m=mod: _click(m))
            except Exception:
                pass

    def _walk_widgets(self, widget):
        yield widget
        for child in widget.winfo_children():
            yield from self._walk_widgets(child)

    # ── Detalle del mod ───────────────────────────────────────────────────────
    def _select_mod(self, mod: ModResult):
        self._selected_mod = mod
        self._selected_version = None
        self._show_mod_detail(mod)
        # Rerender lista para marcar seleccionado
        self._clear_list()
        for m in self._results:
            self._mod_list_item(m)

    def _show_welcome(self):
        for w in self._detail_panel.winfo_children():
            w.destroy()
        tk.Label(self._detail_panel,
            text="🧩\n\nBusca mods en Modrinth\n\nEscribe en el campo de búsqueda\no espera a que carguen los mods populares",
            fg=TEXT3, bg=BG_D,
            font=("Segoe UI", 11), justify="center").pack(expand=True)

    def _show_error_screen(self, error: str):
        for w in self._detail_panel.winfo_children():
            w.destroy()
        tk.Label(self._detail_panel,
            text=f"⚠\n\nError de conexión\n\n{error}\n\nVerifica tu conexión a internet",
            fg=YELLOW, bg=BG_D,
            font=("Segoe UI", 10), justify="center").pack(expand=True)

    def _show_mod_detail(self, mod: ModResult):
        for w in self._detail_panel.winfo_children():
            w.destroy()

        # Header del mod
        hdr = tk.Frame(self._detail_panel, bg=C["bg_card"])
        hdr.pack(fill="x")

        hdr_inner = tk.Frame(hdr, bg=C["bg_card"])
        hdr_inner.pack(fill="x", padx=16, pady=14)

        # Título y autor
        tk.Label(hdr_inner, text=mod.title,
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x")
        tk.Label(hdr_inner, text=f"por {mod.author}  ·  ↓ {mod.downloads_str} descargas",
                 fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(2, 6))

        # Categorías / loaders
        meta_row = tk.Frame(hdr_inner, bg=C["bg_card"])
        meta_row.pack(fill="x")
        for cat in mod.categories[:4]:
            tk.Label(meta_row, text=cat,
                     fg=PURPLE, bg=BG_D,
                     font=("Segoe UI", 7, "bold"),
                     padx=5, pady=2).pack(side="left", padx=(0, 3))
        for loader in mod.loaders[:3]:
            colors = {"fabric": CYAN, "forge": YELLOW,
                      "quilt": GREEN, "neoforge": "#ff7043"}
            c = colors.get(loader, TEXT3)
            tk.Label(meta_row, text=loader,
                     fg=c, bg=BG_D,
                     font=("Segoe UI", 7, "bold"),
                     padx=5, pady=2).pack(side="left", padx=(0, 3))

        # Botones de acción
        action_row = tk.Frame(hdr, bg=C["bg_card"])
        action_row.pack(fill="x", padx=16, pady=(0, 12))

        tk.Button(action_row, text="🌐 Ver en Modrinth",
            bg=BG_D, fg=TEXT2, activebackground=BG_H, activeforeground=TEXT1,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 8), padx=10, pady=5,
            highlightthickness=1, highlightbackground=BORDER2,
            command=lambda: webbrowser.open(mod.project_url)).pack(side="left", padx=(0, 6))

        DSep(self._detail_panel, color=BORDER2).pack(fill="x")

        # Descripción
        desc_frame = tk.Frame(self._detail_panel, bg=BG_D)
        desc_frame.pack(fill="x", padx=16, pady=(10, 0))
        tk.Label(desc_frame, text="DESCRIPCIÓN",
                 fg=TEXT3, bg=BG_D,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(desc_frame, text=mod.description or "Sin descripción disponible.",
                 fg=TEXT2, bg=BG_D,
                 font=("Segoe UI", 9),
                 wraplength=520, justify="left", anchor="w").pack(fill="x")

        DSep(self._detail_panel, color=BORDER2).pack(fill="x", pady=10)

        # Sección de descarga
        dl_frame = tk.Frame(self._detail_panel, bg=BG_D)
        dl_frame.pack(fill="x", padx=16)

        tk.Label(dl_frame, text="DESCARGAR EN PERFIL",
                 fg=TEXT3, bg=BG_D,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 8))

        # Selector de perfil
        prof_row = tk.Frame(dl_frame, bg=BG_D)
        prof_row.pack(fill="x", pady=(0, 8))

        tk.Label(prof_row, text="Perfil:", fg=TEXT2, bg=BG_D,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))

        prof_names = [p.name for p in self._profiles] if self._profiles else ["(sin perfiles)"]
        self._prof_sel_var = tk.StringVar(
            value=next((p.name for p in self._profiles if p.active),
                       prof_names[0] if prof_names else ""))

        self._prof_cb = ttk.Combobox(prof_row,
            textvariable=self._prof_sel_var,
            values=prof_names,
            state="readonly", width=20, font=("Segoe UI", 9))
        self._prof_cb.pack(side="left")

        # Versión del mod
        ver_row = tk.Frame(dl_frame, bg=BG_D)
        ver_row.pack(fill="x", pady=(0, 10))

        tk.Label(ver_row, text="Versión del mod:", fg=TEXT2, bg=BG_D,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))

        self._mod_ver_var = tk.StringVar(value="Cargando versiones...")
        self._mod_ver_cb  = ttk.Combobox(ver_row,
            textvariable=self._mod_ver_var,
            state="readonly", width=30, font=("Segoe UI", 9))
        self._mod_ver_cb.pack(side="left")
        self._mod_ver_cb.bind("<<ComboboxSelected>>", self._on_ver_select)

        self._mod_versions: List[ModVersion] = []
        self._load_versions(mod)

        # Botón descargar
        self._dl_btn = tk.Button(dl_frame,
            text="⬇  Agregar al perfil",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 10, "bold"), padx=0, pady=11,
            command=self._do_download)
        self._dl_btn.pack(fill="x", pady=(0, 8))

        # Barra de progreso descarga
        self._dl_prog = DProgressBar(dl_frame, h=4)
        self._dl_prog.pack(fill="x")
        self._dl_prog.set(0)
        self._dl_lbl = tk.Label(dl_frame, text="",
                                 fg=TEXT3, bg=BG_D, font=("Segoe UI", 8))
        self._dl_lbl.pack(anchor="w", pady=(3, 0))

        # Versiones de MC compatibles
        if mod.game_versions:
            DSep(self._detail_panel, color=BORDER2).pack(fill="x", pady=10)
            gv_frame = tk.Frame(self._detail_panel, bg=BG_D)
            gv_frame.pack(fill="x", padx=16)
            tk.Label(gv_frame, text="VERSIONES MC COMPATIBLES",
                     fg=TEXT3, bg=BG_D,
                     font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
            # Mostrar últimas 12 versiones
            recent = mod.game_versions[:12]
            row = tk.Frame(gv_frame, bg=BG_D)
            row.pack(fill="x")
            for gv in recent:
                tk.Label(row, text=gv,
                         fg=CYAN, bg=BG_D,
                         font=("Segoe UI", 7), padx=4, pady=1).pack(side="left", padx=1)

    def _refresh_profile_selector(self):
        if not hasattr(self, "_prof_cb"):
            return
        prof_names = [p.name for p in self._profiles] if self._profiles else ["(sin perfiles)"]
        self._prof_cb.config(values=prof_names)

    # ── Versiones del mod ─────────────────────────────────────────────────────
    def _load_versions(self, mod: ModResult):
        self._mod_ver_cb.config(state="disabled")

        def _run():
            loader = self._loader_var.get().strip()
            versions = get_mod_versions(mod.project_id,
                                        mc_version=self._mc_version,
                                        loader=loader)
            if not self.winfo_exists():
                return
            self.after(0, lambda: self._populate_versions(versions))

        threading.Thread(target=_run, daemon=True).start()

    def _populate_versions(self, versions: List[ModVersion]):
        if not versions:
            # Sin filtro de versión MC
            self._mod_ver_var.set("Sin versiones compatibles")
            self._mod_ver_cb.config(values=["Sin versiones compatibles"])
            return

        self._mod_versions = versions
        labels = [
            f"{v.name}  ({', '.join(v.game_versions[:2])})  [{', '.join(v.loaders[:2])}]"
            for v in versions[:20]
        ]
        self._mod_ver_cb.config(values=labels, state="readonly")
        self._mod_ver_cb.current(0)
        self._selected_version = versions[0]
        if hasattr(self, "_dl_lbl"):
            self._dl_lbl.config(
                text=f"Archivo: {self._selected_version.filename}  ·  {self._selected_version.size_mb}")

    def _on_ver_select(self, event=None):
        idx = self._mod_ver_cb.current()
        if 0 <= idx < len(self._mod_versions):
            self._selected_version = self._mod_versions[idx]
            if hasattr(self, "_dl_lbl"):
                self._dl_lbl.config(
                    text=f"Archivo: {self._selected_version.filename}  ·  {self._selected_version.size_mb}")

    # ── Descarga ──────────────────────────────────────────────────────────────
    def _do_download(self):
        if not self._selected_mod:
            return
        if not self._selected_version:
            self._on_notify("Selecciona una versión del mod primero", "warn")
            return
        if not self._profiles:
            messagebox.showwarning("Sin perfiles",
                "Crea un perfil de mods primero en la sección MODS.",
                parent=self)
            return

        # Buscar perfil seleccionado
        prof_name = self._prof_sel_var.get()
        prof = next((p for p in self._profiles if p.name == prof_name), None)
        if not prof:
            self._on_notify("Selecciona un perfil válido", "warn")
            return

        import os
        os.makedirs(prof.folder, exist_ok=True)

        self._dl_btn.config(state="disabled", text="Descargando...", bg=BG_D, fg=TEXT3)
        self._dl_prog.set(0)

        def _progress(pct, msg):
            if self.winfo_exists():
                self.after(0, lambda: (
                    self._dl_prog.set_pct(pct),
                    self._dl_lbl.config(text=msg),
                ))

        def _done(ok, path_or_err):
            if not self.winfo_exists():
                return
            def _update():
                self._dl_btn.config(state="normal",
                    text="⬇  Agregar al perfil", bg=ACCENT, fg=TEXT1)
                if ok:
                    self._dl_prog.set(1)
                    fname = os.path.basename(path_or_err)
                    self._dl_lbl.config(text=f"✓ {fname} agregado a '{prof.name}'")
                    self._on_notify(f"✓ {self._selected_mod.title} → '{prof.name}'", "success")
                    self._on_profiles_changed()
                else:
                    self._dl_prog.set(0)
                    self._dl_lbl.config(text=f"✗ Error: {path_or_err}", )
                    self._on_notify(f"Error al descargar: {path_or_err}", "error")
            self.after(0, _update)

        download_mod(self._selected_version, prof.folder,
                     progress_cb=_progress, done_cb=_done)
