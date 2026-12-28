import { useId } from "react";
import type { Field, Row } from "../types";
import { FieldLabel } from "./ui";
import { rupeesToCrore, rupeesToStored } from "../money";

export const basisLabel: Record<string, string> = {
  UNSPECIFIED: "Reporting basis not specified",
  PERIOD: "During the reporting period",
  CUMULATIVE: "Cumulative to date",
  SNAPSHOT: "Position as of the reporting date",
};
function repeatableColumns(field: Field): Field[] {
  return ((field.validation_rules.columns ?? []) as Field[]).map((column) => ({
    ...column,
    id: column.key,
    is_monetary: column.unit === "INR",
    rupee_scale: 0,
  }));
}

export function buildAnswers(fields: Field[], values: Row, patch = false) {
  const answers: { field_id: string; value: unknown }[] = [];
  for (const field of fields) {
    if (!Object.prototype.hasOwnProperty.call(values, field.id)) {
      if (!patch && field.required)
        throw new Error(`${field.label} is required.`);
      continue;
    }
    let value = values[field.id];
    if (field.data_type === "ROWS" && Array.isArray(value)) {
      if (!value.length) {
        if (field.required) throw new Error(`${field.label} is required.`);
        if (patch) answers.push({ field_id: field.id, value: null });
        continue;
      }
      const columns = repeatableColumns(field);
      const rows = value.map((row: Row) => Object.fromEntries(
        buildAnswers(columns, row).filter((answer) => answer.value !== "")
          .map((answer) => [answer.field_id, answer.value]),
      ));
      answers.push({ field_id: field.id, value: rows });
      continue;
    }
    if (
      value === undefined ||
      value === null ||
      (value === "" && field.data_type !== "TEXT")
    ) {
      if (field.required) throw new Error(`${field.label} is required.`);
      if (patch) answers.push({ field_id: field.id, value: null });
      continue;
    }
    if (field.data_type === "INTEGER") {
      value = rupeesToStored(field, value);
      if (
        !/^-?\d+$/.test(String(value)) ||
        !Number.isSafeInteger(Number(value))
      )
        throw new Error(
          `${field.label} must be a whole number within the supported precise input range.`,
        );
      value = Number(value);
    }
    if (field.data_type === "DECIMAL") {
      value = rupeesToStored(field, value);
      if (!/^-?(?:\d+)(?:\.\d+)?$/.test(String(value)))
        throw new Error(`${field.label} must be a decimal number.`);
      const decimals = String(value).split(".")[1]?.length || 0;
      if (decimals > (field.validation_rules.decimal_places ?? 4))
        throw new Error(`${field.label} has too many decimal places.`);
      value = String(value); // Never round decimal amounts through a JS float.
    }
    if (field.data_type === "BOOLEAN") {
      if (
        value !== true &&
        value !== false &&
        value !== "true" &&
        value !== "false"
      )
        throw new Error(`Choose Yes or No for ${field.label}.`);
      value = value === true || value === "true";
    }
    answers.push({ field_id: field.id, value });
  }
  return answers;
}
export function DynamicFields({
  fields,
  values,
  onChange,
  disabled = false,
}: {
  fields: Field[];
  values: Row;
  onChange: (id: string, value: unknown) => void;
  disabled?: boolean;
}) {
  const prefix = useId();
  return (
    <div className="form-grid dynamic-fields">
      {fields.map((field) => {
        const rules = field.validation_rules || {};
        const value = values[field.id];
        if (field.data_type === "ROWS") {
          const rows: Row[] = Array.isArray(value) ? value : [];
          const columns = repeatableColumns(field);
          const maximum = rules.max_rows ?? 100;
          return (
            <fieldset key={field.id} className="span-two" disabled={disabled}>
              <legend>{field.label}</legend>
              {rows.map((row, index) => (
                <fieldset key={index} className="span-two">
                  <legend>Row {index + 1}</legend>
                  <DynamicFields fields={columns} values={row} disabled={disabled}
                    onChange={(key, next) => onChange(field.id, rows.map((current, position) =>
                      position === index ? { ...current, [key]: next } : current))} />
                  <button type="button" disabled={disabled}
                    onClick={() => onChange(field.id, rows.filter((_, position) => position !== index))}>Remove row {index + 1}</button>
                </fieldset>
              ))}
              {rows.length < maximum && (
                <button type="button" disabled={disabled} onClick={() => onChange(field.id, [...rows, {}])}>
                  {maximum === 1 ? "Add values" : "Add row"}
                </button>
              )}
            </fieldset>
          );
        }
        const common = {
          disabled,
          required: field.required,
          id: `${prefix}-field-${field.id}`,
          "aria-describedby": `${prefix}-hint-${field.id}`,
        };
        let input;
        if (field.data_type === "BOOLEAN")
          input = (
            <select
              {...common}
              value={value === undefined || value === null ? "" : String(value)}
              onChange={(e) => onChange(field.id, e.target.value)}
            >
              <option value="">Choose an option</option>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </select>
          );
        else if (field.data_type === "SELECT")
          input = (
            <select
              {...common}
              value={value ?? ""}
              onChange={(e) => onChange(field.id, e.target.value)}
            >
              <option value="">Select an option</option>
              {field.options.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          );
        else if (field.data_type === "TEXT")
          input = (
            <textarea
              {...common}
              rows={3}
              value={value ?? ""}
              minLength={rules.min_length}
              maxLength={rules.max_length}
              onChange={(e) => onChange(field.id, e.target.value)}
            />
          );
        else if (field.data_type === "DECIMAL")
          input = (
            <input
              {...common}
              type="text"
              inputMode="decimal"
              value={value ?? ""}
              placeholder={field.is_monetary ? "Amount in rupees" : "0.00"}
              onChange={(e) => onChange(field.id, e.target.value)}
            />
          );
        else
          input = (
            <input
              {...common}
              type={field.data_type === "DATE" ? "date" : "number"}
              step={field.data_type === "INTEGER" ? "1" : undefined}
              min={rules.min_date ?? rules.min}
              max={rules.max_date ?? rules.max}
              value={value ?? ""}
              onChange={(e) => onChange(field.id, e.target.value)}
            />
          );
        return (
          <FieldLabel
            key={field.id}
            label={field.is_monetary ? `${field.label} (₹)` : field.label}
            required={field.required}
            className={field.data_type === "TEXT" ? "span-two" : ""}
          >
            {input}
            {field.is_monetary && (
              <output
                htmlFor={`${prefix}-field-${field.id}`}
                aria-live="polite"
                className="money-conversion"
              >
                {rupeesToCrore(value) !== null
                  ? `₹${rupeesToCrore(value)} crore`
                  : "Enter rupees to see the crore equivalent"}
              </output>
            )}
            <small id={`${prefix}-hint-${field.id}`}>
              {[
                field.is_monetary
                  ? "Enter amount in rupees · 1 crore = ₹1,00,00,000"
                  : field.unit,
                basisLabel[field.measurement_basis],
                field.help_text,
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </FieldLabel>
        );
      })}
    </div>
  );
}
