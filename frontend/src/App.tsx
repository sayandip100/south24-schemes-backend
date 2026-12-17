import { Component, type ErrorInfo, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { Empty, Loading } from "./components/ui";
import { LoginPage, PasswordPage } from "./pages/AuthPages";
import { Dashboard } from "./pages/Dashboard";
import {
  DataEntryPage,
  EntriesPage,
  EntryDetailPage,
  ProjectsPage,
} from "./pages/DataEntry";
import { ManagementPage } from "./pages/Management";
import {
  FormBuilderPage,
  SchemesPage,
  TemplatesPage,
} from "./pages/FormManagement";
import { ReportsPage } from "./pages/Reports";
import { EntryRecordsPage } from "./pages/EntryRecords";

class ErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(_error: Error, _info: ErrorInfo) {
    /* Do not log user-entered data or credential state. */
  }
  render() {
    return this.state.failed ? (
      <div className="fatal-error">
        <h1>This page could not be displayed</h1>
        <p>
          Reload the page to restore the workspace. Unsaved changes may need to
          be entered again.
        </p>
        <button
          className="button primary"
          onClick={() => window.location.reload()}
        >
          Reload workspace
        </button>
      </div>
    ) : (
      this.props.children
    );
  }
}
function Admin({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user?.role === "ADMIN" ? (
    children
  ) : (
    <Empty
      title="Administrator access required"
      description="Use your assigned reporting workspace from the sidebar."
    />
  );
}
function DataUser({
  children,
  module,
}: {
  children: ReactNode;
  module?: string;
}) {
  const { user } = useAuth();
  return user?.role === "USER" &&
    (!module || user.assignments.some((item) => item.module === module)) ? (
    children
  ) : (
    <Empty
      title="This module is not assigned to your account"
      description="Contact the administrator if you need additional access."
    />
  );
}
function SessionRoutes() {
  const { user, loading } = useAuth();
  if (loading)
    return (
      <div className="app-loading">
        <Loading label="Checking your session…" />
      </div>
    );
  if (!user)
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  if (user.must_change_password)
    return (
      <Routes>
        <Route path="/change-password" element={<PasswordPage />} />
        <Route path="*" element={<Navigate to="/change-password" replace />} />
      </Routes>
    );
  return (
    <Routes>
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="change-password" element={<PasswordPage />} />
        <Route
          path="entry/schemes"
          element={
            <DataUser module="SCHEMES">
              <DataEntryPage key="SCHEMES" module="SCHEMES" />
            </DataUser>
          }
        />
        <Route
          path="entry/major-works"
          element={
            <DataUser module="MAJOR_WORKS">
              <DataEntryPage key="MAJOR_WORKS" module="MAJOR_WORKS" />
            </DataUser>
          }
        />
        <Route
          path="entries"
          element={
            <DataUser>
              <EntriesPage />
            </DataUser>
          }
        />
        <Route
          path="entries/:id"
          element={
            <DataUser>
              <EntryDetailPage />
            </DataUser>
          }
        />
        <Route
          path="projects"
          element={
            <DataUser module="MAJOR_WORKS">
              <ProjectsPage />
            </DataUser>
          }
        />
        {(
          [
            "departments",
            "units",
            "accounts",
            "assignments",
            "periods",
          ] as const
        ).map((resource) => (
          <Route
            key={resource}
            path={`admin/${resource}`}
            element={
              <Admin>
                <ManagementPage key={resource} resource={resource} />
              </Admin>
            }
          />
        ))}
        <Route
          path="admin/schemes"
          element={
            <Admin>
              <SchemesPage />
            </Admin>
          }
        />
        <Route
          path="admin/templates"
          element={
            <Admin>
              <TemplatesPage />
            </Admin>
          }
        />
        <Route
          path="admin/forms/:templateId"
          element={
            <Admin>
              <FormBuilderPage />
            </Admin>
          }
        />
        <Route
          path="admin/reports"
          element={
            <Admin>
              <ReportsPage />
            </Admin>
          }
        />
        <Route
          path="admin/entries"
          element={
            <Admin>
              <EntryRecordsPage />
            </Admin>
          }
        />
        <Route
          path="*"
          element={
            <Empty
              title="Page not found"
              description="Select an available page from the workspace navigation."
            />
          }
        />
      </Route>
    </Routes>
  );
}
export function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <SessionRoutes />
      </AuthProvider>
    </ErrorBoundary>
  );
}
