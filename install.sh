#!/usr/bin/env bash
# ==============================================================================
#  DAMX ProfileManager — Instalador standalone
#  Instala o gerenciador de curvas acústicas e perfis por app de forma
#  completamente independente do DAMX original (GUI .NET / Daemon).
#
#  O que este script faz:
#    1. Verifica dependências (Python 3, PyQt6, PyQt6-Network)
#    2. Opcionalmente compila e instala o driver Linuwu-Sense incluído
#    2. Cria o grupo de hardware 'linuwu_sense' e adiciona o usuário
#    3. Instala regra udev para acesso permanente ao hardware sem senha
#    4. Instala fallback sudoers para escrita nos sysfs necessários
#    5. Cria launchers ~/.local/bin/damx-manager e damx-profile
#    6. Instala atalho no Menu de Aplicativos do Linux
#    7. Configura inicialização automática em segundo plano
#    8. (Opcional) Instala o widget Plasmoid do KDE
#
#  Uso:
#    ./install.sh                 # abre o menu de instalação
#    ./install.sh --install       # instala/atualiza o app
#    ./install.sh --uninstall     # remove o app e o driver
#    ./install.sh --reinstall     # remove e instala novamente
# ==============================================================================

set -euo pipefail

# ── Cores ─────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

ok()   { echo -e "${GREEN}  ✓ $*${NC}"; }
info() { echo -e "${BLUE}  ➜ $*${NC}"; }
warn() { echo -e "${YELLOW}  ⚠ $*${NC}"; }
err()  { echo -e "${RED}  ✗ $*${NC}" >&2; }
step() { echo -e "\n${BOLD}${CYAN}[$1]${NC} ${BOLD}$2${NC}"; }

# ── Caminhos ──────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ICON_PATH="${SCRIPT_DIR}/icon.png"
[ -f "$ICON_PATH" ] || ICON_PATH=""

GROUP="linuwu_sense"
UDEV_RULE_SRC="${SCRIPT_DIR}/99-damx-acerdev.rules"
UDEV_RULE_DEST="/etc/udev/rules.d/99-damx-acerdev.rules"
SUDOERS_DEST="/etc/sudoers.d/damx-nopasswd"

# sysfs alvos que o app pode precisar escrever
SYSFS_TARGETS=(
    "/sys/firmware/acpi/platform_profile"
    "/sys/class/platform-profile/platform-profile-0/profile"
    "/sys/devices/platform/acer-wmi/nitro_sense/fan_speed"
    "/sys/devices/platform/acer-wmi/fan_speed"
    "/sys/devices/platform/acer-wmi/nitro_sense/battery_limiter"
    "/sys/devices/platform/acer-wmi/nitro_sense/battery_calibration"
    "/sys/devices/platform/acer-wmi/nitro_sense/usb_charging"
    "/sys/devices/platform/acer-wmi/nitro_sense/backlight_timeout"
)

# ── Flags de linha de comando ─────────────────────────────────────────────────
OPT_NO_AUTOSTART=0
OPT_NO_PLASMOID=0
OPT_NONINTERACTIVE=0
OPT_SKIP_DRIVER=0
ACTION="menu"

for arg in "$@"; do
    case "$arg" in
        --install)         ACTION="install" ;;
        --uninstall)       ACTION="uninstall" ;;
        --reinstall)       ACTION="reinstall" ;;
        --no-autostart)    OPT_NO_AUTOSTART=1 ;;
        --no-plasmoid)     OPT_NO_PLASMOID=1 ;;
        --non-interactive|-y) OPT_NONINTERACTIVE=1 ;;
        --skip-driver)    OPT_SKIP_DRIVER=1 ;;
        --help|-h)
            echo "Uso: $0 [--install|--uninstall|--reinstall] [--skip-driver] [--no-autostart] [--no-plasmoid] [-y]"
            exit 0
            ;;
        *) err "Opção desconhecida: $arg"; exit 2 ;;
    esac
done

