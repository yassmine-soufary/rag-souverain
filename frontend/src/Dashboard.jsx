import { useState, useEffect, useCallback } from "react";
import api from "./api";

export default function Dashboard({ username, token, onLogout }) {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [file, setFile] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);

  const loadDocuments = useCallback(async () => {
    try {
      const response = await api.get("/documents", {
        headers: { Authorization: `Bearer ${token}` },
      });
      setDocuments(response.data.documents);
    } catch (error) {
      if (error.response?.status === 401) {
        onLogout();
      } else {
        setStatus("Erreur de chargement des documents.");
      }
    }
  }, [token, onLogout]);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const sendQuestion = async (event) => {
    event.preventDefault();

    if (!question.trim() || loading) return;

    const currentQuestion = question.trim();
    setQuestion("");
    setLoading(true);

    setMessages((previous) => [
      ...previous,
      { role: "user", content: currentQuestion },
    ]);

    try {
      const response = await api.post(
        "/query",
        { question: currentQuestion },
        { headers: { Authorization: `Bearer ${token}` } }
      );

      setMessages((previous) => [
        ...previous,
        { role: "assistant", content: response.data.answer },
      ]);
    } catch (error) {
      if (error.response?.status === 401) {
        onLogout();
      } else {
        setMessages((previous) => [
          ...previous,
          { role: "assistant", content: "Erreur du serveur." },
        ]);
      }
    } finally {
      setLoading(false);
    }
  };

  const uploadDocument = async (event) => {
    event.preventDefault();

    if (!file || uploading) return;

    setUploading(true);
    setStatus("");

    const formData = new FormData();
    formData.append("file", file);

    try {
      await api.post("/upload", formData, {
        headers: { Authorization: `Bearer ${token}` },
      });

      setStatus("Document importé avec succès.");
      setFile(null);
      event.target.reset();
      await loadDocuments();
    } catch (error) {
      if (error.response?.status === 401) {
        onLogout();
      } else {
        setStatus(
          error.response?.data?.detail || "Erreur d'importation."
        );
      }
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="dashboard">
      <header className="dashboard-header">
        <div>
          <h1>RAG Souverain</h1>
          <p>Assistant documentaire sécurisé</p>
        </div>

        <div>
          <span>Bienvenue, {username}</span>
          <button onClick={onLogout}>Déconnexion</button>
        </div>
      </header>

      <main className="dashboard-content">
        <aside className="documents-panel">
          <h2>Mes documents</h2>

          <form onSubmit={uploadDocument}>
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              onChange={(e) => setFile(e.target.files[0])}
            />

            <button disabled={!file || uploading}>
              {uploading ? "Importation..." : "Importer"}
            </button>
          </form>

          {status && <p>{status}</p>}

          <h3>Documents disponibles ({documents.length})</h3>

          {documents.length === 0 && (
            <p>Aucun document disponible.</p>
          )}

          {documents.map((document) => (
            <div className="document-item" key={document.document_id}>
              <strong>{document.filename}</strong>
              <small>
                {(document.size / 1024).toFixed(2)} Ko
              </small>
            </div>
          ))}
        </aside>

        <section className="chat-panel">
          <h2>Assistant IA</h2>

          <div className="messages">
            {messages.length === 0 && (
              <p>Posez une question sur vos documents.</p>
            )}

            {messages.map((message, index) => (
              <div
                key={index}
                className={`message ${message.role}`}
              >
                <strong>
                  {message.role === "user" ? "Vous" : "Assistant IA"}
                </strong>
                <p>{message.content}</p>
              </div>
            ))}

            {loading && <p>Génération de la réponse...</p>}
          </div>

          <form className="chat-form" onSubmit={sendQuestion}>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Posez votre question..."
              required
            />

            <button disabled={loading || !question.trim()}>
              Envoyer
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}