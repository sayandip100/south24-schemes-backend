import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Copy,
  Pencil,
  Plus,
  Settings2,
  Trash2,
} from "lucide-react";
import { allRows, api, queryString } from "../api";
import { DynamicFields } from "../components/DynamicFields";
import {
  Badge,
  Button,
  Empty,
  ErrorNotice,
  FieldLabel,
  Loading,
  Modal,
  Notice,
  PageHeading,
  Pagination,
  Panel,
  SelectOptions,
} from "../components/ui";
import type { Field, FormDefinition, Page, Row } from "../types";

export function SchemesPage() {
  const cache = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [department, setDepartment] = useState("");
  const [category, setCategory] = useState("");
  const [active, setActive] = useState("");
  const [record, setRecord] = useState<Row | null | undefined>();
  const [values, setValues] = useState<Row>({});
  const [remove, setRemove] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [formError, setFormError] = useState<unknown>();
  const [success, setSuccess] = useState("");
  const departments = useQuery({
    queryKey: ["all-department-options"],
    queryFn: ({ signal }) => allRows("/api/admin/departments/", signal),
  });
  const list = useQuery({
    queryKey: ["schemes", page, q, department, category, active],
    queryFn: ({ signal }) =>
      api<Page>(
        "/api/admin/schemes/" +
          queryString({
            page,
            q,
            department_id: department,
            category,
            is_active: active,
          }),
        { signal },
      ),
  });
  async function edit(row?: Row) {
    setFormError(undefined);
    try {
      const fresh = row
        ? await api<Row>(`/api/admin/schemes/${row.id}/`)
        : null;
      setRecord(fresh);
      setValues(
        fresh
          ? {
              department_id: fresh.department_id,
              code: fresh.code,
              name: fresh.name,
              category: fresh.category,
              description: fresh.description,
              is_active: fresh.is_active,
            }
          : {
              department_id: "",
              code: "",
              name: "",
              category: "STATE",
              description: "",
              is_active: true,
            },
      );
    } catch (error) {
      setError(error);
    }
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(undefined);
    try {
      await api(
        record ? `/api/admin/schemes/${record.id}/` : "/api/admin/schemes/",
        { method: record ? "PATCH" : "POST", body: values },
      );
      setRecord(undefined);
      setSuccess(
        "Scheme saved. Use Configure form to manage its dynamic input parameters.",
      );
      await cache.invalidateQueries();
    } catch (error) {
      setFormError(error);
    } finally {
      setBusy(false);
    }
  }
  async function deactivate() {
    if (!remove) return;
    setBusy(true);
    try {
      await api(`/api/admin/schemes/${remove.id}/`, { method: "DELETE" });
      setRemove(null);
      await cache.invalidateQueries();
      setSuccess("Scheme deactivated. Historical reports are retained.");
    } catch (error) {
      setError(error);
      setRemove(null);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="CONFIGURATION"
        title="Schemes and parameters"
        description="Manage Central and State schemes, then configure their versioned input fields."
        actions={
          <Button
            onClick={() => {
              void edit();
            }}
          >
            <Plus size={16} />
            Create scheme
          </Button>
        }
      />
      <ErrorNotice error={error || list.error || departments.error} />
      {success && <Notice success>{success}</Notice>}
      <Panel title="Scheme register">
        <form
          className="register-filters"
          onSubmit={(e) => {
            e.preventDefault();
            setQ(search);
            setPage(1);
          }}
        >
          <input
            aria-label="Search schemes"
            placeholder="Search scheme name or code"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            aria-label="Department filter"
            value={department}
            onChange={(e) => {
              setDepartment(e.target.value);
              setPage(1);
            }}
          >
            <SelectOptions rows={departments.data} empty="All departments" />
          </select>
          <select
            aria-label="Scheme category"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
          >
            <option value="">Central and State</option>
            <option value="CENTRAL">Central</option>
            <option value="STATE">State</option>
          </select>
          <select
            aria-label="Scheme active status"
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
          <Button type="submit" variant="secondary">
            Search
          </Button>
        </form>
        {list.isPending ? (
          <Loading />
        ) : list.data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Scheme</th>
                    <th>Department</th>
                    <th>Category</th>
                    <th>Configuration</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data.results.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <strong>{row.name}</strong>
                        <small>{row.code}</small>
                      </td>
                      <td>{row.department_name}</td>
                      <td>
                        <Badge tone="blue">
                          {row.category === "CENTRAL" ? "Central" : "State"}
                        </Badge>
                      </td>
                      <td>
                        {row.template_id ? (
                          <Link
                            className="text-link"
                            to={`/admin/forms/${row.template_id}`}
                          >
                            Configure form
                          </Link>
                        ) : (
                          <Link className="text-link" to="/admin/templates">
                            Create template
                          </Link>
                        )}
                        <small>
                          {row.active_form_version_id
                            ? "Active version available"
                            : "No active version"}
                          {row.draft_form_version_id
                            ? " · Draft available"
                            : ""}
                        </small>
                      </td>
                      <td>
                        <Badge tone={row.is_active ? "green" : "neutral"}>
                          {row.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-button"
                            aria-label={`Edit ${row.name}`}
                            onClick={() => {
                              void edit(row);
                            }}
                          >
                            <Pencil size={16} />
                          </button>
                          <button
                            className="icon-button danger-text"
                            aria-label={`Deactivate ${row.name}`}
                            onClick={() => setRemove(row)}
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination data={list.data} page={page} setPage={setPage} />
          </>
        ) : (
          <Empty
            title="No schemes found"
            description="Create a scheme or change the current filters."
          />
        )}
      </Panel>
      {record !== undefined && (
        <Modal
          title={record ? "Edit scheme" : "Create scheme"}
          wide
          onClose={() => {
            if (!busy) setRecord(undefined);
          }}
        >
          <form onSubmit={save}>
            <div className="form-grid">
              <FieldLabel label="Department" required>
                <select
                  required
                  value={values.department_id}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, department_id: e.target.value }))
                  }
                >
                  <SelectOptions
                    rows={departments.data?.filter(
                      (row) => row.is_active || row.id === values.department_id,
                    )}
                  />
                </select>
              </FieldLabel>
              <FieldLabel label="Scheme code" required>
                <input
                  required
                  maxLength={50}
                  pattern="[A-Za-z][A-Za-z0-9_\-]*"
                  value={values.code}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, code: e.target.value }))
                  }
                />
              </FieldLabel>
              <FieldLabel label="Scheme name" required>
                <input
                  required
                  maxLength={255}
                  value={values.name}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, name: e.target.value }))
                  }
                />
              </FieldLabel>
              <FieldLabel label="Category" required>
                <select
                  value={values.category}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, category: e.target.value }))
                  }
                >
                  <option value="STATE">State scheme</option>
                  <option value="CENTRAL">Central scheme</option>
                </select>
              </FieldLabel>
              <FieldLabel label="Description" className="span-two">
                <textarea
                  rows={3}
                  value={values.description}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, description: e.target.value }))
                  }
                />
              </FieldLabel>
              <label className="checkbox-field">
                <input
                  type="checkbox"
                  checked={values.is_active}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, is_active: e.target.checked }))
                  }
                />
                Active scheme
              </label>
            </div>
            <Notice>
              {record
                ? "Department and category cannot change once reports exist."
                : "Creating a scheme also creates its initial draft form. Add parameters and activate the configuration before users enter data."}
            </Notice>
            <ErrorNotice error={formError} />
            <div className="form-actions">
              <Button type="submit" loading={busy}>
                Save scheme
              </Button>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => setRecord(undefined)}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}
      {remove && (
        <Modal
          title="Deactivate scheme"
          onClose={() => {
            if (!busy) setRemove(null);
          }}
        >
          <p>
            Deactivate <strong>{remove.name}</strong>? Historical forms and
            saved reports will remain available.
          </p>
          <div className="form-actions">
            <Button
              variant="danger"
              loading={busy}
              onClick={() => {
                void deactivate();
              }}
            >
              Deactivate scheme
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
    </>
  );
}

