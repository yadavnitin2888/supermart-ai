import type { Bill } from "../api/types";
import { dateTime, money, PAYMENT_LABEL } from "../format";

/** The printable bill. index.css prints only this element, on 80 mm paper. */
export default function BillView({ bill }: { bill: Bill }) {
  return (
    <article className="receipt mx-auto w-full max-w-sm rounded-md border border-slate-300 bg-white p-4 text-sm">
      <header className="border-b border-dashed border-slate-400 pb-2 text-center">
        <h2 className="text-base font-bold">{bill.store_name}</h2>
        <p>{bill.store_city}</p>
      </header>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 border-b border-dashed border-slate-400 py-2">
        <dt>Bill no</dt>
        <dd className="text-right font-semibold">{bill.bill_no}</dd>
        <dt>Date</dt>
        <dd className="text-right">{dateTime(bill.created_at)}</dd>
        <dt>Customer</dt>
        <dd className="text-right">
          {bill.customer_name ? `${bill.customer_name} (${bill.customer_phone})` : "Walk-in"}
        </dd>
        <dt>Billed by</dt>
        <dd className="text-right">{bill.created_by_name}</dd>
      </dl>
      {bill.status === "cancelled" && (
        <p className="py-2 text-center font-bold">CANCELLED: {bill.cancel_reason}</p>
      )}
      <table className="my-2 w-full tabular-nums">
        <thead>
          <tr className="text-left">
            <th className="font-medium">Item</th>
            <th className="text-right font-medium">Qty × Rate</th>
            <th className="text-right font-medium">Amount</th>
          </tr>
        </thead>
        <tbody>
          {bill.items.map((item) => (
            <tr key={item.product_id} className="align-top">
              <td className="pr-2">{item.name}</td>
              <td className="text-right whitespace-nowrap">
                {item.quantity} × {item.unit_price}
              </td>
              <td className="pl-2 text-right">{item.line_total.toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex justify-between border-t border-dashed border-slate-400 pt-2 text-base font-bold">
        <span>Total</span>
        <span>{money(bill.total_amount)}</span>
      </div>
      <p className="mt-1 text-right">Paid by: {PAYMENT_LABEL[bill.payment_mode]}</p>
    </article>
  );
}
