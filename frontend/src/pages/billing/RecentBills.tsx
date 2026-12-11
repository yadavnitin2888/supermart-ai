import { type FormEvent, useState } from "react";

import { useApi, useWrite } from "../../api/hooks";
import type { Bill, BillRow, Page, PaymentMode } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import BillView from "../../components/BillView";
import {
  Badge,
  Button,
  Field,
  FormActions,
  Input,
  Modal,
  QueryState,
  Select,
  Table,
} from "../../components/ui";
import { dateTime, money, PAYMENT_LABEL } from "../../format";

const localToday = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD

function BillDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const { isManager } = useAuth();
  const bill = useApi<Bill>(`/sales/orders/${id}`);
  const cancel = useWrite();
  const [cancelling, setCancelling] = useState(false);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    cancel.mutate(
      { path: `/sales/orders/${id}/cancel`, body: Object.fromEntries(new FormData(event.currentTarget)) },
      { onSuccess: () => setCancelling(false) },
    );
  }
  return (
    <Modal title="Bill" onClose={onClose}>
      <QueryState query={bill}>
        {(data) => (
          <>
            <BillView bill={data} />
            {cancelling ? (
              <form onSubmit={submit} className="mt-4 space-y-3">
                <Field
                  label="Why is this bill cancelled?"
                  hint="Stock goes back to the counter and udhaar is reversed."
                >
                  <Input name="reason" required autoFocus />
                </Field>
                <FormActions
                  mutation={cancel}
                  onCancel={() => setCancelling(false)}
                  label="Cancel this bill"
                />
              </form>
            ) : (
              <div className="mt-4 flex justify-end gap-2">
                {isManager && data.status === "confirmed" && (
                  <Button variant="danger" onClick={() => setCancelling(true)}>
                    Cancel bill
                  </Button>
                )}
                <Button onClick={() => window.print()}>Print</Button>
              </div>
            )}
          </>
        )}
      </QueryState>
    </Modal>
  );
}

export default function RecentBills() {
  const [date, setDate] = useState(localToday);
  const [mode, setMode] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [openId, setOpenId] = useState<number | null>(null);
  const bills = useApi<Page<BillRow>>("/sales/orders", {
    date: date || undefined,
    payment_mode: mode || undefined,
    status: status || undefined,
    page,
    page_size: pageSize,
  });
  const filter = (set: (value: string) => void) => (event: { target: { value: string } }) => {
    set(event.target.value);
    setPage(1);
  };
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        <Input type="date" aria-label="Date" className="!w-44" value={date} onChange={filter(setDate)} />
        <Select aria-label="Payment mode" className="!w-40" value={mode} onChange={filter(setMode)}>
          <option value="">All payments</option>
          {(Object.keys(PAYMENT_LABEL) as PaymentMode[]).map((m) => (
            <option key={m} value={m}>
              {PAYMENT_LABEL[m]}
            </option>
          ))}
        </Select>
        <Select aria-label="Status" className="!w-40" value={status} onChange={filter(setStatus)}>
          <option value="">Any status</option>
          <option value="confirmed">Confirmed</option>
          <option value="cancelled">Cancelled</option>
        </Select>
      </div>
      <QueryState query={bills}>
        {(data) => (
          <>
            <Table
              rows={data.items}
              rowKey={(b) => b.id}
              empty="No bills for these filters."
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
                {
                  header: "Bill",
                  cell: (b) => (
                    <Button variant="link" onClick={() => setOpenId(b.id)}>
                      {b.bill_no}
                    </Button>
                  ),
                },
                { header: "When", cell: (b) => dateTime(b.created_at) },
                { header: "Customer", cell: (b) => b.customer_name ?? "Walk-in" },
                { header: "Items", align: "right", cell: (b) => b.item_count },
                { header: "Payment", cell: (b) => PAYMENT_LABEL[b.payment_mode] },
                { header: "Total", align: "right", cell: (b) => money(b.total_amount) },
                { header: "By", cell: (b) => b.created_by_name },
                {
                  header: "Status",
                  cell: (b) => b.status === "cancelled" && <Badge tone="bad">Cancelled</Badge>,
                },
              ]}
            />
          </>
        )}
      </QueryState>
      {openId !== null && <BillDialog id={openId} onClose={() => setOpenId(null)} />}
    </>
  );
}
