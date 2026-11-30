"""Small optional integration with EasyEffects' supported command line."""

import os
import shutil
import subprocess
from typing import List, Optional


FLATPAK_ID = "com.github.wwmm.easyeffects"


def _flatpak_installed() -> bool:
    flatpak = shutil.which("flatpak")
    if not flatpak:
        return False
    try:
        result = subprocess.run(
            [flatpak, "list", "--app", "--columns=application"],
            capture_output=True, text=True, timeout=3, check=False,
        )
        return FLATPAK_ID in result.stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return False


def get_easyeffects_command() -> Optional[List[str]]:
    native = shutil.which("easyeffects")
    if native:
        return [native]
    if _flatpak_installed():
        flatpak = shutil.which("flatpak")
        return [flatpak, "run", FLATPAK_ID]
    return None


def get_output_presets() -> List[str]:
    config_home = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    data_home = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    roots = [
        os.path.join(config_home, "easyeffects", "output"),
        os.path.join(os.path.expanduser("~/.var/app"), FLATPAK_ID, "config/easyeffects/output"),
        os.path.join(data_home, "easyeffects/output"),
    ]
    names = set()
    for root in roots:
        try:
            names.update(os.path.splitext(name)[0] for name in os.listdir(root)
                         if name.lower().endswith(".json") and os.path.isfile(os.path.join(root, name)))
        except OSError:
            continue
    return sorted(names, key=str.casefold)


def load_output_preset(name: str, timeout: float = 8.0) -> None:
    command = get_easyeffects_command()
    if not command:
        raise RuntimeError("EasyEffects não está instalado.")
    if not name or name not in get_output_presets():
        raise ValueError("O preset de saída selecionado não foi encontrado.")
    try:
        result = subprocess.run(command + ["--load-preset", name], capture_output=True,
                                text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("O EasyEffects demorou demais para carregar o preset.") from exc
    except OSError as exc:
        raise RuntimeError(f"Não foi possível iniciar o EasyEffects: {exc}") from exc
    if result.returncode != 0:
        details = (result.stderr or result.stdout).strip()
        raise RuntimeError(details or "O EasyEffects não conseguiu carregar o preset.")


def get_last_loaded_output_preset(timeout: float = 4.0) -> str:
    command = get_easyeffects_command()
    if not command:
        return ""
    try:
        result = subprocess.run(command + ["--last-loaded-preset", "output"],
                                capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    preset = result.stdout.strip() if result.returncode == 0 else ""
    return "" if preset.casefold() in ("", "none") else preset
