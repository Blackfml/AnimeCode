# Changelog

## 1.0.55 — Menos uso de CPU e bateria em segundo plano

- A verificação de integridade dos binários WARP/Aether que rodava a cada atualização de status agora fica em cache; os arquivos só são recalculados quando o binário ou checksum muda, eliminando a leitura repetida de ~33 MB a cada poucos segundos.
- O bundle de plugins agora é cacheado no daemon e o app envia a revisão conhecida; quando nada mudou, a resposta é mínima em vez de reenviar CSS/JS e reler arquivos do disco.
- A extração do runtime na atualização ficou mais leve: arquivos binários grandes são detectados sem carregar o conteúdo inteiro para memória.
- O observador de links externos do serviço Android passou a consultar o arquivo a cada 600 ms em vez de 200 ms.
- Versão atualizada para 1.0.55 (versionCode 56) e runtime interno para 50.

## 1.0.54 — Modelo ao trocar de agente e favoritos no celular

- Trocar de agente agora mantém o modelo selecionado no momento, em vez de voltar ao modelo anterior ou padrão daquele agente.
- O seletor de modelos no celular ganhou uma estrela em cada modelo e uma seção de Favoritos no topo da lista; toque na estrela para favoritar ou remover sem fechar o seletor.
- Versão atualizada para 1.0.54 (versionCode 55) e runtime interno para 49.

## 1.0.53 — Correção da tela de carregamento

- Corrigido o app ficar preso na tela de carregamento após a atualização: o runtime interno foi reconstruído a partir da base funcional da 1.0.51 e será extraído novamente ao abrir.
- Versão atualizada para 1.0.53 (versionCode 54) e runtime interno para 48.

## 1.0.52 — Removido o aviso fixo de controle total

- Removida a faixa de aviso **Controle total ativo** do topo do chat, incluindo os botões de minimizar e desligar.
- O interruptor **Modo controle total** continua normal nas Configurações, com confirmação ao ativar e aviso sobre riscos.
- Versão atualizada para 1.0.52 (versionCode 53) e runtime interno para 47.

## 1.0.51 — Avisos minimizáveis

- A faixa **Controle total ativo** agora pode ser minimizada no botão **−** e fica como uma pílula compacta “Controle total”; toque nela para expandir de novo. O estado é lembrado entre aberturas.
- O HUD de tokens do Prism ganhou o botão **−** ao lado da pílula; minimizado, vira um pequeno indicador circular e pode ser reaberto com um toque. Também continua disponível em Aparência → Mascotes &amp; HUD.
- Versão atualizada para 1.0.51 (versionCode 52) e runtime interno para 46.

## 1.0.50 — Servidor de plugins, backup e diagnóstico

- Loja de plugins ganhou o card **Servidor do plugin**: mostra se o servidor está online (com PID), permite iniciar, parar e atualizar o status e exibe as últimas linhas do log; ao desabilitar, remover ou reinstalar o plugin o servidor é encerrado.
- Backup em um clique nas Configurações: baixa um ZIP com configurações, agentes, skills, plugins instalados e plugins nativos, e restaura o arquivo com validação de tamanho e caminhos.
- Relatório de diagnóstico em JSON com versão, runtime, permissões, agentes, skills, plugins (incluindo status do servidor) e últimas linhas de log do daemon, sem senhas ou tokens.
- Faixa de aviso fixa no topo do chat quando o Modo controle total está ativo, com botão **Desligar** para voltar ao modo padrão na hora.
- Versão atualizada para 1.0.50 (versionCode 51) e runtime interno para 45.

## 1.0.49 — Modo controle total

- Nova opção **Modo controle total** nas Configurações do app: quando ativada, o agente pode executar comandos, instalar pacotes, baixar, extrair e alterar arquivos sem pedir autorização a cada ação.
- A política Android passa a usar regras `allow` para todas as ferramentas (incluindo publicação de artefatos) no controle total e volta à aprovação de shell no modo padrão.
- A opção é aplicada na hora ao alternar o interruptor, com confirmação antes de ativar e aviso sobre os riscos; instruções do Android atualizadas para refletir os dois modos.
- Versão atualizada para 1.0.49 (versionCode 50) e runtime interno para 44.

## 1.0.48 — Abertura animada e inicialização mais rápida

