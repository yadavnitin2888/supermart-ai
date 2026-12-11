import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import type { Role, StoreType } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { BOT_NAME } from "./ChatWidget/BotLogo";
import ChatWidget from "./ChatWidget/ChatWidget";
import GroceryPattern from "./GroceryPattern";
import { Icon, type IconName } from "./icons";
import StorePicker from "./StorePicker";
import { Badge, Modal } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  roles?: Role[];
}

const NAV: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: "dashboard", roles: ["owner", "admin"] },
  { to: "/billing", label: "Billing", icon: "receipt" },
  { to: "/inventory", label: "Inventory", icon: "package" },
  { to: "/products", label: "Products", icon: "tag" },
  { to: "/pricebooks", label: "Pricebooks", icon: "book" },
  { to: "/accounts", label: "Customers", icon: "users" },
  { to: "/stores", label: "Stores", icon: "store", roles: ["owner"] },
  { to: "/users", label: "Users", icon: "userCog", roles: ["owner"] },
  { to: "/assistant", label: BOT_NAME, icon: "sparkles" },
];

export const STORE_TYPE_LABEL: Record<StoreType, string> = {
  general: "General",
  liquor: "Liquor",
  snacks: "Snacks",
  dairy: "Dairy",
  other: "Other",
};

const SIDEBAR_KEY = "supermart.sidebar";

function StoreSwitcher() {
  const { me, store, selectStore } = useAuth();
  const [open, setOpen] = useState(false);
  if (!me) return null;
  const name = store?.name ?? (me.stores.length > 1 ? "All my stores" : "No store assigned");
  return (
    <div className="flex min-w-0 items-center gap-2">
      {me.stores.length > 1 ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          title="Switch store"
          className="flex max-w-60 min-w-0 items-center gap-2 rounded-full border border-teal-600 bg-white py-1.5 pr-3 pl-2.5 text-sm font-medium text-teal-800 hover:bg-teal-50"
        >
          <Icon name={store ? "store" : "layers"} className="h-4 w-4 shrink-0" />
          <span className="truncate">{name}</span>
          <Icon name="chevronDown" className="h-4 w-4 shrink-0" />
        </button>
      ) : (
        <span className="flex min-w-0 items-center gap-2 rounded-full border border-slate-200 py-1.5 pr-3 pl-2.5 text-sm font-medium text-slate-700">
          <Icon name="store" className="h-4 w-4 shrink-0 text-teal-700" />
          <span className="truncate">{name}</span>
        </span>
      )}
      {store && (
        <span className="hidden lg:inline">
          <Badge tone="good">{STORE_TYPE_LABEL[store.store_type]}</Badge>
        </span>
      )}
      {open && (
        <Modal title="Switch store" wide="full" onClose={() => setOpen(false)}>
          <StorePicker
            showCurrent
            onPick={(id) => {
              selectStore(id);
              setOpen(false);
            }}
          />
        </Modal>
      )}
    </div>
  );
}

