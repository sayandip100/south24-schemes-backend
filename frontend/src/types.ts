export type Row = Record<string, any>;
export interface Envelope<T> {
  status_code: number;
  message: string;
  data: T;
}
export interface Page<T = Row> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
export interface Assignment {
  unit_id: string;
  unit_name: string;
  department_id: string;
  department_name: string;
  module: "SCHEMES" | "MAJOR_WORKS";
}
export interface User {
  id: string;
  username: string;
  role: "ADMIN" | "USER";
  must_change_password: boolean;
  session_idle_timeout_seconds?: number;
  assignments: Assignment[];
}
export type DataType =
  | "INTEGER"
  | "DECIMAL"
  | "TEXT"
  | "DATE"
  | "SELECT"
  | "BOOLEAN"
  | "ROWS";
export interface Field {
  is_monetary?: boolean;
  input_unit?: string;
  display_unit?: string;
  rupee_scale?: number;
  id: string;
  key: string;
  label: string;
  data_type: DataType;
  unit: string;
  required: boolean;
  display_order: number;
  help_text: string;
  options: { value: string; label: string }[];
  validation_rules: Row;
  measurement_basis: string;
}
export interface FormDefinition {
  template_id: string;
  name: string;
  kind: "SCHEME" | "MAJOR_WORKS";
  scheme_id: string | null;
  form_version_id: string;
  version_number: number;
  status: string;
  can_create_entries: boolean;
  fields: Field[];
}
export interface Period {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  is_open: boolean;
}
export interface Entry extends Row {
  id: string;
  unit_id: string;
  scheme_id: string | null;
  project_id: string | null;
  period_id: string;
  form_version_id: string;
  as_of_date: string;
  revision: number;
  values: { field_id: string; key: string; value: unknown }[];
  form?: FormDefinition;
}
