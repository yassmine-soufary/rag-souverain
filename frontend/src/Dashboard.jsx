import "./rag.css";
import { useState, useEffect, useCallback } from "react";
import api from "./api";
import DeleteDocumentButton from "./components/DeleteDocumentButton";
import { deleteDocument } from "./services/documentService";


function getErrorMessage(error, fallback) {
  const status = error.response?.status;
  const detail = error.response?.data?.detail;

  if (status === 503) {
    return "Le service est temporairement indisponible.";
  }

  if (status === 504) {
    return "Le moteur RAG met trop de temps à répondre.";
  }

  if (status === 502) {
    return "Réponse invalide du moteur RAG.";
  }

  if (status === 413) {
    return detail?.message || "La requête dépasse la limite autorisée.";
  }

  if (status === 403) {
    return "Vous ne disposez pas des permissions nécessaires.";
  }

  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg).join(", ");
  }

  if (typeof detail?.message === "string") {
    return detail.message;
  }

  return fallback;
}


function formatPages(source) {
  if (Array.isArray(source.pages) && source.pages.length > 0) {
    if (source.pages.length === 1) {
      return `Page ${source.pages[0]}`;
    }

    return `Pages ${source.pages.join(", ")}`;
  }

  if (
    source.page_start != null &&
    source.page_end != null
  ) {
    if (source.page_start === source.page_end) {
      return `Page ${source.page_start}`;
    }

    return `Pages ${source.page_start}–${source.page_end}`;
  }

  if (source.page != null) {
    return `Page ${source.page}`;
  }

  return "Page non disponible";
}


