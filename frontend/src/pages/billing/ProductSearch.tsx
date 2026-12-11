import { useQueryClient } from "@tanstack/react-query";
import { type KeyboardEvent, type RefObject, useState } from "react";

import { apiError } from "../../api/client";
import { fetchApi, type Params, useApi } from "../../api/hooks";
import type { BillingProduct } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Input } from "../../components/ui";
import { money } from "../../format";

const PATH = "/billing/products";

/** Counter search. Enter adds the highlighted product, even when typed faster than the results load. */
export default function ProductSearch({
  pricing,
  onAdd,
  inputRef,
}: {
  pricing: Params;
  onAdd: (product: BillingProduct) => void;
  inputRef: RefObject<HTMLInputElement>;
}) {
  const { storeId } = useAuth();
  const queries = useQueryClient();
  const [term, setTerm] = useState("");
  const [cursor, setCursor] = useState(0);
  const [message, setMessage] = useState("");
  const params = { ...pricing, q: term.trim() };
  const results = useApi<BillingProduct[]>(PATH, params);
  const shown = results.data ?? [];

  function change(value: string) {
    setTerm(value);
    setCursor(0);
    setMessage("");
  }

  function add(product: BillingProduct) {
    if (product.stock <= 0) return setMessage(`${product.name} is out of stock at the counter`);
    onAdd(product);
    change("");
    inputRef.current?.focus();
  }

  async function keyDown(event: KeyboardEvent) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      setCursor((c) => Math.max(0, Math.min(shown.length - 1, c + step)));
    }
    if (event.key === "Escape") change("");
    if (event.key === "Enter" && params.q) {
      event.preventDefault();
      try {
        const fresh = await queries.fetchQuery({
          queryKey: [storeId, PATH, params],
          queryFn: () => fetchApi<BillingProduct[]>(storeId, PATH, params),
        });
        const product = fresh[cursor] ?? fresh[0];
        if (product) add(product);
        else setMessage("No product found");
      } catch (error) {
        setMessage(apiError(error).message);
      }
    }
  }

  return (
    <div>
      <Input
        ref={inputRef}
        autoFocus
        role="combobox"
        aria-expanded
        aria-controls="product-results"
        aria-activedescendant={shown[cursor] && `product-${shown[cursor].id}`}
        aria-label="Search product"
        placeholder="Search product or SKU (F2)"
        value={term}
        onChange={(e) => change(e.target.value)}
        onKeyDown={keyDown}
      />
      {message && (
        <p role="alert" className="mt-1 text-sm text-red-700">
          {message}
        </p>
      )}
      {results.error && <p className="mt-1 text-sm text-red-700">{apiError(results.error).message}</p>}
      <ul
        id="product-results"
        role="listbox"
        className="mt-2 max-h-[60vh] divide-y divide-slate-100 overflow-y-auto rounded-md border border-slate-200 bg-white"
      >
        {shown.map((p, i) => (
          <li
            key={p.id}
            id={`product-${p.id}`}
            role="option"
            aria-selected={i === cursor}
            aria-disabled={p.stock <= 0}
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => add(p)}
            className={`flex justify-between gap-2 px-3 py-2 text-sm ${i === cursor ? "bg-teal-50" : "hover:bg-slate-50"} ${
              p.stock > 0 ? "cursor-pointer" : "cursor-not-allowed"
            }`}
          >
            <span className={p.stock > 0 ? "" : "text-slate-400"}>{p.name}</span>
            <span className="text-right whitespace-nowrap">
              {money(p.price)}
              <span
                className={`block text-xs ${p.stock <= 0 || p.stock < p.reorder_level / 4 ? "font-semibold text-red-700" : "text-slate-500"}`}
              >
                {p.stock > 0 ? `${p.stock} in stock` : "Out of stock"}
              </span>
            </span>
          </li>
        ))}
        {results.data && shown.length === 0 && (
          <li className="p-4 text-sm text-slate-500">No product found.</li>
        )}
      </ul>
    </div>
  );
}
