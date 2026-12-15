import { useState } from "react";
import { createReport } from "../api";

const CATEGORIES = ["general", "plastic", "organic", "metal", "paper", "electronic", "hazardous"];

export default function SubmitReportModal({ isOpen, onClose, onCreated }) {
  const [userId, setUserId] = useState("+919876543210");
  const [locationName, setLocationName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("general");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [imageFile, setImageFile] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  if (!isOpen) return null;

  const handleUseBrowserGps = () => {
    if (!navigator.geolocation) {
      setError("Browser geolocation is not supported.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatitude(pos.coords.latitude.toFixed(6));
        setLongitude(pos.coords.longitude.toFixed(6));
      },
      () => setError("Unable to retrieve GPS location. Please enter manually.")
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);

    try {
      const formData = new FormData();
      formData.append("user_id", userId.trim());
      formData.append("location_name", locationName.trim());
      formData.append("description", description.trim());
      formData.append("waste_category", category);
      if (latitude !== "") formData.append("latitude", latitude);
      if (longitude !== "") formData.append("longitude", longitude);
      if (imageFile) formData.append("image", imageFile);

      const created = await createReport(formData);
      onCreated(created);
      setLocationName("");
      setDescription("");
      setCategory("general");
      setLatitude("");
      setLongitude("");
      setImageFile(null);
      onClose();
    } catch (err) {
      setError(err.message || "Failed to submit report.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="report-header" style={{ marginBottom: 14 }}>
          <h2 style={{ margin: 0 }}>Submit Waste Report</h2>
          <button type="button" className="btn btn-outline" onClick={onClose}>
            Close
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-field">
            <label>Citizen ID or Phone</label>
            <input
              className="input"
              required
              minLength={3}
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
            />
          </div>

          <div className="form-field">
            <label>Location Name</label>
            <input
              className="input"
              required
              minLength={3}
              placeholder="e.g. College Main Gate"
              value={locationName}
              onChange={(e) => setLocationName(e.target.value)}
            />
          </div>

          <div className="form-field">
            <label>Description</label>
            <textarea
              className="textarea"
              rows={3}
              required
              minLength={5}
              placeholder="Describe the waste issue (e.g. overflowing plastic bin)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          <div className="form-field">
            <label>Waste Category (select general to let AI detect from photo)</label>
            <select
              className="select"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat.toUpperCase()}
                </option>
              ))}
            </select>
          </div>

          <div className="form-field">
            <label>Optional GPS Coordinates</label>
            <div className="inline-row">
              <input
                className="input"
                type="number"
                step="any"
                placeholder="Latitude"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
              />
              <input
                className="input"
                type="number"
                step="any"
                placeholder="Longitude"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
              />
              <button type="button" className="btn btn-outline" onClick={handleUseBrowserGps}>
                GPS
              </button>
            </div>
          </div>

          <div className="form-field">
            <label>Upload Waste Photo (JPEG, PNG, WEBP up to 5MB)</label>
            <input
              className="input"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => setImageFile(e.target.files?.[0] || null)}
            />
          </div>

          <div className="inline-row" style={{ justifyContent: "flex-end", marginTop: 16 }}>
            <button type="button" className="btn btn-outline" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-solid" disabled={submitting}>
              {submitting ? "Analyzing & Saving..." : "Submit Report"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
