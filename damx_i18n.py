"""Small built-in Portuguese/English localization support for the GUI."""

import json
import os
import re

LANGUAGE_PATH = os.path.expanduser("~/.config/damx/ui.json")

PT_TO_EN = {
    "LANGUAGE / IDIOMA": "LANGUAGE", "Idioma da interface:": "Interface language:",
    "DAMX NitroSense - Controle Térmico & Perfis": "DAMX NitroSense - Thermal Control & Profiles",
    "CONTROLE TÉRMICO ACÚSTICO & PERFIS AUTOMÁTICOS": "ACOUSTIC THERMAL CONTROL & AUTOMATIC PROFILES",
    "TEMPERATURA": "TEMPERATURE", "VENTOINHA": "FAN", "CURVA ACÚSTICA:": "FAN CURVE:",
    "TETO ACÚSTICO": "FAN SPEED LIMIT", "MONITORAMENTO TÉRMICO EM TEMPO REAL": "LIVE THERMAL MONITORING",
    "Agora": "Now", "Configurar Regra de Aplicativo": "Configure App Rule", "Editar Regra": "Edit Rule",
    "PERFIL DE DESEMPENHO & CURVA POR APLICATIVO": "PERFORMANCE PROFILE & PER-APP CURVE",
    "Listar jogos instalados": "List installed games", "Jogos instalados": "Installed games",
    "Selecionar jogo instalado...": "Select installed game...", "Selecionar jogo instalado": "Select installed game",
    "Escolha um jogo para preencher o nome e sugerir o processo. Confira o processo antes de salvar, pois o executável pode variar.": "Choose a game to fill in its name and suggest a process. Check the process before saving because the executable can vary.",
    "Usar jogo selecionado": "Use selected game",
    "🎧   EASYEFFECTS": "🎧   EASYEFFECTS",
    "EASYEFFECTS — PRESETS DE ÁUDIO": "EASYEFFECTS — AUDIO PRESETS",
    "Escolha um preset padrão. Regras por aplicativo têm prioridade; sem uma regra específica, o DAMX usa o preset associado à saída atual e depois o padrão global.": "Choose a default preset. App rules take priority; without a specific rule, DAMX uses the preset assigned to the current output and then the global default.",
    "EasyEffects não foi detectado. Instale-o para listar e aplicar presets de áudio.": "EasyEffects was not detected. Install it to list and apply audio presets.",
    "PRESET DE ÁUDIO PADRÃO": "DEFAULT AUDIO PRESET",
    "Usado como fallback quando não há preset definido para o aplicativo nem para a saída atual.": "Used as a fallback when no preset is set for the app or current output.",
    "Sem preset padrão": "No default preset", "Aplicar preset padrão": "Apply default preset",
    "Preset de Áudio": "Audio Preset", "Preset EasyEffects:": "EasyEffects Preset:",
    "Usar padrão de áudio": "Use default audio preset", "Padrão": "Default",
    "Nenhum preset padrão selecionado.": "No default preset selected.",
    "Nenhum preset de saída encontrado. Crie ou importe um preset no EasyEffects e atualize a lista.": "No output presets found. Create or import a preset in EasyEffects and refresh the list.",
    "PRESETS POR DISPOSITIVO DE SAÍDA": "PRESETS BY OUTPUT DEVICE",
    "Associe um preset a cada saída. O DAMX detecta a troca do dispositivo padrão e aplica a associação; regras específicas de aplicativo têm prioridade.": "Assign a preset to each output. DAMX detects when the default device changes and applies its preset; app-specific rules take priority.",
    "Selecionar preset...": "Select preset...", "Salvar associação": "Save association",
    "Atualizar dispositivos": "Refresh devices", "Dispositivo": "Device",
    "Remover associação selecionada": "Remove selected association",
    "Nenhum dispositivo de saída foi encontrado pelo PipeWire/PulseAudio.": "No output device was found through PipeWire/PulseAudio.",
    "Selecione um dispositivo e um preset antes de salvar.": "Select a device and a preset before saving.",
    "Selecione uma associação na lista para removê-la.": "Select an association from the list to remove it.",
    "Associação removida.": "Association removed.", "Saída sem associação; preset de áudio anterior restaurado.": "Output has no association; previous audio preset restored.",
    "Diagnosticar conflitos": "Check for conflicts", "Diagnóstico de Regras": "Rule Diagnostics",
    "Conflitos entre Regras": "Rule Conflicts", "✓ Nenhum conflito de regras habilitadas detectado.": "✓ No conflicts among enabled rules detected.",
    "Nenhum conflito de regras habilitadas foi identificado.": "No conflicts among enabled rules were found.",
    "As regras abaixo podem corresponder ao mesmo processo e configuram ações diferentes:": "The rules below may match the same process and configure different actions:",
    "Padrões idênticos": "Identical patterns", "Um padrão está contido no outro": "One pattern contains the other",
    "Será aplicada:": "Rule applied:", "(o DAMX prioriza o padrão mais longo; empates seguem a ordem da tabela).": "(DAMX prioritizes the longest pattern; ties follow the table order).",
    "INTEGRAÇÃO COM EASYEFFECTS": "EASYEFFECTS INTEGRATION",
    "Selecione e aplique um preset de saída salvo no EasyEffects.": "Select and apply an output preset saved in EasyEffects.",
    "Atualizar lista": "Refresh list", "Aplicar preset": "Apply preset",
    "Gerenciar curvas personalizadas...": "Manage custom curves...",
    "Gerenciar Curvas Personalizadas": "Manage Custom Curves", "CURVAS PERSONALIZADAS": "CUSTOM CURVES",
    "Crie e edite várias curvas. Arraste os nós no gráfico para ajustar temperatura e velocidade.": "Create and edit multiple curves. Drag points on the graph to adjust temperature and fan speed.",
    "Nova curva": "New curve", "Duplicar curva": "Duplicate curve", "Renomear": "Rename", "Excluir curva": "Delete curve",
    "Nenhuma curva selecionada": "No curve selected", "Arrastar nó: editar · Duplo clique: adicionar nó · Clique direito no nó: excluir (mínimo 2, máximo 12)": "Drag a point: edit · Double-click: add a point · Right-click a point: delete (minimum 2, maximum 12)",
    "Salvar alterações": "Save changes", "Nome da curva:": "Curve name:", "Novo nome:": "New name:",
    "Nome reservado": "Reserved name", "Esse nome pertence a uma curva predefinida.": "That name belongs to a built-in curve.",
    "Nome já utilizado": "Name already in use", "Já existe uma curva com esse nome.": "A curve with that name already exists.",
    "Deseja excluir a curva '": "Delete curve '", "'?": "'?",
    "Nenhum preset de saída encontrado": "No output presets found",
    "Nenhum preset de saída disponível.": "No output preset is available.",
    "Preset '": "Preset '", "' aplicado.": "' applied.",
    "Jogos encontrados nos metadados locais da Steam, Heroic e Lutris.": "Games found in local Steam, Heroic, and Lutris metadata.",
    "Jogo": "Game", "Launcher": "Launcher", "Fechar": "Close",
    "Nenhum jogo instalado foi encontrado. Verifique se os launchers usam os diretórios padrão.": "No installed games found. Check whether the launchers use their default directories.",
    "Quando este aplicativo abrir, o DAMX NitroSense ativará automaticamente o modo e a curva acústica selecionados.": "When this application starts, DAMX NitroSense will automatically apply the selected mode and fan curve.",
    "Ex: Steam, Cyberpunk 2077, Blender, VS Code": "e.g. Steam, Cyberpunk 2077, Blender, VS Code",
    "Ex: steam, cyberpunk2077, blender, code": "e.g. steam, cyberpunk2077, blender, code",
    "Nome do App:": "Application name:", "Executável / Processo:": "Executable / Process:",
    "Modo NitroSense:": "NitroSense mode:", "Curva Térmica Acústica:": "Fan curve:",
    "Padrão do Sistema": "System Default", "Desativado (0%)": "Disabled (0%)",
    "Ativo até 10% de bateria": "Active up to 10% battery", "Ativo até 20% de bateria": "Active up to 20% battery",
    "Ativo até 30% de bateria": "Active up to 30% battery",
    "CPU: --%  |  RAM: --%  |  Bateria: --%": "CPU: --%  |  RAM: --%  |  Battery: --%",
    "Média Térmica: CPU --°C  |  GPU --°C": "Average Temperature: CPU --°C  |  GPU --°C",
    "Picos da Sessão: CPU --°C  |  GPU --°C": "Session Peaks: CPU --°C  |  GPU --°C",
    "✓ DAMX-Daemon Oficial detectado e sincronizado via /var/run/DAMX.sock": "✓ DAMX Daemon detected and synchronized via /var/run/DAMX.sock",
    "✓ Driver Linuwu-Sense ativo diretamente (Modo WMI Completo)": "✓ Linuwu-Sense driver active (full WMI mode)",
    "✓ Driver oficial acer_wmi (predator_v4) ativo — Perfis EC, Temps e RPM ativos": "✓ acer_wmi (predator_v4) driver active — EC profiles, temperatures and RPM available",
    "⚠ Modo CPU/Software ativo (driver Linuwu-Sense ausente — controle de fans indisponível neste kernel)": "⚠ CPU/software mode active (Linuwu-Sense driver unavailable — fan control is not supported by this kernel)",
    "Apps Abertos Agora...": "Currently Running Apps...", "FAN:": "FAN:",
    "Nenhum": "None", "Nenhum app monitorado em execução": "No monitored app is running",
    "Ativo": "Enabled", "Aplicativo / Jogo": "Application / Game", "Processo": "Process",
    "Modo NitroSense": "NitroSense mode", "Curva Associada": "Assigned Curve",
    "Bateria:": "Battery:", "bateria": "battery", "na Tomada": "on AC power",
    "Padrão do Sistema": "System Default", "Acústico": "Fan", "Fans": "Fans",
    "Controle de Perfil de Energia do Sistema": "System Power Profile Control",
    "Nome:": "Name:", "MODO DE DESEMPENHO GLOBAL DO NOTEBOOK": "GLOBAL LAPTOP PERFORMANCE MODE",
    "MODO:": "MODE:", "ECO": "ECO", "SILENCIOSO": "QUIET",
    "EQUILIBRADO": "BALANCED", "DESEMPENHO": "PERFORMANCE", "TURBO": "TURBO",
    "SILENCIOSA": "QUIET", "NORMAL": "BALANCED", "PERSONALIZADO": "CUSTOM",
    "🏠   PAINEL INICIAL": "🏠   DASHBOARD", "🌀   CURVAS DE FAN": "🌀   FAN CURVES",
    "🎮   PERFIS POR APP": "🎮   APP PROFILES", "🔋   RECURSOS ACER": "🔋   ACER FEATURES",
    "⚙️   SISTEMA": "⚙️   SETTINGS", "● MONITORAMENTO ATIVO": "● MONITORING ACTIVE",
    "Curva: Silenciosa": "Curve: Quiet", "RESUMO NITROSENSE": "NITROSENSE OVERVIEW",
    "Curva Ativa: --": "Active Curve: --", "App Monitorado: Nenhum": "Monitored App: None",
    "Picos da Sessão: CPU --°C  |  GPU --°C": "Session Peaks: CPU --°C  |  GPU --°C",
    "Zerar": "Reset", "Média Térmica: CPU --°C  |  GPU --°C": "Average Temperature: CPU --°C  |  GPU --°C",
    "Tempo por Modo: --": "Time by Mode: --", "CONFIGURAR CURVAS DE FAN →": "CONFIGURE FAN CURVES →",
    "GERENCIAR PERFIS POR APP →": "MANAGE APP PROFILES →",
    "Ativar Curva Acústica Dinâmica": "Enable Dynamic Fan Curve", "PRESET ACÚSTICO:": "FAN CURVE PRESET:",
    "Amortecimento Acústico Adaptativo (Anti-Pulsos)": "Adaptive Fan Smoothing (Anti-Oscillation)",
    "Alinhar curva ao modo Acer (Eco / Silencioso / Equilibrado / Desempenho)": "Sync curve with Acer mode (Eco / Quiet / Balanced / Performance)",
    "Restaurar Modo Automático (BIOS)": "Restore Automatic Mode (BIOS)",
    "+ ADICIONAR PONTO": "+ ADD POINT", "SALVAR EM 'PERSONALIZADO'": "SAVE AS 'CUSTOM'",
    "Ativar Troca Automática de Modos & Curvas por Aplicativo": "Enable Automatic Mode & Curve Switching per App",
    "Nenhum app monitorado em execução": "No monitored app is running", "+ ADICIONAR APLICATIVO": "+ ADD APPLICATION",
    "Editar Regra": "Edit Rule", "Remover Regra": "Remove Rule", "Testar Regra Selecionada": "Test Selected Rule",
    "GERENCIAMENTO E SAÚDE DA BATERIA": "BATTERY MANAGEMENT & HEALTH",
    "Limite de Carga da Bateria (80%) — Protege a vida útil da bateria": "Battery Charge Limit (80%) — Helps preserve battery health",
    "Recomendado se você usa o notebook na tomada a maior parte do tempo. Interrompe a carga em 80% para evitar desgaste prematuro das células.": "Recommended if your laptop is plugged in most of the time. Stops charging at 80% to help reduce battery wear.",
    "Calibração de Bateria Acer (Ciclo completo de descarga/recarga)": "Acer Battery Calibration (Full discharge/charge cycle)",
    "Mantenha o carregador conectado ao ativar. O notebook descarregará e recarregará a bateria para recalibrar a leitura de porcentagem.": "Keep the charger connected when enabling this. The laptop will discharge and recharge the battery to recalibrate its percentage reading.",
    "CARREGAMENTO USB & ILUMINAÇÃO DO TECLADO": "USB CHARGING & KEYBOARD BACKLIGHT",
    "Desligar luz de fundo do teclado automaticamente após 30 segundos sem uso": "Turn off keyboard backlight after 30 seconds of inactivity",
    "INFORMAÇÕES DO MÓDULO ACER NITROSENSE": "ACER NITROSENSE MODULE INFORMATION",
    "CONTROLE DE PERFIL DE ENERGIA DO SISTEMA": "SYSTEM POWER PROFILE CONTROL",
    "MODO DE DESEMPENHO GLOBAL DO NOTEBOOK": "GLOBAL LAPTOP PERFORMANCE MODE",
    "Selecione o modo padrão da plataforma quando nenhum aplicativo monitorado estiver aberto:": "Choose the platform mode to use when no monitored application is running:",
    "ENERGIA AUTOMÁTICA (TOMADA VS. BATERIA)": "AUTOMATIC POWER MODE (AC VS. BATTERY)",
    "Alternar modo automaticamente ao conectar/desconectar o carregador": "Automatically switch mode when connecting or disconnecting the charger",
    "Na Tomada (AC):": "On AC power:", "Na Bateria:": "On battery:", "mudar para:": "switch to:",
    "TETO ACÚSTICO DAS VENTOINHAS (80% – 100%)": "FAN SPEED LIMIT (80%–100%)",
    "ECO (CPU) E RESFRIAMENTO PÓS-JOGO": "ECO (CPU) & POST-GAME COOLING",
    "Resfriamento pós-jogo ao fechar app:": "Post-game cooling after an app closes:", "ou até <": "or until below",
    "Fan:": "Fan:", "Desativar Turbo Boost no modo Eco": "Disable Turbo Boost in Eco mode", "EPP no Eco:": "Eco mode EPP:",
    "INTEGRAÇÃO COM O HARDWARE ACER / DAMX": "ACER HARDWARE / DAMX INTEGRATION",
    "Verificando comunicação com DAMX-Daemon...": "Checking connection to DAMX Daemon...",
    "INICIALIZAÇÃO AUTOMÁTICA, SEGUNDO PLANO & MENU": "AUTOSTART, BACKGROUND & APPLICATION MENU",
    "Iniciar DAMX NitroSense automaticamente ao ligar o computador": "Start DAMX NitroSense automatically when you log in",
    "Iniciar minimizado em segundo plano (bandeja do sistema) ao ligar": "Start minimized to the system tray when you log in",
    "Manter funcionando em segundo plano (bandeja) ao fechar a janela": "Keep running in the system tray when the window is closed",
    "Atualizar / Reinstalar Atalho no Menu de Aplicativos": "Update / Reinstall Application Menu Shortcut",
    "Instalar Widget no Painel do KDE Plasma": "Install KDE Plasma Widget", "Encerrar Completamente": "Exit Completely",
    "PERFIL DE DESEMPENHO & CURVA POR APLICATIVO": "PERFORMANCE PROFILE & PER-APP CURVE",
    "Selecionar dos Apps Abertos Agora...": "Select from Currently Running Apps...", "Cancelar": "Cancel",
    "SALVAR REGRA": "SAVE RULE", "SELECIONAR": "SELECT", "Filtrar processos abertos...": "Filter running processes...",
    "Atenção": "Attention", "Aviso": "Notice", "Erro": "Error", "Curva Salva": "Curve Saved",
    "Modo Automático": "Automatic Mode", "Widget não encontrado": "Widget Not Found",
    "Erro ao instalar widget": "Widget Installation Failed", "Menu Atualizado": "Menu Updated",
    "Abrir DAMX NitroSense": "Open DAMX NitroSense", "Sair Completamente": "Exit Completely",
    "Curva Dinâmica Ativada": "Dynamic Curve Enabled", "Preset Acústico": "Fan Curve Preset",
    "DAMX NitroSense Ativo": "DAMX NitroSense Active", "Curva alterada para": "Curve changed to",
    "Modo alterado para": "Mode changed to", "Modo: Eco": "Mode: Eco", "Modo: Silenciosa": "Mode: Quiet",
    "Modo: Normal": "Mode: Balanced", "Modo: Desempenho": "Mode: Performance", "Modo: Turbo": "Mode: Turbo",
    "Curva alterada para ": "Curve changed to ", "Nenhum app monitorado em execução": "No monitored app is running",
    "Modo:": "Mode:", "Curva:": "Curve:", "Curva Ativa:": "Active Curve:",
    "Teto Acústico: Máximo ": "Fan speed limit: ", "MÁX.": "MAX.", "NÓS DE CONTROLE DA CURVA ATIVA": "ACTIVE CURVE CONTROL POINTS",
    "TEMP:": "TEMP:", "NÓ ": "NODE ", "PERSONALIZADO": "CUSTOM",
    "Eco": "Eco", "Silenciosa": "Quiet", "Normal": "Balanced", "Desempenho": "Performance",
    "Turbo": "Turbo", "Personalizado": "Custom",
    "Modo Eco (Economia de Energia):": "Eco Mode (Power Saving):",
    "Modo Silencioso (Quiet):": "Quiet Mode:", "Modo Normal (Equilibrado):": "Balanced Mode:",
    "Modo Desempenho (Stealth Gaming):": "Performance Mode:", "Modo Turbo (Máxima Refrigeração):": "Turbo Mode (Maximum Cooling):",
    "Curva Personalizada:": "Custom Curve:", "Defina seus próprios pontos de temperatura e velocidade livremente (limitado a ": "Set your own temperature and fan speed points (limited to ",
    "Por padrão, o DAMX não altera os perfis de energia/desempenho do Linux ": "By default, DAMX does not change Linux power/performance profiles ",
    "(power-profiles-daemon, EPP, Turbo Boost) — deixando o gerenciamento de ": "(power-profiles-daemon, EPP, Turbo Boost), leaving power management ",
    "energia inteiramente nas mãos do usuário.\nHabilite abaixo apenas se quiser que o app controle essas configurações automaticamente.": "entirely under your control.\nEnable the option below only if you want the app to manage these settings automatically.",
    "Permitir que o DAMX gerencie o perfil de energia do Linux (EPP, Turbo Boost, power-profiles-daemon)": "Allow DAMX to manage Linux power profiles (EPP, Turbo Boost, power-profiles-daemon)",
    "Quando desmarcado (padrão), o DAMX controla apenas as ventoinhas via curva acústica e NÃO toca\n": "When unchecked (default), DAMX only controls fans through the fan curve and does NOT change\n",
    "nos perfis de energia do Linux (powerprofilesctl, EPP, Turbo Boost, platform_profile).\n": "Linux power profiles (powerprofilesctl, EPP, Turbo Boost, platform_profile).\n",
    "O usuário pode continuar usando o KDE Power Management, TLP, auto-cpufreq, GNOME Power, etc.": "You can continue using KDE Power Management, TLP, auto-cpufreq, GNOME Power, and similar tools.",
    "Carregamento USB com Notebook Desligado (Power-Off USB Charging):": "USB charging while the laptop is off:",
    "Desligar luz de fundo do teclado automaticamente após 30 segundos sem uso": "Turn off keyboard backlight after 30 seconds of inactivity",
    "Selecione um Processo em Execução": "Select a Running Process", "Preencha o Nome e o Executável/Processo.": "Enter an application name and executable/process.",
    "A curva deve ter pelo menos 2 pontos de temperatura para controle térmico.": "A fan curve needs at least two temperature points.",
    "Os pontos da curva foram salvos com sucesso no perfil 'Personalizado'!": "Curve points were saved to the 'Custom' preset.",
    "Velocidade das fans restaurada para o controle automático da BIOS/DAMX.": "Fan control has been returned to automatic BIOS/DAMX mode.",
    "Selecione uma regra na tabela para editar.": "Select a rule from the table to edit.",
    "Selecione uma regra na tabela para remover.": "Select a rule from the table to remove.",
    "Selecione uma regra na tabela para testar.": "Select a rule from the table to test.",
    "Confirmar Remoção": "Confirm Removal", "Deseja remover a regra para ": "Remove the rule for ",
    "Teste Aplicado": "Test Applied", "aplicada temporariamente para teste!": "was applied temporarily for testing!",
    "Pasta do widget não encontrada em:\n": "Widget folder not found at:\n",
    "O kpackagetool do KDE não foi encontrado. Instale o pacote de desenvolvimento do Plasma.": "KDE kpackagetool was not found. Install the Plasma development package.",
    "Widget DAMX NitroSense instalado com sucesso!\n\nAdicione-o ao painel pelo menu de widgets do Plasma.": "DAMX NitroSense widget installed.\n\nAdd it to the panel from the Plasma Widgets menu.",
    "Falha ao criar atalho no menu: ": "Could not create the application menu shortcut: ",
    "Atalho do DAMX NitroSense atualizado no menu de aplicativos com sucesso!": "DAMX NitroSense application menu shortcut updated.",
    "Troca automática desativada.": "Automatic switching is disabled.",
    "Aguardando leitura da alimentação.": "Waiting for power source status.",
    "Nenhum perfil de bateria compatível": "No compatible battery profile",
    "Este hardware não oferece um perfil permitido para uso na bateria.": "This hardware does not provide an allowed profile for battery use.",
    "Este modo não está disponível nos atalhos enquanto o notebook está na bateria.": "This mode is unavailable in quick controls while the laptop is on battery.",
    "Modo manual ": "Manual mode ",
    " mantido até a próxima troca de alimentação.": " kept until the next power source change.",
    "Não foi possível aplicar ": "Could not apply ",
    "Falha ao alterar modo": "Mode change failed",
    "KDE Plasma 6 não detectado": "KDE Plasma 6 not detected",
    "Este widget requer Plasma 6 e a ferramenta kpackagetool6.": "This widget requires Plasma 6 and the kpackagetool6 utility.",
    "Erro ao instalar widget": "Widget installation failed",
    "Não foi possível confirmar a instalação do widget": "Could not verify widget installation",
    "O kpackagetool6 não encontrou com.damx.nitrosense após a instalação.": "kpackagetool6 could not find com.damx.nitrosense after installation.",
    "O pacote foi instalado. Não encontrei qdbus6 para adicioná-lo automaticamente. Abra Adicionar Widgets no Plasma e procure por DAMX NitroSense.": "The package is installed. qdbus6 was not found to add it automatically. Open Add Widgets in Plasma and look for DAMX NitroSense.",
    "Widget instalado, mas não adicionado ao painel": "Widget installed, but not added to panel",
    "O pacote está instalado, mas não consegui incluí-lo no painel. Tente novamente após reiniciar o Plasma.": "The package is installed, but I could not add it to the panel. Try again after restarting Plasma.",
    "Widget DAMX NitroSense instalado": "DAMX NitroSense widget installed",
    "O widget foi instalado e adicionado ao painel do KDE Plasma.": "The widget was installed and added to the KDE Plasma panel.",
    "Não foi possível detectar se o notebook está na tomada ou na bateria.": "Could not detect whether the laptop is on AC power or battery.",
    "Aguardando o app monitorado terminar para aplicar o perfil de energia.": "Waiting for the monitored app to close before applying the power profile.",
    "Altere a configuração ou reconecte o carregador para tentar novamente.": "Change the setting or reconnect the charger to try again.",
    "Intervalo mínimo entre mudanças:": "Minimum interval between changes:",
    "Antecipar aumento de temperatura (somente Desempenho/Turbo)": "Anticipate temperature rises (Performance/Turbo only)",
    "Estima a tendência usando várias leituras recentes para filtrar oscilações. Prevê uma subida curta e limitada após detectar aquecimento contínuo. A previsão é limitada e só atua nas curvas de Desempenho/Turbo.": "Estimates the trend from several recent readings to filter fluctuations. It predicts a short, bounded rise after detecting sustained heating. Prediction only applies to Performance/Turbo curves.",
    "TESTE COMPARATIVO DA PREVISÃO": "PREDICTION COMPARISON TEST",
    "Duração:": "Duration:", " s por etapa": " s per phase", "Iniciar comparação": "Start comparison", "Parar teste": "Stop test",
    "Compara quatro etapas alternadas e ignora os primeiros 10 s de cada etapa.": "Compares four alternating phases and skips the first 10 seconds of each phase.",
    "Previsão térmica: desligada": "Temperature prediction: off",
    "Previsão térmica: controle dinâmico de fan desativado": "Temperature prediction: dynamic fan control is off",
    "Previsão térmica: disponível nos modos Desempenho/Turbo": "Temperature prediction: available in Performance/Turbo modes",
    "Previsão ativa — CPU: ": "Prediction active — CPU: ", "; GPU: ": "; GPU: ",
    "Previsão térmica: monitorando tendência de temperatura": "Temperature prediction: monitoring temperature trend",
    "⚠ RPM zerado com comando de rotação ativo: ": "⚠ Zero RPM with fan command active: ", ". Verifique a ventoinha.": ". Check the fan.",
    "Ative o modo Desempenho/Turbo para iniciar a comparação.": "Enable Performance/Turbo mode to start the comparison.",
    "Ative a curva dinâmica antes de iniciar a comparação.": "Enable the dynamic fan curve before starting the comparison.",
    "Etapa 1/2: previsão desligada — ": "Phase 1/2: prediction off — ",
    "Etapa 2/2: previsão ligada — ": "Phase 2/2: prediction on — ",
    "Etapa 1/4: previsão desligada — ": "Phase 1/4: prediction off — ",
    "Etapa 2/4: previsão ligada — ": "Phase 2/4: prediction on — ",
    "Etapa 3/4: previsão ligada — ": "Phase 3/4: prediction on — ",
    "Etapa 4/4: previsão desligada — ": "Phase 4/4: prediction off — ",
    "Teste interrompido; configuração original restaurada.": "Test stopped; original setting restored.",
    "Teste encerrado porque o modo Desempenho/Turbo deixou de estar ativo.": "Test ended because Performance/Turbo mode is no longer active.",
    "Concluído — CPU média: desligada ": "Complete — average CPU: off ", " / ligada ": " / on ",
    "GPU média: desligada ": "average GPU: off ", "comandos de fan (desligada/ligada): ": "fan commands (off/on): ",
    "sem leitura": "no reading",
    "Compare com cargas semelhantes para interpretar o resultado.": "Compare similar workloads to interpret the result.",
    "Silencioso/Normal: rampa suave (6% subida / 5% descida por passo de 1,5s) com filtro térmico contra picos curtos.\nDesempenho/Turbo: resposta térmica filtrada e rampa gradual para reduzir pulsos, mantendo prioridade para picos críticos de temperatura.": "Quiet/Balanced: smooth ramp (6% up / 5% down per 1.5s step) with thermal filtering against short spikes.\nPerformance/Turbo: filtered thermal response and gradual ramp to reduce pulsing, while prioritizing critical temperature spikes.",
    "Driver Linuwu-Sense / Acer-WMI versão: ": "Linuwu-Sense / Acer-WMI driver version: ", "versão: ": "version: ",
    "Carregamento USB com Notebook Desligado (Power-Off USB Charging):": "USB charging while the laptop is off:",
    "Bateria: ": "Battery: ", "● Ativo:": "● Active:", " | Modo:": " | Mode:", " | Curva:": " | Curve:",
    "App Monitorado: Nenhum em execução": "Monitored App: None running",
    "Nenhum app monitorado em execução": "No monitored app is running",
    "Perfil alterado para ": "Profile changed to ", "Modo alterado para ": "Mode changed to ",
    "Perfil Ativo:": "Active profile:", "Disponíveis:": "Available:", "Temp:": "Temperature:",
    "Alimentação AC:": "AC power:", "Conectado": "Connected", "Auto-Perfis por App:": "Per-app profiles:",
    "Ativado": "Enabled", "Desativado": "Disabled", "Ativada": "Enabled", "Desativada": "Disabled",
    "Curva de Fans Personalizada:": "Custom Fan Curve:", "Preset:": "Preset:",
    "Integração DAMX:": "DAMX integration:", "Modo Driver WMI Independente": "Standalone WMI driver mode",
    "=== Regras de Aplicativos Configuradas ===": "=== Configured Application Rules ===",
    "Nenhuma regra configurada.": "No rules configured.", "Processo:": "Process:", "Perfil:": "Profile:",
    "Curva:": "Curve:", "Regra adicionada com sucesso para ": "Rule added successfully for ",
    "com Curva ": "with curve ", "=== Status da Curva de Fans ===": "=== Fan Curve Status ===",
    "Preset Atual:": "Current Preset:", "Pontos da Curva (Temp -> Fan %):": "Curve Points (Temperature -> Fan %):",
    "°C -> ": "°C -> ", "Curva de fans dinâmica ativada com sucesso.": "Dynamic fan curve enabled.",
    "Curva de fans desativada. Fans restauradas para modo automático da BIOS/DAMX.": "Dynamic fan curve disabled. Fans returned to automatic BIOS/DAMX control.",
    "Preset '": "Preset '", "' não encontrado. Disponíveis:": "' not found. Available presets:",
    "Preset de curva alterado para ": "Fan curve preset changed to ",
    "Iniciando DAMX Watcher & Fan Curve em modo daemon (pressione Ctrl+C para parar)...": "Starting the DAMX watcher and fan curve daemon (press Ctrl+C to stop)...",
    "App ativado:": "App started:", "App fechado -> Configurações padrão restauradas": "App closed -> Default settings restored",
    "Encerrando daemon...": "Stopping daemon...", "Curva de fan alinhada automaticamente para:": "Fan curve automatically aligned to:",
    "Erro ao escrever perfil: ": "Could not write profile: ", "Falha de permissão: ": "Permission denied: ",
    "Erro ao alterar perfil: ": "Could not change profile: ",
    "Caminho de controle de ventoinhas não encontrado no sistema": "Fan control interface was not found on this system",
    "Permissão sem senha ainda não configurada para troca automática de perfil": "Passwordless permissions are not configured for automatic profile switching",
    "Sem permissão sem senha para ": "Passwordless permission is unavailable for ",
    "Velocidades ajustadas: CPU ": "Fan speeds set: CPU ", "Fans ajustadas para CPU: ": "Fan speeds set via daemon: CPU ",
    "Exibe status de fans, temperaturas e perfis": "Show fan, temperature, and profile status",
    "Define perfil termico global": "Set the global thermal profile",
    "Nome do perfil (ex: quiet, balanced, balanced-performance, turbo)": "Profile name (e.g. quiet, balanced, balanced-performance, turbo)",
    "Gerencia curvas de ventoinhas personalizaveis": "Manage customizable fan curves", "Acao a executar": "Action to perform",
    "Nome do preset (ex: 'Eco', 'Silenciosa', 'Normal', 'Desempenho', 'Turbo', 'Personalizado')": "Preset name (e.g. 'Eco', 'Quiet', 'Balanced', 'Performance', 'Turbo', 'Custom')",
    "Lista aplicativos monitorados": "List monitored applications",
    "Adiciona regra de auto-perfil para um aplicativo": "Add an automatic profile rule for an application",
    "Nome amigavel do app": "Application display name",
    "Nome do processo ou executavel (ex: steam, cyberpunk2077)": "Process or executable name (e.g. steam, cyberpunk2077)",
    "Perfil termico desejado (ex: balanced-performance, quiet)": "Thermal profile to apply (e.g. balanced-performance, quiet)",
    "Curva termica desejada para o app": "Fan curve to use for the application",
    "Executa o monitor de processos em segundo plano": "Run the process monitor in the background",
}

