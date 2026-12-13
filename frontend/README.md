# EgoFlow web application

The Vite project builds three entry points.

| Route | Source | Purpose |
|---|---|---|
| `/` | [Home](src/home) | Interactive sensor vehicle and research overview |
| `/studio.html#/` | [Studio](src/studio) | Point clouds, six cameras, orthographic views and the track timeline |
| `/dashboard.html` | [Dashboard](src/dashboard) | Paired replay and frame-level research comparisons |

Run the [sample API](../backend/README.md) first. From the repository root, run

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open the local address printed by Vite. The default API proxy points to `http://127.0.0.1:8080`. Set `EGOFLOW_API_URL` to use a different backend. For example, point it at `http://127.0.0.1:58962` while the full demo server runs.

```sh
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

The dashboard imports versioned [metrics](../dashboard-data) during the build. Rebuild after regenerating JSON. [Browser tests](../tests/browser) exercise camera layouts, scene selection and dashboard interactions.