/** Jump to a page by typing its name. */
function PageSearch({ items }: { items: NavItem[] }) {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [focused, setFocused] = useState(false);
  const query = text.trim().toLowerCase();
  const found = items.filter((i) => i.label.toLowerCase().includes(query));

  function go(item: NavItem | undefined) {
    if (!item) return;
    navigate(item.to);
    setText("");
    (document.activeElement as HTMLElement | null)?.blur();
  }

  return (
    <div className="relative hidden w-full max-w-md md:block">
      <Icon
        name="search"
        className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
      />
      <input
        type="search"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        onKeyDown={(e) => e.key === "Enter" && go(found[0])}
        placeholder="Search for pages…"
        aria-label="Search for pages"
        className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pr-3 pl-9 text-sm placeholder:text-slate-400 focus:border-teal-500 focus:bg-white focus:ring-2 focus:ring-teal-500/20 focus:outline-none"
      />
      {focused && (
        <ul className="absolute inset-x-0 top-full z-30 mt-1 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-lg">
          {found.length === 0 && <li className="px-3 py-2 text-sm text-slate-500">No page found</li>}
          {found.map((item) => (
            <li key={item.to}>
              <button
                type="button"
                // mousedown runs before the input loses focus and closes the list.
                onMouseDown={(e) => {
                  e.preventDefault();
                  go(item);
                }}
                className="flex w-full items-center gap-3 px-3 py-2 text-left text-sm text-slate-700 hover:bg-teal-50 hover:text-teal-900"
              >
                <Icon name={item.icon} className="h-4 w-4 text-teal-700" />
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function UserMenu() {
  const { me, logout } = useAuth();
  const [open, setOpen] = useState(false);
  if (!me) return null;
  const initials = me.name
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-label="Account menu"
        className="flex items-center gap-2 rounded-full py-1 pr-2 pl-1 hover:bg-slate-100"
      >
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-teal-700 text-sm font-semibold text-white">
          {initials}
        </span>
        <span className="hidden text-left leading-tight lg:block">
          <span className="block text-sm font-medium text-slate-800">{me.name}</span>
          <span className="block text-xs text-slate-500 capitalize">{me.role}</span>
        </span>
        <Icon name="chevronDown" className="hidden h-4 w-4 text-slate-500 lg:block" />
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-40 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-2 shadow-lg">
            <div className="border-b border-slate-100 px-3 pt-1 pb-3">
              <p className="font-medium text-slate-800">{me.name}</p>
              <p className="truncate text-xs text-slate-500">{me.email}</p>
              <p className="mt-1 text-xs text-slate-500">
                <span className="capitalize">{me.role}</span> · {me.org_name}
              </p>
            </div>
            <button
              type="button"
              onClick={logout}
              className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-red-700 hover:bg-red-50"
            >
              <Icon name="logout" className="h-4 w-4" />
              Log out
            </button>
          </div>
        </>
      )}
    </div>
  );
}

const navLink = (expanded: boolean) =>
  ({ isActive }: { isActive: boolean }) =>
    `group relative flex items-center gap-3 rounded-xl text-sm transition ${
      expanded ? "px-3 py-2.5" : "h-11 w-11 justify-center"
    } ${
      isActive
        ? "bg-teal-700 font-semibold text-white shadow-md shadow-teal-700/25"
        : "text-slate-600 hover:bg-teal-50 hover:text-teal-800"
    }`;

export default function Layout() {
  const { me, storeId } = useAuth();
  const [expanded, setExpanded] = useState(() => localStorage.getItem(SIDEBAR_KEY) === "open");
  // The assistant page fills the whole content area and replaces the floating chat.
  const fullBleed = useLocation().pathname === "/assistant";
  if (!me) return null;
  const items = NAV.filter((item) => !item.roles || item.roles.includes(me.role));

  function toggle() {
    localStorage.setItem(SIDEBAR_KEY, expanded ? "closed" : "open");
    setExpanded(!expanded);
  }

  return (
    <div className="min-h-screen bg-white">
      <header className="sticky top-0 z-20 flex h-16 items-center gap-3 bg-white px-3 md:gap-4">
        <button
          type="button"
          onClick={toggle}
          aria-label={expanded ? "Collapse menu" : "Expand menu"}
          aria-expanded={expanded}
          className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-teal-700 text-white shadow-md shadow-teal-700/25 hover:bg-teal-800 md:flex"
        >
          <Icon name="apps" className="h-5 w-5" />
        </button>
        <div className="flex shrink-0 items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-600 to-emerald-500 text-white md:hidden">
            <Icon name="cart" className="h-5 w-5" />
          </span>
          <span className="text-xl font-bold tracking-tight text-teal-800">
            SuperMart<span className="text-emerald-500"> AI</span>
          </span>
        </div>
        <StoreSwitcher />
        <div className="flex flex-1 justify-center px-2">
          <PageSearch items={items} />
        </div>
        <div className="flex shrink-0 items-center gap-3">
          {import.meta.env.VITE_DEMO_MODE === "true" && (
            <span className="hidden sm:inline">
              <Badge tone="warn">Demo data</Badge>
            </span>
          )}
          <UserMenu />
        </div>
      </header>

      {/* Phones: the menu is a row of tabs under the header. */}
      <nav className="sticky top-16 z-10 flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-2 pb-2 md:hidden">
        {items.map((item) => (
          <NavLink key={item.to} to={item.to} className={navLink(true)}>
            <Icon name={item.icon} className="h-4 w-4 shrink-0" />
            <span className="whitespace-nowrap">{item.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="flex">
        <aside
          className={`sticky top-16 hidden h-[calc(100vh-4rem)] shrink-0 flex-col gap-1.5 px-3 py-3 transition-[width] md:flex ${
            expanded ? "w-56 overflow-y-auto" : "w-[4.25rem]"
          }`}
        >
          {items.map((item) => (
            <NavLink key={item.to} to={item.to} className={navLink(expanded)} title={item.label}>
              <Icon name={item.icon} className="h-5 w-5 shrink-0" />
              {expanded ? (
                <span className="truncate">{item.label}</span>
              ) : (
                <span className="pointer-events-none absolute left-full z-30 ml-3 rounded-md bg-slate-800 px-2 py-1 text-xs whitespace-nowrap text-white opacity-0 shadow transition group-hover:opacity-100">
                  {item.label}
                </span>
              )}
            </NavLink>
          ))}
        </aside>

        {/* A new key per store resets half-filled forms when the store changes. */}
        <main
          key={storeId}
          className={`relative isolate min-h-[calc(100vh-4rem)] min-w-0 flex-1 border-emerald-100 bg-slate-50 md:rounded-tl-3xl md:border-t md:border-l ${
            fullBleed ? "" : "p-4 pb-24 md:p-6 md:pb-24"
          }`}
        >
          {!fullBleed && (
            <div className="absolute inset-0 -z-10 overflow-hidden md:rounded-tl-3xl">
              <GroceryPattern subtle />
            </div>
          )}
          <Outlet />
        </main>
      </div>
      {!fullBleed && <ChatWidget />}
    </div>
  );
}
