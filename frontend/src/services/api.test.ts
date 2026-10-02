import { describe, expect, it } from "vitest";
import { mockFetch } from "@/test/utils";
import { api, ApiError, setAccessToken } from "./api";

describe("api client", () => {
  it("refreshes the session once on 401 and retries with the new token", async () => {
    setAccessToken("expired");
    let calls = 0;
    const fetchMock = mockFetch((url, init) => {
      if (url.endsWith("/auth/refresh")) return { status: 200, body: { access_token: "fresh", user: { id: 1 } } };
      calls += 1;
      const auth = (init?.headers as Record<string, string>)?.Authorization;
      return auth === "Bearer fresh" ? { status: 200, body: { ok: true } } : { status: 401, body: { error: { code: "not_authenticated", message: "expired" } } };
    });
    await expect(api<{ ok: boolean }>("/students/me/profile")).resolves.toEqual({ ok: true });
    expect(calls).toBe(2);
    expect(fetchMock.mock.calls.filter(([u]) => String(u).endsWith("/auth/refresh"))).toHaveLength(1);
  });

  it("maps error envelopes to ApiError with field errors", async () => {
    setAccessToken("token");
    mockFetch(() => ({
      status: 422,
      body: { error: { code: "validation_error", message: "Some fields are invalid.", details: [{ field: "roll_number", message: "Already registered" }] } },
    }));
    try {
      await api("/students/me/class", { method: "POST", body: {} });
      throw new Error("should have thrown");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.status).toBe(422);
      expect(apiError.fieldErrors).toEqual({ roll_number: "Already registered" });
    }
  });

  it("reports an unreachable server clearly", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }));
    await expect(api("/health")).rejects.toMatchObject({ code: "network_error" });
  });
});
