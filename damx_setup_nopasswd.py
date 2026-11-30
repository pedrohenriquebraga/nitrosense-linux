#!/usr/bin/env python3
"""
DAMX Passwordless Setup Helper
Installs udev rules and sudoers snippet so that platform profile and fan speed
can be changed without being prompted for a password every time.

Run once with: sudo python3 damx_setup_nopasswd.py
Or use setup_extension.sh which calls this automatically.
"""

import os
import sys
import subprocess
import shutil
import stat

UDEV_RULE_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "99-damx-acerdev.rules")
UDEV_RULE_DEST = "/etc/udev/rules.d/99-damx-acerdev.rules"

SUDOERS_DEST = "/etc/sudoers.d/damx-nopasswd"

PROFILE_PATH = "/sys/firmware/acpi/platform_profile"
PROFILE_CLASS_PATH = "/sys/class/platform-profile/platform-profile-0/profile"
PROFILE_DEV_PATH = "/sys/devices/platform/acer-wmi/platform-profile/platform-profile-0/profile"
FAN_SPEED_PATH = "/sys/devices/platform/acer-wmi/nitro_sense/fan_speed"
FAN_SPEED_ALT  = "/sys/devices/platform/acer-wmi/fan_speed"

GROUP = "linuwu_sense"


def run(cmd, check=True):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"  [!] Command failed: {' '.join(cmd)}")
        print(f"      stderr: {result.stderr.strip()}")
    return result


def is_root():
    return os.geteuid() == 0


def install_udev_rule():
    print("[1/4] Instalando regra udev para controle sem senha...")
    if not os.path.exists(UDEV_RULE_SRC):
        print(f"  [!] Arquivo de regra udev não encontrado: {UDEV_RULE_SRC}")
        return False
    shutil.copy2(UDEV_RULE_SRC, UDEV_RULE_DEST)
    os.chmod(UDEV_RULE_DEST, 0o644)
    print(f"  [+] Regra instalada em {UDEV_RULE_DEST}")
    return True


def reload_udev():
    print("[2/4] Recarregando udev e aplicando regras...")
    run(["udevadm", "control", "--reload-rules"])
    run(["udevadm", "trigger", "--subsystem-match=platform"])
    run(["udevadm", "trigger", "--subsystem-match=firmware"])
    print("  [+] udev recarregado")


def apply_permissions_now():
    """Apply group/permissions immediately without waiting for reboot."""
    print("[3/4] Aplicando permissões imediatamente nos arquivos sysfs...")
    targets = [PROFILE_PATH, PROFILE_CLASS_PATH, PROFILE_DEV_PATH, FAN_SPEED_PATH, FAN_SPEED_ALT]
    for path in targets:
        if os.path.exists(path):
            try:
                # Set group
                r = run(["chgrp", GROUP, path], check=False)
                if r.returncode != 0:
                    print(f"  [~] chgrp {GROUP} {path} falhou (pode ser normal se já correto)")
                # Set permissions: owner=rw, group=rw, other=r
                run(["chmod", "664", path], check=False)
                print(f"  [+] {path} → grupo '{GROUP}', permissão 664")
            except Exception as e:
                print(f"  [!] Erro em {path}: {e}")
        else:
            print(f"  [~] {path} não existe neste sistema (ignorando)")


def install_sudoers_fallback():
    """
    Install a minimal sudoers snippet as a fallback for systems where udev
    can't persist across reboots (e.g. read-only /sys at boot).
    Only allows writing to the specific sysfs files, not arbitrary commands.
    """
    print("[4/4] Instalando regra sudoers como fallback de segurança...")
    tee_path = shutil.which("tee") or "/usr/bin/tee"

    rules = []
    for path in [PROFILE_PATH, PROFILE_CLASS_PATH, PROFILE_DEV_PATH, FAN_SPEED_PATH, FAN_SPEED_ALT]:
        if os.path.exists(path):
            rules.append(f"ALL ALL=(root) NOPASSWD: {tee_path} {path}")
    for cpu_path in [
        "/sys/devices/system/cpu/intel_pstate/no_turbo",
        "/sys/devices/system/cpu/cpufreq/boost",
    ]:
        if os.path.exists(cpu_path):
            rules.append(f"ALL ALL=(root) NOPASSWD: {tee_path} {cpu_path}")
    import glob as _glob
    for epp_path in sorted(_glob.glob("/sys/devices/system/cpu/cpufreq/policy*/energy_performance_preference")):
        rules.append(f"ALL ALL=(root) NOPASSWD: {tee_path} {epp_path}")

    if not rules:
        print("  [~] Nenhum arquivo sysfs encontrado para regra sudoers")
        return

    content = "# DAMX Profile Manager - acesso sem senha aos controles do hardware Acer\n"
    content += "# Gerado por damx_setup_nopasswd.py - NÃO EDITE MANUALMENTE\n"
    content += "\n".join(rules) + "\n"

    with open(SUDOERS_DEST, "w") as f:
        f.write(content)
    os.chmod(SUDOERS_DEST, 0o440)

    # Validate with visudo
    r = run(["visudo", "-c", "-f", SUDOERS_DEST], check=False)
    if r.returncode == 0:
        print(f"  [+] Regra sudoers instalada em {SUDOERS_DEST}")
    else:
        print(f"  [!] Erro de validação sudoers: {r.stderr.strip()}")
        os.remove(SUDOERS_DEST)


def main():
    if not is_root():
        print("Erro: este script precisa ser executado como root (sudo).")
        print(f"  Execute: sudo python3 {os.path.basename(__file__)}")
        sys.exit(1)

    print("=" * 60)
    print("DAMX - Configuração de Acesso Sem Senha ao Hardware")
    print("=" * 60)
    print()

    install_udev_rule()
    reload_udev()
    apply_permissions_now()
    install_sudoers_fallback()

    print()
    print("=" * 60)
    print("✓ Configuração concluída!")
    print("  O DAMX Profile Manager agora pode alterar modos de desempenho")
    print("  e controlar as fans SEM solicitar senha ao usuário.")
    print()
    print("  As permissões são restauradas automaticamente no boot")
    print("  pela regra udev instalada em:")
    print(f"  {UDEV_RULE_DEST}")
    print("=" * 60)


if __name__ == "__main__":
    main()
