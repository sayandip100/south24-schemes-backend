import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { startActivitySession } from "./sessionActivity";

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(0);
});
afterEach(() => {
  vi.useRealTimers();
});
function setup(keepAlive = vi.fn().mockResolvedValue(undefined)) {
  const onIdle = vi.fn();
  return {
    keepAlive,
    onIdle,
    session: startActivitySession({
      keepAlive,
      onIdle,
      timeoutMs: 180_000,
      heartbeatMs: 30_000,
    }),
  };
}
describe("activity-based session lifetime", () => {
  it("never renews an untouched tab and logs out once at the idle deadline", async () => {
    const app = setup();
    await vi.advanceTimersByTimeAsync(180_000);
    expect(app.keepAlive).not.toHaveBeenCalled();
    expect(app.onIdle).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(180_000);
    expect(app.onIdle).toHaveBeenCalledTimes(1);
  });
  it("keeps a continuously working user logged in past the initial deadline", async () => {
    const app = setup();
    for (let i = 0; i < 20; i++) {
      await vi.advanceTimersByTimeAsync(20_000);
      app.session.activity();
    }
    expect(app.onIdle).not.toHaveBeenCalled();
    expect(app.keepAlive).toHaveBeenCalled();
    app.session.stop();
  });
  it("expires after the final interaction even when heartbeat requests succeeded", async () => {
    const app = setup();
    await vi.advanceTimersByTimeAsync(1000);
    app.session.activity();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(app.keepAlive).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(135_000);
    expect(app.onIdle).toHaveBeenCalledTimes(1);
  });
  it("does not revive an expired session when a suspended tab wakes up", () => {
    const app = setup();
    vi.setSystemTime(200_000);
    expect(app.session.activity()).toBe(false);
    expect(app.onIdle).toHaveBeenCalledTimes(1);
    expect(app.keepAlive).not.toHaveBeenCalled();
  });
  it("accepts activity from another tab without treating old timestamps as new work", async () => {
    const app = setup();
    await vi.advanceTimersByTimeAsync(120_000);
    app.session.activity(110_000);
    await vi.advanceTimersByTimeAsync(100_000);
    app.session.activity(10_000);
    expect(app.onIdle).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(80_000);
    expect(app.onIdle).toHaveBeenCalledTimes(1);
  });
  it("does not allow network failures to reset the idle timer", async () => {
    const app = setup(vi.fn().mockRejectedValue(new Error("offline")));
    await vi.advanceTimersByTimeAsync(1000);
    app.session.activity();
    await vi.advanceTimersByTimeAsync(195_000);
    expect(app.onIdle).toHaveBeenCalledTimes(1);
  });
  it("stops all scheduled renewals after cleanup", async () => {
    const app = setup();
    app.session.stop();
    await vi.advanceTimersByTimeAsync(360_000);
    expect(app.keepAlive).not.toHaveBeenCalled();
    expect(app.onIdle).not.toHaveBeenCalled();
  });
});
