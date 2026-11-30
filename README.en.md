# NitroSense Linux

**Languages:** English · [Português (Brasil)](README.md)

A Linux utility for Acer Nitro and Predator laptops. It combines fan control, thermal curves, per-application performance profiles, and temperature monitoring in a graphical interface and CLI.

This project was inspired by [DAMX — Div Acer Manager Max](https://github.com/PXDiv/Div-Acer-Manager-Max) by PXDiv. Profile Manager is distributed as an independent project and includes the Linuwu-Sense driver source used to access compatible hardware controls.

> **Compatibility:** The only system tested so far is listed under [Tested system](#tested-system). Other Acer models, kernels, and Linux distributions may expose different hardware interfaces and may not work.

## Features

### Thermal fan curves

The curve controller adjusts fan speed based on temperature, interpolating between points and using hysteresis and ramp smoothing to reduce rapid oscillation. You can edit the **Custom** curve, set a fan speed ceiling, and enable or pause automatic curve control.

The curve names shown in the application are:

| Curve | Intended behavior |
| --- | --- |
| **Eco** | Keeps fan speed low at moderate temperatures and ramps up as the laptop heats up. |
| **Quiet** | Prioritizes low noise for light workloads, with gradual increases as temperatures rise. |
| **Balanced** | Balances noise and cooling for everyday use. |
| **Performance** | Uses a higher baseline fan speed and ramps up sooner under load. |
| **Turbo** | Prioritizes cooling with higher fan speeds, including at lower temperatures. |
| **Custom** | Lets you define your own temperature and fan speed points. |

Preset values may change between releases; custom curves are user-editable. Percentages are commands sent to the hardware. Actual fan speed depends on the laptop, firmware, and embedded controller (EC), so a curve does not guarantee a specific noise level or temperature.

The curve page lets you create, duplicate, rename, and delete multiple custom curves. In the editor dialog, drag graph points to adjust them, double-click the graph to add a point, and right-click a point to remove it. Each curve must retain at least two points.

### Fan control and monitoring

- Set CPU and GPU fan speeds independently, or together when the hardware supports both controls.
- View temperatures and RPM when the corresponding sensors are exposed by the system.
- Select Acer thermal profiles such as Eco, Quiet, Balanced, Performance, and Turbo, depending on the modes exposed by the kernel and laptop model.
- Optionally connect to the DAMX daemon. The application can also access supported driver interfaces directly without installing the daemon.

### Per-app profiles and power options

- Monitor user-configured processes and associate each one with a thermal profile, fan curve, and EasyEffects audio preset.
- The per-app page lists games found in local Steam, Heroic, and Lutris metadata. When creating a rule, select a game from the list; DAMX suggests a process name that you can edit before saving.
- Check enabled rules for overlapping patterns with different actions. The report shows which rule wins: the longest pattern takes priority, and ties follow the table order.
- Restore the configured default profile when a monitored application exits.
- Optionally switch profiles when AC power is connected or disconnected, or when the battery reaches a configured threshold.
- Optional CPU management can adjust Turbo Boost, EPP, and the performance limit. It is disabled by default.

### EasyEffects integration

- The dedicated **EasyEffects** page appears in the menu. This optional integration detects native and Flatpak installations.
- Choose a global output preset as the default and apply it from DAMX. Refresh the list after creating or importing presets in EasyEffects.
- Assign a preset to each output device. DAMX watches the default audio output and applies its preset when it changes; device detection uses `pactl` or `wpctl`.
- App rules can select a different audio preset while the app is active. Priority is: app-specific preset, preset assigned to the current output, then global preset.
- When an app rule ends, DAMX restores the preset assigned to the output or the global preset. If neither is configured, DAMX tries to restore the preset that was active before the automatic switch.
- DAMX lists local EasyEffects output presets. It does not install EasyEffects or create or modify preset files.

### GUI, CLI, and KDE

- PyQt6 graphical application, with optional system tray and autostart.
- CLI commands for status, curves, thermal profiles, and application rules.
- Optional KDE Plasma widget.

## Requirements

- Linux on an Acer laptop that exposes compatible hardware interfaces.
- Python 3.10 or newer, PyQt6 with QtNetwork, and `psutil` for process monitoring.
- Audio features require EasyEffects and at least one output preset. Per-device assignments also require `pactl` (PulseAudio/PipeWire-Pulse) or `wpctl` (WirePlumber).
- To build the included driver: `make`, a C compiler, and headers matching the running kernel.
- On kernels that enforce module signing, an unsigned external module may not load unless it is signed appropriately. Check your distribution's Secure Boot and module-signing configuration.

The installer configures user components and requests administrator privileges for hardware rules and, if selected, the driver. Driver installation is optional if a compatible driver is already installed.

## Install, uninstall, and reinstall

From the project directory, run:

```bash
./install.sh
```

The setup menu lets you:

1. Install or update the application.
2. Uninstall the application and the Linuwu-Sense driver.
3. Reinstall by removing the current installation and installing again.
4. Exit.

You can also choose an action directly:

```bash
./install.sh --install
./install.sh --uninstall
./install.sh --reinstall
```

Use `--skip-driver` to skip compiling the driver. `--no-autostart` and `--no-plasmoid` disable those options during installation. `--non-interactive` or `-y` installs without opening the menu and accepts the setup defaults.

The installer creates the `damx-manager` and `damx-profile` commands. If it adds your user to the `linuwu_sense` group, log out and back in for the new permissions to take effect.

To install or remove only the driver:

```bash
sudo ./drivers/install-driver.sh
sudo ./drivers/install-driver.sh --uninstall
```

## Usage

Open the graphical application from the applications menu or run:

```bash
damx-manager
```

CLI examples:

```bash
damx-profile status
damx-profile curve status
damx-profile curve preset --name "Quiet"
damx-profile curve enable
damx-profile curve disable
damx-profile set-profile balanced-performance
damx-profile list-apps
damx-profile add-app "Cyberpunk" cyberpunk2077 balanced-performance --curve Turbo
```

Run the process watcher and fan-curve controller in the foreground with:

```bash
damx-profile daemon
```

The application, CLI, and KDE widget language can be changed under **Settings → Interface language**. English and Brazilian Portuguese are available, and the choice is saved in `~/.config/damx/ui.json`; the widget picks it up when it refreshes application status. Application data and other settings are stored in `~/.config/damx/`.

## Tested system

This is the only system on which Profile Manager has been tested so far:

| Component | Test system |
| --- | --- |
| Laptop | Acer Nitro ANV15-51, BIOS V1.60 |
| Operating system | CachyOS Linux (rolling) |
| Kernel | `7.3.6-3-cachyos` |
| Desktop | KDE Plasma 6.8.3 on Wayland |
| CPU | 13th Gen Intel Core i5-13420H |
| Integrated graphics | Intel UHD Graphics (Raptor Lake-P) |
| Discrete GPU | NVIDIA GeForce RTX 3050 Laptop GPU, 6 GB |
| Python / Qt | Python 3.14.10 / Qt 6.12.1 |

The NVIDIA device was detected on the PCI bus, but the NVIDIA driver was not active when the system was identified. Sensor readings and thermal control for the discrete GPU are therefore not confirmed in this environment.

## Disclaimer

This software and the included driver are provided **“as is”**, without warranties of operation, compatibility, safety, or fitness for a particular purpose. Fan and profile controls access low-level firmware and kernel interfaces; behavior varies by laptop model, BIOS/UEFI, kernel, and system configuration.

Changing fan speeds or power limits can increase temperatures, cause instability or reduced performance, trigger thermal shutdowns, or, in unsuitable conditions, contribute to hardware damage. Monitor temperatures, keep system protection mechanisms enabled, and stop using the software if the laptop behaves unexpectedly. You are responsible for assessing the risks and for changes made to your equipment. The authors and contributors are not liable for damage, data loss, or other losses resulting from use of, or inability to use, this software.

The included Linuwu-Sense driver retains its license and attribution notices in [`drivers/Linuwu-Sense/LICENSE`](drivers/Linuwu-Sense/LICENSE) and [`drivers/Linuwu-Sense/README.md`](drivers/Linuwu-Sense/README.md).
