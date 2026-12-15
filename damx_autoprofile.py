#!/usr/bin/env python3
"""
DAMX Auto App Profile Watcher
Monitors running processes and switches performance profile and acoustic fan curves per application.
"""

import os
import sys
import json
import time
import logging
import threading
from typing import Dict, List, Optional, Any, Callable, Tuple
import psutil

try:
    from damx_core import DAMXHardwareController
    from damx_fancurve import FanCurveWorker
except ImportError:
    from .damx_core import DAMXHardwareController
    from .damx_fancurve import FanCurveWorker

logger = logging.getLogger("DAMX-AutoProfile")

class AppRuleManager:
    def __init__(self, config_path: Optional[str] = None):
        if not config_path:
            config_dir = os.path.expanduser("~/.config/damx")
            try:
                os.makedirs(config_dir, exist_ok=True)
                test_file = os.path.join(config_dir, "test_write")
                with open(test_file, "w") as f:
                    f.write("ok")
                os.remove(test_file)
                self.config_path = os.path.join(config_dir, "app_rules.json")
            except OSError:
                local_dir = os.path.dirname(os.path.abspath(__file__))
                self.config_path = os.path.join(local_dir, "app_rules.json")
        else:
            self.config_path = config_path

        self.config = self.load_config()

    def get_default_config(self) -> Dict[str, Any]:
        return {
            "enabled": True,
            "default_profile": "balanced",
            "default_audio_preset": "",
            "audio_device_presets": {},
            "check_interval_seconds": 2.0,
            "apps": [
                {
                    "id": "steam",
                    "name": "Steam & Jogos Steam",
                    "pattern": "steam",
                    "match_type": "name_or_cmdline",
                    "profile": "balanced-performance",
                    "fan_curve": "Turbo",
                    "enabled": True
                },
                {
                    "id": "heroic",
                    "name": "Heroic Games Launcher",
                    "pattern": "heroic",
                    "match_type": "name_or_cmdline",
                    "profile": "balanced-performance",
                    "fan_curve": "Turbo",
                    "enabled": True
                },
                {
                    "id": "lutris",
                    "name": "Lutris Gaming",
                    "pattern": "lutris",
                    "match_type": "name_or_cmdline",
                    "profile": "balanced-performance",
                    "fan_curve": "Turbo",
                    "enabled": True
                },
                {
                    "id": "code",
                    "name": "Visual Studio Code",
                    "pattern": "code",
                    "match_type": "name_or_cmdline",
                    "profile": "quiet",
                    "fan_curve": "Normal",
                    "enabled": False
                }
            ]
        }

    def load_config(self) -> Dict[str, Any]:
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    defaults = self.get_default_config()

                    # Clean legacy fan fixed fields from apps
                    for app in data.get("apps", []):
                        app.pop("fan_control", None)
                        app.pop("fan_cpu", None)
                        app.pop("fan_gpu", None)
                        if "fan_curve" not in app:
                            app["fan_curve"] = "Padrão do Sistema"
                        app.setdefault("audio_preset", "")

                    for k, v in defaults.items():
                        if k not in data:
                            data[k] = v
                    return data
            except Exception as e:
                logger.error(f"Error reading config {self.config_path}: {e}")

        cfg = self.get_default_config()
        self.save_config(cfg)
        return cfg

    def save_config(self, config: Optional[Dict[str, Any]] = None):
        if config is not None:
            self.config = config
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving config to {self.config_path}: {e}")

    def add_rule(self, name: str, pattern: str, profile: str,
                 fan_curve: str = "Padrão do Sistema",
                 match_type: str = "name_or_cmdline",
                 audio_preset: str = "") -> Dict[str, Any]:
        rule = {
            "id": f"app_{int(time.time() * 1000)}",
            "name": name,
            "pattern": pattern.strip().lower(),
            "match_type": match_type,
            "profile": profile,
            "fan_curve": fan_curve,
            "audio_preset": audio_preset,
            "enabled": True
        }
        self.config["apps"].append(rule)
        self.save_config()
        return rule

    def remove_rule(self, rule_id: str) -> bool:
        initial_len = len(self.config["apps"])
        self.config["apps"] = [r for r in self.config["apps"] if r.get("id") != rule_id]
        if len(self.config["apps"]) < initial_len:
            self.save_config()
            return True
        return False

    def update_rule(self, rule_id: str, updated_rule: Dict[str, Any]) -> bool:
        for idx, r in enumerate(self.config["apps"]):
            if r.get("id") == rule_id:
                self.config["apps"][idx] = updated_rule
                self.save_config()
                return True
        return False

    def find_conflicts(self) -> List[Dict[str, Any]]:
        """Find enabled rules with overlapping patterns and different actions."""
        apps = self.config.get("apps", [])
        conflicts = []

        def can_overlap(first: Dict[str, Any], second: Dict[str, Any]) -> bool:
            p1 = str(first.get("pattern", "")).strip().lower()
            p2 = str(second.get("pattern", "")).strip().lower()
            if not p1 or not p2:
                return False
            t1 = first.get("match_type", "name_or_cmdline")
            t2 = second.get("match_type", "name_or_cmdline")
            if t1 == "name_exact" and t2 == "name_exact":
                return p1 == p2
            if t1 == "name_exact":
                return p2 in p1
            if t2 == "name_exact":
                return p1 in p2
            return p1 in p2 or p2 in p1

        for i, first in enumerate(apps):
            if not first.get("enabled", True):
                continue
            first_action = (first.get("profile"), first.get("fan_curve"), first.get("audio_preset", ""))
            for second in apps[i + 1:]:
                if not second.get("enabled", True) or not can_overlap(first, second):
                    continue
                second_action = (second.get("profile"), second.get("fan_curve"), second.get("audio_preset", ""))
                if first_action == second_action:
                    continue
                first_pattern = str(first.get("pattern", "")).strip()
                second_pattern = str(second.get("pattern", "")).strip()
                if len(first_pattern) >= len(second_pattern):
                    winner, loser = first, second
                else:
                    winner, loser = second, first
                conflicts.append({
                    "first": first,
                    "second": second,
                    "winner": winner,
                    "loser": loser,
                    "reason": "Padrões idênticos" if first_pattern.casefold() == second_pattern.casefold()
                        else "Um padrão está contido no outro",
                })
        return conflicts


