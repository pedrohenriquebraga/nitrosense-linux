#!/usr/bin/env python3
"""
DAMX Core Hardware & IPC Controller
Provides hardware detection, sysfs fan/profile controls and socket IPC for Acer Nitro/Predator.
"""

import os
import sys
import glob
import json
import socket
import logging
from logging.handlers import RotatingFileHandler
from typing import Dict, List, Optional, Tuple, Any


def get_damx_log_dir() -> str:
    """Return the persistent DAMX log directory, falling back to /tmp if unwritable."""
    primary = os.path.expanduser("~/.config/damx/logs")
    try:
        os.makedirs(primary, exist_ok=True)
        return primary
    except OSError:
        fallback = f"/tmp/damx-logs-{os.getuid()}"
        os.makedirs(fallback, exist_ok=True)
        return fallback


def get_damx_log_path() -> str:
    return os.path.join(get_damx_log_dir(), "damx.log")


def setup_damx_logging(level: int = logging.INFO) -> str:
    """Configure unified rotating file + console logging for all DAMX modules."""
    root = logging.getLogger()
    log_path = get_damx_log_path()
    if getattr(root, "_damx_logging_configured", False):
        return log_path

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root.setLevel(level)

    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in root.handlers):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)

    try:
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:
        pass

    root._damx_logging_configured = True
    return log_path


setup_damx_logging()
logger = logging.getLogger("DAMX-Core")

