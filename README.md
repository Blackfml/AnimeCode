<div align="center">

<img src="assets/branding/zencode-logo.png" alt="ZenCode" width="128" />

# ZenCode

**Cliente desktop independente de programação com IA para Windows e Linux/NixOS — com troca automática de IP, temas ASCII animados, 415 skills offline, loja de plugins da comunidade e perfil integrado. Também inclui o ZenCode Mobile para Android/Termux.**

[![Download](https://img.shields.io/badge/Download-Android--APK-22c59e?style=for-the-badge&logo=android&logoColor=white)](https://github.com/Blackfml/AnimeCode/releases/latest)
[![Site de Plugins](https://img.shields.io/badge/Site-zencode--plugins.vercel.app-0f172a?style=for-the-badge&logo=vercel&logoColor=22c59e)](https://kore-plugins.vercel.app/)
[![Discord](https://img.shields.io/badge/Discord-CodeNexus-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/codenexus)
[![Apoiar](https://img.shields.io/badge/Apoiar-ZPay-10b981?style=for-the-badge)](https://zpaysolution.com/donate/ryanzaaada)

</div>

---

## Visão Geral

O **ZenCode** é um fork desktop completo e independente para Windows x64, pensado para quem programa todos os dias com modelos de IA e quer uma experiência fluida, personalizável e sem interrupções de limite.

Ele instala diretamente em `%LOCALAPPDATA%\Programs\ZenCode`, atualiza sozinho pelo GitHub e já vem pronto para uso logo na primeira abertura — com tutorial interativo guiado pela mascote do ZenCode.

---

## Capturas de Tela

<p align="center">
  <img src="assets/screenshots/zencode-home.jpg" alt="ZenCode — Tela Inicial com Cena ASCII e HUD de Tokens" width="100%" />
  <br />
  <em>Tela inicial com fundo ASCII animado, indicador de rede ZenCode e contador de tokens em tempo real.</em>
</p>

<p align="center">
  <img src="assets/screenshots/zencode-network.jpg" alt="ZenCode — Painel de Rede, WARP e Uso de Tokens" width="100%" />
  <br />
  <em>Painel ZenCode · Rede & Limite: métricas completas de tokens, heatmap de 12 semanas, WARP/Tor/Proxy e rotação automática de IP.</em>
</p>

<p align="center">
  <img src="assets/screenshots/zencode-chat.jpg" alt="ZenCode — Sessão de Chat" width="100%" />
  <br />
  <em>Sessão de chat limpa com Auto JB padrão ativo e mascotes empoleirados no composer.</em>
</p>

---

## Recursos Principais

- **Troca Automática de IP & Motor de Limite**
  - Daemon nativo com suporte a **Cloudflare WARP** (isolado ou sistema), **Tor**, **Proxy Custom**, **VPN** e **Clean**.
  - **Guard + Detector de UI** rodando continuamente em segundo plano (mesmo fora da aba de Configurações): detecta avisos de limite/429 e rotaciona o IP automaticamente.
  - **Gateway Local (`:4199`)** OpenAI-compatível com TLS impersonation (`curl_cffi`), sanitização de contexto e failover.
- **53 Cenas ASCII, Temas & Mascotes**
  - Motor de cenas ASCII animadas com controles de opacidade, intensidade, velocidade, glifos e modo reduzido (`prefers-reduced-motion`).
  - Vidro fosco com blur real nas Configurações, wallpapers personalizados e mascotes animados sobre o composer.
- **415 Skills Offline Prontas**
  - Aba **Skills** nas Configurações com 415 skills empacotadas offline para buscar, instalar e remover em 1 clique.
- **Auto JB Padrão no Chat**
  - Já vem ativado desde a primeira sessão, com toggle, editor de texto e botão de restauração em **Configurações → ZenCode**.
- **Loja de Plugins da Comunidade**
  - Integrada a [kore-plugins.vercel.app](https://kore-plugins.vercel.app/): instale extensões criadas pela comunidade direto dentro do app.
- **Perfil Integrado, Badges & Futuros Sorteios**
  - Entre com seu Discord do site ZenCode direto na aba **Perfil** para exibir banner e avatar animados, estatísticas, nível de tokens e badges.
  - Quanto maior o nível da sua badge no perfil ZenCode, **maiores as suas chances nos futuros sorteios da comunidade**.
  - Suporte também a **Discord Rich Presence** via IPC local.
- **Atualizações Automáticas**
  - O ZenCode verifica novas versões automaticamente pelo GitHub e exibe o botão **Atualizar ↓** na barra superior.

---

## ZenCode Desktop e rede de notas no Windows x64

Execute `ZenCodeSetup.exe` e conclua a instalação. Abra o atalho **ZenCode** da área de trabalho ou do menu Iniciar. Ele inicia o aplicativo gráfico em `%LOCALAPPDATA%\Programs\ZenCode\ZenCode.exe` na instalação padrão. O motor e a CLI ficam em `resources` e dispensam o OpenCode instalado.

Abra **Configurações → ZenCode** para acessar os ajustes. Use **Rede de notas** na barra do aplicativo para abrir o mapa.

Use **Nova nota** ou dê dois cliques no mapa. Selecione um nó para editar o título, o texto e a cor. **Nota ligada** cria uma nova conexão e **Conectar a outra nota** liga notas existentes. Arraste os nós para organizá-los e use a roda para ampliar. O ZenCode salva a rede em `%LOCALAPPDATA%\ZenCode\rede.json` no Windows e `$XDG_DATA_HOME/ZenCode/rede.json` no Linux (por padrão, `~/.local/share/ZenCode/rede.json`).

Para compilar no Windows, use Python 3.12, as dependências de `requirements.txt` e Bun 1.4.5. Rode `.\build_zencode.ps1` na raiz. O instalador gráfico fica em `dist\ZenCodeSetup.exe`. Para abrir o desktop sem instalar, mantenha a pasta `dist\Desktop\win-unpacked` inteira e execute o `ZenCode.exe` dela.

## ZenCode Mobile (Android/Termux)

O ZenCode também roda no Termux com uma PWA local autenticada: o daemon ZenCode, o gateway e o OpenCode v2 sobem no aparelho, e o proxy mobile em `127.0.0.1:41991` serve a interface, o manifest, o service worker e os ícones em `assets/mobile/`. O acesso é protegido por token/cookie e o OpenCode interno usa senha própria.

Requisitos principais: Termux (F-Droid/GitHub), Python 3, Bun, `opencode` v2, `curl_cffi` e, opcionalmente, `termux-api` para abrir o navegador e `Termux:Boot` para autostart. Os binários WARP arm64 ficam em `assets/` e têm checksums verificados pelo instalador.

```bash
cd ~/ZenCode
bash scripts/termux/install.sh     # valida assets arm64 e cria $PREFIX/bin/zencode-mobile
zencode-mobile start                  # proxy :41991, OpenCode :41989, daemon :41990
zencode-mobile open                   # autentica e abre a PWA no navegador
zencode-mobile status                 # diagnóstico dos três componentes
zencode-mobile stop
```

A primeira inicialização pode levar dezenas de segundos; use `zencode-mobile start --timeout 90` se necessário. Configuração de dados/OpenCode, portas, autostart, solução de problemas e limites: [ZenCode Mobile no Termux](docs/TERMUX.md). A suíte compartilhada cobre o proxy/PWA em `tests/common/test_zencode_mobile.py`.

## Instalação (Linux x86_64)

O Linux usa o desktop oficial com o shim e o backend ZenCode: daemon, gateway local com TLS impersonation, WARP/Tor/Proxy/VPN, guard, plugins, temas e mídia via MPRIS/PulseAudio. O autostart é XDG, o daemon roda no usuário e o leak blocker usa um sandbox de rede rootless com `bubblewrap`. Recursos exclusivos do app TypeScript vendorizado, como Auto JB, perfil/badges e Discord RPC, não entram nessa composição; a contagem de 415 skills não foi validada no desktop Linux.

### AppImage nativo

Gere o pacote em um host Linux x86_64 com as dependências de build disponíveis.
O manifesto Flox do projeto oferece um ambiente pronto, opcional:

```bash
bash build_zencode.sh
# Alternativa com as dependências declaradas no projeto:
# flox activate -- bash build_zencode.sh
chmod +x dist/ZenCode-1.0.15-x86_64.AppImage
./dist/ZenCode-1.0.15-x86_64.AppImage

# Diagnóstico offline, sem iniciar o daemon ou o desktop:
./dist/ZenCode-1.0.15-x86_64.AppImage --check-bundle
```

O pacote inclui desktop, Python e recursos do ZenCode; as ferramentas e bibliotecas nativas são resolvidas no ambiente de build. Os scripts usam o `PATH` e respeitam `PYTHON`, sem ativar Flox ou escolher uma `.venv` local. Na primeira execução, persiste o bundle em `$XDG_DATA_HOME/ZenCode/runtimes/` (padrão `~/.local/share/ZenCode/runtimes/`), permitindo que daemon e autostart continuem funcionando depois de mover o AppImage. O desktop precisa de uma sessão gráfica e de namespaces de usuário permitidos pelo host.

Sem FUSE, acrescente `--appimage-extract-and-run`. No NixOS, use `appimage-run` ou o flake abaixo. O artefato gerado com Flox/Nix conserva dependências do `/nix/store`; a compatibilidade fora do ambiente não foi validada. Instruções e limites: [build AppImage](docs/build/appimage.md). A revisão dos oito commits de Miguel está em [docs/reports/](docs/reports/auditoria-miguel-linux-appimage.md).

### NixOS / Nix (recomendado)

O flake fixa nixpkgs 25.11 e usa `github:numtide/llm-agents.nix#opencode2-desktop` como fonte do OpenCode Desktop (repack oficial, cache binário da Numtide). Python, `psutil`, `curl-cffi`, `Pillow`, Tor e `bubblewrap` vêm prontos do cache — nada compila e não há `pip`.

```bash
# Persistente: sobrevive ao garbage collector e ao reboot.
nix profile install .#

zencode-setup                        # integra, sobe o daemon e abre o OpenCode Desktop
zencode-doctor                       # diagnóstico (bwrap/userns, proxy, autostart)
zencode-lane --help                  # CLI opencode pelo lane (proxy/rotação de IP)

# Sem instalar (efêmero; o autostart não sobrevive ao GC).
nix run .#                        # integra/abre o desktop
nix run .#opencode-desktop-zencode   # abre o desktop com a UI do ZenCode (shim)
nix run .#zencode-doctor             # diagnóstico
nix run .#zencode-lane -- --help     # lane do CLI
nix develop                       # shell de dev (python + deps + pytest)
```

- O desktop **vem do flake** via `llm-agents#opencode2-desktop`; não é preciso instalar `.deb`/AppImage nem `opencode2-desktop` à mão.
- O launcher `opencode-desktop-zencode` usa o wrapper oficial do pacote + shim Electron, sem tocar no `app.asar` read-only do nix store.
- **Leak blocker rootless:** com o killswitch ativo, o CLI roda em `bwrap --unshare-net --unshare-pid`; só existe loopback, então ignorar o proxy falha fechado. O tráfego permitido passa por um relay UNIX → proxy local do ZenCode.
- `nix run` aponta para um path transitório do store. Para autostart estável, instale no perfil (`nix profile install .#`) e rode `zencode-setup` de novo — o doctor avisa quando o autostart aponta para um path de `nix run`.
- Detalhes de arquitetura, DNS e troubleshooting: [ZenCode no NixOS](docs/build/nixos.md).

### Outras distros (código-fonte)

Para compilar a CLI independente a partir da raiz do repositório em Linux x64, use Bun 1.4.5.

```bash
mkdir -p dist
cd Opencode/opencode-dev
bun install --frozen-lockfile
cd packages/cli
OPENCODE_CHANNEL=dev bun run script/build.ts --single --skip-install --outdir=dist-zencode
cp dist-zencode/cli-linux-x64/bin/zencode ../../../../dist/zencode
cd ../../../..
./dist/zencode rede
```

Requisitos opcionais por recurso: `bubblewrap` (leak blocker rootless), `warp-cli` (WARP), `xdotool` (auto-resume), `dbus-send` + `pactl` (controle de mídia).

---

## Como Publicar Seu Próprio Plugin

1. Acesse [kore-plugins.vercel.app](https://kore-plugins.vercel.app/?publish=1) e entre com sua conta do Discord.
2. Clique em **Publicar plugin** e informe o link do seu repositório GitHub com o manifesto `zencode.json`.
3. Seu plugin entra automaticamente na biblioteca da comunidade, aparece no seu perfil e pode ser instalado em 1 clique dentro do ZenCode.
4. Publicar plugins e receber curtidas desbloqueia **badges exclusivas** (nome colorido, banner animado, avatar animado) e conta para os futuros sorteios.

---

## Suporte, Bugs e Comunidade

| Canal | Link |
| --- | --- |
| **Site & Biblioteca de Plugins** | https://kore-plugins.vercel.app/ |
| **Relatar um Bug** | https://kore-plugins.vercel.app/#reportar-bug |
| **Servidor do Discord (CodeNexus)** | https://discord.gg/codenexus |
| **Apoiar o Projeto (ZPay)** | https://zpaysolution.com/donate/ryanzaaada |

---

## Apoie o Projeto

O ZenCode é mantido de forma gratuita para a comunidade. Se ele economiza seu tempo no dia a dia, você pode apoiar o desenvolvimento, a infraestrutura e os futuros sorteios via **ZPay**:

**[Fazer uma doação via ZPay →](https://zpaysolution.com/donate/ryanzaaada)**

---

## Estrutura do Repositório

```text
ZenCode/
├── .github/workflows/          # CI de build e publicação de releases
├── .agents/skills/zencode-changelog/ # Skill de revisão e redação das notas
├── AGENTS.md                  # Instruções e referência para a skill de changelog
├── src/                       # Código Python e recursos usados em execução
├── zencode_shim/                 # Integração Electron
├── Opencode/opencode-dev/      # Cliente Desktop (Electron + SolidJS + Bun)
├── tests/                     # Suítes common/, linux/ e windows/
├── scripts/
│   ├── build/                 # Build Linux, Windows e montagem AppImage
│   ├── release/               # CHANGELOGS.json e preparação de releases
│   ├── termux/                # Instalação e atalhos do ZenCode Mobile no Android
│   ├── verify/                # Verificação de artefatos
│   └── performance/           # Análise de traces
├── packaging/
│   ├── pyinstaller/           # Receita do backend
│   ├── windows/               # Metadados de versão Windows
│   └── appimage/              # Launcher, desktop entry e entradas verificadas
├── assets/
│   ├── branding/              # Ícone e logo
│   ├── mobile/                # Ícones PWA gerados por build_mobile_icons.py
│   ├── screenshots/           # Capturas do README
│   └── usque* / aether*       # Binários WARP (Windows/Linux/Android) e checksums
├── docs/                      # Build, performance, diagnóstico, relatórios e planos
├── .flox/env/                 # Manifesto e lockfile opcionais de desenvolvimento
├── build/                     # Intermediários e cache (ignorados)
├── dist/                      # Artefatos gerados (ignorados)
├── build_zencode.sh / .ps1        # Atalhos estáveis para os scripts de build
└── latest.json                # Manifesto lido pelo auto-updater
```

Consulte o [índice da documentação](docs/README.md) e o
[guia dos scripts](scripts/README.md). A [organização dos testes](tests/README.md)
define quais suítes executar em cada sistema. Os caminhos citados em relatórios históricos
descrevem a estrutura existente na data de cada relatório.

## Releases

O repositório oficial de distribuição é
[Blackfml/AnimeCode](https://github.com/Blackfml/AnimeCode). Cada APK novo é
publicado em **Releases** com as notas da versão, e o app consulta essas releases
pelo botão **Verificar atualização** em Configurações.

A versão e o texto vêm de [scripts/release/CHANGELOGS.json](scripts/release/CHANGELOGS.json),
escritos com a skill [zencode-changelog](.agents/skills/zencode-changelog/SKILL.md). O
workflow desktop do Actions roda apenas em PRs e acionamento manual; a publicação
Android usa `scripts/release/publish_android.py`. Consulte
[o guia de releases](docs/build/releases.md).
