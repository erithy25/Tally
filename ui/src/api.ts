import type { Antwort, SiteMap, Zustand } from "./types";

export class ApiError extends Error {}

async function request<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(
      path,
      body === undefined
        ? { cache: "no-store" }
        : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          },
    );
  } catch {
    throw new ApiError("Der Einsatzleiter ist nicht erreichbar.");
  }
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new ApiError(`Unerwartete Antwort des Einsatzleiters (${response.status}).`);
  }
  if (!response.ok) {
    const message =
      typeof data === "object" && data !== null && "fehler" in data && typeof data.fehler === "string"
        ? data.fehler
        : `Fehler ${response.status}`;
    throw new ApiError(message);
  }
  return data as T;
}

export const api = {
  karte: () => request<SiteMap>("api/karte"),
  zustand: () => request<Zustand>("api/zustand"),
  ziel: (text: string) => request<{ anfrage: number }>("api/ziel", { text }),
  erlaubnis: (id: string, erteilt: boolean, wer: string) =>
    request<{ ok: boolean }>("api/erlaubnis", { id, erteilt, wer }),
  ausfall: (robot: string, art: "silent" | "fatal") => request<{ ok: boolean }>("api/ausfall", { robot, art }),
  aufgabe: (task: string, mensch: string, antwort: Antwort) =>
    request<{ ok: boolean }>("api/aufgabe", { task, mensch, antwort }),
  tempo: (change: { faktor?: number; pausiert?: boolean }) =>
    request<{ tempo: number; pausiert: boolean }>("api/tempo", change),
};
