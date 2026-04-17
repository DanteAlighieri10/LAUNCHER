"""
TinkerCraft Launcher - Minecraft Launcher
Punto de entrada principal
"""
import sys
import os

# Asegurar que el directorio del launcher está en el path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def check_dependencies():
    """Verifica e instala dependencias necesarias."""
    required = {
        "requests": "requests",
        "PIL": "Pillow",
        "minecraft_launcher_lib": "minecraft-launcher-lib",
    }
    missing = []
    for module, package in required.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)

    if missing:
        print(f"[TinkerCraft Launcher] Instalando dependencias: {', '.join(missing)}")
        import subprocess
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "--quiet", *missing
        ])
        print("[TinkerCraft Launcher] Dependencias instaladas correctamente.")

if __name__ == "__main__":
    check_dependencies()
    from gui.app import TinkerCraftApp
    app = TinkerCraftApp()
    app.mainloop()
