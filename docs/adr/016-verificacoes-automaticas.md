# ADR-016 — Verificações automáticas dos alarmes

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T34

## Contexto

O laudo do Brasil recomendava "próximos passos": comparar o boletim com os
valores publicados, ver o local das seções repetidas, apurar a abstenção de
uma seção, conferir os aptos de outra, confirmar se uma seção funcionou ou
foi agregada, revisar boletins nos alertas de dígito e conferir os hashes.
Com o Boletim de Urna carregado (ADR-015), a maior parte disso se responde
com os próprios dados. O usuário pediu para ajustar o sistema.

## Decisão

Cada alarme (variação, salto a partir de zero, biometria, repetição, dígito)
recebe uma lista de checagens calculadas no back-end, gravadas em
`res_verificacoes`. Os fatos de cada seção ficam em `mart_verif_secao`.

| Checagem | Fonte | Situação possível |
|---|---|---|
| Boletim × arquivo publicado, voto a voto por candidato | `raw_bu_votos` × `fact_votos` | confere / atenção |
| Boletim ausente | BU | explica (ninguém votou: o BU não lista linhas com zero) / atenção |
| Tipo de urna | BU | atenção se não for "Apurada" |
| Local de votação | arquivo de votação | confere / explica (mudou de local) |
| Local de perfil próprio | nome do local | explica (presídio, aldeia, quilombo, hospital, assentamento) |
| Aptos | detalhe | confere / explica (total do local igual: remanejamento) / atenção |
| Agregação | `DS_SECOES_AGREGADAS` | explica (agregada a outra urna, ou recebeu agregadas) |
| Horário | BU | atenção (antes das 16h30) / explica (fila, no 1º turno) / confere (prorrogação, no 2º) |
| Locais do agrupamento (repetição) | arquivo de votação | explica se 3 ou mais seções no mesmo local |
| Ata e contexto local | — | sempre manual |

Resumo do alarme:
- "atenção", se alguma checagem pede atenção;
- senão, "possível explicação nos dados", se alguma explica;
- senão, "sem explicação nos dados".

## Consequências

- **Telas:** a página "Verificações", o painel na ficha de qualquer seção e o
  painel no detalhe das repetições.
- **Laudo:** contrato 1.4 com `verificacoes` e `integridade`. A redação diz o
  que já foi conferido e, em "Próximos passos", lista só o que falta (manual
  e atenção).
- **Dados:** o Boletim de Urna passou a guardar os votos por candidato
  (`raw_bu_votos`), o que permite a comparação voto a voto.
