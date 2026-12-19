# ZenCode — NixOS/Linux flake (rootless)
#
# Uso:
#   nix run .#            -- instala/integra o ZenCode e abre o OpenCode Desktop
#   nix run .#zencode-setup -- --install
#   nix run .#zencode-daemon -- (geralmente desnecessário; o setup sobe o daemon)
#   nix run .#zencode-doctor --
#   nix run .#opencode-desktop-zencode --
#   nix develop           -- shell de desenvolvimento com python+deps+pytest
#
# O OpenCode Desktop vem de github:numtide/llm-agents.nix#opencode2-desktop
# (repack do .deb oficial, cache binário da Numtide). O sandbox de rede do
# killswitch usa bubblewrap (user namespaces), nunca sudo/iptables.
{
  description = "ZenCode — integração do OpenCode Desktop com proxy/rotação, temas e plugins";

  nixConfig = {
    extra-substituters = [ "https://cache.numtide.com" ];
    extra-trusted-public-keys = [
      "niks3.numtide.com-1:DTx8wZduET09hRmMtKdQDxNNthLQETkc/yaX7M4qK0g="
    ];
  };

  inputs = {
    # nixos-25.11 (canal estável): cache binário completo para Python/deps.
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-25.11";
    # Electron 44 (mesmo major embutido no app oficial) não existe no 25.11;
    # vem do unstable. Input separado, sem follows, para não trocar o pin.
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";
    # Input separado (sem follows do nixpkgs estável, como recomenda o projeto).
    llm-agents.url = "github:numtide/llm-agents.nix";
  };

  outputs =
    {
      self,
      nixpkgs,
      nixpkgs-unstable,
      llm-agents,
    }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = nixpkgs.lib.genAttrs systems;

      pythonPackages =
        ps: with ps; [
          psutil
          curl-cffi
          pillow
        ];
    in
    {
      packages = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          lib = pkgs.lib;
          opencodeDesktop = llm-agents.packages.${system}.opencode2-desktop;
          # Electron puro do nixpkgs (44.x = mesmo major do Electron embutido
          # no app oficial). O runtime ai.opencode ignora o app path passado
          # por argv; um Electron puro honra argv[1], que é como o shim entra.
          electron44 = nixpkgs-unstable.legacyPackages.${system}.electron_44;

          pythonEnv = pkgs.python312.withPackages pythonPackages;

          # Ferramentas procuradas no PATH em runtime. O Electron vem do
          # opencode2-desktop acima; o sandbox usa bubblewrap (rootless).
          runtimePaths = lib.makeBinPath [
            pkgs.opencode
            pkgs.tor
            pkgs.zenity
            pkgs.bubblewrap
          ];

          desktopEnv = {
            ZENCODE_ELECTRON = "${electron44}/bin/electron";
            ZENCODE_DESKTOP_ENTRY = "${zencodeDesktop}/bin/opencode-desktop-zencode";
            ZENCODE_DESKTOP_RUNTIME = "${zencodeDesktop}/libexec/zencode-desktop/ai.opencode";
            ZENCODE_REAL_APP = "${opencodeDesktop}/libexec/opencode2-desktop/resources/app.asar";
            ZENCODE_REAL_RESOURCES = "${opencodeDesktop}/libexec/opencode2-desktop/resources";
            ZENCODE_OPENCODE_CLI = "${opencodeDesktop}/libexec/opencode2-desktop/resources/opencode-cli";
            ZENCODE_BWRAP = "${pkgs.bubblewrap}/bin/bwrap";
          };

          # Runtime composto: Electron oficial do pacote + app do ZenCode (shim) em
          # <runtime>/resources/app, sem o app.asar real ao lado do binário.
          # O binário precisa ser cópia real (cp) — symlink/hardlink não resolvem
          # /proc/self/exe corretamente para o pacote original.
          zencodeDesktop = pkgs.stdenvNoCC.mkDerivation {
            pname = "zencode-desktop";
            version = opencodeDesktop.version;
            dontUnpack = true;

            nativeBuildInputs = [ pkgs.makeWrapper ];

            installPhase = ''
              runHook preInstall

              runtime="${opencodeDesktop}/libexec/opencode2-desktop"
              mkdir -p $out/libexec/zencode-desktop/resources/app $out/bin
              cp "$runtime/ai.opencode" "$out/libexec/zencode-desktop/ai.opencode"
              chmod u+w "$out/libexec/zencode-desktop/ai.opencode"

              for f in "$runtime"/*; do
                b="$(basename "$f")"
                if [ "$b" = "ai.opencode" ] || [ "$b" = "resources" ]; then continue; fi
                ln -sfn "$f" "$out/libexec/zencode-desktop/$b"
              done

              mkdir -p "$out/libexec/zencode-desktop/resources"
              for f in "$runtime"/resources/*; do
                b="$(basename "$f")"
                if [ "$b" = "app.asar" ]; then continue; fi
                ln -sfn "$f" "$out/libexec/zencode-desktop/resources/$b"
              done

              substitute ${./zencode_shim/package.json} \
                "$out/libexec/zencode-desktop/resources/app/package.json" \
                --subst-var-by version "${opencodeDesktop.version}"

              cp ${./zencode_shim/main.js} "$out/libexec/zencode-desktop/resources/app/main.js"
              cp ${./src/zencode_loader.js} "$out/libexec/zencode-desktop/resources/app/loader.js"
              chmod +x "$out/libexec/zencode-desktop/resources/app/main.js" \
                "$out/libexec/zencode-desktop/resources/app/loader.js"

              makeWrapper "$out/libexec/zencode-desktop/ai.opencode" \
                "$out/bin/opencode-desktop-zencode" \
                --add-flags "$out/libexec/zencode-desktop/resources/app" \
                --set ZENCODE_REAL_APP "${opencodeDesktop}/libexec/opencode2-desktop/resources/app.asar" \
                --set ZENCODE_REAL_RESOURCES "${opencodeDesktop}/libexec/opencode2-desktop/resources" \
                --set ZENCODE_OPENCODE_CLI "${opencodeDesktop}/libexec/opencode2-desktop/resources/opencode-cli" \
                --suffix PATH : ${lib.makeBinPath [ pkgs.xdg-utils ]} \
                --prefix XDG_DATA_DIRS : "$XDG_ICON_DIRS:$GSETTINGS_SCHEMAS_PATH"

              runHook postInstall
            '';

            meta = {
              description = "ZenCode OpenCode Desktop runtime composto (Electron oficial + shim ZenCode)";
              homepage = "https://github.com/RyanNXZ9/Kore";
              platforms = [
                "x86_64-linux"
                "aarch64-linux"
              ];
            };
          };

          # Apenas o diretório src/ (sem __pycache__) vai para o store.
          zencodeSrc = lib.cleanSourceWith {
            src = ./src;
            filter = path: type: type == "directory" || !(lib.hasInfix "__pycache__" path);
          };

          zencode = pkgs.stdenvNoCC.mkDerivation {
            pname = "zencode";
            version = "1.0.15";
            src = zencodeSrc;
            dontBuild = true;

            nativeBuildInputs = [ pkgs.makeWrapper ];

            installPhase = ''
              runHook preInstall

              mkdir -p $out/share/zencode $out/bin $out/lib/zencode-shim
              cp -r . $out/share/zencode/src
              # Backend WARP embutido: binário Linux e seu checksum, usados por
              # warp_embedded.locate_binary() a partir de share/zencode/assets.
              mkdir -p $out/share/zencode/assets
              cp ${./assets/usque} $out/share/zencode/assets/usque
              cp ${./assets/usque-linux.sha256} $out/share/zencode/assets/usque-linux.sha256
              chmod +x $out/share/zencode/assets/usque
              cp ${./zencode_shim/package.json} $out/lib/zencode-shim/package.json
              substitute ${./zencode_shim/package.json} $out/lib/zencode-shim/package.json \
                --subst-var-by version "1.0.15"
              cp ${./zencode_shim/main.js} $out/lib/zencode-shim/main.js
              cp ${./src/zencode_loader.js} $out/lib/zencode-shim/loader.js

              # Launcher do shim: no flake, COMPOSED=1 aponta para o wrapper do
              # runtime composto (Electron oficial + resources/app do ZenCode) e o
              # DESKTOP_ENTRY/REAL_APP definem o app real; fora dele, descobre em
              # runtime e usa o wrapper oficial com o shim no argv.
              substitute ${./zencode_shim/opencode-desktop-zencode.sh} $out/bin/opencode-desktop-zencode \
                --subst-var-by SHIM_DIR $out/lib/zencode-shim \
                --subst-var-by ELECTRON_BIN ${desktopEnv.ZENCODE_ELECTRON} \
                --subst-var-by DESKTOP_ENTRY ${desktopEnv.ZENCODE_DESKTOP_ENTRY} \
                --subst-var-by REAL_APP ${desktopEnv.ZENCODE_REAL_APP} \
                --subst-var-by COMPOSED 1
              chmod +x $out/bin/opencode-desktop-zencode

              makeWrapper ${pythonEnv}/bin/python $out/bin/zencode-setup \
                --suffix PATH : ${runtimePaths}:$out/bin \
                --set ZENCODE_DESKTOP_SHIM "$out/bin/opencode-desktop-zencode" \
                ${lib.concatStringsSep " " (lib.mapAttrsToList (k: v: "--set ${k} \"${v}\"") desktopEnv)} \
                --add-flags "$out/share/zencode/src/zencode_setup.py"

              makeWrapper ${pythonEnv}/bin/python $out/bin/zencode-daemon \
                --suffix PATH : ${runtimePaths}:$out/bin \
                ${lib.concatStringsSep " " (lib.mapAttrsToList (k: v: "--set ${k} \"${v}\"") desktopEnv)} \
                --add-flags "$out/share/zencode/src/zencode_setup.py" \
                --add-flags "--daemon"

              makeWrapper ${pythonEnv}/bin/python $out/bin/zencode-lane \
                --suffix PATH : ${runtimePaths}:$out/bin \
                ${lib.concatStringsSep " " (lib.mapAttrsToList (k: v: "--set ${k} \"${v}\"") desktopEnv)} \
                --add-flags "$out/share/zencode/src/zen_lane.py"

              makeWrapper ${pythonEnv}/bin/python $out/bin/zencode-doctor \
                --suffix PATH : ${runtimePaths}:$out/bin \
                ${lib.concatStringsSep " " (lib.mapAttrsToList (k: v: "--set ${k} \"${v}\"") desktopEnv)} \
                --add-flags "$out/share/zencode/src/doctor.py"

              runHook postInstall
            '';

            meta = {
              description = "Integração do OpenCode Desktop com o ZenCode (lane de proxy, temas, plugins)";
              homepage = "https://github.com/RyanNXZ9/Kore";
              mainProgram = "zencode-setup";
              platforms = [
                "x86_64-linux"
                "aarch64-linux"
              ];
            };
          };
        in
        {
          inherit zencode zencodeDesktop;
          default = zencode;
        }
      );

      apps = forAllSystems (
        system:
        let
          zencode = self.packages.${system}.zencode;
        in
        {
          default = {
            type = "app";
            program = "${zencode}/bin/zencode-setup";
            meta.description = "Instala/integra o ZenCode e abre o OpenCode Desktop";
          };
          zencode-setup = {
            type = "app";
            program = "${zencode}/bin/zencode-setup";
            meta.description = "Instala/integra o ZenCode e abre o OpenCode Desktop";
          };
          zencode-daemon = {
            type = "app";
            program = "${zencode}/bin/zencode-daemon";
            meta.description = "Sobe o daemon do ZenCode";
          };
          zencode-doctor = {
            type = "app";
            program = "${zencode}/bin/zencode-doctor";
            meta.description = "Diagnóstico do ZenCode";
          };
          zencode-lane = {
            type = "app";
            program = "${zencode}/bin/zencode-lane";
            meta.description = "Executa o OpenCode CLI pelo lane do ZenCode";
          };
          opencode-desktop-zencode = {
            type = "app";
            program = "${zencode}/bin/opencode-desktop-zencode";
            meta.description = "Abre o OpenCode Desktop com a UI do ZenCode (shim, sem patch no app.asar)";
          };
        }
      );

      checks = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          testPython = pkgs.python312.withPackages (ps: pythonPackages ps ++ [ ps.pytest ]);
        in
        {
          package = self.packages.${system}.zencode;
          tests =
            pkgs.runCommand "zencode-tests"
              {
                nativeBuildInputs = [
                  testPython
                  pkgs.git
                  pkgs.bubblewrap
                  pkgs.util-linux
                ];
              }
              ''
                cp -r ${./src} src
                cp -r ${./tests} tests
                cp -r ${./zencode_shim} zencode_shim
                cp -r ${./scripts} scripts
                cp -r ${./packaging} packaging
                cp -r ${./.agents} .agents
                chmod -R u+w src tests zencode_shim scripts packaging .agents
                chmod +x packaging/appimage/AppRun
                patchShebangs packaging/appimage/AppRun
                export PYTHONPATH="$PWD/src:$PWD/scripts"
                # HOME gravável: os testes e o ZenCode escrevem em ~/.local/share.
                export HOME="$TMPDIR"
                export XDG_CONFIG_HOME="$TMPDIR/.config"
                export XDG_DATA_HOME="$TMPDIR/.local/share"
                pytest -q tests/common tests/linux
                touch $out
              '';
        }
      );

      formatter = forAllSystems (system: nixpkgs.legacyPackages.${system}.nixfmt-rfc-style);

      devShells = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.mkShell {
            packages = [
              (pkgs.python312.withPackages (ps: pythonPackages ps ++ [ ps.pytest ]))
              pkgs.tor
              pkgs.bubblewrap
              pkgs.opencode
              pkgs.git
            ];
          };
        }
      );
    };
}
