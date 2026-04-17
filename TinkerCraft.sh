#!/bin/bash
echo "================================================"
echo "  TINKERCRAFT LAUNCHER"
echo "================================================"
echo ""

# Buscar Python
if command -v python3 &>/dev/null; then
    PYTHON=python3
elif command -v python &>/dev/null; then
    PYTHON=python
else
    echo "[ERROR] Python no encontrado."
    echo "        Ubuntu/Debian: sudo apt install python3 python3-tk"
    echo "        macOS: brew install python-tk"
    exit 1
fi

echo "[OK] Python: $($PYTHON --version)"

# Verificar tkinter
$PYTHON -c "import tkinter" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "[ERROR] tkinter no instalado."
    echo "        Ubuntu/Debian: sudo apt install python3-tk"
    echo "        Fedora: sudo dnf install python3-tkinter"
    echo "        Arch: sudo pacman -S tk"
    exit 1
fi

echo "[*] Iniciando TinkerCraft Launcher..."
echo ""

# Directorio del script
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

$PYTHON install_and_run.py