# ── Usuário real (mesmo com sudo) ─────────────────────────────────────────────
REAL_USER="${SUDO_USER:-${USER:-$(id -un)}}"
REAL_HOME="$(getent passwd "$REAL_USER" 2>/dev/null | cut -d: -f6 || echo "$HOME")"
[ -n "$REAL_HOME" ] || REAL_HOME="$HOME"
APP_DIR="${REAL_HOME}/.local/share/damx-profile-manager"
ICON_PATH="${APP_DIR}/icon.png"

# ── Funções utilitárias ───────────────────────────────────────────────────────

prompt_yn() {
    # prompt_yn "Pergunta?" [default: y/n]
    local question="$1" default="${2:-y}"
    [ "$OPT_NONINTERACTIVE" -eq 1 ] && { [[ "$default" == "y" ]] && return 0 || return 1; }
    local yn
    while true; do
        read -r -p "  $question [${default^^}/$([ "$default" == "y" ] && echo n || echo Y)] " yn
        yn="${yn:-$default}"
        case "${yn,,}" in y|yes) return 0 ;; n|no) return 1 ;; esac
    done
}

run_as_root() {
    # Runs a command block as root; re-executes with sudo if needed
    if [ "$EUID" -eq 0 ]; then
        bash -c "$1"
    elif command -v sudo &>/dev/null; then
        sudo bash -c "$1"
    else
        err "sudo não encontrado. Execute o script como root."
        return 1
    fi
}

python3_bin() {
    # Prefer python3.x > python3 > python
    for p in python3 python3.14 python3.13 python3.12 python3.11 python; do
        if command -v "$p" &>/dev/null; then
            echo "$p"; return
        fi
    done
    echo "python3"
}

PYTHON="$(python3_bin)"

# ══════════════════════════════════════════════════════════════════════════════
#  BANNER
# ══════════════════════════════════════════════════════════════════════════════
print_banner() {
    echo -e "${BOLD}${BLUE}"
    echo "  ╔══════════════════════════════════════════════════════════╗"
    echo "  ║   DAMX ProfileManager — Instalador Standalone           ║"
    echo "  ║   Curvas Acústicas de Fan & Perfis por Aplicativo       ║"
    echo "  ╚══════════════════════════════════════════════════════════╝${NC}"
    echo -e "  ${CYAN}Usuário:${NC} ${REAL_USER}  │  ${CYAN}Home:${NC} ${REAL_HOME}"
    echo -e "  ${CYAN}Pasta do app:${NC} ${SCRIPT_DIR}"
    echo ""
}

# ══════════════════════════════════════════════════════════════════════════════
#  DESINSTALAÇÃO
# ══════════════════════════════════════════════════════════════════════════════
do_uninstall() {
    echo -e "\n${BOLD}${RED}Desinstalando DAMX ProfileManager…${NC}\n"

    local driver_uninstaller="${APP_DIR}/drivers/install-driver.sh"
    [ -x "$driver_uninstaller" ] || driver_uninstaller="${SCRIPT_DIR}/drivers/install-driver.sh"
    if [ -x "$driver_uninstaller" ]; then
        "$driver_uninstaller" --uninstall || warn "Não foi possível remover completamente o driver Linuwu-Sense"
    fi

    # Autostart
    rm -f "${REAL_HOME}/.config/autostart/damx-profile-manager.desktop"
    ok "Autostart removido"

    # Menu
    rm -f "${REAL_HOME}/.local/share/applications/damx-manager.desktop"
    update-desktop-database "${REAL_HOME}/.local/share/applications" 2>/dev/null || true
    ok "Atalho do menu removido"

    # Launchers
    rm -f "${REAL_HOME}/.local/bin/damx-manager" "${REAL_HOME}/.local/bin/damx-profile"
    rm -rf "${APP_DIR}"
    ok "Launchers removidos"

    # Plasmoid
    if command -v kpackagetool6 &>/dev/null; then
        kpackagetool6 --remove --type Plasma/Applet com.damx.nitrosense 2>/dev/null && ok "Widget KDE removido" || true
    elif command -v kpackagetool5 &>/dev/null; then
        kpackagetool5 --remove --type Plasma/Applet com.damx.nitrosense 2>/dev/null && ok "Widget KDE removido" || true
    fi

    # udev + sudoers (precisa de root)
    run_as_root "
        rm -f '${UDEV_RULE_DEST}' '${SUDOERS_DEST}'
        udevadm control --reload-rules 2>/dev/null || true
        udevadm trigger --subsystem-match=platform 2>/dev/null || true
        echo '  Regras udev e sudoers removidas'
    " && ok "Regras de sistema removidas"

    echo -e "\n${GREEN}Desinstalação concluída.${NC}"
}

