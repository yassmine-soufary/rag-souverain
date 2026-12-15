import "./DeleteDocumentButton.css";
import { useState } from "react";

export default function DeleteDocumentButton({
  documentId,
  filename,
  onDelete,
  enabled = false,
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleDelete() {
    if (!enabled || loading) return;

    const confirmed = window.confirm(
      `Voulez-vous vraiment supprimer "${filename}" ?`
    );

    if (!confirmed) return;

    setLoading(true);
    setError("");

    try {
      await onDelete(documentId);
    } catch (err) {
      const detail = err.response?.data?.detail;

      const message =
        typeof detail === "string"
          ? detail
          : detail?.message ||
            "La suppression a echoue.";

      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="delete-document-container">
      <button
        type="button"
        className="delete-document-button"
        disabled={!enabled || loading}
        onClick={handleDelete}
        title={
          enabled
            ? "Supprimer le document"
            : "Suppression temporairement desactivee"
        }
      >
        {loading ? "Suppression..." : "Supprimer"}
      </button>

      {!enabled && (
        <small className="delete-document-info">
          Suppression temporairement desactivee
        </small>
      )}

      {error && (
        <small className="delete-document-error" role="alert">
          {error}
        </small>
      )}
    </div>
  );
}

