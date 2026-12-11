import { type FormEvent, useState } from "react";

import { apiError } from "../api/client";
import { useApi, useWrite } from "../api/hooks";
import type { Category, Product } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import {
  Badge,
  Button,
  ErrorBox,
  Field,
  FormActions,
  Input,
  Modal,
  PageHeader,
  QueryState,
  Select,
  Table,
} from "../components/ui";
import { count, money } from "../format";

function ProductForm({
  product,
  categories,
  onClose,
}: {
  product: Product | null;
  categories: Category[];
  onClose: () => void;
}) {
  const save = useWrite();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name));
    save.mutate(
      {
        method: product ? "put" : "post",
        path: product ? `/products/${product.id}` : "/products",
        body: {
          name: text("name"),
          sku: text("sku"),
          category_id: Number(text("category_id")),
          brand: text("brand"),
          unit_size: text("unit_size"),
          cost_price: text("cost_price"),
          reorder_level: Number(text("reorder_level")),
          is_age_restricted: form.get("is_age_restricted") === "on",
        },
      },
      { onSuccess: onClose },
    );
  }
  return (
    <Modal title={product ? "Edit product" : "Add product"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Name" hint="Include the size, for example Coca-Cola 500ml">
          <Input name="name" required autoFocus defaultValue={product?.name} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="SKU">
            <Input name="sku" required defaultValue={product?.sku} />
          </Field>
          <Field label="Category">
            <Select name="category_id" required defaultValue={product?.category_id}>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Brand">
            <Input name="brand" defaultValue={product?.brand} />
          </Field>
          <Field label="Size">
            <Input name="unit_size" defaultValue={product?.unit_size} />
          </Field>
          <Field label="Cost price (₹)">
            <Input
              name="cost_price"
              type="number"
              min="0"
              step="0.01"
              required
              defaultValue={product?.cost_price}
            />
          </Field>
          <Field label="Reorder level">
            <Input
              name="reorder_level"
              type="number"
              min="0"
              required
              defaultValue={product?.reorder_level ?? 10}
            />
          </Field>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input name="is_age_restricted" type="checkbox" defaultChecked={product?.is_age_restricted} />
          Age restricted (liquor)
        </label>
        {!product && (
          <p className="text-sm text-slate-600">
            After saving, set a price in Pricebooks to sell it in a store.
          </p>
        )}
        <FormActions mutation={save} onCancel={onClose} />
      </form>
    </Modal>
  );
}

export default function Products() {
  const { isManager } = useAuth();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  const [deleting, setDeleting] = useState<Product | null>(null);
  const remove = useWrite();
  const categories = useApi<Category[]>("/categories");
  const products = useApi<Product[]>("/products", { q: search, category_id: category || undefined });
  return (
    <>
      <PageHeader title="Products">
        <Input
          aria-label="Search products"
          placeholder="Search name, SKU or brand"
          className="!w-60"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select
          aria-label="Category"
          className="!w-44"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        >
          <option value="">All categories</option>
          {categories.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
        {isManager && <Button onClick={() => setEditing("new")}>Add product</Button>}
      </PageHeader>
      <QueryState query={products}>
        {(rows) => (
          <Table
            rows={rows}
            rowKey={(p) => p.id}
            empty="No products match."
            pageSize={25}
            columns={[
              {
                header: "Product",
                cell: (p) => (
                  <>
                    {p.name} {p.is_age_restricted && <Badge tone="warn">Age restricted</Badge>}
                  </>
                ),
              },
              { header: "SKU", cell: (p) => p.sku },
              { header: "Category", cell: (p) => p.category },
              { header: "Brand", cell: (p) => p.brand, filter: "select", value: (p) => p.brand ?? "" },
              isManager && { header: "Cost price", align: "right", cell: (p) => money(p.cost_price ?? 0) },
              { header: "Reorder level", align: "right", cell: (p) => count(p.reorder_level) },
              isManager && {
                header: "Actions",
                align: "right",
                cell: (p) => (
                  <span className="space-x-3">
                    <Button variant="link" aria-label={`Edit ${p.name}`} onClick={() => setEditing(p)}>
                      Edit
                    </Button>
                    <Button variant="link" aria-label={`Delete ${p.name}`} onClick={() => setDeleting(p)}>
                      Delete
                    </Button>
                  </span>
                ),
              },
            ]}
          />
        )}
      </QueryState>
      {editing && categories.data && (
        <ProductForm
          product={editing === "new" ? null : editing}
          categories={categories.data}
          onClose={() => setEditing(null)}
        />
      )}
      {deleting && (
        <Modal title="Delete product" onClose={() => setDeleting(null)}>
          <p className="mb-4 text-sm">
            Delete <strong>{deleting.name}</strong> from every store? Old bills keep it.
          </p>
          {remove.error && <ErrorBox message={apiError(remove.error).message} />}
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Keep it
            </Button>
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() =>
                remove.mutate(
                  { method: "delete", path: `/products/${deleting.id}` },
                  { onSuccess: () => setDeleting(null) },
                )
              }
            >
              Delete
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}
