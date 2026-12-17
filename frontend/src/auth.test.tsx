import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Provider } from "react-redux";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useAuth } from "./auth";
import { clearCSRF } from "./api";
import { createAppStore } from "./store";
import {
  passwordChangeRequired,
  sessionChecked,
  sessionCleared,
  sessionReceived,
} from "./store/authSlice";
import type { User } from "./types";

const user: User = {
  id: "eid_test",
  username: "fixture_user",
  role: "USER",
  must_change_password: false,
  assignments: [
    {
      unit_id: "eid_unit",
      unit_name: "Fixture unit",
      department_id: "eid_department",
      department_name: "Fixture department",
      module: "SCHEMES",
    },
  ],
};
function setup() {
  const store = createAppStore();
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  let auth!: ReturnType<typeof useAuth>;
  function Probe() {
    auth = useAuth();
    return <span>{auth.user?.username || "Guest"}</span>;
  }
  function render() {
    return renderToStaticMarkup(
      <Provider store={store}>
        <QueryClientProvider client={cache}>
          <Probe />
        </QueryClientProvider>
      </Provider>,
    );
  }
  render();
  return {
    store,
    cache,
    render,
    get auth() {
      return auth;
    },
  };
}
const response = (data: unknown, status = 200) =>
  new Response(
    JSON.stringify({ status_code: status, message: "Test response", data }),
    { status, headers: { "Content-Type": "application/json" } },
  );
beforeEach(() => {
  clearCSRF();
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Redux authentication integration", () => {
  it("subscribes the existing auth hook to Redux and clears assignments on expiry", () => {
    const app = setup();
    app.store.dispatch(sessionReceived(user));
    app.store.dispatch(sessionChecked());
    expect(app.render()).toContain(user.username);
    app.store.dispatch(passwordChangeRequired());
    app.render();
    expect(app.auth.user?.must_change_password).toBe(true);
    app.store.dispatch(sessionCleared());
    expect(app.render()).toContain("Guest");
    expect(app.auth).toMatchObject({
      user: null,
      loading: false,
      connectionError: "",
    });
  });
  it("logs in through CSRF/session APIs and puts only the profile in Redux", async () => {
    const app = setup();
    app.cache.setQueryData(["previous-user-data"], { private: true });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response({ csrfToken: "fixture-csrf" }))
      .mockResolvedValueOnce(response({ csrfToken: "rotated-csrf" }))
      .mockResolvedValueOnce(response(user));
    vi.stubGlobal("fetch", fetchMock);
    await app.auth.login(user.username, "fixture-password");
    expect(app.store.getState().auth.user).toEqual(user);
    expect(app.cache.getQueryData(["previous-user-data"])).toBeUndefined();
    expect(JSON.stringify(app.store.getState())).not.toContain(
      "fixture-password",
    );
    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      "/api/auth/csrf/",
      "/api/auth/login/",
      "/api/auth/about/",
    ]);
    expect(fetchMock.mock.calls[1][1].credentials).toBe("include");
  });
  it("clears Redux and API query data after a successful logout", async () => {
    const app = setup();
    app.store.dispatch(sessionReceived(user));
    app.cache.setQueryData(["private-report"], { value: 42 });
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(response({ csrfToken: "fixture-csrf" }))
        .mockResolvedValueOnce(response(null)),
    );
    await app.auth.logout();
    expect(app.store.getState().auth.user).toBeNull();
    expect(app.cache.getQueryData(["private-report"])).toBeUndefined();
  });
  it("retains the session if the server rejects logout", async () => {
    const app = setup();
    app.store.dispatch(sessionReceived(user));
    app.cache.setQueryData(["private-report"], 42);
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(response({ csrfToken: "fixture-csrf" }))
        .mockResolvedValueOnce(response(null, 500)),
    );
    await expect(app.auth.logout()).rejects.toThrow();
    expect(app.store.getState().auth.user).toEqual(user);
    expect(app.cache.getQueryData(["private-report"])).toBe(42);
  });
  it("starts a new store without restoring another session from persistence", () => {
    const first = createAppStore();
    first.dispatch(sessionReceived(user));
    expect(createAppStore().getState().auth.user).toBeNull();
  });
});
