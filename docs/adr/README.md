# Registro de Decisões de Arquitetura (ADRs)

Cada decisão relevante vira um arquivo `NNN-titulo.md` com contexto, decisão e
consequências. ADRs não são editadas depois de aceitas; uma nova ADR substitui
a anterior quando a decisão muda.

| ADR | Título | Status |
|---|---|---|
| 001 | DuckDB como banco analítico | Aceita (ver ARQUITETURA §11) |
| 002 | Toda estatística no back-end, LLM só redige, validador de grounding | Aceita (ver ARQUITETURA §11) |
| 003 | Benford apenas em agregados, MAD como métrica principal | Aceita (ver ARQUITETURA §11) |
| 004 | Z-scores relativos a grupo de referência local | Aceita (ver ARQUITETURA §11) |
| 005 | Seções agregadas como categoria própria | Aceita (ver ARQUITETURA §11) |
| [006](006-nextjs-16.md) | Next.js 16 em vez de 15 | Aceita |
| [007](007-uv-gerenciador-python.md) | uv como gerenciador do ambiente Python | Aceita |
| [008](008-modelo-local-repeticoes.md) | Expectativa local (beta-binomial) como modelo principal de repetições | Aceita |
| [009](009-digitos-benford-informativo.md) | Benford como informação; último dígito com expectativa suave gera anomalia | Aceita |
| [010](010-nulo-empirico-e-fdr-5.md) | Nulo empírico t nos deltas e taxa de falsas descobertas de 5% em todos os módulos | Aceita |
| [011](011-llm-opus-55-sem-temperatura.md) | Laudo com Claude Opus 5.5, sem parâmetros de amostragem | Aceita |
| [012](012-repeticoes-nacionais.md) | Repetições nacionais com expectativa local em escala logarítmica | Aceita |
| [013](013-origem-dos-votos-regressao-ecologica.md) | Origem dos votos do 2º turno: balanço exato e regressão ecológica | Aceita |
| [014](014-laudo-pdf-abnt.md) | Laudo em PDF no formato de relatório técnico-científico da ABNT | Aceita |
| [015](015-boletim-de-urna-horario-biometria.md) | Boletim de Urna: horário de encerramento e biometria com comparação local | Aceita |
| [016](016-verificacoes-automaticas.md) | Verificações automáticas dos alarmes | Aceita |
| [017](017-docker-swarm.md) | Publicação em Docker Swarm, com a base preparada fora do servidor | Aceita |
| [018](018-analise-por-zona.md) | Análise por zona: a zona como unidade antes da seção | Aceita |
| [019](019-seguranca-para-publicacao.md) | Segurança para a publicação | Aceita |
| [020](020-implantacao-na-vps.md) | Implantação na VPS compartilhada: stack isolada, túnel próprio e DuckDB 1.5 | Aceita |
| [021](021-eleitores-e-populacao.md) | Eleitores e votantes comparados à população do IBGE | Aceita |
