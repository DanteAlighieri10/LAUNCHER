"""
build_exe.py — Empaqueta Tinker Launcher en un .exe standalone.

Uso:
    pip install pyinstaller
    python build_exe.py

El resultado estará en:  dist/TinkerLauncher/TinkerLauncher.exe
Comparte la carpeta dist/TinkerLauncher/ completa.
"""
import subprocess, sys, os

NAME = "TinkerLauncher"
MAIN = "main.py"

# Datos que el launcher necesita en tiempo de ejecución
added_data = [
    ("gui",  "gui"),
    ("core", "core"),
]

# Construir el comando PyInstaller
cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--onedir",         # carpeta (más rápido que --onefile)
    "--windowed",       # sin ventana de consola negra
    f"--name={NAME}",
    "--clean",
]

# Agregar datos
for src, dst in added_data:
    if os.path.exists(src):
        cmd += ["--add-data", f"{src};{dst}"]

# Agregar logo.ico y background.png al directorio raíz del exe
if os.path.exists("logo.ico"):
    cmd += ["--add-data", "logo.ico;."]
    cmd += [f"--icon=logo.ico"]
    print("[build] Ícono: logo.ico ✓")
else:
    print("[build] AVISO: logo.ico no encontrado — el exe no tendrá ícono personalizado")

if os.path.exists("background.png"):
    cmd += ["--add-data", "background.png;."]
    print("[build] Fondo: background.png ✓")

cmd.append(MAIN)

print("[build] Instalando PyInstaller si no está...")
subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller", "--quiet"])

print(f"[build] Construyendo {NAME}.exe ...")
print(f"[build] Comando: {' '.join(cmd[:8])} ...")
result = subprocess.run(cmd)

if result.returncode == 0:
    print()
    print("=" * 55)
    print(f"  ✓ ¡Listo!  dist/{NAME}/{NAME}.exe")
    print(f"  Comparte la carpeta  dist/{NAME}/  completa.")
    print(f"  El ícono logo.ico aparece en el .exe y en la barra.")
    print("=" * 55)
else:
    print("[ERROR] Falló el build. Revisa los mensajes de arriba.")
    sys.exit(1)
