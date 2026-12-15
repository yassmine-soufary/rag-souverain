export async function deleteDocument(documentId, token) {
  if (!token) {
    throw new Error("Authentification requise");
  }

  if (!documentId) {
    throw new Error("Identifiant documentaire manquant");
  }

  const baseUrl = (
    import.meta.env.VITE_API_URL ||
    "http://127.0.0.1:8002"
  ).replace(/\/+$/, "");

  const response = await fetch(
    `${baseUrl}/documents/${encodeURIComponent(documentId)}`,
    {
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error("La suppression a echoue");

    error.response = {
      status: response.status,
      data,
    };

    throw error;
  }

  return data;
}
