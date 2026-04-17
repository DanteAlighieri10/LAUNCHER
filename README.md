# TinkerCraft Launcher

Launcher personalizado de Minecraft con soporte completo para cuentas **Microsoft Premium** y **modo Offline**, detección e instalación automática de Java, y todas las versiones de Minecraft.

---

## ✅ Características

- **Inicio de sesión Microsoft real** — autenticación completa con Xbox Live + XSTS + Mojang API
- **Modo Offline** — juega sin cuenta con cualquier nickname
- **Todas las versiones de Minecraft** — desde Alpha 1.0 hasta la última Release/Snapshot
- **Java automático** — detecta Java 8 / 17 / 21 según la versión del juego e instala automáticamente si falta
- **Instalación de versiones** — descarga e instala cualquier versión al lanzar
- **Ping de servidores en tiempo real** — lista de servidores con latencia y jugadores en vivo
- **Ajustes completos** — RAM, resolución, JVM args, pantalla completa, etc.
- **Sesión persistente** — no necesitas iniciar sesión cada vez
- **UI oscura** — tema oscuro con acento naranja

---

## 🚀 Cómo usar

### Windows
```
Doble clic en: TinkerCraft.bat
```

### Linux / macOS
```bash
chmod +x TinkerCraft.sh
./TinkerCraft.sh
```

### Manual (cualquier sistema)
```bash
python install_and_run.py
# o directamente:
python main.py
```

---

## 📋 Requisitos

| Componente | Versión mínima |
|------------|----------------|
| Python     | 3.8+           |
| tkinter    | incluido en Python (Linux: `python3-tk`) |

Las siguientes dependencias se instalan automáticamente:
- `requests`
- `Pillow`
- `minecraft-launcher-lib`

---

## ☕ Java — instalación automática

El launcher detecta qué versión de Java necesita cada versión de Minecraft:

| Versiones de Minecraft | Java necesario |
|------------------------|----------------|
| 1.0 – 1.16.5           | Java 8         |
| 1.17 – 1.20.4          | Java 17        |
| 1.20.5+                | Java 21        |

Si Java no está instalado, **TinkerCraft Launcher lo descarga e instala automáticamente** en `~/.tinkercraft_launcher/java/` sin afectar tu instalación del sistema.

---

## 🔐 Inicio de sesión Microsoft (cuenta Premium)

1. Haz clic en **"Iniciar Sesión"**
2. Selecciona la pestaña **"Cuenta Premium"**
3. Haz clic en **"Iniciar sesión con Microsoft"**
4. Se abrirá el **navegador** con la página oficial de Microsoft
5. Ingresa tus credenciales de Microsoft
6. El launcher detecta automáticamente el inicio de sesión
7. ¡Listo! Tu sesión se guarda para la próxima vez

> **Nota:** El launcher **nunca almacena tu contraseña**. Solo guarda el token de acceso de Minecraft (igual que el launcher oficial).

---

## 🎮 Modo Offline

1. Haz clic en **"Iniciar Sesión"** → pestaña **"Modo Offline"**
2. Escribe tu nickname (3-16 caracteres)
3. Haz clic en **"Jugar Offline"**

El modo offline funciona en servidores con `online-mode=false` y en singleplayer.

---

## 📁 Archivos y carpetas

```
~/.tinkercraft_launcher/     ← Datos del launcher
    session.json            ← Sesión guardada
    settings.json           ← Configuración
    java/                   ← Java instalado por el launcher
        java8/
        java17/
        java21/
    logs/
        launcher.log        ← Registro de eventos

~/.minecraft/               ← Datos de Minecraft (igual que el launcher oficial)
    versions/               ← Versiones instaladas
    assets/                 ← Recursos del juego
    saves/                  ← Mundos guardados
    mods/                   ← Mods (Forge/Fabric)
```

---

## 🛠️ Estructura del proyecto

```
tinker_launcher/
├── main.py                 ← Punto de entrada
├── install_and_run.py      ← Instalador + lanzador
├── TinkerCraft.bat         ← Lanzador Windows
├── TinkerCraft.sh          ← Lanzador Linux/Mac
├── core/
│   ├── config.py           ← Configuración y constantes
│   ├── auth.py             ← Autenticación Microsoft/Offline
│   ├── java_manager.py     ← Gestión de Java
│   ├── version_manager.py  ← Versiones de Minecraft
│   └── settings.py         ← Configuración persistente
└── gui/
    ├── app.py              ← Ventana principal
    ├── widgets.py          ← Widgets personalizados
    ├── login_dialog.py     ← Diálogo de login
    ├── home_page.py        ← Página de inicio
    ├── servers_page.py     ← Página de servidores
    ├── settings_page.py    ← Página de ajustes
    └── profile_page.py     ← Página de perfil
```

---

## ⚠️ Solución de problemas

**El launcher no abre:**
- Verifica que Python 3.8+ esté instalado: `python --version`
- Instala tkinter: `sudo apt install python3-tk` (Linux)

**Error al autenticar con Microsoft:**
- Asegúrate de tener conexión a internet
- Verifica que tu cuenta de Microsoft tenga Minecraft: Java Edition
- Si la cuenta es de menor de edad, necesita permisos de cuenta familiar en Xbox

**Minecraft no inicia:**
- Revisa el archivo `~/.tinker_launcher/logs/launcher.log`
- Asegúrate de tener suficiente RAM disponible
- Prueba reducir la RAM asignada en Ajustes

**Java no se instala:**
- Verifica conexión a internet
- Instala Java manualmente desde https://adoptium.net y reinicia el launcher
