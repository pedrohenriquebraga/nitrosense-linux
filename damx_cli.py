#!/usr/bin/env python3
"""
DAMX CLI - Command Line Tool for Acoustic Fan Curves & App Performance Profiles
"""

import sys
import os
import argparse
import time

try:
    from damx_core import DAMXHardwareController
    from damx_autoprofile import AppRuleManager, AppProfileWatcher
    from damx_fancurve import FanCurve, FanCurveManager, FanCurveWorker
except ImportError:
    from .damx_core import DAMXHardwareController
    from .damx_autoprofile import AppRuleManager, AppProfileWatcher
    from .damx_fancurve import FanCurve, FanCurveManager, FanCurveWorker

def cmd_status(args, hw, rm, fcm):
    print("=== DAMX Status ===")
    current_prof = hw.get_current_profile()
    available_profs = hw.get_available_profiles()
    print(f"Perfil Ativo: {current_prof.upper()} (Disponíveis: {', '.join(available_profs)})")

    fans = hw.get_fan_speeds()
    temps = hw.get_temperatures()
    print(f"CPU: {fans['cpu_rpm']} RPM | Temp: {temps.get('cpu', 0)}°C")
    print(f"GPU: {fans['gpu_rpm']} RPM | Temp: {temps.get('gpu', 0)}°C")
    print(f"Alimentação AC: {'Conectado' if hw.is_on_ac() else 'Bateria'}")
    print(f"Auto-Perfis por App: {'Ativado' if rm.config.get('enabled') else 'Desativado'}")

    curve_enabled = fcm.config.get("enabled", False)
    preset = fcm.config.get("selected_preset_cpu", "Silenciosa")
    print(f"Curva de Fans Personalizada: {'Ativada' if curve_enabled else 'Desativada'} (Preset: {preset})")

    if hw.is_damx_daemon_active():
        print("Integração DAMX: DAMX-Daemon Oficial Conectado (/var/run/DAMX.sock)")
    else:
        print("Integração DAMX: Modo Driver WMI Independente (Linuwu-Sense)")

def cmd_set_profile(args, hw, rm, fcm):
    ok, msg = hw.set_thermal_profile(args.profile)
    print(msg)
    if ok:
        synced = fcm.sync_preset_with_profile(args.profile)
        if synced:
            print(f"Curva de fan alinhada automaticamente para: '{synced}'")

def cmd_list_apps(args, hw, rm, fcm):
    print("=== Regras de Aplicativos Configuradas ===")
    apps = rm.config.get("apps", [])
    if not apps:
        print("Nenhuma regra configurada.")
        return
    for idx, a in enumerate(apps, 1):
        status = "ATIVO" if a.get("enabled", True) else "DESATIVADO"
        curv = a.get("fan_curve", "Padrão do Sistema")
        print(f"[{idx}] {a.get('name')} | Processo: '{a.get('pattern')}' | Perfil: {a.get('profile')} | Curva: {curv} | [{status}]")

def cmd_add_app(args, hw, rm, fcm):
    rule = rm.add_rule(
        name=args.name,
        pattern=args.pattern,
        profile=args.profile,
        fan_curve=args.curve
    )
    print(f"Regra adicionada com sucesso para '{args.name}' com Curva '{args.curve}' (ID: {rule['id']})")

def cmd_curve(args, hw, rm, fcm):
    if args.action == "status":
        cfg = fcm.config
        print("=== Status da Curva de Fans ===")
        print(f"Ativada: {'Sim' if cfg.get('enabled') else 'Não'}")
        preset = cfg.get("selected_preset_cpu", "Acústica Constante (Platô)")
        print(f"Preset Atual: {preset}")
        curve = fcm.get_curve(preset)
        print("Pontos da Curva (Temp -> Fan %):")
        for t, s in curve.points:
            print(f"  • {t}°C -> {s}%")
    elif args.action == "enable":
        fcm.config["enabled"] = True
        fcm.save_config()
        print("Curva de fans dinâmica ativada com sucesso.")
    elif args.action == "disable":
        fcm.config["enabled"] = False
        fcm.save_config()
        hw.set_fan_speed(0, 0)
        print("Curva de fans desativada. Fans restauradas para modo automático da BIOS/DAMX.")
    elif args.action == "preset":
        if args.name not in fcm.config.get("presets", {}):
            print(f"Preset '{args.name}' não encontrado. Disponíveis: {', '.join(fcm.config.get('presets', {}).keys())}")
            return
        fcm.config["selected_preset_cpu"] = args.name
        fcm.config["selected_preset_gpu"] = args.name
        fcm.save_config()
        print(f"Preset de curva alterado para '{args.name}'.")

def cmd_daemon(args, hw, rm, fcm):
    print("Iniciando DAMX Watcher & Fan Curve em modo daemon (pressione Ctrl+C para parar)...")
    worker = FanCurveWorker(fcm, hw)
    if fcm.config.get("enabled", True):
        worker.start()

    def on_change(rule):
        if rule:
            curv = rule.get("fan_curve", "Padrão do Sistema")
            print(f"[{time.strftime('%X')}] App ativado: {rule.get('name')} -> Perfil: {rule.get('profile')} | Curva: {curv}")
        else:
            print(f"[{time.strftime('%X')}] App fechado -> Configurações padrão restauradas")

    watcher = AppProfileWatcher(rm, hw, curve_worker=worker, on_app_changed=on_change)
    watcher.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nEncerrando daemon...")
        watcher.stop()
        worker.stop()

def main():
    parser = argparse.ArgumentParser(description="DAMX CLI - Acoustic Curves & Performance Profiles")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # status
    p_status = subparsers.add_parser("status", help="Exibe status de fans, temperaturas e perfis")

    # set-profile
    p_prof = subparsers.add_parser("set-profile", help="Define perfil termico global")
    p_prof.add_argument("profile", help="Nome do perfil (ex: quiet, balanced, balanced-performance, turbo)")

    # curve
    p_curv = subparsers.add_parser("curve", help="Gerencia curvas de ventoinhas personalizaveis")
    p_curv.add_argument("action", choices=["status", "enable", "disable", "preset"], help="Acao a executar")
    p_curv.add_argument("--name", help="Nome do preset (ex: 'Eco', 'Silenciosa', 'Normal', 'Desempenho', 'Turbo', 'Personalizado')")

    # list-apps
    p_list = subparsers.add_parser("list-apps", help="Lista aplicativos monitorados")

    # add-app
    p_add = subparsers.add_parser("add-app", help="Adiciona regra de auto-perfil para um aplicativo")
    p_add.add_argument("name", help="Nome amigavel do app")
    p_add.add_argument("pattern", help="Nome do processo ou executavel (ex: steam, cyberpunk2077)")
    p_add.add_argument("profile", help="Perfil termico desejado (ex: balanced-performance, quiet)")
    p_add.add_argument("--curve", default="Padrão do Sistema", help="Curva termica desejada para o app")

    # daemon
    p_daemon = subparsers.add_parser("daemon", help="Executa o monitor de processos em segundo plano")

    args = parser.parse_args()
    hw = DAMXHardwareController()
    rm = AppRuleManager()
    fcm = FanCurveManager()

    cmds = {
        "status": cmd_status,
        "set-profile": cmd_set_profile,
        "curve": cmd_curve,
        "list-apps": cmd_list_apps,
        "add-app": cmd_add_app,
        "daemon": cmd_daemon
    }

    cmds[args.command](args, hw, rm, fcm)

if __name__ == "__main__":
    main()
