import { describe, expect, it } from "vitest";
import { buildUrl } from "./api";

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