class DAMXHardwareController:
    SOCKET_PATH = "/var/run/DAMX.sock"
    
    def __init__(self):
        self.base_acer_wmi = "/sys/devices/platform/acer-wmi"
        self.nitro_sense_dir = f"{self.base_acer_wmi}/nitro_sense"
        self.fan_speed_path = self._find_fan_speed_path()
        self.profile_path = self._find_profile_path()
        self.profile_choices_path = self._find_profile_choices_path()
        self.hwmon_path = self._find_hwmon_path()
        self.power_supply_path = self._find_power_supply_path()
        self.battery_dir = self._find_battery_dir()
        self._software_profile: str = "balanced"

    def is_linuwu_driver_active(self) -> bool:
        """Return True if linuwu_sense WMI/platform-profile interfaces are present."""
        return os.path.exists(self.nitro_sense_dir) or os.path.exists(self.profile_path)

    def _find_fan_speed_path(self) -> Optional[str]:
        candidates = [
            "/sys/devices/platform/acer-wmi/nitro_sense/fan_speed",
            "/sys/devices/platform/acer-wmi/fan_speed",
            "/proc/acpi/acer-wmi/fan_speed"
        ]
        for p in candidates:
            if os.path.exists(p):
                return p
        return None

    def _find_profile_path(self) -> str:
        candidates = (
            ["/sys/firmware/acpi/platform_profile"]
            + sorted(glob.glob("/sys/class/platform-profile/*/profile"))
            + sorted(glob.glob("/sys/devices/platform/acer-wmi/platform-profile/*/profile"))
        )
        for p in candidates:
            if os.path.exists(p):
                return p
        return "/sys/firmware/acpi/platform_profile"

    def _find_profile_choices_path(self) -> str:
        candidates = (
            ["/sys/firmware/acpi/platform_profile_choices"]
            + sorted(glob.glob("/sys/class/platform-profile/*/choices"))
            + sorted(glob.glob("/sys/devices/platform/acer-wmi/platform-profile/*/choices"))
        )
        for p in candidates:
            if os.path.exists(p):
                return p
        return "/sys/firmware/acpi/platform_profile_choices"

    def _find_hwmon_path(self) -> Optional[str]:
        # Look first inside acer-wmi
        matches = glob.glob(f"{self.base_acer_wmi}/hwmon/hwmon*")
        if matches:
            return matches[0]
        # Look in general hwmon by driver name
        for hw in glob.glob("/sys/class/hwmon/hwmon*"):
            name_file = os.path.join(hw, "name")
            if os.path.exists(name_file):
                try:
                    with open(name_file, "r") as f:
                        if "acer" in f.read().lower():
                            return hw
                except Exception:
                    pass
        return None

    def _find_power_supply_path(self) -> Optional[str]:
        # Supply names vary across firmware (AC, ACAD, ADP1, USB_C, etc.).
        for supply in sorted(glob.glob("/sys/class/power_supply/*")):
            online = os.path.join(supply, "online")
            if not os.path.isfile(online):
                continue
            try:
                with open(os.path.join(supply, "type"), "r", encoding="utf-8") as f:
                    supply_type = f.read().strip().lower()
            except OSError:
                supply_type = ""
            name = os.path.basename(supply).lower()
            if supply_type in {"mains", "usb", "usb_c", "usb_pd"} or any(
                token in name for token in ("ac", "acad", "adp", "charger")
            ):
                return online
        return None

    def _find_battery_dir(self) -> Optional[str]:
        candidates = sorted(glob.glob("/sys/class/power_supply/BAT*"))
        return candidates[0] if candidates else None

    def _write_sysfs_privileged(self, path: str, value: str, label: str) -> Tuple[bool, str]:
        """Write to a sysfs path using direct write, sudo -n tee, or pkexec tee."""
        if not os.path.exists(path):
            return False, f"Recurso não encontrado no hardware: {path}"
        data = (value.strip() + "\n").encode()
        try:
            with open(path, "w") as f:
                f.write(value.strip() + "\n")
            return True, f"{label} atualizado com sucesso."
        except PermissionError:
            pass
        except Exception as e:
            return False, f"Erro ao atualizar {label}: {e}"

        import subprocess, shutil
        tee_path = shutil.which("tee") or "/usr/bin/tee"
        try:
            p = subprocess.Popen(
                ["sudo", "-n", tee_path, path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            p.communicate(input=data)
            if p.returncode == 0:
                return True, f"{label} atualizado com sucesso."
        except Exception:
            pass

        try:
            p = subprocess.Popen(
                ["pkexec", tee_path, path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            _, err = p.communicate(input=data)
            if p.returncode == 0:
                return True, f"{label} atualizado com sucesso."
            return False, f"Permissão negada para {label}: {err.decode().strip()}"
        except Exception as ex:
            return False, f"Erro ao atualizar {label}: {ex}"

    def is_on_ac(self) -> Optional[bool]:
        paths = []
        for supply in sorted(glob.glob("/sys/class/power_supply/*")):
            online = os.path.join(supply, "online")
            if not os.path.isfile(online):
                continue
            try:
                with open(os.path.join(supply, "type"), "r", encoding="utf-8") as f:
                    supply_type = f.read().strip().lower()
            except OSError:
                supply_type = ""
            name = os.path.basename(supply).lower()
            if supply_type in {"mains", "usb", "usb_c", "usb_pd"} or any(
                token in name for token in ("ac", "acad", "adp", "charger")
            ):
                paths.append(online)
        self.power_supply_path = paths[0] if paths else None
        if paths:
            states = []
            for path in paths:
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        states.append(f.read().strip() == "1")
                except OSError:
                    continue
            if states:
                return any(states)
        return None

    def is_damx_daemon_active(self) -> bool:
        """Check if official DAMX daemon is currently running and responding."""
        if os.path.exists(self.SOCKET_PATH):
            resp = self.send_socket_command("get_supported_features", timeout=1.0)
            return resp is not None
        return False

    def send_socket_command(self, command: str, params: Any = None, timeout: float = 2.0) -> Optional[Dict]:
        """Send command to DAMX-Daemon socket if available."""
        if not os.path.exists(self.SOCKET_PATH):
            return None
        
        try:
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.settimeout(timeout)
            client.connect(self.SOCKET_PATH)
            
            payload = {"command": command}
            if params is not None:
                payload["params"] = params
                
            client.sendall(json.dumps(payload).encode("utf-8"))
            
            raw_resp = client.recv(4096)
            client.close()
            
            if raw_resp:
                return json.loads(raw_resp.decode("utf-8"))
        except (socket.error, socket.timeout, json.JSONDecodeError) as e:
            logger.debug(f"Socket communication notice ({command}): {e}")
            return None
        except Exception as e:
            logger.debug(f"Socket communication unexpected error ({command}): {e}")
            return None
        return None

    def get_available_profiles(self) -> List[str]:
        """Return list of supported platform profiles."""
        if os.path.exists(self.profile_choices_path):
            try:
                with open(self.profile_choices_path, "r") as f:
                    return f.read().strip().split()
            except Exception as e:
                logger.warning(f"Error reading profile choices: {e}")
        
        # Fallback to standard Acer profiles
        return ["low-power", "quiet", "balanced", "balanced-performance", "performance", "turbo"]

    def get_current_profile(self) -> str:
        """Get currently active performance profile."""
        if os.path.exists(self.profile_path):
            try:
                with open(self.profile_path, "r") as f:
                    return f.read().strip()
            except Exception as e:
                logger.warning(f"Error reading active profile: {e}")
        return self._software_profile

    def resolve_profile_name(self, profile: str) -> str:
        """Normalize a profile name or alias to an available hardware profile."""
        profile = (profile or "").strip().lower()
        available = self.get_available_profiles()

        alias_map = {
            "eco": "low-power",
            "silent": "quiet",
            "normal": "balanced",
            "perf": "performance",
            "high": "performance"
        }
        target_profile = alias_map.get(profile, profile)

        if target_profile not in available:
            if profile in available:
                target_profile = profile
            elif target_profile in ("performance", "turbo") and "balanced-performance" in available:
                target_profile = "balanced-performance"
            elif target_profile == "balanced-performance" and "performance" in available:
                target_profile = "performance"
        return target_profile

    def set_thermal_profile(self, profile: str, allow_prompt: bool = True) -> Tuple[bool, str]:
        """Set performance / thermal profile without prompting for password when configured."""
        target_profile = self.resolve_profile_name(profile)
        logger.info(f"Action: set_thermal_profile requested='{profile}' resolved='{target_profile}'")

        # 1. Try DAMX-Daemon socket (no privileges needed)
        sock_resp = self.send_socket_command("set_thermal_profile", target_profile)
        if sock_resp and sock_resp.get("success"):
            logger.info(f"Action: set_thermal_profile='{target_profile}' applied via DAMX-Daemon")
            return True, f"Perfil alterado para '{target_profile}' via DAMX-Daemon"

        if not os.path.exists(self.profile_path):
            self._software_profile = target_profile
            logger.info(f"Action: set_thermal_profile='{target_profile}' applied in software mode")
            return True, f"Modo '{target_profile}' selecionado no app (driver Linuwu-Sense ausente)"

        data = (target_profile + "\n").encode()

        # 2. Try direct write (works if udev rule already set group+permissions)
        try:
            with open(self.profile_path, "w") as f:
                f.write(target_profile + "\n")
            logger.info(f"Action: set_thermal_profile='{target_profile}' applied via sysfs")
            return True, f"Perfil alterado para '{target_profile}'"
        except PermissionError:
            pass
        except Exception as e:
            logger.error(f"Action: set_thermal_profile='{target_profile}' failed: {e}")
            return False, f"Erro ao escrever perfil: {e}"

        # 3. Try sudo -n tee (non-interactive, works after damx_setup_nopasswd.py)
        import subprocess, shutil
        tee_path = shutil.which("tee") or "/usr/bin/tee"
        try:
            p = subprocess.Popen(
                ["sudo", "-n", tee_path, self.profile_path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            _, err = p.communicate(input=data)
            if p.returncode == 0:
                return True, f"Perfil alterado para '{target_profile}'"
        except Exception:
            pass

        # 4. Try powerprofilesctl over D-Bus (passwordless on desktop sessions)
        ppctl = shutil.which("powerprofilesctl")
        ppd_map = {
            "low-power": "power-saver",
            "quiet": "power-saver",
            "balanced": "balanced",
            "balanced-performance": "performance",
            "performance": "performance",
            "turbo": "performance",
        }
        ppd_target = ppd_map.get(target_profile)
        if ppctl and ppd_target:
            try:
                res = subprocess.run(
                    [ppctl, "set", ppd_target],
                    capture_output=True, text=True, timeout=3
                )
                if res.returncode == 0:
                    return True, f"Perfil alterado para '{ppd_target}' via powerprofilesctl"
            except Exception:
                pass

        if not allow_prompt:
            return False, "Permissão sem senha ainda não configurada para troca automática de perfil"

        # 5. Last resort (only on explicit user click): pkexec
        try:
            p = subprocess.Popen(
                ["pkexec", tee_path, self.profile_path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            _, err = p.communicate(input=data)
            if p.returncode == 0:
                return True, f"Perfil alterado para '{target_profile}'"
            return False, f"Falha de permissão: {err.decode().strip()}"
        except Exception as ex:
            return False, f"Erro ao alterar perfil: {ex}"

    def get_fan_speeds(self) -> Dict[str, Any]:
        """
        Get current fan speeds: percentages, RPMs and mode.
        """
        cpu_pct = 0
        gpu_pct = 0
        mode = "auto"

        if self.fan_speed_path and os.path.exists(self.fan_speed_path):
            try:
                with open(self.fan_speed_path, "r") as f:
                    content = f.read().strip()
                    parts = content.split(",")
                    if len(parts) >= 2:
                        cpu_pct = int(parts[0].strip())
                        gpu_pct = int(parts[1].strip())
            except Exception as e:
                logger.warning(f"Error reading fan_speed sysfs: {e}")

        if cpu_pct == 0 and gpu_pct == 0:
            mode = "auto"
        elif cpu_pct == 100 and gpu_pct == 100:
            mode = "max"
        else:
            mode = "custom"

        # Read RPMs
        if not self.hwmon_path:
            self.hwmon_path = self._find_hwmon_path()
        cpu_rpm = 0
        gpu_rpm = 0
        if self.hwmon_path:
            f1 = os.path.join(self.hwmon_path, "fan1_input")
            f2 = os.path.join(self.hwmon_path, "fan2_input")
            if os.path.exists(f1):
                try:
                    with open(f1, "r") as f:
                        cpu_rpm = int(f.read().strip())
                except Exception:
                    pass
            if os.path.exists(f2):
                try:
                    with open(f2, "r") as f:
                        gpu_rpm = int(f.read().strip())
                except Exception:
                    pass

        return {
            "cpu_pct": cpu_pct,
            "gpu_pct": gpu_pct,
            "cpu_rpm": cpu_rpm,
            "gpu_rpm": gpu_rpm,
            "mode": mode
        }

    def set_fan_speed(self, cpu_pct: int, gpu_pct: int) -> Tuple[bool, str]:
        """
        Set individual CPU and GPU fan speeds (0-100%) without prompting for password.
        0, 0 = Auto Fan Mode
        100, 100 = Max Fan Mode
        cpu, gpu = Custom Individual Speeds
        """
        cpu_pct = max(0, min(100, int(cpu_pct)))
        gpu_pct = max(0, min(100, int(gpu_pct)))
        val_str = f"{cpu_pct},{gpu_pct}"
        data = (val_str + "\n").encode()

        # 1. Try DAMX-Daemon socket
        sock_resp = self.send_socket_command("set_fan_speed", {"cpu": cpu_pct, "gpu": gpu_pct})
        if sock_resp and sock_resp.get("success"):
            logger.info(f"Action: set_fan_speed CPU={cpu_pct}% GPU={gpu_pct}% via DAMX-Daemon")
            return True, f"Fans ajustadas para CPU: {cpu_pct}%, GPU: {gpu_pct}% via Daemon"

        if not self.fan_speed_path:
            self.fan_speed_path = self._find_fan_speed_path()
        if not self.fan_speed_path or not os.path.exists(self.fan_speed_path):
            logger.warning("Action: set_fan_speed failed — fan_speed sysfs path not found")
            return False, "Caminho de controle de ventoinhas não encontrado no sistema"

        # 2. Try direct write (works if udev rule already set group+permissions)
        try:
            with open(self.fan_speed_path, "w") as f:
                f.write(val_str + "\n")
            logger.info(f"Action: set_fan_speed CPU={cpu_pct}% GPU={gpu_pct}% via sysfs")
            return True, f"Velocidades ajustadas: CPU {cpu_pct}%, GPU {gpu_pct}%"
        except PermissionError:
            pass
        except Exception as e:
            return False, f"Erro ao escrever velocidade das fans: {e}"

        # 3. Try sudo -n tee (non-interactive, works after damx_setup_nopasswd.py)
        import subprocess, shutil
        tee_path = shutil.which("tee") or "/usr/bin/tee"
        try:
            p = subprocess.Popen(
                ["sudo", "-n", tee_path, self.fan_speed_path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            _, err = p.communicate(input=data)
            if p.returncode == 0:
                return True, f"Velocidades ajustadas: CPU {cpu_pct}%, GPU {gpu_pct}%"
        except Exception:
            pass

        # 4. Last resort: pkexec (GUI password dialog — only if unavoidable)
        try:
            p = subprocess.Popen(
                ["pkexec", tee_path, self.fan_speed_path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            _, err = p.communicate(input=data)
            if p.returncode == 0:
                return True, f"Velocidades ajustadas: CPU {cpu_pct}%, GPU {gpu_pct}%"
            return False, f"Falha de permissão ao ajustar fans: {err.decode().strip()}"
        except Exception as ex:
            return False, f"Erro ao invocar pkexec: {ex}"

    def get_temperatures(self) -> Dict[str, float]:
        """Read temperatures in Celsius from hwmon."""
        if not self.hwmon_path:
            self.hwmon_path = self._find_hwmon_path()
        temps = {"cpu": 0.0, "gpu": 0.0}
        if self.hwmon_path:
            t1 = os.path.join(self.hwmon_path, "temp1_input")
            t2 = os.path.join(self.hwmon_path, "temp2_input")
            if os.path.exists(t1):
                try:
                    with open(t1, "r") as f:
                        temps["cpu"] = round(int(f.read().strip()) / 1000.0, 1)
                except Exception:
                    pass
            if os.path.exists(t2):
                try:
                    with open(t2, "r") as f:
                        temps["gpu"] = round(int(f.read().strip()) / 1000.0, 1)
                except Exception:
                    pass
        else:
            # Fallback without linuwu_sense: read CPU from coretemp/k10temp hwmon and GPU from nvidia-smi
            for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
                try:
                    with open(os.path.join(hw, "name"), "r") as f:
                        hname = f.read().strip().lower()
                    if hname in ("coretemp", "k10temp", "zenpower"):
                        t1 = os.path.join(hw, "temp1_input")
                        if os.path.exists(t1):
                            with open(t1, "r") as tf:
                                temps["cpu"] = round(int(tf.read().strip()) / 1000.0, 1)
                            break
                except Exception:
                    pass
            try:
                import subprocess
                res = subprocess.run(
                    ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"],
                    capture_output=True, text=True, timeout=1.5
                )
                if res.returncode == 0 and res.stdout.strip():
                    temps["gpu"] = round(float(res.stdout.strip().splitlines()[0]), 1)
            except Exception:
                pass
        return temps

    def get_battery_info(self) -> Dict[str, Any]:
        """Read battery percentage, charging status, and AC state."""
        capacity = 100
        status = "Desconhecido"
        if not self.battery_dir:
            self.battery_dir = self._find_battery_dir()
        if self.battery_dir:
            cap_f = os.path.join(self.battery_dir, "capacity")
            stat_f = os.path.join(self.battery_dir, "status")
            try:
                if os.path.exists(cap_f):
                    with open(cap_f, "r") as f:
                        capacity = int(f.read().strip())
                if os.path.exists(stat_f):
                    with open(stat_f, "r") as f:
                        status = f.read().strip()
            except Exception:
                pass
        on_ac = self.is_on_ac()
        if on_ac is None:
            if status.strip().lower() == "charging":
                on_ac = True
            elif status.strip().lower() == "discharging":
                on_ac = False
        return {"capacity": capacity, "status": status, "on_ac": on_ac}

    def get_system_usage(self) -> Dict[str, float]:
        """Return CPU and RAM usage percentages via psutil."""
        try:
            import psutil
            return {
                "cpu_pct": round(psutil.cpu_percent(interval=None), 1),
                "ram_pct": round(psutil.virtual_memory().percent, 1),
            }
        except Exception:
            return {"cpu_pct": 0.0, "ram_pct": 0.0}

    def get_nitro_features(self) -> Dict[str, Any]:
        """Read Acer NitroSense hardware features from nitro_sense sysfs."""
        def _read_str(name: str, default: str = "") -> str:
            p = os.path.join(self.nitro_sense_dir, name)
            if os.path.exists(p):
                try:
                    with open(p, "r") as f:
                        return f.read().strip()
                except Exception:
                    pass
            return default

        return {
            "battery_limiter": _read_str("battery_limiter", "0") == "1",
            "battery_calibration": _read_str("battery_calibration", "0") == "1",
            "usb_charging": int(_read_str("usb_charging", "0") or "0"),
            "backlight_timeout": _read_str("backlight_timeout", "0") == "1",
            "driver_version": _read_str("version", "N/A"),
            "has_battery_limiter": os.path.exists(os.path.join(self.nitro_sense_dir, "battery_limiter")),
            "has_battery_calibration": os.path.exists(os.path.join(self.nitro_sense_dir, "battery_calibration")),
            "has_usb_charging": os.path.exists(os.path.join(self.nitro_sense_dir, "usb_charging")),
            "has_backlight_timeout": os.path.exists(os.path.join(self.nitro_sense_dir, "backlight_timeout")),
        }

    def get_cpu_power_state(self) -> Dict[str, Any]:
        """Read CPU Turbo Boost and Energy Performance Preference (EPP) state."""
        intel_no_turbo = "/sys/devices/system/cpu/intel_pstate/no_turbo"
        amd_boost = "/sys/devices/system/cpu/cpufreq/boost"
        epp_path = "/sys/devices/system/cpu/cpufreq/policy0/energy_performance_preference"

        turbo_enabled = True
        has_turbo = False
        if os.path.exists(intel_no_turbo):
            has_turbo = True
            try:
                with open(intel_no_turbo, "r") as f:
                    turbo_enabled = f.read().strip() == "0"
            except Exception:
                pass
        elif os.path.exists(amd_boost):
            has_turbo = True
            try:
                with open(amd_boost, "r") as f:
                    turbo_enabled = f.read().strip() == "1"
            except Exception:
                pass

        epp = "balance_performance"
        has_epp = os.path.exists(epp_path)
        if has_epp:
            try:
                with open(epp_path, "r") as f:
                    epp = f.read().strip()
            except Exception:
                pass

        return {
            "turbo_enabled": turbo_enabled,
            "epp": epp,
            "has_turbo_ctrl": has_turbo,
            "has_epp": has_epp,
        }

    def _write_sysfs_noprompt(self, path: str, value: str) -> bool:
        """Write to a sysfs path directly or via sudo -n tee without ever prompting."""
        if not os.path.exists(path):
            return False
        try:
            with open(path, "w") as f:
                f.write(value + "\n")
            return True
        except PermissionError:
            pass
        except Exception:
            return False

        import subprocess, shutil
        tee_path = shutil.which("tee") or "/usr/bin/tee"
        try:
            p = subprocess.Popen(
                ["sudo", "-n", tee_path, path],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            p.communicate(input=(value + "\n").encode(), timeout=2)
            return p.returncode == 0
        except Exception:
            return False

    def set_cpu_turbo(self, enabled: bool) -> Tuple[bool, str]:
        """Enable or disable CPU Turbo Boost without password prompts."""
        intel_no_turbo = "/sys/devices/system/cpu/intel_pstate/no_turbo"
        amd_boost = "/sys/devices/system/cpu/cpufreq/boost"
        if os.path.exists(intel_no_turbo):
            ok = self._write_sysfs_noprompt(intel_no_turbo, "0" if enabled else "1")
            return ok, "Turbo Boost atualizado" if ok else "Sem permissão sem senha para no_turbo"
        if os.path.exists(amd_boost):
            ok = self._write_sysfs_noprompt(amd_boost, "1" if enabled else "0")
            return ok, "CPU Boost atualizado" if ok else "Sem permissão sem senha para boost"
        return False, "Controle de Turbo Boost não disponível"

    def set_cpu_epp(self, preference: str) -> Tuple[bool, str]:
        """Set CPU Energy Performance Preference (EPP) across all policies without prompts."""
        policies = sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*/energy_performance_preference"))
        if not policies:
            return False, "EPP não disponível nesta CPU"
        any_ok = False
        for p in policies:
            if self._write_sysfs_noprompt(p, preference):
                any_ok = True
            else:
                break
        return any_ok, f"EPP ajustado para {preference}" if any_ok else "Sem permissão sem senha para EPP"

    def apply_cpu_tuning_for_profile(self, profile: str, config: Optional[Dict[str, Any]] = None):
        """Apply CPU Turbo Boost, EPP, and intel_pstate max_perf_pct only if OS power management is enabled."""
        cfg = config or {}
        if not cfg.get("manage_os_power_profile", False):
            return
        prof = (profile or "").lower()
        max_perf_path = "/sys/devices/system/cpu/intel_pstate/max_perf_pct"
        if prof in ("low-power", "eco"):
            turbo_off = bool(cfg.get("eco_cpu_turbo_off", True))
            epp = str(cfg.get("eco_cpu_epp", "power"))
            self.set_cpu_turbo(not turbo_off)
            self.set_cpu_epp(epp)
            self._write_sysfs_noprompt(max_perf_path, "70")
        elif prof == "quiet":
            self.set_cpu_turbo(True)
            self.set_cpu_epp("balance_power")
            self._write_sysfs_noprompt(max_perf_path, "85")
        else:
            self.set_cpu_turbo(True)
            epp = "performance" if prof in ("balanced-performance", "performance", "turbo") else "balance_performance"
            self.set_cpu_epp(epp)
            self._write_sysfs_noprompt(max_perf_path, "100")

    def set_battery_limiter(self, enabled: bool) -> Tuple[bool, str]:
        val = "1" if enabled else "0"
        sock_resp = self.send_socket_command("set_battery_limiter", 1 if enabled else 0)
        if sock_resp and sock_resp.get("success"):
            return True, "Limite de carga da bateria (80%) atualizado via Daemon."
        return self._write_sysfs_privileged(
            os.path.join(self.nitro_sense_dir, "battery_limiter"),
            val,
            "Limite de Carga da Bateria (80%)"
        )

    def set_battery_calibration(self, enabled: bool) -> Tuple[bool, str]:
        val = "1" if enabled else "0"
        sock_resp = self.send_socket_command("set_battery_calibration", 1 if enabled else 0)
        if sock_resp and sock_resp.get("success"):
            return True, "Calibração de bateria atualizada via Daemon."
        return self._write_sysfs_privileged(
            os.path.join(self.nitro_sense_dir, "battery_calibration"),
            val,
            "Calibração de Bateria"
        )

    def set_usb_charging(self, threshold_pct: int) -> Tuple[bool, str]:
        val = str(int(threshold_pct))
        sock_resp = self.send_socket_command("set_usb_charging", int(threshold_pct))
        if sock_resp and sock_resp.get("success"):
            return True, "Carregamento USB Power-Off atualizado via Daemon."
        return self._write_sysfs_privileged(
            os.path.join(self.nitro_sense_dir, "usb_charging"),
            val,
            "Carregamento USB com PC Desligado"
        )

    def set_backlight_timeout(self, enabled: bool) -> Tuple[bool, str]:
        val = "1" if enabled else "0"
        sock_resp = self.send_socket_command("set_backlight_timeout", 1 if enabled else 0)
        if sock_resp and sock_resp.get("success"):
            return True, "Tempo limite da luz do teclado atualizado via Daemon."
        return self._write_sysfs_privileged(
            os.path.join(self.nitro_sense_dir, "backlight_timeout"),
            val,
            "Tempo Limite do Teclado (30s)"
        )
