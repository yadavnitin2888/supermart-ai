import { type FormEvent, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { useApi, useWrite } from "../api/hooks";
import type { Location, Movement, Product, StockRow } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import {
  Badge,
  Button,
  Field,
  FormActions,
  Input,
  Modal,
  PageHeader,
  PickStore,
  QueryState,
  Select,
  Table,
} from "../components/ui";
import { count, dateTime } from "../format";

const REASONS = {
  purchase: "Purchase (stock in)",
  return: "Return (stock in)",
  transfer_in: "Transfer in",
  transfer_out: "Transfer out",
  damage: "Damage (stock out)",
  adjustment: "Adjustment (+ or −)",
};

function StockForm({
  productId,
  locations,
  onClose,
}: {
  productId: number | null;
  locations: Location[];
  onClose: () => void;
}) {
  const products = useApi<Product[]>("/products");
  const save = useWrite();
  const [reason, setReason] = useState("purchase");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    save.mutate(
      {
        path: "/inventory/movements",
        body: {
          product_id: Number(form.get("product_id")),
          location_id: Number(form.get("location_id")),
          quantity: Number(form.get("quantity")),
          reason,
          note: String(form.get("note")),
        },
      },
      { onSuccess: onClose },
    );
  }
  return (
    <Modal title="Add stock" onClose={onClose}>
      <QueryState query={products}>
        {(list) => (
          <form onSubmit={submit} className="space-y-4">
            <Field label="Product">
              <Select name="product_id" required defaultValue={productId ?? ""}>
                <option value="" disabled>
                  Choose a product
                </option>
                {list.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="Location">
                <Select name="location_id" required>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                      {l.is_sale_location ? " (counter)" : ""}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Reason">
                <Select value={reason} onChange={(e) => setReason(e.target.value)}>
                  {Object.entries(REASONS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <Field
              label="Quantity"
              hint={reason === "adjustment" ? "Use a minus sign to reduce stock, for example -3" : undefined}
            >
              <Input
                name="quantity"
                type="number"
                step="1"
                min={reason === "adjustment" ? undefined : 1}
                required
                autoFocus
              />
            </Field>
            <Field label="Note">
              <Input name="note" />
            </Field>
            <FormActions mutation={save} onCancel={onClose} />
          </form>
        )}
      </QueryState>
    </Modal>
  );
}

function History({ row, onClose }: { row: StockRow; onClose: () => void }) {
  const { store } = useAuth();
  const movements = useApi<Movement[]>("/inventory/movements", { product_id: row.product_id });
  return (
    <Modal title={`Stock history: ${row.name}`} onClose={onClose} wide>
      <QueryState query={movements}>
        {(rows) => (
          <Table
            rows={rows}
            rowKey={(m) => m.id}
            pageSize={10}
            columns={[
              { header: "When", cell: (m) => dateTime(m.created_at) },
              {
                header: "Change",
                align: "right",
                cell: (m) => (m.change_qty > 0 ? `+${m.change_qty}` : m.change_qty),
              },
              {
                header: "Reason",
                cell: (m) => m.reason.replace("_", " "),
                filter: "select",
                value: (m) => m.reason.replace("_", " "),
              },
              !store && {
                header: "Store",
                cell: (m) => m.store_name,
                filter: "select",
                value: (m) => m.store_name,
              },
              { header: "Location", cell: (m) => m.location, filter: "select", value: (m) => m.location },
              { header: "Note", cell: (m) => m.note },
              { header: "By", cell: (m) => m.created_by, filter: "select", value: (m) => m.created_by },
            ]}
          />
        )}
      </QueryState>
    </Modal>
  );
}

export default function Inventory() {
  const { store } = useAuth();
  const [params, setParams] = useSearchParams();
  const low = params.get("low") === "1";
  const [location, setLocation] = useState("");
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState<{ productId: number | null } | null>(null);
  const [history, setHistory] = useState<StockRow | null>(null);
  const locations = useApi<Location[]>("/inventory/locations");
  const stock = useApi<StockRow[]>("/inventory", { low_stock: low, location_id: location || undefined });
  const term = search.trim().toLowerCase();
  return (
    <>
      <PageHeader title={store ? `Inventory: ${store.name}` : "Inventory: all my stores"}>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={low}
            onChange={(e) => setParams(e.target.checked ? { low: "1" } : {})}
          />
          Low stock only
        </label>
        {store && (
          <Select
            aria-label="Location"
            className="!w-40"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          >
            <option value="">All locations</option>
            {locations.data?.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </Select>
        )}
        <Input
          aria-label="Search stock"
          placeholder="Search product"
          className="!w-52"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Button onClick={() => setAdding({ productId: null })}>Add stock</Button>
      </PageHeader>
      <QueryState query={stock}>
        {(rows) => (
          <Table
            rows={rows.filter((r) => r.name.toLowerCase().includes(term))}
            rowKey={(r) => `${r.store_id}-${r.product_id}`}
            empty={low ? "No low stock items." : "No products match."}
            pageSize={25}
            columns={[
              { header: "Product", cell: (r) => r.name },
              !store && {
                header: "Store",
                cell: (r) => r.store_name,
                filter: "select",
                value: (r) => r.store_name,
              },
              { header: "Category", cell: (r) => r.category, filter: "select", value: (r) => r.category },
              {
                header: "By location",
                filter: "text",
                value: (r) => r.locations.map((l) => l.name).join(" "),
                cell: (r) => (
                  <span className="text-slate-600">
                    {r.locations.map((l) => `${l.name}: ${count(l.quantity)}`).join(", ")}
                  </span>
                ),
              },
              { header: "Total", align: "right", cell: (r) => count(r.quantity) },
              { header: "Reorder level", align: "right", cell: (r) => count(r.reorder_level) },
              {
                header: "Status",
                filter: "select",
                value: (r) => (r.is_low_stock ? "Low" : "OK"),
                cell: (r) => (r.is_low_stock ? <Badge tone="bad">Low</Badge> : <Badge tone="good">OK</Badge>),
              },
              {
                header: "Actions",
                align: "right",
                cell: (r) => (
                  <span className="space-x-3">
                    <Button
                      variant="link"
                      aria-label={`Add stock of ${r.name}`}
                      onClick={() => setAdding({ productId: r.product_id })}
                    >
                      Add
                    </Button>
                    <Button variant="link" aria-label={`History of ${r.name}`} onClick={() => setHistory(r)}>
                      History
                    </Button>
                  </span>
                ),
              },
            ]}
          />
        )}
      </QueryState>
      {adding &&
        (store && locations.data ? (
          <StockForm
            productId={adding.productId}
            locations={locations.data}
            onClose={() => setAdding(null)}
          />
        ) : (
          <Modal title="Add stock" onClose={() => setAdding(null)}>
            <PickStore action="add stock to it" />
          </Modal>
        ))}
      {history && <History row={history} onClose={() => setHistory(null)} />}
    </>
  );
}
