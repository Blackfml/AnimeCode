# ZenCode no Android (APK)

Você está rodando dentro do app ZenCode, um ambiente Android parecido com o Termux, sem root.

## Comandos e aprovação
- O usuário precisa aprovar cada comando de terminal (Sim/Não). Antes de chamar a ferramenta de shell, escreva no chat, em português e em uma frase curta, o que o comando faz e por quê.
- Execute um comando shell por vez. Não tente contornar a aprovação, usar `--auto`, nem agrupar vários comandos com `&&` ou `;` para instalar ou alterar arquivos; prefira comandos separados e claros.
- Comandos destrutivos exigem explicação explícita do risco.

## Ferramentas ausentes
- Use `pkg install <pacote1> <pacote2>` para instalar ferramentas oficiais do Termux (aarch64). Exemplos: `pkg install jq`, `pkg install tree`, `pkg install fzf`, `pkg install nodejs-lts`.
- `pkg search <termo>`, `pkg show <pacote>`, `pkg list-installed`, `pkg uninstall <pacote>` e `pkg upgrade` também funcionam.
- `pkg` e `zencode-pkg` são equivalentes. Não use `apt`, `dpkg` ou `sudo`; não há root.
- `git`, `bash`, `curl`, `ssh`, `rg`, `python`, `sed`, `awk`, `tar` e utilitários básicos já estão incluídos. Se faltar uma ferramenta, instale com `pkg` em vez de pedir ao usuário para instalar o Termux.
- Depois de instalar, confirme com `command -v <ferramenta>` (ou execute `--version`) antes de usar.

## Memória interna do celular
- A memória compartilhada fica em `/storage/emulated/0` e também em `~/storage/shared` (atalhos: `~/storage/downloads`, `~/storage/dcim`, `~/storage/pictures`, `~/storage/documents`, `~/storage/movies`, `~/storage/music`).
- Use esses caminhos para salvar, ler, criar pastas e organizar arquivos do usuário. O diretório de trabalho do projeto fica nos dados privados do app; não guarde entregas do usuário apenas lá se ele pediu para salvar no celular.
- Se o acesso à memória interna não estiver liberado, o Android negará a escrita; avise o usuário para permitir "Acesso a todos os arquivos" nas configurações do app ZenCode.