do_install() {
    check_dependencies
    install_driver
    setup_group
    setup_hardware_access
    install_launchers
    install_menu_entry
    install_autostart
    install_plasmoid
    print_summary
}

show_setup_menu() {
    while true; do
        echo -e "  ${BOLD}Escolha uma ação:${NC}"
        echo "  1) Instalar / atualizar o app"
        echo "  2) Desinstalar o app e o driver Linuwu-Sense"
        echo "  3) Reinstalar (desinstalar e instalar novamente)"
        echo "  4) Sair"
        read -r -p "Opção [1-4]: " choice || { echo; return 0; }
        case "$choice" in
            1) do_install; return ;;
            2) do_uninstall; return ;;
            3)
                do_uninstall
                do_install
                return
                ;;
            4) return 0 ;;
            *) warn "Opção inválida. Escolha de 1 a 4." ;;
        esac
    done
}

install_driver() {
    step "2/8" "Driver nativo Linuwu-Sense"
    if [ "$OPT_SKIP_DRIVER" -eq 1 ]; then
        warn "Driver pulado (--skip-driver)"
        return 0
    fi
    if ! prompt_yn "Compilar e instalar o driver Linuwu-Sense para o kernel atual?"; then
        warn "Driver pulado; os controles de fan dependem de um driver compatível já instalado"
        return 0
    fi
    "${SCRIPT_DIR}/drivers/install-driver.sh"
    ok "Driver Linuwu-Sense instalado"
}

