import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  allRows,
  api,
  apiPath,
  clearCSRF,
  errorText,
  queryString,
} from "./api";

const json = (data: unknown, status = 200, message = "OK") =>
  new Response(JSON.stringify({ status_code: status, message, data }), {
    status,
    headers: { "Content-Type": "application/json" },
  });
describe("session API client", () => {
  beforeEach(() => {
    clearCSRF();
    vi.restoreAllMocks();
    vi.stubGlobal("window", new EventTarget());
  });
  it("gets CSRF before a write, keeps cookies, and uses the rotated login token", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json({ csrfToken: "initial-token" }))
      .mockResolvedValueOnce(
        json({ csrfToken: "rotated-token", must_change_password: false }),
      )
      .mockResolvedValueOnce(json(null));
    vi.stubGlobal("fetch", fetch);
    await api("/api/auth/login/", {
      method: "POST",
      body: { username: "test", password: "fictional-password" },
    });
    await api("/api/auth/logout/", { method: "POST", body: {} });
    expect(fetch).toHaveBeenCalledTimes(3);
    expect(fetch.mock.calls[0][0]).toBe("/api/auth/csrf/");
    expect(fetch.mock.calls[1][1].headers["X-CSRFToken"]).toBe("initial-token");
    expect(fetch.mock.calls[2][1].headers["X-CSRFToken"]).toBe("rotated-token");
    expect(fetch.mock.calls[1][1].credentials).toBe("include");
    expect(fetch.mock.calls[1][1].body).toContain("fictional-password");
  });
  it("does not request CSRF for a read", async () => {
    const fetch = vi.fn().mockResolvedValue(json({ id: "eid_test" }));
    vi.stubGlobal("fetch", fetch);
    await api("/api/auth/about/");
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0][1].headers["X-CSRFToken"]).toBeUndefined();
  });
  it("surfaces field errors without retrying or disguising them as network failures", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          json({ errors: { name: ["Required."] } }, 400, "Validation failed"),
        ),
    );
    try {
      await api("/api/admin/departments/");
      throw new Error("Expected API error");
    } catch (error) {
      expect(errorText(error)).toContain("name: Required.");
    }
  });
  it("emits password gate and session expiry signals", async () => {
    const required = vi.fn(),
      expired = vi.fn();
    window.addEventListener("auth:password-required", required);
    window.addEventListener("auth:expired", expired);
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          json(
            { code: "password_change_required" },
            403,
            "Change your temporary password before continuing.",
          ),
        )
        .mockResolvedValueOnce(
          json(null, 403, "Authentication credentials were not provided."),
        ),
    );
    await expect(api("/api/admin/accounts/")).rejects.toThrow();
    await expect(api("/api/auth/about/")).rejects.toThrow();
    expect(required).toHaveBeenCalledOnce();
    expect(expired).toHaveBeenCalledOnce();
  });
  it("clears a rejected CSRF token and refreshes it before the next deliberate write", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json({ csrfToken: "old" }))
      .mockResolvedValueOnce(json(null, 403, "CSRF verification failed"))
      .mockResolvedValueOnce(json({ csrfToken: "new" }))
      .mockResolvedValueOnce(json(null));
    vi.stubGlobal("fetch", fetch);
    await expect(
      api("/api/auth/logout/", { method: "POST", body: {} }),
    ).rejects.toThrow("CSRF");
    await api("/api/auth/logout/", { method: "POST", body: {} });
    expect(fetch).toHaveBeenCalledTimes(4);
    expect(fetch.mock.calls[3][1].headers["X-CSRFToken"]).toBe("new");
  });
  it("keeps pagination requests same-origin and fetches every options page", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        json({
          count: 2,
          next: "http://192.168.0.165:9000/api/admin/units/?page=2",
          previous: null,
          results: [{ id: "one" }],
        }),
      )
      .mockResolvedValueOnce(
        json({ count: 2, next: null, previous: "x", results: [{ id: "two" }] }),
      );
    vi.stubGlobal("fetch", fetch);
    expect(await allRows("/api/admin/units/")).toEqual([
      { id: "one" },
      { id: "two" },
    ]);
    expect(fetch.mock.calls[1][0]).toBe("/api/admin/units/?page=2");
  });
  it("rejects pagination loops", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          json({
            count: 1,
            next: "/api/admin/units/",
            previous: null,
            results: [],
          }),
        ),
    );
    await expect(allRows("/api/admin/units/")).rejects.toThrow(
      "finish loading",
    );
  });
  it("explains non-JSON proxy responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("proxy failed", { status: 502 })),
    );
    await expect(api("/api/auth/about/")).rejects.toThrow(
      "did not return JSON",
    );
  });
  it("does not turn aborts into generic connection errors", async () => {
    const error = new DOMException("Aborted", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(error));
    await expect(api("/api/auth/about/")).rejects.toMatchObject({
      name: "AbortError",
    });
  });
  it("encodes filter values while preserving zero and false", () => {
    expect(
      queryString({
        q: "A & B",
        page: 0,
        is_active: false,
        empty: "",
        none: null,
      }),
    ).toBe("?q=A+%26+B&page=0&is_active=false");
    expect(apiPath("https://backend.invalid/api/admin/units/?page=2")).toBe(
      "/api/admin/units/?page=2",
    );
    expect(() => apiPath("https://untrusted.invalid/not-api/")).toThrow();
  });
});
