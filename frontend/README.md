# Frontend (React + Vite)

The web client for the Clinical Lab Management System. See the
[root README](../README.md) for Docker setup and demo accounts.

## Running

With Docker (recommended), the `frontend` service runs the Vite dev server at
http://localhost:5173 with hot reload. To run it directly instead:

```sh
cp .env.example .env   # set VITE_API_BASE_URL=http://127.0.0.1:8000
npm install
npm run dev
```

Other scripts: `npm run build`, `npm run preview`, `npm run lint`.

## Routing and access control

Routes are defined in `src/App.jsx`.

### Protected routes

`src/components/ProtectedRoute.jsx` verifies the stored `token` with `GET /auth/me`
before rendering protected content. Nest private routes inside
`<Route element={<ProtectedRoute />}>`. It also supports
`<ProtectedRoute><PrivatePage /></ProtectedRoute>`.

Missing or rejected tokens redirect to `/login`. Successful login returns to the
requested path, including its query string and hash. Session checks show a loading
message, and network/server failures offer a retry without deleting the token.
The backend continues to enforce authentication and authorization on API requests.

### Role-gated routes

`src/components/RoleRoute.jsx` gates a group of routes by role. Use it inside
`ProtectedRoute`:

```jsx
<Route element={<RoleRoute allow={['patient']} />}>   {/* only these roles */}
<Route element={<RoleRoute deny={['patient', 'physician']} />}>   {/* everyone else */}
```

Users who can't enter are redirected to their own home page, which
`src/utils/roleHome.js` (`homePathForRole`) decides:

| Role | Home | Pages |
| ---- | ---- | ----- |
| `patient` | `/portal` | `PatientPortal`, `PatientPortalResult` |
| `physician` | `/provider` | `ProviderDashboard`, `ProviderTestDetail` |
| all lab staff | `/patients` | everything else |

`/change-password` is available to every signed-in user. When adding a staff
page, put its route inside the `deny={['patient', 'physician']}` group.

## Layout

- `src/pages/` – screens
- `src/components/` – shared UI (`Navbar`, `ProtectedRoute`, `RoleRoute`, `ResultTrendChart`, ...)
- `src/services/` – API clients (`portal.js`, `provider.js`, ...)
- `src/styles/` – page styles (`portal.css`, `provider.css`, ...)
