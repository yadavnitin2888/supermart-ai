import {
  type ButtonHTMLAttributes,
  forwardRef,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  useEffect,
  useRef,
  useState,
} from "react";

import { apiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";

const control =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm placeholder:text-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20 focus:outline-none disabled:bg-slate-100";

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "link" }) {
  const styles = {
    primary: "bg-teal-700 text-white shadow-sm shadow-teal-900/15 hover:bg-teal-800 px-4 py-2",
    secondary: "border border-teal-200 bg-white text-teal-900 hover:border-teal-300 hover:bg-teal-50 px-4 py-2",
    danger: "bg-red-700 text-white hover:bg-red-800 px-4 py-2",
    link: "text-teal-700 hover:underline",
  }[variant];
  return (
    <button
      type="button"
      className={`rounded-lg text-sm font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    />
  );
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className = "", ...props },
  ref,
) {
  return <input ref={ref} className={`${control} ${className}`} {...props} />;
});

export function Select({ className = "", ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={`${control} ${className}`} {...props} />;
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

export function Badge({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "good" | "warn" | "bad";
  children: ReactNode;
}) {
  const styles = {
    neutral: "bg-slate-100 text-slate-700",
    good: "bg-emerald-50 text-emerald-800",
    warn: "bg-amber-50 text-amber-800",
    bad: "bg-red-50 text-red-800",
  }[tone];
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium whitespace-nowrap ${styles}`}>{children}</span>
  );
}

export function Loading() {
  return (
    <p role="status" className="p-8 text-center text-sm text-slate-500">
      Loading…
    </p>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
      {message}
    </p>
  );
}

/** Loading and error states for a query; renders children once there is data. */
export function QueryState<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: unknown; isPending: boolean };
  children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.error) return <ErrorBox message={apiError(query.error).message} />;
  return <Loading />;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-3.5 shadow-sm">
      <h1 className="text-xl font-semibold">
        <span className="font-normal text-slate-400">SuperMart / </span>
        {title}
      </h1>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  align?: "right";
  /** A filter under the header: a list of the column's values, or free text. */
  filter?: "select" | "text";
  /** The text the filter compares. Needed with filter. */
  value?: (row: T) => string;
}

const PAGE_SIZES = [10, 25, 50, 100];

/** Paging done by the API: the rows are one page, total counts them all. */
export interface ServerPaging {
  page: number; // 1-based, as the API counts
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  onPageSize: (size: number) => void;
}
const small = "rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-normal text-slate-800";

