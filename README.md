# acexy.py — Proxy `/ace` en RAM para AceStream en un solo puerto

Proxy HTTP ligero en Python (sin dependencias externas) diseñado para gestionar y exponer un motor de **AceStream** a través de un único puerto, con soporte para **HLS en RAM**, gestión de sesiones con ventana de gracia, **arranque automático del motor** e integración con **Tailscale Funnel** para acceso remoto HTTPS.

---

## Características principales

* **Sin dependencias de Python (`pip`):** funciona únicamente con la librería estándar de Python 3.
* **Un solo puerto:** sirve `/ace/`, `/content/`, `/hls/c/`, `/hls/m/` y `/health` desde el puerto configurado (por defecto `8080`).
* **Reescritura HLS al vuelo:** convierte las URLs internas del motor (`127.0.0.1:6878`) en rutas relativas para que todo el tráfico fluya a través del proxy.
* **Aislamiento de sesiones (`pid`):** genera un `pid` único por emisión para evitar que abrir un canal cierre el anterior.
* **Ventana de gracia:** mantiene la sesión activa durante unos segundos (`ACE_GRACE_SECONDS`) mediante sondas keepalive tras la desconexión del cliente.
* **Transcodificación de audio automática:** añade `transcode_audio=1` a los manifiestos `.m3u8` si está habilitada (`ACE_TRANSCODE=1`).
* **Gestión de procesos y demonio:** se ejecuta en segundo plano por defecto, usa un archivo de bloqueo (`flock`) para evitar instancias duplicadas y permite liberar puertos ocupados.
* **Autoarranque de AceStream y Tailscale Funnel:** detecta si el motor está caído y lo inicia automáticamente; también configura `tailscale funnel --bg` si está disponible.

---

## Requisitos del sistema

### 1. Software obligatorio
* **Sistema Operativo:** Linux (usa `/proc`, `fcntl` y señales POSIX; compatible con Ubuntu, Debian, etc.).
* **Python:** Python 3.10 o superior (usa anotaciones de tipo modernas como `dict[str, dict]`, `str | None`).
* **Motor de AceStream:** cualquiera de los siguientes instalados en el sistema:
  * `acestreamplayer` vía **Snap** (`/snap/acestreamplayer` -> `acestreamplayer.engine`).
  * Binario `acestreamplayer.engine` en el `PATH`.
  * Binario `acestreamengine` en el `PATH`.

### 2. Herramientas opcionales (recomendadas)
* **`tailscale`:** necesario si quieres exponer el proxy por HTTPS automáticamente mediante `tailscale funnel`.
* **`ss`** (paquete `iproute2`) o **`fuser`** (paquete `psmisc`): usados para detectar y liberar procesos que estén ocupando el puerto.

---

## Instalación rápida

1. Clona el repositorio o descarga el script:
   ```bash
   git clone [https://github.com/boxplusteam/ACEXY-LIGERO.git](https://github.com/boxplusteam/ACEXY-LIGERO.git)
   cd ACEXY-LIGERO/
