/**
 * Cliente tipado da API FastAPI.
 * Os tipos espelham os schemas Pydantic em backend/app/schemas.
 */

/**
 * URL da API. No servidor Next, `API_URL` é lida em tempo de execução
 * (útil no Docker). No navegador só existe `NEXT_PUBLIC_API_URL`,
 * que é fixada no momento do build.
 */
export const API_URL =
  process.env.API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";

export interface Health {
  status: string;
  versao: string;
}

export interface Meta {
  versao: string;
  ambiente: string;
  banco_disponivel: boolean;
  ressalva: string;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function buildUrl(
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
  base: string = API_URL,
): string {
  const url = new URL(path, base.endsWith("/") ? base : `${base}/`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }
  return url.toString();
}

export async function apiGet<T>(
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<T> {
  const resp = await fetch(buildUrl(path, params), { cache: "no-store" });
  if (!resp.ok) {
    throw new ApiError(resp.status, `GET ${path} falhou com ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export const getMeta = () => apiGet<Meta>("meta");
