import { describe, expect, it } from "vitest";
import { buildUrl } from "./api";

describe("buildUrl", () => {
  it("junta base e caminho", () => {
    expect(buildUrl("meta", undefined, "http://api:8000")).toBe(
      "http://api:8000/meta",
    );
  });

  it("ignora parâmetros indefinidos e serializa os demais", () => {
    const url = buildUrl(
      "benford",
      { turno: 1, uf: "SP", municipio: undefined },
      "http://api:8000/",
    );
    expect(url).toBe("http://api:8000/benford?turno=1&uf=SP");
  });
});
