import { Navigate, Outlet } from "react-router-dom";

import type { Role } from "../api/types";
import { ErrorBox, Loading } from "../components/ui";
import { homePath, useAuth } from "./AuthContext";

export function ProtectedRoute() {
  const { me, loading, error } = useAuth();
  if (loading) return <Loading />;
  if (error)
    return (
      <div className="p-8">
        <ErrorBox message={error} />
      </div>
    );
  return me ? <Outlet /> : <Navigate to="/login" replace />;
}

export function RoleGuard({ roles }: { roles: Role[] }) {
  const { me } = useAuth();
  if (!me) return null;
  return roles.includes(me.role) ? <Outlet /> : <Navigate to={homePath(me)} replace />;
}

export function Home() {
  const { me } = useAuth();
  return me && <Navigate to={homePath(me)} replace />;
}
