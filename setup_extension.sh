#!/bin/bash
# ==============================================================================
# DAMX Profile & Acoustic Fan Curve Manager - Installer & System Integrator
# ==============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}================================================================${NC}"
echo -e "${BLUE}    DAMX - Curvas Térmicas Acústicas & Perfis por Aplicativo    ${NC}"
echo -e "${BLUE}================================================================${NC}"
echo ""

chmod +x "${SCRIPT_DIR}/damx_gui.py"
chmod +x "${SCRIPT_DIR}/damx_cli.py"

ICON_PATH="${SCRIPT_DIR}/icon.png"
GROUP="linuwu_sense"

# --------------------------------------------------------------------
# [1/5] Instalar regra udev + sudoers para acesso sem senha
# --------------------------------------------------------------------
echo -e "${YELLOW}[1/5] Configurando acesso sem senha ao hardware (udev + sudoers)...${NC}"

UDEV_RULE_SRC="${SCRIPT_DIR}/99-damx-acerdev.rules"
UDEV_RULE_DEST="/etc/udev/rules.d/99-damx-acerdev.rules"
SUDOERS_DEST="/etc/sudoers.d/damx-nopasswd"
TEE_PATH="$(command -v tee || echo /usr/bin/tee)"
PROFILE_PATH="/sys/firmware/acpi/platform_profile"
FAN_PATH="/sys/devices/platform/acer-wmi/nitro_sense/fan_speed"
FAN_ALT="/sys/devices/platform/acer-wmi/fan_speed"
BAT_LIMIT_PATH="/sys/devices/platform/acer-wmi/nitro_sense/battery_limiter"
BAT_CAL_PATH="/sys/devices/platform/acer-wmi/nitro_sense/battery_calibration"
USB_CHG_PATH="/sys/devices/platform/acer-wmi/nitro_sense/usb_charging"
KBD_TIMEOUT_PATH="/sys/devices/platform/acer-wmi/nitro_sense/backlight_timeout"
ALL_SYSFS_PATHS=("${PROFILE_PATH}" "${FAN_PATH}" "${FAN_ALT}" "${BAT_LIMIT_PATH}" "${BAT_CAL_PATH}" "${USB_CHG_PATH}" "${KBD_TIMEOUT_PATH}")

_install_nopasswd() {
    # Install udev rule
    if [ -f "${UDEV_RULE_SRC}" ]; then
        cp "${UDEV_RULE_SRC}" "${UDEV_RULE_DEST}"
        chmod 644 "${UDEV_RULE_DEST}"
    fi

    # Reload udev and apply immediately
    udevadm control --reload-rules 2>/dev/null || true
    udevadm trigger --subsystem-match=platform 2>/dev/null || true
    udevadm trigger --subsystem-match=firmware 2>/dev/null || true

    # Apply permissions now (don't wait for reboot)
    for F in "${ALL_SYSFS_PATHS[@]}"; do
        if [ -e "${F}" ]; then
            chgrp "${GROUP}" "${F}" 2>/dev/null || true
            chmod 664 "${F}" 2>/dev/null || true
        fi
    done

    # Install sudoers fallback (non-interactive sudo tee for specific sysfs paths only)
    {
        echo "# DAMX Profile Manager - acesso sem senha aos controles do hardware Acer"
        echo "# Gerado por setup_extension.sh - permite apenas escrita nos arquivos listados"
        for F in "${ALL_SYSFS_PATHS[@]}"; do
            if [ -e "${F}" ]; then
                echo "ALL ALL=(root) NOPASSWD: ${TEE_PATH} ${F}"
            fi
        done
    } > "${SUDOERS_DEST}"
    chmod 440 "${SUDOERS_DEST}"
    # Validate - remove if invalid
    visudo -c -f "${SUDOERS_DEST}" 2>/dev/null || { rm -f "${SUDOERS_DEST}"; echo "Aviso: sudoers inválido, removido"; }
}

