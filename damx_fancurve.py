#!/usr/bin/env python3
"""
DAMX Custom Fan Curve Controller
Dynamic fan speed curves based on live CPU and GPU temperatures with acoustic smoothing,
plateau presets, and per-app curve overrides.
"""

import os
import sys
import json
import time
import logging
import threading
import statistics
from collections import deque
from typing import List, Tuple, Dict, Any, Optional

try:
    from damx_core import DAMXHardwareController
except ImportError:
    from .damx_core import DAMXHardwareController

logger = logging.getLogger("DAMX-FanCurve")

DEFAULT_CURVE_NAME = "Silenciosa"
BUILTIN_CURVE_NAMES = ("Eco", "Silenciosa", "Normal", "Desempenho", "Turbo")
MIN_ACOUSTIC_CAP = 50
MAX_ACOUSTIC_CAP = 100
DEFAULT_ACOUSTIC_CAP = 80

# Alignment between Acer platform_profile modes and acoustic fan curve presets
PROFILE_CURVE_MAP: Dict[str, str] = {
    "low-power": "Eco",
    "eco": "Eco",
    "quiet": "Silenciosa",
    "balanced": "Normal",
    "balanced-performance": "Desempenho",
    "performance": "Turbo",
    "turbo": "Turbo",
}

class FanCurve:
    """
    Represents a thermal curve: list of (temperature_celsius, fan_percentage) points.
    Performs linear interpolation between points.
    """
    def __init__(self, name: str, points: List[Tuple[int, int]], max_cap: int = DEFAULT_ACOUSTIC_CAP):
        self.name = name
        self.points = sorted(points, key=lambda p: p[0])
        self.max_cap = max(MIN_ACOUSTIC_CAP, min(MAX_ACOUSTIC_CAP, int(max_cap)))

    def get_speed(self, temp: float, max_cap: Optional[int] = None) -> int:
        """Interpolates fan percentage for given temperature, capped at the configured acoustic ceiling."""
        cap = self.max_cap if max_cap is None else max(MIN_ACOUSTIC_CAP, min(MAX_ACOUSTIC_CAP, int(max_cap)))
        if not self.points:
            return 0

        if temp <= self.points[0][0]:
            return min(cap, max(0, self.points[0][1]))

        if temp >= self.points[-1][0]:
            return min(cap, max(0, self.points[-1][1]))

        for i in range(len(self.points) - 1):
            t1, s1 = self.points[i]
            t2, s2 = self.points[i + 1]
            if t1 <= temp <= t2:
                if t2 == t1:
                    return min(cap, max(0, s1))
                ratio = (temp - t1) / (t2 - t1)
                speed = s1 + ratio * (s2 - s1)
                return max(0, min(cap, int(round(speed))))

        return 50

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "points": self.points
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FanCurve":
        pts = [(int(p[0]), int(p[1])) for p in data.get("points", [])]
        return cls(data.get("name", "Custom"), pts)


