import "./rag.css";
import { useState, useEffect, useCallback, useRef } from "react";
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


function displayFilename(item) {
  if (typeof item?.original_filename === "string" && item.original_filename.trim()) {
    return item.original_filename;
  }
  const name = item?.filename || "document";
  return name.replace(/^[0-9a-f]{32}_(?=.+)/i, "");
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
  const openSource = async (source, page) => {
    const filename = displayFilename(source);
    const extension = filename.split(".").pop().toLowerCase();
    const viewer = extension !== "docx" ? window.open("about:blank", "_blank") : null;
    if (extension !== "docx" && !viewer) { setStatus("Autorisez les fenêtres contextuelles."); return; }
    if (viewer) { viewer.opener = null; viewer.document.body.textContent = "Chargement du document…"; }
    try {
      const response = await api.get(`/documents/${encodeURIComponent(source.document_id)}/content`, {
        headers: { Authorization: `Bearer ${token}` }, responseType: "blob", timeout: 30000
      });
      const type = extension === "pdf" ? "application/pdf" : extension === "txt" ? "text/plain" : "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
      const url = URL.createObjectURL(new Blob([response.data], { type }));
      if (viewer) {
        viewer.location.replace(url + (extension === "pdf" && page ? `#page=${page}` : ""));
        const timer = window.setInterval(() => { if (viewer.closed) { URL.revokeObjectURL(url); window.clearInterval(timer); } }, 1000);
      } else {
        const link = document.createElement("a"); link.href = url; link.download = filename;
        document.body.appendChild(link); link.click(); link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 60000);
      }
    } catch (error) {
      if (viewer) { viewer.document.body.textContent = "Document inaccessible ou service indisponible."; }
      if (error.response?.status === 401) onLogout();
      else setStatus("Impossible de consulter cette source. Vérifiez vos droits.");
    }
  };

  const requestPending = useRef(false);
  const messagesRef = useRef(null);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [history, setHistory] = useState([]);
  const [activeConversation, setActiveConversation] = useState(null);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const historyLock = useRef(false);
  const authConfig = useCallback(() => ({headers:{Authorization:`Bearer ${token}`}}), [token]);
  const refreshHistory = useCallback(async () => {
    try {
      const r = await api.get("/conversations", authConfig());
      setHistory(Array.isArray(r.data) ? r.data : []);
      setHistoryError("");
    } catch(e) {
      setHistory([]);
      if(e.response?.status === 401) onLogout();
      else setHistoryError(getErrorMessage(e, "Historique indisponible."));
    }
  }, [authConfig, onLogout]);
  useEffect(() => { refreshHistory(); }, [refreshHistory]);

  const newConversation = () => {
    if(requestPending.current || historyLock.current) return;
    setActiveConversation(null); setMessages([]); setQuestion(""); setHistoryError("");
    setAdminTab("assistant"); setLibraryOpen(false);
  };
  const openConversation = async (id) => {
    if(requestPending.current || historyLock.current) return;
    historyLock.current = true; setHistoryBusy(true); setHistoryError("");
    setMessages([]); setQuestion(""); setActiveConversation(id);
    setAdminTab("assistant"); setLibraryOpen(false);
    try {
      const r = await api.get(`/conversations/${encodeURIComponent(id)}`, authConfig());
      setMessages(r.data.messages || []);
    } catch(e) {
      setActiveConversation(null);
      if(e.response?.status === 401) onLogout();
      else setHistoryError(getErrorMessage(e, "Impossible de rouvrir cette conversation."));
    } finally { historyLock.current = false; setHistoryBusy(false); }
  };
  const manageConversation = async (item, action) => {
    if(requestPending.current || historyLock.current) return;
    const title = action === "rename" ? window.prompt("Nouveau titre", item.title) : null;
    if(action === "rename" && (!title || !title.trim())) return;
    if(action === "delete" && !window.confirm("Supprimer cette conversation uniquement ? Les documents ne seront pas supprimés.")) return;
    historyLock.current = true; setHistoryBusy(true);
    try {
      const url = `/conversations/${encodeURIComponent(item.id)}`;
      if(action === "rename") await api.patch(url, {title:title.trim().slice(0,120)}, authConfig());
      else {
        await api.delete(url, authConfig());
        if(activeConversation === item.id) { setActiveConversation(null); setMessages([]); setQuestion(""); }
      }
      await refreshHistory();
    } catch(e) {
      if(e.response?.status === 401) onLogout();
      else setHistoryError(getErrorMessage(e, "Modification de l’historique impossible."));
    } finally { historyLock.current = false; setHistoryBusy(false); }
  };

  const [files, setFiles] = useState([]);
  const [capabilities, setCapabilities] = useState(null);
  const [members, setMembers] = useState([]);
  const [grants, setGrants] = useState({});
  const [permissionBusy, setPermissionBusy] = useState(false);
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


  const deletionEnabled = capabilities?.can_delete === true;
  useEffect(() => {
    const headers = { Authorization: `Bearer ${token}` };
    api.get("/capabilities", {headers}).then(r => setCapabilities(r.data)).catch(e => { if(e.response?.status === 401) onLogout(); else setStatus("Impossible de charger les droits."); });
  }, [token, onLogout]);
  const loadPermissions = async (documentId) => {
    setPermissionBusy(true);
    try {
      const headers = {Authorization: `Bearer ${token}`};
      const [u, p] = await Promise.all([api.get("/admin/users", {headers}), api.get(`/admin/documents/${encodeURIComponent(documentId)}/permissions`, {headers})]);
      setMembers(u.data.filter(m => m.role === "user"));
      setGrants(old => ({...old, [documentId]: p.data}));
    } catch(e) { if(e.response?.status === 401) onLogout(); else setStatus(getErrorMessage(e, "Erreur de permissions.")); }
    finally { setPermissionBusy(false); }
  };
  const changePermission = async (documentId, username, allowed) => {
    setPermissionBusy(true);
    try {
      const r = await api.put(`/admin/documents/${encodeURIComponent(documentId)}/permissions`, {username, allowed}, {headers:{Authorization:`Bearer ${token}`}});
      setGrants(old => ({...old, [documentId]: r.data}));
      setStatus("Permissions mises à jour.");
      setMessages([]); setActiveConversation(null);
      await refreshHistory();
    } catch(e) { if(e.response?.status === 401) onLogout(); else setStatus(getErrorMessage(e, "Erreur de permissions.")); }
    finally { setPermissionBusy(false); }
  };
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
      setMessages([]); setActiveConversation(null);
      await loadDocuments(); await refreshHistory();
      setDeleting(false);
    }
  };

  const sendQuestion = async (text) => {
    const currentQuestion = text.trim();
    if (!currentQuestion || requestPending.current || historyLock.current || deleting || permissionBusy) return;
    requestPending.current = true;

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
        "/conversations/query",
        {
          question: currentQuestion,
          conversation_id: activeConversation,
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 240000,
        }
      );

      setActiveConversation(response.data.id);
      setMessages(response.data.messages || []);
      await refreshHistory();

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

        setMessages([{role:"assistant", content:message, sources:[], isError:true}]);
        await refreshHistory();
      }

    } finally {
      requestPending.current = false;
      setLoading(false);
    }
  };


  const uploadDocument = async (event) => {
    event.preventDefault();
    if (!files.length || uploading || deleting || !capabilities?.can_upload) return;
    const form = event.currentTarget;
    setUploading(true);
    const results = [];
    const failed = [];
    try {
      for (const file of files) {
        try {
          if (!/\.(pdf|docx|txt)$/i.test(file.name) || !file.size || file.size > 10*1024*1024) throw new Error("Format ou taille invalide");
          const data = new FormData(); data.append("file", file);
          await api.post("/upload", data, {headers:{Authorization:`Bearer ${token}`}, timeout:60000});
          results.push(`${file.name}: importé`);
        } catch(e) {
          failed.push(file);
          results.push(`${file.name}: ${getErrorMessage(e, e.response ? "Importation refusée" : "Échec ou résultat incertain : actualiser avant de réessayer")}`);
          if(e.response?.status === 401) { onLogout(); return; }
        }
        setStatus(results.join(" | "));
      }
      setFiles(failed); form.reset(); await loadDocuments();
    } finally { setUploading(false); }
  };

  const isAdmin = capabilities?.role === "admin";
  const [adminTab, setAdminTab] = useState("overview");
  const [libraryOpen, setLibraryOpen] = useState(false);
  useEffect(() => {
    const onFocus = () => {
      if (activeConversation && !requestPending.current && !historyLock.current && !deleting && !permissionBusy) {
        // Reload without keeping an old answer on screen if access changed.
        historyLock.current = true; setHistoryBusy(true); setMessages([]);
        api.get(`/conversations/${encodeURIComponent(activeConversation)}`, authConfig())
          .then(r => setMessages(r.data.messages || []))
          .catch(e => { if(e.response?.status === 401) onLogout(); else setHistoryError(getErrorMessage(e,"Historique inaccessible.")); })
          .finally(() => { historyLock.current = false; setHistoryBusy(false); });
      }
      refreshHistory();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [activeConversation, authConfig, deleting, permissionBusy, onLogout, refreshHistory]);

  useEffect(() => {
    const panel = messagesRef.current;
    if (panel) panel.scrollTop = panel.scrollHeight;
  }, [messages, loading, adminTab, libraryOpen]);
  const historyNav = (
    <section className="history-nav" aria-label="Historique des conversations">
      <button type="button" className="history-new" disabled={loading || deleting || historyBusy || permissionBusy} onClick={newConversation}>＋ Nouvelle discussion</button>
      <div className="history-heading"><span>HISTORIQUE</span><button type="button" title="Actualiser l’historique" aria-label="Actualiser l’historique" disabled={historyBusy || loading} onClick={refreshHistory}>↻</button></div>
      {historyError && <p className="history-error" role="alert">{historyError}</p>}
      <div className="history-list">
        {!history.length && <small>Aucune conversation enregistrée.</small>}
        {history.map(item => <div className={`history-row ${activeConversation === item.id ? "active" : ""}`} key={item.id}>
          <button type="button" className="history-open" title={item.title} disabled={loading || deleting || historyBusy || permissionBusy} onClick={() => openConversation(item.id)}><span aria-hidden="true">{item.restricted ? "🔒" : "◫"}</span><span>{item.title}</span></button>
          <div className="history-tools">
            <button type="button" title="Renommer" aria-label={`Renommer ${item.title}`} disabled={loading || deleting || historyBusy || item.restricted} onClick={() => manageConversation(item,"rename")}>✎</button>
            <button type="button" title="Supprimer la conversation" aria-label={`Supprimer ${item.title}`} disabled={loading || deleting || historyBusy} onClick={() => manageConversation(item,"delete")}>×</button>
          </div>
        </div>)}
      </div>
    </section>
  );
  const questionCount = messages.filter(m => m.role === "user").length;
  const sourceCount = messages.reduce((sum, m) => sum + (m.sources?.length || 0), 0);

  return (
    <div className={`dashboard ${isAdmin ? "theme-admin" : "theme-user"}`}>
      {isAdmin ? (
        <nav className="workspace-nav" aria-label="Navigation administration">
          <div className="nav-brand"><span className="brand-mark">R</span><span>RAG<strong>Souverain</strong></span></div>
          <span className="nav-label">CONSOLE ADMIN</span>
          {[["overview", "▦  Vue générale"], ["documents", "▤  Documents"], ["assistant", "✦  Assistant IA"]].map(([id,label]) => (
            <button type="button" key={id} className={`nav-tab ${adminTab === id ? "selected" : ""}`} aria-pressed={adminTab === id} onClick={() => setAdminTab(id)}>{label}</button>
          ))}
          {historyNav}
          <div className="nav-bottom"><span>Session : {username}</span><button onClick={onLogout}>Déconnexion</button></div>
        </nav>
      ) : null}
      <div className="workspace-main">
        {isAdmin ? (
          <header className="dashboard-header"><div><span className="eyebrow">CONSOLE DOCUMENTAIRE</span><h1>{({overview:"Tableau de bord",documents:"Gestion documentaire",assistant:"Assistant IA"})[adminTab]}</h1><p>Bienvenue, {username}. Gérez votre espace documentaire.</p></div><span className="role-pill">Administrateur</span></header>
        ) : (
          <header className="user-topbar"><div className="nav-brand"><span className="brand-mark">R</span><span>RAG<strong>Souverain</strong></span></div><div className="user-actions"><button type="button" className="library-toggle" aria-expanded={libraryOpen} aria-controls="documents" onClick={() => setLibraryOpen(v => !v)}>▤ Mes documents ({documents.length})</button>{historyNav}<span className="user-name">{username}</span><button type="button" className="library-toggle" onClick={onLogout}>Déconnexion</button></div></header>
        )}
        {isAdmin && adminTab === "overview" && (
          <section className="admin-overview">
            <div className="overview-cards" aria-label="Résumé de la session">
              <div><span>Documents accessibles</span><strong>{documents.length}</strong><small>Corpus de votre session</small></div>
              <div><span>Questions posées</span><strong>{questionCount}</strong><small>Conversation actuelle</small></div>
              <div><span>Sources retournées</span><strong>{sourceCount}</strong><small>Occurrences dans les réponses</small></div>
            </div>
            <div className="admin-actions"><article><span className="assistant-mark">▤</span><h2>Gestion documentaire</h2><p>Importer et consulter les fichiers auxquels vous avez accès.</p><button onClick={() => setAdminTab("documents")}>Ouvrir les documents →</button></article><article><span className="assistant-mark">✦</span><h2>Assistant documentaire</h2><p>Interroger votre corpus et consulter les sources retournées.</p><button onClick={() => setAdminTab("assistant")}>Ouvrir l’assistant →</button></article></div>
            <section className="admin-session"><h2>Session et sécurité</h2><p>Compte connecté : <strong>{username}</strong></p><p>Accès authentifié par JWT. Les permissions documentaires sont contrôlées par le serveur.</p><p>Suppression documentaire : {deletionEnabled ? "activée dans l’interface (sous réserve des permissions serveur)" : "désactivée dans l’interface"}.</p></section>
          </section>
        )}
        <main className={`dashboard-content ${isAdmin ? "admin-content" : "user-content"}`} hidden={isAdmin && adminTab === "overview"}>
        <aside className="documents-panel" id="documents" hidden={isAdmin ? adminTab !== "documents" : !libraryOpen}>
          {!isAdmin && <button type="button" className="library-toggle" onClick={() => setLibraryOpen(false)}>Fermer la bibliothèque ×</button>}

          <h2>{isAdmin ? "Bibliothèque documentaire" : "Ma bibliothèque"}</h2>

          <form onSubmit={uploadDocument}>

            <input
              type="file"
              multiple
              aria-label="Choisir un document"
              accept=".pdf,.docx,.txt"
              disabled={uploading || deleting}
              onChange={(event) =>
                setFiles(Array.from(event.target.files || []))
              }
            />

            <button disabled={!files.length || uploading || deleting || !capabilities?.can_upload}>
              {uploading ? "Importation..." : `Importer (${files.length})`}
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
              <strong className="document-name"><span className="file-kind">{displayFilename(document).split(".").pop().toUpperCase()}</span>{displayFilename(document)}</strong>

              <small>
                {(document.size / 1024).toFixed(2)} Ko
              </small>
              {isAdmin && <div className="permission-controls">
                <small>Propriétaire : {document.owner_id}</small>
                <button type="button" disabled={permissionBusy} onClick={() => loadPermissions(document.document_id)}>Gérer les accès</button>
                {grants[document.document_id] && members.map(member => {
                  const info = grants[document.document_id];
                  const owner = info.owner_id === member.username;
                  return <label key={member.username} style={{display:"flex",gap:8,alignItems:"center"}}><input type="checkbox" checked={owner || info.granted_users.includes(member.username)} disabled={owner || permissionBusy} onChange={e => changePermission(document.document_id,member.username,e.target.checked)}/>{member.username}{owner ? " (propriétaire)" : ""}</label>;
                })}
              </div>}
              {isAdmin && <DeleteDocumentButton
                documentId={document.document_id}
                filename={displayFilename(document)}
                onDelete={handleDelete}
                enabled={deletionEnabled && !loading && !uploading && !deleting}
              />}
            </div>
          ))}

        </aside>


        <section className="chat-panel" id="assistant" hidden={isAdmin && adminTab !== "assistant"}>

          <div className="chat-heading"><span className="assistant-mark">✦</span><div><h2>Assistant IA</h2><small>Recherche et réponses avec sources</small></div><button type="button" className="new-chat" disabled={loading || deleting || historyBusy || permissionBusy} onClick={newConversation}>+ Nouvelle conversation</button></div>

          <div
            className="messages"
            ref={messagesRef}
            aria-live="polite"
          >

            {historyBusy && <p className="rag-loading" role="status">Vérification des droits de la conversation…</p>}
            {messages.length === 0 && !historyBusy && (
              <div className="chat-empty"><span className="assistant-mark">✦</span><h3>{isAdmin ? "Interroger le corpus" : `Bonjour, ${username}.`}</h3><p>{isAdmin ? "Posez une question sur vos documents." : "Que souhaitez-vous découvrir dans vos documents aujourd’hui ?"}</p>{documents.length === 0 && <p className="empty-notice">Aucun document accessible affiché. Importez un fichier ou actualisez votre bibliothèque. <button type="button" onClick={() => { if (isAdmin) setAdminTab("documents"); else setLibraryOpen(true); }}>Mes documents</button></p>}<div className="suggestions">{["Explique le Cloud Computing", "Quel est le rôle de Kubernetes ?", "Compare Docker et Kubernetes", "Résume mes documents"].map(text => <button key={text} type="button" onClick={() => sendQuestion(text)} disabled={loading || deleting || historyBusy || permissionBusy}>{text}</button>)}</div></div>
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
                            {displayFilename(source)}
                          </strong>

                          <small>{formatPages(source)}</small>
                          {(() => {
                            const isPdf = /\.pdf$/i.test(displayFilename(source));
                            const candidates = Array.isArray(source.pages) && source.pages.length ? source.pages : [source.page_start ?? source.page];
                            const pages = [...new Set(candidates.filter(p => Number.isInteger(p) && p > 0))];
                            return isPdf && pages.length ? pages.map(page => (
                              <button type="button" key={page} onClick={() => openSource(source, page)}>Ouvrir page {page}</button>
                            )) : <button type="button" onClick={() => openSource(source)}>{/\.docx$/i.test(displayFilename(source)) ? "Télécharger le document" : "Ouvrir le document"}</button>;
                          })()}

                        </div>
                      )
                    )}

                  </div>

                )}

              </div>

            ))}

            {loading && (
              <p className="rag-loading" role="status">
                Recherche et génération en cours… Le moteur local peut prendre plusieurs minutes.
              </p>
            )}

          </div>


          <form
            className="chat-form"
            onSubmit={(event) => { event.preventDefault(); sendQuestion(question); }}
          >

            <input
              aria-label="Votre question"
              value={question}
              onChange={(event) =>
                setQuestion(event.target.value)
              }
              placeholder="Posez votre question..."
              maxLength={4000}
              disabled={loading || deleting || historyBusy || permissionBusy}
              required
            />

            <button
              type="submit"
              disabled={loading || deleting || historyBusy || permissionBusy || !question.trim()}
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