- Nova animação de abertura nativa: logo do ZenCode com entrada suave, brilho pulsante, anéis orbitando em ciano e roxo, texto da marca e barra de carregamento animada.
- Removidas as mensagens “Iniciando o OpenCode…” e “Conectando ao ZenCode…” durante a abertura; textos ficam só para primeira preparação, erros e aviso de demora.
- Transição suave do splash para a interface, com fade de saída e entrada do WebView.
- Splash do Android 12+ e tema inicial com o mesmo fundo escuro do app, evitando clarões na abertura.
- Inicialização adiantada: o serviço do ZenCode começa antes da montagem da interface e as verificações de token, proxy e carregamento ficaram mais rápidas, com intervalo menor após a página carregar.
- Status da tela e da notificação só são atualizados quando mudam, reduzindo redesenhos; textos da notificação ficaram mais claros (“Abrindo o ZenCode…”, “ZenCode pronto”).
- Animação pausa quando não está visível e reutiliza gradientes para consumir menos bateria e evitar alocações por quadro.
- Versão atualizada para 1.0.48 (versionCode 49); runtime interno permanece 43.

## 1.0.47 — Plugins nativos do OpenCode no Android

- A Loja do ZenCode agora instala plugins nativos do OpenCode no formato atual (`@opencode/plugin` / `Plugin.define`), como o Dark Moon, colocando-os na pasta de plugins do OpenCode em vez de recusar o repositório.
- Skills incluídas no repositório do plugin nativo são instaladas automaticamente na pasta de skills do OpenCode.
- Plugins nativos aceitam pausar, reativar e remover pela própria loja, e aparecem marcados como "nativo OpenCode".
- Permitido `'unsafe-eval'` no `script-src` da CSP do OpenCode no Android, corrigindo o erro que bloqueava `new Function` e impedia plugins como o AstralHub Bridge de carregar.
- Plugins que não sejam de interface nem usem a API nativa atual continuam sendo recusados com mensagem clara.
- Versão atualizada para 1.0.47 (versionCode 48) e runtime interno para 43.

## 1.0.46 — CSP libera plugins no Android

- Permitido `'unsafe-eval'` no `script-src` da CSP do OpenCode no Android, corrigindo o erro que bloqueava `new Function` e impedia os plugins (como o AstralHub Bridge) de carregar.
- Testes de CSP atualizados e novos casos para CSP sem `script-src` e sem duplicação de `'unsafe-eval'`.
- Versão atualizada para 1.0.46 (versionCode 47) e runtime interno para 42.

## 1.0.45 — Plugins funcionando no Android

- Adicionada a API completa de painéis (`registerPanel`, `unregisterPanel`, `openHub` e `reload`) ao SDK do ZenCode, com aba **Plugins instalados** para abrir os painéis diretamente no app.
- Compatibilidade com plugins antigos: aliases `kore`, `Kore` e `zencode`/`ZenCode` agora são injetados na execução, e manifestos `kore.json` voltam a ser lidos com todas as permissões (`ui.network`, `storage.read`).
- Instalações antigas recuperam automaticamente permissões e entradas a partir do `kore.json` no disco.
- Nova rota `/api/plugins/asset` para servir imagens, dados e estilos de plugins como o Kore ImGui Gallery.
- Plugins nativos do OpenCode (sem interface `index.js`/`kore.json`) agora são recusados com mensagem clara em vez de serem marcados como instalados sem funcionar.
- Downloads de plugins (Media Downloader, galerias de imagens etc.) agora salvam arquivos/blobs em Downloads pelo bridge nativo do Android, usando MediaStore.
- Versão atualizada para 1.0.45 (versionCode 46) e runtime interno para 41.

## 1.0.44 — ZenCode e painel de tokens no Android

