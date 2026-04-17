"""
Diálogo de inicio de sesión — TinkerCraft Launcher.
Usa el flujo Device Code: sin redirect URI, sin servidores locales.
El usuario solo ingresa un código en microsoft.com/devicelogin.
"""
import tkinter as tk
from tkinter import messagebox
import threading, webbrowser, logging

from core.auth import MicrosoftAuth, AuthResult, create_offline_session, save_session
from gui.widgets import (
    BG, BG_D, BG_C, BG_H, BG_IN, ACCENT, ACC2, TEXT1, TEXT2, TEXT3,
    BORDER, BORDER2, GREEN, RED, YELLOW, CYAN,
    DEntry, DCard,
)
try:
    from core.config import C
except Exception:
    C = {"bg_card": "#13132a", "bg_panel": "#0d0d1f"}

log = logging.getLogger("tinker.login")


class LoginDialog(tk.Toplevel):
    def __init__(self, parent, on_login=None):
        super().__init__(parent)
        self.on_login  = on_login
        self._tab      = "microsoft"
        self._auth_running = False

        self.title("Iniciar sesión — TinkerCraft Launcher")
        self.geometry("480x520")
        self.resizable(False, False)
        self.configure(bg=C["bg_card"])
        self.transient(parent)
        self.grab_set()

        # Centrar en pantalla
        px = parent.winfo_x() + (parent.winfo_width()  - 480) // 2
        py = parent.winfo_y() + (parent.winfo_height() - 520) // 2
        self.geometry(f"480x520+{px}+{py}")

        self._build()

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build(self):
        # Título
        tk.Label(self, text="INICIAR SESIÓN",
                 fg=ACCENT, bg=C["bg_card"],
                 font=("Segoe UI", 13, "bold")).pack(pady=(22, 0))
        tk.Label(self, text="TinkerCraft Launcher",
                 fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 8)).pack(pady=(2, 14))

        # Tabs
        tab_bar = tk.Frame(self, bg=C["bg_card"])
        tab_bar.pack(fill="x", padx=30)

        self._tab_ms  = tk.Button(tab_bar, text="  Microsoft (Premium)  ",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9, "bold"), pady=7,
            command=lambda: self._switch_tab("microsoft"))
        self._tab_ms.pack(side="left")

        self._tab_off = tk.Button(tab_bar, text="  Offline  ",
            bg=BG_D, fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 9), pady=7,
            command=lambda: self._switch_tab("offline"))
        self._tab_off.pack(side="left", padx=(4, 0))

        # Contenedor de contenido
        self._content = tk.Frame(self, bg=C["bg_card"])
        self._content.pack(fill="both", expand=True, padx=30, pady=16)

        self._build_ms_panel()
        self._build_offline_panel()
        self._switch_tab("microsoft")

    def _build_ms_panel(self):
        self._ms_panel = tk.Frame(self._content, bg=C["bg_card"])

        tk.Label(self._ms_panel,
                 text="Autenticación en 3 pasos:",
                 fg=TEXT2, bg=C["bg_card"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 8))

        steps = [
            ("1", "Haz clic en el botón de abajo"),
            ("2", "Se abrirá el navegador en microsoft.com/devicelogin"),
            ("3", "Ingresa el código que aparece aquí y acepta"),
        ]
        for num, text in steps:
            row = tk.Frame(self._ms_panel, bg=C["bg_card"])
            row.pack(fill="x", pady=2)
            tk.Label(row, text=num, fg=TEXT1, bg=ACCENT,
                     width=2, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 8))
            tk.Label(row, text=text, fg=TEXT2, bg=C["bg_card"],
                     font=("Segoe UI", 9), anchor="w").pack(side="left")

        # Caja del código (se muestra cuando el auth empieza)
        self._code_frame = tk.Frame(self._ms_panel, bg=BG_D,
                                     highlightthickness=2,
                                     highlightbackground=ACCENT)
        self._code_lbl = tk.Label(self._code_frame,
                                   text="— — — — — —",
                                   fg=ACCENT, bg=BG_D,
                                   font=("Courier New", 26, "bold"))
        self._code_lbl.pack(pady=(10, 4))
        self._code_sub = tk.Label(self._code_frame,
                                   text="Tu código aparecerá aquí",
                                   fg=TEXT3, bg=BG_D,
                                   font=("Segoe UI", 8))
        self._code_sub.pack(pady=(0, 10))

        # Botón copiar (oculto hasta tener código)
        self._copy_btn = tk.Button(self._code_frame, text="📋 Copiar código",
            bg=BG_C, fg=TEXT2, activebackground=BG_H,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 8), padx=10, pady=4,
            command=self._copy_code)

        self._code_frame.pack(fill="x", pady=12)

        # Estado
        self._ms_status = tk.Label(self._ms_panel, text="",
                                    fg=TEXT3, bg=C["bg_card"],
                                    font=("Segoe UI", 8), wraplength=400)
        self._ms_status.pack(fill="x")

        # Botón login
        self._ms_btn = tk.Button(self._ms_panel,
            text="  🔑  Iniciar sesión con Microsoft  ",
            bg=ACCENT, fg=TEXT1, activebackground=ACC2,
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 10, "bold"), pady=11,
            command=self._start_ms_auth)
        self._ms_btn.pack(fill="x", pady=(10, 0))

    def _build_offline_panel(self):
        self._off_panel = tk.Frame(self._content, bg=C["bg_card"])

        tk.Label(self._off_panel,
                 text="Modo Offline",
                 fg=YELLOW, bg=C["bg_card"],
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(self._off_panel,
                 text="Solo para servidores en modo offline o LAN.\nNo funciona en servidores premium como TinkerCraft.",
                 fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 9), justify="left").pack(anchor="w", pady=(0, 14))

        tk.Label(self._off_panel, text="Nombre de usuario",
                 fg=TEXT3, bg=C["bg_card"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self._off_entry = DEntry(self._off_panel, placeholder="Steve", bg=BG_IN)
        self._off_entry.pack(fill="x", ipady=6, pady=(3, 14))

        tk.Button(self._off_panel,
            text="Entrar en modo Offline",
            bg=YELLOW, fg="#000", activebackground="#c9a800",
            relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI", 10, "bold"), pady=10,
            command=self._do_offline).pack(fill="x")

    def _switch_tab(self, tab: str):
        self._tab = tab
        self._ms_panel.pack_forget()
        self._off_panel.pack_forget()
        if tab == "microsoft":
            self._tab_ms.config(bg=ACCENT, fg=TEXT1, font=("Segoe UI", 9, "bold"))
            self._tab_off.config(bg=BG_D, fg=TEXT2, font=("Segoe UI", 9))
            self._ms_panel.pack(fill="both", expand=True)
        else:
            self._tab_off.config(bg=ACCENT, fg=TEXT1, font=("Segoe UI", 9, "bold"))
            self._tab_ms.config(bg=BG_D, fg=TEXT2, font=("Segoe UI", 9))
            self._off_panel.pack(fill="both", expand=True)

    # ── Microsoft Auth ────────────────────────────────────────────────────────
    def _start_ms_auth(self):
        if self._auth_running:
            return
        self._auth_running = True
        self._ms_btn.config(state="disabled", text="Iniciando...", bg=BG_D, fg=TEXT3)
        self._ms_status.config(text="Conectando con Microsoft...", fg=TEXT3)
        self._set_code("...")
        threading.Thread(target=self._auth_thread, daemon=True).start()

    def _auth_thread(self):
        def on_progress(msg: str):
            self.after(0, lambda m=msg: self._on_progress(m))

        auth = MicrosoftAuth(on_progress=on_progress)
        result = auth.authenticate()
        self.after(0, lambda: self._on_auth_done(result))

    def _on_progress(self, msg: str):
        self._ms_status.config(text=msg, fg=TEXT3)
        import re
        # Detectar código en cualquier mensaje que lo contenga
        m = re.search(r'\b([A-Z0-9]{6,9})\b', msg)
        if m and ("digo" in msg.lower() or "code" in msg.lower() or "ngresa" in msg.lower()):
            code = m.group(1)
            self._set_code(code)

    def _set_code(self, code: str):
        self._user_code = code
        self._code_lbl.config(text=code if code != "..." else "— — — — — —")
        if code and code != "...":
            self._code_sub.config(text="↑ Ingresa este código en el navegador ↑", fg=CYAN)
            self._copy_btn.pack(pady=(0, 4))
            # Mostrar botón para abrir navegador manualmente
            if not hasattr(self, "_browser_btn_packed"):
                self._browser_btn = tk.Button(self._code_frame,
                    text="🌐  Abrir microsoft.com/devicelogin",
                    bg=ACCENT, fg=TEXT1, activebackground=ACC2,
                    relief="flat", bd=0, cursor="hand2",
                    font=("Segoe UI", 9, "bold"), padx=10, pady=6,
                    command=lambda: webbrowser.open("https://microsoft.com/devicelogin"))
                self._browser_btn.pack(pady=(0, 8))
                self._browser_btn_packed = True
        else:
            self._code_sub.config(text="Obteniendo código...", fg=TEXT3)

    def _copy_code(self):
        code = getattr(self, "_user_code", "")
        if code and code != "...":
            self.clipboard_clear()
            self.clipboard_append(code)
            self._copy_btn.config(text="✓ Copiado!")
            self.after(2000, lambda: self._copy_btn.config(text="📋 Copiar código"))

    def _on_auth_done(self, result: AuthResult):
        self._auth_running = False
        if result.success:
            save_session(result)
            self._ms_status.config(text=f"✓ ¡Bienvenido, {result.username}!", fg=GREEN)
            self._ms_btn.config(state="normal", text="✓ Sesión iniciada", bg=GREEN, fg=TEXT1)
            self.after(1200, lambda: self._finish(result))
        else:
            self._ms_status.config(text=f"✗ {result.error}", fg=RED)
            self._ms_btn.config(state="normal",
                                text="  🔑  Reintentar  ",
                                bg=ACCENT, fg=TEXT1)
            self._set_code("")
            messagebox.showerror("Error de autenticación", result.error, parent=self)

    # ── Offline ───────────────────────────────────────────────────────────────
    def _do_offline(self):
        name = self._off_entry.get_value().strip()
        if not name:
            messagebox.showwarning("Nombre vacío",
                                   "Escribe un nombre de usuario.", parent=self)
            return
        if len(name) < 3 or len(name) > 16:
            messagebox.showwarning("Nombre inválido",
                                   "El nombre debe tener entre 3 y 16 caracteres.", parent=self)
            return
        result = create_offline_session(name)
        save_session(result)
        self._finish(result)

    # ── Finalizar ─────────────────────────────────────────────────────────────
    def _finish(self, result: AuthResult):
        if self.on_login:
            self.on_login(result)
        self.destroy()