export function Table<T>({
  columns,
  rows,
  rowKey,
  empty = "Nothing to show.",
  pageSize,
  server,
}: {
  columns: (Column<T> | false)[];
  rows: T[];
  rowKey: (row: T) => string | number;
  empty?: string;
  /** Rows per page, paged in the browser. Without it (and without server) every row is shown. */
  pageSize?: number;
  /** Paging by the API. Column filters are left out then: they would only see the current page. */
  server?: ServerPaging;
}) {
  const shown = columns.filter((c): c is Column<T> => c !== false);
  const filterable = server ? [] : shown.filter((c) => c.filter && c.value);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [size, setSize] = useState(pageSize ?? 0);
  const [page, setPage] = useState(0);

  const options: Record<string, string[]> = {};
  for (const c of filterable)
    if (c.filter === "select")
      options[c.header] = [...new Set(rows.map((r) => c.value!(r)))].filter(Boolean).sort();

  const matching = rows.filter((row) =>
    filterable.every((c) => {
      const wanted = filters[c.header];
      if (!wanted) return true;
      const text = c.value!(row);
      return c.filter === "select"
        ? text === wanted
        : text.toLowerCase().includes(wanted.trim().toLowerCase());
    }),
  );
  const active = Object.values(filters).some(Boolean);
  const total = server ? server.total : matching.length;
  const perPage = server ? server.pageSize : size;
  const pages = perPage ? Math.max(1, Math.ceil(total / perPage)) : 1;
  const current = server ? server.page - 1 : Math.min(page, pages - 1);
  const visible = server || !size ? matching : matching.slice(current * size, (current + 1) * size);

  function goTo(index: number) {
    if (server) server.onPage(index + 1);
    else setPage(index);
  }

  function changeSize(value: number) {
    if (server) server.onPageSize(value);
    else {
      setSize(value);
      setPage(0);
    }
  }

  // Other data (another store, the low stock switch, a search) starts at the first page.
  useEffect(() => setPage(0), [rows.length]);

  function setFilter(header: string, value: string) {
    setFilters((old) => ({ ...old, [header]: value }));
    setPage(0);
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm shadow-teal-900/5">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-emerald-100 bg-emerald-50/70 text-left text-xs font-semibold text-teal-900">
            <tr>
              {shown.map((c) => (
                <th
                  key={c.header}
                  className={`px-3 py-2 font-medium ${c.align === "right" ? "text-right" : ""}`}
                >
                  {c.header}
                </th>
              ))}
            </tr>
            {filterable.length > 0 && (
              <tr>
                {shown.map((c) => (
                  <th key={c.header} className="px-3 pb-2 font-normal">
                    {c.filter === "select" && c.value && (
                      <select
                        aria-label={`Filter by ${c.header}`}
                        value={filters[c.header] ?? ""}
                        onChange={(e) => setFilter(c.header, e.target.value)}
                        className={`${small} w-full max-w-48`}
                      >
                        <option value="">All</option>
                        {options[c.header]?.map((o) => (
                          <option key={o} value={o}>
                            {o}
                          </option>
                        ))}
                      </select>
                    )}
                    {c.filter === "text" && c.value && (
                      <input
                        aria-label={`Filter by ${c.header}`}
                        placeholder="Filter…"
                        value={filters[c.header] ?? ""}
                        onChange={(e) => setFilter(c.header, e.target.value)}
                        className={`${small} w-full max-w-48`}
                      />
                    )}
                  </th>
                ))}
              </tr>
            )}
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.map((row) => (
              <tr key={rowKey(row)} className="transition-colors even:bg-slate-50/60 hover:bg-emerald-50">
                {shown.map((c) => (
                  <td
                    key={c.header}
                    className={`px-3 py-2 ${c.align === "right" ? "text-right tabular-nums" : ""}`}
                  >
                    {c.cell(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {matching.length === 0 && (
        <p className="p-8 text-center text-sm text-slate-500">
          {active ? "No rows match these filters." : empty}
        </p>
      )}
      {(perPage > 0 || active) && rows.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-3 py-2 text-xs text-slate-600">
          <div className="flex items-center gap-3">
            <span>
              {total === 0
                ? "0 rows"
                : perPage
                  ? `${current * perPage + 1}–${Math.min((current + 1) * perPage, total)} of ${total}`
                  : `${total} rows`}
              {active && ` (filtered from ${rows.length})`}
            </span>
            {active && (
              <button type="button" onClick={() => setFilters({})} className="text-teal-700 hover:underline">
                Clear filters
              </button>
            )}
          </div>
          {perPage > 0 && (
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-1.5">
                Rows per page
                <select
                  value={perPage}
                  onChange={(e) => changeSize(Number(e.target.value))}
                  className={small}
                >
                  {PAGE_SIZES.map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <nav aria-label="Pages" className="flex items-center gap-1">
                <PageButton label="Previous page" disabled={current === 0} onClick={() => goTo(current - 1)}>
                  <span className="text-base leading-none">‹</span>
                </PageButton>
                {pageNumbers(current, pages).map((n, i) =>
                  n === null ? (
                    <span key={`gap${i}`} className="px-1">
                      …
                    </span>
                  ) : (
                    <PageButton
                      key={n}
                      label={`Page ${n + 1}`}
                      current={n === current}
                      onClick={() => goTo(n)}
                    >
                      {n + 1}
                    </PageButton>
                  ),
                )}
                <PageButton
                  label="Next page"
                  disabled={current >= pages - 1}
                  onClick={() => goTo(current + 1)}
                >
                  <span className="text-base leading-none">›</span>
                </PageButton>
              </nav>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** First, last and the pages around the current one; null marks a gap. */
function pageNumbers(current: number, pages: number): (number | null)[] {
  const keep = [...new Set([0, current - 1, current, current + 1, pages - 1])]
    .filter((n) => n >= 0 && n < pages)
    .sort((a, b) => a - b);
  return keep.flatMap((n, i) => (i > 0 && n - keep[i - 1] > 1 ? [null, n] : [n]));
}

function PageButton({
  label,
  current = false,
  disabled = false,
  onClick,
  children,
}: {
  label: string;
  current?: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-current={current ? "page" : undefined}
      disabled={disabled}
      onClick={onClick}
      className={`min-w-7 rounded-md px-2 py-1 ${
        current ? "bg-teal-700 font-semibold text-white" : "hover:bg-slate-100 disabled:opacity-40"
      }`}
    >
      {children}
    </button>
  );
}

export function Modal({
  title,
  onClose,
  wide = false,
  children,
}: {
  title: string;
  onClose: () => void;
  /** true: medium-wide form; "full": almost the whole screen, for card grids. */
  wide?: boolean | "full";
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className={`m-auto w-full rounded-2xl bg-white p-0 shadow-xl backdrop:bg-slate-900/40 backdrop:backdrop-blur-[2px] ${wide === "full" ? "max-w-6xl" : wide ? "max-w-3xl" : "max-w-lg"}`}
    >
      <div className="flex items-center justify-between border-b border-emerald-100 bg-gradient-to-r from-emerald-50 to-white px-5 py-3">
        <h2 className="font-semibold text-teal-900">{title}</h2>
        <button type="button" aria-label="Close" onClick={onClose} className="px-2 text-xl text-slate-500">
          ×
        </button>
      </div>
      <div className="max-h-[75vh] overflow-y-auto p-5">{children}</div>
    </dialog>
  );
}

/** Save/cancel row and server error for a modal form. */
export function FormActions({
  mutation,
  onCancel,
  label = "Save",
}: {
  mutation: { isPending: boolean; error: unknown };
  onCancel: () => void;
  label?: string;
}) {
  return (
    <div className="space-y-3 pt-2">
      {mutation.error ? <ErrorBox message={apiError(mutation.error).message} /> : null}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={mutation.isPending}>
          {mutation.isPending ? "Saving…" : label}
        </Button>
      </div>
    </div>
  );
}

/** Shown on pages that write to one store while "All my stores" is selected. */
export function PickStore({ action }: { action: string }) {
  const { me, selectStore } = useAuth();
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6">
      <p className="mb-3 text-sm text-slate-700">Pick one store to {action}.</p>
      <div className="flex flex-wrap gap-2">
        {me?.stores.map((s) => (
          <Button key={s.id} variant="secondary" onClick={() => selectStore(String(s.id))}>
            {s.name}
          </Button>
        ))}
      </div>
    </div>
  );
}