PRESET_PT_TO_EN = {
    "Eco": "Eco", "Silenciosa": "Quiet", "Normal": "Balanced",
    "Desempenho": "Performance", "Turbo": "Turbo", "Personalizado": "Custom",
}
PRESET_EN_TO_PT = {v: k for k, v in PRESET_PT_TO_EN.items()}


def load_language() -> str:
    try:
        with open(LANGUAGE_PATH, "r", encoding="utf-8") as f:
            lang = json.load(f).get("language", "pt")
            return lang if lang in ("pt", "en") else "pt"
    except (OSError, ValueError, TypeError):
        return "pt"


def save_language(language: str) -> None:
    os.makedirs(os.path.dirname(LANGUAGE_PATH), exist_ok=True)
    tmp_path = LANGUAGE_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump({"language": language}, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, LANGUAGE_PATH)


def translate(text: str, language: str) -> str:
    if language != "en" or not isinstance(text, str):
        return text
    if text in PT_TO_EN:
        return PT_TO_EN[text]

    preset_descriptions = {
        "<b>Modo Eco (Economia de Energia):</b>": "<b>Eco Mode (Power Saving):</b> Keeps fan speeds low at moderate temperatures and ramps up as the laptop heats up.",
        "<b>Modo Silencioso (Quiet):</b>": "<b>Quiet Mode:</b> Prioritizes low noise for light workloads, increasing fan speed gradually as temperatures rise.",
        "<b>Modo Normal (Equilibrado):</b>": "<b>Balanced Mode:</b> Balances noise and cooling for everyday use.",
        "<b>Modo Desempenho (Stealth Gaming):</b>": "<b>Performance Mode:</b> Uses a higher baseline fan speed and ramps up sooner under load, up to the configured limit.",
        "<b>Modo Turbo (Máxima Refrigeração):</b>": "<b>Turbo Mode (Maximum Cooling):</b> Prioritizes cooling with high fan speed, up to the configured limit.",
        "<b>Curva Personalizada:</b>": "<b>Custom Curve:</b> Define your own temperature and fan speed points, up to the configured limit.",
    }
    for prefix, translated in preset_descriptions.items():
        if text.startswith(prefix):
            return translated

    for source, target in sorted(PT_TO_EN.items(), key=lambda pair: len(pair[0]), reverse=True):
        if source in text:
            text = text.replace(source, target)

    patterns = (
        (r"^MODO: (.+)$", r"MODE: \1"),
        (r"^Curva: (.+)$", r"Curve: \1"),
        (r"^Curva Ativa: (.+)$", r"Active Curve: \1"),
        (r"^App Monitorado: (.+)$", r"Monitored App: \1"),
        (r"^App Ativo: (.+)$", r"Active App: \1"),
        (r"^Picos da Sessão: (.+)$", r"Session Peaks: \1"),
        (r"^Média Térmica: (.+)$", r"Average Temperature: \1"),
        (r"^Tempo por Modo: (.+)$", r"Time by Mode: \1"),
        (r"^Teto Acústico: Máximo (.+)$", r"Fan Speed Limit: \1"),
        (r"^NÓS DE CONTROLE DA CURVA ATIVA (.+)$", r"ACTIVE CURVE CONTROL POINTS \1"),
        (r"^⚠ (\d+) possível\(is\) conflito\(s\)\. Exemplo: '(.+?)' e '(.+?)' têm padrões sobrepostos\. Verifique qual regra será aplicada\.$", r"⚠ \1 possible rule conflict(s). Example: '\2' and '\3' have overlapping patterns. Check which rule will be applied."),
    )
    for pattern, replacement in patterns:
        if re.match(pattern, text):
            text = re.sub(pattern, replacement, text)
            break

    # Translate known preset names embedded in live status strings.
    for pt, en in PRESET_PT_TO_EN.items():
        text = re.sub(rf"\b{re.escape(pt)}\b", en, text)
    return text