- Nova aba **Uso & tokens** no painel do ZenCode, adaptada do painel desktop para telas de celular.
- Mostra total de tokens processados, uso de hoje e dos últimos 7 dias, entrada, saída, raciocínio, cache lido/escrito, percentual de cache hit, velocidade média (tok/s), TTFT, sessões, respostas e equivalência em livros.
- Inclui sequência de dias ativos, recorde, mapa de calor das últimas 12 semanas e detalhamento por modelo com participação percentual, tokens e cache.
- O histórico é lido diretamente do banco do OpenCode no aparelho, com descoberta automática do caminho Android/Termux e consulta otimizada para carregar rápido mesmo em bancos grandes.
- O HUD e o painel de atividade do Prism também passam a receber os dados reais de tokens no Android.
- Rebrand completo do aplicativo para **ZenCode** em títulos, notificações, mensagens, prompts, ícones e documentos gerados.
- O ID do pacote Android continua `com.kore.mobile` para permitir atualização por cima sem perder conversas e configurações.
- Dados antigos em `.local/share/Kore` são migrados automaticamente para `.local/share/ZenCode`; o runtime e plugins legados são removidos na atualização.
- Corrigido o carregamento de plugins que usam a API `zencode` e removidas referências incorretas de caminho nos testes de empacotamento.
- Versão atualizada para 1.0.44 (versionCode 45) e runtime interno para 40, garantindo a extração do novo código após a atualização.

## Não publicado — orçamentos de performance e medição

- **Observer de overlays deixou de consultar o DOM a cada mutação do chat**: só reage a mudanças que podem abrir/fechar `zencodeBackdrop` ou um dialog portalled. Verificado com DOM falso: 200 mutações de chat geram 0 consultas (antes: 2 por mutação).
- **Testes de orçamento** (`tests/test_performance_budget.py`), inspirados nos testes de bundle/compositing do terax-ai: tamanho do `/zencode.js`, uma cópia de cada runtime, ordem eager/deferrida, cadência mínima dos timers, ausência de `getBoundingClientRect` em callbacks periódicos e de layers compositing forçadas.
- **Analisador de trace** (`scripts/perf_trace_report.py`): converte traces do DevTools em JSON comparável e imprime deltas entre antes/depois (long tasks, `FunctionCall`, Layout/Style/Paint, self time). Fecha o ponto "ganhos não medidos" do guia de performance.
- Documentação atualizada em `docs/performance/electron.md`, incluindo o que foi deliberadamente não portado do terax (WebGPU/Worker/divisão do bundle).

## Não publicado — paridade visual de temas

### Corrigido

- **Mascotes, neon e estatísticas agora acompanham o tema**: a camada Prism deixou de usar azul/roxo e fundos escuros fixos; rim do composer, glow, pílula de tokens, drawer de uso, heatmap e barras por modelo passaram a derivar das variáveis semânticas do tema ativo.
- **Paleta dos mascotes**: as oito paletas seguem a identidade de cada personagem, mas passam a ser misturadas com o accent do tema; spark e glow também são temáticos.
- **Modal ZenCode em temas claros**: inputs, segmented controls, switches, cartões, logbox e toast passaram a usar superfícies derivadas do tema; texto sobre accent usa `on_accent`. Variáveis `--kr-warn`/`--kr-ok` definidas e cores de status semânticas adotadas.
- **Fontes**: famílias literais removidas do Prism e do modal; shorthands `font: ... inherit` (inválidos em CSS) substituídos, e código/monospace passaram a usar `--v2-font-family-code`.
- **Player de música**: paleta temática aplicada mesmo no tema `default` (sem `data-tc-theme`).
- **Mascotes de tema (Gengar/Mewtwo/Haunter)**: glow e névoa derivados do accent, sem seletores duplicados.
- **Transparência**: cenas ASCII e wallpapers passaram a usar superfícies com alpha ≥ 0,90 nos tokens `--v2-background-bg-layer-01/02`, `--background-strong` e afins. Menus e popups nativos deixaram de ficar transparentes sobre o canvas animado; o wallpaper continua visível nas áreas fora dos painéis.
- **Contraste sobre accent**: `on_accent` dos temas embutidos agora é escolhido por razão de contraste WCAG (corrigido `opennexus-light`); temas ASCII/customizados usam a mesma regra.
- **Erro "Failed to fetch" ao trocar tema/pets**: `zencode_daemon.py` chamava `opennexus_themes.set_prism()`, que não existe — o handler lançava `AttributeError` e fechava a conexão sem resposta. Agora chama `save_prism()`. `api()` também envia o token como `?t=` e inclui o status HTTP na mensagem de erro.
- **Mascotes mais responsivos ao tema**: a mistura com o accent foi elevada para 50–72%, mantendo a identidade de cada personagem mas tornando a mudança visível.

### UI do modal ZenCode

