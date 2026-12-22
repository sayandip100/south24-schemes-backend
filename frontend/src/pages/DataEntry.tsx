import { useEffect, useState, type FormEvent } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Save } from "lucide-react";
import { allRows, api, queryString } from "../api";
import { useAuth } from "../auth";
import { storedToCrore, storedToRupees } from "../money";
import { buildAnswers, DynamicFields } from "../components/DynamicFields";
import {
  Badge,
  Button,
  displayValue,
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
import type { Entry, FormDefinition, Page, Period, Row } from "../types";

function today() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}
export function DataEntryPage({
  module,
}: {
  module: "SCHEMES" | "MAJOR_WORKS";
}) {
  const { user } = useAuth();
  const [search] = useSearchParams();
  const cache = useQueryClient();
  const navigate = useNavigate();
  const assignments = user!.assignments.filter(
    (item) => item.module === module,
  );
  const [unit, setUnit] = useState(
    search.get("unit_id") ||
      (assignments.length === 1 ? assignments[0].unit_id : ""),
  );
  const [scheme, setScheme] = useState("");
  const [category, setCategory] = useState("");
  const [project, setProject] = useState(search.get("project_id") || "");
  const [period, setPeriod] = useState("");
  const [asOf, setAsOf] = useState(today());
  const [values, setValues] = useState<Row>({});
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState("");
  const [projectError, setProjectError] = useState<unknown>();
  const [error, setError] = useState<unknown>();
  const [success, setSuccess] = useState("");
  const periods = useQuery({
    queryKey: ["my-periods"],
    enabled: assignments.length > 0,
    queryFn: ({ signal }) =>
      api<Period[]>("/api/my/reporting-periods/", { signal }),
  });
  const schemes = useQuery({
    queryKey: ["assigned-schemes", unit, category],
    enabled: module === "SCHEMES" && !!unit,
    queryFn: ({ signal }) =>
      api<Row[]>(
        "/api/my/schemes/" + queryString({ unit_id: unit, category }),
        { signal },
      ),
  });
  const projects = useQuery({
    queryKey: ["my-project-options"],
    enabled: module === "MAJOR_WORKS" && !!unit,
    queryFn: ({ signal }) => allRows("/api/my/major-works/projects/", signal),
  });
  const form = useQuery({
    queryKey: ["entry-form", module, scheme, unit],
    enabled: !!unit && (module === "MAJOR_WORKS" || !!scheme),
    queryFn: ({ signal }) =>
      api<FormDefinition>(
        module === "SCHEMES"
          ? `/api/my/schemes/${scheme}/form/`
          : "/api/my/major-works/form/",
        { signal },
      ),
  });
  const existing = useQuery({
    queryKey: ["existing-entry", unit, scheme, project, period],
    enabled:
      !!unit && !!period && (module === "SCHEMES" ? !!scheme : !!project),
    queryFn: ({ signal }) =>
      api<Page<Entry>>(
        "/api/my/entries/" +
          queryString({
            unit_id: unit,
            period_id: period,
            ...(module === "SCHEMES"
              ? { scheme_id: scheme }
              : { project_id: project }),
          }),
        { signal },
      ),
  });
  const selectedPeriod = periods.data?.find((item) => item.id === period);
  const selectedAssignment = assignments.find((item) => item.unit_id === unit);
  useEffect(() => {
    setValues({});
    setError(undefined);
    setSuccess("");
  }, [scheme, unit, module, form.data?.form_version_id]);
  if (!assignments.length)
    return (
      <Empty
        title="No assignment for this module"
        description="Ask the administrator to assign your account to the appropriate department or Major Works unit."
      />
    );
  async function createProject(event: FormEvent) {
    event.preventDefault();
    if (creating) return;
    const name = newProjectName.trim();
    if (!name) {
      setProjectError(new Error("Enter a project name."));
      return;
    }
    setCreating(true);
    setProjectError(undefined);
    try {
      const created = await api<Row>("/api/my/major-works/projects/", {
        method: "POST",
        body: { unit_id: unit, name },
      });
      await cache.invalidateQueries({ queryKey: ["my-project-options"] });
      setProject(created.id);
      setValues({});
      setNewProjectOpen(false);
      setNewProjectName("");
      await cache.invalidateQueries({ queryKey: ["my-projects"] });
      setSuccess(
        `Project “${created.name}” created. Complete the shared form and save its report.`,
      );
    } catch (error) {
      setProjectError(error);
    } finally {
      setCreating(false);
    }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!form.data || !selectedPeriod) return;
    setBusy(true);
    setError(undefined);
    try {
      const entry = await api<Entry>("/api/my/entries/", {
        method: "POST",
        body: {
          unit_id: unit,
          ...(module === "SCHEMES"
            ? { scheme_id: scheme }
            : { project_id: project }),
          form_version_id: form.data.form_version_id,
          period_id: period,
          as_of_date: asOf,
          values: buildAnswers(form.data.fields, values),
        },
      });
      await cache.invalidateQueries();
      navigate(`/entries/${entry.id}`, { state: { saved: true } });
    } catch (error) {
      setError(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow={
          module === "SCHEMES"
            ? "DEPARTMENT REPORTING"
            : "SHARED MAJOR WORKS FORM"
        }
        title={
          module === "SCHEMES" ? "Scheme data entry" : "Major Works data entry"
        }
        description="Choose a reporting scope and record the parameters configured for your form."
        actions={
          <Link className="button secondary" to="/entries">
            View saved entries
          </Link>
        }
      />
      <ErrorNotice
        error={
          error ||
          periods.error ||
          schemes.error ||
          projects.error ||
          form.error ||
          existing.error
        }
      />
      {success && <Notice success>{success}</Notice>}
      {selectedAssignment && (
        <div className="context-strip">
          <BuildingIcon />
          <div>
            <strong>{selectedAssignment.unit_name}</strong>
            <span>{selectedAssignment.department_name}</span>
          </div>
          <Badge tone={module === "SCHEMES" ? "green" : "orange"}>
            {module === "SCHEMES" ? "Schemes" : "Major Works"}
          </Badge>
        </div>
      )}
      <form onSubmit={submit}>
        <Panel
          title="Reporting scope"
          description="Only your assigned departments, units and projects are available."
        >
          <div className="form-grid">
            <FieldLabel label="Reporting unit" required>
              <select
                value={unit}
                required
                onChange={(e) => {
                  setUnit(e.target.value);
                  setScheme("");
                  setProject("");
                }}
              >
                <option value="">Select your reporting unit</option>
                {assignments.map((item) => (
                  <option key={item.unit_id} value={item.unit_id}>
                    {item.unit_name}
                  </option>
                ))}
              </select>
            </FieldLabel>
            {module === "SCHEMES" ? (
              <>
                <FieldLabel label="Scheme category">
                  <select
                    value={category}
                    onChange={(e) => {
                      setCategory(e.target.value);
                      setScheme("");
                    }}
                  >
                    <option value="">Central and State</option>
                    <option value="CENTRAL">Central scheme</option>
                    <option value="STATE">State scheme</option>
                  </select>
                </FieldLabel>
                <FieldLabel label="Assigned scheme" required>
                  <select
                    value={scheme}
                    required
                    disabled={!unit || schemes.isPending}
                    onChange={(e) => setScheme(e.target.value)}
                  >
                    <SelectOptions
                      rows={schemes.data}
                      empty={
                        schemes.isPending && unit
                          ? "Loading schemes…"
                          : "Select a scheme"
                      }
                    />
                  </select>
                </FieldLabel>
              </>
            ) : (
              <FieldLabel label="Project" required>
                <div className="input-with-action">
                  <select
                    value={project}
                    required
                    disabled={!unit}
                    onChange={(e) => {
                      setProject(e.target.value);
                      setValues({});
                    }}
                  >
                    <SelectOptions
                      rows={projects.data?.filter(
                        (item) => item.unit_id === unit && item.is_active,
                      )}
                      label={(row) =>
                        row.name ||
                        `Unnamed project · ${String(row.reference_code).slice(0, 8)}`
                      }
                      empty="Select an existing project"
                    />
                  </select>
                  <Button
                    variant="secondary"
                    loading={creating}
                    disabled={!unit}
                    onClick={() => {
                      setNewProjectName("");
                      setProjectError(undefined);
                      setNewProjectOpen(true);
                    }}
                  >
                    <Plus size={16} />
                    New project
                  </Button>
                </div>
                <small>
                  Project details are entered in the dynamic form below.
                </small>
              </FieldLabel>
            )}
            <FieldLabel label="Reporting period" required>
              <select
                value={period}
                required
                onChange={(e) => {
                  const next = periods.data?.find(
                    (item) => item.id === e.target.value,
                  );
                  setPeriod(e.target.value);
                  if (next)
                    setAsOf(
                      today() < next.start_date
                        ? next.start_date
                        : today() > next.end_date
                          ? next.end_date
                          : today(),
                    );
                }}
              >
                <option value="">Select a reporting period</option>
                {periods.data?.map((item) => (
                  <option
                    key={item.id}
                    value={item.id}
                    disabled={!item.is_open}
                  >
                    {item.name}
                    {!item.is_open ? " (closed)" : ""}
                  </option>
                ))}
              </select>
            </FieldLabel>
            <FieldLabel
              label="As of date"
              required
              hint="The date must fall within the selected reporting period."
            >
              <input
                type="date"
                required
                value={asOf}
                min={selectedPeriod?.start_date}
                max={selectedPeriod?.end_date}
                onChange={(e) => setAsOf(e.target.value)}
              />
            </FieldLabel>
          </div>
        </Panel>
        <Panel
          title="Monitoring parameters"
          description={
            form.data
              ? `${form.data.name} · Version ${form.data.version_number}`
              : "Choose a scheme or reporting unit to load the dynamic form."
          }
          actions={
            form.data && (
              <Badge tone={form.data.status === "ACTIVE" ? "green" : "orange"}>
                {form.data.status}
              </Badge>
            )
          }
        >
          {form.isFetching ? (
            <Loading label="Loading the configured parameters…" />
          ) : !form.data ? (
            <Empty
              title="Your form will appear here"
              description={
                module === "SCHEMES"
                  ? "Select a reporting unit and scheme above."
                  : "Select a reporting unit above."
              }
            />
          ) : (
            <>
              {!form.data.can_create_entries && (
                <Notice>
                  This form is available for preview. Contact the administrator
                  to activate the configuration before saving new data.
                </Notice>
              )}
              {!form.data.fields.length ? (
                <Empty
                  title="No parameters configured"
                  description="The administrator must add and activate the form parameters."
                />
              ) : (
                <DynamicFields
                  fields={form.data.fields}
                  values={values}
                  disabled={!form.data.can_create_entries}
                  onChange={(id, value) =>
                    setValues((current) => ({ ...current, [id]: value }))
                  }
                />
              )}
            </>
          )}
          {existing.data?.results[0] && (
            <Notice>
              A report already exists for this scope and period.{" "}
              <Link to={`/entries/${existing.data.results[0].id}`}>
                Open the existing entry to update it.
              </Link>
            </Notice>
          )}
          <div className="form-actions between">
            <p className="muted">
              Saved data is immediately available to the administrator.
            </p>
            <Button
              type="submit"
              loading={busy}
              disabled={
                !form.data?.can_create_entries ||
                !selectedPeriod?.is_open ||
                !!existing.data?.count ||
                !unit ||
                (module === "SCHEMES" ? !scheme : !project) ||
                existing.isFetching
              }
            >
              <Save size={16} />
              Save reporting data
            </Button>
          </div>
        </Panel>
      </form>
      {newProjectOpen && (
        <Modal
          title="New project"
          onClose={() => {
            if (!creating) setNewProjectOpen(false);
          }}
        >
          <form onSubmit={createProject}>
            <p className="muted">
              Create a separate work under{" "}
              {selectedAssignment?.unit_name || "your reporting unit"}. Use an
              existing project when updating the same work.
            </p>
            <FieldLabel label="Project name" required>
              <input
                autoFocus
                required
                maxLength={255}
                value={newProjectName}
                placeholder="For example, Canal renovation"
                onChange={(event) => setNewProjectName(event.target.value)}
              />
            </FieldLabel>
            <ErrorNotice error={projectError} />
            <div className="form-actions">
              <Button type="submit" loading={creating}>
                Create project
              </Button>
              <Button
                variant="secondary"
                disabled={creating}
                onClick={() => setNewProjectOpen(false)}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
function BuildingIcon() {
  return (
    <span className="context-icon">
      <Save size={20} />
    </span>
  );
}

export function EntriesPage() {
  const [page, setPage] = useState(1);
  const [period, setPeriod] = useState("");
  const [unit, setUnit] = useState("");
  const { user } = useAuth();
  const periods = useQuery({
    queryKey: ["my-periods"],
    enabled: !!user?.assignments.length,
    queryFn: ({ signal }) =>
      api<Period[]>("/api/my/reporting-periods/", { signal }),
  });
  const entries = useQuery({
    queryKey: ["my-entries", page, period, unit],
    enabled: !!user?.assignments.length,
    queryFn: ({ signal }) =>
      api<Page<Entry>>(
        "/api/my/entries/" +
          queryString({ page, period_id: period, unit_id: unit }),
        { signal },
      ),
  });
  const uniqueUnits = [
    ...new Map(user?.assignments.map((item) => [item.unit_id, item])).values(),
  ];
  return (
    <>
      <PageHeading
        title="Saved entries"
        description="Review and update reporting data from your assigned workspaces."
      />
      <ErrorNotice error={entries.error || periods.error} />
      <Panel>
        <div className="filter-grid two">
          <FieldLabel label="Reporting period">
            <select
              value={period}
              onChange={(e) => {
                setPeriod(e.target.value);
                setPage(1);
              }}
            >
              <SelectOptions
                rows={periods.data}
                empty="All reporting periods"
              />
            </select>
          </FieldLabel>
          <FieldLabel label="Reporting unit">
            <select
              value={unit}
              onChange={(e) => {
                setUnit(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All assigned units</option>
              {uniqueUnits.map((item) => (
                <option key={item.unit_id} value={item.unit_id}>
                  {item.unit_name}
                </option>
              ))}
            </select>
          </FieldLabel>
        </div>
      </Panel>
      <Panel title="Entry register">
        {!user?.assignments.length ? (
          <Empty
            title="No active assignment"
            description="Contact your administrator to enable a reporting workspace."
          />
        ) : entries.isPending ? (
          <Loading />
        ) : entries.data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Module</th>
                    <th>Period</th>
                    <th>As of date</th>
                    <th>Revision</th>
                    <th>Updated</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {entries.data.results.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <Badge tone={item.scheme_id ? "green" : "orange"}>
                          {item.scheme_id ? "Schemes" : "Major Works"}
                        </Badge>
                      </td>
                      <td>
                        {periods.data?.find(
                          (period) => period.id === item.period_id,
                        )?.name || "Reporting period"}
                      </td>
                      <td>{formatDate(item.as_of_date)}</td>
                      <td>{item.revision}</td>
                      <td>{formatDate(item.updated_at, true)}</td>
                      <td>
                        <Link className="text-link" to={`/entries/${item.id}`}>
                          Open entry
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination data={entries.data} page={page} setPage={setPage} />
          </>
        ) : (
          <Empty
            title="No entries found"
            description="Saved reports will appear here after data is entered for an open reporting period."
          />
        )}
      </Panel>
    </>
  );
}
export function EntryDetailPage() {
  const { id } = useParams();
  const cache = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState<Row>({});
  const [asOf, setAsOf] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [saved, setSaved] = useState(false);
  const entry = useQuery({
    queryKey: ["entry", id],
    queryFn: ({ signal }) => api<Entry>(`/api/my/entries/${id}/`, { signal }),
  });
  useEffect(() => {
    setEditing(false);
    setValues({});
    setError(undefined);
    setSaved(false);
  }, [id]);
  const periods = useQuery({
    queryKey: ["my-periods"],
    queryFn: ({ signal }) =>
      api<Period[]>("/api/my/reporting-periods/", { signal }),
  });
  const period = periods.data?.find(
    (item) => item.id === entry.data?.period_id,
  );
  function edit() {
    if (!entry.data) return;
    setValues(
      Object.fromEntries(
        entry.data.values.map((item) => {
          const field = entry.data?.form?.fields.find(
            (field) => field.id === item.field_id,
          );
          return [
            item.field_id,
            field ? storedToRupees(field, item.value) : item.value,
          ];
        }),
      ),
    );
    setAsOf(entry.data.as_of_date);
    setRevision(entry.data.revision);
    setEditing(true);
    setError(undefined);
    setSaved(false);
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!entry.data?.form) return;
    setBusy(true);
    setError(undefined);
    try {
      await api(`/api/my/entries/${id}/`, {
        method: "PATCH",
        body: {
          revision,
          as_of_date: asOf,
          values: buildAnswers(entry.data.form.fields, values, true),
        },
      });
      setEditing(false);
      setSaved(true);
      await cache.invalidateQueries();
    } catch (error) {
      setError(error);
    } finally {
      setBusy(false);
    }
  }
  if (entry.isPending) return <Loading />;
  return (
    <>
      <PageHeading
        eyebrow="SAVED REPORT"
        title={entry.data?.form?.name || "Entry details"}
        description={
          entry.data
            ? `Revision ${entry.data.revision} · Last updated ${formatDate(entry.data.updated_at, true)}`
            : ""
        }
        actions={
          <Link className="button secondary" to="/entries">
            Back to entries
          </Link>
        }
      />
      <ErrorNotice
        error={error || entry.error || periods.error}
        onRetry={() => {
          void entry.refetch();
          void periods.refetch();
        }}
      />
      {saved && <Notice success>Your changes were saved successfully.</Notice>}
      {entry.data && (
        <>
          <div className="context-strip">
            <div>
              <strong>{period?.name || "Reporting period"}</strong>
              <span>
                As of {formatDate(entry.data.as_of_date)} · Historical form
                version {entry.data.form?.version_number}
              </span>
            </div>
            <Badge tone={period?.is_open ? "green" : "neutral"}>
              {period?.is_open ? "Period open" : "Period closed"}
            </Badge>
          </div>
          <Panel
            title="Reported parameters"
            actions={
              !editing && (
                <Button
                  variant="secondary"
                  onClick={edit}
                  disabled={!period?.is_open}
                >
                  Edit entry
                </Button>
              )
            }
          >
            {editing && entry.data.form ? (
              <form onSubmit={save}>
                <FieldLabel label="As of date" required>
                  <input
                    type="date"
                    value={asOf}
                    min={period?.start_date}
                    max={period?.end_date}
                    required
                    onChange={(e) => setAsOf(e.target.value)}
                  />
                </FieldLabel>
                <hr />
                <DynamicFields
                  fields={entry.data.form.fields}
                  values={values}
                  onChange={(field, value) =>
                    setValues((current) => ({ ...current, [field]: value }))
                  }
                />
                <div className="form-actions">
                  <Button type="submit" loading={busy}>
                    Save changes
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() => {
                      setEditing(false);
                      setError(undefined);
                    }}
                  >
                    Cancel
                  </Button>
                </div>
                <p className="muted">
                  If another user updated this entry, reload the latest revision
                  before editing again.
                </p>
              </form>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Parameter</th>
                      <th>Reported value</th>
                      <th>Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entry.data.form?.fields.map((field) => {
                      const value = entry.data!.values.find(
                        (answer) => answer.field_id === field.id,
                      )?.value;
                      return (
                        <tr key={field.id}>
                          <td>{field.label}</td>
                          <td className="preserve-lines">
                            {field.data_type === "SELECT"
                              ? field.options.find(
                                  (option) => option.value === value,
                                )?.label || displayValue(value)
                              : (storedToCrore(field, value) ??
                                displayValue(value))}
                          </td>
                          <td>
                            {field.is_monetary ? "₹ crore" : field.unit || "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </>
  );
}
export function ProjectsPage() {
  const [page, setPage] = useState(1);
  const projects = useQuery({
    queryKey: ["my-projects", page],
    queryFn: ({ signal }) =>
      api<Page>("/api/my/major-works/projects/" + queryString({ page }), {
        signal,
      }),
  });
  const { user } = useAuth();
  return (
    <>
      <PageHeading
        title="Major Works project register"
        description="Project identities belonging to your assigned units. Description, amount and status are recorded in their reporting entries."
        actions={
          <Link className="button primary" to="/entry/major-works">
            <Plus size={16} />
            Create project report
          </Link>
        }
      />
      <ErrorNotice error={projects.error} />
      <Panel title="Your assigned projects">
        {projects.isPending ? (
          <Loading />
        ) : projects.data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Project name</th>
                    <th>Unit</th>
                    <th>Created</th>
                    <th>Status</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {projects.data.results.map((project) => (
                    <tr key={project.id}>
                      <td className="break-word">
                        {project.name ||
                          `Unnamed project · ${String(project.reference_code).slice(0, 8)}`}
                      </td>
                      <td>
                        {user?.assignments.find(
                          (item) => item.unit_id === project.unit_id,
                        )?.unit_name || "Assigned unit"}
                      </td>
                      <td>{formatDate(project.created_at)}</td>
                      <td>
                        <Badge tone={project.is_active ? "green" : "neutral"}>
                          {project.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                      <td>
                        <Link
                          className="text-link"
                          to={`/entry/major-works?unit_id=${encodeURIComponent(project.unit_id)}&project_id=${encodeURIComponent(project.id)}`}
                        >
                          Enter report
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination data={projects.data} page={page} setPage={setPage} />
          </>
        ) : (
          <Empty
            title="No project identities yet"
            description="Start a Major Works report and create its project identity before entering the shared parameters."
          />
        )}
      </Panel>
    </>
  );
}
