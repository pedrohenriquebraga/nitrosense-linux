# DAMX - Gerenciador de Perfis, Fans e Curvas Térmicas

Gerenciador independente de perfis de energia, ventoinhas e curvas térmicas para notebooks **Acer Nitro e Predator** no Linux. Pode usar o driver Linuwu-Sense incluído ou interoperar com o daemon DAMX quando ele estiver instalado.

---

## 🚀 Funcionalidades

### 1. Curva de Fan Personalizável (Custom Fan Curves) & Conforto Acústico
- **Editor Visual Interativo:** Gráfico com visual escuro Acer Predator/Nitro mostrando Temperatura (°C) vs Velocidade da Fan (%).
- **Marcador em Tempo Real:** Mostra ao vivo no gráfico a temperatura exata da CPU e da GPU.
- **Presets de Conforto Audível (Velocidade Constante / Anti-Oscilação):**
  - `Acústica Constante (Platô)`: Mantém patamares fixos amplos (ex: ~25-28% de 40°C até 65°C, e ~45-48% até 80°C). Elimina o ruído oscilante/pulsante (efeito "montanha-russa") que mais incomoda o ouvido humano.
  - `Escritório Contínuo (Steady Silent)`: Rotação ultrassilenciosa uniforme (20-22%) sem disparos repentinos, ideal para biblioteca, reuniões e uso noturno.
  - `Gaming Estável (Sem Pulsos)`: Mantém fluxo de ar firme (~55-58%) durante as partidas, evitando acelerações e desacelerações entre telas de carregamento e cenas de ação.
  - `Personalizado`: Permite adicionar, remover e editar pontos de temperatura e velocidade livremente.
- **Amortecimento Acústico (Slew-Rate Damping & Decay Delay):** Suaviza as transições de aceleração e sustenta a velocidade por alguns segundos antes de desacelerar, impedindo que a fan fique subindo e descendo em picos curtos de CPU.

### 2. Perfis de Desempenho Automáticos por Aplicativo (Auto App Profiles)
- Monitora os processos do sistema em tempo real com baixo uso de CPU.
- Ao abrir jogos ou apps cadastrados (**Steam**, jogos específicos, **Blender**, **OBS**, **VS Code**), aplica automaticamente o perfil de desempenho associado (ex: `balanced-performance` ou `turbo`).
- Possibilidade de definir também velocidades customizadas de ventoinha para o app.
- Ao fechar o aplicativo, o perfil anterior é restaurado automaticamente.

### 3. Controle Individual de Velocidade das Fans (CPU e GPU Independentes)
- Permite ajustar a ventoinha da **CPU (0-100%)** e da **GPU (0-100%)** de forma independente.
- Modo de sincronização opcional (para mover ambos os sliders juntos).
- Modos rápidos: **Automático (Auto)**, **Máximo (100% Turbo)** e **Personalizado**.
- Medição em tempo real de **RPM** e **temperaturas** de CPU e GPU.

---

## Instalação independente

Este repositório inclui os módulos Python, os recursos gráficos e o código-fonte do driver Linuwu-Sense. Execute o setup na raiz deste diretório para abrir o menu de instalação, desinstalação e reinstalação:

```bash
./install.sh
```

O instalador copia os módulos Python, o driver e recursos deste projeto para `~/.local/share/damx-profile-manager`, cria os comandos `damx-manager` e `damx-profile` e configura o acesso ao hardware Acer. A instalação do driver é opcional; use `--skip-driver` para ignorá-la. A compilação exige `make`, compilador C e os headers correspondentes ao kernel em execução. Em kernels que exigem assinatura de módulos, inicialize um kernel que aceite módulos externos antes de instalar. PyQt6 é uma dependência do sistema (`python3-pyqt6`).

Também é possível escolher a ação diretamente: `./install.sh --install`, `./install.sh --uninstall` ou `./install.sh --reinstall`. `--non-interactive` instala sem abrir o menu e aceita os padrões do setup.

O driver também pode ser instalado ou removido separadamente:

```bash
sudo bash drivers/install-driver.sh
sudo bash drivers/install-driver.sh --uninstall
```

O DAMX-Daemon é opcional. Sem ele, o Profile Manager controla diretamente as interfaces de hardware expostas pelo kernel e continua funcionando sem a instalação da suíte DAMX original.

## 🖥️ Como Abrir a Interface Gráfica (GUI)

Execute no terminal:
```bash
python3 damx_gui.py
```
Ou após rodar o `setup_extension.sh`:
```bash
damx-manager
```
(Ou localize **"DAMX Profile & Fans"** no menu de aplicativos do seu sistema).

---

## ⚡ Linha de Comando (CLI)

Você também pode gerenciar tudo via terminal através de `damx_cli.py`:

```bash
# Ver status atual (perfis, fans, temps e curvas)
python3 damx_cli.py status

# Ver status da curva de fans
python3 damx_cli.py curve status

# Mudar preset da curva de fans (Acústica Constante (Platô), Escritório Contínuo (Steady Silent), Gaming Estável (Sem Pulsos), Personalizado)
python3 damx_cli.py curve preset --name "Acústica Constante (Platô)"

# Ativar / Desativar curva de fans dinâmica
python3 damx_cli.py curve enable
python3 damx_cli.py curve disable

# Ajustar velocidades individuais das fans (ex: CPU 50%, GPU 80%)
python3 damx_cli.py set-fan --cpu 50 --gpu 80

# Voltar fans para modo automático
python3 damx_cli.py set-fan --auto

# Ativar modo máximo (100% nas duas ventoinhas)
python3 damx_cli.py set-fan --max

# Mudar modo de performance global
python3 damx_cli.py set-profile balanced-performance

# Listar aplicativos cadastrados no monitor
python3 damx_cli.py list-apps

# Adicionar uma nova regra para jogo/aplicativo
python3 damx_cli.py add-app "Cyberpunk" "cyberpunk2077" "balanced-performance" --fan-control --cpu 80 --gpu 90

# Executar monitor de processos em segundo plano (modo daemon)
python3 damx_cli.py daemon
```

---

## 📁 Arquivos da Solução

- `damx_gui.py`: interface gráfica PyQt6 com editor de curvas, controles de ventoinha e regras de aplicativos.
- `damx_core.py`: controlador de hardware; acessa interfaces sysfs e o socket DAMX quando disponível.
- `damx_cli.py`: utilitário de linha de comando.
- `drivers/Linuwu-Sense/`: código-fonte, licença e Makefile do driver incluído.
- `drivers/install-driver.sh`: instalação e remoção independente do módulo de kernel.
- `install.sh`: instalação standalone da aplicação, permissões de hardware e driver opcional.
