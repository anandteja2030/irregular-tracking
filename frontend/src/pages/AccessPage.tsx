import { useMemo, useState } from "react";
import { useAuth } from "../app/AuthProvider";
import { api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import type { AuthUser, Role } from "../lib/types";
import { PageHeader } from "../components/PageHeader";
import { Panel } from "../components/Panel";
import { MetricCard, MetricGrid } from "../components/MetricCard";
import { StatusPill } from "../components/StatusPill";
import { EmptyState, ErrorState, LoadingRows } from "../components/StateViews";
import { Field, FieldGroup, SelectField } from "../components/Field";

type Tab = "users" | "audit" | "password";

function when(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

const ROLE_HELP: Record<Role, string> = {
  administrator: "Full control, including accounts, cameras and system settings.",
  security_operator:
    "Runs analysis, reviews alerts, configures zones and labels ground truth.",
  viewer: "Read-only access to footage, cameras, alerts and reports.",
  auditor: "Read-only access plus the operator audit log.",
};

export function AccessPage() {
  const { user, can, authEnabled, refresh } = useAuth();
  const [tab, setTab] = useState<Tab>("users");
  const users = useResource(api.users);
  const audit = useResource((signal) => api.audit({ limit: 100 }, signal));
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const [newUser, setNewUser] = useState({
    username: "",
    password: "",
    role: "viewer" as Role,
    display_name: "",
  });
  const [resetFor, setResetFor] = useState<string | null>(null);
  const [resetPassword, setResetPassword] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [nextPassword, setNextPassword] = useState("");

  const roles = users.data?.roles ?? [];
  const permissionCatalog = users.data?.permissions ?? [];
  const counts = useMemo(() => {
    const list = users.data?.users ?? [];
    return {
      total: list.length,
      active: list.filter((item) => item.active).length,
      admins: list.filter((item) => item.role === "administrator").length,
      auditors: list.filter((item) => item.role === "auditor").length,
    };
  }, [users.data]);

  async function run(action: () => Promise<unknown>, message: string) {
    setBusy(true);
    setFailure(null);
    setNotice(null);
    try {
      await action();
      setNotice(message);
      users.reload();
      audit.reload();
      await refresh();
    } catch (cause) {
      setFailure(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  if (!authEnabled) {
    return (
      <section className="page">
        <PageHeader
          eyebrow="Access"
          title="Access & Audit"
          lede="Authentication is disabled by explicit deployment configuration."
        />
        <Panel title="Open deployment" sub="NEURAL_AUTH_MODE=off">
          <p className="hint">
            This deployment runs without accounts. Set{" "}
            <code>NEURAL_AUTH_MODE=on</code> and restart the API to require
            sign-in. The backend still refuses every action that needs a
            permission the open mode does not grant.
          </p>
        </Panel>
      </section>
    );
  }

  if (!can("users:manage") && !can("audit:read")) {
    return (
      <EmptyState
        title="Access denied"
        body="This surface needs the users:manage or audit:read permission."
      />
    );
  }

  const tabs: { id: Tab; label: string; count?: number | null }[] = [
    { id: "users", label: "Users", count: users.data ? counts.total : null },
    { id: "audit", label: "Audit log", count: audit.data ? audit.data.entries.length : null },
    { id: "password", label: "Your password" },
  ];

  return (
    <section className="page">
      <PageHeader
        eyebrow="Access"
        title="Access & Audit"
        lede="Accounts, roles and the operator audit trail. Permissions are checked by the API on every request."
        aside={
          <StatusPill tone="accent" size="sm">
            {user ? `${user.username} · ${user.role_label}` : "signed in"}
          </StatusPill>
        }
      />

      <MetricGrid columns={4} label="Account totals">
        <MetricCard label="Accounts" value={String(counts.total)} tone="accent" />
        <MetricCard label="Active" value={String(counts.active)} />
        <MetricCard label="Administrators" value={String(counts.admins)} />
        <MetricCard label="Auditors" value={String(counts.auditors)} />
      </MetricGrid>

      <div className="tab-bar" role="tablist" aria-label="Access sections">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={`btn btn--sm ${tab === item.id ? "btn--primary" : ""}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
            {typeof item.count === "number" ? (
              <span className="tab-bar__count">{item.count}</span>
            ) : null}
          </button>
        ))}
      </div>

      {notice ? (
        <div className="alert" role="status">
          <div className="alert__body">
            <span className="alert__title">Saved</span>
            <p className="alert__text">{notice}</p>
          </div>
        </div>
      ) : null}
      {failure ? (
        <div className="alert alert--bad" role="alert">
          <div className="alert__body">
            <span className="alert__title">Action refused</span>
            <p className="alert__text">{failure}</p>
          </div>
        </div>
      ) : null}

      {tab === "users" ? (
        <div className="grid grid--split">
          <Panel
            title="Create account"
            sub="The password is hashed before storage."
          >
            {can("users:manage") ? (
              <form
                className="form-stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  void run(
                    () =>
                      api.createUser({
                        username: newUser.username.trim(),
                        password: newUser.password,
                        role: newUser.role,
                        display_name: newUser.display_name.trim() || null,
                      }),
                    `Account ${newUser.username.trim()} created.`,
                  ).then(() => {
                    setNewUser({
                      username: "",
                      password: "",
                      role: "viewer",
                      display_name: "",
                    });
                  });
                }}
              >
                <FieldGroup
                  legend="Account details"
                  description="Name the person and pick the role they need."
                  columns={2}
                >
                  <Field
                    id="new-username"
                    label="Username"
                    value={newUser.username}
                    onChange={(event) =>
                      setNewUser({ ...newUser, username: event.target.value })
                    }
                    required
                    minLength={2}
                    maxLength={64}
                    autoComplete="off"
                    placeholder="operator_01"
                    hint="Used to sign in. 2 to 64 characters."
                    mono
                  />
                  <Field
                    id="new-display-name"
                    label="Display name (optional)"
                    value={newUser.display_name}
                    onChange={(event) =>
                      setNewUser({ ...newUser, display_name: event.target.value })
                    }
                    maxLength={120}
                    placeholder="Asha Khan"
                    hint="Shown in reviews and audit rows."
                  />
                  <SelectField
                    id="new-role"
                    label="Role"
                    value={newUser.role}
                    onChange={(event) =>
                      setNewUser({ ...newUser, role: event.target.value as Role })
                    }
                    hint={ROLE_HELP[newUser.role]}
                    className="field--span"
                  >
                    {roles.map((role) => (
                      <option key={role.id} value={role.id}>
                        {role.label}
                      </option>
                    ))}
                  </SelectField>
                </FieldGroup>

                <FieldGroup legend="First password" columns={1}>
                  <Field
                    id="new-password"
                    label="Password (at least 10 characters)"
                    type="password"
                    autoComplete="new-password"
                    value={newUser.password}
                    onChange={(event) =>
                      setNewUser({ ...newUser, password: event.target.value })
                    }
                    required
                    minLength={10}
                    maxLength={256}
                    hint="Give this password to the person. They can change it after sign-in."
                  />
                </FieldGroup>

                <div className="form-actions">
                  <button
                    className="btn btn--primary"
                    type="submit"
                    disabled={busy}
                  >
                    Create account
                  </button>
                </div>
              </form>
            ) : (
              <p className="hint">Your role cannot create accounts.</p>
            )}

            <div className="disclosure">
              <details>
                <summary>Permission matrix</summary>
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Permission</th>
                        <th>Meaning</th>
                      </tr>
                    </thead>
                    <tbody>
                      {permissionCatalog.map((permission) => (
                        <tr key={permission.id}>
                          <td className="mono">{permission.id}</td>
                          <td>{permission.description}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </div>
          </Panel>

          <div className="stack">
            {resetFor ? (
              <Panel
                title={`Reset password for ${resetFor}`}
                sub="Their other sessions are signed out after the change."
              >
                <form
                  className="form-stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void run(
                      () =>
                        api.updateUser(resetFor, { password: resetPassword }),
                      `Password for ${resetFor} replaced; their sessions were revoked.`,
                    ).then(() => {
                      setResetFor(null);
                      setResetPassword("");
                    });
                  }}
                >
                  <FieldGroup legend="New password" columns={1}>
                    <Field
                      id="reset-password"
                      label="New password (at least 10 characters)"
                      type="password"
                      autoComplete="new-password"
                      minLength={10}
                      maxLength={256}
                      value={resetPassword}
                      onChange={(event) => setResetPassword(event.target.value)}
                      required
                    />
                  </FieldGroup>
                  <div className="form-actions">
                    <button
                      className="btn btn--primary"
                      type="submit"
                      disabled={busy}
                    >
                      Set password
                    </button>
                    <button
                      className="btn"
                      type="button"
                      onClick={() => setResetFor(null)}
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              </Panel>
            ) : null}

            <Panel
              title="Accounts"
              sub="Passwords and hashes are never returned by the API."
              actions={
                <button className="btn btn--quiet btn--sm" type="button" onClick={users.reload}>
                  Refresh
                </button>
              }
            >
              {users.status === "loading" && !users.data ? (
                <LoadingRows rows={4} label="Loading accounts" />
              ) : users.status === "error" && !users.data ? (
                <ErrorState
                  compact
                  error={users.error}
                  onRetry={users.reload}
                  title="Accounts unavailable"
                />
              ) : (users.data?.users.length ?? 0) === 0 ? (
                <EmptyState title="No accounts" body="Create the first account." />
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>User</th>
                        <th>Role</th>
                        <th>State</th>
                        <th>Last sign-in</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(users.data?.users ?? []).map((item: AuthUser) => (
                        <tr key={item.username}>
                          <td>
                            <span className="mono">{item.username}</span>
                            {item.display_name ? (
                              <span className="table__sub">{item.display_name}</span>
                            ) : null}
                          </td>
                          <td>
                            <select
                              className="select-inline"
                              aria-label={`Role for ${item.username}`}
                              value={item.role}
                              disabled={!can("users:manage") || busy}
                              onChange={(event) =>
                                void run(
                                  () =>
                                    api.updateUser(item.username, {
                                      role: event.target.value as Role,
                                    }),
                                  `Role for ${item.username} updated.`,
                                )
                              }
                            >
                              {roles.map((role) => (
                                <option key={role.id} value={role.id}>
                                  {role.label}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td>
                            <StatusPill tone={item.active ? "ok" : "muted"} size="sm">
                              {item.active ? "active" : "disabled"}
                            </StatusPill>
                          </td>
                          <td className="mono dim">
                            {item.last_login_ts ? when(item.last_login_ts) : "never"}
                          </td>
                          <td>
                            <div className="row row--actions">
                              {can("users:manage") ? (
                                <>
                                  <button
                                    className="btn btn--sm"
                                    type="button"
                                    disabled={busy}
                                    onClick={() =>
                                      void run(
                                        () =>
                                          api.updateUser(item.username, {
                                            active: !item.active,
                                          }),
                                        `${item.username} ${
                                          item.active ? "disabled" : "enabled"
                                        }.`,
                                      )
                                    }
                                  >
                                    {item.active ? "Disable" : "Enable"}
                                  </button>
                                  <button
                                    className="btn btn--sm"
                                    type="button"
                                    disabled={busy}
                                    onClick={() => {
                                      setResetFor(item.username);
                                      setResetPassword("");
                                    }}
                                  >
                                    Reset password
                                  </button>
                                  <button
                                    className="btn btn--sm"
                                    type="button"
                                    disabled={busy}
                                    onClick={() =>
                                      void run(
                                        () => api.revokeUserSessions(item.username),
                                        `Sessions for ${item.username} revoked.`,
                                      )
                                    }
                                  >
                                    Sign out
                                  </button>
                                  <button
                                    className="btn btn--danger btn--sm"
                                    type="button"
                                    disabled={busy || item.username === user?.username}
                                    onClick={() =>
                                      void run(
                                        () => api.deleteUser(item.username),
                                        `Account ${item.username} deleted.`,
                                      )
                                    }
                                  >
                                    Delete
                                  </button>
                                </>
                              ) : (
                                <span className="hint">read-only</span>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </div>
        </div>
      ) : null}

      {tab === "audit" ? (
        <Panel
          title="Operator audit log"
          sub="Mutations and sign-in events; request bodies are never stored."
          actions={
            <button className="btn btn--quiet btn--sm" type="button" onClick={audit.reload}>
              Refresh
            </button>
          }
        >
          {audit.status === "loading" && !audit.data ? (
            <LoadingRows rows={5} label="Loading audit log" />
          ) : audit.status === "error" && !audit.data ? (
            <ErrorState
              compact
              error={audit.error}
              onRetry={audit.reload}
              title="Audit log unavailable"
            />
          ) : (audit.data?.entries.length ?? 0) === 0 ? (
            <EmptyState
              title="No audit rows yet"
              body="Sign-ins and changes appear here as operators use the console."
            />
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Actor</th>
                    <th>Role</th>
                    <th>Action</th>
                    <th>Method</th>
                    <th>Path</th>
                    <th>Status</th>
                    <th>Client</th>
                  </tr>
                </thead>
                <tbody>
                  {(audit.data?.entries ?? []).map((entry) => (
                    <tr key={entry.id}>
                      <td className="mono dim">{when(entry.ts_utc)}</td>
                      <td className="mono">{entry.actor_user ?? entry.actor ?? "—"}</td>
                      <td>{entry.actor_role ?? "—"}</td>
                      <td className="mono">{entry.action ?? "—"}</td>
                      <td className="mono">{entry.method}</td>
                      <td className="mono">{entry.path}</td>
                      <td className="mono">{entry.status ?? "—"}</td>
                      <td className="mono dim">{entry.client ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      ) : null}

      {tab === "password" ? (
        <Panel title="Change your password" sub="Other sessions are revoked.">
          <form
            className="form-stack"
            onSubmit={(event) => {
              event.preventDefault();
              void run(
                () => api.changePassword(currentPassword, nextPassword),
                "Password changed. Other sessions were signed out.",
              ).then(() => {
                setCurrentPassword("");
                setNextPassword("");
              });
            }}
          >
            <FieldGroup
              legend="Password change"
              description="Enter your current password, then choose a new password with at least 10 characters."
              columns={2}
            >
              <Field
                id="current-password"
                label="Current password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                required
              />
              <Field
                id="next-password"
                label="New password (at least 10 characters)"
                type="password"
                autoComplete="new-password"
                minLength={10}
                maxLength={256}
                value={nextPassword}
                onChange={(event) => setNextPassword(event.target.value)}
                required
              />
            </FieldGroup>
            <div className="form-actions">
              <button className="btn btn--primary" type="submit" disabled={busy}>
                Change password
              </button>
            </div>
          </form>
        </Panel>
      ) : null}
    </section>
  );
}
