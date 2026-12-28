import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Download, FileBarChart2, RotateCcw } from "lucide-react";
import { allRows, api, downloadReport, queryString } from "../api";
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
  PageHeading,
  Pagination,
  Panel,
  SelectOptions,
  Stat,
} from "../components/ui";
import type { Page, Period, Row } from "../types";

export function ReportsPage() {
  const [search] = useSearchParams();
  const [filters, setFilters] = useState<Row>({
    department_id: search.get("department_id") || "",
  });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<Row | null>(null);
  const [error, setError] = useState<unknown>();
  const [exporting, setExporting] = useState("");
  const departments = useQuery({
    queryKey: ["all-department-options"],
    queryFn: ({ signal }) => allRows("/api/admin/departments/", signal),
  });
  const units = useQuery({
    queryKey: ["all-unit-options"],
    queryFn: ({ signal }) => allRows("/api/admin/units/", signal),
  });
  const schemes = useQuery({
    queryKey: ["all-scheme-options"],
    queryFn: ({ signal }) => allRows("/api/admin/schemes/", signal),
  });
  const periods = useQuery({
    queryKey: ["periods"],
    queryFn: ({ signal }) =>
      api<Period[]>("/api/admin/reporting-periods/", { signal }),
  });
  const reportScope =
    filters.module === "SCHEMES"
      ? "schemes"
      : filters.module === "MAJOR_WORKS"
        ? "major-works"
        : "entries";
  const reports = useQuery({
    queryKey: ["admin-reports", filters, page],
    queryFn: ({ signal }) =>
      api<Page>(
        `/api/admin/reports/${reportScope}/` +
          queryString({ ...filters, page }),
        { signal },
      ),
  });
  const summary = useQuery({
    queryKey: ["report-summary", filters],
    queryFn: ({ signal }) =>
      api<Row>("/api/admin/reports/summary/" + queryString(filters), {
        signal,
      }),
  });
  function set(key: string, value: string) {
    setPage(1);
    setFilters((current) => {
      const next = { ...current, [key]: value };
      if (key === "department_id") {
        next.unit_id = "";
        next.scheme_id = "";
        next.project_id = "";
      }
      if (key === "module") {
        next.category = "";
        next.scheme_id = "";
        next.project_id = "";
        next.physical_status = "";
        next.status_field_key = "";
      }
      if (key === "scheme_id" && value) {
        next.project_id = "";
        next.physical_status = "";
        next.status_field_key = "";
      }
      if (key === "project_id" && value) {
        next.scheme_id = "";
        next.category = "";
      }
      return next;
    });
  }
  useEffect(() => {
    setPage(1);
  }, [filters]);
  async function exportFile(type: "pdf" | "csv" | "xlsx") {
    setExporting(type);
    setError(undefined);
    try {
      await downloadReport(
        `/api/admin/reports/${reportScope === "entries" ? "" : reportScope + "/"}export/` +
          queryString({ ...filters, file_type: type }),
      );
    } catch (error) {
      setError(error);
    } finally {
      setExporting("");
    }
  }
  const totals = summary.data?.totals;
  return (
    <>
      <PageHeading
        eyebrow="REPORTS AND ADMINISTRATION"
        title="Reports and exports"
        description="Generate filtered reports with the historical parameters recorded for every entry."
        actions={
          <>
            <Button
              variant="secondary"
              loading={exporting === "pdf"}
              disabled={!!exporting}
              onClick={() => {
                void exportFile("pdf");
              }}
            >
              <Download size={16} />
              PDF
            </Button>
            <Button
              variant="secondary"
              loading={exporting === "csv"}
              disabled={!!exporting}
              onClick={() => {
                void exportFile("csv");
              }}
            >
              <Download size={16} />
              CSV
            </Button>
            <Button
              loading={exporting === "xlsx"}
              disabled={!!exporting}
              onClick={() => {
                void exportFile("xlsx");
              }}
            >
              <Download size={16} />
              Export Excel
            </Button>
          </>
        }
      />
      <ErrorNotice
        error={
          error ||
          reports.error ||
          summary.error ||
          departments.error ||
          units.error ||
          schemes.error ||
          periods.error
        }
      />
      <Panel
        title="Report filters"
        description="Dates select the entry’s reporting date, not its creation date."
        actions={
          <Button
            variant="ghost"
            onClick={() => {
              setFilters({});
              setPage(1);
            }}
          >
            <RotateCcw size={15} />
            Clear filters
          </Button>
        }
      >
        <div className="filter-grid">
          <FieldLabel label="Department">
            <select
              value={filters.department_id || ""}
              onChange={(e) => set("department_id", e.target.value)}
            >
              <SelectOptions rows={departments.data} empty="All departments" />
            </select>
          </FieldLabel>
          <FieldLabel label="Reporting unit">
            <select
              value={filters.unit_id || ""}
              onChange={(e) => set("unit_id", e.target.value)}
            >
              <SelectOptions
                rows={units.data?.filter(
                  (unit) =>
                    !filters.department_id ||
                    unit.department_id === filters.department_id,
                )}
                empty="All units"
              />
            </select>
          </FieldLabel>
          <FieldLabel label="Module">
            <select
              value={filters.module || ""}
              onChange={(e) => set("module", e.target.value)}
            >
              <option value="">Schemes and Major Works</option>
              <option value="SCHEMES">Schemes</option>
              <option value="MAJOR_WORKS">Major Works</option>
            </select>
          </FieldLabel>
          <FieldLabel label="Reporting period">
            <select
              value={filters.period_id || ""}
              onChange={(e) => set("period_id", e.target.value)}
            >
              <SelectOptions
                rows={periods.data}
                empty="All reporting periods"
              />
            </select>
          </FieldLabel>
          <FieldLabel label="As of date from">
            <input
              type="date"
              value={filters.date_from || ""}
              max={filters.date_to || undefined}
              onChange={(e) => set("date_from", e.target.value)}
            />
          </FieldLabel>
          <FieldLabel label="As of date to">
            <input
              type="date"
              value={filters.date_to || ""}
              min={filters.date_from || undefined}
              onChange={(e) => set("date_to", e.target.value)}
            />
          </FieldLabel>
          {filters.module !== "MAJOR_WORKS" && (
            <>
              <FieldLabel label="Category">
                <select
                  value={filters.category || ""}
                  onChange={(e) => {
                    set("category", e.target.value);
                    set("scheme_id", "");
                  }}
                >
                  <option value="">Central and State</option>
                  <option value="CENTRAL">Central</option>
                  <option value="STATE">State</option>
                </select>
              </FieldLabel>
              <FieldLabel label="Scheme">
                <select
                  value={filters.scheme_id || ""}
                  onChange={(e) => set("scheme_id", e.target.value)}
                >
                  <SelectOptions
                    rows={schemes.data?.filter(
                      (scheme) =>
                        (!filters.department_id ||
                          scheme.department_id === filters.department_id) &&
                        (!filters.category ||
                          scheme.category === filters.category),
                    )}
                    empty="All schemes"
                  />
                </select>
              </FieldLabel>
            </>
          )}
          {filters.module === "MAJOR_WORKS" && (
            <>
              <FieldLabel
                label="Physical status code"
                hint="Use the stored SELECT option code from the shared form."
              >
                <input
                  value={filters.physical_status || ""}
                  onChange={(e) => {
                    const value = e.target.value;
                    setPage(1);
                    setFilters((current) => ({
                      ...current,
                      physical_status: value,
                      status_field_key: value
                        ? current.status_field_key || "physical_status"
                        : "",
                    }));
                  }}
                  placeholder="e.g. ONGOING"
                />
              </FieldLabel>
              <FieldLabel label="Status parameter key">
                <input
                  disabled={!filters.physical_status}
                  value={filters.status_field_key || ""}
                  onChange={(e) => set("status_field_key", e.target.value)}
                  placeholder="physical_status"
                />
              </FieldLabel>
              <FieldLabel
                label="Project ID"
                hint="Optional encrypted project identifier from a saved report."
              >
                <input
                  value={filters.project_id || ""}
                  onChange={(e) => set("project_id", e.target.value)}
                  placeholder="eid_…"
                />
              </FieldLabel>
            </>
          )}
        </div>
      </Panel>
      <div className="stats-grid three">
        <Stat
          label="Saved reports"
          value={totals?.entry_count}
          detail="Matching the selected filters"
          icon={<FileBarChart2 size={20} />}
        />
        <Stat
          label="Reporting units"
          value={totals?.unit_count}
          detail="Units with matching saved entries"
        />
        <Stat
          label="Unreported parameter values"
          value={totals?.not_reported_parameter_values}
          detail="Missing within the saved reports"
        />
      </div>
      <Panel
        title="Saved report register"
        description="All historical reports remain available, including inactive schemes."
      >
        {reports.isPending ? (
          <Loading />
        ) : reports.data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Department / unit</th>
                    <th>Scheme / project</th>
                    <th>Period</th>
                    <th>As of date</th>
                    <th>Parameters</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {reports.data.results.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <strong>{row.department_name}</strong>
                        <small>{row.unit_name}</small>
                      </td>
                      <td>
                        {row.scheme_name || "Major Works project"}
                        <small>
                          {row.scheme_name
                            ? row.category
                            : row.project_reference}
                        </small>
                      </td>
                      <td>{row.period_name}</td>
                      <td>{formatDate(row.as_of_date)}</td>
                      <td>
                        {row.reported_parameter_count} / {row.parameter_count}
                      </td>
                      <td>
                        <Button variant="ghost" onClick={() => setDetail(row)}>
                          View report
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination data={reports.data} page={page} setPage={setPage} />
          </>
        ) : (
          <Empty
            title="No saved reports match these filters"
            description="Reports appear after assigned users save data. Try another period or clear the filters."
          />
        )}
      </Panel>
      <p className="muted">
        Indicator values are not automatically added across schemes, units,
        currencies or cumulative reporting periods. Downloads include all
        matching entries, across every page.
      </p>
      {detail && (
        <Modal
          title={detail.scheme_name || "Major Works report"}
          wide
          onClose={() => setDetail(null)}
        >
          <div className="report-meta">
            <div>
              <span>Department</span>
              <strong>{detail.department_name}</strong>
            </div>
            <div>
              <span>Unit</span>
              <strong>{detail.unit_name}</strong>
            </div>
            <div>
              <span>Reporting period</span>
              <strong>{detail.period_name}</strong>
            </div>
            <div>
              <span>Historical form</span>
              <strong>
                Version {detail.version_number} · Entry revision{" "}
                {detail.revision}
              </strong>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Parameter</th>
                  <th>Reported value</th>
                  <th>Unit / basis</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {detail.parameters.map((field: Row) => (
                  <tr key={field.field_id}>
                    <td>{field.label}</td>
                    <td className="preserve-lines">
                      {field.value_label ??
                        displayValue(
                          field.is_monetary ? field.value_crore : field.value,
                        )}
                    </td>
                    <td>
                      {field.is_monetary ? "₹ crore" : field.unit || "—"}
                      <small>{field.measurement_basis}</small>
                    </td>
                    <td>
                      <Badge
                        tone={
                          field.value_status === "REPORTED"
                            ? "green"
                            : "neutral"
                        }
                      >
                        {field.value_status === "REPORTED"
                          ? "Reported"
                          : "Not reported"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="detail-footer">
            Last updated by {detail.updated_by_username} ·{" "}
            {formatDate(detail.updated_at, true)}
          </div>
        </Modal>
      )}
    </>
  );
}
