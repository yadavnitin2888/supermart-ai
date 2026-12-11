import { type FormEvent, useState } from "react";

import { useApi, useWrite } from "../api/hooks";
import type { User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import StoreChecklist from "../components/StoreChecklist";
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

function NewUser({ onClose }: { onClose: () => void }) {
  const save = useWrite();
  const [stores, setStores] = useState<number[]>([]);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.currentTarget));
    save.mutate({ path: "/users", body: { ...form, store_ids: stores } }, { onSuccess: onClose });
  }
  return (
    <Modal title="Add user" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Name">
          <Input name="name" required autoFocus />
        </Field>
        <Field label="Email">
          <Input name="email" type="email" required autoComplete="off" />
        </Field>
        <Field label="Password" hint="At least 8 characters">
          <Input name="password" type="password" required minLength={8} autoComplete="new-password" />
        </Field>
        <Field label="Role">
          <Select name="role" defaultValue="staff">
            <option value="staff">Staff (billing and stock)</option>
            <option value="admin">Admin (store manager)</option>
          </Select>
        </Field>
        <StoreChecklist selected={stores} onChange={setStores} />
        <FormActions mutation={save} onCancel={onClose} />
      </form>
    </Modal>
  );
}

function AssignStores({ user, onClose }: { user: User; onClose: () => void }) {
  const save = useWrite();
  const [stores, setStores] = useState(user.store_ids);
  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate(
      { method: "put", path: `/users/${user.id}/stores`, body: { store_ids: stores } },
      { onSuccess: onClose },
    );
  }
  return (
    <Modal title={`Stores for ${user.name}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <StoreChecklist selected={stores} onChange={setStores} />
        <FormActions mutation={save} onCancel={onClose} />
      </form>
    </Modal>
  );
}

export default function Users() {
  const { me, storeId } = useAuth();
  const [adding, setAdding] = useState(false);
  const [assigning, setAssigning] = useState<User | null>(null);
  const users = useApi<User[]>("/users");
  // Filtered here, not in the API: the Stores page needs the full list for its Team column.
  const worksInSelectedStore = (user: User) =>
    storeId === "all" || user.role === "owner" || user.store_ids.includes(Number(storeId));
  const names = (user: User) =>
    user.role === "owner"
      ? "All stores"
      : me?.stores
          .filter((s) => user.store_ids.includes(s.id))
          .map((s) => s.name)
          .join(", ") || "None";
  return (
    <>
      <PageHeader title="Users">
        <Button onClick={() => setAdding(true)}>Add user</Button>
      </PageHeader>
      <QueryState query={users}>
        {(rows) => (
          <Table
            rows={rows.filter(worksInSelectedStore)}
            rowKey={(u) => u.id}
            pageSize={25}
            columns={[
              { header: "Name", cell: (u) => u.name, filter: "text", value: (u) => u.name },
              { header: "Email", cell: (u) => u.email, filter: "text", value: (u) => u.email },
              { header: "Role", cell: (u) => u.role, filter: "select", value: (u) => u.role },
              { header: "Stores", cell: names, filter: "text", value: names },
              {
                header: "Actions",
                align: "right",
                cell: (u) =>
                  u.role !== "owner" && (
                    <Button
                      variant="link"
                      aria-label={`Stores for ${u.name}`}
                      onClick={() => setAssigning(u)}
                    >
                      Assign stores
                    </Button>
                  ),
              },
            ]}
          />
        )}
      </QueryState>
      {adding && <NewUser onClose={() => setAdding(false)} />}
      {assigning && <AssignStores user={assigning} onClose={() => setAssigning(null)} />}
    </>
  );
}
