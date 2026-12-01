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
      <form className="login-card" onSubmit={handleLogin}>
        <h1>RAG Souverain</h1>
        <p>Plateforme intelligente et sécurisée</p>

        <label>Nom d'utilisateur</label>
        <input
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="Votre identifiant"
          autoComplete="username"
          required
        />

        <label>Mot de passe</label>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Votre mot de passe"
          autoComplete="current-password"
          required
        />

        {error && <p className="error">{error}</p>}

        <button type="submit" disabled={loading}>
          {loading ? "Connexion..." : "Se connecter"}
        </button>
      </form>
    </div>
  );
}

export default App;