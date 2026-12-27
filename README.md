# ACEXY
 
Proxy de AceStream en un solo puerto, sin transcodificación, con panel web y Tailscale Funnel.
 
- Panel con CPU, RAM, Mbps, conexiones activas y reinicio del PC
- Detecta solo la URL de Tailscale de cada equipo
- Sin dependencias de Python fuera de la librería estándar
 
## Requisitos
 
- Ubuntu Server 22.04 o posterior
- Un usuario normal con `sudo` (no ejecutes ACEXY como root)
- Cuenta de [Tailscale](https://tailscale.com)
 
## Instalación
 
Sustituye `TU_USUARIO/TU_REPO` por tu repositorio.
 
### 1. Paquetes del sistema
 
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 git curl snapd iproute2 psmisc
```
 
### 2. AceStream
 
```bash
sudo snap install acestreamplayer
```
 
### 3. Tailscale
 
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
sudo tailscale set --operator=$USER
```
 
`tailscale up` muestra un enlace para iniciar sesión.
 
### 4. Descargar ACEXY
 
```bash
git clone https://github.com/boxplusteam/ACEXY-LIGERO.git ~/ace
```
 
### 5. Activar Funnel
 
```bash
tailscale funnel --bg 8080
```
 
La primera vez puede mostrar un enlace para autorizar Funnel. Ábrelo y repite el comando.
 
### 6. Permiso para el botón "Reiniciar PC"
 
```bash
echo "$USER ALL=(root) NOPASSWD: $(command -v systemctl) reboot" | sudo tee /etc/sudoers.d/ace-reboot
sudo chmod 440 /etc/sudoers.d/ace-reboot
sudo visudo -c
```
 
### 7. Arranque automático
 
```bash
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/acexy.service <<'EOF'
[Unit]
Description=ACEXY proxy AceStream
 
[Service]
ExecStart=/usr/bin/python3 %h/ace/acexy.py --foreground
Restart=on-failure
RestartSec=10
 
[Install]
WantedBy=default.target
EOF
 
sudo loginctl enable-linger $USER
systemctl --user daemon-reload
systemctl --user enable --now acexy
```
 
`enable-linger` hace que el servicio arranque sin que inicies sesión.
 
### 8. Firewall (solo si usas `ufw`)
 
```bash
sudo ufw allow OpenSSH
sudo ufw allow 8080/tcp
```
 
No abras el puerto 6878 (motor AceStream) a internet.
 
## Uso
 
| Qué | Dirección |
|---|---|
| Panel | `http://IP-DEL-SERVIDOR:8080/panel` |
| Canal | `http://IP-DEL-SERVIDOR:8080/ace/manifest.m3u8?id=HASH` |
| Estado | `http://IP-DEL-SERVIDOR:8080/health` |
 
Desde fuera de casa, cambia `http://IP-DEL-SERVIDOR:8080` por la URL de Tailscale que aparece en el panel.
 
**Usuario:** `ACEXY`  
**Contraseña:** `ACESTREAMPROXY`
 
> ⚠️ Esta contraseña es pública. Cámbiala en cada equipo antes de usar Funnel.
 
### Cambiar la contraseña
 
```bash
systemctl --user edit acexy
```
 
Añade estas líneas, guarda y reinicia el servicio:
 
```ini
[Service]
Environment=ACE_PANEL_PASSWORD=tu-clave-larga
```
 
```bash
systemctl --user restart acexy
```
 
## Comandos útiles
 
```bash
systemctl --user status acexy        # estado
systemctl --user restart acexy       # reiniciar ACEXY
journalctl --user -u acexy -f        # registro en directo
tail -f ~/ace/logs/motor.log         # registro del motor
tailscale funnel status              # URL pública
curl http://127.0.0.1:8080/health    # ok / motor_down
```
 
Con el servicio activo, gestiona ACEXY con `systemctl`, no con `python3 acexy.py`.
 
## Actualizar
 
```bash
cd ~/ace && git pull && systemctl --user restart acexy
```
 
## Problemas frecuentes
 
- **`motor_down`:** revisa `~/ace/logs/motor.log` y que `snap list` muestre `acestreamplayer`.
- **"Funnel no detectado":** ejecuta `tailscale funnel --bg 8080`.
- **El botón de reinicio no tiene permiso:** repite el paso 6.
- **Un canal no se ve en el navegador:** prueba con VLC; no se transcodifica nada.
 
## .gitignore
 
El repositorio debe incluir un archivo `.gitignore` con:
 
```
logs/
canales.json
__pycache__/
```
 
