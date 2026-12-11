import { useNavigate } from "react-router-dom";

import { homePath, useAuth } from "../auth/AuthContext";
import GroceryPattern from "../components/GroceryPattern";
import { Icon } from "../components/icons";
import StorePicker from "../components/StorePicker";
import { Button } from "../components/ui";

/** Full-screen store choice shown right after login. The header button switches stores later. */
export default function SelectStore() {
  const { me, selectStore, logout } = useAuth();
  const navigate = useNavigate();
  if (!me) return null;

  function pick(id: string) {
    selectStore(id);
    navigate(homePath(me!), { replace: true });
  }

  return (
    <div className="relative min-h-screen">
      <GroceryPattern />
      <div className="relative">
        <header className="flex items-center justify-between gap-3 border-b border-emerald-100 bg-white/80 px-6 py-3 backdrop-blur">
          <div className="flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-white">
              <Icon name="cart" className="h-5 w-5" />
            </span>
            <span className="text-lg font-bold text-teal-800">SuperMart AI</span>
          </div>
          <div className="flex items-center gap-3 text-sm">
            <span className="hidden text-slate-600 sm:inline">{me.org_name}</span>
            <span className="font-medium">
              {me.name} <span className="font-normal text-slate-500">({me.role})</span>
            </span>
            <Button variant="link" onClick={logout}>
              Log out
            </Button>
          </div>
        </header>
        <main className="mx-auto max-w-7xl p-6 pb-16">
          <StorePicker onPick={pick} />
        </main>
      </div>
    </div>
  );
}