class FanCurveManager:
    """Manages saved acoustic fan curves, active presets and custom profiles."""
    def __init__(self, config_path: Optional[str] = None):
        if not config_path:
            config_dir = os.path.expanduser("~/.config/damx")
            try:
                os.makedirs(config_dir, exist_ok=True)
                test_file = os.path.join(config_dir, "test_write")
                with open(test_file, "w") as f:
                    f.write("ok")
                os.remove(test_file)
                self.config_path = os.path.join(config_dir, "fan_curves.json")
            except OSError:
                local_dir = os.path.dirname(os.path.abspath(__file__))
                self.config_path = os.path.join(local_dir, "fan_curves.json")
        else:
            self.config_path = config_path

        self.config = self.load_config()

    def get_default_presets(self) -> Dict[str, Any]:
        return {
            "enabled": True,
            "sync_curves": True,
            "sync_with_acer_mode": True,
            "hysteresis_celsius": 3.0,
            "update_interval_seconds": 2.0,
            "acoustic_smoothing": True,
            "minimum_change_interval_seconds": 3,
            "predictive_fan_enabled": True,
            "acoustic_cap": DEFAULT_ACOUSTIC_CAP,
            "curve_acoustic_caps": {},
            "max_step_delta": 8,
            "manage_os_power_profile": False,
            "auto_power_switch": False,
            "ac_profile": "balanced",
            "battery_profile": "low-power",
            "low_battery_switch": True,
            "low_battery_threshold": 25,
            "low_battery_profile": "low-power",
            # --- Resfriamento Pós-Jogo (#2) ---
            "postgame_cooldown_enabled": True,
            "postgame_cooldown_seconds": 45,
            "postgame_cooldown_max_temp": 60.0,
            "postgame_cooldown_fan_pct": 45,
            # --- Controle de CPU no Modo Eco (#3) ---
            "eco_cpu_turbo_off": True,
            "eco_cpu_epp": "power",
            "selected_preset_cpu": DEFAULT_CURVE_NAME,
            "selected_preset_gpu": DEFAULT_CURVE_NAME,
            "presets": {
                "Eco": [
                    [40, 0],
                    [55, 12],
                    [65, 22],
                    [75, 36],
                    [84, 56],
                    [92, 76]
                ],
                "Silenciosa": [
                    [40, 0],
                    [56, 14],
                    [68, 22],
                    [78, 34],
                    [85, 50],
                    [92, 72]
                ],
                "Normal": [
                    [40, 10],
                    [58, 18],
                    [68, 28],
                    [76, 40],
                    [83, 56],
                    [90, 78]
                ],
                "Desempenho": [
                    [40, 20],
                    [60, 24],
                    [72, 35],
                    [80, 48],
                    [86, 62],
                    [92, 76]
                ],
                "Turbo": [
                    [40, 24],
                    [58, 34],
                    [70, 48],
                    [78, 60],
                    [84, 72],
                    [90, 80]
                ]
            },
            "custom_curves": {
                "Personalizado": [
                    [40, 30],
                    [55, 50],
                    [70, 70],
                    [85, 80]
                ]
            }
        }

    def load_config(self) -> Dict[str, Any]:
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    defaults = self.get_default_presets()
                    # Clean out legacy presets and migrate renamed presets
                    legacy_rename_map = {
                        "Silenciosa Eficiente (Otimizada)": "Silenciosa",
                        "Escritório Contínuo (Steady Silent)": "Normal",
                        "Gamer Silencioso Eficiente (Stealth)": "Desempenho",
                        "Gaming Estável (Sem Pulsos)": "Turbo",
                    }
                    legacy_modes = [
                        "Equilibrado",
                        "Silencioso",
                        "Gamer / Agressivo",
                        "Acústica Constante (Platô)",
                        *legacy_rename_map.keys(),
                    ]
                    if "presets" in data:
                        for legacy in legacy_modes:
                            data["presets"].pop(legacy, None)

                    for key in ("selected_preset_cpu", "selected_preset_gpu"):
                        val = data.get(key)
                        if val in legacy_rename_map:
                            data[key] = legacy_rename_map[val]
                        elif val in legacy_modes or not val:
                            data[key] = DEFAULT_CURVE_NAME

                    saved_presets = data.get("presets", {})
                    custom_curves = data.get("custom_curves", {})
                    if not isinstance(custom_curves, dict):
                        custom_curves = {}
                    custom_curves = {
                        name: points for name, points in custom_curves.items()
                        if name not in BUILTIN_CURVE_NAMES and name not in legacy_modes
                    }
                    for name, points in saved_presets.items():
                        if name not in BUILTIN_CURVE_NAMES and name not in legacy_modes:
                            custom_curves.setdefault(name, points)
                    if "custom_curves" not in data and not custom_curves:
                        custom_curves = dict(defaults["custom_curves"])

                    ordered_presets = {
                        name: defaults["presets"][name]
                        for name in BUILTIN_CURVE_NAMES
                    }
                    ordered_presets.update(custom_curves)
                    data["presets"] = ordered_presets
                    data["custom_curves"] = custom_curves

                    for k, v in defaults.items():
                        if k not in data:
                            data[k] = v
                    data["acoustic_cap"] = max(
                        MIN_ACOUSTIC_CAP,
                        min(MAX_ACOUSTIC_CAP, int(data.get("acoustic_cap", DEFAULT_ACOUSTIC_CAP)))
                    )
                    for key in ("selected_preset_cpu", "selected_preset_gpu"):
                        if data[key] not in data["presets"]:
                            data[key] = DEFAULT_CURVE_NAME

                    self.save_config(data)
                    return data
            except Exception as e:
                logger.error(f"Error loading {self.config_path}: {e}")

        cfg = self.get_default_presets()
        cfg["presets"].update(cfg.get("custom_curves", {}))
        self.save_config(cfg)
        return cfg

    def save_config(self, config: Optional[Dict[str, Any]] = None):
        if config is not None:
            self.config = config
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving fan curves: {e}")

    def get_acoustic_cap(self, preset_name: Optional[str] = None) -> int:
        caps = self.config.get("curve_acoustic_caps", {})
        if preset_name and isinstance(caps, dict) and preset_name in caps:
            raw = caps[preset_name]
        else:
            raw = self.config.get("acoustic_cap", DEFAULT_ACOUSTIC_CAP)
        try:
            val = int(raw)
        except (TypeError, ValueError):
            val = DEFAULT_ACOUSTIC_CAP
        return max(MIN_ACOUSTIC_CAP, min(MAX_ACOUSTIC_CAP, val))

    def set_acoustic_cap(self, cap: int, preset_name: Optional[str] = None) -> int:
        clamped = max(MIN_ACOUSTIC_CAP, min(MAX_ACOUSTIC_CAP, int(cap)))
        if preset_name:
            self.config.setdefault("curve_acoustic_caps", {})[preset_name] = clamped
        else:
            self.config["acoustic_cap"] = clamped
        self.save_config()
        return clamped

    def get_curve(self, preset_name: str) -> FanCurve:
        cap = self.get_acoustic_cap(preset_name)
        pts = self.config.get("presets", {}).get(preset_name)
        if not pts:
            pts = self.get_default_presets()["presets"][DEFAULT_CURVE_NAME]

        if preset_name not in self.config.get("custom_curves", {}) and cap != DEFAULT_ACOUSTIC_CAP and pts:
            pts = self._adapt_points_to_cap(pts, cap)

        return FanCurve(preset_name, pts, max_cap=cap)

    @staticmethod
    def _adapt_points_to_cap(points: List[List[int]], cap: int) -> List[List[int]]:
        """Scale built-in preset speeds smoothly so peak cooling adapts to the configured ceiling."""
        sorted_pts = sorted(points, key=lambda p: p[0])
        base_min = sorted_pts[0][1]
        base_span = max(1, DEFAULT_ACOUSTIC_CAP - base_min)
        target_span = max(1, cap - base_min)

        adapted = []
        for temp, speed in sorted_pts:
            if speed <= base_min:
                new_speed = speed
            else:
                ratio = (speed - base_min) / base_span
                new_speed = int(round(base_min + ratio * target_span))
            adapted.append([temp, max(0, min(cap, new_speed))])
        return adapted

    def sync_preset_with_profile(self, profile: str, preserve_turbo: bool = True) -> Optional[str]:
        """Align active fan curve preset with an Acer platform profile if sync_with_acer_mode is enabled."""
        if not self.config.get("sync_with_acer_mode", True):
            return None
        if self.config.get("selected_preset_cpu") in self.config.get("custom_curves", {}):
            return None
        target_preset = PROFILE_CURVE_MAP.get(profile.strip().lower())
        if (
            preserve_turbo
            and profile.strip().lower() in ("balanced-performance", "performance")
            and self.config.get("selected_preset_cpu") == "Turbo"
        ):
            return "Turbo"
        if target_preset and target_preset in self.config.get("presets", {}):
            changed = (
                self.config.get("selected_preset_cpu") != target_preset
                or self.config.get("selected_preset_gpu") != target_preset
            )
            if changed:
                self.config["selected_preset_cpu"] = target_preset
                self.config["selected_preset_gpu"] = target_preset
                self.save_config()
                logger.info(f"Curva de fan alinhada automaticamente ao modo '{profile}': '{target_preset}'")
            return target_preset
        return None

    def set_curve_points(self, preset_name: str, points: List[Tuple[int, int]]):
        if preset_name in BUILTIN_CURVE_NAMES:
            return
        pts = self._normalize_curve_points(points)
        self.config.setdefault("custom_curves", {})[preset_name] = pts
        self.config.setdefault("presets", {})[preset_name] = pts
        self.save_config()

    @staticmethod
    def _normalize_curve_points(points: List[Tuple[int, int]]) -> List[List[int]]:
        normalized = sorted(
            [(max(30, min(100, int(temp))), max(0, min(100, int(speed)))) for temp, speed in points],
            key=lambda point: point[0],
        )
        return [[temp, speed] for temp, speed in normalized]

    def get_custom_curve_names(self) -> List[str]:
        return list(self.config.get("custom_curves", {}).keys())

    def replace_custom_curves(self, curves: Dict[str, List[Tuple[int, int]]]) -> None:
        normalized = {
            str(name).strip(): self._normalize_curve_points(points)
            for name, points in curves.items()
            if str(name).strip() and str(name).strip() not in BUILTIN_CURVE_NAMES
        }
        selected_cpu = self.config.get("selected_preset_cpu", DEFAULT_CURVE_NAME)
        selected_gpu = self.config.get("selected_preset_gpu", DEFAULT_CURVE_NAME)
        presets = {name: self.config["presets"][name] for name in BUILTIN_CURVE_NAMES}
        presets.update(normalized)
        self.config["custom_curves"] = normalized
        self.config["presets"] = presets
        if selected_cpu not in presets:
            self.config["selected_preset_cpu"] = DEFAULT_CURVE_NAME
        if selected_gpu not in presets:
            self.config["selected_preset_gpu"] = DEFAULT_CURVE_NAME
        self.save_config()


