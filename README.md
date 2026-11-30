# Nitrosense Linux

**Languages / Idiomas:** [English](README.en.md) · Português (Brasil)

Gerenciador para notebooks Acer Nitro e Predator com Linux. Reúne controle de ventoinhas, curvas térmicas, perfis de energia por aplicativo e monitoramento de temperaturas em uma interface gráfica e em uma CLI.

O projeto foi inspirado no [DAMX — Div Acer Manager Max](https://github.com/PXDiv/Div-Acer-Manager-Max), de PXDiv. O Profile Manager é distribuído como projeto independente e inclui o driver Linuwu-Sense usado para acessar os controles de hardware compatíveis.

> **Compatibilidade:** o único equipamento e ambiente em que este projeto foi testado até agora está descrito em [Sistema testado](#sistema-testado). Outros modelos Acer, kernels e distribuições podem não expor as mesmas interfaces de hardware.

## Funcionalidades

### Curvas térmicas das ventoinhas

O controlador aplica uma curva de temperatura para velocidade, com interpolação entre os pontos, histerese e amortecimento das mudanças para evitar oscilações rápidas. É possível editar a curva **Personalizado**, definir um teto acústico e ativar ou pausar o controle dinâmico.

Os nomes abaixo são os nomes usados atualmente no aplicativo:

| Curva | Comportamento aproximado |
| --- | --- |
| **Eco** | Mantém velocidades baixas em temperaturas moderadas e aumenta a rotação progressivamente quando o notebook aquece. |
| **Silenciosa** | Prioriza ruído baixo em tarefas leves, com aumento gradual conforme a temperatura sobe. |
| **Normal** | Equilibra ruído e refrigeração para uso cotidiano. |
| **Desempenho** | Mantém uma rotação maior e acelera mais cedo sob carga. |
| **Turbo** | Prioriza refrigeração, com rotação alta desde temperaturas mais baixas. |
| **Personalizado** | Permite definir os próprios pontos de temperatura e velocidade. |

Os valores das curvas predefinidas podem mudar entre versões; as curvas personalizadas são editáveis pelo usuário. A porcentagem representa o comando enviado ao hardware; a velocidade real depende do notebook, do firmware e do controle embarcado (EC). As curvas não garantem um nível específico de ruído ou temperatura.

O menu de curvas permite criar, duplicar, renomear e excluir várias curvas personalizadas. No modal de edição, arraste os nós no gráfico para ajustar os pontos; dê duplo clique no gráfico para adicionar um nó e clique com o botão direito em um nó para removê-lo. Cada curva precisa manter pelo menos dois nós.

### Controle e monitoramento

- Ajuste manual da ventoinha da CPU e da GPU, separadamente ou em conjunto quando o hardware oferece os controles necessários.
- Exibição de temperatura e RPM quando os sensores correspondentes estão disponíveis no sistema.
- Seleção manual de perfis térmicos Acer, como Eco, Silencioso, Equilibrado, Desempenho e Turbo, conforme os modos expostos pelo kernel e pelo modelo.
- Integração opcional com o daemon DAMX. O aplicativo também pode usar diretamente as interfaces do driver, sem instalar o daemon.

### Perfis por aplicativo e energia

- Monitora processos configurados pelo usuário e pode associar a eles um perfil térmico, uma curva de ventoinha e um preset de áudio do EasyEffects.
- Na tela de perfis por aplicativo, lista jogos encontrados nos metadados locais da Steam, Heroic e Lutris. Ao criar uma regra, é possível selecionar um jogo da lista; o DAMX sugere um nome de processo que pode ser editado antes de salvar.
- Diagnostica regras habilitadas com padrões sobrepostos e ações diferentes. O relatório mostra qual regra vence: o padrão mais longo tem prioridade e empates seguem a ordem da tabela.
- Ao encerrar o aplicativo monitorado, restaura o perfil padrão definido nas regras.
- Opcionalmente, troca o perfil ao conectar à tomada, usar a bateria ou atingir o limite de bateria configurado.
- O gerenciamento de CPU é opcional e pode ajustar Turbo Boost, EPP e limite de desempenho. Ele vem desativado por padrão.

### Integração com EasyEffects

- A página **EasyEffects** aparece no menu dedicado. A integração é opcional e detecta instalações nativas e Flatpak.
- Escolha um preset de saída global para usar como padrão e aplique-o pelo DAMX. A lista pode ser atualizada após criar ou importar presets no EasyEffects.
- Associe um preset a cada dispositivo de saída. O DAMX acompanha a saída padrão de áudio e aplica o preset correspondente quando ela muda; a detecção usa `pactl` ou `wpctl`.
- Regras de aplicativos podem selecionar um preset de áudio diferente enquanto o aplicativo estiver ativo. A prioridade é: preset específico do aplicativo, preset associado à saída atual e preset global.
- Ao terminar uma regra de aplicativo, o DAMX restaura o preset definido para a saída ou o preset global. Se nenhum deles estiver definido, tenta restaurar o preset que estava ativo antes da troca automática.
- O DAMX lista presets de saída locais do EasyEffects. A integração não instala EasyEffects nem cria ou altera os arquivos de preset.

### Interface, CLI e KDE

- Aplicativo gráfico em PyQt6, bandeja do sistema e inicialização automática opcionais.
- CLI para consultar o estado, selecionar curvas, trocar perfil e cadastrar regras de aplicativos.
- Plasmoid opcional para o KDE Plasma.

## Requisitos

- Linux em notebook Acer com as interfaces de hardware compatíveis.
- Python 3.10 ou mais recente, PyQt6 com QtNetwork e `psutil` para o monitoramento de processos.
- Para os recursos de áudio: EasyEffects instalado e presets de saída disponíveis. A associação por dispositivo também requer `pactl` (PulseAudio/PipeWire-Pulse) ou `wpctl` (WirePlumber).
- Para compilar o driver incluído: `make`, compilador C e os headers correspondentes ao kernel em execução.
- Em kernels que exigem assinatura de módulos, o módulo externo pode não carregar sem assinatura apropriada. Consulte a configuração de Secure Boot e assinatura da sua distribuição.

O instalador configura os componentes do usuário e pede privilégios administrativos para regras de hardware e, se escolhido, para o driver. A instalação do driver é opcional se já houver um driver compatível.

## Instalação, remoção e reinstalação

Na pasta do projeto, execute:

```bash
./install.sh
```

O setup apresenta um menu para:

1. Instalar ou atualizar o aplicativo.
2. Desinstalar o aplicativo e o driver Linuwu-Sense.
3. Reinstalar, removendo a instalação atual antes de instalar novamente.
4. Sair.

Também é possível selecionar a ação pela linha de comando:

```bash
./install.sh --install
./install.sh --uninstall
./install.sh --reinstall
```

Use `--skip-driver` para não compilar o driver. `--no-autostart` e `--no-plasmoid` desativam essas opções durante a instalação. `--non-interactive` ou `-y` executa a instalação sem o menu e aceita as respostas padrão.

O instalador cria os comandos `damx-manager` e `damx-profile`. Se o usuário for adicionado ao grupo `linuwu_sense`, encerre a sessão e entre novamente para que as novas permissões sejam aplicadas.

Para instalar ou remover somente o driver:

```bash
sudo ./drivers/install-driver.sh
sudo ./drivers/install-driver.sh --uninstall
```

## Uso

Abra a interface gráfica pelo menu de aplicativos ou execute:

```bash
damx-manager
```

Para mudar o idioma da interface gráfica, da CLI e do widget KDE, abra **Sistema → Idioma da interface** e selecione **English** ou **Português (Brasil)**. A escolha é salva em `~/.config/damx/ui.json`; o widget atualiza o idioma ao buscar o status do aplicativo.

Exemplos da CLI:

```bash
damx-profile status
damx-profile curve status
damx-profile curve preset --name "Silenciosa"
damx-profile curve enable
damx-profile curve disable
damx-profile set-profile balanced-performance
damx-profile list-apps
damx-profile add-app "Cyberpunk" cyberpunk2077 balanced-performance --curve Turbo
```

Para executar o monitor de processos e curvas no terminal:

```bash
damx-profile daemon
```

As demais configurações do usuário ficam em `~/.config/damx/`.

## Sistema testado

Este é o único sistema em que o DAMX Profile Manager foi testado até o momento:

| Componente | Sistema de teste |
| --- | --- |
| Notebook | Acer Nitro ANV15-51, firmware V1.60 |
| Sistema operacional | CachyOS Linux (rolling) |
| Kernel | `7.3.6-3-cachyos` |
| Ambiente gráfico | KDE Plasma 6.8.3 em sessão Wayland |
| CPU | Intel Core i5-13420H, 13ª geração |
| Gráficos integrados | Intel UHD Graphics (Raptor Lake-P) |
| GPU dedicada | NVIDIA GeForce RTX 3050 Laptop GPU, 6 GB |
| Python / Qt | Python 3.14.10 / Qt 6.12.1 |

O dispositivo NVIDIA foi detectado no barramento PCI, mas o driver NVIDIA não estava ativo durante a identificação do sistema. Portanto, leitura de sensores e controle térmico da GPU dedicada não estão confirmados nesse ambiente.

## Aviso e isenção de responsabilidade

Este software e o driver incluído são fornecidos **“no estado em que se encontram”**, sem garantias de funcionamento, compatibilidade, segurança ou adequação a um uso específico. O controle de ventoinhas e perfis acessa interfaces de baixo nível do firmware e do kernel; resultados variam conforme modelo, BIOS/UEFI, kernel e configuração do sistema.

Alterar a velocidade das ventoinhas ou os limites de energia pode elevar temperaturas, causar instabilidade, reduzir o desempenho, provocar desligamentos térmicos ou, em condições inadequadas, contribuir para danos ao equipamento. Monitore as temperaturas, mantenha os mecanismos de proteção do sistema e interrompa o uso se notar comportamento anormal. O usuário é responsável por avaliar os riscos e por quaisquer alterações feitas no próprio equipamento. Os autores e contribuidores não se responsabilizam por danos, perda de dados ou outros prejuízos decorrentes do uso ou da impossibilidade de uso deste software.

O driver Linuwu-Sense mantém a licença e os avisos de autoria distribuídos em [`drivers/Linuwu-Sense/LICENSE`](drivers/Linuwu-Sense/LICENSE) e [`drivers/Linuwu-Sense/README.md`](drivers/Linuwu-Sense/README.md).