- **Menos travamento ao abrir**: renderizações assíncronas são agrupadas em um `requestAnimationFrame` (`scheduleRender`), em vez de recriar o corpo do modal até cinco vezes seguidas.
- **Scroll e foco preservados** a cada atualização (inclusive no polling de 5 s), com posição por aba.
- **Observers desacoplados do modal**: nem o ZenCode nem o Prism mais varrem/releem layout por causa das próprias re-renderizações do diálogo.
- **Canvas ASCII pausado** enquanto o modal está aberto; `backdrop-filter` em tela cheia removido (render software do Electron).
- **Acessibilidade**: `role=tablist/tab/tabpanel`, foco inicial e focus trap, navegação por setas, Escape, retorno de foco e toast `aria-live`.
- **Controles**: chevron temático no `<select>`, `:focus-visible`, color picker dimensionado e `content-visibility` nos cards de tema.
- **Sem animação duplicada**: ações de tema atualizam o controle clicado no lugar de recriar o DOM; polling de status só renderiza quando os campos usados pelo modal mudam.
- **Loop de lag eliminado**: `renderPill()` parou de reescrever o HUD a cada scan (o próprio `MutationObserver` do Prism realimentava o scan); observer agora só reage à entrada/saída de composer/wordmark; blur do HUD/drawer/home/fab removido; reposicionamento dos mascotes a cada 360 ms e canvas ASCII limitado a ~20 fps.
- **Popup de `@` removido**: a lista nativa de arquivos/skills/agents não aparece mais ao digitar `@` quando um tema ZenCode está ativo; sugestões de `/` continuam. Removido também o blur translúcido que os temas aplicavam a popups e menus nativos.

### Performance Electron (documentado em `docs/performance/electron.md`)

- Prism e player de música passam a inicializar em `requestIdleCallback`; UI, engine ASCII e temas permanecem imediatos.
- Polling de plugins e status do daemon roda em tempo ocioso com timeout de 1 s.
- Shim Electron: logging assíncrono no main process e cache do template/token do loader (sem `appendFileSync` repetido).
- Glow dos mascotes de tema deixou de animar `box-shadow` (paint caro) e virou brilho estático derivado do accent.
- **Zoom de imagem sem travamento**: temas ASCII/wallpaper não aplicam mais `backdrop-filter` a dialogs/menus nativos; máscara cosmética do lightbox desativada e canvas ASCII pausado enquanto o preview está aberto.
- **Reload no modo dev**: o shim volta a injetar o loader após F5/DevTools reload; o marcador de "já injetado" era reutilizado com o mesmo `WebContents` e impedia o ZenCode de carregar.

### Análise de trace (documentada em `docs/performance/trace-analysis.md`)

- `step()` do canvas ASCII deixou de agendar `requestAnimationFrame` em cada frame quando ainda não venceu o intervalo de 50 ms; agora usa um timer e cancela ambos os agendamentos. O trace mostrava 358 ms em 392 chamadas.
- `attach()` do player passou a ser agrupado em `requestAnimationFrame`, com observer sensível apenas a `.session-header-actions` e cache do host. O trace mostrava 172 ms em 393 chamadas.
- Metodologia de análise (incluindo as armadilhas de colisão de IDs entre `ProfileChunk`s e de `Profile.id` repetido em dois processos) documentada com fontes oficiais.
- **Forced reflow eliminado no runtime ZenCode**: observer global do botão substituído por checagem periódica com early exit; `scan()` limitado a 400 ms; accent dos mascotes cacheado via evento de tema; rect do composer medido só em scan/resize e reaproveitado pelo canvas ASCII; `getComputedStyle` removido do `mountComposer`. Trace anterior: 265 ms/429 chamadas no observer e 104 ms/429 no scan.
- **CLS dos elementos injetados**: rim do composer e dock dos mascotes passaram a usar `transform` em vez de `left`/`top`; botão do Spotify saiu do fluxo do cabeçalho (era inserido via `prepend` e mudava a largura do container). CLS nativo do chat permanece fora de escopo.
- **Painel `/model`**: Prism ignora mutações dentro de dialogs nativos e pausa mascotes/rim enquanto eles estão abertos; `will-change` do spot é ligado só durante o movimento. CLS das linhas de modelo é nativo do OpenCode.
- Diagnóstico completo e referências em `docs/troubleshooting/ui.md`.

### Testes

