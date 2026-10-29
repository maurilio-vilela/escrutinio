# ADR-014 — Laudo em PDF no formato de relatório técnico-científico da ABNT

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T32

## Contexto

O usuário pediu os laudos em PDF, como relatório padrão segundo as normas da
ABNT.

## Decisão

O PDF é gerado no back-end com WeasyPrint (HTML/CSS para PDF, com recursos de
mídia paginada), a partir do Markdown do laudo, já validado pelo verificador
de números. Nenhum número é calculado na diagramação.

| Norma | Aplicação |
|---|---|
| NBR 10719 | Capa, folha de rosto (com natureza do trabalho), resumo, sumário, parte textual e referências |
| NBR 14724 | A4; margens de 3 cm (superior e esquerda) e 2 cm (inferior e direita); Times New Roman 12; espaço 1,5; fonte 10 e espaço simples em tabelas e fontes; contagem desde a folha de rosto, número no canto superior direito a partir da introdução |
| NBR 6024 | Seções numeradas pela diagramação, não pelo texto: primária em negrito e caixa alta; secundária em caixa alta; terciária em negrito |
| NBR 6027 | Sumário com indicativo, título, pontilhado e página (`target-counter`) |
| NBR 6028 | Resumo em parágrafo único e palavras-chave |
| NBR 6023 e 10520 | Referências fixas em ordem alfabética, mantidas pelo sistema, com data de acesso; citações autor-data no texto |
| Normas tabulares do IBGE | "Tabela N – título" acima e "Fonte: …" abaixo |

- **Redação.** O prompt passou a pedir a estrutura de relatório técnico:
  Resumo, Introdução, Metodologia, Resultados, Explicações alternativas,
  Próximos passos e Considerações finais.
- **Citações.** A redação só pode usar as citações listadas em
  `metodologia.referencias`. Assim os anos citados existem no relatório, e o
  verificador de números continua valendo.
- **Laudos antigos.** Os gerados antes da mudança também são exportados, com a
  estrutura que tiverem.

## Consequências

- **Dependências:** Pango e as fontes entram no container da API.
- **Versões:** `markdown` e `types-markdown` foram fixados em versões
  publicadas há mais de duas semanas.
- **Configuração:** responsável e local da capa são configuráveis
  (`ELEICOES_RELATORIO_RESPONSAVEL` e `ELEICOES_RELATORIO_LOCAL`); o padrão do
  local é "Brasil".
