import { describe, expect, it } from "vitest";
import { MSG_INDISPONIVEL, buildUrl, mensagemUsuario } from "./api";

describe("buildUrl", () => {
  it("junta base e caminho", () => {
    expect(buildUrl("meta", undefined, "http://api:8000")).toBe(
      "http://api:8000/meta",
    );
  });

  it("ignora parâmetros vazios e serializa os demais", () => {
    const url = buildUrl(
      "/benford",
      {
        turno: 1,
        uf: "SP",
        municipio: undefined,
        x: "",
        y: null,
        anomalias: true,
      },
      "http://api:8000/",
    );
    expect(url).toBe("http://api:8000/benford?turno=1&uf=SP&anomalias=true");
  });

  it("respeita base com caminho (proxy)", () => {
    expect(
      buildUrl("laudos/abc", undefined, "http://localhost:3000/api/"),
    ).toBe("http://localhost:3000/api/laudos/abc");
  });
});

describe("mensagemUsuario", () => {
  it("esconde detalhes de operação e mantém validações úteis", () => {
    const tecnico = "ANTHROPIC_API_KEY não configurada. Defina-a no .env";
    expect(mensagemUsuario(503, tecnico)).toBe(MSG_INDISPONIVEL);
    expect(mensagemUsuario(409, "Rode make stats")).toBe(MSG_INDISPONIVEL);
    expect(mensagemUsuario(0, "")).toBe(MSG_INDISPONIVEL);
    expect(mensagemUsuario(422, "Informe a UF.")).toBe("Informe a UF.");
  });
});
