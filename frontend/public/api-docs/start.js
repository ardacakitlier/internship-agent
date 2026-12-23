window.SwaggerUIBundle({
  url: "/api/v1/openapi.json",
  dom_id: "#swagger-ui",
  deepLinking: true,
  // Without this, Swagger UI asks a server on the internet to check the description.
  validatorUrl: null,
});