# ══════════════════════════════════════════════════════════════════════════════
#  VERIFICAÇÃO DE DEPENDÊNCIAS
# ══════════════════════════════════════════════════════════════════════════════
check_dependencies() {
    step "1/8" "Verificando dependências"

    local missing=()

    # Python 3.10+
    if ! command -v "$PYTHON" &>/dev/null; then
        missing+=("python3")
    else
        local pyver
        pyver=$("$PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
        local pymajor pyminor
        pymajor="${pyver%%.*}"; pyminor="${pyver##*.}"
        if [ "$pymajor" -lt 3 ] || { [ "$pymajor" -eq 3 ] && [ "$pyminor" -lt 10 ]; }; then
            err "Python ${pyver} encontrado, mas é necessário Python ≥ 3.10"
            missing+=("python3>=3.10")
        else
            ok "Python ${pyver} (${PYTHON})"
        fi
    fi

    # PyQt6
    if ! "$PYTHON" -c "import PyQt6" &>/dev/null 2>&1; then
        missing+=("python3-pyqt6  ou  pip install PyQt6")
    else
        local qtver
        qtver=$("$PYTHON" -c "from PyQt6.QtCore import QT_VERSION_STR; print(QT_VERSION_STR)" 2>/dev/null || echo "?")
        ok "PyQt6 (Qt ${qtver})"
    fi

    # PyQt6.QtNetwork (usado pelo IPC local socket)
    if ! "$PYTHON" -c "from PyQt6.QtNetwork import QLocalServer" &>/dev/null 2>&1; then
        missing+=("python3-pyqt6  (módulo QtNetwork ausente)")
    else
        ok "PyQt6.QtNetwork"
    fi

    if [ ${#missing[@]} -gt 0 ]; then
        echo ""
        err "Dependências faltando:"
        for dep in "${missing[@]}"; do
            echo -e "    ${RED}•${NC} ${dep}"
        done
        echo ""
        echo -e "  Instale com: ${CYAN}sudo apt install python3-pyqt6${NC}  ou  ${CYAN}pip install PyQt6${NC}"
        echo ""
        if ! prompt_yn "Continuar mesmo assim? (o app pode não funcionar)"; then
            exit 1
        fi
    fi
}

# ══════════════════════════════════════════════════════════════════════════════
#  GRUPO DE HARDWARE
# ══════════════════════════════════════════════════════════════════════════════
setup_group() {
    step "3/8" "Configurando grupo de hardware '${GROUP}'"

    run_as_root "
        if ! getent group '${GROUP}' &>/dev/null; then
            groupadd --system '${GROUP}'
            echo '  Grupo ${GROUP} criado'
        fi
        if ! id -nG '${REAL_USER}' | grep -qw '${GROUP}'; then
            usermod -aG '${GROUP}' '${REAL_USER}'
            echo '  Usuário ${REAL_USER} adicionado ao grupo ${GROUP}'
        else
            echo '  Usuário ${REAL_USER} já está no grupo ${GROUP}'
        fi
    "
    ok "Grupo '${GROUP}' configurado (re-login necessário para ativar)"
}

# ══════════════════════════════════════════════════════════════════════════════
#  UDEV + SUDOERS (acesso sem senha ao hardware)
# ══════════════════════════════════════════════════════════════════════════════
setup_hardware_access() {
    step "4/8" "Configurando acesso sem senha ao hardware (udev + sudoers)"

    local tee_path
    tee_path="$(command -v tee || echo /usr/bin/tee)"

    # Monta o bloco sudoers dinamicamente (só para paths que existem)
    local sudoers_lines=(
        "# DAMX ProfileManager — acesso sem senha aos controles do hardware Acer"
        "# Gerado por install.sh — NÃO EDITE MANUALMENTE"
    )

    for sysfs in "${SYSFS_TARGETS[@]}"; do
        [ -e "$sysfs" ] && sudoers_lines+=("ALL ALL=(root) NOPASSWD: ${tee_path} ${sysfs}")
    done

    # CPU Turbo / EPP (opcional, apenas se gerenciamento de energia estiver ativo)
    for cpu_path in \
        "/sys/devices/system/cpu/intel_pstate/no_turbo" \
        "/sys/devices/system/cpu/cpufreq/boost"; do
        [ -e "$cpu_path" ] && sudoers_lines+=("ALL ALL=(root) NOPASSWD: ${tee_path} ${cpu_path}")
    done

    for epp in /sys/devices/system/cpu/cpufreq/policy*/energy_performance_preference; do
        [ -e "$epp" ] && sudoers_lines+=("ALL ALL=(root) NOPASSWD: ${tee_path} ${epp}")
    done

    local sudoers_content
    sudoers_content="$(printf '%s\n' "${sudoers_lines[@]}")"

    run_as_root "
        # udev rule
        if [ -f '${UDEV_RULE_SRC}' ]; then
            cp '${UDEV_RULE_SRC}' '${UDEV_RULE_DEST}'
            chmod 644 '${UDEV_RULE_DEST}'
            echo '  Regra udev instalada em ${UDEV_RULE_DEST}'
        else
            echo '  AVISO: ${UDEV_RULE_SRC} não encontrado — pulando regra udev'
        fi

        # Recarrega udev e aplica permissões imediatamente
        udevadm control --reload-rules 2>/dev/null || true
        udevadm trigger --subsystem-match=platform 2>/dev/null || true
        udevadm trigger --subsystem-match=firmware 2>/dev/null || true

        for F in ${SYSFS_TARGETS[*]}; do
            if [ -e \"\$F\" ]; then
                chgrp '${GROUP}' \"\$F\" 2>/dev/null || true
                chmod 664 \"\$F\" 2>/dev/null || true
                echo \"  \$F → grupo '${GROUP}', permissão 664\"
            fi
        done

        # sudoers
        printf '%s\n' $(printf '%q ' "${sudoers_lines[@]}") > '${SUDOERS_DEST}'
        chmod 440 '${SUDOERS_DEST}'
        if visudo -c -f '${SUDOERS_DEST}' 2>/dev/null; then
            echo '  Sudoers instalado em ${SUDOERS_DEST}'
        else
            rm -f '${SUDOERS_DEST}'
            echo '  AVISO: sudoers inválido, removido (permissões via udev serão suficientes)'
        fi
    " || warn "Falha ao configurar acesso sem senha — o app pode pedir senha ao mudar modos"

    ok "Acesso ao hardware configurado"
}

# ══════════════════════════════════════════════════════════════════════════════
#  LAUNCHERS ~/.local/bin
# ══════════════════════════════════════════════════════════════════════════════
install_launchers() {
    step "5/8" "Instalando launchers de comando"

    install_application_files
    mkdir -p "${REAL_HOME}/.local/bin"

    cat > "${REAL_HOME}/.local/bin/damx-manager" << LAUNCHER
#!/usr/bin/env bash
# DAMX ProfileManager GUI launcher
export QT_QPA_PLATFORM="\${QT_QPA_PLATFORM:-wayland;xcb}"
exec ${PYTHON} "${APP_DIR}/damx_gui.py" "\$@"
LAUNCHER
    chmod +x "${REAL_HOME}/.local/bin/damx-manager"

    cat > "${REAL_HOME}/.local/bin/damx-profile" << LAUNCHER
#!/usr/bin/env bash
# DAMX ProfileManager CLI launcher
exec ${PYTHON} "${APP_DIR}/damx_cli.py" "\$@"
LAUNCHER
    chmod +x "${REAL_HOME}/.local/bin/damx-profile"

    chown "${REAL_USER}:${REAL_USER}" \
        "${REAL_HOME}/.local/bin/damx-manager" \
        "${REAL_HOME}/.local/bin/damx-profile" 2>/dev/null || true

    # PATH hint
    if [[ ":$PATH:" != *":${REAL_HOME}/.local/bin:"* ]]; then
        warn "~/.local/bin não está no PATH. Adicione ao ~/.bashrc ou ~/.profile:"
        echo -e "       ${CYAN}export PATH=\"\$HOME/.local/bin:\$PATH\"${NC}"
    fi

    ok "damx-manager  →  ${REAL_HOME}/.local/bin/damx-manager"
    ok "damx-profile  →  ${REAL_HOME}/.local/bin/damx-profile"
}

install_application_files() {
    info "Instalando módulos próprios em ${APP_DIR}"
    mkdir -p "$APP_DIR"
    local files=(damx_gui.py damx_cli.py damx_core.py damx_fancurve.py damx_autoprofile.py damx_i18n.py
                 damx_games.py damx_easyeffects.py
                 damx_setup_nopasswd.py fan_curves.json app_rules.json 99-damx-acerdev.rules)
    for file in "${files[@]}"; do
        [ -f "${SCRIPT_DIR}/${file}" ] || { err "Arquivo necessário ausente: ${file}"; return 1; }
        install -m 644 "${SCRIPT_DIR}/${file}" "${APP_DIR}/${file}"
    done
    if [ -f "${SCRIPT_DIR}/icon.png" ]; then install -m 644 "${SCRIPT_DIR}/icon.png" "${APP_DIR}/icon.png"; fi
    if [ -d "${SCRIPT_DIR}/plasmoid" ]; then
        rm -rf "${APP_DIR}/plasmoid"
        cp -a "${SCRIPT_DIR}/plasmoid" "${APP_DIR}/plasmoid"
        # Plasma's executable data source does not inherit a reliable PATH
        # from graphical login sessions. Embed this user's launcher path.
        local widget_qml="${APP_DIR}/plasmoid/com.damx.nitrosense/contents/ui/main.qml"
        if [ -f "$widget_qml" ]; then
            sed -i "s|property string managerCommand: \"damx-manager\"|property string managerCommand: \"${REAL_HOME}/.local/bin/damx-manager\"|" "$widget_qml"
        fi
    fi
    if [ -d "${SCRIPT_DIR}/drivers" ]; then
        rm -rf "${APP_DIR}/drivers"
        cp -a "${SCRIPT_DIR}/drivers" "${APP_DIR}/drivers"
    fi
    chown -R "${REAL_USER}:${REAL_USER}" "$APP_DIR" 2>/dev/null || true
}

# ══════════════════════════════════════════════════════════════════════════════
#  MENU DE APLICATIVOS
# ══════════════════════════════════════════════════════════════════════════════
install_menu_entry() {
    step "6/8" "Instalando atalho no Menu de Aplicativos"

    local desktop_dir="${REAL_HOME}/.local/share/applications"
    mkdir -p "$desktop_dir"

    local icon_line=""
    [ -f "$ICON_PATH" ] && icon_line="Icon=${ICON_PATH}"

    cat > "${desktop_dir}/damx-manager.desktop" << DESKTOP
[Desktop Entry]
Type=Application
Name=DAMX - Curvas & Perfis
GenericName=Gerenciador de Fans e Perfis Térmicos
Comment=Curvas de ventoinha acústicas e perfis automáticos por aplicativo para Acer Nitro e Predator
Exec=env QT_QPA_PLATFORM="wayland;xcb" ${PYTHON} "${APP_DIR}/damx_gui.py" %u
${icon_line}
Terminal=false
Categories=Settings;System;HardwareSettings;Utility;
Keywords=acer;nitro;predator;fan;cooling;performance;damx;
StartupNotify=true
Actions=Eco;Silenciosa;Normal;Desempenho;

[Desktop Action Eco]
Name=Modo Eco (Economia)
Exec=env QT_QPA_PLATFORM="wayland;xcb" ${PYTHON} "${APP_DIR}/damx_gui.py" --set-mode eco

[Desktop Action Silenciosa]
Name=Modo Silencioso
Exec=env QT_QPA_PLATFORM="wayland;xcb" ${PYTHON} "${APP_DIR}/damx_gui.py" --set-mode quiet

[Desktop Action Normal]
Name=Modo Normal (Balanced)
Exec=env QT_QPA_PLATFORM="wayland;xcb" ${PYTHON} "${APP_DIR}/damx_gui.py" --set-mode balanced

[Desktop Action Desempenho]
Name=Modo Desempenho
Exec=env QT_QPA_PLATFORM="wayland;xcb" ${PYTHON} "${APP_DIR}/damx_gui.py" --set-mode balanced-performance
DESKTOP

    chmod +x "${desktop_dir}/damx-manager.desktop"
    chown "${REAL_USER}:${REAL_USER}" "${desktop_dir}/damx-manager.desktop" 2>/dev/null || true
    update-desktop-database "$desktop_dir" 2>/dev/null || true

    ok "Atalho instalado no menu do sistema"
}

# ══════════════════════════════════════════════════════════════════════════════
#  INICIALIZAÇÃO AUTOMÁTICA
# ══════════════════════════════════════════════════════════════════════════════
install_autostart() {
    step "7/8" "Configurando inicialização automática em segundo plano"

    if [ "$OPT_NO_AUTOSTART" -eq 1 ]; then
        warn "Pulado (--no-autostart)"
        return
    fi

    if ! prompt_yn "Iniciar DAMX automaticamente ao logar? (segundo plano / bandeja)"; then
        warn "Inicialização automática pulada"
        return
    fi

    local autostart_dir="${REAL_HOME}/.config/autostart"
    mkdir -p "$autostart_dir"

    local icon_line=""
    [ -f "$ICON_PATH" ] && icon_line="Icon=${ICON_PATH}"

    cat > "${autostart_dir}/damx-profile-manager.desktop" << AUTOSTART
[Desktop Entry]
Type=Application
Name=DAMX Profile & Fan Curve Manager
Comment=Curvas acústicas e perfis por app para Acer Nitro/Predator
Exec=env QT_QPA_PLATFORM="wayland;xcb" ${PYTHON} "${APP_DIR}/damx_gui.py" --minimized
${icon_line}
Terminal=false
Categories=Utility;System;
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=4
StartupNotify=false
AUTOSTART

    chmod +x "${autostart_dir}/damx-profile-manager.desktop"
    chown -R "${REAL_USER}:${REAL_USER}" "$autostart_dir" 2>/dev/null || true

    ok "Inicialização automática configurada (delay: 4s)"
}

# ══════════════════════════════════════════════════════════════════════════════
#  WIDGET PLASMOID (KDE)
# ══════════════════════════════════════════════════════════════════════════════
install_plasmoid() {
    step "8/8" "Widget KDE Plasma (Plasmoid)"

    if [ "$OPT_NO_PLASMOID" -eq 1 ]; then
        warn "Pulado (--no-plasmoid)"
        return
    fi

    local plasmoid_dir="${APP_DIR}/plasmoid/com.damx.nitrosense"
    if [ ! -d "$plasmoid_dir" ]; then
        warn "Pasta do plasmoid não encontrada (${plasmoid_dir}) — pulando"
        return
    fi

    local kpkg=""
    command -v kpackagetool6 &>/dev/null && kpkg="kpackagetool6"
    command -v kpackagetool5 &>/dev/null && [ -z "$kpkg" ] && kpkg="kpackagetool5"

    if [ -z "$kpkg" ]; then
        warn "kpackagetool não encontrado — widget KDE não instalado"
        warn "Para instalar manualmente: kpackagetool6 --install ${plasmoid_dir} --type Plasma/Applet"
        return
    fi

    if ! prompt_yn "Instalar widget DAMX no painel do KDE Plasma?"; then
        warn "Widget KDE pulado"
        return
    fi

    # Remove versão anterior se existir
    "$kpkg" --remove --type Plasma/Applet com.damx.nitrosense 2>/dev/null || true
    if "$kpkg" --install "$plasmoid_dir" --type Plasma/Applet 2>/dev/null; then
        ok "Widget KDE instalado (com.damx.nitrosense)"
        info "Adicione ao painel: clique direito → Adicionar Widgets → 'DAMX'"
    else
        warn "Falha ao instalar widget KDE (pode já estar atualizado)"
    fi
}

# ══════════════════════════════════════════════════════════════════════════════
#  RESUMO FINAL
# ══════════════════════════════════════════════════════════════════════════════
print_summary() {
    echo ""
    echo -e "${BOLD}${GREEN}╔══════════════════════════════════════════════════════════╗"
    echo -e "║   Instalação concluída com sucesso!                      ║"
    echo -e "╚══════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "  ${BOLD}Como usar:${NC}"
    echo -e "    ${CYAN}damx-manager${NC}              → abre a interface gráfica"
    echo -e "    ${CYAN}damx-profile status${NC}        → status pelo terminal"
    echo -e "    ${CYAN}damx-profile curve status${NC}  → estado das curvas de fan"
    echo ""
    echo -e "  ${BOLD}Ou procure no menu do sistema:${NC} ${CYAN}DAMX - Curvas & Perfis${NC}"
    echo ""
    echo -e "  ${YELLOW}⚠  Se adicionou o usuário ao grupo '${GROUP}' agora,${NC}"
    echo -e "  ${YELLOW}   faça logout e login para ativar as permissões de hardware.${NC}"
    echo ""
}

# ══════════════════════════════════════════════════════════════════════════════
#  PONTO DE ENTRADA
# ══════════════════════════════════════════════════════════════════════════════
print_banner

case "$ACTION" in
    install) do_install ;;
    uninstall) do_uninstall ;;
    reinstall) do_uninstall; do_install ;;
    menu)
        if [ "$OPT_NONINTERACTIVE" -eq 1 ]; then
            do_install
        else
            show_setup_menu
        fi
        ;;
esac
