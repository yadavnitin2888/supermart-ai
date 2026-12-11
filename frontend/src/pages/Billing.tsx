import { useState } from "react";

import { useAuth } from "../auth/AuthContext";
import { PageHeader, PickStore } from "../components/ui";
import Counter from "./billing/Counter";
import RecentBills from "./billing/RecentBills";

export default function Billing() {
  const { store } = useAuth();
  const [tab, setTab] = useState<"new" | "recent">("new");
  if (!store)
    return (
      <>
        <PageHeader title="Billing" />
        <PickStore action="start billing" />
      </>
    );
  return (
    <>
      <PageHeader title={`Billing: ${store.name}`}>
        <div role="tablist" className="flex gap-1 rounded-md bg-slate-200 p-1">
          {(["new", "recent"] as const).map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={tab === name}
              onClick={() => setTab(name)}
              className={`rounded px-3 py-1.5 text-sm ${tab === name ? "bg-white font-semibold shadow-sm" : ""}`}
            >
              {name === "new" ? "New bill" : "Recent bills"}
            </button>
          ))}
        </div>
      </PageHeader>
      {/* Hidden, not unmounted: looking at recent bills must not lose the cart. */}
      <div hidden={tab !== "new"}>
        <Counter active={tab === "new"} />
      </div>
      {tab === "recent" && <RecentBills />}
    </>
  );
}
