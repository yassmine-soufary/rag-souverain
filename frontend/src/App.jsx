import { useState, useCallback } from "react";
import api from "./api";
import Dashboard from "./Dashboard";
import "./App.css";

function App() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleLogout = useCallback(() => {
    setToken("");
  }, []);

  const handleLogin = async (event) => {
    event.preventDefault();
    setError("");
    setLoading(true);

    try {
      const data = new URLSearchParams();
      data.append("username", username);
      data.append("password", password);

      const response = await api.post("/login", data);

      setToken(response.data.access_token);
      setPassword("");
    } catch (err) {
      setError(
        err.response?.status === 401
          ? "Identifiants incorrects"
          : "Impossible de contacter le serveur"
      );
    } finally {
      setLoading(false);
    }
  };

  if (token) {
    return (
      <Dashboard
        username={username}
        token={token}
        onLogout={handleLogout}
      />
    );
  }

  return (
    <div className="login-page">
      <section className="login-intro">
        <div className="brand-mark">R</div>
        <span className="eyebrow">RAG SOUVERAIN / APPLICATION & CLOUD</span>
        <h2>Vos connaissances.<br />Votre contrôle.</h2>
        <p>Interrogez vos documents dans un espace de travail conçu pour la maîtrise des données.</p>
        <div className="cloud-visual" aria-hidden="true"><div className="cloud-orbit orbit-a"/><div className="cloud-orbit orbit-b"/><div className="cloud-orbit orbit-c"/><div className="cloud-core">RAG</div><span className="cloud-node node-a">MinIO</span><span className="cloud-node node-b">FastAPI</span><span className="cloud-node node-c">Qdrant</span><span className="cloud-node node-d">Ollama</span></div><div className="login-features"><span>Recherche documentaire</span><span>Sources vérifiables</span><span>Accès authentifié</span></div>
      </section>
      <form className="login-card" onSubmit={handleLogin}>
        <span className="eyebrow">ESPACE DE CONNEXION</span>
        <h1>Bienvenue</h1>
        <p>Connectez-vous à RAG Souverain.</p>

        <label htmlFor="username">Nom d'utilisateur</label>
        <input
          id="username"
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="Votre identifiant"
          autoComplete="username"
          required
        />

        <label htmlFor="password">Mot de passe</label>
        <input
          id="password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Votre mot de passe"
          autoComplete="current-password"
          required
        />

        {error && <p className="error" role="alert">{error}</p>}

        <button type="submit" disabled={loading}>
          {loading ? "Connexion..." : "Se connecter"}
        </button>
      </form>
    </div>
  );
}

export default App;
