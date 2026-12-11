import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { useApi, useWrite } from "../api/hooks";
import type { Store, User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { STORE_TYPE_LABEL } from "../components/Layout";
import {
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

function StoreForm({ store, onClose }: { store: Store | null; onClose: () => void }) {
  const { refreshMe } = useAuth();
  const save = useWrite();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(
      {
        method: store ? "put" : "post",
        path: store ? `/stores/${store.id}` : "/stores",
        body: Object.fromEntries(new FormData(event.currentTarget)),
      },
      {
        onSuccess: async () => {
          await refreshMe();
          onClose();
        },
      },
    );
  }
  return (
    <Modal title={store ? "Edit store" : "Add store"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Name">
          <Input name="name" required autoFocus defaultValue={store?.name} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Type">
            <Select name="store_type" defaultValue={store?.store_type ?? "general"}>
              {Object.entries(STORE_TYPE_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="City">
            <Input name="city" required defaultValue={store?.city} />
          </Field>
        </div>
        {!store && (
          <p className="text-sm text-slate-600">
            The store starts with three empty pricebooks and two stock locations. Set prices to start billing.
          </p>
        )}
        <FormActions mutation={save} onCancel={onClose} />
      </form>
    </Modal>
  );
}

export default function Stores() {
  const [editing, setEditing] = useState<Store | "new" | null>(null);
  const stores = useApi<Store[]>("/stores");
  const users = useApi<User[]>("/users");
  const people = (store: Store) =>
    users.data?.filter((u) => u.store_ids.includes(store.id)).map((u) => `${u.name} (${u.role})`) ?? [];
  return (
    <>
      <PageHeader title="Stores">
        <Link to="/users" className="text-sm font-medium text-teal-700 hover:underline">
          Assign users
        </Link>
        <Button onClick={() => setEditing("new")}>Add store</Button>
      </PageHeader>
      <QueryState query={stores}>
        {(rows) => (
          <Table
            rows={rows}
            rowKey={(s) => s.id}
            pageSize={25}
            columns={[
              { header: "Store", cell: (s) => s.name, filter: "text", value: (s) => s.name },
              {
                header: "Type",
                cell: (s) => STORE_TYPE_LABEL[s.store_type],
                filter: "select",
                value: (s) => STORE_TYPE_LABEL[s.store_type],
              },
              { header: "City", cell: (s) => s.city, filter: "select", value: (s) => s.city ?? "" },
              { header: "Team", cell: (s) => people(s).join(", ") || "Only you" },
              {
                header: "Actions",
                align: "right",
                cell: (s) => (
                  <Button variant="link" aria-label={`Edit ${s.name}`} onClick={() => setEditing(s)}>
                    Edit
                  </Button>
                ),
              },
            ]}
          />
        )}
      </QueryState>
      {editing && <StoreForm store={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </>
  );
}
