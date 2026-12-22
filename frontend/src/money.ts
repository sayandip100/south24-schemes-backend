import type { Field } from "./types";

type MoneyField = Pick<Field, "is_monetary" | "rupee_scale">;

// Move the decimal point as text: money must never pass through JS floats.
export function shiftDecimal(value: unknown, places: number): string | null {
  if (value === null || value === undefined || value === "") return null;
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(String(value));
  if (!match) return null;
  const fraction = match[3] || "";
  const digits = match[2] + fraction;
  const point = match[2].length + places;
  let whole: string, decimal: string;
  if (point <= 0) {
    whole = "0";
    decimal = "0".repeat(-point) + digits;
  } else if (point >= digits.length) {
    whole = digits + "0".repeat(point - digits.length);
    decimal = "";
  } else {
    whole = digits.slice(0, point);
    decimal = digits.slice(point);
  }
  whole = whole.replace(/^0+(?=\d)/, "");
  decimal = decimal.replace(/0+$/, "");
  const text = whole + (decimal ? "." + decimal : "");
  return (match[1] && text !== "0" ? "-" : "") + text;
}
export const rupeesToCrore = (value: unknown) => shiftDecimal(value, -7);
export function storedToRupees(field: MoneyField, value: unknown) {
  return field.is_monetary
    ? shiftDecimal(value, field.rupee_scale || 0)
    : value;
}
export function rupeesToStored(field: MoneyField, value: unknown) {
  return field.is_monetary
    ? (shiftDecimal(value, -(field.rupee_scale || 0)) ?? value)
    : value;
}
export function storedToCrore(
  field: MoneyField,
  value: unknown,
): string | null {
  return field.is_monetary
    ? shiftDecimal(value, (field.rupee_scale || 0) - 7)
    : null;
}
