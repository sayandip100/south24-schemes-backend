import { useMemo, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Check,
  Copy,
  KeyRound,
  Pencil,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { allRows, api, queryString } from "../api";
import {
  Badge,
  Button,
  Empty,
  ErrorNotice,
  FieldLabel,
  formatDate,
  Loading,
  Modal,
  Notice,
  PageHeading,
  Pagination,
  Panel,
  SelectOptions,
} from "../components/ui";
import type { Page, Row } from "../types";

type Resource =
  | "departments"
  | "units"
  | "accounts"
  | "assignments"
  | "periods";
type Input = {
  key: string;
  label: string;
  type?: string;
  required?: boolean;
  maxLength?: number;
  options?: { value: string; label: string }[];
  source?: "departments" | "units" | "accounts";
};
type Config = {
  title: string;
  singular: string;
  endpoint: string;
  description: string;
  fields: Input[];
  columns: { key: string; label: string }[];
  search?: boolean;
};
const configs: Record<Resource, Config> = {
  departments: {
    title: "Departments",
    singular: "department",
    endpoint: "/api/admin/departments/",
    description:
      "Manage department identities and their reporting availability.",
    search: true,
    fields: [
      { key: "code", label: "Department code", required: true, maxLength: 30 },
      { key: "name", label: "Department name", required: true, maxLength: 255 },
      { key: "is_active", label: "Active department", type: "checkbox" },
    ],
    columns: [
      { key: "name", label: "Department" },
      { key: "code", label: "Code" },
      { key: "unit_count", label: "Units" },
      { key: "scheme_count", label: "Schemes" },
      { key: "is_active", label: "Status" },
    ],
  },
  units: {
    title: "Reporting units",
    singular: "reporting unit",
    endpoint: "/api/admin/units/",
    description: "Organize department offices and Major Works reporting units.",
    search: true,
    fields: [
      {
        key: "department_id",
        label: "Department",
        type: "select",
        source: "departments",
        required: true,
      },
      { key: "code", label: "Unit code", required: true, maxLength: 50 },
      { key: "name", label: "Unit name", required: true, maxLength: 255 },
      { key: "is_active", label: "Active reporting unit", type: "checkbox" },
    ],
    columns: [
      { key: "name", label: "Reporting unit" },
      { key: "code", label: "Code" },
      { key: "department_name", label: "Department" },
      { key: "is_active", label: "Status" },
    ],
  },
  accounts: {
    title: "User accounts",
    singular: "account",
    endpoint: "/api/admin/accounts/",
    description:
      "Create a username, issue a temporary password, and assign the correct reporting workspace.",
    search: true,
    fields: [
      {
        key: "username",
        label: "Username / official ID",
        required: true,
        maxLength: 150,
      },
      {
        key: "role",
        label: "Account role",
        type: "select",
        required: true,
        options: [
          { value: "USER", label: "Data-entry user" },
          { value: "ADMIN", label: "Application admin" },
        ],
      },
      { key: "first_name", label: "First name", maxLength: 150 },
      { key: "last_name", label: "Last name", maxLength: 150 },
      { key: "email", label: "Email address", type: "email", maxLength: 254 },
      { key: "is_active", label: "Active account", type: "checkbox" },
    ],
    columns: [
      { key: "username", label: "Username" },
      { key: "full_name", label: "Name" },
      { key: "role", label: "Role" },
      { key: "assignment_summary", label: "Assigned workspace" },
      { key: "is_active", label: "Status" },
    ],
  },
  assignments: {
    title: "Assignments",
    singular: "assignment",
    endpoint: "/api/admin/assignments/",
    description:
      "Link a data-entry account to its unit and Schemes or Major Works module.",
    search: true,
    fields: [
      {
        key: "user_id",
        label: "Data-entry account",
        type: "select",
        source: "accounts",
        required: true,
      },
      {
        key: "unit_id",
        label: "Reporting unit",
        type: "select",
        source: "units",
        required: true,
      },
      {
        key: "module",
        label: "Module",
        type: "select",
        required: true,
        options: [
          { value: "SCHEMES", label: "Schemes" },
          { value: "MAJOR_WORKS", label: "Major Works" },
        ],
      },
    ],
    columns: [
      { key: "username", label: "Username" },
      { key: "department_name", label: "Department" },
      { key: "unit_name", label: "Unit" },
      { key: "module", label: "Module" },
      { key: "is_effective", label: "Effective access" },
    ],
  },
  periods: {
    title: "Reporting periods",
    singular: "reporting period",
    endpoint: "/api/admin/reporting-periods/",
    description:
      "Define reporting dates and control when users can create or update entries.",
    fields: [
      { key: "name", label: "Period name", required: true, maxLength: 100 },
      { key: "start_date", label: "Start date", type: "date", required: true },
      { key: "end_date", label: "End date", type: "date", required: true },
      { key: "is_open", label: "Open for data entry", type: "checkbox" },
    ],
    columns: [
      { key: "name", label: "Period" },
      { key: "start_date", label: "Start date" },
      { key: "end_date", label: "End date" },
      { key: "is_open", label: "Entry window" },
    ],
  },
};

export function ManagementPage({ resource }: { resource: Resource }) {
  const config = configs[resource];
  const cache = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [active, setActive] = useState("");
  const [role, setRole] = useState("");
  const [module, setModule] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [editing, setEditing] = useState<Row | null | undefined>();
  const [values, setValues] = useState<Row>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [formError, setFormError] = useState<unknown>();
  const [success, setSuccess] = useState("");
  const [remove, setRemove] = useState<Row | null>(null);
  const [reset, setReset] = useState<Row | null>(null);
  const [generated, setGenerated] = useState<Row | null>(null);
  const [copied, setCopied] = useState(false);
  const [generate, setGenerate] = useState(true);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [assignmentModule, setAssignmentModule] = useState("");
  const [assignmentDepartment, setAssignmentDepartment] = useState("");
  const [assignmentUnit, setAssignmentUnit] = useState("");
  const filters = {
    ...(resource === "periods" ? {} : { page, q }),
    ...(["departments", "units", "accounts"].includes(resource)
      ? { is_active: active }
      : {}),
    ...(resource === "accounts" ? { role } : {}),
    ...(resource === "assignments" ? { module } : {}),
    ...(resource === "units" ? { department_id: departmentFilter } : {}),
  };
  const list = useQuery({
    queryKey: ["manage", resource, filters],
    queryFn: ({ signal }) =>
      api<Page | Row[]>(config.endpoint + queryString(filters), { signal }),
  });
  const needsDepartments = resource === "units" || resource === "accounts";
  const departments = useQuery({
    queryKey: ["department-options"],
    enabled: needsDepartments,
    queryFn: ({ signal }) =>
      allRows("/api/admin/departments/?is_active=true", signal),
  });
  const units = useQuery({
    queryKey: ["unit-options"],
    enabled: resource === "accounts" || resource === "assignments",
    queryFn: ({ signal }) =>
      allRows("/api/admin/units/?is_active=true", signal),
  });
  const accounts = useQuery({
    queryKey: ["account-options"],
    enabled: resource === "assignments",
    queryFn: ({ signal }) =>
      allRows("/api/admin/accounts/?role=USER&is_active=true", signal),
  });
  const data: Page | undefined = list.data
    ? Array.isArray(list.data)
      ? {
          count: list.data.length,
          next: null,
          previous: null,
          results: list.data,
        }
      : list.data
    : undefined;
  const assignmentUnits = units.data?.filter(
    (unit) =>
      unit.department_is_active !== false &&
      (!assignmentDepartment || unit.department_id === assignmentDepartment),
  );
  const optionSources = useMemo(
    () => ({
      departments: departments.data || [],
      units: units.data || [],
      accounts: accounts.data || [],
    }),
    [departments.data, units.data, accounts.data],
  );
  function clearSensitive() {
    setPassword("");
    setConfirm("");
    setGenerated(null);
    setCopied(false);
  }
  function create() {
    clearSensitive();
    setEditing(null);
    setValues({
      is_active: true,
      is_open: true,
      role: "USER",
      module: "SCHEMES",
    });
    setFormError(undefined);
    setGenerate(true);
    setAssignmentModule("");
    setAssignmentDepartment("");
    setAssignmentUnit("");
  }
  async function edit(row: Row) {
    setError(undefined);
    try {
      const fresh =
        resource === "periods"
          ? row
          : await api<Row>(`${config.endpoint}${row.id}/`);
      setEditing(fresh);
      setValues(
        Object.fromEntries(
          config.fields.map((field) => [
            field.key,
            fresh[field.key] ?? (field.type === "checkbox" ? false : ""),
          ]),
        ),
      );
      setFormError(undefined);
      clearSensitive();
    } catch (error) {
      setError(error);
    }
  }
  async function refresh() {
    await cache.invalidateQueries();
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(undefined);
    try {
      let body: Row = Object.fromEntries(
        config.fields.map((field) => [
          field.key,
          values[field.key] ?? (field.type === "checkbox" ? false : ""),
        ]),
      );
      if (resource === "periods" && editing) body = { is_open: values.is_open };
      if (resource === "accounts" && !editing) {
        if (!generate) {
          if (password !== confirm)
            throw new Error("The temporary passwords do not match.");
          body.password = password;
        }
        if (assignmentModule && values.role === "USER") {
          body.assignment = {
            module: assignmentModule,
            ...(assignmentDepartment
              ? { department_id: assignmentDepartment }
              : {}),
            ...(assignmentUnit ? { unit_id: assignmentUnit } : {}),
          };
        }
      }
      const result = await api<Row>(
        editing ? `${config.endpoint}${editing.id}/` : config.endpoint,
        { method: editing ? "PATCH" : "POST", body },
      );
      setEditing(undefined);
      setPassword("");
      setConfirm("");
      setSuccess(
        `${config.singular[0].toUpperCase() + config.singular.slice(1)} ${editing ? "updated" : "created"} successfully.`,
      );
      if (result.temporary_password) {
        setGenerated({
          username: result.account.username,
          password: result.temporary_password,
        });
        setCopied(false);
      }
      await refresh();
    } catch (error) {
      setFormError(error);
    } finally {
      setBusy(false);
    }
  }
  async function deleteRecord() {
    if (!remove) return;
    setBusy(true);
    setError(undefined);
    try {
      await api(`${config.endpoint}${remove.id}/`, { method: "DELETE" });
      setRemove(null);
      setSuccess(
        resource === "assignments"
          ? "Assignment revoked successfully."
          : `${config.singular} deactivated successfully.`,
      );
      await refresh();
    } catch (error) {
      setError(error);
      setRemove(null);
    } finally {
      setBusy(false);
    }
  }
  async function resetPassword(event: FormEvent) {
    event.preventDefault();
    if (!reset) return;
    setBusy(true);
    setFormError(undefined);
    try {
      if (!generate && password !== confirm)
        throw new Error("The passwords do not match.");
      const result = await api<Row>(
        `/api/admin/accounts/${reset.id}/reset-password/`,
        { method: "POST", body: generate ? {} : { new_password: password } },
      );
      setReset(null);
      setPassword("");
      setConfirm("");
      if (result.temporary_password)
        setGenerated({
          username: result.account.username,
          password: result.temporary_password,
        });
      setSuccess(
        "Password reset. The account must change its temporary password after login.",
      );
      await refresh();
    } catch (error) {
      setFormError(error);
    } finally {
      setBusy(false);
    }
  }
  function cell(row: Row, key: string) {
    if (key === "full_name")
      return [row.first_name, row.last_name].filter(Boolean).join(" ") || "—";
    if (key === "assignment_summary")
      return row.assignments?.length ? (
        <div className="table-tags">
          {row.assignments.map((assignment: Row) => (
            <span key={assignment.id}>
              {assignment.unit_name}
              <small>
                {assignment.module === "SCHEMES" ? "Schemes" : "Major Works"}
              </small>
            </span>
          ))}
        </div>
      ) : (
        "Not assigned"
      );
    if (key === "is_active" || key === "is_effective" || key === "is_open")
      return (
        <Badge tone={row[key] ? "green" : "neutral"}>
          {key === "is_open"
            ? row[key]
              ? "Open"
              : "Closed"
            : row[key]
              ? "Active"
              : "Inactive"}
        </Badge>
      );
    if (key.endsWith("_date")) return formatDate(row[key]);
    if (key === "role")
      return (
        <Badge tone={row.role === "ADMIN" ? "orange" : "blue"}>
          {row.role === "ADMIN" ? "Application admin" : "Data-entry user"}
        </Badge>
      );
    if (key === "module")
      return row.module === "SCHEMES" ? "Schemes" : "Major Works";
    return row[key] ?? "—";
  }
  const editableFields =
    resource === "periods" && editing
      ? config.fields.filter((field) => field.key === "is_open")
      : config.fields;
  return (
    <>
      <PageHeading
        eyebrow="ADMINISTRATION"
        title={config.title}
        description={config.description}
        actions={
          <Button onClick={create}>
            <Plus size={16} />
            Create {config.singular}
          </Button>
        }
      />
      <ErrorNotice
        error={
          error ||
          list.error ||
          departments.error ||
          units.error ||
          accounts.error
        }
        onRetry={() => {
          void list.refetch();
        }}
      />
      {success && <Notice success>{success}</Notice>}
      <Panel
        title={`${config.title} register`}
        actions={<Badge>{data?.count ?? "—"} records</Badge>}
      >
        {config.search && (
          <form
            className="register-filters"
            onSubmit={(e) => {
              e.preventDefault();
              setQ(search);
              setPage(1);
            }}
          >
            <div className="search-input">
              <Search size={17} />
              <input
                aria-label={`Search ${config.title}`}
                placeholder={`Search ${config.title.toLowerCase()}`}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            {["departments", "units", "accounts"].includes(resource) && (
              <select
                aria-label="Active status"
                value={active}
                onChange={(e) => {
                  setActive(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All statuses</option>
                <option value="true">Active</option>
                <option value="false">Inactive</option>
              </select>
            )}
            {resource === "accounts" && (
              <select
                aria-label="Account role filter"
                value={role}
                onChange={(e) => {
                  setRole(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All roles</option>
                <option value="USER">Data-entry users</option>
                <option value="ADMIN">Application admins</option>
              </select>
            )}
            {resource === "assignments" && (
              <select
                aria-label="Module filter"
                value={module}
                onChange={(e) => {
                  setModule(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All modules</option>
                <option value="SCHEMES">Schemes</option>
                <option value="MAJOR_WORKS">Major Works</option>
              </select>
            )}
            {resource === "units" && (
              <select
                aria-label="Department filter"
                value={departmentFilter}
                onChange={(e) => {
                  setDepartmentFilter(e.target.value);
                  setPage(1);
                }}
              >
                <SelectOptions
                  rows={departments.data}
                  empty="All departments"
                />
              </select>
            )}
            <Button type="submit" variant="secondary">
              Search
            </Button>
          </form>
        )}
        {list.isPending ? (
          <Loading />
        ) : data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {config.columns.map((column) => (
                      <th key={column.key}>{column.label}</th>
                    ))}
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((row) => (
                    <tr key={row.id}>
                      {config.columns.map((column) => (
                        <td key={column.key}>{cell(row, column.key)}</td>
                      ))}
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-button"
                            type="button"
                            aria-label={`Edit ${row.name || row.username || "assignment"}`}
                            onClick={() => {
                              void edit(row);
                            }}
                          >
                            <Pencil size={16} />
                          </button>
                          {resource === "accounts" && (
                            <button
                              className="icon-button"
                              type="button"
                              aria-label={`Reset password for ${row.username}`}
                              onClick={() => {
                                setReset(row);
                                setFormError(undefined);
                                clearSensitive();
                                setGenerate(true);
                              }}
                            >
                              <KeyRound size={16} />
                            </button>
                          )}
                          {resource !== "periods" && (
                            <button
                              className="icon-button danger-text"
                              type="button"
                              aria-label={
                                resource === "assignments"
                                  ? "Revoke assignment"
                                  : `Deactivate ${row.name || row.username}`
                              }
                              onClick={() => setRemove(row)}
                            >
                              <Trash2 size={16} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {resource !== "periods" && (
              <Pagination data={data} page={page} setPage={setPage} />
            )}
          </>
        ) : (
          <Empty
            title={`No ${config.title.toLowerCase()} found`}
            description="Create a record or adjust the current filters."
          />
        )}
      </Panel>
      {editing !== undefined && (
        <Modal
          title={`${editing ? "Edit" : "Create"} ${config.singular}`}
          wide={resource === "accounts"}
          onClose={() => {
            if (!busy) {
              setEditing(undefined);
              clearSensitive();
            }
          }}
        >
          <form onSubmit={save}>
            <div className="form-grid">
              {editableFields.map((field) =>
                field.type === "checkbox" ? (
                  <label className="checkbox-field" key={field.key}>
                    <input
                      type="checkbox"
                      checked={!!values[field.key]}
                      onChange={(e) =>
                        setValues((current) => ({
                          ...current,
                          [field.key]: e.target.checked,
                        }))
                      }
                    />
                    <span>{field.label}</span>
                  </label>
                ) : (
                  <FieldLabel
                    key={field.key}
                    label={field.label}
                    required={field.required}
                  >
                    <>
                      {field.type === "select" ? (
                        <select
                          required={field.required}
                          value={values[field.key] ?? ""}
                          onChange={(e) =>
                            setValues((current) => ({
                              ...current,
                              [field.key]: e.target.value,
                            }))
                          }
                        >
                          {field.options ? (
                            <>
                              <option value="">Select an option</option>
                              {field.options.map((option) => (
                                <option key={option.value} value={option.value}>
                                  {option.label}
                                </option>
                              ))}
                            </>
                          ) : (
                            <SelectOptions
                              rows={
                                field.source ? optionSources[field.source] : []
                              }
                              label={(row) =>
                                row.username ||
                                `${row.department_name ? row.department_name + " · " : ""}${row.name}`
                              }
                            />
                          )}
                        </select>
                      ) : (
                        <input
                          type={field.type || "text"}
                          value={values[field.key] ?? ""}
                          maxLength={field.maxLength}
                          required={field.required}
                          onChange={(e) =>
                            setValues((current) => ({
                              ...current,
                              [field.key]: e.target.value,
                            }))
                          }
                        />
                      )}
                    </>
                  </FieldLabel>
                ),
              )}
            </div>
            {resource === "accounts" && !editing && (
              <>
                <hr />
                <h3 className="form-section-heading">Account password</h3>
                <PasswordChoice
                  generate={generate}
                  setGenerate={setGenerate}
                  password={password}
                  setPassword={setPassword}
                  confirm={confirm}
                  setConfirm={setConfirm}
                />
                {values.role === "USER" && (
                  <>
                    <hr />
                    <h3 className="form-section-heading">Initial assignment</h3>
                    <div className="form-grid">
                      <FieldLabel label="Reporting module">
                        <select
                          value={assignmentModule}
                          onChange={(e) => {
                            setAssignmentModule(e.target.value);
                            setAssignmentUnit("");
                            setAssignmentDepartment("");
                          }}
                        >
                          <option value="">Create without an assignment</option>
                          <option value="SCHEMES">Schemes</option>
                          <option value="MAJOR_WORKS">Major Works</option>
                        </select>
                      </FieldLabel>
                      {assignmentModule === "SCHEMES" && (
                        <FieldLabel label="Department" required>
                          <select
                            value={assignmentDepartment}
                            required
                            onChange={(e) => {
                              setAssignmentDepartment(e.target.value);
                              setAssignmentUnit("");
                            }}
                          >
                            <SelectOptions rows={departments.data} />
                          </select>
                        </FieldLabel>
                      )}
                      {assignmentModule && (
                        <FieldLabel
                          label="Reporting unit"
                          required={
                            assignmentModule === "MAJOR_WORKS" ||
                            (assignmentUnits?.length ?? 0) !== 1
                          }
                          hint={
                            assignmentModule === "SCHEMES"
                              ? "A single active unit can be selected automatically. Choose a unit if several exist."
                              : undefined
                          }
                        >
                          <select
                            required={
                              assignmentModule === "MAJOR_WORKS" ||
                              (!!assignmentDepartment &&
                                (assignmentUnits?.length ?? 0) !== 1)
                            }
                            value={assignmentUnit}
                            onChange={(e) => setAssignmentUnit(e.target.value)}
                          >
                            <SelectOptions
                              rows={assignmentUnits}
                              label={(row) =>
                                `${row.department_name} · ${row.name}`
                              }
                              empty={
                                assignmentModule === "SCHEMES"
                                  ? "Select automatically when one unit exists"
                                  : "Select a Major Works unit"
                              }
                            />
                          </select>
                        </FieldLabel>
                      )}
                    </div>
                  </>
                )}
                <Notice>
                  The account must change its temporary password at first login.
                </Notice>
              </>
            )}
            {resource === "accounts" && editing && (
              <p className="muted">
                Manage workspace access through{" "}
                <Link to="/admin/assignments">Assignments</Link>. Use the key
                action to reset the password.
              </p>
            )}
            {resource === "periods" && editing && (
              <Notice>
                Period names and dates cannot be edited through the current API.
                You can close or reopen this period.
              </Notice>
            )}
            <ErrorNotice error={formError} />
            <div className="form-actions">
              <Button type="submit" loading={busy}>
                {editing ? "Save changes" : `Create ${config.singular}`}
              </Button>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  setEditing(undefined);
                  clearSensitive();
                }}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}
      {remove && (
        <Modal
          title={
            resource === "assignments"
              ? "Revoke assignment"
              : `Deactivate ${config.singular}`
          }
          onClose={() => {
            if (!busy) setRemove(null);
          }}
        >
          <p>
            {resource === "assignments"
              ? "This removes the account’s access to this unit and module."
              : "This record will become inactive. Existing reports and their history are retained."}
          </p>
          <p>
            <strong>
              {remove.name || remove.username || remove.unit_name}
            </strong>
          </p>
          <div className="form-actions">
            <Button
              variant="danger"
              loading={busy}
              onClick={() => {
                void deleteRecord();
              }}
            >
              {resource === "assignments" ? "Revoke assignment" : "Deactivate"}
            </Button>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => setRemove(null)}
            >
              Cancel
            </Button>
          </div>
        </Modal>
      )}
      {reset && (
        <Modal
          title={`Reset password · ${reset.username}`}
          onClose={() => {
            if (!busy) {
              setReset(null);
              clearSensitive();
            }
          }}
        >
          <form onSubmit={resetPassword}>
            <PasswordChoice
              generate={generate}
              setGenerate={setGenerate}
              password={password}
              setPassword={setPassword}
              confirm={confirm}
              setConfirm={setConfirm}
            />
            <Notice>
              Existing sessions will need to authenticate again. The account
              must change its new temporary password.
            </Notice>
            <ErrorNotice error={formError} />
            <div className="form-actions">
              <Button type="submit" loading={busy}>
                Reset password
              </Button>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  setReset(null);
                  clearSensitive();
                }}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}
      {generated && (
        <Modal title="Temporary login credentials" onClose={clearSensitive}>
          <Notice>
            Shown once. Share these credentials securely with the account
            holder.
          </Notice>
          <dl className="credential-details">
            <div>
              <dt>Username</dt>
              <dd>{generated.username}</dd>
            </div>
            <div>
              <dt>Temporary password</dt>
              <dd className="mono break-word">{generated.password}</dd>
            </div>
          </dl>
          <div className="form-actions">
            <Button
              variant="secondary"
              onClick={() => {
                void navigator.clipboard
                  .writeText(
                    `Username: ${generated.username}\nTemporary password: ${generated.password}`,
                  )
                  .then(() => setCopied(true))
                  .catch(() =>
                    setFormError(
                      new Error(
                        "Clipboard is unavailable. Select and copy the credentials manually.",
                      ),
                    ),
                  );
              }}
            >
              {copied ? <Check size={16} /> : <Copy size={16} />}Copy
              credentials
            </Button>
            <Button onClick={clearSensitive}>
              I have saved the credentials
            </Button>
          </div>
          <ErrorNotice error={formError} />
        </Modal>
      )}
    </>
  );
}
function PasswordChoice({
  generate,
  setGenerate,
  password,
  setPassword,
  confirm,
  setConfirm,
}: {
  generate: boolean;
  setGenerate: (value: boolean) => void;
  password: string;
  setPassword: (value: string) => void;
  confirm: string;
  setConfirm: (value: string) => void;
}) {
  return (
    <>
      <label className="checkbox-field">
        <input
          type="checkbox"
          checked={generate}
          onChange={(e) => setGenerate(e.target.checked)}
        />
        <span>Generate a random temporary password</span>
      </label>
      {!generate && (
        <div className="form-grid">
          <FieldLabel label="Temporary password" required>
            <input
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={256}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </FieldLabel>
          <FieldLabel label="Confirm temporary password" required>
            <input
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              required
            />
          </FieldLabel>
        </div>
      )}
    </>
  );
}
