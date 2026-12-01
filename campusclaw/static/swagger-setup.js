window.ui = SwaggerUIBundle({
  url: "/openapi.json",
  dom_id: "#swagger-ui",
  validatorUrl: null,
  persistAuthorization: false,
  withCredentials: true,
  requestInterceptor: async (request) => {
    const url = new URL(request.url, location.href);
    if (url.origin !== location.origin) throw new Error("试调仅允许当前站点");
    request.credentials = "same-origin";
    const auth = Object.entries(request.headers || {}).find(([name]) => name.toLowerCase() === "authorization");
    if (url.pathname.startsWith("/api/v1/") && url.pathname !== "/api/v1/auth/login"
        && ["POST", "PUT", "PATCH", "DELETE"].includes(request.method.toUpperCase()) && auth) {
      const csrf = await fetch("/api/v1/auth/csrf", {
        credentials: "same-origin",
        headers: { Authorization: auth[1] },
      });
      // Let the real operation return its documented permission error.
      if (csrf.ok) request.headers["X-CSRF-Token"] = (await csrf.json()).data.csrf_token;
    }
    return request;
  },
});
