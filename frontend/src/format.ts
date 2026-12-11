import type { PaymentMode } from "./api/types";

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const wholeRupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const compactRupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  notation: "compact",
  maximumFractionDigits: 1,
});

export const money = (value: number) => rupees.format(value);
export const moneyWhole = (value: number) => wholeRupees.format(value);
export const moneyCompact = (value: number) => compactRupees.format(value);
export const count = (value: number) => value.toLocaleString("en-IN");
export const dateTime = (value: string) =>
  new Date(value).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export const shortDay = (value: string) =>
  new Date(`${value}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export const PAYMENT_LABEL: Record<PaymentMode, string> = {
  cash: "Cash",
  upi: "UPI",
  card: "Card",
  credit: "Udhaar",
};
