import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useApi } from "../api/hooks";
import type { StockRow, Summary } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import KpiCard from "../components/KpiCard";
import { PageHeader, QueryState, Table } from "../components/ui";
import { count, moneyCompact, moneyWhole, PAYMENT_LABEL, shortDay } from "../format";

// Every chart here shows one measure, so one hue is enough.
const HUE = "#0f766e";
const AXIS = { fontSize: 12, fill: "#475569" };
const GRID = "#e2e8f0";

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 text-sm font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** Horizontal bars with the value written at the end, largest first. */
function RankedBars({
  data,
  label,
  format,
}: {
  data: { name: string; value: number }[];
  label: string;
  format: (value: number) => string;
}) {
  return (
    <ResponsiveContainer width="100%" height={data.length * 44 + 8}>
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 64, top: 0, bottom: 0 }}>
        <XAxis type="number" hide domain={[0, "dataMax"]} />
        <YAxis
          type="category"
          dataKey="name"
          width={150}
          tick={AXIS}
          tickLine={false}
          axisLine={{ stroke: GRID }}
        />
        <Tooltip formatter={(value) => [format(Number(value)), label]} cursor={{ fill: "#f1f5f9" }} />
        <Bar dataKey="value" fill={HUE} barSize={18} radius={[0, 4, 4, 0]} isAnimationActive={false}>
          <LabelList
            dataKey="value"
            position="right"
            formatter={(v) => format(Number(v))}
            style={{ fontSize: 12, fill: "#0f172a" }}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function PaymentSplit({ today }: { today: Summary["today"] }) {
  if (today.payment_split.length === 0) return <p className="text-sm text-slate-500">No bills yet today.</p>;
  return (
    <ul className="space-y-3">
      {today.payment_split.map((p) => (
        <li key={p.payment_mode} className="text-sm">
          <div className="flex justify-between">
            <span>
              {PAYMENT_LABEL[p.payment_mode]}{" "}
              <span className="text-slate-500">
                {p.bills} {p.bills === 1 ? "bill" : "bills"}
              </span>
            </span>
            <span className="tabular-nums">{moneyWhole(p.amount)}</span>
          </div>
          <div className="mt-1 h-2 rounded bg-slate-100">
            <div
              className="h-2 rounded bg-teal-700"
              style={{ width: `${(p.amount / today.revenue) * 100}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function Dashboard() {
  const { store } = useAuth();
  const summary = useApi<Summary>("/sales/summary", { days: 30 });
  const lowStock = useApi<StockRow[]>("/inventory", { low_stock: true });
  return (
    <>
      <PageHeader title={store ? `Dashboard: ${store.name}` : "Dashboard: all my stores"} />
      <QueryState query={summary}>
        {(s) => (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
              <KpiCard
                label="Today's sales"
                value={moneyWhole(s.today.revenue)}
                note={`${s.today.orders} bills`}
              />
              <KpiCard label="Revenue, 30 days" value={moneyWhole(s.revenue)} />
              <KpiCard label="Bills, 30 days" value={count(s.orders)} />
              <KpiCard label="Average bill" value={moneyWhole(s.avg_order_value)} />
              <KpiCard label="Low stock items" value={count(s.low_stock_count)} />
            </div>
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <Card title="Revenue by day, last 30 days">
                  <ResponsiveContainer width="100%" height={240}>
                    <LineChart data={s.by_day} margin={{ left: 0, right: 12, top: 8, bottom: 0 }}>
                      <CartesianGrid stroke={GRID} vertical={false} />
                      <XAxis
                        dataKey="day"
                        tickFormatter={shortDay}
                        tick={AXIS}
                        tickLine={false}
                        minTickGap={40}
                        axisLine={{ stroke: GRID }}
                      />
                      <YAxis
                        tickFormatter={moneyCompact}
                        tick={AXIS}
                        tickLine={false}
                        axisLine={false}
                        width={64}
                      />
                      <Tooltip
                        labelFormatter={(day) => shortDay(String(day))}
                        formatter={(value) => [moneyWhole(Number(value)), "Revenue"]}
                      />
                      <Line
                        dataKey="revenue"
                        stroke={HUE}
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 5 }}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </Card>
              </div>
              <Card title="Today by payment mode">
                <PaymentSplit today={s.today} />
              </Card>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {s.by_store.length > 0 && (
                <Card title="Revenue by store, last 30 days">
                  <RankedBars
                    data={s.by_store.map((r) => ({ name: r.store_name, value: r.revenue }))}
                    label="Revenue"
                    format={moneyWhole}
                  />
                </Card>
              )}
              <Card title="Top 5 products by quantity, last 30 days">
                <RankedBars
                  data={s.top_products.map((p) => ({ name: p.name, value: p.quantity }))}
                  label="Units sold"
                  format={count}
                />
              </Card>
            </div>
          </div>
        )}
      </QueryState>
      <div className="mt-6 mb-2 flex items-center justify-between">
        <h2 className="font-semibold">Low stock</h2>
        <Link to="/inventory?low=1" className="text-sm font-medium text-teal-700 hover:underline">
          Open in Inventory
        </Link>
      </div>
      <QueryState query={lowStock}>
        {(rows) => (
          <Table
            rows={rows}
            rowKey={(r) => `${r.store_id}-${r.product_id}`}
            empty="No low stock items."
            pageSize={10}
            columns={[
              { header: "Product", cell: (r) => r.name },
              !store && {
                header: "Store",
                cell: (r) => r.store_name,
                filter: "select",
                value: (r) => r.store_name,
              },
              { header: "In stock", align: "right", cell: (r) => count(r.quantity) },
              { header: "Reorder level", align: "right", cell: (r) => count(r.reorder_level) },
            ]}
          />
        )}
      </QueryState>
    </>
  );
}
