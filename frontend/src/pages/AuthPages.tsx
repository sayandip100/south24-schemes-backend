import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Eye, EyeOff, LockKeyhole, ShieldCheck } from "lucide-react";
import { useAuth } from "../auth";
import { Brand } from "../components/Layout";
import {
  Button,
  ErrorNotice,
  FieldLabel,
  Notice,
  PageHeading,
  Panel,
} from "../components/ui";

export function LoginPage() {
  const { user, login, connectionError } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  if (user)
    return (
      <Navigate
        to={user.must_change_password ? "/change-password" : "/"}
        replace
      />
    );
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      await login(username, password);
      setPassword("");
    } catch (error) {
      setError(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-page">
      <section className="login-hero">
        <Brand />
        <div className="hero-content">
          <div className="hero-kicker">PUBLIC WORKS · SCHEME MONITORING<br />COMPILATION OF SCHEMATIC REPORTS</div>
          <h1>
            Every scheme.
            <br />
            Every milestone.
            <br />
            <em>Accountable.</em>
          </h1>
          <p>
            A unified workspace for department schemes progress report generation.
          </p>
          <div className="hero-features">
            <div>
              <strong>Department</strong>
              <span>Assigned scheme access</span>
            </div>
            <div>
              <strong>Major Works</strong>
              <span>Shared reporting forms</span>
            </div>
          </div>
        </div>
        <svg className="bridge-art" viewBox="0 0 660 270" aria-hidden="true">
          <g fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M-20 215H680M-20 230H680M180 215V25H195V215M435 215V25H450V215M187 40C240 205 393 205 442 40M187 40C127 155 60 186-20 195M442 40C505 150 582 184 680 195" />
            {[220, 250, 280, 310, 340, 370, 400].map((x, i) => (
              <path
                key={x}
                d={`M${x} ${[105, 145, 166, 176, 176, 162, 137][i]}V215`}
              />
            ))}
            <path d="M60 270C160 235 200 280 300 252S460 285 630 252" />
          </g>
        </svg>
        <div className="hero-footer">
          Government administration workspace · South 24 Parganas
        </div>
      </section>
      <section className="login-side">
        <div className="login-card">
          <div className="eyebrow">WELCOME BACK</div>
          <h2>Sign in to your workspace</h2>
          <p>Use the username and password issued by your administrator.</p>
          <form onSubmit={submit}>
            <FieldLabel label="Username / official ID" required>
              <input
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                autoFocus
                placeholder="Enter your username"
              />
            </FieldLabel>
            <FieldLabel label="Password" required>
              <div className="password-input">
                <input
                  type={show ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className="icon-button"
                  aria-label={show ? "Hide password" : "Show password"}
                  onClick={() => setShow(!show)}
                >
                  {show ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </FieldLabel>
            <ErrorNotice
              error={
                error ||
                (connectionError ? new Error(connectionError) : undefined)
              }
            />
            <Button type="submit" loading={busy} className="full-width">
              Sign in to workspace
            </Button>
          </form>
          <div className="login-security">
            <ShieldCheck size={20} />
            <span>
              First-time users must change their temporary password before
              accessing their workspace.
            </span>
          </div>
          <small className="login-help">
            For account assistance, contact your district administrator.
          </small>
        </div>
        <div className="login-bottom">
          Scheme Monitoring System · South 24 Parganas
        </div>
      </section>
    </div>
  );
}
export function PasswordPage() {
  const { user, changePassword, logout } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [success, setSuccess] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (next !== confirm) {
      setError(new Error("The new passwords do not match."));
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await changePassword(current, next, confirm);
      setCurrent("");
      setNext("");
      setConfirm("");
      setSuccess(true);
      navigate("/", { replace: true });
    } catch (error) {
      setError(error);
    } finally {
      setBusy(false);
    }
  }
  const content = (
    <>
      <PageHeading
        eyebrow="ACCOUNT SECURITY"
        title={
          user?.must_change_password
            ? "Set your personal password"
            : "Change password"
        }
        description="Choose a strong password that you do not use for other accounts."
      />
      <Panel>
        <div className="security-intro">
          <span>
            <LockKeyhole size={24} />
          </span>
          <div>
            <h2>
              {user?.must_change_password
                ? "A secure first step"
                : "Keep your account secure"}
            </h2>
            <p>
              {user?.must_change_password
                ? "Change the temporary password before continuing to your assigned workspace."
                : "Your current session stays signed in. Other sessions will need to sign in again."}
            </p>
          </div>
        </div>
        <form className="password-form" onSubmit={submit}>
          <FieldLabel label="Current password" required>
            <input
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              required
            />
          </FieldLabel>
          <FieldLabel
            label="New password"
            required
            hint="At least 8 characters. Avoid common passwords or a password similar to your username."
          >
            <input
              type="password"
              autoComplete="new-password"
              minLength={8}
              value={next}
              onChange={(e) => setNext(e.target.value)}
              required
            />
          </FieldLabel>
          <FieldLabel label="Confirm new password" required>
            <input
              type="password"
              autoComplete="new-password"
              minLength={8}
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              required
            />
          </FieldLabel>
          <ErrorNotice error={error} />
          {success && <Notice success>Password changed successfully.</Notice>}
          <div className="form-actions">
            <Button type="submit" loading={busy}>
              Change password
            </Button>
            {user?.must_change_password && (
              <Button
                variant="ghost"
                onClick={() => {
                  void logout().catch(setError);
                }}
              >
                Sign out
              </Button>
            )}
          </div>
        </form>
      </Panel>
    </>
  );
  return user?.must_change_password ? (
    <div className="password-gate">
      <Brand />
      <div>{content}</div>
    </div>
  ) : (
    <div className="narrow-content">{content}</div>
  );
}
