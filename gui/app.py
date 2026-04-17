"""
Ventana principal de TinkerCraft Launcher — Tema rosa/neón.
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading, logging, sys, os, subprocess, webbrowser

from core.config import C, LAUNCHER_VERSION, LOGS_DIR, MINECRAFT_DIR, MODS_DIR
try:
    from core.config import PINNED_SERVER
except ImportError:
    PINNED_SERVER = {"name":"TinkerCraft Network","ip":"TINKERCRAFT.NET","port":25565}
from core.settings import settings
from core.auth import AuthResult, load_session, clear_session
from core.version_manager import fetch_version_list, MCVersion, install_version, get_launch_command
from core.java_manager import get_java_for_mc, install_java, _get_java_version
from core.mods_manager import (
    load_profiles, save_profiles, create_profile, delete_profile,
    set_active_profile, get_active_profile, add_mods_to_profile,
    remove_mod_from_profile, toggle_mod_in_profile, get_mod_info,
    apply_profile_to_minecraft, ModProfile,
)
from gui.mod_browser import ModBrowserPage
try:
    from core.loader_manager import (
        auto_install_loader, find_installed_loader,
        install_fabric, install_forge, get_installed_loaders,
    )
    HAS_LOADER_MGR = True
except Exception as e:
    HAS_LOADER_MGR = False
    import logging as _log
    _log.getLogger("tinker.app").warning(f"loader_manager no disponible: {e}")
try:
    from core.modpacks import fetch_packs_async, install_pack, is_pack_installed, ModPack
    HAS_MODPACKS = True
except ImportError:
    HAS_MODPACKS = False
from gui.widgets import (
    apply_theme, DFrame, DSep, DCard, DProgressBar, DToggle,
    DNotification, DEntry, scrollable_frame,
    BG, BG_D, BG_C, BG_H, BG_IN, ACCENT, ACC2, TEXT1, TEXT2, TEXT3,
    BORDER, BORDER2, GREEN, RED, YELLOW, CYAN, PURPLE,
)

os.makedirs(LOGS_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(LOGS_DIR,"launcher.log"), encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("tinker.app")

TYPE_FILTERS = ["Release","Snapshot","Beta","Alpha","Todos"]
NAV_ITEMS    = [
    ("jugar",   "🎮", "JUGAR"),
    ("mods",    "🧩", "MODS"),
    ("cuenta",  "👤", "CUENTA"),
    ("config",  "⚙",  "CONFIG"),
    ("consola", "📋", "CONSOLA"),
]



# ── Lectura de servers.dat NBT ────────────────────────────────────────────────
def _read_servers_dat(path: str, skip_ip: str = "") -> list:
    """
    Lee servers.dat de Minecraft (NBT) y devuelve lista de dicts {name, ip}.
    Implementación en Python puro sin dependencias extra.
    """
    import struct

    def read_string(data, pos):
        length = struct.unpack(">H", data[pos:pos+2])[0]
        s = data[pos+2:pos+2+length].decode("utf-8", errors="replace")
        return s, pos+2+length

    def read_tag(data, pos, tag_type=None):
        """Lee un tag NBT y retorna (valor, nueva_pos)."""
        if tag_type is None:
            if pos >= len(data):
                return None, pos
            tag_type = data[pos]
            pos += 1
            if tag_type == 0:  # TAG_End
                return None, pos
            _, pos = read_string(data, pos)  # nombre (ignorar)

        if tag_type == 1:   # TAG_Byte
            return data[pos], pos+1
        elif tag_type == 2: # TAG_Short
            return struct.unpack(">h", data[pos:pos+2])[0], pos+2
        elif tag_type == 3: # TAG_Int
            return struct.unpack(">i", data[pos:pos+4])[0], pos+4
        elif tag_type == 4: # TAG_Long
            return struct.unpack(">q", data[pos:pos+8])[0], pos+8
        elif tag_type == 8: # TAG_String
            return read_string(data, pos)
        elif tag_type == 9: # TAG_List
            elem_type = data[pos]; pos += 1
            count = struct.unpack(">i", data[pos:pos+4])[0]; pos += 4
            items = []
            for _ in range(max(0, count)):
                val, pos = read_tag(data, pos, elem_type)
                items.append(val)
            return items, pos
        elif tag_type == 10: # TAG_Compound
            compound = {}
            while pos < len(data):
                if data[pos] == 0:  # TAG_End
                    pos += 1; break
                t = data[pos]; pos += 1
                name, pos = read_string(data, pos)
                val, pos = read_tag(data, pos, t)
                compound[name] = val
            return compound, pos
        else:
            return None, pos  # tipo desconocido, saltar

    try:
        with open(path, "rb") as f:
            raw = f.read()
        # Saltar TAG_Compound raíz (tipo=10, nombre=vacío "\x00\x00")
        root, _ = read_tag(raw, 0)
        if not isinstance(root, dict):
            return []
        servers_list = root.get("servers", [])
        if not isinstance(servers_list, list):
            return []
        result = []
        for srv in servers_list:
            if not isinstance(srv, dict):
                continue
            ip = srv.get("ip", "").strip()
            if skip_ip and ip.lower().rstrip(":25565").strip() == skip_ip.lower():
                continue
            if ip:
                entry = {"name": srv.get("name", ip), "ip": ip}
                if "acceptTextures" in srv:
                    entry["acceptTextures"] = str(srv["acceptTextures"])
                result.append(entry)
        return result
    except Exception as e:
        return []


class TinkerCraftApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Tinker Launcher v{LAUNCHER_VERSION}")
        self.geometry("1100x680")
        self.minsize(950, 620)
        self.configure(bg=BG_D)
        apply_theme(self)

        self._session:  AuthResult | None  = load_session()
        self._versions: list[MCVersion]    = []
        self._latest:   str                = ""
        self._profiles: list[ModProfile]   = load_profiles()
        self._selected_version: MCVersion | None = None
        self._launching    = False
        self._console_lines: list[str] = []
        self._bg_pil       = None
        self._pages: dict  = {}
        self._nav_btns: dict = {}

        self._try_load_bg()
        self._load_icon()
        self._build_ui()
        self.after(150, self._load_versions_async)
        if self._session and self._session.success:
            self.after(500, lambda: self._notify(
                f"Bienvenido de vuelta, {self._session.username}!", "success"))
        log.info(f"TinkerCraft Network Launcher v{LAUNCHER_VERSION} iniciado")
        # Optimización para PCs lentas: deshabilitar DWM animations si es Windows
        try:
            import ctypes
            ctypes.windll.dwmapi.DwmSetWindowAttribute  # solo verificar, no hacer nada
        except Exception:
            pass

    # ── Imagen de fondo ──────────────────────────────────────────────────────
    def _try_load_bg(self):
        """Carga imagen de fondo con el mismo mecanismo que el logo."""
        gui_dir  = os.path.dirname(os.path.abspath(__file__))
        root_dir = os.path.normpath(os.path.join(gui_dir, ".."))
        meipass  = getattr(sys, "_MEIPASS", None)
        exe_dir  = os.path.dirname(os.path.abspath(sys.executable))
        # Igual que _load_icon: raíz primero, luego exe, luego gui
        search_dirs = [d for d in [root_dir, meipass, exe_dir, gui_dir] if d]
        for ext in ("png", "jpg", "jpeg", "webp"):
            for base in search_dirs:
                path = os.path.normpath(os.path.join(base, f"background.{ext}"))
                if os.path.exists(path):
                    try:
                        from PIL import Image, ImageEnhance
                        img = Image.open(path).convert("RGBA").convert("RGB")
                        if img.width > 1920 or img.height > 1080:
                            img.thumbnail((1920, 1080), Image.LANCZOS)
                        img = ImageEnhance.Brightness(img).enhance(0.42)
                        self._bg_pil = img
                        log.info(f"✓ Fondo cargado: {path} ({img.width}x{img.height})")
                        return
                    except Exception as e:
                        log.warning(f"Error al cargar fondo ({path}): {e}")
        log.warning(f"background.png no encontrado. Buscado en: {[os.path.join(d,'background.png') for d in search_dirs]}")

    def _load_icon(self):
        """Carga logo.ico como ícono de la ventana."""
        # Buscar logo.ico en varios sitios (funciona tanto en .py como en .exe)
        import sys as _sys
        bases = [
            os.path.dirname(os.path.abspath(__file__)),           # gui/
            os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."),  # raíz
        ]
        # Cuando se ejecuta como .exe, _MEIPASS tiene los archivos empaquetados
        if hasattr(_sys, "_MEIPASS"):
            bases.insert(0, _sys._MEIPASS)
        for base in bases:
            ico = os.path.join(base, "logo.ico")
            if os.path.exists(ico):
                try:
                    self.iconbitmap(ico)
                    log.info(f"Ícono cargado: {ico}")
                    return
                except Exception as e:
                    log.warning(f"iconbitmap falló ({e}), intentando iconphoto...")
            png = os.path.join(base, "logo.png")
            if os.path.exists(png):
                try:
                    from PIL import Image, ImageTk
                    photo = ImageTk.PhotoImage(Image.open(png).resize((32,32)))
                    self.iconphoto(True, photo)
                    self._icon_ref = photo
                    log.info(f"Ícono PNG cargado: {png}")
                    return
                except Exception as e:
                    log.warning(f"iconphoto PNG falló: {e}")

    def _apply_bg_to_canvas(self, canvas: tk.Canvas):
        """Aplica imagen de fondo tipo 'cover'. Throttled para PCs lentas."""
        if not self._bg_pil:
            return
        try:
            from PIL import ImageTk, Image
            canvas._resize_job = None
            canvas._last_size  = (0, 0)

            def _draw():
                try:
                    w = canvas.winfo_width()
                    h = canvas.winfo_height()
                    if w < 10 or h < 10:
                        return
                    # Saltar si el tamaño no cambió (evita renders innecesarios)
                    if getattr(canvas, '_last_size', (0,0)) == (w, h):
                        return
                    canvas._last_size = (w, h)
                    orig_w, orig_h = self._bg_pil.size
                    ratio  = max(w / orig_w, h / orig_h)
                    new_w  = max(1, int(orig_w * ratio))
                    new_h  = max(1, int(orig_h * ratio))
                    # Usar BILINEAR en lugar de LANCZOS para mayor velocidad
                    img    = self._bg_pil.resize((new_w, new_h), Image.BILINEAR)
                    x_off  = (new_w - w) // 2
                    y_off  = (new_h - h) // 2
                    img    = img.crop((x_off, y_off, x_off + w, y_off + h))
                    photo  = ImageTk.PhotoImage(img)
                    canvas._bg_photo = photo
                    canvas.delete("bg_img")
                    canvas.create_image(0, 0, image=photo, anchor="nw", tags="bg_img")
                    canvas.lower("bg_img")
                except Exception:
                    pass

            def _throttled_draw(e=None):
                # Throttle: esperar 80ms antes de redibujar (reduce carga CPU)
                if canvas._resize_job:
                    try:
                        self.after_cancel(canvas._resize_job)
                    except Exception:
                        pass
                canvas._resize_job = self.after(80, _draw)

            canvas.bind("<Configure>", _throttled_draw)
            self.after(200, _draw)
        except Exception as e:
            log.warning(f"No se pudo aplicar fondo: {e}")

    # ── Construcción UI ──────────────────────────────────────────────────────
    def _build_ui(self):
        # Sidebar
        self._sidebar = tk.Frame(self, bg=C["bg_panel"], width=C["sidebar_w"])
        self._sidebar.pack(side="left", fill="y")
        self._sidebar.pack_propagate(False)
        self._build_sidebar()

        tk.Frame(self, bg=ACCENT, width=2).pack(side="left", fill="y")

        # Area principal
        self._main = tk.Frame(self, bg=BG_D)
        self._main.pack(side="left", fill="both", expand=True)

        # Header
        self._build_header()

        # Body
        body = tk.Frame(self._main, bg=BG_D)
        body.pack(fill="both", expand=True)

        # Contenido (centro)
        self._content = tk.Frame(body, bg=BG_D)
        self._content.pack(side="left", fill="both", expand=True)

        # Panel derecho
        self._build_right_panel(body)

        # Notificación
        self._notif = DNotification(self._content)

        self._build_sidebar_btns()
        self._show_page("jugar")

    # ── Header ───────────────────────────────────────────────────────────────
    # ── Personaliza estos valores ────────────────────────────────────────────
    SERVER_IP    = "TINKERCRAFT.NET"
    DISCORD_LINK = "discord.gg/tinkercraftnetwork"
    SERVER_MODES = [
        ("🎮", "SURVIVAL",   "#e91e8c"),
        ("⬡",  "ONEBLOCK",   "#7b2fff"),
        ("💀", "ANARQUICO",  "#ff1744"),
        ("🐾", "COBBLEMON",  "#00d4ff"),
        ("🏆", "PRACTICE",   "#f5c542"),
        ("⚔",  "FULL-PVP",   "#00e676"),
    ]

    def _build_header(self):
        hdr_outer = tk.Frame(self._main, bg=C["bg_header"])
        hdr_outer.pack(fill="x")

        # ── Contenedor del header con imagen de fondo ─────────────────────────
        # Usamos un Frame con un Label de imagen encima (igual que el logo en sidebar)
        # El canvas anterior nunca mostraba la imagen por un problema de timing.
        h_frame = tk.Frame(hdr_outer, bg=C["bg_header"], height=100)
        h_frame.pack(fill="x")
        h_frame.pack_propagate(False)

        # Imagen de fondo del header (si existe)
        self._hcanvas = h_frame  # compatibilidad con _update_header
        if self._bg_pil:
            try:
                from PIL import Image, ImageTk
                # Recortar la imagen al tamaño del header (ancho completo x 100px)
                bg = self._bg_pil.copy()
                # Escalar para cubrir 1100x100 manteniendo proporción
                target_w, target_h = 1100, 100
                ratio = max(target_w / bg.width, target_h / bg.height)
                new_w = max(1, int(bg.width  * ratio))
                new_h = max(1, int(bg.height * ratio))
                bg = bg.resize((new_w, new_h), Image.LANCZOS)
                x_off = (new_w - target_w) // 2
                y_off = (new_h - target_h) // 2
                bg = bg.crop((x_off, y_off, x_off + target_w, y_off + target_h))
                photo = ImageTk.PhotoImage(bg)
                bg_lbl = tk.Label(h_frame, image=photo, bg=C["bg_header"])
                bg_lbl.image = photo  # evitar garbage collection
                bg_lbl.place(x=0, y=0, relwidth=1, relheight=1)
                self._hcanvas = bg_lbl  # para _update_header
                log.info("✓ Fondo del header aplicado")
            except Exception as e:
                log.warning(f"Error aplicando fondo al header: {e}")

        # Status top-left (sobre la imagen)
        _status_bg = C["bg_header"]
        status_frame = tk.Frame(h_frame, bg=_status_bg)
        status_frame.place(x=8, y=6)
        self._hc_dot_lbl = tk.Label(status_frame, text="●", fg=TEXT3,
                                     bg=_status_bg, font=("Segoe UI", 8))
        self._hc_dot_lbl.pack(side="left")
        self._hc_txt_lbl = tk.Label(status_frame, text="Sin sesión", fg=TEXT3,
                                     bg=_status_bg, font=("Segoe UI", 8))
        self._hc_txt_lbl.pack(side="left", padx=(2, 0))
        # Crear atributos de compatibilidad (usados en _update_header)
        self._hc_dot = None
        self._hc_txt = None
        self._hc_title = None
        self._hc_sub   = None

        # Botón usuario top-right
        self._user_btn = tk.Button(h_frame,
            text="Iniciar Sesión",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9, "bold"), padx=10, pady=4,
            command=self._open_login)
        self._user_btn.place(relx=1.0, y=6, anchor="ne", x=-8)

        # ── Barra de modos (debajo del canvas) ───────────────────────────────
        modes_bar = tk.Frame(hdr_outer, bg=C["bg_deep"], height=36)
        modes_bar.pack(fill="x")
        modes_bar.pack_propagate(False)

        # Discord (izquierda)
        disc = tk.Button(modes_bar,
            text=f"  💬  {self.DISCORD_LINK}",
            bg="#5865F2", fg=TEXT1, activebackground="#4752C4",
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 8, "bold"), padx=8, pady=0,
            command=self._open_discord)
        disc.pack(side="left", padx=(8, 12), pady=5)

        # Botones de modos
        for icon, name, color in self.SERVER_MODES:
            btn = tk.Button(modes_bar,
                text=f" {icon} {name} ",
                bg=C["bg_deep"], fg=color,
                activebackground=color, activeforeground=TEXT1,
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI", 8, "bold"), padx=6, pady=0,
                highlightthickness=1, highlightbackground=color,
                command=lambda m=name: self._select_mode(m))
            btn.pack(side="left", padx=2, pady=5)
            btn.bind("<Enter>", lambda e, b=btn, c=color: b.config(bg=c, fg=TEXT1))
            btn.bind("<Leave>", lambda e, b=btn, c=color: b.config(bg=C["bg_deep"], fg=c))

        # IP + Copiar (derecha)
        ip_f = tk.Frame(modes_bar, bg=C["bg_deep"])
        ip_f.pack(side="right", padx=8, pady=5)
        tk.Label(ip_f, text="IP:", fg=TEXT3, bg=C["bg_deep"],
                 font=("Segoe UI", 8)).pack(side="left", padx=(0, 4))
        tk.Label(ip_f, text=self.SERVER_IP, fg=ACCENT, bg=C["bg_deep"],
                 font=("Courier New", 8, "bold"), cursor="hand2").pack(side="left")
        tk.Button(ip_f, text="Copiar",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 8, "bold"), padx=6, pady=1,
            command=self._copy_ip).pack(side="left", padx=(6, 0))

        self._update_header()
    def _on_header_resize(self, event=None):
        """Reposiciona elementos del header al cambiar tamaño."""
        pass  # Solo imagen de fondo, nada que reposicionar

    def _copy_ip(self):
        self.clipboard_clear()
        self.clipboard_append(self.SERVER_IP)
        self._notify(f"IP copiada: {self.SERVER_IP}", "success")

    def _open_discord(self):
        url = self.DISCORD_LINK
        if not url.startswith("http"):
            url = "https://" + url
        webbrowser.open(url)
        self._notify("Abriendo Discord...", "info")

    def _select_mode(self, mode: str):
        # Conectar al servidor con el modo seleccionado al lanzar
        mode_ips = {
            "SURVIVAL":  self.SERVER_IP,
            "ONEBLOCK":  self.SERVER_IP,
            "ANARQUICO": self.SERVER_IP,
            "PRACTICE":  self.SERVER_IP,
            "FULL-PVP":  self.SERVER_IP,
        }
        ip = mode_ips.get(mode, self.SERVER_IP)
        settings.set("server_address", ip)
        settings.set("server_port", 25565)
        self._notify(f"Modo {mode} seleccionado — lanza el juego para conectar", "info")

    def _update_header(self):
        if self._session and self._session.success:
            s   = self._session
            col = GREEN if not s.offline else YELLOW
            txt = "● Listo" if not s.offline else "● Offline"
            self._user_btn.config(text=f"⚡  {s.username}")
        else:
            col = TEXT3
            txt = "Sin sesión"
            self._user_btn.config(text="Iniciar Sesión")
        # Actualizar los labels de status (si existen)
        try:
            self._hc_dot_lbl.config(fg=col)
            self._hc_txt_lbl.config(text=txt, fg=col)
        except Exception:
            pass

    # ── Sidebar ───────────────────────────────────────────────────────────────
    def _build_sidebar(self):
        logo_frame = tk.Frame(self._sidebar, bg=C["bg_panel"])
        logo_frame.pack(fill="x", pady=(12, 4))
        # Intentar cargar logo.png o logo.ico
        import sys as _sys
        gui_dir  = os.path.dirname(os.path.abspath(__file__))
        root_dir = os.path.normpath(os.path.join(gui_dir, ".."))
        logo_loaded = False
        for base in ([_sys._MEIPASS] if hasattr(_sys, "_MEIPASS") else []) + [root_dir, gui_dir]:
            for fname in ("logo.png", "logo.ico"):
                path = os.path.join(base, fname)
                if os.path.exists(path):
                    try:
                        from PIL import Image, ImageTk
                        img = Image.open(path).convert("RGBA")
                        img.thumbnail((120, 80), Image.LANCZOS)
                        photo = ImageTk.PhotoImage(img)
                        lbl = tk.Label(logo_frame, image=photo, bg=C["bg_panel"])
                        lbl.image = photo  # evitar garbage collection
                        lbl.pack(pady=(4, 2))
                        logo_loaded = True
                        break
                    except Exception as e:
                        log.warning(f"Logo no cargado ({path}): {e}")
            if logo_loaded:
                break
        if not logo_loaded:
            tk.Label(logo_frame, text="TC", fg=ACCENT, bg=C["bg_panel"],
                     font=("Segoe UI", 22, "bold")).pack(pady=(8, 2))
        tk.Label(logo_frame, text="TINKERCRAFT", fg=TEXT1, bg=C["bg_panel"],
                 font=("Segoe UI", 9, "bold")).pack(pady=(0, 4))
        DSep(self._sidebar, color=BORDER2).pack(fill="x", padx=12, pady=6)

    def _build_sidebar_btns(self):
        for page_id, icon, label in NAV_ITEMS:
            btn = tk.Button(self._sidebar,
                text=f"  {icon}  {label}",
                bg=C["bg_panel"], fg=TEXT3,
                activebackground=BG_H, activeforeground=ACCENT,
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI",10,"bold"),
                anchor="w", padx=16, pady=12,
                command=lambda p=page_id: self._show_page(p))
            btn.pack(fill="x")
            self._nav_btns[page_id] = btn
        tk.Frame(self._sidebar, bg=C["bg_panel"]).pack(fill="both", expand=True)
        tk.Label(self._sidebar, text=f"v{LAUNCHER_VERSION}",
                 fg=TEXT3, bg=C["bg_panel"], font=("Segoe UI",8)).pack(pady=10)

    def _set_nav(self, pid: str):
        for p, b in self._nav_btns.items():
            if p == pid:
                b.config(bg=ACCENT, fg=TEXT1)
            else:
                b.config(bg=C["bg_panel"], fg=TEXT3)

    # ── Panel derecho ─────────────────────────────────────────────────────────
    def _build_right_panel(self, parent):
        panel = tk.Frame(parent, bg=C["bg_card"], width=200)
        panel.pack(side="right", fill="y")
        panel.pack_propagate(False)

        tk.Label(panel, text="INICIAR JUEGO",
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI",10,"bold")).pack(pady=(16,6), padx=12)
        DSep(panel, color=ACCENT).pack(fill="x", padx=12, pady=(0,10))

        self._rp_account = tk.Label(panel, text="Sin cuenta (Offline)",
            fg=TEXT3, bg=C["bg_card"], font=("Segoe UI",8), cursor="hand2")
        self._rp_account.pack(anchor="w", padx=12)
        self._rp_account.bind("<Button-1>", lambda e: self._open_login())

        self._rp_version = tk.Label(panel, text="Selecciona una versión",
            fg=TEXT3, bg=C["bg_card"], font=("Segoe UI",8))
        self._rp_version.pack(anchor="w", padx=12, pady=(3,0))

        self._rp_mods_lbl = tk.Label(panel, text="Sin perfil de mods",
            fg=TEXT3, bg=C["bg_card"], font=("Segoe UI",8))
        self._rp_mods_lbl.pack(anchor="w", padx=12, pady=(2,14))

        # Botón JUGAR con esquinas redondeadas usando Canvas
        btn_frame = tk.Frame(panel, bg=C["bg_card"])
        btn_frame.pack(fill="x", padx=14, pady=(0,14))

        self._play_canvas = tk.Canvas(btn_frame, height=44, bg=C["bg_card"],
                                       bd=0, highlightthickness=0, cursor="hand2")
        self._play_canvas.pack(fill="x")
        self._play_canvas.bind("<Configure>", self._draw_play_btn)
        self._play_canvas.bind("<Button-1>",  lambda e: self._handle_launch())
        self._play_canvas.bind("<Enter>",     lambda e: self._set_play_hover(True))
        self._play_canvas.bind("<Leave>",     lambda e: self._set_play_hover(False))
        self._play_hover = False
        self._play_active = True
        # Mantener referencia legacy para código que usa _play_btn.config(...)
        self._play_btn = self._play_canvas

        DSep(panel, color=BORDER2).pack(fill="x", padx=12, pady=(0,8))

        pf = tk.Frame(panel, bg=C["bg_card"])
        pf.pack(fill="x", padx=12)
        self._rp_bar = DProgressBar(pf, h=4)
        self._rp_bar.pack(fill="x")
        self._rp_lbl = tk.Label(pf, text="", fg=TEXT3, bg=C["bg_card"],
                                 font=("Segoe UI",8))
        self._rp_lbl.pack(anchor="w", pady=(3,0))

        DSep(panel, color=BORDER2).pack(fill="x", padx=12, pady=10)

        tk.Label(panel, text="RAM (GB)", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI",8,"bold")).pack(anchor="w", padx=12)
        ram_gb = max(1, settings.get("ram_mb", 4096) // 1024)
        self._ram_var = tk.IntVar(value=ram_gb)
        tk.Scale(panel, from_=1, to=16, orient="horizontal",
                 variable=self._ram_var,
                 bg=C["bg_card"], fg=TEXT1, troughcolor=BG_D,
                 highlightbackground=C["bg_card"],
                 activebackground=ACCENT, sliderrelief="flat",
                 font=("Segoe UI",8), bd=0,
                 command=self._on_ram).pack(fill="x", padx=12)
        self._ram_lbl = tk.Label(panel, text=f"{ram_gb} GB",
                                  fg=ACCENT, bg=C["bg_card"],
                                  font=("Segoe UI",10,"bold"))
        self._ram_lbl.pack(padx=12)
        self._update_rp()

    def _draw_play_btn(self, event=None):
        """Dibuja el botón JUGAR con esquinas redondeadas."""
        c = self._play_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 4 or h < 4:
            return
        r = 12  # radio de esquinas
        color = ACC2 if self._play_hover else ACCENT
        if not self._play_active:
            color = BG_D
        # Dibujar rectángulo redondeado
        c.create_arc(2, 2, 2+r*2, 2+r*2, start=90, extent=90, fill=color, outline=color)
        c.create_arc(w-2-r*2, 2, w-2, 2+r*2, start=0, extent=90, fill=color, outline=color)
        c.create_arc(2, h-2-r*2, 2+r*2, h-2, start=180, extent=90, fill=color, outline=color)
        c.create_arc(w-2-r*2, h-2-r*2, w-2, h-2, start=270, extent=90, fill=color, outline=color)
        c.create_rectangle(2+r, 2, w-2-r, h-2, fill=color, outline=color)
        c.create_rectangle(2, 2+r, w-2, h-2-r, fill=color, outline=color)
        # Texto
        txt_col = TEXT3 if not self._play_active else TEXT1
        lbl = getattr(self, "_play_label", "▶  JUGAR")
        c.create_text(w//2, h//2, text=lbl,
                      fill=txt_col, font=("Segoe UI", 12, "bold"), anchor="center")

    def _set_play_hover(self, hovered: bool):
        self._play_hover = hovered
        self._draw_play_btn()

    def _set_play_state(self, active: bool, text: str = "▶  JUGAR",
                        color: str = None, fg: str = None):
        """Reemplaza _play_btn.config() para el canvas."""
        self._play_active = active
        self._play_label  = text
        if color:
            self._play_canvas.configure(cursor="hand2" if active else "")
        self._draw_play_btn()

    def _on_ram(self, val):
        gb = int(val)
        self._ram_lbl.config(text=f"{gb} GB")
        settings.set("ram_mb", gb * 1024)

    def _update_rp(self):
        if self._session and self._session.success:
            s   = self._session
            col = GREEN if not s.offline else YELLOW
            suf = "(offline)" if s.offline else ""
            self._rp_account.config(text=f"⚡  {s.username} {suf}".strip(), fg=col)
        else:
            self._rp_account.config(text="Sin cuenta (Offline)", fg=TEXT3)
        if self._selected_version:
            self._rp_version.config(text=f"MC {self._selected_version.id}", fg=ACCENT)
        else:
            self._rp_version.config(text="Selecciona una versión", fg=TEXT3)
        ap = get_active_profile(self._profiles)
        if ap:
            n = len([m for m in ap.mods if not m.endswith(".disabled")])
            self._rp_mods_lbl.config(text=f"🧩 {ap.name} ({n} mods)", fg=CYAN)
        else:
            self._rp_mods_lbl.config(text="Sin perfil de mods", fg=TEXT3)

    def _set_prog(self, pct: int, msg: str):
        self._rp_bar.set_pct(pct)
        self._rp_lbl.config(text=msg)

    # ── Navegación de páginas ─────────────────────────────────────────────────
    def _show_page(self, pid: str):
        for w in self._content.winfo_children():
            if w is not self._notif:
                w.pack_forget()
        self._set_nav(pid)
        builders = {
            "jugar":   self._page_jugar,
            "mods":    self._page_mods,
            "cuenta":  self._page_cuenta,
            "config":  self._page_config,
            "consola": self._page_consola,
        }
        if pid not in self._pages:
            self._pages[pid] = builders[pid]()
        self._pages[pid].pack(fill="both", expand=True)
        # Cuenta y mods siempre se reconstruyen
        if pid in ("cuenta", "mods"):
            self._pages[pid].pack_forget()
            self._pages[pid] = builders[pid]()
            self._pages[pid].pack(fill="both", expand=True)

    # ── PÁGINA JUGAR ──────────────────────────────────────────────────────────
    def _page_jugar(self) -> tk.Frame:
        page = tk.Frame(self._content, bg=BG_D)

        # Barra filtros
        fb = tk.Frame(page, bg=C["bg_card"], height=44)
        fb.pack(fill="x"); fb.pack_propagate(False)
        tk.Label(fb, text="VERSIÓN DE MINECRAFT", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI",8,"bold")).pack(side="left", padx=(14,8))
        self._ver_search = tk.StringVar()
        tk.Entry(fb, textvariable=self._ver_search,
                 bg=BG_IN, fg=TEXT1, insertbackground=TEXT1,
                 relief="flat", bd=0, font=("Segoe UI",10),
                 highlightthickness=1, highlightbackground=BORDER2,
                 width=13).pack(side="left", ipady=4, pady=8)
        # Debounce: esperar 300ms tras dejar de escribir para filtrar
        self._search_job = None
        def _debounced_filter(*a):
            if self._search_job:
                try: self.after_cancel(self._search_job)
                except Exception: pass
            self._search_job = self.after(300, self._filter_versions)
        self._ver_search.trace_add("write", _debounced_filter)
        self._type_var = tk.StringVar(value="Release")
        for t in TYPE_FILTERS:
            tk.Radiobutton(fb, text=t, variable=self._type_var, value=t,
                           bg=C["bg_card"], fg=TEXT2,
                           selectcolor=BG_D, activebackground=C["bg_card"],
                           activeforeground=ACCENT, font=("Segoe UI",9),
                           cursor="hand2",
                           command=self._filter_versions).pack(side="left", padx=6)

        tk.Label(page, text="VERSIONES DISPONIBLES",
                 fg=TEXT3, bg=BG_D,
                 font=("Segoe UI",8,"bold")).pack(anchor="w", padx=14, pady=(10,4))


        tf = tk.Frame(page, bg=BG_D)
        tf.pack(fill="both", expand=True, padx=14, pady=(0,14))

        cols = ("version","tipo","fecha","estado")
        self._tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse",
                                   height=18)   # filas visibles fijas = menos memoria
        for cid, lbl, w in [("version","Versión",130),("tipo","Tipo",90),
                              ("fecha","Fecha",130),("estado","Estado",110)]:
            self._tree.heading(cid, text=lbl, anchor="w")
            self._tree.column(cid, width=w, anchor="w", minwidth=50)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.tag_configure("installed", foreground=GREEN)
        self._tree.tag_configure("release",   foreground=TEXT1)
        self._tree.tag_configure("snapshot",  foreground=YELLOW)
        self._tree.tag_configure("old_beta",  foreground=CYAN)
        self._tree.tag_configure("old_alpha", foreground=PURPLE)
        self._tree.tag_configure("altrow",    background=C["bg_row_alt"])
        self._tree.bind("<<TreeviewSelect>>", self._on_ver_select)
        self._tree.bind("<Double-1>", lambda e: self._handle_launch())
        sb.pack(side="right", fill="y")
        self._tree.pack(side="left", fill="both", expand=True)
        if self._versions:
            self._populate_tree(self._versions)
        return page

    def _populate_tree(self, versions):
        if not hasattr(self,"_tree"): return
        for item in self._tree.get_children(): self._tree.delete(item)
        for i, v in enumerate(versions):
            inst = v.is_installed()
            tags = (["installed"] if inst else [v.type])
            if i%2==1: tags.append("altrow")
            fecha = v.release_time[:10] if v.release_time else ""
            self._tree.insert("","end", iid=v.id,
                values=(v.id, v.type_label, fecha,
                        "✓ Instalado" if inst else "No instalado"),
                tags=tags)
        if self._selected_version:
            try:
                self._tree.selection_set(self._selected_version.id)
                self._tree.see(self._selected_version.id)
            except Exception: pass

    def _filter_versions(self):
        if not self._versions: return
        q = self._ver_search.get().lower().strip()
        ft = self._type_var.get()
        tmap = {"Release":"release","Snapshot":"snapshot","Beta":"old_beta","Alpha":"old_alpha"}
        res = [v for v in self._versions
               if (ft=="Todos" or v.type==tmap.get(ft,""))
               and (not q or q in v.id.lower())]
        self._populate_tree(res)

    def _on_ver_select(self, e=None):
        sel = self._tree.selection()
        if not sel: return
        vid = sel[0]
        for v in self._versions:
            if v.id == vid:
                self._selected_version = v; break
        # Guardar versión para la próxima sesión
        settings.set("last_version", vid)
        self._update_rp()
        threading.Thread(target=self._java_check_thread, daemon=True).start()

    def _java_check_thread(self):
        if not self._selected_version: return
        jp, jk = get_java_for_mc(self._selected_version.id)
        needed = {"java8":"Java 8","java17":"Java 17","java21":"Java 21"}[jk]
        if jp:
            ver = _get_java_version(jp)
            vs  = f"Java {ver[0]}" if ver else needed
            self.after(0, lambda: self._set_prog(0, f"☕ {vs} compatible detectado"))
        else:
            self.after(0, lambda: self._set_prog(0, f"☕ {needed} no encontrado — se instalará"))

    # ── PÁGINA MODS ────────────────────────────────────────────────────────────
    def _page_mods(self) -> tk.Frame:
        page = tk.Frame(self._content, bg=BG_D)

        # ── Tabs: Perfiles | Buscar Mods ──────────────────────────────────────
        tab_bar = tk.Frame(page, bg=C["bg_card"], height=44)
        tab_bar.pack(fill="x")
        tab_bar.pack_propagate(False)

        self._mods_tab = tk.StringVar(value="perfiles")

        self._mods_tab_perfiles_btn = tk.Button(tab_bar,
            text="  📁  Perfiles y Carpetas  ",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9, "bold"), padx=0, pady=0,
            command=lambda: self._switch_mods_tab("perfiles"))
        self._mods_tab_perfiles_btn.pack(side="left", fill="y", padx=(6,0))

        self._mods_tab_buscar_btn = tk.Button(tab_bar,
            text="  🔍  Buscar Mods (Modrinth)  ",
            bg=C["bg_card"], fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=0, pady=0,
            command=lambda: self._switch_mods_tab("buscar"))
        self._mods_tab_buscar_btn.pack(side="left", fill="y")

        self._mods_tab_packs_btn = tk.Button(tab_bar,
            text="  📦  Packs del Servidor  ",
            bg=C["bg_card"], fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=0, pady=0,
            command=lambda: self._switch_mods_tab("packs"))
        self._mods_tab_packs_btn.pack(side="left", fill="y")

        self._mods_tab_instalados_btn = tk.Button(tab_bar,
            text="  ✅  Mods en Juego  ",
            bg=C["bg_card"], fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=0, pady=0,
            command=lambda: self._switch_mods_tab("instalados"))
        self._mods_tab_instalados_btn.pack(side="left", fill="y")

        # Contenedor de sub-páginas
        self._mods_sub = tk.Frame(page, bg=BG_D)
        self._mods_sub.pack(fill="both", expand=True)

        # Sub-página: Perfiles
        self._mods_perfiles_frame = self._build_mods_perfiles(self._mods_sub)
        # Sub-páginas lazy
        self._mods_buscar_frame      = None
        self._mods_packs_frame       = None
        self._mods_instalados_frame  = None

        self._switch_mods_tab("perfiles")
        return page

    def _switch_mods_tab(self, tab: str):
        self._mods_tab.set(tab)
        # Ocultar todo
        self._mods_perfiles_frame.pack_forget()
        if self._mods_buscar_frame:     self._mods_buscar_frame.pack_forget()
        if self._mods_packs_frame:      self._mods_packs_frame.pack_forget()
        if self._mods_instalados_frame: self._mods_instalados_frame.pack_forget()

        # Actualizar botones
        btns = {
            "perfiles":   self._mods_tab_perfiles_btn,
            "buscar":     self._mods_tab_buscar_btn,
            "packs":      self._mods_tab_packs_btn,
            "instalados": self._mods_tab_instalados_btn,
        }
        for name, btn in btns.items():
            if name == tab:
                btn.config(bg=ACCENT, fg=TEXT1, font=("Segoe UI",9,"bold"))
            else:
                btn.config(bg=C["bg_card"], fg=TEXT2, font=("Segoe UI",9))

        if tab == "perfiles":
            self._mods_perfiles_frame.pack(fill="both", expand=True)

        elif tab == "buscar":
            if self._mods_buscar_frame is None:
                mc_ver = self._selected_version.id if self._selected_version else ""
                self._mods_buscar_frame = ModBrowserPage(
                    self._mods_sub,
                    profiles=self._profiles,
                    on_profiles_changed=self._on_profiles_changed_from_browser,
                    selected_mc_version=mc_ver,
                    on_notify=self._notify,
                )
            self._mods_buscar_frame.set_profiles(self._profiles)
            if self._selected_version:
                self._mods_buscar_frame.set_mc_version(self._selected_version.id)
            self._mods_buscar_frame.pack(fill="both", expand=True)

        elif tab == "packs":
            if self._mods_packs_frame is None:
                self._mods_packs_frame = self._build_packs_page(self._mods_sub)
            self._mods_packs_frame.pack(fill="both", expand=True)
            self._refresh_packs_list()

        elif tab == "instalados":
            # Siempre reconstruir para mostrar estado actual
            if self._mods_instalados_frame:
                self._mods_instalados_frame.destroy()
            self._mods_instalados_frame = self._build_mods_instalados(self._mods_sub)
            self._mods_instalados_frame.pack(fill="both", expand=True)

    def _on_profiles_changed_from_browser(self):
        """Llamado cuando el buscador descarga un mod a un perfil."""
        save_profiles(self._profiles)
        self._update_rp()
        # Reconstruir lista de perfiles
        if hasattr(self, "_prof_list"):
            self._render_prof_list()

    def _build_mods_perfiles(self, parent) -> tk.Frame:
        """Construye la sub-página de perfiles (antes _page_mods)."""
        page = tk.Frame(parent, bg=BG_D)

        tb = tk.Frame(page, bg=C["bg_card"], height=44)
        tb.pack(fill="x")
        tb.pack_propagate(False)
        tk.Label(tb, text="📁  PERFILES DE MODS",
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=14)
        tk.Button(tb, text="+ Nuevo perfil",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9, "bold"), padx=12, pady=6,
            command=lambda: self._new_profile(page)).pack(side="right", padx=10, pady=8)

        body = tk.Frame(page, bg=BG_D)
        body.pack(fill="both", expand=True)

        pf = tk.Frame(body, bg=C["bg_card"], width=230)
        pf.pack(side="left", fill="y")
        pf.pack_propagate(False)
        tk.Label(pf, text="PERFILES", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        self._prof_list = tk.Frame(pf, bg=C["bg_card"])
        self._prof_list.pack(fill="both", expand=True, padx=6)

        tk.Frame(body, bg=BORDER2, width=1).pack(side="left", fill="y")

        self._mod_detail = tk.Frame(body, bg=BG_D)
        self._mod_detail.pack(side="left", fill="both", expand=True)

        self._render_prof_list()

        ap = get_active_profile(self._profiles)
        if ap:
            self._show_prof_detail(ap)

        return page


    # ── Métodos de perfiles de mods ───────────────────────────────────────────
    def _render_prof_list(self):
        """Renderiza la lista de perfiles en el panel izquierdo."""
        if not hasattr(self, "_prof_list") or not self._prof_list.winfo_exists():
            return
        for w in self._prof_list.winfo_children():
            w.destroy()
        active = get_active_profile(self._profiles)
        for prof in self._profiles:
            is_active = active and active.name == prof.name
            color = getattr(prof, "color", ACCENT)
            bg = BG_H if is_active else C["bg_card"]
            fg = color if is_active else TEXT2
            row = tk.Frame(self._prof_list, bg=bg, cursor="hand2")
            row.pack(fill="x", pady=1)
            tk.Label(row, text="●", fg=color, bg=bg,
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=(6, 2), pady=6)
            n_mods = len([m for m in prof.mods if not m.endswith(".disabled")])
            tk.Label(row, text=f"{prof.name}  ({n_mods})",
                     fg=fg, bg=bg,
                     font=("Segoe UI", 9, "bold" if is_active else "normal"),
                     anchor="w").pack(side="left", fill="x", expand=True, pady=6)
            row.bind("<Button-1>", lambda e, p=prof: self._select_profile(p))
            for child in row.winfo_children():
                child.bind("<Button-1>", lambda e, p=prof: self._select_profile(p))

    def _select_profile(self, prof):
        """Activa un perfil y muestra su detalle."""
        set_active_profile(self._profiles, prof)
        save_profiles(self._profiles)
        self._update_rp()
        self._render_prof_list()
        self._show_prof_detail(prof)

    def _show_prof_detail(self, prof):
        """Muestra el detalle de mods de un perfil."""
        if not hasattr(self, "_mod_detail") or not self._mod_detail.winfo_exists():
            return
        for w in self._mod_detail.winfo_children():
            w.destroy()

        color = getattr(prof, "color", ACCENT)

        # Cabecera
        hdr = tk.Frame(self._mod_detail, bg=BG_D)
        hdr.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(hdr, text=f"● {prof.name}", fg=color, bg=BG_D,
                 font=("Segoe UI", 13, "bold")).pack(side="left")
        if prof.description:
            tk.Label(hdr, text=f"  {prof.description}", fg=TEXT3, bg=BG_D,
                     font=("Segoe UI", 9)).pack(side="left", padx=(8, 0))

        # Botones de acción
        acts = tk.Frame(self._mod_detail, bg=BG_D)
        acts.pack(fill="x", padx=14, pady=(0, 8))
        tk.Button(acts, text="+ Agregar mods",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9, "bold"), padx=10, pady=5,
            command=lambda: self._add_mods_to(prof)).pack(side="left", padx=(0, 6))

        # Calcular si todos los mods del perfil están activos
        all_enabled  = all(not m.endswith(".disabled") for m in prof.mods) if prof.mods else True
        all_disabled = all(m.endswith(".disabled") for m in prof.mods) if prof.mods else False
        toggle_all_text = "⏸ Desactivar todos" if all_enabled else "▶ Activar todos"
        toggle_all_bg   = BG_D if all_enabled else GREEN

        def _toggle_all_mods(p=prof):
            currently_all_on = all(not m.endswith(".disabled") for m in p.mods)
            for mod_file in list(p.mods):
                if currently_all_on and not mod_file.endswith(".disabled"):
                    toggle_mod_in_profile(p, mod_file)
                elif not currently_all_on and mod_file.endswith(".disabled"):
                    toggle_mod_in_profile(p, mod_file)
            save_profiles(self._profiles)
            self._render_prof_list()
            self._show_prof_detail(p)
            n = len([m for m in p.mods if not m.endswith(".disabled")])
            self._notify(f"Perfil '{p.name}': {n} mods activos", "info")

        tk.Button(acts, text=toggle_all_text,
            bg=toggle_all_bg, fg=TEXT2 if all_enabled else "#000",
            activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=10, pady=5,
            highlightthickness=1, highlightbackground=BORDER2,
            command=_toggle_all_mods).pack(side="left", padx=(0, 6))

        tk.Button(acts, text="🗑 Eliminar perfil",
            bg="#1a0505", fg=RED, activebackground="#2a0d0d",
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=10, pady=5,
            highlightthickness=1, highlightbackground="#3a1010",
            command=lambda: self._delete_profile(prof)).pack(side="left")

        DSep(self._mod_detail, color=BORDER2).pack(fill="x", padx=14, pady=(0, 6))

        # Lista de mods
        if not prof.mods:
            tk.Label(self._mod_detail,
                     text="No hay mods en este perfil.\nUsa '+ Agregar mods' para añadir archivos .jar",
                     fg=TEXT3, bg=BG_D, font=("Segoe UI", 10), justify="center").pack(pady=30)
            return

        outer, inner, _ = scrollable_frame(self._mod_detail, bg=BG_D)
        outer.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        for mod_file in list(prof.mods):
            disabled = mod_file.endswith(".disabled")
            info = get_mod_info(mod_file)
            display = info.get("name", os.path.basename(mod_file).replace(".disabled", ""))

            row = tk.Frame(inner, bg=C["bg_card"])
            row.pack(fill="x", pady=2)

            fg_col = TEXT3 if disabled else TEXT1
            tk.Label(row, text=display, fg=fg_col, bg=C["bg_card"],
                     font=("Segoe UI", 9), anchor="w").pack(side="left", padx=10, pady=6,
                                                              fill="x", expand=True)
            # Toggle activar/desactivar
            tog_text = "Activar" if disabled else "Desactivar"
            tk.Button(row, text=tog_text,
                bg=BG_D, fg=TEXT2, activebackground=BG_H,
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI", 8), padx=8, pady=4,
                command=lambda m=mod_file, p=prof: self._toggle_mod(p, m)).pack(
                    side="right", padx=(0, 4), pady=4)
            # Eliminar mod
            tk.Button(row, text="✕",
                bg=BG_D, fg=RED, activebackground="#2a0d0d",
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI", 9, "bold"), padx=6, pady=4,
                command=lambda m=mod_file, p=prof: self._remove_mod(p, m)).pack(
                    side="right", padx=(0, 2), pady=4)

    def _new_profile(self, parent_page=None):
        """Abre el diálogo para crear un nuevo perfil."""
        dlg = NewProfileDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            r = dlg.result
            # create_profile con lista como primer arg lo agrega automáticamente
            prof = create_profile(
                self._profiles,
                name=r["name"],
                mc_version=r.get("mc_version", ""),
                description=r.get("description", ""),
                color=r.get("color", ACCENT),
            )
            # Guardar loader preference en el perfil
            prof.loader = r.get("loader", "auto")
            set_active_profile(self._profiles, prof)
            save_profiles(self._profiles)
            self._update_rp()
            self._render_prof_list()
            self._show_prof_detail(prof)
            self._notify(f"Perfil '{prof.name}' creado", "success")

    def _delete_profile(self, prof):
        """Elimina un perfil tras confirmación."""
        if not messagebox.askyesno("Eliminar perfil",
                                   f"¿Eliminar el perfil '{prof.name}'?\nEsta acción no se puede deshacer.",
                                   parent=self):
            return
        delete_profile(prof)
        self._profiles.remove(prof)
        save_profiles(self._profiles)
        self._update_rp()
        self._render_prof_list()
        # Limpiar detalle
        if hasattr(self, "_mod_detail") and self._mod_detail.winfo_exists():
            for w in self._mod_detail.winfo_children():
                w.destroy()
            ap = get_active_profile(self._profiles)
            if ap:
                self._show_prof_detail(ap)
        self._notify(f"Perfil '{prof.name}' eliminado", "info")

    def _add_mods_to(self, prof):
        """Abre el selector de archivos para agregar mods al perfil."""
        paths = filedialog.askopenfilenames(
            title="Seleccionar mods (.jar)",
            filetypes=[("Mod JAR", "*.jar"), ("Todos", "*.*")],
            parent=self,
        )
        if not paths:
            return
        import shutil as _sh
        os.makedirs(prof.folder, exist_ok=True)
        added = 0
        for src in paths:
            try:
                fname = os.path.basename(src)
                dst   = os.path.join(prof.folder, fname)
                if os.path.exists(dst):
                    base, ext = os.path.splitext(fname)
                    dst = os.path.join(prof.folder, f"{base}_copy{ext}")
                _sh.copy2(src, dst)
                added += 1
            except Exception as e:
                log.error(f"Error copiando mod: {e}")
        save_profiles(self._profiles)
        self._render_prof_list()
        self._show_prof_detail(prof)
        self._notify(f"{added} mod(s) agregado(s) a '{prof.name}'", "success")

    def _toggle_mod(self, prof, mod_file):
        """Activa o desactiva un mod del perfil."""
        toggle_mod_in_profile(prof, mod_file)
        save_profiles(self._profiles)
        self._render_prof_list()
        self._show_prof_detail(prof)

    def _remove_mod(self, prof, mod_file):
        """Elimina un mod del perfil."""
        remove_mod_from_profile(prof, mod_file)
        save_profiles(self._profiles)
        self._render_prof_list()
        self._show_prof_detail(prof)
        self._notify("Mod eliminado del perfil", "info")

    def _build_packs_page(self, parent) -> tk.Frame:
        """Página de packs del servidor — descargables con un clic."""
        page = tk.Frame(parent, bg=BG_D)

        # Header
        hdr = tk.Frame(page, bg=C["bg_card"], height=44)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="📦  PACKS DEL SERVIDOR",
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI",10,"bold")).pack(side="left", padx=14)
        tk.Button(hdr, text="↻ Actualizar",
            bg=BG_D, fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI",8), padx=8, pady=4,
            command=self._refresh_packs_list).pack(side="right", padx=10, pady=8)

        # Info
        info = tk.Label(page,
            text="Packs de mods oficiales del servidor. Instálalos con un clic para jugar con los mods correctos.",
            fg=TEXT3, bg=BG_D, font=("Segoe UI",9), justify="left")
        info.pack(anchor="w", padx=16, pady=(10,4))

        DSep(page, color=BORDER2).pack(fill="x", padx=16, pady=(0,8))

        # Lista de packs
        self._packs_list_frame = tk.Frame(page, bg=BG_D)
        self._packs_list_frame.pack(fill="both", expand=True, padx=16)

        return page

    def _refresh_packs_list(self):
        """Carga y muestra los packs del servidor."""
        if not hasattr(self, "_packs_list_frame"):
            return
        for w in self._packs_list_frame.winfo_children():
            w.destroy()

        loading = tk.Label(self._packs_list_frame,
            text="🔄 Cargando packs del servidor...",
            fg=TEXT3, bg=BG_D, font=("Segoe UI",10))
        loading.pack(pady=30)

        if not HAS_MODPACKS:
            loading.config(
                text="⚠ Módulo de packs no disponible.\n\nAsegúrate de que core/modpacks.py existe\ny que MODPACKS_URL apunta a tu JSON.",
                fg=YELLOW, justify="center")
            return

        def _done(packs, error):
            if not self.winfo_exists():
                return
            self.after(0, lambda: self._show_packs(packs, error))

        fetch_packs_async(_done)

    def _show_packs(self, packs, error):
        """Muestra los packs en la UI."""
        if not hasattr(self, "_packs_list_frame") or not self._packs_list_frame.winfo_exists():
            return
        for w in self._packs_list_frame.winfo_children():
            w.destroy()

        if error and not packs:
            # Mostrar error real — nunca instrucciones si hay URL configurada
            tk.Label(self._packs_list_frame,
                text=f"⚠ Error al cargar packs:\n{error}\n\nVerifica que el archivo packs.json existe en:\nhttps://raw.githubusercontent.com/DanteAlighieri10/Tinker-modpacks/main/packs.json",
                fg=YELLOW, bg=BG_D, font=("Segoe UI",9),
                justify="center", wraplength=600).pack(pady=20)
            tk.Button(self._packs_list_frame, text="↻ Reintentar",
                bg=ACCENT, fg=TEXT1, relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI",9,"bold"), padx=12, pady=6,
                command=lambda: self._refresh_packs_list()).pack(pady=8)
            return

        if not packs:
            tk.Label(self._packs_list_frame,
                text="No hay packs disponibles en este momento.",
                fg=TEXT3, bg=BG_D, font=("Segoe UI",10)).pack(pady=30)
            return

        outer, inner, _ = scrollable_frame(self._packs_list_frame, bg=BG_D)
        outer.pack(fill="both", expand=True)

        for pack in packs:
            self._pack_card(inner, pack)

    def _show_packs_setup_guide(self):
        """Muestra guía de configuración cuando no hay packs todavía."""
        f = self._packs_list_frame
        tk.Label(f, text="📦  Configura tus packs del servidor",
                 fg=ACCENT, bg=BG_D, font=("Segoe UI",13,"bold")).pack(pady=(20,8))

        guide = (
            "Para publicar packs de mods para todos los jugadores:\n\n"
            "1. Crea un repositorio en GitHub (ej: tu-usuario/tinker-modpacks)\n\n"
            "2. Sube un archivo packs.json con este formato:\n"
            "[\n"
            '  {\n'
            '    "id": "survival-v1",\n'
            '    "name": "Survival Pack v1",\n'
            '    "description": "Mods del servidor Survival",\n'
            '    "mc_version": "1.20.4",\n'
            '    "loader": "fabric",\n'
            '    "version": "1.0.0",\n'
            '    "author": "TinkerAdmin",\n'
            '    "mods": [\n'
            '      {"name":"Sodium","filename":"sodium.jar","url":"URL_DIRECTA","size_mb":1.2}\n'
            "    ]\n"
            "  }\n"
            "]\n\n"
            "3. Actualiza MODPACKS_URL en core/config.py con la URL raw de tu packs.json\n\n"
            "   Ejemplo:\n"
            "   MODPACKS_URL = \"https://raw.githubusercontent.com/tu-usuario/tinker-modpacks/main/packs.json\""
        )
        tk.Label(f, text=guide,
                 fg=TEXT2, bg=BG_D, font=("Courier New",8),
                 justify="left", anchor="w",
                 wraplength=600).pack(padx=20, pady=(0,20))

    def _pack_card(self, parent, pack):
        """Tarjeta visual de un pack."""
        color = getattr(pack, "color", ACCENT)
        card = tk.Frame(parent, bg=C["bg_card"],
                        highlightthickness=1, highlightbackground=BORDER2)
        card.pack(fill="x", pady=4)
        inner = tk.Frame(card, bg=C["bg_card"])
        inner.pack(fill="x", padx=16, pady=12)

        # Izquierda: info
        left = tk.Frame(inner, bg=C["bg_card"])
        left.pack(side="left", fill="x", expand=True)

        tk.Label(left, text=f"● {pack.name}",
                 fg=color, bg=C["bg_card"],
                 font=("Segoe UI",11,"bold")).pack(anchor="w")
        tk.Label(left, text=f"por {pack.author}  ·  MC {pack.mc_version}  ·  {pack.loader}  ·  v{pack.version}",
                 fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI",8)).pack(anchor="w", pady=(2,0))
        tk.Label(left, text=pack.description,
                 fg=TEXT2, bg=C["bg_card"],
                 font=("Segoe UI",9)).pack(anchor="w", pady=(3,0))
        tk.Label(left, text=f"{pack.mod_count} mods  ·  ~{pack.size_str}",
                 fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI",8)).pack(anchor="w", pady=(2,0))

        # Derecha: botones + progreso
        right = tk.Frame(inner, bg=C["bg_card"])
        right.pack(side="right")

        installed = HAS_MODPACKS and is_pack_installed(pack)
        btn_text  = "✓ Instalado" if installed else "⬇  Instalar"
        btn_bg    = BG_D if installed else ACCENT
        btn_fg    = GREEN if installed else TEXT1

        dl_btn = tk.Button(right, text=btn_text,
            bg=btn_bg, fg=btn_fg, activebackground=ACC2, activeforeground=TEXT1,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI",10,"bold"), padx=14, pady=8,
            command=lambda p=pack, b=None: self._install_pack(p, card))
        dl_btn.pack()
        card._dl_btn = dl_btn

        # Barra de progreso
        prog = DProgressBar(card, h=3)
        prog.pack(fill="x", padx=16, pady=(0,4))
        prog.pack_forget()
        card._prog = prog

        prog_lbl = tk.Label(card, text="", fg=TEXT3, bg=C["bg_card"],
                            font=("Segoe UI",8))
        prog_lbl.pack(anchor="w", padx=16)
        prog_lbl.pack_forget()
        card._prog_lbl = prog_lbl

    def _install_pack(self, pack, card):
        """Instala un pack de mods."""
        if not HAS_MODPACKS:
            self._notify("Módulo de packs no disponible", "warn")
            return

        card._dl_btn.config(state="disabled", text="Descargando...", bg=BG_D, fg=TEXT3)
        card._prog.pack(fill="x", padx=16, pady=(0,2))
        card._prog_lbl.pack(anchor="w", padx=16)

        def _progress(pct, msg):
            if card.winfo_exists():
                self.after(0, lambda: (card._prog.set_pct(pct), card._prog_lbl.config(text=msg)))

        def _done(ok, msg):
            if not card.winfo_exists():
                return
            def _update():
                card._prog_lbl.pack_forget()
                if ok:
                    card._prog.set(1)
                    card._dl_btn.config(state="normal", text="✓ Instalado",
                                        bg=BG_D, fg=GREEN)
                    self._notify(f"✓ {pack.name} instalado en mods/", "success")
                else:
                    card._prog.set(0)
                    card._prog.pack_forget()
                    card._dl_btn.config(state="normal", text="⬇  Instalar",
                                        bg=ACCENT, fg=TEXT1)
                    self._notify(f"Error: {msg}", "error")
            self.after(0, _update)

        install_pack(pack, progress_cb=_progress, done_cb=_done)

    def _build_mods_instalados(self, parent) -> tk.Frame:
        """Muestra los mods que están actualmente en la carpeta mods/ de Minecraft."""
        from core.mods_manager import MC_MODS_DIR
        page = tk.Frame(parent, bg=BG_D)

        # Cabecera
        tb = tk.Frame(page, bg=C["bg_card"], height=44)
        tb.pack(fill="x")
        tb.pack_propagate(False)
        tk.Label(tb, text="✅  MODS EN JUEGO",
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=14)
        tk.Button(tb, text="🔄 Actualizar",
            bg=BG_D, fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=10, pady=6,
            command=lambda: self._switch_mods_tab("instalados")).pack(side="right", padx=10, pady=8)
        tk.Button(tb, text="📁 Abrir carpeta mods/",
            bg=BG_D, fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), padx=10, pady=6,
            command=lambda: self._open_folder(MC_MODS_DIR)).pack(side="right", padx=(0, 4), pady=8)

        # Perfil activo
        ap = get_active_profile(self._profiles)
        info_frame = tk.Frame(page, bg=BG_D)
        info_frame.pack(fill="x", padx=16, pady=(10, 4))
        if ap:
            n_active = len([m for m in ap.mods if not m.endswith(".disabled")])
            tk.Label(info_frame,
                     text=f"Perfil activo: {ap.name}  •  {n_active} mods habilitados",
                     fg=ACCENT, bg=BG_D, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        else:
            tk.Label(info_frame,
                     text="Sin perfil activo — los mods en mods/ son los que estaban antes",
                     fg=YELLOW, bg=BG_D, font=("Segoe UI", 9)).pack(anchor="w")

        # Leer mods actuales en .minecraft/mods/
        mods_en_juego = []
        if os.path.isdir(MC_MODS_DIR):
            mods_en_juego = sorted([
                f for f in os.listdir(MC_MODS_DIR)
                if f.lower().endswith((".jar", ".zip", ".disabled"))
            ])

        tk.Label(page,
                 text=f"📂 {MC_MODS_DIR}  •  {len(mods_en_juego)} archivo(s)",
                 fg=TEXT3, bg=BG_D, font=("Segoe UI", 8)).pack(anchor="w", padx=16, pady=(0, 6))

        DSep(page, color=BORDER2).pack(fill="x", padx=16)

        if not mods_en_juego:
            tk.Label(page,
                     text="No hay mods en la carpeta mods/ de Minecraft.\n\nSelecciona un perfil y lanza el juego para aplicarlos.",
                     fg=TEXT3, bg=BG_D, font=("Segoe UI", 10), justify="center").pack(pady=40)
            return page

        outer, inner, _ = scrollable_frame(page, bg=BG_D)
        outer.pack(fill="both", expand=True, padx=16, pady=8)

        for fname in mods_en_juego:
            disabled = fname.endswith(".disabled")
            row = tk.Frame(inner, bg=C["bg_card"])
            row.pack(fill="x", pady=2)

            # Indicador de estado
            dot_color = GREEN if not disabled else TEXT3
            tk.Label(row, text="●", fg=dot_color, bg=C["bg_card"],
                     font=("Segoe UI", 9)).pack(side="left", padx=(10, 4), pady=8)

            # Nombre del mod
            display = fname.replace(".disabled", "")
            tk.Label(row, text=display,
                     fg=TEXT2 if disabled else TEXT1,
                     bg=C["bg_card"], font=("Segoe UI", 9), anchor="w").pack(
                         side="left", fill="x", expand=True, pady=8)

            # Estado
            estado = "DESACTIVADO" if disabled else "ACTIVO"
            color  = TEXT3 if disabled else GREEN
            tk.Label(row, text=estado, fg=color, bg=C["bg_card"],
                     font=("Segoe UI", 8, "bold"), padx=10).pack(side="right", pady=8)

        return page

    def _open_folder(self, path: str):
        """Abre una carpeta en el explorador de archivos."""
        os.makedirs(path, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    def _page_cuenta(self) -> tk.Frame:
        page = tk.Frame(self._content, bg=BG_D)
        tk.Label(page, text="CUENTA", fg=ACCENT, bg=BG_D,
                 font=("Segoe UI",14,"bold")).pack(anchor="w", padx=24, pady=(20,4))
        DSep(page, color=BORDER2).pack(fill="x", padx=24, pady=(0,16))

        card = DCard(page, bg=C["bg_card"])
        card.pack(fill="x", padx=24)
        inner = tk.Frame(card, bg=C["bg_card"])
        inner.pack(fill="x", padx=20, pady=20)

        av = tk.Canvas(inner, width=70, height=70, bg=C["bg_card"],
                       bd=0, highlightthickness=0)
        av.pack(side="left", padx=(0,20))
        s = self._session

        if s and s.success:
            av.create_oval(2,2,68,68, fill=ACCENT, outline=ACC2, width=2)
            av.create_text(35,35, text=s.username[:2].upper(),
                           fill="white", font=("Segoe UI",18,"bold"))
            col = tk.Frame(inner, bg=C["bg_card"])
            col.pack(side="left", fill="x", expand=True)
            tk.Label(col, text=s.username, fg=TEXT1, bg=C["bg_card"],
                     font=("Segoe UI",16,"bold")).pack(anchor="w")
            tk.Label(col, text=f"UUID: {s.uuid}", fg=TEXT3, bg=C["bg_card"],
                     font=("Courier New",8)).pack(anchor="w", pady=(2,4))
            mc = YELLOW if s.offline else GREEN
            mt = "Modo Offline" if s.offline else "✓ Cuenta Premium Microsoft"
            tk.Label(col, text=mt, fg=mc, bg=C["bg_card"],
                     font=("Segoe UI",9,"bold")).pack(anchor="w")
            bc = tk.Frame(inner, bg=C["bg_card"])
            bc.pack(side="right")
            tk.Button(bc, text="Cambiar cuenta",
                bg=BG_D, fg=TEXT2, activebackground=BG_H,
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI",9), padx=12, pady=7,
                highlightthickness=1, highlightbackground=BORDER2,
                command=self._open_login).pack(fill="x", pady=(0,6))
            tk.Button(bc, text="Cerrar sesión",
                bg="#1a0505", fg=RED, activebackground="#2a0d0d",
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI",9), padx=12, pady=7,
                highlightthickness=1, highlightbackground="#3a1010",
                command=self._do_logout).pack(fill="x")
        else:
            av.create_oval(2,2,68,68, fill=BG_D, outline=BORDER2, width=2)
            av.create_text(35,35, text="?", fill=TEXT3, font=("Segoe UI",22,"bold"))
            col = tk.Frame(inner, bg=C["bg_card"])
            col.pack(side="left", fill="x", expand=True)
            tk.Label(col, text="Sin sesión", fg=TEXT2, bg=C["bg_card"],
                     font=("Segoe UI",14,"bold")).pack(anchor="w")
            tk.Label(col, text="Inicia sesión con Microsoft para cuentas premium",
                     fg=TEXT3, bg=C["bg_card"],
                     font=("Segoe UI",9)).pack(anchor="w", pady=(4,10))
            tk.Button(col, text="  Iniciar sesión con Microsoft  ",
                bg=ACCENT, fg=TEXT1, activebackground=ACC2,
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI",10,"bold"), padx=0, pady=10,
                command=self._open_login).pack(anchor="w")
        return page

    # ── PÁGINA CONFIG ─────────────────────────────────────────────────────────
    def _page_config(self) -> tk.Frame:
        page = tk.Frame(self._content, bg=BG_D)
        tk.Label(page, text="CONFIGURACIÓN", fg=ACCENT, bg=BG_D,
                 font=("Segoe UI",14,"bold")).pack(anchor="w", padx=24, pady=(20,4))
        DSep(page, color=BORDER2).pack(fill="x", padx=24, pady=(0,16))

        outer, inner, _ = scrollable_frame(page, bg=BG_D)
        outer.pack(fill="both", expand=True, padx=24, pady=(0,16))

        def row(name, desc, wfn):
            f = tk.Frame(inner, bg=BG_D); f.pack(fill="x", pady=8)
            l = tk.Frame(f, bg=BG_D); l.pack(side="left", fill="x", expand=True)
            tk.Label(l, text=name, fg=TEXT1, bg=BG_D, font=("Segoe UI",10)).pack(anchor="w")
            if desc: tk.Label(l, text=desc, fg=TEXT3, bg=BG_D, font=("Segoe UI",8)).pack(anchor="w")
            wfn(f).pack(side="right", padx=(16,0))
            DSep(inner, color=BORDER).pack(fill="x", pady=(6,0))

        def tog(key, default=False):
            def _w(p):
                v = tk.BooleanVar(value=settings.get(key, default))
                return DToggle(p, variable=v, bg=BG_D, command=lambda: settings.set(key, v.get()))
            return _w

        row("Minimizar al lanzar", "Minimiza el launcher cuando Minecraft inicia", tog("close_on_launch", True))
        row("Pantalla completa",   "Inicia Minecraft en pantalla completa",         tog("fullscreen", False))
        row("Mostrar Snapshots",   "Muestra versiones snapshot en la lista",        tog("show_snapshots", False))
        row("Mostrar Betas",       "Muestra versiones beta en la lista",            tog("show_betas", False))

        def dir_btn(p):
            b = tk.Button(p, text="Abrir carpeta",
                bg=BG_C, fg=TEXT2, activebackground=BG_H,
                relief="flat", bd=0, cursor="hand2",
                font=("Segoe UI",9), padx=10, pady=6,
                highlightthickness=1, highlightbackground=BORDER2,
                command=self._open_mc_dir)
            return b

        row("Directorio Minecraft", MINECRAFT_DIR, dir_btn)

        tk.Label(inner, text="Argumentos JVM personalizados",
                 fg=TEXT1, bg=BG_D, font=("Segoe UI",10)).pack(anchor="w", pady=(12,3))
        je = tk.Entry(inner, bg=BG_IN, fg=TEXT1, insertbackground=TEXT1,
                      relief="flat", font=("Courier New",9),
                      highlightthickness=1, highlightbackground=BORDER2)
        je.insert(0, settings.get("custom_jvm_args",""))
        je.pack(fill="x", ipady=5)
        je.bind("<FocusOut>", lambda e: settings.set("custom_jvm_args", je.get()))
        return page

    def _open_mc_dir(self):
        p = MINECRAFT_DIR
        if sys.platform=="win32": os.startfile(p)
        elif sys.platform=="darwin": subprocess.Popen(["open",p])
        else: subprocess.Popen(["xdg-open",p])

    def _set_bg_image(self):
        from core.config import LAUNCHER_DATA
        path = filedialog.askopenfilename(
            title="Seleccionar imagen de fondo",
            filetypes=[("Imágenes","*.png *.jpg *.jpeg *.webp"),("Todos","*.*")],
            parent=self)
        if not path: return
        import shutil
        ext = os.path.splitext(path)[1].lower()
        dst = os.path.join(LAUNCHER_DATA, f"background{ext}")
        shutil.copy2(path, dst)
        self._try_load_bg()
        self._apply_bg_to_canvas(self._hcanvas)
        self._notify("Fondo actualizado. Reinicia para verlo completo.", "success")

    # ── PÁGINA CONSOLA ────────────────────────────────────────────────────────
    def _page_consola(self) -> tk.Frame:
        page = tk.Frame(self._content, bg=BG_D)
        tb = tk.Frame(page, bg=C["bg_card"], height=44)
        tb.pack(fill="x"); tb.pack_propagate(False)
        tk.Label(tb, text="📋  CONSOLA", fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI",11,"bold")).pack(side="left", padx=14)
        tk.Button(tb, text="Limpiar",
            bg=BG_D, fg=TEXT3, activebackground=BG_H, relief="flat", bd=0,
            cursor="hand2", font=("Segoe UI",9), padx=10, pady=6,
            command=lambda: self._ctxt.delete(1.0,tk.END)).pack(side="right",padx=10,pady=8)
        tk.Button(tb, text="Abrir log",
            bg=BG_D, fg=TEXT3, activebackground=BG_H, relief="flat", bd=0,
            cursor="hand2", font=("Segoe UI",9), padx=10, pady=6,
            command=self._open_log).pack(side="right",padx=(0,4),pady=8)

        self._ctxt = tk.Text(page, bg="#05050f", fg="#00ff88",
                              insertbackground=ACCENT, relief="flat", bd=0,
                              font=("Courier New",9), state="disabled", wrap="word")
        sb = ttk.Scrollbar(page, orient="vertical", command=self._ctxt.yview)
        self._ctxt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._ctxt.pack(fill="both", expand=True, padx=2, pady=2)
        for line in self._console_lines:
            self._ctxt.config(state="normal")
            self._ctxt.insert(tk.END, line+"\n")
            self._ctxt.config(state="disabled")
        return page

    def _console_log(self, text: str):
        self._console_lines.append(text)
        if hasattr(self, "_ctxt") and self._ctxt.winfo_exists():
            self._ctxt.config(state="normal")
            self._ctxt.insert(tk.END, text+"\n")
            self._ctxt.see(tk.END)
            self._ctxt.config(state="disabled")

    def _open_log(self):
        p = os.path.join(LOGS_DIR, "launcher.log")
        if sys.platform=="win32": os.startfile(p)
        elif sys.platform=="darwin": subprocess.Popen(["open",p])
        else: subprocess.Popen(["xdg-open",p])

    # ── Lanzamiento ────────────────────────────────────────────────────────────
    def _handle_launch(self):
        if self._launching: return
        if not self._selected_version:
            self._notify("Selecciona una versión primero", "warn"); return
        if not self._session or not self._session.success:
            self._open_login(); return
        self._launching = True
        self._set_play_state(False, "⏳  Iniciando...")
        self._set_prog(0, "Preparando...")
        threading.Thread(target=self._launch_thread, daemon=True).start()

    def _launch_thread(self):
        ver = self._selected_version; session = self._session
        try:
            # Java
            java_path, java_key = get_java_for_mc(ver.id)
            if not java_path:
                needed = {"java8":"Java 8","java17":"Java 17","java21":"Java 21"}[java_key]
                self.after(0, lambda: self._set_prog(2, f"Instalando {needed}..."))
                ev=threading.Event(); res=[None]
                def jp(p,m): self.after(0,lambda: self._set_prog(int(p*0.45),m))
                def jd(ok,v): res[0]=(ok,v); ev.set()
                install_java(java_key, progress_cb=jp, done_cb=jd)
                ev.wait(timeout=600)
                ok,val = res[0] or (False,"Timeout")
                if not ok:
                    self.after(0,lambda: self._launch_fail(f"Error Java: {val}")); return
                java_path = val

            # MC
            self.after(0, lambda: self._set_prog(50, f"Verificando {ver.id}..."))
            if not ver.is_installed():
                self.after(0,lambda: self._set_prog(52,f"Descargando MC {ver.id}..."))
                ev2=threading.Event(); res2=[None]
                def mp(p,m): self.after(0,lambda: self._set_prog(52+int(p*0.43),m))
                def md(ok,v): res2[0]=(ok,v); ev2.set()
                install_version(ver.id, java_path, progress_cb=mp, done_cb=md)
                ev2.wait(timeout=900)
                ok2,val2 = res2[0] or (False,"Timeout")
                if not ok2:
                    self.after(0,lambda: self._launch_fail(f"Error MC: {val2}")); return

            # Mods + Loader automático — SIEMPRE instalar Fabric si hay perfil
            self.after(0,lambda: self._set_prog(88,"Verificando Fabric..."))
            active_prof = get_active_profile(self._profiles)
            ver_id_launch = ver.id  # default vanilla

            if HAS_LOADER_MGR:
                log.info(f"Verificando Fabric para {ver.id}...")
                loader_ev  = threading.Event()
                loader_res = [None]

                def _loader_prog(pct, msg):
                    self.after(0, lambda p=pct, m=msg: self._set_prog(88 + int(p * 0.07), m))

                def _loader_done(ok, vid):
                    loader_res[0] = (ok, vid)
                    loader_ev.set()

                auto_install_loader(
                    mc_version=ver.id,
                    minecraft_dir=MINECRAFT_DIR,
                    mod_files=[m for m in (active_prof.mods if active_prof else []) if not m.endswith(".disabled")],
                    java_path=java_path,
                    progress_cb=_loader_prog,
                    done_cb=_loader_done,
                )
                loader_ev.wait(timeout=300)
                ok_l, vid = loader_res[0] or (False, "Timeout")
                if ok_l and vid:
                    ver_id_launch = vid
                    log.info(f"Lanzando con Fabric: {vid}")
                    self.after(0, lambda v=vid: self._set_prog(95, f"✓ Fabric: {v}"))
                else:
                    log.error(f"Fabric no pudo instalarse: {vid} — lanzando vanilla")
                    self.after(0, lambda: self._set_prog(95, "⚠ Fabric falló, lanzando vanilla"))
            else:
                log.warning("loader_manager no disponible — sin Fabric")

            apply_profile_to_minecraft(active_prof)
            self._write_mods_list(active_prof)
            # Anclar servidor
            self._inject_pinned_server()

            # Comando — usar versión con loader si se instaló
            self.after(0,lambda: self._set_prog(98,"Lanzando..."))
            cmd = get_launch_command(
                version_id=ver_id_launch, java_path=java_path,
                username=session.username, uuid=session.uuid,
                access_token=session.access_token,
                ram_mb=settings.get("ram_mb",4096),
                custom_resolution=not settings.get("fullscreen",False),
                width=settings.get("width",854), height=settings.get("height",480),
                server=settings.get("server_address",""),
                port=int(settings.get("server_port",25565)),
            )
            ej = settings.get("custom_jvm_args","").strip()
            if ej: cmd = [cmd[0]]+ej.split()+cmd[1:]

            log.info(f"Lanzando MC {ver_id_launch}")
            self._console_log(f"[LAUNCH] {ver_id_launch} | {session.username}")

            kw = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            if sys.platform=="win32":
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.Popen(cmd, **kw)

            self.after(0,lambda: self._set_prog(100,f"¡Minecraft iniciado!"))
            self.after(0,lambda: self._notify(f"Minecraft iniciado con {len([m for m in (active_prof.mods if active_prof else []) if not m.endswith('.disabled')])} mods","success"))
            if settings.get("close_on_launch",True):
                self.after(1500, self.iconify)
            else:
                self.after(2000, self._launch_done)

            def _read():
                for line in proc.stdout:
                    self.after(0,lambda l=line.rstrip(): self._console_log(l))
                proc.wait()
                self.after(0,lambda: self._console_log(f"[Minecraft cerrado: {proc.returncode}]"))
                self.after(0, self._launch_done)
            threading.Thread(target=_read, daemon=True).start()

        except Exception as e:
            _err = str(e)
            log.error(f"Error launch: {_err}", exc_info=True)
            self.after(0, lambda err=_err: self._launch_fail(err))

    def _write_mods_list(self, profile):
        """
        Escribe un archivo mods_activos.txt en .minecraft para que el jugador
        pueda saber qué mods tiene activos (como referencia visible).
        """
        try:
            if not profile:
                return
            mods_activos = [m for m in profile.mods if not m.endswith(".disabled")]
            txt_path = os.path.join(MINECRAFT_DIR, "mods_activos.txt")
            lines = [
                f"=== TinkerCraft Launcher — Mods activos ===",
                f"Perfil: {profile.name}",
                f"Versión MC: {profile.mc_version or 'cualquiera'}",
                f"Total: {len(mods_activos)} mods",
                "",
            ] + [f"  ✓ {m}" for m in mods_activos]
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            log.info(f"mods_activos.txt escrito: {len(mods_activos)} mods")
        except Exception as e:
            log.warning(f"No se pudo escribir mods_activos.txt: {e}")

    def _inject_pinned_server(self):
        """
        Escribe servers.dat con TinkerCraft.net primero.
        Formato NBT correcto, conserva servidores existentes.
        """
        import struct

        SERVER_NAME = "TINKERCRAFT NETWORK"
        SERVER_IP   = "TinkerCraft.net"
        servers_dat = os.path.join(MINECRAFT_DIR, "servers.dat")

        # ── Funciones NBT puras ───────────────────────────────────────────────
        def _str(s):
            b = s.encode("utf-8")
            return struct.pack(">H", len(b)) + b

        def _tag_string(name, value):
            # TAG_String: tipo(1) + nombre + valor
            return b"\x08" + _str(name) + _str(value)

        def _server_compound(srv):
            # TAG_Compound para un servidor: entradas string + TAG_End
            data = b""
            for k, v in srv.items():
                data += _tag_string(k, v)
            data += b"\x00"  # TAG_End
            return data

        def _build_servers_dat(servers):
            # TAG_List de TAG_Compound para la lista de servidores
            # TAG_List: tipo(1) + nombre + tipo_elemento(1) + count(4) + elementos
            items = b""
            for srv in servers:
                items += _server_compound(srv)

            tag_list = (
                b"\x09"                             # TAG_List (tipo 9)
                + _str("servers")                   # nombre del tag
                + b"\x0a"                           # tipo de elementos: TAG_Compound (10)
                + struct.pack(">i", len(servers))   # cantidad
                + items
            )

            # Raíz: TAG_Compound vacío con nombre "" conteniendo el TAG_List + TAG_End
            return b"\x0a\x00\x00" + tag_list + b"\x00"

        try:
            os.makedirs(MINECRAFT_DIR, exist_ok=True)

            tinker = {
                "name":           SERVER_NAME,
                "ip":             SERVER_IP,
                "acceptTextures": "1",
            }

            # Leer servidores existentes directamente del NBT (sin depender de mcl.utils)
            existing = []
            if os.path.exists(servers_dat):
                try:
                    existing = _read_servers_dat(servers_dat, skip_ip="tinkercraft.net")
                except Exception as e:
                    log.warning(f"No se pudieron leer servidores: {e}")

            # Nuestro servidor siempre primero
            all_servers = [tinker] + existing
            data = _build_servers_dat(all_servers)
            with open(servers_dat, "wb") as f:
                f.write(data)
            log.info(f"✓ {SERVER_NAME} ({SERVER_IP}) escrito en servers.dat ({len(all_servers)} servidores total)")

        except Exception as e:
            log.warning(f"No se pudo inyectar servidor: {e}")

    def _launch_fail(self, err):
        self._launching = False
        self._set_play_state(True, "▶  JUGAR")
        self._set_prog(0,"")
        messagebox.showerror("Error al lanzar",
                             f"No se pudo iniciar Minecraft:\n\n{err}", parent=self)

    def _launch_done(self):
        self._launching = False
        self._set_play_state(True, "▶  JUGAR")

    # ── Auth ──────────────────────────────────────────────────────────────────
    def _open_login(self, force_offline=False):
        from gui.login_dialog import LoginDialog
        dlg = LoginDialog(self, on_login=self._on_login)
        if force_offline:
            self.after(80, lambda: dlg._switch_tab("offline"))

    def _on_login(self, result: AuthResult):
        self._session = result
        settings.set("sessions_count", settings.get("sessions_count",0)+1)
        self._update_header()
        self._update_rp()
        self._notify(f"¡Bienvenido, {result.username}!","success")

    def _do_logout(self):
        clear_session(); self._session = None
        self._update_header(); self._update_rp()
        self._show_page("cuenta")
        self._notify("Sesión cerrada","info")

    # ── Versiones ─────────────────────────────────────────────────────────────
    def _load_versions_async(self):
        def _r():
            v, l = fetch_version_list()
            self.after(0,lambda: self._on_versions(v,l))
        threading.Thread(target=_r, daemon=True).start()

    def _on_versions(self, versions, latest):
        self._versions = versions
        self._latest   = latest
        if hasattr(self, "_tree"):
            self._filter_versions()
        # Restaurar última versión usada
        last_ver = settings.get("last_version", "")
        if last_ver and not self._selected_version:
            for v in versions:
                if v.id == last_ver:
                    self._selected_version = v
                    break
        self._update_rp()
        log.info(f"{len(versions)} versiones cargadas")
        import gc; gc.collect()

    def _notify(self, msg, kind="info"):
        self._notif.show(msg, kind)


# ── Diálogo Nuevo Perfil ──────────────────────────────────────────────────────
class NewProfileDialog(tk.Toplevel):
    COLORS = ["#e91e8c","#7b2fff","#00d4ff","#00e676","#ff1744","#f5c542","#ff7043"]

    def __init__(self, parent):
        super().__init__(parent)
        self.result = None
        self.title("Nuevo Perfil de Mods")
        self.geometry("420x400")
        self.resizable(False,False)
        self.configure(bg=C["bg_card"])
        self.transient(parent); self.grab_set()
        px = parent.winfo_x()+(parent.winfo_width()-420)//2
        py = parent.winfo_y()+(parent.winfo_height()-400)//2
        self.geometry(f"420x400+{px}+{py}")
        self._color  = self.COLORS[0]
        self._loader = tk.StringVar(value="auto")
        self._build()

    def _build(self):
        tk.Label(self, text="NUEVO PERFIL DE MODS",
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI",12,"bold")).pack(pady=(16,10))
        for label, attr, ph in [
            ("Nombre del perfil","_name","Mi perfil PvP"),
            ("Versión MC (opcional)","_ver","1.20.4"),
            ("Descripción (opcional)","_desc","Mods para PvP"),
        ]:
            tk.Label(self, text=label, fg=TEXT3, bg=C["bg_card"],
                     font=("Segoe UI",8,"bold")).pack(anchor="w", padx=20)
            e = DEntry(self, placeholder=ph, bg=BG_IN)
            e.pack(fill="x", padx=20, ipady=5, pady=(2,6))
            setattr(self, attr, e)

        # Selector de loader
        tk.Label(self, text="Loader de mods", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI",8,"bold")).pack(anchor="w", padx=20)
        tk.Label(self,
            text="⚠ Fabric y Forge/NeoForge son INCOMPATIBLES entre sí.",
            fg=YELLOW, bg=C["bg_card"], font=("Segoe UI",7)).pack(anchor="w", padx=20)
        loader_row = tk.Frame(self, bg=C["bg_card"])
        loader_row.pack(fill="x", padx=20, pady=(2,8))
        loaders = [
            ("auto",     "Automático (detecta por el contenido del JAR)", TEXT2),
            ("fabric",   "Fabric  — Cobblemon, Sodium, mods modernos", CYAN),
            ("neoforge", "NeoForge  — SecurityCraft, mods 1.20.2+", YELLOW),
            ("forge",    "Forge legacy  — mods antiguos (1.20.1 y anteriores)", "#ff7043"),
        ]
        for val, lbl, col in loaders:
            tk.Radiobutton(loader_row, text=lbl,
                variable=self._loader, value=val,
                fg=col, bg=C["bg_card"],
                selectcolor=BG_D, activebackground=C["bg_card"],
                font=("Segoe UI", 8), cursor="hand2",
                anchor="w").pack(fill="x", pady=1)

        tk.Label(self, text="Color", fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI",8,"bold")).pack(anchor="w", padx=20)
        cr = tk.Frame(self, bg=C["bg_card"])
        cr.pack(anchor="w", padx=20, pady=(4,12))
        self._cbtns = []
        for col in self.COLORS:
            def _pick(c=col):
                self._color=c
                for b in self._cbtns: b.config(relief="flat",bd=0)
                self._cbtns[self.COLORS.index(c)].config(relief="solid",bd=2)
            b = tk.Button(cr, bg=col, width=2, height=1, cursor="hand2",
                          relief="solid" if col==self._color else "flat",
                          bd=2 if col==self._color else 0, command=_pick)
            b.pack(side="left",padx=3)
            self._cbtns.append(b)
        br = tk.Frame(self, bg=C["bg_card"]); br.pack(fill="x",padx=20)
        tk.Button(br, text="Crear",
            bg=ACCENT,fg=TEXT1,activebackground=ACC2,
            relief="flat",bd=0,cursor="hand2",
            font=("Segoe UI",10,"bold"),padx=18,pady=8,
            command=self._submit).pack(side="left",padx=(0,8))
        tk.Button(br, text="Cancelar",
            bg=BG_D,fg=TEXT2,relief="flat",bd=0,cursor="hand2",
            font=("Segoe UI",10),padx=14,pady=8,
            command=self.destroy).pack(side="left")

    def _submit(self):
        name = self._name.get_value().strip()
        if not name:
            messagebox.showerror("Error","El nombre es obligatorio.",parent=self); return
        self.result = {
            "name":       name,
            "mc_version": self._ver.get_value().strip(),
            "description":self._desc.get_value().strip(),
            "color":      self._color,
            "loader":     self._loader.get(),
        }
        self.destroy()
