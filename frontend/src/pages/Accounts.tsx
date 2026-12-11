import { type FormEvent, useState } from "react";

import { useApi, useWrite } from "../api/hooks";
import type { Account, BillRow, Page } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import {
  Badge,
  Button,
  Field,
  FormActions,
  Input,
  Modal,
  PageHeader,
  QueryState,
  Select,
  Table,
} from "../components/ui";
import { dateTime, money, PAYMENT_LABEL } from "../format";

function AccountForm({ account, onClose }: { account: Account | null; onClose: () => void }) {
  const { me, store } = useAuth();
  const save = useWrite();
  const home = account ? account.home_store_id : (store?.id ?? null);
  const homeIsHidden = home !== null && !me?.stores.some((s) => s.id === home);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    save.mutate(
      {
        method: account ? "put" : "post",
        path: account ? `/accounts/${account.id}` : "/accounts",
        body: {
          customer_name: form.get("customer_name"),
          phone: form.get("phone"),
          type: form.get("type"),
          status: Number(form.get("status")),
          home_store_id: form.get("home_store_id") ? Number(form.get("home_store_id")) : null,
        },
      },
      { onSuccess: onClose },
    );
  }
  return (
    <Modal title={account ? "Edit customer" : "Add customer"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Name">
          <Input name="customer_name" required autoFocus defaultValue={account?.customer_name} />
        </Field>
        <Field label="Phone">
          <Input name="phone" type="tel" required defaultValue={account?.phone} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Type" hint="Wholesale customers get wholesale prices">
            <Select name="type" defaultValue={account?.type ?? "retail"}>
              <option value="retail">Retail</option>
              <option value="wholesale">Wholesale</option>
            </Select>
          </Field>
          <Field label="Status" hint="Blocked customers cannot buy on udhaar">
            <Select name="status" defaultValue={account?.status ?? 1}>
              <option value={1}>Active</option>
              <option value={2}>Blocked</option>
            </Select>
          </Field>
        </div>
        <Field label="Home store">
          <Select name="home_store_id" defaultValue={home ?? ""}>
            <option value="">None</option>
            {homeIsHidden && <option value={home}>Another store</option>}
            {me?.stores.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
        </Field>
        <FormActions mutation={save} onCancel={onClose} />
      </form>
    </Modal>
  );
}

function Purchases({ account, onClose }: { account: Account; onClose: () => void }) {
  const { me, store } = useAuth();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const bills = useApi<Page<BillRow>>("/sales/orders", { account_id: account.id, page, page_size: pageSize });
  return (
    <Modal title={account.customer_name} onClose={onClose} wide>
      <p className="mb-3 text-sm">
        Udhaar balance: <strong>{money(account.balance)}</strong>
      </p>
      <p className="mb-2 text-sm text-slate-600">
        Bills in {store ? store.name : "all your stores"}
        {me?.role === "staff" && " (your own bills and today's bills)"}
      </p>
      <QueryState query={bills}>
        {(data) => (
          <>
            <Table
              rows={data.items}
              rowKey={(b) => b.id}
              empty="No bills yet."
              server={{
                page,
                pageSize,
                total: data.total,
                onPage: setPage,
                onPageSize: (size) => {
                  setPageSize(size);
                  setPage(1);
                },
              }}
              columns={[
                { header: "Bill", cell: (b) => b.bill_no },
                { header: "When", cell: (b) => dateTime(b.created_at) },
                !store && { header: "Store", cell: (b) => b.store_name },
                { header: "Items", align: "right", cell: (b) => b.item_count },
                { header: "Payment", cell: (b) => PAYMENT_LABEL[b.payment_mode] },
                { header: "Total", align: "right", cell: (b) => money(b.total_amount) },
                {
                  header: "Status",
                  cell: (b) => b.status === "cancelled" && <Badge tone="bad">Cancelled</Badge>,
                },
              ]}
            />
          </>
        )}
      </QueryState>
    </Modal>
  );
}

export default function Accounts() {
  const { isManager } = useAuth();
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [editing, setEditing] = useState<Account | "new" | null>(null);
  const [viewing, setViewing] = useState<Account | null>(null);
  const accounts = useApi<Account[]>("/accounts", {
    q: search,
    type: type || undefined,
    status: status || undefined,
  });
  return (
    <>
      <PageHeader title="Customers">
        <Input
          aria-label="Search customers"
          placeholder="Search name or phone"
          className="!w-52"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select aria-label="Type" className="!w-36" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option>
          <option value="retail">Retail</option>
          <option value="wholesale">Wholesale</option>
        </Select>
        <Select
          aria-label="Status"
          className="!w-36"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">Any status</option>
          <option value="1">Active</option>
          <option value="2">Blocked</option>
        </Select>
        {isManager && <Button onClick={() => setEditing("new")}>Add customer</Button>}
      </PageHeader>
      <QueryState query={accounts}>
        {(rows) => (
          <Table
            rows={rows}
            rowKey={(a) => a.id}
            empty="No customers match."
            pageSize={25}
            columns={[
              { header: "Name", cell: (a) => a.customer_name },
              { header: "Phone", cell: (a) => a.phone },
              { header: "Type", cell: (a) => (a.type === "wholesale" ? "Wholesale" : "Retail") },
              {
                header: "Status",
                cell: (a) =>
                  a.status === 1 ? <Badge tone="good">Active</Badge> : <Badge tone="bad">Blocked</Badge>,
              },
              { header: "Udhaar", align: "right", cell: (a) => money(a.balance) },
              {
                header: "Actions",
                align: "right",
                cell: (a) => (
                  <span className="space-x-3">
                    <Button
                      variant="link"
                      aria-label={`Purchases of ${a.customer_name}`}
                      onClick={() => setViewing(a)}
                    >
                      Purchases
                    </Button>
                    {isManager && (
                      <Button
                        variant="link"
                        aria-label={`Edit ${a.customer_name}`}
                        onClick={() => setEditing(a)}
                      >
                        Edit
                      </Button>
                    )}
                  </span>
                ),
              },
            ]}
          />
        )}
      </QueryState>
      {editing && (
        <AccountForm account={editing === "new" ? null : editing} onClose={() => setEditing(null)} />
      )}
      {viewing && <Purchases account={viewing} onClose={() => setViewing(null)} />}
    </>
  );
}
