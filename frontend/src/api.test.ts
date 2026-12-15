import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, errorMessage } from "./api";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("parses JSON responses and sends JSON bodies with the right headers", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    const result = await api.post("/jobs", { title: "Nurse" });

    expect(result).toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/jobs");
    expect(init.method).toBe("POST");
    expect(init.headers["Content-Type"]).toBe("application/json");
    expect(init.body).toBe(JSON.stringify({ title: "Nurse" }));
  });

  it("returns undefined for empty responses", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(api.del("/jobs/1")).resolves.toBeUndefined();
  });

  it("turns HTTP error payloads into ApiError with detail and code", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail: "Job not found", code: "not_found" }, 404)));

    const err = await api.get("/jobs/missing").catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err.message).toBe("Job not found");
    expect(err.status).toBe(404);
    expect(err.code).toBe("not_found");
    expect(errorMessage(err)).toBe("Job not found");
  });

  it("falls back to a generic message when an error payload is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("boom", { status: 500 })));

    const err = await api.get("/dashboard").catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err.message).toBe("Request failed (HTTP 500)");
    expect(err.code).toBe("http_error");
  });

  it("reports a helpful network error when the backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const err = await api.get("/dashboard").catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.code).toBe("network_error");
    expect(err.message).toMatch(/backend running/i);
  });

  it("normalises unknown errors for display", () => {
    expect(errorMessage(new Error("Something specific"))).toBe("Something specific");
    expect(errorMessage("nope")).toBe("Something went wrong. Please try again.");
    expect(errorMessage(null)).toBe("Something went wrong. Please try again.");
  });
});
