# ADR-020 — Implantação na VPS compartilhada

- **Status:** aceita
- **Data:** 2026-10-30
- **Tarefa:** T39

## Contexto

O Escrutínio vai ao ar em escrutiniobrasil.com.br, numa VPS que já roda em
produção o CRM e outros serviços do responsável. Essa VPS tem:
- Docker Swarm de um nó;
- Traefik nas portas 80 e 443;
- um `cloudflared` instalado no sistema.

Requisito: não alterar nada do que já existe lá.

Na primeira subida, a API caiu com código 132 (SIGILL). A VPS é uma máquina
virtual QEMU com CPU genérica, sem AVX, AVX2 nem FMA. O DuckDB 2.0.0 exige
essas instruções; as versões 1.x até 1.5.6 rodam nela. O arquivo
`.duckdb` gravado pelo 2.0, porém, não abre nas versões 1.x.

Os laudos nacionais também saíam cortados no meio de uma frase. O limite de
saída era de 16 mil tokens, e o laudo do Brasil passa disso.

## Decisão

**Isolamento na VPS**
- **Stack:** `escrutinio`, própria, com rede overlay própria (`escrutinio_interna`).
- **Arquivos:** só em `/srv/escrutinio/` (`data/` e `app/`).
- **Segredos:** `escrutinio_anthropic_api_key` e `escrutinio_cloudflared_token`.
- **Portas:** nenhuma publicada.
- **Intocados:** o Traefik, o `cloudflared` do sistema e as demais stacks.

**Túnel**
- Túnel próprio `escrutinio`, criado pela linha de comando
  (`cloudflared tunnel create` e `route dns` para o domínio e o `www`).
- O contêiner `cloudflared` da stack usa `--url http://web:3000`: todo
  hostname roteado para o túnel vai para o site.
- O certificado da zona fica fora do servidor, em
  `~/.cloudflared/cert.escrutinio.pem` na máquina do responsável.

**Imagens**
- Geradas na máquina local e levadas por `docker save | ssh docker load`.
- Assim não há registro de imagens nem credencial do GitHub na VPS.
- O código fica no repositório privado `maurilio-vilela/escrutinio`.

**DuckDB**
- O projeto fixa `duckdb>=1.5,<2`, a última linha que roda em CPU sem AVX.
- A base 2.0 foi convertida com `COPY FROM DATABASE` para
  `STORAGE_VERSION 'v1.5.0'`. As 38 tabelas foram conferidas linha a linha
  (`EXCEPT ALL`), sem diferença.
- Alternativa descartada: pedir ao provedor CPU com AVX (*host passthrough*).
  Exigiria reiniciar a VM do CRM e não está sob controle do projeto.

**Laudo**
- Saída de até 32 mil tokens, com streaming (o SDK exige acima de cerca de 21 mil).
- Resposta com `stop_reason = max_tokens` vira erro (`LaudoTruncado`), nunca
  laudo publicado.
- Com streaming e raciocínio, o texto chega como string solta na lista de
  conteúdo. O extrator passou a aceitá-la; antes gravava laudo vazio.

**Laudos publicados**
- Os laudos antigos ficaram defasados e foram apagados. O backup local está
  em `~/Documentos/escrutinio-backup-laudos-2026-10-30`.
- Na publicação, já existem 28 laudos (Brasil e as 27 UFs), gerados
  localmente pelo administrador e copiados para a VPS.
- A geração pelo público continua desligada (`ELEICOES_LAUDO_PUBLICO` não
  definido).

## Consequências

- **Atualizar o DuckDB para 2.x** só será possível com outra VPS ou CPU com AVX2.
- **Mudar de servidor:** basta copiar `/srv/escrutinio/data`, as imagens e os
  dois segredos.
- **Domínio:** o túnel vive na conta Cloudflare do responsável. Um novo
  hostname exige só `cloudflared tunnel route dns escrutinio <host>`,
  rodado com o certificado da zona.
