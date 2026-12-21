import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./AuthProvider";
import { EmptyState } from "../components/StateViews";

/** Client-side route protection. The backend enforces the same rules. */
export function RequireAuth() {
  const { loading, authEnabled, user } = useAuth();
  const location = useLocation();

  if (loading) {
    // The shell renders while the session is checked; every API call is still
    // refused by the backend until the operator is authenticated.
    return <Outlet />;
  }
  if (authEnabled && !user) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }
  return <Outlet />;
}

/** Renders a clear refusal instead of a broken page when a role lacks access. */
export function RequirePermission({
  permission,
  children,
}: {
  permission: string;
  children: React.ReactNode;
}) {
  const { can } = useAuth();
  if (!can(permission)) {
    return (
      <EmptyState
        title="Access denied"
        body={`This surface needs the ${permission} permission. Ask an administrator if you need it.`}
      />
    );
  }
  return <>{children}</>;
}
