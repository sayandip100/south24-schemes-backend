// Human activity renews the server session; background data fetching does not.
export const DEFAULT_IDLE_TIMEOUT_MS = 30 * 60 * 1000;
export function startActivitySession({
  keepAlive,
  onIdle,
  timeoutMs = DEFAULT_IDLE_TIMEOUT_MS,
  heartbeatMs = 60_000,
  now = Date.now,
}: {
  keepAlive: () => Promise<unknown>;
  onIdle: () => void;
  timeoutMs?: number;
  heartbeatMs?: number;
  now?: () => number;
}) {
  let lastActivity = now();
  let lastSentActivity = lastActivity;
  let lastAttempt = lastActivity - heartbeatMs;
  let pending = false;
  let stopped = false;
  const timer = setInterval(check, Math.min(15_000, heartbeatMs, timeoutMs));
  function stop() {
    stopped = true;
    clearInterval(timer);
  }
  function expired() {
    if (stopped) return true;
    if (now() - lastActivity < timeoutMs) return false;
    stop();
    onIdle();
    return true;
  }
  function check() {
    if (
      expired() ||
      pending ||
      lastActivity <= lastSentActivity ||
      now() - lastAttempt < heartbeatMs
    )
      return;
    const activity = lastActivity;
    lastAttempt = now();
    pending = true;
    void keepAlive()
      .then(() => {
        lastSentActivity = activity;
      })
      .catch(() => {
        // Auth errors are handled by the API client; network failures retry only
        // while there is real activity and never advance the inactivity clock.
      })
      .finally(() => {
        pending = false;
      });
  }
  function activity(timestamp = now()) {
    // A delayed timer (sleep/background tab) must not revive an expired session.
    if (expired()) return false;
    if (Number.isFinite(timestamp) && timestamp <= now())
      lastActivity = Math.max(lastActivity, timestamp);
    check();
    return true;
  }
  return { activity, check, stop };
}
