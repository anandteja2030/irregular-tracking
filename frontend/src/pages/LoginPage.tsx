import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../app/AuthProvider";
import { describeError } from "../lib/api";
import { BrandMark } from "../components/BrandMark";
import { Field } from "../components/Field";
import { StatusPill } from "../components/StatusPill";

interface LocationState {
  from?: string;
}

export function LoginPage() {
  const { authEnabled, user, needsSetup, login, loading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const from = (location.state as LocationState | null)?.from ?? "/";
  if (loading) {
    return (
      <div className="login">
        <section className="login__card" aria-busy="true">
          <p className="hint">Checking the session…</p>
        </section>
      </div>
    );
  }
  if (!authEnabled) return <Navigate to={from} replace />;
  if (user) return <Navigate to={from} replace />;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate(from, { replace: true });
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <section className="login__card" aria-labelledby="login-title">
        <div className="login__brand">
          <BrandMark size={30} />
          <div>
            <span className="login__name">NEURAL COMMAND</span>
            <span className="login__tag">SURVEILLANCE INTELLIGENCE</span>
          </div>
        </div>

        <h1 id="login-title" className="login__title">
          Operator sign-in
        </h1>
        <p className="login__lead">
          Accounts are checked on the server. Your role decides which surfaces
          and actions are available.
        </p>

        {needsSetup ? (
          <div className="alert alert--warn" role="status">
            <div className="alert__body">
              <span className="alert__title">No account exists yet</span>
              <p className="alert__text">
                The first administrator is created at server start. Read the
                one-time password from the bootstrap file named in the server
                log, sign in, then change it and delete the file.
              </p>
            </div>
          </div>
        ) : null}

        <form className="login__form" onSubmit={submit}>
          <Field
            id="login-username"
            label="Username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            autoFocus
          />
          <Field
            id="login-password"
            label="Password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />

          {error ? (
            <div className="alert alert--bad" role="alert">
              <div className="alert__body">
                <span className="alert__title">Sign-in failed</span>
                <p className="alert__text">{error}</p>
              </div>
            </div>
          ) : null}

          <button className="btn btn--primary" type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <div className="login__foot">
          <StatusPill tone="muted" size="sm">
            Passwords are hashed with PBKDF2-SHA256
          </StatusPill>
          <StatusPill tone="muted" size="sm">
            Session cookie is HttpOnly
          </StatusPill>
        </div>
      </section>
    </div>
  );
}
