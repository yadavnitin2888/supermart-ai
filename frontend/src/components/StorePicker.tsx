import { type ReactNode, useState } from "react";

import type { Store, StoreType } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Icon, type IconName } from "./icons";

const TYPE_ICON: Record<StoreType, IconName> = {
  general: "cart",
  liquor: "wine",
  snacks: "cookie",
  dairy: "milk",
  other: "bag",
};

const TYPE_LABEL: Record<StoreType, string> = {
  general: "General",
  liquor: "Liquor",
  snacks: "Snacks",
  dairy: "Dairy",
  other: "Other",
};

function Card({
  selected,
  icon,
  badge,
  title,
  subtitle,
  detail,
  onClick,
}: {
  selected: boolean;
  icon: IconName;
  badge: string;
  title: string;
  subtitle?: string;
  detail: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={`group relative flex h-full w-full flex-col gap-4 rounded-2xl border p-5 text-left transition hover:-translate-y-0.5 hover:shadow-lg focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:outline-none ${
        selected
          ? "border-teal-700 bg-teal-700 text-white shadow-lg shadow-teal-800/20"
          : "border-emerald-100 bg-emerald-50/70 text-slate-800 hover:border-teal-300 hover:bg-white"
      }`}
    >
      {selected && (
        <span className="absolute top-3 right-3 flex h-6 w-6 items-center justify-center rounded-full bg-white text-teal-700">
          <Icon name="check" className="h-4 w-4" />
        </span>
      )}
      <div className="flex items-start gap-3">
        <span
          className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-full border-2 ${
            selected ? "border-white/40 bg-white text-teal-700" : "border-emerald-200 bg-white text-teal-700"
          }`}
        >
          <Icon name={icon} className="h-7 w-7" />
        </span>
        <div className="min-w-0 pr-6">
          <span
            className={`inline-block rounded-md px-2 py-0.5 text-xs font-semibold ${
              selected ? "bg-white/20 text-white" : "bg-teal-600 text-white"
            }`}
          >
            {badge}
          </span>
          <p className="mt-1 text-base leading-snug font-semibold">{title}</p>
          {subtitle && (
            <p className={`text-xs font-medium ${selected ? "text-teal-100" : "text-teal-700"}`}>{subtitle}</p>
          )}
        </div>
      </div>
      <p className={`mt-auto flex items-center gap-2 text-sm ${selected ? "text-teal-50" : "text-slate-600"}`}>
        <Icon name="pin" className="h-4 w-4 shrink-0" />
        {detail}
      </p>
    </button>
  );
}

function Section({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  const [open, setOpen] = useState(true);
  return (
    <section className="space-y-4">
      <div className="flex items-center gap-4">
        <span className="rounded-lg bg-white/80 px-4 py-1.5 text-sm font-semibold text-teal-900 shadow-sm ring-1 ring-emerald-100">
          {title} <span className="font-normal text-slate-500">· {count}</span>
        </span>
        <span className="h-px flex-1 bg-emerald-200" />
        <button
          type="button"
          aria-label={open ? `Hide ${title}` : `Show ${title}`}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-700 text-white hover:bg-teal-800"
        >
          <Icon name={open ? "chevronUp" : "chevronDown"} className="h-4 w-4" />
        </button>
      </div>
      {open && <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">{children}</div>}
    </section>
  );
}

const matches = (store: Store, text: string) =>
  [store.name, store.city, String(store.id), TYPE_LABEL[store.store_type]].some((v) =>
    v?.toLowerCase().includes(text),
  );

/** The user's stores as cards grouped by city, with search. Calls onPick with a store id or "all". */
export default function StorePicker({
  onPick,
  showCurrent = false,
}: {
  onPick: (id: string) => void;
  showCurrent?: boolean;
}) {
  const { me, storeId, store } = useAuth();
  const [search, setSearch] = useState("");
  if (!me) return null;

  const text = search.trim().toLowerCase();
  const shown = me.stores.filter((s) => !text || matches(s, text));
  const byCity = new Map<string, Store[]>();
  for (const s of [...shown].sort((a, b) => a.name.localeCompare(b.name))) {
    const city = s.city || "Other";
    byCity.set(city, [...(byCity.get(city) ?? []), s]);
  }
  const cities = [...byCity.keys()].sort();
  const showAll = me.stores.length > 1 && (!text || "all my stores".includes(text));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Please select the store you want to open</h1>
          {showCurrent && (
            <p className="mt-1 text-sm text-slate-600">
              Current store:{" "}
              <span className="font-medium text-teal-800">{store ? `${store.name} (#${store.id})` : "All my stores"}</span>
            </p>
          )}
        </div>
        <label className="relative w-full sm:w-80">
          <span className="sr-only">Search for a store</span>
          <Icon name="search" className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search for store, city or ID"
            className="w-full rounded-xl border border-emerald-200 bg-white py-2.5 pr-3 pl-9 text-sm shadow-sm placeholder:text-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20 focus:outline-none"
          />
        </label>
      </div>

      {me.stores.length === 0 && (
        <p className="rounded-xl bg-white p-6 text-sm text-slate-600">
          No store is assigned to you yet. Ask the owner to add you to a store.
        </p>
      )}

      {showAll && (
        <Section title="Overview" count={1}>
          <Card
            selected={storeId === "all"}
            icon="layers"
            badge="ALL"
            title="All my stores"
            subtitle={`${me.stores.length} stores together`}
            detail={me.org_name}
            onClick={() => onPick("all")}
          />
        </Section>
      )}

      {cities.map((city) => (
        <Section key={city} title={city} count={byCity.get(city)!.length}>
          {byCity.get(city)!.map((s) => (
            <Card
              key={s.id}
              selected={storeId === String(s.id)}
              icon={TYPE_ICON[s.store_type]}
              badge={`#${s.id}`}
              title={s.name}
              subtitle={TYPE_LABEL[s.store_type]}
              detail={s.city}
              onClick={() => onPick(String(s.id))}
            />
          ))}
        </Section>
      ))}

      {text && shown.length === 0 && !showAll && (
        <p className="py-10 text-center text-sm text-slate-500">No store matches “{search}”.</p>
      )}
    </div>
  );
}
