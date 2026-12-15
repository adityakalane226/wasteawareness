import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchReports, fetchStats } from "./api";
import StatsAndCharts from "./components/StatsAndCharts";
import ReportCard from "./components/ReportCard";
import SubmitReportModal from "./components/SubmitReportModal";

export default function App() {
  const [reports, setReports] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [isModalOpen, setIsModalOpen] = useState(false);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [reportsRes, statsRes] = await Promise.all([
        fetchReports({
          status: statusFilter,
          priority: priorityFilter,
          category: categoryFilter
        }),
        fetchStats()
      ]);
      setReports(reportsRes.reports || []);
      setStats(statsRes);
    } catch (err) {
      setError(err.message || "Unable to connect to Waste to Awareness API.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, priorityFilter, categoryFilter]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const filteredReports = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return reports;
    return reports.filter(
      (r) =>
        r.report_id.toLowerCase().includes(q) ||
        r.location_name.toLowerCase().includes(q) ||
        r.description.toLowerCase().includes(q) ||
        r.user_id.toLowerCase().includes(q)
    );
  }, [reports, search]);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>Waste to Awareness</h1>
          <p>AI-Powered Waste Detection & Community Reporting Dashboard</p>
        </div>
        <div className="topbar-actions">
          <button type="button" className="btn btn-secondary" onClick={loadDashboard}>
            Refresh
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setIsModalOpen(true)}>
            + Report Waste
          </button>
        </div>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <StatsAndCharts stats={stats} />

      <section className="filter-bar">
        <input
          className="input"
          placeholder="Search by ID (WTA-...), location, description, or reporter..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="select"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          <option value="reported">Reported</option>
          <option value="in_progress">In Progress</option>
          <option value="resolved">Resolved</option>
          <option value="rejected">Rejected</option>
        </select>
        <select
          className="select"
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
        >
          <option value="">All Priorities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select
          className="select"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
        >
          <option value="">All Categories</option>
          <option value="plastic">Plastic</option>
          <option value="organic">Organic</option>
          <option value="metal">Metal</option>
          <option value="paper">Paper</option>
          <option value="electronic">Electronic</option>
          <option value="hazardous">Hazardous</option>
          <option value="general">General</option>
        </select>
      </section>

      {loading ? (
        <div className="panel">Loading waste reports...</div>
      ) : filteredReports.length === 0 ? (
        <div className="panel">
          No waste reports match your filters. Click <strong>+ Report Waste</strong> to submit one!
        </div>
      ) : (
        <section className="reports-grid">
          {filteredReports.map((report) => (
            <ReportCard
              key={report.report_id}
              report={report}
              onUpdated={() => loadDashboard()}
            />
          ))}
        </section>
      )}

      <SubmitReportModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onCreated={() => loadDashboard()}
      />
    </div>
  );
}