export function TemplatesPage() {
  const cache = useQueryClient();
  const [page, setPage] = useState(1);
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [record, setRecord] = useState<Row | null | undefined>();
  const [values, setValues] = useState<Row>({});
  const [remove, setRemove] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [formError, setFormError] = useState<unknown>();
  const list = useQuery({
    queryKey: ["templates", page, kind, q],
    queryFn: ({ signal }) =>
      api<Page>("/api/admin/form-templates/" + queryString({ page, kind, q }), {
        signal,
      }),
  });
  const schemes = useQuery({
    queryKey: ["all-scheme-options"],
    queryFn: ({ signal }) => allRows("/api/admin/schemes/", signal),
  });
  async function edit(row?: Row) {
    setFormError(undefined);
    try {
      const fresh = row
        ? await api<Row>(`/api/admin/form-templates/${row.id}/`)
        : null;
      setRecord(fresh);
      setValues(
        fresh
          ? { name: fresh.name, is_active: fresh.is_active }
          : { name: "", kind: "SCHEME", scheme_id: "" },
      );
    } catch (error) {
      setError(error);
    }
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(undefined);
    try {
      const body = record
        ? values
        : {
            name: values.name,
            kind: values.kind,
            ...(values.kind === "SCHEME"
              ? { scheme_id: values.scheme_id }
              : {}),
          };
      await api(
        record
          ? `/api/admin/form-templates/${record.id}/`
          : "/api/admin/form-templates/",
        { method: record ? "PATCH" : "POST", body },
      );
      setRecord(undefined);
      await cache.invalidateQueries();
    } catch (error) {
      setFormError(error);
    } finally {
      setBusy(false);
    }
  }
  async function deactivate() {
    if (!remove) return;
    setBusy(true);
    try {
      await api(`/api/admin/form-templates/${remove.id}/`, {
        method: "DELETE",
      });
      setRemove(null);
      await cache.invalidateQueries();
    } catch (error) {
      setError(error);
      setRemove(null);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="DYNAMIC FORMS"
        title="Form configurations"
        description="Manage scheme templates and the single shared Major Works form."
        actions={
          <Button
            onClick={() => {
              void edit();
            }}
          >
            <Plus size={16} />
            Create missing template
          </Button>
        }
      />
      <ErrorNotice error={error || list.error || schemes.error} />
      <Panel title="Template register">
        <form
          className="register-filters"
          onSubmit={(e) => {
            e.preventDefault();
            setQ(search);
            setPage(1);
          }}
        >
          <input
            aria-label="Search templates"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search form templates"
          />
          <select
            aria-label="Template module"
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All form types</option>
            <option value="SCHEME">Scheme forms</option>
            <option value="MAJOR_WORKS">Shared Major Works form</option>
          </select>
          <Button type="submit" variant="secondary">
            Search
          </Button>
        </form>
        {list.isPending ? (
          <Loading />
        ) : list.data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Template</th>
                    <th>Module</th>
                    <th>Versions</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data.results.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <Link
                          className="text-link"
                          to={`/admin/forms/${row.id}`}
                        >
                          {row.name}
                        </Link>
                      </td>
                      <td>
                        {row.kind === "SCHEME" ? "Schemes" : "Major Works"}
                      </td>
                      <td>
                        <div className="table-tags">
                          {row.versions.map((version: Row) => (
                            <span key={version.form_version_id}>
                              V{version.version_number} · {version.status}
                              <small>{version.field_count} parameters</small>
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>
                        <Badge tone={row.is_active ? "green" : "neutral"}>
                          {row.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-button"
                            aria-label={`Edit ${row.name}`}
                            onClick={() => {
                              void edit(row);
                            }}
                          >
                            <Pencil size={16} />
                          </button>
                          <button
                            className="icon-button danger-text"
                            aria-label={`Deactivate ${row.name}`}
                            onClick={() => setRemove(row)}
                          >
                            <Trash2 size={16} />
                          </button>
                          <Link
                            className="button ghost"
                            to={`/admin/forms/${row.id}`}
                          >
                            <Settings2 size={16} />
                            Configure
                          </Link>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination data={list.data} page={page} setPage={setPage} />
          </>
        ) : (
          <Empty
            title="No form templates found"
            description="Create a scheme first, or initialize the shared Major Works template."
          />
        )}
      </Panel>
      {record !== undefined && (
        <Modal
          title={record ? "Edit template" : "Create missing template"}
          onClose={() => {
            if (!busy) setRecord(undefined);
          }}
        >
          <form onSubmit={save}>
            <FieldLabel label="Template name" required>
              <input
                value={values.name}
                maxLength={255}
                required
                onChange={(e) =>
                  setValues((v) => ({ ...v, name: e.target.value }))
                }
              />
            </FieldLabel>
            {record ? (
              <label className="checkbox-field">
                <input
                  type="checkbox"
                  checked={values.is_active}
                  onChange={(e) =>
                    setValues((v) => ({ ...v, is_active: e.target.checked }))
                  }
                />
                Active template
              </label>
            ) : (
              <>
                <FieldLabel label="Form type" required>
                  <select
                    value={values.kind}
                    onChange={(e) =>
                      setValues((v) => ({ ...v, kind: e.target.value }))
                    }
                  >
                    <option value="SCHEME">Scheme</option>
                    <option value="MAJOR_WORKS">Shared Major Works</option>
                  </select>
                </FieldLabel>
                {values.kind === "SCHEME" && (
                  <FieldLabel label="Scheme" required>
                    <select
                      value={values.scheme_id}
                      required
                      onChange={(e) =>
                        setValues((v) => ({ ...v, scheme_id: e.target.value }))
                      }
                    >
                      <SelectOptions
                        rows={schemes.data?.filter((row) => !row.template_id)}
                      />
                    </select>
                  </FieldLabel>
                )}
                <Notice>
                  Scheme creation normally creates its template automatically.
                  Only one shared Major Works template is allowed.
                </Notice>
              </>
            )}
            <ErrorNotice error={formError} />
            <div className="form-actions">
              <Button type="submit" loading={busy}>
                Save template
              </Button>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => setRecord(undefined)}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}
      {remove && (
        <Modal
          title="Deactivate template"
          onClose={() => {
            if (!busy) setRemove(null);
          }}
        >
          <p>
            Deactivate <strong>{remove.name}</strong>? Historical versions and
            reports are preserved.
          </p>
          <div className="form-actions">
            <Button
              variant="danger"
              loading={busy}
              onClick={() => {
                void deactivate();
              }}
            >
              Deactivate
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
    </>
  );
}

const freshField = (): Row => ({
  key: "",
  label: "",
  data_type: "INTEGER",
  unit: "",
  required: true,
  help_text: "",
  options: [],
  validation_rules: {},
  measurement_basis: "UNSPECIFIED",
});
type ConfirmAction = {
  title: string;
  description: string;
  path: string;
  method: "POST" | "DELETE";
  body?: Row;
  label: string;
  danger?: boolean;
};
export function FormBuilderPage() {
  const { templateId } = useParams();
  const cache = useQueryClient();
  const [versionId, setVersionId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [field, setField] = useState<Row | null | undefined>();
  const [draft, setDraft] = useState<Row>(freshField());
  const [action, setAction] = useState<ConfirmAction | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [formError, setFormError] = useState<unknown>();
  const [success, setSuccess] = useState("");
  const [preview, setPreview] = useState(false);
  const [previewValues, setPreviewValues] = useState<Row>({});
  useEffect(() => {
    setVersionId("");
    setStatusFilter("");
    setField(undefined);
    setAction(null);
    setError(undefined);
    setSuccess("");
    setPreview(false);
    setPreviewValues({});
  }, [templateId]);
  const template = useQuery({
    queryKey: ["template", templateId],
    queryFn: ({ signal }) =>
      api<Row>(`/api/admin/form-templates/${templateId}/`, { signal }),
  });
  const versions = useQuery({
    queryKey: ["template-versions", templateId, statusFilter],
    queryFn: ({ signal }) =>
      allRows(
        "/api/admin/form-versions/" +
          queryString({ template_id: templateId, status: statusFilter }),
        signal,
      ),
  });
  const selectedId =
    versionId ||
    versions.data?.find((item) => item.status === "DRAFT")?.form_version_id ||
    versions.data?.find((item) => item.status === "ACTIVE")?.form_version_id ||
    versions.data?.[0]?.form_version_id ||
    "";
  const definition = useQuery({
    queryKey: ["form-version", selectedId],
    enabled: !!selectedId,
    queryFn: ({ signal }) =>
      api<FormDefinition>(`/api/admin/form-versions/${selectedId}/`, {
        signal,
      }),
  });
  const fields = useQuery({
    queryKey: ["form-fields", selectedId],
    enabled: !!selectedId,
    queryFn: ({ signal }) =>
      api<Field[]>(`/api/admin/form-versions/${selectedId}/fields/`, {
        signal,
      }),
  });
  const isDraft = definition.data?.status === "DRAFT";
  const hasDraft = template.data?.versions.some(
    (version: Row) => version.status === "DRAFT",
  );
  async function refresh() {
    await cache.invalidateQueries();
  }
  async function editField(row?: Field) {
    setFormError(undefined);
    try {
      const fresh = row
        ? await api<Row>(`/api/admin/form-fields/${row.id}/`)
        : null;
      setField(fresh);
      setDraft(
        fresh
          ? Object.fromEntries(
              Object.keys(freshField())
                .concat("display_order")
                .map((key) => [key, fresh[key]]),
            )
          : freshField(),
      );
    } catch (error) {
      setError(error);
    }
  }
  async function saveField(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(undefined);
    try {
      const body = { ...draft };
      if (!body.display_order) delete body.display_order;
      await api(
        field
          ? `/api/admin/form-fields/${field.id}/`
          : `/api/admin/form-versions/${selectedId}/fields/`,
        { method: field ? "PATCH" : "POST", body },
      );
      setField(undefined);
      setSuccess("Parameter saved. Review the draft before activation.");
      await refresh();
    } catch (error) {
      setFormError(error);
    } finally {
      setBusy(false);
    }
  }
  async function runAction() {
    if (!action) return;
    setBusy(true);
    setError(undefined);
    try {
      const result = await api<Row>(action.path, {
        method: action.method,
        ...(action.body ? { body: action.body } : {}),
      });
      setAction(null);
      if (
        action.path.endsWith("/clone/") ||
        action.path.endsWith("/versions/")
      ) {
        setStatusFilter("");
        setVersionId(result.form_version_id);
      } else if (
        action.path === `/api/admin/form-versions/${selectedId}/` &&
        action.method === "DELETE"
      ) {
        setVersionId("");
      }
      await refresh();
      setSuccess("Form configuration updated successfully.");
    } catch (error) {
      setError(error);
      setAction(null);
    } finally {
      setBusy(false);
    }
  }
  function createVersion(source = false) {
    setAction({
      title: source ? "Clone version as draft" : "Create blank draft",
      description: source
        ? "Create a new draft with copied parameters. The new draft receives new field identifiers."
        : "Create an empty draft. Add all required parameters before activating it.",
      path: `/api/admin/form-templates/${templateId}/versions/`,
      method: "POST",
      body: source ? { source_version_id: selectedId } : {},
      label: source ? "Clone source version" : "Create draft",
    });
  }
  async function reorder(index: number, direction: number) {
    if (!fields.data) return;
    const ids = fields.data.map((field) => field.id);
    [ids[index], ids[index + direction]] = [ids[index + direction], ids[index]];
    setBusy(true);
    setError(undefined);
    try {
      await api(`/api/admin/form-versions/${selectedId}/reorder-fields/`, {
        method: "POST",
        body: { field_ids: ids },
      });
      await refresh();
    } catch (error) {
      setError(error);
    } finally {
      setBusy(false);
    }
  }
  const rules = draft.validation_rules || {};
  function setRule(key: string, value: string, number = false) {
    setDraft((current) => {
      const next = { ...current.validation_rules };
      if (value === "") delete next[key];
      else next[key] = number ? Number(value) : value;
      return { ...current, validation_rules: next };
    });
  }
  return (
    <>
      <PageHeading
        eyebrow={
          template.data?.kind === "MAJOR_WORKS"
            ? "SHARED MAJOR WORKS CONFIGURATION"
            : "SCHEME CONFIGURATION"
        }
        title={template.data?.name || "Form configuration"}
        description="Maintain dynamic parameters through draft, active and historical form versions."
        actions={
          <Link className="button secondary" to="/admin/templates">
            Back to configurations
          </Link>
        }
      />
      <ErrorNotice
        error={
          error ||
          template.error ||
          versions.error ||
          definition.error ||
          fields.error
        }
      />
      {success && <Notice success>{success}</Notice>}
      <Panel
        title="Form versions"
        description="Published versions preserve historical reporting meaning."
      >
        <div className="version-toolbar">
          <FieldLabel label="Version status">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setVersionId("");
              }}
            >
              <option value="">All statuses</option>
              <option value="DRAFT">Draft</option>
              <option value="ACTIVE">Active</option>
              <option value="RETIRED">Retired</option>
            </select>
          </FieldLabel>
          <FieldLabel label="Selected form version">
            <select
              value={selectedId}
              onChange={(e) => {
                setVersionId(e.target.value);
                setPreviewValues({});
              }}
            >
              <option value="">Select a version</option>
              {versions.data?.map((item) => (
                <option key={item.form_version_id} value={item.form_version_id}>
                  Version {item.version_number} · {item.status}
                </option>
              ))}
            </select>
          </FieldLabel>
          <div className="actions">
            <Button
              variant="secondary"
              disabled={hasDraft || busy || !template.data}
              onClick={() => createVersion(false)}
            >
              <Plus size={16} />
              Blank draft
            </Button>
            {selectedId && (
              <Button
                variant="secondary"
                disabled={hasDraft || busy}
                onClick={() =>
                  setAction({
                    title: "Clone version",
                    description:
                      "Copy this version and its parameters into a new editable draft.",
                    path: `/api/admin/form-versions/${selectedId}/clone/`,
                    method: "POST",
                    body: {},
                    label: "Clone to draft",
                  })
                }
              >
                <Copy size={16} />
                Clone to draft
              </Button>
            )}
          </div>
        </div>
        {hasDraft && (
          <p className="muted">
            An existing draft is available. Edit or delete it before creating
            another draft for this template.
          </p>
        )}
      </Panel>
      {!selectedId && !versions.isPending ? (
        <Panel>
          <Empty
            title="No form versions"
            description="Create a blank draft to begin adding input parameters."
          />
        </Panel>
      ) : definition.isPending || fields.isPending ? (
        <Loading />
      ) : (
        <>
          {definition.data && (
            <div className="context-strip">
              <span className="context-icon">
                <Settings2 size={21} />
              </span>
              <div>
                <strong>Version {definition.data.version_number}</strong>
                <span>
                  {fields.data?.length || 0} configured parameters ·{" "}
                  {isDraft
                    ? "Editable draft"
                    : "Published definition is read-only"}
                </span>
              </div>
              <Badge
                tone={
                  definition.data.status === "ACTIVE"
                    ? "green"
                    : isDraft
                      ? "orange"
                      : "neutral"
                }
              >
                {definition.data.status}
              </Badge>
            </div>
          )}
          <Panel
            title="Input parameters"
            description="The input type, label, unit and validation rules determine the user’s data-entry form."
            actions={
              <>
                <Button
                  variant="secondary"
                  disabled={!fields.data?.length}
                  onClick={() => setPreview(!preview)}
                >
                  {preview ? "Parameter list" : "Preview form"}
                </Button>
                <Button
                  disabled={!isDraft || busy}
                  onClick={() => {
                    void editField();
                  }}
                >
                  <Plus size={16} />
                  Add parameter
                </Button>
              </>
            }
          >
            {preview ? (
              <>
                <Notice>
                  This is a configuration preview. Values entered here are not
                  saved as reporting data.
                </Notice>
                <DynamicFields
                  fields={fields.data || []}
                  values={previewValues}
                  onChange={(id, value) =>
                    setPreviewValues((current) => ({ ...current, [id]: value }))
                  }
                />
              </>
            ) : fields.data?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Order</th>
                      <th>Parameter</th>
                      <th>Type / unit</th>
                      <th>Required</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fields.data.map((row, index) => (
                      <tr key={row.id}>
                        <td>{row.display_order}</td>
                        <td>
                          <strong>{row.label}</strong>
                          <small className="mono">{row.key}</small>
                        </td>
                        <td>
                          {row.data_type}
                          <small>
                            {row.unit || "No unit"} · {row.measurement_basis}
                          </small>
                        </td>
                        <td>{row.required ? "Yes" : "No"}</td>
                        <td>
                          <div className="row-actions">
                            <button
                              className="icon-button"
                              disabled={!isDraft || busy || index === 0}
                              aria-label={`Move ${row.label} up`}
                              onClick={() => {
                                void reorder(index, -1);
                              }}
                            >
                              <ArrowUp size={15} />
                            </button>
                            <button
                              className="icon-button"
                              disabled={
                                !isDraft ||
                                busy ||
                                index === fields.data!.length - 1
                              }
                              aria-label={`Move ${row.label} down`}
                              onClick={() => {
                                void reorder(index, 1);
                              }}
                            >
                              <ArrowDown size={15} />
                            </button>
                            <button
                              className="icon-button"
                              disabled={!isDraft || busy}
                              aria-label={`Edit ${row.label}`}
                              onClick={() => {
                                void editField(row);
                              }}
                            >
                              <Pencil size={15} />
                            </button>
                            <button
                              className="icon-button danger-text"
                              disabled={!isDraft || busy}
                              aria-label={`Delete ${row.label}`}
                              onClick={() =>
                                setAction({
                                  title: "Delete draft parameter",
                                  description: `Remove “${row.label}” from this unused draft?`,
                                  path: `/api/admin/form-fields/${row.id}/`,
                                  method: "DELETE",
                                  label: "Delete parameter",
                                  danger: true,
                                })
                              }
                            >
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty
                title="No parameters configured"
                description="Add input fields to this draft. A form must have valid parameters before activation."
              />
            )}
            <div className="form-actions between">
              <p className="muted">
                Changing a published type, unit or measurement basis requires a
                new parameter key.
              </p>
              {isDraft && (
                <div className="actions">
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() =>
                      setAction({
                        title: "Delete unused draft",
                        description:
                          "Only unused drafts can be deleted. Published versions and saved reports are retained.",
                        path: `/api/admin/form-versions/${selectedId}/`,
                        method: "DELETE",
                        label: "Delete draft",
                        danger: true,
                      })
                    }
                  >
                    Delete draft
                  </Button>
                  <Button
                    disabled={busy || !fields.data?.length}
                    onClick={() =>
                      setAction({
                        title: "Activate reviewed configuration",
                        description:
                          "This version becomes available for new entries. The previous active version is retired; existing reports retain their historical fields.",
                        path: `/api/admin/form-versions/${selectedId}/activate/`,
                        method: "POST",
                        body: {},
                        label: "Activate configuration",
                      })
                    }
                  >
                    <CheckCircle2 size={16} />
                    Activate form
                  </Button>
                </div>
              )}
            </div>
          </Panel>
        </>
      )}
      {field !== undefined && (
        <Modal
          title={field ? "Edit draft parameter" : "Add input parameter"}
          wide
          onClose={() => {
            if (!busy) setField(undefined);
          }}
        >
          <form onSubmit={saveField}>
            <div className="form-grid">
              <FieldLabel
                label="Parameter key"
                required
                hint="Lowercase letters, digits and underscores; begin with a letter."
              >
                <input
                  required
                  pattern="[a-z][a-z0-9_]*"
                  maxLength={100}
                  value={draft.key}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, key: e.target.value }))
                  }
                />
              </FieldLabel>
              <FieldLabel label="Input label" required>
                <input
                  required
                  maxLength={500}
                  value={draft.label}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, label: e.target.value }))
                  }
                />
              </FieldLabel>
              <FieldLabel label="Input type" required>
                <select
                  value={draft.data_type}
                  onChange={(e) =>
                    setDraft((d) => ({
                      ...d,
                      data_type: e.target.value,
                      options: [],
                      validation_rules: {},
                    }))
                  }
                >
                  {[
                    "INTEGER",
                    "DECIMAL",
                    "TEXT",
                    "DATE",
                    "SELECT",
                    "BOOLEAN",
                  ].map((type) => (
                    <option key={type}>{type}</option>
                  ))}
                </select>
              </FieldLabel>
              <FieldLabel
                label="Unit"
                hint="For monetary inputs, use DECIMAL and INR. Users enter rupees and see the crore equivalent."
              >
                <input
                  value={draft.unit}
                  maxLength={50}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, unit: e.target.value }))
                  }
                />
              </FieldLabel>
              <FieldLabel label="Reporting basis">
                <select
                  value={draft.measurement_basis}
                  onChange={(e) =>
                    setDraft((d) => ({
                      ...d,
                      measurement_basis: e.target.value,
                    }))
                  }
                >
                  <option value="UNSPECIFIED">Not specified</option>
                  <option value="PERIOD">During reporting period</option>
                  <option value="CUMULATIVE">Cumulative to date</option>
                  <option value="SNAPSHOT">Position as of date</option>
                </select>
              </FieldLabel>
              <FieldLabel
                label="Display order"
                hint="Leave blank to append a new field."
              >
                <input
                  type="number"
                  min={1}
                  value={draft.display_order ?? ""}
                  onChange={(e) =>
                    setDraft((d) => ({
                      ...d,
                      display_order: e.target.value
                        ? Number(e.target.value)
                        : undefined,
                    }))
                  }
                />
              </FieldLabel>
              <label className="checkbox-field">
                <input
                  type="checkbox"
                  checked={draft.required}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, required: e.target.checked }))
                  }
                />
                Required parameter
              </label>
              <FieldLabel label="Help text" className="span-two">
                <textarea
                  rows={2}
                  value={draft.help_text}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, help_text: e.target.value }))
                  }
                />
              </FieldLabel>
            </div>
            {draft.data_type === "SELECT" && (
              <>
                <hr />
                <h3 className="form-section-heading">Dropdown options</h3>
                {draft.options.map((option: Row, index: number) => (
                  <div className="option-row" key={index}>
                    <FieldLabel label={`Option ${index + 1} value`} required>
                      <input
                        required
                        maxLength={100}
                        value={option.value}
                        onChange={(e) =>
                          setDraft((d) => ({
                            ...d,
                            options: d.options.map((item: Row, i: number) =>
                              i === index
                                ? { ...item, value: e.target.value }
                                : item,
                            ),
                          }))
                        }
                      />
                    </FieldLabel>
                    <FieldLabel label="Display label" required>
                      <input
                        required
                        maxLength={255}
                        value={option.label}
                        onChange={(e) =>
                          setDraft((d) => ({
                            ...d,
                            options: d.options.map((item: Row, i: number) =>
                              i === index
                                ? { ...item, label: e.target.value }
                                : item,
                            ),
                          }))
                        }
                      />
                    </FieldLabel>
                    <button
                      className="icon-button danger-text"
                      type="button"
                      aria-label={`Remove option ${index + 1}`}
                      onClick={() =>
                        setDraft((d) => ({
                          ...d,
                          options: d.options.filter(
                            (_: Row, i: number) => i !== index,
                          ),
                        }))
                      }
                    >
                      <Trash2 size={17} />
                    </button>
                  </div>
                ))}
                <Button
                  variant="secondary"
                  onClick={() =>
                    setDraft((d) => ({
                      ...d,
                      options: [...d.options, { value: "", label: "" }],
                    }))
                  }
                >
                  <Plus size={15} />
                  Add option
                </Button>
              </>
            )}
            {!["SELECT", "BOOLEAN"].includes(draft.data_type) && (
              <>
                <hr />
                <h3 className="form-section-heading">Validation rules</h3>
                <div className="form-grid">
                  {["INTEGER", "DECIMAL"].includes(draft.data_type) && (
                    <>
                      <FieldLabel label="Minimum value">
                        <input
                          type="number"
                          step="any"
                          value={rules.min ?? ""}
                          onChange={(e) =>
                            setRule(
                              "min",
                              e.target.value,
                              draft.data_type === "INTEGER",
                            )
                          }
                        />
                      </FieldLabel>
                      <FieldLabel label="Maximum value">
                        <input
                          type="number"
                          step="any"
                          value={rules.max ?? ""}
                          onChange={(e) =>
                            setRule(
                              "max",
                              e.target.value,
                              draft.data_type === "INTEGER",
                            )
                          }
                        />
                      </FieldLabel>
                      {draft.data_type === "DECIMAL" && (
                        <FieldLabel label="Decimal places">
                          <input
                            type="number"
                            min={0}
                            max={4}
                            value={rules.decimal_places ?? ""}
                            onChange={(e) =>
                              setRule("decimal_places", e.target.value, true)
                            }
                          />
                        </FieldLabel>
                      )}
                    </>
                  )}
                  {draft.data_type === "TEXT" && (
                    <>
                      <FieldLabel label="Minimum text length">
                        <input
                          type="number"
                          min={0}
                          value={rules.min_length ?? ""}
                          onChange={(e) =>
                            setRule("min_length", e.target.value, true)
                          }
                        />
                      </FieldLabel>
                      <FieldLabel label="Maximum text length">
                        <input
                          type="number"
                          min={0}
                          value={rules.max_length ?? ""}
                          onChange={(e) =>
                            setRule("max_length", e.target.value, true)
                          }
                        />
                      </FieldLabel>
                    </>
                  )}
                  {draft.data_type === "DATE" && (
                    <>
                      <FieldLabel label="Minimum date">
                        <input
                          type="date"
                          value={rules.min_date ?? ""}
                          onChange={(e) => setRule("min_date", e.target.value)}
                        />
                      </FieldLabel>
                      <FieldLabel label="Maximum date">
                        <input
                          type="date"
                          value={rules.max_date ?? ""}
                          onChange={(e) => setRule("max_date", e.target.value)}
                        />
                      </FieldLabel>
                    </>
                  )}
                </div>
              </>
            )}
            <ErrorNotice error={formError} />
            <div className="form-actions">
              <Button type="submit" loading={busy}>
                Save parameter
              </Button>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => setField(undefined)}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}
      {action && (
        <Modal
          title={action.title}
          onClose={() => {
            if (!busy) setAction(null);
          }}
        >
          <p>{action.description}</p>
          <div className="form-actions">
            <Button
              variant={action.danger ? "danger" : "primary"}
              loading={busy}
              onClick={() => {
                void runAction();
              }}
            >
              {action.label}
            </Button>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => setAction(null)}
            >
              Cancel
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}
