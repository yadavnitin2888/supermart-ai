import { useState } from "react";

import { apiError } from "../api/client";
import { useApi, useWrite } from "../api/hooks";
import type { Pricebook, PriceItem } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Input, PageHeader, PickStore, QueryState, Table } from "../components/ui";
import { money } from "../format";

function PriceCell({ pricebookId, item }: { pricebookId: number; item: PriceItem }) {
  const save = useWrite();
  const [draft, setDraft] = useState<string | null>(null);
  const shown = draft ?? (item.price === null ? "" : String(item.price));

  function commit() {
    if (draft === null) return;
    if (draft === "" || Number(draft) === item.price) return setDraft(null);
    save.mutate(
      { method: "put", path: `/pricebooks/${pricebookId}/items/${item.product_id}`, body: { price: draft } },
      { onSuccess: () => setDraft(null) },
    );
  }
  return (
    <div className="inline-block">
      <Input
        type="number"
        min="0.01"
        step="0.01"
        aria-label={`Price of ${item.name}`}
        placeholder="Not sold"
        className="!w-28 !py-1 text-right"
        value={shown}
        disabled={save.isPending}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          if (e.key === "Escape") setDraft(null);
        }}
      />
      {save.error && <p className="mt-1 text-xs text-red-700">{apiError(save.error).message}</p>}
    </div>
  );
}

function Prices({ books }: { books: Pricebook[] }) {
  const { isManager } = useAuth();
  const [chosen, setChosen] = useState(books.find((b) => b.is_default)?.id ?? books[0]?.id);
  const [search, setSearch] = useState("");
  const [unpriced, setUnpriced] = useState(false);
  const items = useApi<PriceItem[]>(`/pricebooks/${chosen}/items`, { include_unpriced: unpriced });
  const term = search.trim().toLowerCase();
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" className="flex gap-1 rounded-md bg-slate-200 p-1">
          {books.map((b) => (
            <button
              key={b.id}
              type="button"
              role="tab"
              aria-selected={b.id === chosen}
              onClick={() => setChosen(b.id)}
              className={`rounded px-3 py-1.5 text-sm ${b.id === chosen ? "bg-white font-semibold shadow-sm" : ""}`}
            >
              {b.name}
              {b.is_default && <span className="text-slate-500"> (default)</span>}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {isManager && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={unpriced} onChange={(e) => setUnpriced(e.target.checked)} />
              Show products not sold here
            </label>
          )}
          <Input
            aria-label="Search prices"
            placeholder="Search product"
            className="!w-52"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>
      <QueryState query={items}>
        {(rows) => (
          <Table
            rows={rows.filter((r) => `${r.name} ${r.sku}`.toLowerCase().includes(term))}
            rowKey={(r) => `${chosen}-${r.product_id}`}
            empty="No products match."
            pageSize={25}
            columns={[
              { header: "Product", cell: (r) => r.name },
              { header: "Category", cell: (r) => r.category, filter: "select", value: (r) => r.category },
              isManager && { header: "Cost", align: "right", cell: (r) => money(r.cost_price ?? 0) },
              {
                header: "Price (₹)",
                align: "right",
                cell: (r) =>
                  isManager ? (
                    <PriceCell pricebookId={chosen} item={r} />
                  ) : (
                    r.price !== null && money(r.price)
                  ),
              },
              isManager && {
                header: "Margin",
                align: "right",
                cell: (r) => (r.margin == null ? "–" : money(r.margin)),
              },
            ]}
          />
        )}
      </QueryState>
    </>
  );
}

export default function Pricebooks() {
  const { store } = useAuth();
  const books = useApi<Pricebook[]>("/pricebooks", {}, store !== null);
  return (
    <>
      <PageHeader title={store ? `Pricebooks: ${store.name}` : "Pricebooks"} />
      {store ? (
        <QueryState query={books}>{(list) => <Prices books={list} />}</QueryState>
      ) : (
        <PickStore action="see and edit its prices" />
      )}
    </>
  );
}
