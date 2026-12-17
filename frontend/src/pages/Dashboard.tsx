import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Building2,
  ClipboardCheck,
  FileBarChart2,
  FolderKanban,
  Network,
  Plus,
  Users,
} from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import {
  Badge,
  Empty,
  ErrorNotice,
  formatDate,
  Loading,
  PageHeading,
  Panel,
  Stat,
} from "../components/ui";
import type { Page, Period, Row } from "../types";

export function Dashboard() {
  const { user } = useAuth();
  return user?.role === "ADMIN" ? <AdminDashboard /> : <UserDashboard />;
}
function AdminDashboard() {
  const [period, setPeriod] = useState("");
  const periods = useQuery({
    queryKey: ["periods"],
    queryFn: ({ signal }) =>
      api<Period[]>("/api/admin/reporting-periods/", { signal }),
  });
  const summary = useQuery({
    queryKey: ["report-summary", period],
    queryFn: ({ signal }) =>
      api<Row>(
        `/api/admin/reports/summary/${period ? `?period_id=${encodeURIComponent(period)}` : ""}`,
        { signal },
      ),
  });
  const configuration = useQuery({
    queryKey: ["configuration-counts"],
    queryFn: async ({ signal }) => {
      const [departments, units, schemes, accounts] = await Promise.all(
        ["departments", "units", "schemes", "accounts"].map((resource) =>
          api<Page>(`/api/admin/${resource}/`, { signal }),
        ),
      );
      return {
        departments: departments.count,
        units: units.count,
        schemes: schemes.count,
        accounts: accounts.count,
      };
    },
  });
  const totals = summary.data?.totals;
  return (
    <>
      <PageHeading
        eyebrow="DISTRICT ADMINISTRATION"
        title="South 24 Parganas dashboard"
        description="Monitor saved scheme and Major Works reports across your reporting units."
        actions={
          <>
            <Link className="button secondary" to="/admin/reports">
              <FileBarChart2 size={16} />
              View reports
            </Link>
            <Link className="button primary" to="/admin/accounts">
              <Plus size={16} />
              Create account
            </Link>
          </>
        }
      />
      <ErrorNotice
        error={configuration.error || summary.error || periods.error}
        onRetry={() => {
          void summary.refetch();
          void configuration.refetch();
          void periods.refetch();
        }}
      />
      <div className="period-strip">
        <div>
          <span className="eyebrow">REPORTING SCOPE</span>
          <strong>
            {period
              ? periods.data?.find((item) => item.id === period)?.name
              : "All reporting periods"}
          </strong>
        </div>
        <label className="inline-filter">
          Reporting period
          <select value={period} onChange={(e) => setPeriod(e.target.value)}>
            <option value="">All reporting periods</option>
            {periods.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="stats-grid">
        <Stat
          label="Departments"
          value={configuration.data?.departments}
          detail="Configured in the portal"
          icon={<Building2 size={20} />}
        />
        <Stat
          label="Reporting units"
          value={configuration.data?.units}
          detail="Schemes and Major Works"
          icon={<Network size={20} />}
        />
        <Stat
          label="Schemes"
          value={configuration.data?.schemes}
          detail="Central and State"
          icon={<FolderKanban size={20} />}
        />
        <Stat
          label="Saved reports"
          value={totals?.entry_count}
          detail="Within the selected scope"
          icon={<ClipboardCheck size={20} />}
        />
      </div>
      <div className="dashboard-columns">
        <Panel
          title="Department reporting activity"
          description="Counts of saved reports, without combining indicator values."
          actions={
            <Link to="/admin/reports" className="text-link">
              View all reports
            </Link>
          }
        >
          {summary.isPending ? (
            <Loading />
          ) : summary.data?.by_department.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Department</th>
                    <th className="number">Reports</th>
                    <th className="number">Units reporting</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {summary.data.by_department.map((row: Row) => (
                    <tr key={row.department_id}>
                      <td>
                        <strong>{row.department_name}</strong>
                      </td>
                      <td className="number">{row.report_count}</td>
                      <td className="number">{row.unit_count}</td>
                      <td>
                        <Link
                          className="text-link"
                          to={`/admin/reports?department_id=${encodeURIComponent(row.department_id)}`}
                        >
                          View
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="Reports will appear here"
              description="Activate the required forms, open a reporting period, and let assigned users save their entries."
              action={
                <Link to="/admin/templates" className="button secondary">
                  Review form configurations
                </Link>
              }
            />
          )}
        </Panel>
        <Panel
          title="Workspace shortcuts"
          description="Manage the setup that keeps reporting moving."
        >
          <div className="shortcut-list">
            <Link to="/admin/accounts">
              <Users size={19} />
              <div>
                <strong>User creation</strong>
                <span>Create an account and assign its workspace</span>
              </div>
            </Link>
            <Link to="/admin/schemes">
              <FolderKanban size={19} />
              <div>
                <strong>Schemes and parameters</strong>
                <span>Configure dynamic input fields</span>
              </div>
            </Link>
            <Link to="/admin/periods">
              <ClipboardCheck size={19} />
              <div>
                <strong>Reporting periods</strong>
                <span>Open or close entry windows</span>
              </div>
            </Link>
            <Link to="/admin/reports">
              <FileBarChart2 size={19} />
              <div>
                <strong>Reports and exports</strong>
                <span>Download CSV and Excel reports</span>
              </div>
            </Link>
          </div>
        </Panel>
      </div>
      <div className="stats-grid three">
        <Stat
          label="Scheme reports"
          value={totals?.scheme_report_count}
          detail="Saved records in this scope"
        />
        <Stat
          label="Major Works reports"
          value={totals?.major_works_report_count}
          detail="Saved project reports in this scope"
        />
        <Stat
          label="Unreported parameter values"
          value={totals?.not_reported_parameter_values}
          detail="Missing values within saved entries"
        />
      </div>
    </>
  );
}
function UserDashboard() {
  const { user } = useAuth();
  const assigned = !!user?.assignments.length;
  const modules = new Set(user?.assignments.map((item) => item.module));
  const entries = useQuery({
    queryKey: ["my-entries", "dashboard"],
    enabled: assigned,
    queryFn: ({ signal }) => api<Page>("/api/my/entries/", { signal }),
  });
  const periods = useQuery({
    queryKey: ["my-periods"],
    enabled: assigned,
    queryFn: ({ signal }) =>
      api<Period[]>("/api/my/reporting-periods/", { signal }),
  });
  return (
    <>
      <PageHeading
        eyebrow="YOUR REPORTING WORKSPACE"
        title="Dashboard"
        description={`Welcome, ${user?.username}. Record and review data for your assigned departments and units.`}
      />
      <ErrorNotice error={entries.error || periods.error} />
      <div className="stats-grid three">
        <Stat
          label="Active assignments"
          value={user?.assignments.length}
          detail="Your effective workspaces"
          icon={<Building2 size={20} />}
        />
        <Stat
          label="Saved entries"
          value={entries.data?.count ?? (assigned ? "—" : 0)}
          detail="Across your assigned workspaces"
          icon={<FileBarChart2 size={20} />}
        />
        <Stat
          label="Open reporting periods"
          value={
            periods.data?.filter((item) => item.is_open).length ??
            (assigned ? "—" : 0)
          }
          detail="Available for data entry"
          icon={<ClipboardCheck size={20} />}
        />
      </div>
      <Panel
        title="Your assigned workspaces"
        description="Your access is managed by the district administrator."
      >
        {!assigned ? (
          <Empty
            title="No active assignment"
            description="Contact the administrator to assign your account to a department or Major Works unit."
          />
        ) : (
          <div className="assignment-grid">
            {user?.assignments.map((item) => (
              <div
                className="assignment-card"
                key={`${item.unit_id}-${item.module}`}
              >
                <Badge tone={item.module === "SCHEMES" ? "green" : "orange"}>
                  {item.module === "SCHEMES" ? "Schemes" : "Major Works"}
                </Badge>
                <h3>{item.unit_name}</h3>
                <p>{item.department_name}</p>
                <Link
                  className="button secondary"
                  to={
                    item.module === "SCHEMES"
                      ? `/entry/schemes?unit_id=${encodeURIComponent(item.unit_id)}`
                      : `/entry/major-works?unit_id=${encodeURIComponent(item.unit_id)}`
                  }
                >
                  Enter reporting data
                </Link>
              </div>
            ))}
          </div>
        )}
      </Panel>
      {assigned && (
        <Panel
          title="Recent saved entries"
          actions={
            <Link to="/entries" className="text-link">
              View all entries
            </Link>
          }
        >
          {entries.isPending ? (
            <Loading />
          ) : entries.data?.results.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Module</th>
                    <th>As of date</th>
                    <th>Revision</th>
                    <th>Updated</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {entries.data.results.slice(0, 5).map((row) => (
                    <tr key={row.id}>
                      <td>{row.scheme_id ? "Schemes" : "Major Works"}</td>
                      <td>{formatDate(row.as_of_date)}</td>
                      <td>{row.revision}</td>
                      <td>{formatDate(row.updated_at, true)}</td>
                      <td>
                        <Link to={`/entries/${row.id}`} className="text-link">
                          Open entry
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="No saved entries yet"
              description="Choose one of your assigned workspaces to create your first report."
              action={
                <Link
                  className="button primary"
                  to={
                    modules.has("SCHEMES")
                      ? "/entry/schemes"
                      : "/entry/major-works"
                  }
                >
                  Enter data
                </Link>
              }
            />
          )}
        </Panel>
      )}
    </>
  );
}
