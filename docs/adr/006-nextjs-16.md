# ADR-006 — Next.js 16 em vez de Next.js 15

- **Status:** aceita
- **Data:** 2026-10-28
- **Tarefa:** T01

## Contexto

A arquitetura aprovada previa Next.js 15. Ao gerar o projeto com
`create-next-app@15` (Next 15.5.28), o `npm audit` apontou duas
vulnerabilidades (1 moderada, 1 alta) no PostCSS embutido no Next 15
(GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q, GHSA-fxqj-rqcc-2cmp,
GHSA-r28c-9q8g-f849). A única correção disponível é o Next 16.

## Decisão

Usar Next.js 16 (16.4.3) com React 19.3, mantendo App Router, TypeScript,
Tailwind CSS 4 e Recharts como previsto. O ESLint foi migrado para o formato
flat nativo do `eslint-config-next@16`, removendo `@eslint/eslintrc`.

## Consequências

- `npm audit` sem vulnerabilidades no início do projeto.
- Nenhuma mudança de arquitetura: App Router e as rotas planejadas seguem iguais.
- `@types/node` alinhado ao Node 24 instalado na máquina, o que também
  resolveu o conflito de peer dependency do Vitest 5.
