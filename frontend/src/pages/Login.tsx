import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import { apiError } from "../api/client";
import { homePath, useAuth } from "../auth/AuthContext";
import GroceryPattern from "../components/GroceryPattern";
import { Icon } from "../components/icons";
import { Button, ErrorBox, Field, Input } from "../components/ui";

const DEMO_ACCOUNTS = [
  { label: "Owner – Sharma Retail", email: "owner@sharma.test", password: "Owner@123" },
  { label: "Admin – Dairy", email: "admin.dairy@sharma.test", password: "Admin@123" },
  { label: "Staff – Snacks", email: "staff.snacks@sharma.test", password: "Staff@123" },
];

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function signIn(user: string, secret: string) {
    setBusy(true);
    setError("");
    try {
      const me = await login(user, secret);
      // With more than one store, the user picks where to work before anything else.
      navigate(me.stores.length > 1 ? "/select-store" : homePath(me), { replace: true });
    } catch (reason) {
      setError(apiError(reason).message);
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void signIn(email, password);
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center p-4">
      <GroceryPattern />
      <div className="relative w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center gap-3">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-teal-700 text-white shadow-lg shadow-teal-700/30">
            <Icon name="cart" className="h-7 w-7" />
          </div>
          <h1 className="text-2xl font-bold text-teal-800">SuperMart AI</h1>
        </div>
        <form
          onSubmit={submit}
          className="space-y-4 rounded-xl border border-teal-100 bg-white/95 p-6 shadow-xl shadow-teal-900/10 backdrop-blur"
        >
          <Field label="Email">
            <Input
              type="email"
              autoComplete="username"
              required
              autoFocus
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <Field label="Password">
            <Input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          {error && <ErrorBox message={error} />}
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? "Logging in…" : "Log in"}
          </Button>
        </form>
        {import.meta.env.VITE_DEMO_MODE === "true" && (
          <div className="mt-6 space-y-2">
            <p className="text-center text-sm font-medium text-teal-800/80">Demo accounts</p>
            {DEMO_ACCOUNTS.map((a) => (
              <Button
                key={a.email}
                variant="secondary"
                disabled={busy}
                className="w-full"
                onClick={() => void signIn(a.email, a.password)}
              >
                {a.label}
              </Button>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
