import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { allRows, api, queryString } from "../api";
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
} from "../components/ui";
import type { Page, Row } from "../types";

export function EntryRecordsPage() {
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<Row>({});
  const [detail, setDetail] = useState<Row | null>(null);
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
    queryFn: ({ signal }) => allRows("/api/admin/reporting-periods/", signal),
  });
  const entries = useQuery({
    queryKey: ["admin-entry-records", page, filters],
    queryFn: ({ signal }) =>
      api<Page>("/api/admin/entries/" + queryString({ ...filters, page }), {
        signal,
      }),
  });
  const set = (key: string, value: string) => {
    setPage(1);
    setFilters((current) => ({ ...current, [key]: value }));
  };
  return (
    <>
      <PageHeading
        eyebrow="READ-ONLY ADMIN REGISTER"
        title="Entry records"
        description="Inspect saved entry values and revisions directly, without editing user-submitted data."
      />
      <ErrorNotice
        error={entries.error || units.error || schemes.error || periods.error}
      />
      <Panel>
        <div className="filter-grid">
          <FieldLabel label="Reporting unit">
            <select
              value={filters.unit_id || ""}
              onChange={(e) => set("unit_id", e.target.value)}
            >
              <SelectOptions rows={units.data} empty="All units" />
            </select>
          </FieldLabel>
          <FieldLabel label="Scheme">
            <select
              value={filters.scheme_id || ""}
              onChange={(e) => set("scheme_id", e.target.value)}
            >
              <SelectOptions
                rows={schemes.data}
                empty="All schemes and Major Works"
              />
            </select>
          </FieldLabel>
          <FieldLabel label="Reporting period">
            <select
              value={filters.period_id || ""}
              onChange={(e) => set("period_id", e.target.value)}
            >
              <SelectOptions rows={periods.data} empty="All periods" />
            </select>
          </FieldLabel>
        </div>
      </Panel>
      <Panel title="Saved entry records">
        {entries.isPending ? (
          <Loading />
        ) : entries.data?.results.length ? (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Unit</th>
                    <th>Scheme / module</th>
                    <th>Period</th>
                    <th>As of date</th>
                    <th>Revision</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {entries.data.results.map((row) => (
                    <tr key={row.id}>
                      <td>
                        {units.data?.find((unit) => unit.id === row.unit_id)
                          ?.name || "Reporting unit"}
                      </td>
                      <td>
                        {schemes.data?.find(
                          (scheme) => scheme.id === row.scheme_id,
                        )?.name || <Badge tone="orange">Major Works</Badge>}
                      </td>
                      <td>
                        {periods.data?.find(
                          (period) => period.id === row.period_id,
                        )?.name || "Reporting period"}
                      </td>
                      <td>{formatDate(row.as_of_date)}</td>
                      <td>{row.revision}</td>
                      <td>
                        <Button variant="ghost" onClick={() => setDetail(row)}>
                          View values
                        </Button>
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
            title="No entry records found"
            description="User-entered data appears here immediately after saving."
          />
        )}
      </Panel>
      {detail && (
        <Modal title="Saved entry values" wide onClose={() => setDetail(null)}>
          <p className="muted">
            Revision {detail.revision} · As of {formatDate(detail.as_of_date)} ·
            Updated {formatDate(detail.updated_at, true)}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Parameter key</th>
                  <th>Saved value</th>
                </tr>
              </thead>
              <tbody>
                {detail.values.map((answer: Row) => (
                  <tr key={answer.field_id}>
                    <td>{answer.key}</td>
                    <td className="preserve-lines">
                      {answer.is_monetary && answer.value_crore !== null
                        ? `₹${answer.value_crore} crore`
                        : answer.value_label ?? displayValue(answer.value)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">
            Use Reports and exports for historical display labels, units and
            reporting basis.
          </p>
        </Modal>
      )}
    </>
  );
}