if [ "$EUID" -eq 0 ]; then
    _install_nopasswd
    echo -e "${GREEN}✓ Acesso sem senha configurado (udev + sudoers)!${NC}"
else
    if command -v sudo &>/dev/null; then
        echo -e "${YELLOW}  Precisamos de sudo UMA VEZ para configurar o acesso permanente sem senha.${NC}"
        sudo bash -c "
            GROUP='${GROUP}'
            UDEV_RULE_SRC='${UDEV_RULE_SRC}'
            UDEV_RULE_DEST='${UDEV_RULE_DEST}'
            SUDOERS_DEST='${SUDOERS_DEST}'
            TEE_PATH='${TEE_PATH}'
            PROFILE_PATH='${PROFILE_PATH}'
            FAN_PATH='${FAN_PATH}'
            FAN_ALT='${FAN_ALT}'
            BAT_LIMIT_PATH='${BAT_LIMIT_PATH}'
            BAT_CAL_PATH='${BAT_CAL_PATH}'
            USB_CHG_PATH='${USB_CHG_PATH}'
            KBD_TIMEOUT_PATH='${KBD_TIMEOUT_PATH}'
            [ -f \"\${UDEV_RULE_SRC}\" ] && cp \"\${UDEV_RULE_SRC}\" \"\${UDEV_RULE_DEST}\" && chmod 644 \"\${UDEV_RULE_DEST}\"
            udevadm control --reload-rules 2>/dev/null || true
            udevadm trigger --subsystem-match=platform 2>/dev/null || true
            udevadm trigger --subsystem-match=firmware 2>/dev/null || true
            for F in \"\${PROFILE_PATH}\" \"\${FAN_PATH}\" \"\${FAN_ALT}\" \"\${BAT_LIMIT_PATH}\" \"\${BAT_CAL_PATH}\" \"\${USB_CHG_PATH}\" \"\${KBD_TIMEOUT_PATH}\"; do
                [ -e \"\${F}\" ] && chgrp \"\${GROUP}\" \"\${F}\" 2>/dev/null && chmod 664 \"\${F}\" 2>/dev/null || true
            done
            {
                echo '# DAMX Profile Manager - acesso sem senha aos controles do hardware Acer'
                for F in \"\${PROFILE_PATH}\" \"\${FAN_PATH}\" \"\${FAN_ALT}\" \"\${BAT_LIMIT_PATH}\" \"\${BAT_CAL_PATH}\" \"\${USB_CHG_PATH}\" \"\${KBD_TIMEOUT_PATH}\"; do
                    [ -e \"\${F}\" ] && echo \"ALL ALL=(root) NOPASSWD: \${TEE_PATH} \${F}\"
                done
            } > \"\${SUDOERS_DEST}\"
            chmod 440 \"\${SUDOERS_DEST}\"
            visudo -c -f \"\${SUDOERS_DEST}\" 2>/dev/null || { rm -f \"\${SUDOERS_DEST}\"; echo 'sudoers inválido, removido'; }
        " && echo -e "${GREEN}✓ Acesso sem senha configurado (udev + sudoers)!${NC}" \
          || echo -e "${RED}✗ Falha ao configurar acesso sem senha. Execute: sudo python3 ${SCRIPT_DIR}/damx_setup_nopasswd.py${NC}"
    else
        echo -e "${RED}✗ sudo não encontrado. Execute o script como root.${NC}"
    fi
fi

# Resolve target user/home even when invoked with sudo
REAL_USER="${SUDO_USER:-$USER}"
REAL_HOME="$(getent passwd "$REAL_USER" | cut -d: -f6)"
[ -z "$REAL_HOME" ] && REAL_HOME="$HOME"

# --------------------------------------------------------------------
# [2/5] Instalar atalhos de comando
# --------------------------------------------------------------------
echo -e "${YELLOW}[2/5] Instalando atalhos de comando (damx-manager / damx-profile)...${NC}"
mkdir -p "$REAL_HOME/.local/bin"
cat > "$REAL_HOME/.local/bin/damx-manager" <<EOF
#!/bin/bash
export QT_QPA_PLATFORM="\${QT_QPA_PLATFORM:-wayland;xcb}"
exec python3 "${SCRIPT_DIR}/damx_gui.py" "\$@"
EOF
chmod +x "$REAL_HOME/.local/bin/damx-manager"

cat > "$REAL_HOME/.local/bin/damx-profile" <<EOF
#!/bin/bash
exec python3 "${SCRIPT_DIR}/damx_cli.py" "\$@"
EOF
chmod +x "$REAL_HOME/.local/bin/damx-profile"
chown -R "${REAL_USER}:${REAL_USER}" "$REAL_HOME/.local/bin" 2>/dev/null || true
echo -e "${GREEN}✓ Comandos instalados em $REAL_HOME/.local/bin/${NC}"

# --------------------------------------------------------------------
# [3/5] Menu de Aplicativos
# --------------------------------------------------------------------
echo -e "${YELLOW}[3/5] Instalando atalho no Menu de Aplicativos do Linux...${NC}"
DESKTOP_DIR="$REAL_HOME/.local/share/applications"
mkdir -p "$DESKTOP_DIR"
DESKTOP_FILE="${DESKTOP_DIR}/damx-manager.desktop"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=DAMX - Curvas & Perfis
GenericName=Gerenciador de Fans e Perfis Térmicos
Comment=Curvas de ventoinha acústicas e perfis automáticos por aplicativo para Acer Nitro e Predator
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "${SCRIPT_DIR}/damx_gui.py"
Icon=${ICON_PATH}
Terminal=false
Categories=Settings;System;HardwareSettings;Utility;
Keywords=acer;nitro;predator;fan;cooling;performance;damx;linuwu;
StartupNotify=true
EOF
chmod +x "$DESKTOP_FILE"
chown "${REAL_USER}:${REAL_USER}" "$DESKTOP_FILE" 2>/dev/null || true
update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
echo -e "${GREEN}✓ Atalho instalado no menu do sistema!${NC}"

# --------------------------------------------------------------------
# [4/5] Inicialização automática em segundo plano
# --------------------------------------------------------------------
echo -e "${YELLOW}[4/5] Configurando inicialização automática em segundo plano...${NC}"
AUTOSTART_DIR="$REAL_HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"
AUTOSTART_FILE="${AUTOSTART_DIR}/damx-profile-manager.desktop"
cat > "$AUTOSTART_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=DAMX Profile & Fan Curve Manager
Comment=Curvas acusticas e perfis por app para Acer Nitro/Predator
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "${SCRIPT_DIR}/damx_gui.py" --minimized
Icon=${ICON_PATH}
Terminal=false
Categories=Utility;System;
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
StartupNotify=false
EOF
chmod +x "$AUTOSTART_FILE"
chown -R "${REAL_USER}:${REAL_USER}" "$AUTOSTART_DIR" 2>/dev/null || true
echo -e "${GREEN}✓ Inicialização automática em segundo plano configurada!${NC}"

# --------------------------------------------------------------------
# [5/5] Resumo
# --------------------------------------------------------------------
echo ""
echo -e "${GREEN}================================================================${NC}"
echo -e "${GREEN}        Instalação e Integração Concluídas com Sucesso!         ${NC}"
echo -e "${GREEN}================================================================${NC}"
echo -e "O aplicativo agora está acessível:"
echo -e "  • No seu ${BLUE}Menu de Aplicativos${NC} procurando por: ${BLUE}DAMX - Curvas & Perfis${NC}"
echo -e "  • Pelo terminal: ${BLUE}damx-manager${NC}"
echo -e "  • CLI: ${BLUE}damx-profile status${NC} ou ${BLUE}damx-profile curve status${NC}"
echo -e ""
echo -e "${GREEN}✓ Troca de modos de desempenho NÃO solicitará mais senha!${NC}"
echo ""
