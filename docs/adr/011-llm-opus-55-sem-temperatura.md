# ADR-011 — Laudo com Claude Opus 5.5, sem parâmetros de amostragem

- **Status:** aceita
- **Data:** 2026-10-28
- **Tarefa:** T16

## Contexto

A arquitetura v0.1 previa `claude-sonnet-5-5` com `temperature=0` via
LangChain. A referência atual da API da Anthropic mostra que:

- desde a versão de API de 21/10/2026, enviar `temperature`, `top_p` ou `top_k`
  retorna HTTP 400 em todos os modelos;
- o modelo padrão recomendado é o Claude Opus 5.5 (`claude-opus-5-5`), em que
  o raciocínio interno não pode ser desligado e a profundidade é controlada pelo
  esforço (`output_config.effort`, padrão `medium`);
- modelos atuais podem encerrar com `stop_reason = "refusal"`; existe um
  fallback no servidor (`fallbacks: "default"`, beta
  `server-side-fallback-2026-07-01`) que redireciona a outro modelo.

## Decisão

- LangChain (`langchain-anthropic` 1.7) com `ChatAnthropic`, conforme o escopo.
- Modelo padrão `claude-opus-5-5`, configurável (`ELEICOES_LLM_MODEL`).
- Sem `temperature`. Esforço configurável (`ELEICOES_LLM_EFFORT`, padrão
  `medium`). `max_tokens` 16000 em chamada não-streaming.
- Fallback de recusa no servidor ativado para os modelos que o suportam.
  Recusa que ainda chegue ao cliente vira erro explícito (`LaudoRecusado`).
- A determinação que a temperatura 0 traria é substituída pelo **validador de
  grounding**: todo número do texto precisa existir no JSON, e afirmações
  conclusivas de fraude são reprovadas. Reprovação gera uma regeneração.

## Consequências

- O mesmo relatório pode gerar laudos com redação diferente; os números,
  porém, são sempre os do JSON.
- Custo do Opus 5.5: US$ 4 por milhão de tokens de entrada e US$ 20 de saída.
  Um laudo nacional (~15 mil tokens de entrada) fica na ordem de centavos de dólar.
- Um teste automatizado garante que o payload não contém `temperature`.
