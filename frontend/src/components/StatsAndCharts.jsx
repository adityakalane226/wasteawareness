function BarChartPanel({ title, data, colorMap = {} }) {
  const entries = Object.entries(data || {});
  const maxVal = Math.max(1, ...entries.map(([, val]) => val));

  return (
    <div className="panel">
      <h2>{title}</h2>
      {entries.map(([key, count]) => {
        const widthPct = Math.round((count / maxVal) * 100);
        const fill = colorMap[key] || "var(--primary)";
        return (
          <div className="bar-row" key={key}>
            <span className="bar-label">{key.replace("_", " ")}</span>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{ width: `${widthPct}%`, backgroundColor: fill }}
              />
            </div>
            <span className="bar-count">{count}</span>
          </div>
        );
      })}
    </div>
  );
}

export default function StatsAndCharts({ stats }) {
  if (!stats) return null;

  const total = stats.total_reports ?? 0;
  const reported = stats.by_status?.reported ?? 0;
  const inProgress = stats.by_status?.in_progress ?? 0;
  const resolved = stats.by_status?.resolved ?? 0;
  const criticalCount = stats.by_priority?.critical ?? 0;

  return (
    <>
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Total Reports</div>
          <div className="kpi-value">{total}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Open / Reported</div>
          <div className="kpi-value">{reported}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">In Progress</div>
          <div className="kpi-value">{inProgress}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Resolved</div>
          <div className="kpi-value">
            {resolved} ({stats.resolution_rate_percent}%)
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Critical Priority</div>
          <div className="kpi-value" style={{ color: "var(--critical)" }}>
            {criticalCount}
          </div>
        </div>
      </div>

      <div className="charts-grid">
        <BarChartPanel title="Reports by Waste Category" data={stats.by_category} />
        <BarChartPanel
          title="Reports by Priority"
          data={stats.by_priority}
          colorMap={{
            critical: "#c81e1e",
            high: "#d97706",
            medium: "#1d4ed8",
            low: "#4b5563"
          }}
        />
      </div>
    </>
  );
}
