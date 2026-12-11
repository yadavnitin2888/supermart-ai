import { type RefObject, useState } from "react";

import { apiError } from "../../api/client";
import { useApi } from "../../api/hooks";
import type { Account } from "../../api/types";
import { Badge, Button, Field, Input } from "../../components/ui";
import { money } from "../../format";

export type Customer =
  { kind: "walk-in" } | { kind: "known"; account: Account } | { kind: "new"; name: string; phone: string };

/** Last 10 digits once the number is complete, else "". */
function completePhone(value: string): string {
  const digits = value.replace(/\D/g, "");
  return digits.length >= 10 ? digits.slice(-10) : "";
}

export default function CustomerBox({
  customer,
  onChange,
  phoneRef,
}: {
  customer: Customer;
  onChange: (customer: Customer) => void;
  phoneRef: RefObject<HTMLInputElement>;
}) {
  const [typed, setTyped] = useState("");
  const [name, setName] = useState("");
  const phone = completePhone(typed);
  const lookup = useApi<Account>("/accounts/lookup", { phone }, phone !== "");
  // keepPreviousData can still hold the last customer, so compare the phone.
  const found = lookup.data?.phone === phone ? lookup.data : undefined;
  const missing = phone !== "" && !found && lookup.error && apiError(lookup.error).code === "not_found";

  function clear() {
    setTyped("");
    setName("");
    onChange({ kind: "walk-in" });
  }

  if (customer.kind !== "walk-in") {
    const account = customer.kind === "known" ? customer.account : null;
    return (
      <div className="rounded-md border border-slate-200 p-3 text-sm">
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="font-semibold">
              {account?.customer_name ?? (customer.kind === "new" && customer.name)}
            </p>
            <p className="text-slate-600">{account?.phone ?? (customer.kind === "new" && customer.phone)}</p>
          </div>
          <Button variant="link" onClick={clear}>
            Change
          </Button>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {account ? (
            <>
              <Badge>{account.type === "wholesale" ? "Wholesale" : "Retail"}</Badge>
              {account.status === 2 && <Badge tone="bad">Blocked</Badge>}
              <span>Udhaar: {money(account.balance)}</span>
            </>
          ) : (
            <Badge>New customer</Badge>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <Field label="Customer phone (F4)" hint="Leave empty for a walk-in customer">
        <Input
          ref={phoneRef}
          inputMode="tel"
          placeholder="10 digit number"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && found) onChange({ kind: "known", account: found });
          }}
        />
      </Field>
      {phone && lookup.isFetching && <p className="text-sm text-slate-500">Looking up…</p>}
      {found && (
        <Button
          variant="secondary"
          className="w-full"
          onClick={() => onChange({ kind: "known", account: found })}
        >
          Use {found.customer_name} (Enter)
        </Button>
      )}
      {missing && (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            onChange({ kind: "new", name: name.trim(), phone });
          }}
        >
          <Field label="New customer, name">
            <Input required pattern=".*\S.*" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Button type="submit" variant="secondary" className="w-full">
            Add {name.trim() || "customer"}
          </Button>
        </form>
      )}
      {lookup.error && phone && !missing && !found && (
        <p className="text-sm text-red-700">{apiError(lookup.error).message}</p>
      )}
      {typed && (
        <Button variant="link" onClick={clear}>
          Walk-in customer
        </Button>
      )}
    </div>
  );
}
