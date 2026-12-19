# Empacotamento

- `pyinstaller/ZenCode.spec`: receita compartilhada do backend Linux e Windows.
- `windows/version_info.txt`: metadados de versão do executável Windows.
- `appimage/`: AppRun, desktop entry e URLs/checksums dos artefatos upstream.

As receitas resolvem a raiz a partir do próprio caminho. O ícone original fica
em `assets/branding/app.ico` (gerado de `assets/branding/zencode-icon.jpg`); o PNG do AppImage é gerado durante o build.
Os recursos incluídos no bundle mantêm os caminhos esperados pela aplicação.

Os comandos ficam em `scripts/build/`; os pontos de entrada da raiz continuam
sendo `build_zencode.sh` e `build_zencode.ps1`.