class FanCurveWorker:
    """
    Active loop that monitors temperatures and adjusts individual fans according to the active curve.
    Supports acoustic damping, spin-down delay, and per-app dynamic curve overrides.
    """
    def __init__(self, curve_manager: FanCurveManager, hardware: DAMXHardwareController):
        self.curve_manager = curve_manager
        self.hardware = hardware

        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Last applied speeds and temps
        self.current_applied_cpu_speed: Optional[int] = None
        self.current_applied_gpu_speed: Optional[int] = None
        self.last_cpu_temp: float = 0.0
        self.last_gpu_temp: float = 0.0
        self.last_fan_command_at: float = 0.0
        self._ema_cpu_temp: Optional[float] = None
        self._ema_gpu_temp: Optional[float] = None
        self._cpu_temp_history = deque(maxlen=5)
        self._gpu_temp_history = deque(maxlen=5)
        self._status_snapshot: Dict[str, Any] = {
            "control_active": False,
            "prediction_enabled": False,
            "prediction_active": False,
            "cpu_temp": 0.0,
            "gpu_temp": 0.0,
            "cpu_predicted_temp": 0.0,
            "gpu_predicted_temp": 0.0,
            "performance_mode": False,
            "cpu_target": None,
            "gpu_target": None,
            "command_count": 0,
        }
        self._fan_command_count = 0

        # Spin-down delay counters
        self.spin_down_hold_cpu = 0
        self.spin_down_hold_gpu = 0

        # Per-app curve override
        self.override_preset_name: Optional[str] = None
        self.paused = False
        self._last_active_cpu_preset: Optional[str] = None
        self._last_active_gpu_preset: Optional[str] = None
        self._last_platform_profile: Optional[str] = None

    def start(self):
        with self._lock:
            if self.running:
                return
            self.running = True
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            logger.info("FanCurveWorker thread started")

    def stop(self):
        with self._lock:
            self.running = False
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)
            self._thread = None
            logger.info("FanCurveWorker thread stopped")

    def reset_thermal_latch(self):
        """Reset hysteresis reference temperatures and applied speed cache so a restored or newly selected curve/profile converges immediately."""
        logger.info("FanCurveWorker: thermal latch reset (clearing applied speed & hysteresis cache)")
        self.current_applied_cpu_speed = None
        self.current_applied_gpu_speed = None
        self.last_cpu_temp = 0.0
        self.last_gpu_temp = 0.0
        self.spin_down_hold_cpu = 0
        self.spin_down_hold_gpu = 0

    def set_app_curve_override(self, preset_name: Optional[str]):
        """Sets a temporary fan curve triggered by an active application."""
        with self._lock:
            if preset_name and preset_name in self.curve_manager.config.get("presets", {}):
                if self.override_preset_name != preset_name:
                    self.reset_thermal_latch()
                self.override_preset_name = preset_name
                logger.info(f"Fan curve overridden by active application: '{preset_name}'")
            else:
                if self.override_preset_name is not None:
                    logger.info("Fan curve override cleared. Restoring system curve.")
                    self.reset_thermal_latch()
                self.override_preset_name = None

    def get_status_snapshot(self) -> Dict[str, Any]:
        """Return the latest fan and predictive-control state for the UI."""
        return dict(self._status_snapshot)

    @staticmethod
    def _get_acoustic_dynamics(preset_name: str, platform_profile: str) -> Dict[str, Any]:
        """
        Return adaptive damping parameters based on the active curve/mode:
        - Silent / Office: smooth ramp (6% up / 5% down per 1.5s tick), EMA temp smoothing, short hold.
        - Performance: controlled ramp-up and slower spin-down to avoid audible fan pulses.
        """
        silent_presets = {
            "Eco",
            "Silenciosa",
        }
        gamer_presets = {
            "Desempenho",
            "Turbo",
        }
        prof = (platform_profile or "").strip().lower()

        is_custom_curve = preset_name not in BUILTIN_CURVE_NAMES
        if preset_name in gamer_presets or (
            is_custom_curve and prof in ("performance", "turbo", "balanced-performance")
        ):
            return {
                "mode": "gamer",
                "interval": 1.5,
                "temp_alpha": 0.55,
                "max_up_delta": 10,
                "max_down_delta": 3,
                "spin_down_ticks": 3,
                "hysteresis": 3.0,
                "min_speed_trigger": 3,
            }

        if preset_name in silent_presets or (
            is_custom_curve and prof in ("quiet", "low-power", "balanced")
        ):
            return {
                "mode": "silent",
                "interval": 1.5,
                "temp_alpha": 0.45,
                "max_up_delta": 6,
                "max_down_delta": 5,
                "spin_down_ticks": 2,
                "hysteresis": 2.5,
                "min_speed_trigger": 2,
            }

        return {
            "mode": "balanced",
            "interval": 1.5,
            "temp_alpha": 0.35,
            "max_up_delta": 5,
            "max_down_delta": 2,
            "spin_down_ticks": 4,
            "hysteresis": 3.5,
            "min_speed_trigger": 3,
        }

    def _apply_step_smoothing(
        self, current: Optional[int], target: int, max_up_delta: int, max_down_delta: Optional[int] = None
    ) -> int:
        if current is None:
            return target
        down_delta = max_up_delta if max_down_delta is None else max_down_delta
        diff = target - current
        if diff > 0:
            return target if diff <= max_up_delta else current + max_up_delta
        if diff < 0:
            return target if abs(diff) <= down_delta else current - down_delta
        return target

    @staticmethod
    def _predict_rising_temperature(current: float, history) -> Tuple[float, float]:
        """Use a robust recent slope and bounded adaptive horizon to predict heat rise."""
        if current <= 0:
            return current, 0.0

        now = time.monotonic()
        if history and now - history[-1][0] > 5.0:
            history.clear()
        history.append((now, current))
        if len(history) < 4:
            return current, 0.0

        samples = list(history)
        if current - samples[0][1] < 1.2:
            return current, 0.0

        recent = samples[-3:]
        slopes = [
            (recent[j][1] - recent[i][1]) / (recent[j][0] - recent[i][0])
            for i in range(len(recent))
            for j in range(i + 1, len(recent))
            if recent[j][0] > recent[i][0]
        ]
        if not slopes:
            return current, 0.0
        rate = statistics.median(slopes)
        if rate < 0.55:
            return current, rate

        horizon = min(5.5, 3.5 + max(0.0, rate - 0.55) * 1.5)
        projected_rise = min(7.0, rate * horizon)
        return current + projected_rise, rate

    def _run_loop(self):
        while self.running:
            try:
                cfg = self.curve_manager.config
                if not cfg.get("enabled", False) or self.paused:
                    self._status_snapshot["control_active"] = False
                    self._status_snapshot["prediction_active"] = False
                    time.sleep(1.0)
                    continue

                sync_curves = cfg.get("sync_curves", True)
                use_smoothing = cfg.get("acoustic_smoothing", True)
                current_profile = self.hardware.get_current_profile()

                temps = self.hardware.get_temperatures()
                cpu_t = temps.get("cpu", 0.0)
                gpu_t = temps.get("gpu", 0.0)
                predicted_cpu_t, cpu_rise_rate = self._predict_rising_temperature(cpu_t, self._cpu_temp_history)
                predicted_gpu_t, gpu_rise_rate = self._predict_rising_temperature(gpu_t, self._gpu_temp_history)

                # Determine active curve (check for app override first)
                if self.override_preset_name:
                    active_cpu_preset = self.override_preset_name
                    active_gpu_preset = self.override_preset_name
                else:
                    if cfg.get("sync_with_acer_mode", True):
                        self.curve_manager.sync_preset_with_profile(current_profile)
                    active_cpu_preset = cfg.get("selected_preset_cpu", DEFAULT_CURVE_NAME)
                    active_gpu_preset = active_cpu_preset if sync_curves else cfg.get("selected_preset_gpu", DEFAULT_CURVE_NAME)

                if (
                    active_cpu_preset != self._last_active_cpu_preset
                    or active_gpu_preset != self._last_active_gpu_preset
                    or current_profile != self._last_platform_profile
                ):
                    self.reset_thermal_latch()
                    self._last_active_cpu_preset = active_cpu_preset
                    self._last_active_gpu_preset = active_gpu_preset
                    self._last_platform_profile = current_profile

                dynamics = self._get_acoustic_dynamics(active_cpu_preset, current_profile)
                interval = float(dynamics["interval"])
                hysteresis = float(dynamics["hysteresis"])
                spin_down_ticks = int(dynamics["spin_down_ticks"])
                min_speed_trigger = int(dynamics["min_speed_trigger"])

                if use_smoothing:
                    alpha = float(dynamics["temp_alpha"])
                    if self._ema_cpu_temp is None:
                        self._ema_cpu_temp = cpu_t
                    else:
                        self._ema_cpu_temp = alpha * cpu_t + (1.0 - alpha) * self._ema_cpu_temp

                    if self._ema_gpu_temp is None:
                        self._ema_gpu_temp = gpu_t
                    else:
                        self._ema_gpu_temp = alpha * gpu_t + (1.0 - alpha) * self._ema_gpu_temp

                    # Use EMA-filtered temperature to prevent 1-second turbo/sensor spikes from blasting the fans;
                    # only blend raw temp once the sustained EMA itself reaches 85°C+.
                    if self._ema_cpu_temp >= 85.0:
                        eval_cpu_t = max(cpu_t, self._ema_cpu_temp)
                    else:
                        eval_cpu_t = self._ema_cpu_temp

                    if self._ema_gpu_temp >= 85.0:
                        eval_gpu_t = max(gpu_t, self._ema_gpu_temp)
                    else:
                        eval_gpu_t = self._ema_gpu_temp
                else:
                    self._ema_cpu_temp = cpu_t
                    self._ema_gpu_temp = gpu_t
                    eval_cpu_t = cpu_t
                    eval_gpu_t = gpu_t

                predictive_enabled = (
                    cfg.get("predictive_fan_enabled", True)
                    and dynamics["mode"] == "gamer"
                )
                if predictive_enabled:
                    eval_cpu_t = max(eval_cpu_t, predicted_cpu_t)
                    eval_gpu_t = max(eval_gpu_t, predicted_gpu_t)

                cpu_curve = self.curve_manager.get_curve(active_cpu_preset)
                gpu_curve = self.curve_manager.get_curve(active_gpu_preset)

                raw_target_cpu = cpu_curve.get_speed(eval_cpu_t)
                raw_target_gpu = gpu_curve.get_speed(eval_gpu_t)

                # Asymmetric hysteresis + spin-down delay (only when smoothing is active)
                # Hold spin-downs within the hysteresis band to prevent thermal ping-pong,
                # only bypassing for large drops (>= 15%, e.g. post-cooldown or preset change).
                if use_smoothing:
                    if self.current_applied_cpu_speed is not None and raw_target_cpu < self.current_applied_cpu_speed:
                        cpu_drop = self.current_applied_cpu_speed - raw_target_cpu
                        if self.last_cpu_temp > 0 and cpu_drop < 15 and eval_cpu_t > self.last_cpu_temp - hysteresis:
                            raw_target_cpu = self.current_applied_cpu_speed
                            self.spin_down_hold_cpu = spin_down_ticks
                        elif self.spin_down_hold_cpu > 0:
                            self.spin_down_hold_cpu -= 1
                            raw_target_cpu = self.current_applied_cpu_speed
                        else:
                            self.spin_down_hold_cpu = 0
                    else:
                        self.spin_down_hold_cpu = spin_down_ticks

                    if self.current_applied_gpu_speed is not None and raw_target_gpu < self.current_applied_gpu_speed:
                        gpu_drop = self.current_applied_gpu_speed - raw_target_gpu
                        if self.last_gpu_temp > 0 and gpu_drop < 15 and eval_gpu_t > self.last_gpu_temp - hysteresis:
                            raw_target_gpu = self.current_applied_gpu_speed
                            self.spin_down_hold_gpu = spin_down_ticks
                        elif self.spin_down_hold_gpu > 0:
                            self.spin_down_hold_gpu -= 1
                            raw_target_gpu = self.current_applied_gpu_speed
                        else:
                            self.spin_down_hold_gpu = 0
                    else:
                        self.spin_down_hold_gpu = spin_down_ticks

                # Asymmetric step smoothing
                if use_smoothing:
                    cpu_max_up_delta = int(dynamics["max_up_delta"])
                    gpu_max_up_delta = int(dynamics["max_up_delta"])
                    if eval_cpu_t >= 90.0:
                        cpu_max_up_delta = max(cpu_max_up_delta, 24)
                    elif eval_cpu_t >= 85.0:
                        cpu_max_up_delta = max(cpu_max_up_delta, 16)
                    if eval_gpu_t >= 90.0:
                        gpu_max_up_delta = max(gpu_max_up_delta, 24)
                    elif eval_gpu_t >= 85.0:
                        gpu_max_up_delta = max(gpu_max_up_delta, 16)
                    target_cpu_speed = self._apply_step_smoothing(
                        self.current_applied_cpu_speed,
                        raw_target_cpu,
                        cpu_max_up_delta,
                        int(dynamics["max_down_delta"]),
                    )
                    target_gpu_speed = self._apply_step_smoothing(
                        self.current_applied_gpu_speed,
                        raw_target_gpu,
                        gpu_max_up_delta,
                        int(dynamics["max_down_delta"]),
                    )
                    target_cpu_speed = min(cpu_curve.max_cap, target_cpu_speed)
                    target_gpu_speed = min(gpu_curve.max_cap, target_gpu_speed)
                else:
                    target_cpu_speed = min(cpu_curve.max_cap, raw_target_cpu)
                    target_gpu_speed = min(gpu_curve.max_cap, raw_target_gpu)

                self._status_snapshot = {
                    "control_active": True,
                    "prediction_enabled": bool(cfg.get("predictive_fan_enabled", True)),
                    "prediction_active": predictive_enabled and (
                        predicted_cpu_t > cpu_t or predicted_gpu_t > gpu_t
                    ),
                    "cpu_temp": cpu_t,
                    "gpu_temp": gpu_t,
                    "cpu_predicted_temp": predicted_cpu_t if predictive_enabled else cpu_t,
                    "gpu_predicted_temp": predicted_gpu_t if predictive_enabled else gpu_t,
                    "cpu_rise_rate": cpu_rise_rate if predictive_enabled else 0.0,
                    "gpu_rise_rate": gpu_rise_rate if predictive_enabled else 0.0,
                    "performance_mode": dynamics["mode"] == "gamer",
                    "cpu_target": target_cpu_speed,
                    "gpu_target": target_gpu_speed,
                    "command_count": self._fan_command_count,
                }

                should_update = False
                safety_override = eval_cpu_t >= 85.0 or eval_gpu_t >= 85.0
                if self.current_applied_cpu_speed is None or self.current_applied_gpu_speed is None:
                    should_update = True
                else:
                    cpu_speed_diff = abs(target_cpu_speed - self.current_applied_cpu_speed)
                    gpu_speed_diff = abs(target_gpu_speed - self.current_applied_gpu_speed)
                    cpu_temp_diff = abs(eval_cpu_t - self.last_cpu_temp)
                    gpu_temp_diff = abs(eval_gpu_t - self.last_gpu_temp)
                    cpu_ramping_up = target_cpu_speed > self.current_applied_cpu_speed
                    gpu_ramping_up = target_gpu_speed > self.current_applied_gpu_speed

                    if cpu_speed_diff >= min_speed_trigger or gpu_speed_diff >= min_speed_trigger:
                        if (
                            safety_override
                            or cpu_temp_diff >= hysteresis
                            or gpu_temp_diff >= hysteresis
                            or (cpu_ramping_up and (cpu_temp_diff >= 1.5 or cpu_speed_diff >= 5))
                            or (gpu_ramping_up and (gpu_temp_diff >= 1.5 or gpu_speed_diff >= 5))
                            or (not cpu_ramping_up and cpu_speed_diff >= min_speed_trigger)
                            or (not gpu_ramping_up and gpu_speed_diff >= min_speed_trigger)
                        ):
                            should_update = True

                minimum_interval = max(0.0, float(cfg.get("minimum_change_interval_seconds", 3)))
                interval_elapsed = time.monotonic() - self.last_fan_command_at
                keepalive_due = (
                    not should_update
                    and self.current_applied_cpu_speed is not None
                    and self.current_applied_gpu_speed is not None
                    and interval_elapsed >= 12.0
                )
                if should_update and (safety_override or minimum_interval == 0 or interval_elapsed >= minimum_interval):
                    prev_cpu_speed = self.current_applied_cpu_speed
                    prev_gpu_speed = self.current_applied_gpu_speed
                    logger.info(
                        f"FanCurve apply: curve=({active_cpu_preset}/{active_gpu_preset}) profile={current_profile} "
                        f"raw=({cpu_t:.1f}°C,{gpu_t:.1f}°C) eval=({eval_cpu_t:.1f}°C,{eval_gpu_t:.1f}°C) "
                        f"target=({target_cpu_speed}%,{target_gpu_speed}%) prev=({prev_cpu_speed},{prev_gpu_speed}) "
                        f"safety={safety_override}"
                    )
                    self.hardware.set_fan_speed(target_cpu_speed, target_gpu_speed)
                    self.current_applied_cpu_speed = target_cpu_speed
                    self.current_applied_gpu_speed = target_gpu_speed
                    # Update reference temp on initial apply, ramp-up, or once spin-down reaches raw_target
                    if prev_cpu_speed is None or target_cpu_speed > prev_cpu_speed or target_cpu_speed == raw_target_cpu:
                        self.last_cpu_temp = eval_cpu_t
                    if prev_gpu_speed is None or target_gpu_speed > prev_gpu_speed or target_gpu_speed == raw_target_gpu:
                        self.last_gpu_temp = eval_gpu_t
                    self.last_fan_command_at = time.monotonic()
                    self._fan_command_count += 1
                    self._status_snapshot["command_count"] = self._fan_command_count
                elif keepalive_due:
                    logger.info(
                        f"FanCurve keepalive: curve=({active_cpu_preset}/{active_gpu_preset}) "
                        f"holding=({self.current_applied_cpu_speed}%,{self.current_applied_gpu_speed}%) "
                        f"raw=({cpu_t:.1f}°C,{gpu_t:.1f}°C)"
                    )
                    self.hardware.set_fan_speed(
                        self.current_applied_cpu_speed,
                        self.current_applied_gpu_speed,
                    )
                    self.last_fan_command_at = time.monotonic()

            except Exception as e:
                logger.error(f"Error in fan curve worker: {e}")

            time.sleep(max(1.0, interval))