- Nove regressões cobrindo bundle Prism temático, tokens do modal, player, efeitos dos mascotes de tema, opacidade das superfícies, contraste de `on_accent`, envio do token e boas práticas de UI do modal.

## 1.1.1 — paridade visual Linux/NixOS

### Corrigido

- **Temas e cores do menu ZenCode**: o `THEME_JS` consultava rotas antigas
  (`/themes/state`, `/themes/wallpaper`, `/themes/ascii_scenes.js`) que o daemon
  não serve; agora usa `/appearance` e `/wallpaper/image`, com aliases no daemon
  para compatibilidade. O estado era salvo e o toast aparecia, mas nada mudava
  na tela.
- **Paletas / Personalizar / Wallpaper**: `set_custom`, `set_ascii_opts`,
  `set_wallpaper` e `save_wallpaper_data_url` implementados; uploads por data URL
  passam pela mesma validação de arquivo (MIME / 25 MB).
- **Modo de integração**: o shim do flake é detectado por `ZENCODE_DESKTOP_ENTRY` /
  `ZENCODE_DESKTOP_RUNTIME` e pelos perfis Nix, então a UI mostra “trocas ao vivo”
  em vez de “integre o ZenCode”.
- **Paridade nativa**: `data-color-scheme` acompanha o tema (como no app ZenCode
  Windows) e erros de API viram toast na aba de temas.
- **Testes**: 8 regressões cobrindo rotas, payload, upload, aliases e modo shim.

### Windows

- Nenhuma mudança; a implementação nativa permanece intacta.

## 1.1.0 — Linux/NixOS rootless

### Linux/NixOS

- **Sem `sudo` em nenhum passo**: instalação, daemon, autostart, lane e leak
  blocker rodam no usuário.
- **Leak blocker rootless**: o killswitch do Linux deixa de usar `iptables`,
  `xt_cgroup` e `systemd-run`. Com a flag ativa, o CLI roda em um network
  namespace de `bubblewrap` (`--unshare-net --unshare-pid`); o único caminho de
  saída é um relay UNIX → proxy local do ZenCode. Conexão direta falha com
  `ENETUNREACH` (fail-closed).
- **Fallback explícito**: `ZENCODE_SANDBOX_FALLBACK=1` permite o modo apenas-proxy
  quando o sandbox não está disponível; sem ele, o lane recusa executar.
- **DNS configurável**: `ZENCODE_SANDBOX_DNS=host|blocked`.
- **OpenCode Desktop via flake**: `github:numtide/llm-agents.nix#opencode2-desktop`
  com cache binário da Numtide. Python e dependências vêm do nixpkgs; nada de
  `pip` nem compilação.
- **Shim Electron simplificado**: um único template de loader
  (`src/zencode_loader.js`) é usado pelo patch de `app.asar` e pelo shim; o
  launcher passa o wrapper oficial como entrypoint, preservando `PATH` e
  `XDG_DATA_DIRS`, sem `grep` de store paths.
- **Autostart estável**: o daemon prefere o wrapper `zencode-daemon` do perfil
  (`~/.nix-profile/bin`, `/etc/profiles/per-user/...`,
  `/run/current-system/sw/bin`); o doctor avisa quando o `Exec=` aponta para um
  path transitório de `nix run`.
- **Correções de plataforma**: `creationflags` só no Windows (`tor_manager`,
  `account_pool`), `start_new_session` no Linux, mensagens do doctor sem
  comandos Windows, `ZENCODE_OPENCODE_CLI` para ignorar shims do ZenCode.
- **Novos comandos**: `zencode-lane` no flake e `ZENCODE_DESKTOP_*`/`ZENCODE_OPENCODE_CLI`
  exportados pelos wrappers.
- **Testes**: relay UNIX/TCP, bloqueio de egresso, killswitch rootless, lane,
  loader compartilhado, autostart XDG e preferência por wrapper estável.
- **Docs**: `docs/build/nixos.md` com arquitetura, DNS, variáveis e
  troubleshooting.

### Windows

- Caminhos inalterados: `netsh`, registro, autostart e PyInstaller continuam
  iguais. O killswitch do Windows segue exigindo Administrador, como antes.

### Créditos

- Projeto ZenCode original: RyanNXZ9.
- Port Linux/NixOS v1.1.0 (base deste trabalho): Miguel B. P.
- O commit original `07ee3d70` e sua autoria foram preservados.
