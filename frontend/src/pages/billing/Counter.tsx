import { useEffect, useRef, useState } from "react";

import { apiError } from "../../api/client";
import { useApi, useWrite } from "../../api/hooks";
import type { Bill, BillingProduct, PaymentMode, Pricebook } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import BillView from "../../components/BillView";
import { Button, ErrorBox, Field, Input, Select } from "../../components/ui";
import { money, PAYMENT_LABEL } from "../../format";
import CustomerBox, { type Customer } from "./CustomerBox";
import ProductSearch from "./ProductSearch";

interface Line {
  product: BillingProduct;
  quantity: number;
}

const MODES = Object.keys(PAYMENT_LABEL) as PaymentMode[];

export default function Counter({ active }: { active: boolean }) {
  const { isManager } = useAuth();
  const [lines, setLines] = useState<Line[]>([]);
  const [customer, setCustomer] = useState<Customer>({ kind: "walk-in" });
  const [customerKey, setCustomerKey] = useState(0);
  const [mode, setMode] = useState<PaymentMode>("cash");
  const [pricebookId, setPricebookId] = useState("");
  const [bill, setBill] = useState<Bill | null>(null);
  // One key per cart content. A retry of the same cart returns the same bill; an edited cart is a new one.
  const [cartKey, setCartKey] = useState(() => crypto.randomUUID());
  const search = useRef<HTMLInputElement>(null);
  const phone = useRef<HTMLInputElement>(null);
  const save = useWrite<Bill>();
  const pricebooks = useApi<Pricebook[]>("/pricebooks", {}, isManager);

  const pricing = {
    account_id: customer.kind === "known" ? customer.account.id : undefined,
    pricebook_id: pricebookId || undefined,
  };
  // The server decides prices. Ask again when the cart, customer or pricebook changes.
  const ids = lines.map((l) => l.product.id);
  const fresh = useApi<BillingProduct[]>("/billing/products", { ...pricing, ids }, ids.length > 0);
  const priced = lines.map((line) => ({
    ...line,
    product: fresh.data?.find((p) => p.id === line.product.id) ?? line.product,
  }));
  const total = priced.reduce((sum, l) => sum + l.product.price * l.quantity, 0);
  const items = lines.reduce((sum, l) => sum + l.quantity, 0);

  const creditBlock =
    customer.kind === "walk-in"
      ? "Udhaar needs a customer"
      : customer.kind === "known" && customer.account.status === 2
        ? "This customer is blocked"
        : null;
  const payment = mode === "credit" && creditBlock ? "cash" : mode;

  const problem = save.error ? apiError(save.error) : null;
  const lineProblem = (id: number) => problem?.lines?.find((l) => l.product_id === id)?.message;
  const canSave = lines.length > 0 && lines.every((l) => l.quantity > 0) && !save.isPending && !bill;

  function edited() {
    setCartKey(crypto.randomUUID());
    save.reset();
  }

  function addProduct(product: BillingProduct) {
    edited();
    setLines((old) =>
      old.some((l) => l.product.id === product.id)
        ? old.map((l) => (l.product.id === product.id ? { ...l, quantity: l.quantity + 1 } : l))
        : [...old, { product, quantity: 1 }],
    );
  }

  function setQuantity(id: number, quantity: number) {
    edited();
    setLines((old) => old.map((l) => (l.product.id === id ? { ...l, quantity: Math.max(0, quantity) } : l)));
  }

  function removeLine(id: number) {
    edited();
    setLines((old) => old.filter((l) => l.product.id !== id));
    search.current?.focus();
  }

  function saveBill() {
    if (!canSave) return;
    save.mutate(
      {
        path: "/sales/orders",
        headers: { "Idempotency-Key": cartKey },
        body: {
          account_id: customer.kind === "known" ? customer.account.id : null,
          new_customer: customer.kind === "new" ? { name: customer.name, phone: customer.phone } : null,
          pricebook_id: pricebookId ? Number(pricebookId) : null,
          payment_mode: payment,
          items: lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
        },
      },
      { onSuccess: setBill },
    );
  }

  function newBill() {
    edited();
    setLines([]);
    setCustomer({ kind: "walk-in" });
    setCustomerKey((k) => k + 1);
    setMode("cash");
    setPricebookId("");
    setBill(null);
  }

  // No dependency list: the handler must always see the current cart.
  useEffect(() => {
    if (!active) return;
    function shortcut(event: KeyboardEvent) {
      const index = event.altKey ? Number(event.key) - 1 : -1;
      if (event.key === "F9") saveBill();
      else if (event.key === "F2") search.current?.focus();
      else if (event.key === "F4" && !event.altKey) phone.current?.focus();
      else if (MODES[index]) {
        if (MODES[index] !== "credit" || !creditBlock) {
          edited();
          setMode(MODES[index]);
        }
      } else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  });

  if (bill)
    return (
      <div className="mx-auto max-w-sm space-y-4">
        <p role="status" className="text-center font-semibold text-emerald-800">
          Bill {bill.bill_no} saved
        </p>
        <BillView bill={bill} />
        <div className="flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={() => window.print()}>
            Print
          </Button>
          <Button autoFocus className="flex-1" onClick={newBill}>
            New bill (Enter)
          </Button>
        </div>
      </div>
    );

  return (
    <div className="grid gap-4 lg:grid-cols-[280px_1fr_280px]">
      <ProductSearch pricing={pricing} onAdd={addProduct} inputRef={search} />

      <section
        aria-label="Cart"
        className="flex min-h-64 flex-col rounded-lg border border-slate-200 bg-white"
      >
        {lines.length === 0 ? (
          <p className="m-auto p-8 text-sm text-slate-500">Search a product and press Enter to add it.</p>
        ) : (
          <div className="flex-1 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-left text-xs text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-medium">Product</th>
                  <th className="px-3 py-2 font-medium">Qty</th>
                  <th className="px-3 py-2 text-right font-medium">Price</th>
                  <th className="px-3 py-2 text-right font-medium">Total</th>
                  <th className="px-3 py-2">
                    <span className="sr-only">Remove</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {priced.map(({ product, quantity }) => (
                  <tr key={product.id} className={lineProblem(product.id) ? "bg-red-50" : ""}>
                    <td className="px-3 py-2">
                      {product.name}
                      {lineProblem(product.id) ? (
                        <p role="alert" className="text-xs text-red-700">
                          {lineProblem(product.id)}
                        </p>
                      ) : (
                        quantity > product.stock && (
                          <p className="text-xs text-red-700">Only {product.stock} at the counter</p>
                        )
                      )}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          aria-label={`Less ${product.name}`}
                          disabled={quantity <= 1}
                          onClick={() => setQuantity(product.id, quantity - 1)}
                          className="h-8 w-8 rounded border border-slate-300 disabled:opacity-40"
                        >
                          −
                        </button>
                        <Input
                          type="number"
                          min="1"
                          aria-label={`Quantity of ${product.name}`}
                          className="!w-16 !px-1 !py-1 text-center"
                          value={quantity || ""}
                          onFocus={(e) => e.target.select()}
                          onChange={(e) => setQuantity(product.id, Math.floor(Number(e.target.value)))}
                          onKeyDown={(e) => e.key === "Enter" && search.current?.focus()}
                        />
                        <button
                          type="button"
                          aria-label={`More ${product.name}`}
                          onClick={() => setQuantity(product.id, quantity + 1)}
                          className="h-8 w-8 rounded border border-slate-300"
                        >
                          +
                        </button>
                      </div>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{money(product.price)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{money(product.price * quantity)}</td>
                    <td className="px-3 py-2 text-right">
                      <button
                        type="button"
                        aria-label={`Remove ${product.name}`}
                        onClick={() => removeLine(product.id)}
                        className="px-2 text-lg text-slate-500 hover:text-red-700"
                      >
                        ×
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <footer className="flex items-baseline justify-between border-t border-slate-200 px-4 py-3">
          <span className="text-sm text-slate-600">
            {items} {items === 1 ? "item" : "items"}
          </span>
          <span className="text-2xl font-bold tabular-nums">{money(total)}</span>
        </footer>
      </section>

      <section
        aria-label="Customer and payment"
        className="space-y-4 rounded-lg border border-slate-200 bg-white p-4"
      >
        <CustomerBox
          key={customerKey}
          customer={customer}
          phoneRef={phone}
          onChange={(next) => {
            edited();
            setCustomer(next);
            search.current?.focus();
          }}
        />
        {isManager && (
          <Field label="Pricebook">
            <Select
              value={pricebookId}
              onChange={(e) => {
                edited();
                setPricebookId(e.target.value);
              }}
            >
              <option value="">Automatic</option>
              {pricebooks.data?.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          </Field>
        )}
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-700">Payment (Alt+1 to Alt+4)</legend>
          <div className="grid grid-cols-2 gap-2">
            {MODES.map((m) => (
              <button
                key={m}
                type="button"
                aria-pressed={payment === m}
                disabled={m === "credit" && creditBlock !== null}
                onClick={() => {
                  edited();
                  setMode(m);
                }}
                className={`rounded-md border px-3 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${
                  payment === m
                    ? "border-teal-700 bg-teal-50 text-teal-900"
                    : "border-slate-300 hover:bg-slate-100"
                }`}
              >
                {PAYMENT_LABEL[m]}
              </button>
            ))}
          </div>
          {creditBlock && <p className="mt-1 text-xs text-slate-600">{creditBlock}</p>}
        </fieldset>
        {problem && <ErrorBox message={problem.message} />}
        <Button className="w-full !py-3 !text-base" disabled={!canSave} onClick={saveBill}>
          {save.isPending ? "Saving…" : "Save bill (F9)"}
        </Button>
      </section>
    </div>
  );
}
