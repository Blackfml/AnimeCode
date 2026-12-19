# Instruções do repositório

Para criar ou revisar notas de release, carregue a skill
[zencode-changelog](.agents/skills/zencode-changelog/SKILL.md). Ela verifica a branch e
pergunta quantos commits analisar ou se deve revisar a branch inteira antes de
escrever [scripts/release/CHANGELOGS.json](scripts/release/CHANGELOGS.json).

O GitHub Actions apenas consome a versão e o Markdown escritos pelo agente e
pelos mantenedores.