export default function Dashboard({
  username,
  token,
  onLogout,
}) {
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
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      setDocuments(response.data.documents || []);

    } catch (error) {
      if (error.response?.status === 401) {
        onLogout();
      } else {
        setStatus(
          getErrorMessage(
            error,
            "Erreur de chargement des documents."
          )
        );
      }
    }
  }, [token, onLogout]);


  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);


  const deletionEnabled = import.meta.env.VITE_DOCUMENT_DELETE_ENABLED === "true";
  const [deleting, setDeleting] = useState(false);

  const handleDelete = async (documentId) => {
    if (!deletionEnabled || deleting || loading || uploading) {
      throw new Error("Suppression indisponible");
    }
    setDeleting(true);
    setStatus("");
    try {
      await deleteDocument(documentId, token);
      setStatus("Document révoqué et supprimé du stockage. Synchronisation RAG à confirmer.");
    } catch (error) {
      if (error.response?.status === 401) onLogout();
      throw error;
    } finally {
      // A failed storage deletion may still have revoked access.
      setDocuments((previous) => previous.filter((doc) => doc.document_id !== documentId));
      setMessages([]);
      await loadDocuments();
      setDeleting(false);
    }
  };

  const sendQuestion = async (event) => {
    event.preventDefault();

    if (!question.trim() || loading || deleting) return;

    const currentQuestion = question.trim();

    setQuestion("");
    setLoading(true);

    setMessages((previous) => [
      ...previous,
      {
        role: "user",
        content: currentQuestion,
      },
    ]);

    try {
      const response = await api.post(
        "/query",
        {
          question: currentQuestion,
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 240000,
        }
      );

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: response.data.answer,
          sources: Array.isArray(response.data.sources)
            ? response.data.sources
            : [],
        },
      ]);

    } catch (error) {
      if (error.response?.status === 401) {
        onLogout();
      } else {
        const message =
          error.code === "ECONNABORTED"
            ? "Le délai de réponse a été dépassé."
            : getErrorMessage(
                error,
                "Impossible de contacter le serveur."
              );

        setMessages((previous) => [
          ...previous,
          {
            role: "assistant",
            content: message,
            sources: [],
            isError: true,
          },
        ]);
      }

    } finally {
      setLoading(false);
    }
  };


  const uploadDocument = async (event) => {
    event.preventDefault();

    if (!file || uploading || deleting) return;

    const form = event.currentTarget;

    const extension = file.name
      .split(".")
      .pop()
      .toLowerCase();

    if (!["pdf", "docx", "txt"].includes(extension)) {
      setStatus("Format de fichier non autorisé.");
      return;
    }

    if (file.size === 0) {
      setStatus("Le fichier est vide.");
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setStatus("Le fichier dépasse la limite de 10 Mo.");
      return;
    }

    setUploading(true);
    setStatus("");

    const formData = new FormData();

    formData.append("file", file);

    try {
      await api.post("/upload", formData, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      setStatus(
        "Document importé avec succès. " +
        "Son indexation peut prendre un moment."
      );

      setFile(null);
      form.reset();

      await loadDocuments();

    } catch (error) {
      if (error.response?.status === 401) {
        onLogout();
      } else {
        setStatus(
          getErrorMessage(
            error,
            "Erreur d'importation."
          )
        );
      }

    } finally {
      setUploading(false);
    }
  };


  const isAdmin = username.trim().toLowerCase() === "admin";

  return (
    <div className={`dashboard ${isAdmin ? "theme-admin" : "theme-user"}`}>
      <nav className="workspace-nav" aria-label="Navigation principale">
        <div className="nav-brand"><span className="brand-mark">R</span><span>RAG<strong>Souverain</strong></span></div>
        <span className="nav-label">ESPACE DE TRAVAIL</span>
        <a href="#overview">Vue générale</a>
        <a href="#documents">Documents</a>
        <a href="#assistant">Assistant IA</a>
        <div className="nav-bottom"><span>Session : {username}</span><button onClick={onLogout}>Déconnexion</button></div>
      </nav>
      <div className="workspace-main">

      <header className="dashboard-header" id="overview">
        <div><span className="eyebrow">ESPACE DOCUMENTAIRE</span>
          <h1>{isAdmin ? "Tableau de bord" : "Mon espace de connaissances"}</h1>
          <p>Bienvenue, {username}. Interrogez les documents auxquels vous avez accès.</p>
        </div>
        <span className="role-pill">{isAdmin ? "Administrateur" : "Utilisateur"}</span>
      </header>
      <section className="overview-cards" aria-label="Résumé">
        <div><span>Documents accessibles</span><strong>{documents.length}</strong><small>Corpus de votre session</small></div>
        <div><span>Questions posées</span><strong>{messages.filter(m => m.role === "user").length}</strong><small>Conversation actuelle</small></div>
        <div><span>Session</span><strong className="session-value">Authentifiée</strong><small>Accès par JWT</small></div>
      </section>
      <main className="dashboard-content">
        <aside className="documents-panel" id="documents">

          <h2>Mes documents</h2>

          <form onSubmit={uploadDocument}>

            <input
              type="file"
              aria-label="Choisir un document"
              accept=".pdf,.docx,.txt"
              disabled={uploading || deleting}
              onChange={(event) =>
                setFile(event.target.files[0] || null)
              }
            />

            <button disabled={!file || uploading || deleting}>
              {uploading ? "Importation..." : "Importer"}
            </button>

          </form>

          <small>
            Formats : PDF, DOCX, TXT — Maximum 10 Mo
          </small>

          {status && (
            <p className="upload-status" role="status">{status}</p>
          )}

          <h3>
            Documents disponibles ({documents.length})
          </h3>

          <button
            type="button"
            onClick={loadDocuments}
            disabled={uploading || deleting}
          >
            Actualiser
          </button>

          {documents.length === 0 && (
            <p>Aucun document disponible.</p>
          )}

          {documents.map((document) => (
            <div
              className="document-item"
              key={document.document_id}
            >
              <strong>{document.filename}</strong>

              <small>
                {(document.size / 1024).toFixed(2)} Ko
              </small>
              <DeleteDocumentButton
                documentId={document.document_id}
                filename={document.filename}
                onDelete={handleDelete}
                enabled={deletionEnabled && !loading && !uploading && !deleting}
              />
            </div>
          ))}

        </aside>


        <section className="chat-panel" id="assistant">

          <div className="chat-heading"><span className="assistant-mark">✦</span><div><h2>Assistant IA</h2><small>Recherche et réponses avec sources</small></div></div>

          <div
            className="messages"
            aria-live="polite"
          >

            {messages.length === 0 && (
              <div className="chat-empty"><span className="assistant-mark">✦</span><h3>Comment puis-je vous aider ?</h3><p>Posez une question sur vos documents.</p><div className="suggestions">{["Résume mes documents", "Quels sont les points essentiels ?"].map(text => <button key={text} type="button" onClick={() => setQuestion(text)} disabled={loading || deleting}>{text}</button>)}</div></div>
            )}

            {messages.map((message, index) => (

              <div
                key={index}
                className={
                  `message ${message.role}` +
                  (message.isError ? " message-error" : "")
                }
              >

                <strong>
                  {message.role === "user"
                    ? "Vous"
                    : "Assistant IA"}
                </strong>

                <p dir="auto">
                  {message.content}
                </p>

                {message.sources?.length > 0 && (

                  <div className="rag-sources">

                    <h4>Sources documentaires</h4>

                    {message.sources.map(
                      (source, sourceIndex) => (

                        <div
                          className="rag-source"
                          key={
                            `${source.document_id}-` +
                            `${source.chunk_id || sourceIndex}-` +
                            `${sourceIndex}`
                          }
                        >

                          <strong>
                            {source.filename}
                          </strong>

                          <small>
                            {formatPages(source)}
                          </small>

                        </div>
                      )
                    )}

                  </div>

                )}

              </div>

            ))}

            {loading && (
              <p className="rag-loading">
                Recherche dans vos documents et
                génération de la réponse...
              </p>
            )}

          </div>


          <form
            className="chat-form"
            onSubmit={sendQuestion}
          >

            <input
              aria-label="Votre question"
              value={question}
              onChange={(event) =>
                setQuestion(event.target.value)
              }
              placeholder="Posez votre question..."
              maxLength={4000}
              disabled={loading || deleting}
              required
            />

            <button
              disabled={loading || deleting || !question.trim()}
            >
              {loading ? "Recherche..." : "Envoyer"}
            </button>

          </form>

        </section>

      </main>
      </div>
    </div>
  );
}