class AppProfileWatcher:
    """
    Background worker that checks processes and switches hardware profile and dynamic fan curve.
    """
    def __init__(self, rule_manager: AppRuleManager, hardware: DAMXHardwareController,
                 curve_worker: Optional[FanCurveWorker] = None,
                 on_app_changed: Optional[Callable[[Optional[Dict[str, Any]]], None]] = None):
        self.rule_manager = rule_manager
        self.hardware = hardware
        self.curve_worker = curve_worker
        self.on_app_changed = on_app_changed

        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self.active_rule: Optional[Dict[str, Any]] = None
        self.previous_profile: Optional[str] = None
        self._fan_config: Dict[str, Any] = {}  # Injected from GUI to share fan_curves.json config

    def set_fan_config(self, config: Dict[str, Any]):
        """Inject the fan curve config so the watcher can read cooldown/EPP settings."""
        self._fan_config = config or {}

    def start(self):
        with self._lock:
            if self.running:
                return
            self.running = True
            self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
            self._thread.start()
            logger.info("AppProfileWatcher thread started")

    def stop(self):
        with self._lock:
            self.running = False
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)
            self._thread = None
            logger.info("AppProfileWatcher thread stopped")

    def _get_running_process_signatures(self) -> List[Tuple[str, str]]:
        signatures = []
        for p in psutil.process_iter(['name', 'cmdline']):
            try:
                name = (p.info.get('name') or "").lower()
                cmdline = " ".join(p.info.get('cmdline') or []).lower()
                signatures.append((name, cmdline))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return signatures

    def _match_rule(self, processes: List[Tuple[str, str]]) -> Optional[Dict[str, Any]]:
        if not self.rule_manager.config.get("enabled", True):
            return None

        # Specific game rules must win over broad launcher rules such as "steam".
        apps = sorted(
            self.rule_manager.config.get("apps", []),
            key=lambda rule: len(str(rule.get("pattern", "")).strip()),
            reverse=True,
        )
        for rule in apps:
            if not rule.get("enabled", True):
                continue
            pattern = rule.get("pattern", "").strip().lower()
            if not pattern:
                continue

            match_type = rule.get("match_type", "name_or_cmdline")
            for pname, pcmd in processes:
                if match_type == "name_exact":
                    matches = pname == pattern
                elif match_type == "name_contains":
                    matches = pattern in pname
                else:
                    matches = pattern in pname or pattern in pcmd
                if matches:
                    return rule
        return None

    def _monitor_loop(self):
        while self.running:
            try:
                interval = float(self.rule_manager.config.get("check_interval_seconds", 2.0))
                processes = self._get_running_process_signatures()
                matched_rule = self._match_rule(processes)

                if matched_rule and matched_rule != self.active_rule:
                    logger.info(f"Target app detected: {matched_rule.get('name')}")
                    if self.active_rule is None:
                        self.previous_profile = self.hardware.get_current_profile()

                    self.active_rule = matched_rule
                    fan_cfg = getattr(self, "_fan_config", {})
                    target_profile = matched_rule.get("profile")
                    if target_profile:
                        ok, msg = self.hardware.set_thermal_profile(target_profile, allow_prompt=False)
                        if not ok:
                            logger.warning(
                                f"Failed to set thermal profile '{target_profile}' for {matched_rule.get('name')}: {msg}"
                            )
                        else:
                            logger.info(
                                f"Thermal profile set to '{target_profile}' for {matched_rule.get('name')}"
                            )
                        self.hardware.apply_cpu_tuning_for_profile(target_profile, fan_cfg)

                    # Trigger App Fan Curve Override
                    app_curve = matched_rule.get("fan_curve", "Padrão do Sistema")
                    if self.curve_worker:
                        if app_curve and app_curve != "Padrão do Sistema":
                            self.curve_worker.set_app_curve_override(app_curve)
                        else:
                            self.curve_worker.set_app_curve_override(None)

                    if self.on_app_changed:
                        try:
                            self.on_app_changed(self.active_rule)
                        except Exception:
                            pass

                elif not matched_rule and self.active_rule is not None:
                    closed_rule = self.active_rule
                    logger.info(f"Target app closed ({closed_rule.get('name')}). Restoring previous profile.")
                    self.active_rule = None

                    fan_cfg = getattr(self, "_fan_config", {})
                    restore_prof = (
                        self.previous_profile
                        or self.rule_manager.config.get("default_profile")
                        or "balanced"
                    )
                    self.previous_profile = None

                    ok, msg = self.hardware.set_thermal_profile(restore_prof, allow_prompt=False)
                    if not ok:
                        logger.warning(f"Failed to restore previous profile '{restore_prof}': {msg}")
                    else:
                        logger.info(f"Restored thermal profile to '{restore_prof}'")
                    self.hardware.apply_cpu_tuning_for_profile(restore_prof, fan_cfg)

                    if self.curve_worker:
                        self.curve_worker.set_app_curve_override(None)

                    if self.on_app_changed:
                        try:
                            self.on_app_changed(None)
                        except Exception:
                            pass

                    # --- Resfriamento Pós-Jogo (#2) ---
                    cooldown_enabled = fan_cfg.get("postgame_cooldown_enabled", True)
                    cooldown_secs = float(fan_cfg.get("postgame_cooldown_seconds", 45))
                    max_temp = float(fan_cfg.get("postgame_cooldown_max_temp", 60.0))
                    fan_pct = int(fan_cfg.get("postgame_cooldown_fan_pct", 45))

                    if cooldown_enabled and cooldown_secs > 0:
                        logger.info(
                            f"Iniciando resfriamento pós-jogo: {fan_pct}% por até {cooldown_secs:.0f}s ou até <{max_temp:.0f}°C"
                        )
                        was_paused = self.curve_worker.paused if self.curve_worker else False
                        if self.curve_worker:
                            self.curve_worker.paused = True
                        try:
                            try:
                                self.hardware.set_fan_speed(fan_pct, fan_pct)
                                if self.curve_worker:
                                    self.curve_worker.current_applied_cpu_speed = fan_pct
                                    self.curve_worker.current_applied_gpu_speed = fan_pct
                            except Exception as e:
                                logger.warning(f"Não foi possível ajustar ventoinhas no cooldown: {e}")

                            cooldown_start = time.monotonic()
                            while self.running and (time.monotonic() - cooldown_start) < cooldown_secs:
                                # If another app matched during cooldown, stop immediately
                                procs_cd = self._get_running_process_signatures()
                                if self._match_rule(procs_cd) is not None:
                                    logger.info("Novo app detectado durante cooldown — interrompendo resfriamento.")
                                    break
                                # Stop early if temps are already cool
                                try:
                                    temps = self.hardware.get_temperatures()
                                    cpu_t = float(temps.get("cpu") or 999)
                                    gpu_t = float(temps.get("gpu") or 999)
                                    if cpu_t < max_temp and gpu_t < max_temp:
                                        logger.info(
                                            f"Cooldown encerrado: CPU={cpu_t:.1f}°C GPU={gpu_t:.1f}°C < {max_temp:.0f}°C"
                                        )
                                        break
                                except Exception:
                                    pass
                                time.sleep(2.0)
                        finally:
                            if self.curve_worker:
                                self.curve_worker.reset_thermal_latch()
                                self.curve_worker.paused = was_paused

            except Exception as e:
                logger.error(f"Error in watcher loop: {e}")

            time.sleep(max(0.5, interval))
