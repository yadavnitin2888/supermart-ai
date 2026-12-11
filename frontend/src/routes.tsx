import { Navigate, Route, Routes } from "react-router-dom";

import { Home, ProtectedRoute, RoleGuard } from "./auth/guards";
import Layout from "./components/Layout";
import Accounts from "./pages/Accounts";
import Assistant from "./pages/Assistant";
import Billing from "./pages/Billing";
import Dashboard from "./pages/Dashboard";
import Inventory from "./pages/Inventory";
import Login from "./pages/Login";
import Pricebooks from "./pages/Pricebooks";
import Products from "./pages/Products";
import SelectStore from "./pages/SelectStore";
import Stores from "./pages/Stores";
import Users from "./pages/Users";

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/select-store" element={<SelectStore />} />
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="/billing" element={<Billing />} />
          <Route path="/inventory" element={<Inventory />} />
          <Route path="/products" element={<Products />} />
          <Route path="/pricebooks" element={<Pricebooks />} />
          <Route path="/accounts" element={<Accounts />} />
          <Route element={<RoleGuard roles={["owner", "admin"]} />}>
            <Route path="/dashboard" element={<Dashboard />} />
          </Route>
          <Route element={<RoleGuard roles={["owner"]} />}>
            <Route path="/stores" element={<Stores />} />
            <Route path="/users" element={<Users />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
