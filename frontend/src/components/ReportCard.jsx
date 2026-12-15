import { useState } from "react";
import { fetchReportVoice, resolveMediaUrl, updateReportStatus } from "../api";

const STATUS_OPTIONS = [
  { value: "reported", label: "Reported" },
  { value: "in_progress", label: "In Progress" },
  { value: "resolved", label: "Resolved" },
  { value: "rejected", label: "Rejected" }
];

export default function ReportCard({ report, onUpdated }) {
  const [selectedStatus, setSelectedStatus] = useState(report.status);
  const [notes, setNotes] = useState(report.resolution_notes || "");
  const [saving, setSaving] = useState(false);
  const [voiceInfo, setVoiceInfo] = useState(null);
  const [loadingVoice, setLoadingVoice] = useState(false);
  const [cardError, setCardError] = useState("");

  const imageSrc = resolveMediaUrl(report.image_url);

  const handleStatusSave = async () => {
    setSaving(true);
    setCardError("");
    try {
      const updated = await updateReportStatus(report.report_id, selectedStatus, notes);
      onUpdated(updated);
    } catch (err) {
      setCardError(err.message || "Failed to update status.");
    } finally {
      setSaving(false);
    }
  };

  const handleGenerateVoice = async () => {
    setLoadingVoice(true);
    setCardError("");
    try {
      const data = await fetchReportVoice(report.report_id);
      setVoiceInfo(data);
    } catch (err) {
      setCardError(err.message || "Failed to generate voice summary.");
    } finally {
      setLoadingVoice(false);
    }
  };

  return (
    <article className="report-card">
      {imageSrc ? (
        <img className="report-image" src={imageSrc} alt={report.location_name} />
      ) : (
        <div className="report-no-image">No photo attached</div>
      )}

      <div className="report-body">
        <div className="report-header">
          <span className="report-id">{report.report_id}</span>
          <div className="badges">
            <span className={`badge badge-${report.priority}`}>{report.priority}</span>
            <span className="badge badge-status">{report.status.replace("_", " ")}</span>
          </div>
        </div>

        <div>
          <strong>{report.location_name}</strong>
          <div className="meta-line">
            Category: <b>{report.waste_category.toUpperCase()}</b> · Reporter: {report.user_id}
          </div>
          {report.latitude !== null && report.longitude !== null && (
            <div className="meta-line">
              GPS: {report.latitude}, {report.longitude}
            </div>
          )}
        </div>

        <p style={{ margin: 0, fontSize: "0.92rem" }}>{report.description}</p>

        {report.ai_analysis && (
          <div className="ai-box">
            <strong>
              AI Insights ({Math.round(report.ai_analysis.confidence * 100)}% confidence)
            </strong>
            <div>{report.ai_analysis.ai_summary}</div>
            {report.ai_analysis.detected_labels?.length > 0 && (
              <div className="meta-line" style={{ marginTop: 4 }}>
                Labels: {report.ai_analysis.detected_labels.join(", ")}
              </div>
            )}
          </div>
        )}

        {cardError && <div className="alert alert-error">{cardError}</div>}

        <div className="status-controls">
          <div className="inline-row">
            <select
              className="select"
              value={selectedStatus}
              onChange={(e) => setSelectedStatus(e.target.value)}
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-solid"
              disabled={saving}
              onClick={handleStatusSave}
            >
              {saving ? "Saving..." : "Update"}
            </button>
          </div>

          <input
            className="input"
            placeholder="Resolution notes (optional)"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />

          <div className="inline-row">
            <button
              type="button"
              className="btn btn-outline"
              disabled={loadingVoice}
              onClick={handleGenerateVoice}
            >
              {loadingVoice ? "Synthesizing..." : "Polly Voice Summary"}
            </button>
          </div>

          {voiceInfo && (
            <div className="ai-box">
              <strong>{voiceInfo.provider_used}</strong>
              <p style={{ margin: "4px 0" }}>{voiceInfo.spoken_text}</p>
              <audio
                controls
                src={resolveMediaUrl(voiceInfo.audio_url)}
                style={{ width: "100%", height: 34 }}
              />
            </div>
          )}
        </div>
      </div>
    </article>
  );
}