def translate_widget_tree(root, language: str) -> None:
    """Translate widget text while retaining source strings for live language changes."""
    try:
        from PyQt6.QtWidgets import QWidget, QComboBox, QLineEdit, QTableWidget
        from PyQt6.QtGui import QAction
        from PyQt6.QtCore import Qt
    except (ImportError, TypeError):
        return

    objects = [root, *root.findChildren(QWidget), *root.findChildren(QAction)]

    seen = set()
    for obj in objects:
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        for getter_name, setter_name in (
            ("text", "setText"), ("title", "setTitle"), ("toolTip", "setToolTip"),
            ("windowTitle", "setWindowTitle"),
        ):
            if isinstance(obj, QLineEdit) and getter_name == "text":
                continue
            getter = getattr(obj, getter_name, None)
            setter = getattr(obj, setter_name, None)
            if not callable(getter) or not callable(setter):
                continue
            try:
                current = getter()
                source_prop = f"damx_i18n_{getter_name}_source"
                rendered_prop = f"damx_i18n_{getter_name}_rendered"
                language_prop = f"damx_i18n_{getter_name}_language"
                source = obj.property(source_prop)
                rendered = obj.property(rendered_prop)
                rendered_language = obj.property(language_prop)
                if source is not None and current == rendered and rendered_language == language:
                    continue
                if source is None or current != rendered:
                    source = current
                    obj.setProperty(source_prop, source)
                translated = translate(source, language)
                obj.setProperty(rendered_prop, translated)
                obj.setProperty(language_prop, language)
                if current != translated:
                    setter(translated)
            except (RuntimeError, TypeError):
                pass

        placeholder = getattr(obj, "placeholderText", None)
        set_placeholder = getattr(obj, "setPlaceholderText", None)
        if callable(placeholder) and callable(set_placeholder):
            try:
                current = placeholder()
                source = obj.property("damx_i18n_placeholder_source")
                rendered = obj.property("damx_i18n_placeholder_rendered")
                rendered_language = obj.property("damx_i18n_placeholder_language")
                if source is not None and current == rendered and rendered_language == language:
                    continue
                if source is None or current != rendered:
                    source = current
                    obj.setProperty("damx_i18n_placeholder_source", source)
                translated = translate(source, language)
                obj.setProperty("damx_i18n_placeholder_rendered", translated)
                obj.setProperty("damx_i18n_placeholder_language", language)
                if current != translated:
                    set_placeholder(translated)
            except (RuntimeError, TypeError):
                pass

        if isinstance(obj, QComboBox) and not obj.property("damx_i18n_skip_combo_items"):
            role = int(Qt.ItemDataRole.UserRole) + 42
            was_blocked = obj.blockSignals(True)
            for index in range(obj.count()):
                source = obj.itemData(index, role)
                if source is None:
                    source = obj.itemText(index)
                    obj.setItemData(index, source, role)
                translated = translate(source, language)
                if obj.itemText(index) != translated:
                    obj.setItemText(index, translated)
            obj.blockSignals(was_blocked)

        if isinstance(obj, QTableWidget):
            role = int(Qt.ItemDataRole.UserRole) + 43
            for column in range(obj.columnCount()):
                item = obj.horizontalHeaderItem(column)
                if item is None:
                    continue
                source = item.data(role)
                if source is None:
                    source = item.text()
                    item.setData(role, source)
                translated = translate(source, language)
                if item.text() != translated:
                    item.setText(translated)
