import { useEffect, useRef, type ReactNode } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Inbox,
  LoaderCircle,
  RefreshCw,
  X,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { errorText } from "../api";
import type { Page, Row } from "../types";

export function Button({
  children,
  variant = "primary",
  loading = false,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  loading?: boolean;
}) {
  return (
    <button
      type="button"
      {...props}
      className={`button ${variant} ${props.className || ""}`}
      disabled={loading || props.disabled}
    >
      {loading && <LoaderCircle size={16} className="spin" />}
      {children}
    </button>
  );
}
export function PageHeading({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="actions">{actions}</div>}
    </div>
  );
}
export function Panel({
  title,
  description,
  actions,
  children,
  className = "",
}: {
  title?: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {(title || actions) && (
        <div className="panel-heading">
          <div>
            {title && <h2>{title}</h2>}
            {description && <p>{description}</p>}
          </div>
          {actions && <div className="actions">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
export function ErrorNotice({
  error,
  onRetry,
}: {
  error?: unknown;
  onRetry?: () => void;
}) {
  if (!error) return null;
  return (
    <div role="alert" className="notice error">
      <AlertCircle size={19} />
      <div>
        <strong>We couldn’t complete that request</strong>
        <p className="preserve-lines">{errorText(error)}</p>
      </div>
      {onRetry && (
        <Button variant="ghost" onClick={onRetry}>
          <RefreshCw size={15} />
          Retry
        </Button>
      )}
    </div>
  );
}
export function Notice({
  children,
  success = false,
}: {
  children: ReactNode;
  success?: boolean;
}) {
  return (
    <div role="status" className={`notice ${success ? "success" : "info"}`}>
      {success ? <CheckCircle2 size={19} /> : <AlertCircle size={19} />}
      <div>{children}</div>
    </div>
  );
}
export function Loading({
  label = "Loading your workspace…",
}: {
  label?: string;
}) {
  return (
    <div className="loading" role="status">
      <LoaderCircle size={23} className="spin" />
      <span>{label}</span>
    </div>
  );
}
export function Empty({
  title = "No records yet",
  description,
  action,
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <Inbox size={25} />
      </span>
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}
export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "green" | "orange" | "red" | "blue";
}) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
export function Stat({
  label,
  value,
  detail,
  icon,
}: {
  label: string;
  value: ReactNode;
  detail?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="stat">
      <div>
        <span>{label}</span>
        <strong>{value ?? "—"}</strong>
        {detail && <small>{detail}</small>}
      </div>
      {icon && <span className="stat-icon">{icon}</span>}
    </div>
  );
}
export function Pagination({
  data,
  page,
  setPage,
}: {
  data?: Page;
  page: number;
  setPage: (value: number) => void;
}) {
  if (!data) return null;
  return (
    <div className="pagination">
      <span>
        {data.count
          ? `${(page - 1) * 50 + 1}–${Math.min(page * 50, data.count)} of ${data.count}`
          : "0 records"}
      </span>
      <div className="actions">
        <Button
          variant="secondary"
          disabled={!data.previous}
          onClick={() => setPage(page - 1)}
          aria-label="Previous page"
        >
          <ChevronLeft size={16} />
          Previous
        </Button>
        <span>Page {page}</span>
        <Button
          variant="secondary"
          disabled={!data.next}
          onClick={() => setPage(page + 1)}
        >
          Next
          <ChevronRight size={16} />
        </Button>
      </div>
    </div>
  );
}
export function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    const cancel = (event: Event) => {
      event.preventDefault();
      closeRef.current();
    };
    dialog.addEventListener("cancel", cancel);
    return () => {
      dialog.removeEventListener("cancel", cancel);
      dialog.close();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`dialog ${wide ? "wide" : ""}`}
      aria-label={title}
    >
      <header>
        <h2>{title}</h2>
        <button
          type="button"
          className="icon-button"
          onClick={onClose}
          aria-label="Close dialog"
        >
          <X size={21} />
        </button>
      </header>
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}
export function FieldLabel({
  label,
  required,
  hint,
  children,
  className = "",
}: {
  label: string;
  required?: boolean;
  hint?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`field ${className}`}>
      <span>
        {label}
        {required && <span className="required"> *</span>}
      </span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}
export function SelectOptions({
  rows,
  label = "name",
  empty = "Select an option",
}: {
  rows?: Row[];
  label?: string | ((row: Row) => string);
  empty?: string;
}) {
  return (
    <>
      <option value="">{empty}</option>
      {rows?.map((row) => (
        <option key={row.id} value={row.id}>
          {typeof label === "function" ? label(row) : row[label]}
        </option>
      ))}
    </>
  );
}
export function formatDate(value: unknown, time = false) {
  if (!value) return "—";
  const date = new Date(String(value));
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(time ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(date);
}
export function displayValue(value: unknown): string {
  if (value === null || value === undefined) return "Not reported";
  if (value === true) return "Yes";
  if (value === false) return "No";
  if (value === "") return "(empty text)";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}
