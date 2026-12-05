# apps/admin (dashboard de administración: React + Vite + TanStack Router)

SPA sin servidor propio. `pnpm --filter admin dev` levanta Vite en `:3001`; `build` deja
`dist/`, que en producción sirve Django (`config.views.admin_spa`, ver `apps/api/CLAUDE.md`).

## Rutas
- Por archivo, en `src/routes/` (plugin de TanStack Router en `vite.config.ts`; `src/routeTree.gen.ts`
  es generado y se commitea: lo reescriben `dev`, `build` y `typecheck` con `tsr generate`).
  `_admin.tsx` es el layout sin path de todo lo que no es `/login` (`AuthGuard`, sidebar,
  asistente). Cada página es `<sección>/index.tsx`, y los params `$id`, `$number`, `$slug`.
- El código de cada sección va en `src/features/<sección>/` (`components/`, `hooks/`, `lib/`); las
  rutas quedan finas. Imports con `@/` (los `paths` del tsconfig, que Vite también usa).
- Los detalles tienen `loader` con `context.queryClient.ensureQueryData(...)` y la página usa
  `useSuspenseQuery` con las mismas options. El `QueryClient` es uno solo
  (`src/components/react-query-provider.tsx`), en el contexto del router (`src/main.tsx`).
- Errores y carga: `defaultErrorComponent` / `defaultPendingComponent` del router
  (`src/components/route-error.tsx`): un 404 de la API muestra "Page not found" dentro del layout y
  el resto un reintento (`router.invalidate()`). Una URL que no existe, `NotFound` del root.
- Navegación: `Link`, `useNavigate`, `useLocation` y `Route.useParams()` de
  `@tanstack/react-router`, con `to` tipado y `params` (`to="/orders/$number" params={{ number }}`).
  Una URL ya armada (ej. `?next=`), `navigate({ href })`.

## Datos
- Usar los helpers de TanStack Query generados en `@workspace/api-client/query`
  (`ordersListOptions`, `ordersListQueryKey`, mutations...). No escribir llamadas axios a mano.
- Same-origin: el cliente (`src/lib/api-setup.ts`) llama a `/api/...` en el origen del admin. En
  producción es Django mismo; en dev, el proxy de Vite lo reenvía a Django (`API_URL`,
  `http://localhost:8000` por defecto). Las cookies de Django quedan en el dominio del admin; el
  header CSRF sale de la cookie `csrftoken`. Una URL a la API (PDF, stream del asistente) se arma con
  `client.getConfig().baseURL`, nunca con el host de Django. Ver `docs/architecture/auth.md`.

## Autenticación
- Sesión de Django vía django-allauth headless (`/api/_allauth/browser/v1/...`, cliente generado en
  `@workspace/api-client/allauth`). Todo pasa por `src/hooks/use-auth.ts`: `useSession()`
  (`/auth/user/`: `loading` / `authenticated` / `unauthenticated` / `error`), `useLogin()`,
  `useSecondFactor()` y `useLogout()`, más los del 2FA. No usar las funciones de auth generadas
  directamente. allauth responde distinto que DRF: los pasos pendientes son un 401 con `flows`
  (`src/lib/allauth.ts`) y los errores `{ errors: [{ param, message }] }`, que `applyServerErrors`
  también entiende.
- `routes/_admin.tsx` envuelve todo en `AuthGuard` (`src/components/auth-guard.tsx`), que redirige
  a `/login?next=<ruta>` ante 401/403 de la sesión; otros errores muestran un estado de error con
  reintento. `useLogin` vuelve a `next` (`afterLoginPath`). Un usuario
  logueado que no es staff ve "No access" y puede cerrar sesión.
- 2FA: si el login queda pendiente de `mfa_authenticate`, el formulario pasa a un paso propio
  para el código (6 casillas con `OtpField`, que envía solo al completarse, o un código de
  recuperación). Si la API exige 2FA (`user.mfa_required`) y la sesión no lo pasó, `AuthGuard`
  muestra el setup (`src/components/two-factor.tsx`) antes del admin. Se activa o desactiva en
  `/account/security` (menú del usuario). Activar y desactivar piden la contraseña otra vez
  cuando allauth responde `reauthenticate` (`useWithReauthentication`), y después reintentan.
  El QR se dibuja en el navegador (`qrcode`) con la `totp_url` de allauth.
- Passkeys: `@simplewebauthn/browser` traduce las opciones de allauth (`{ publicKey }`, JSON
  base64url, `src/lib/allauth.ts`) a `navigator.credentials`. El navegador solo abre su diálogo
  en respuesta directa a un clic: el desafío se pide antes (`usePasskeyLoginOptions`,
  `usePasskeyCreationOptions`) y el clic llama a `startAuthentication` / `startRegistration` sin
  esperar la red. Un desafío sirve para un intento: después de usarlo (o de un error) se vuelve a
  pedir. En el login se ofrece primero si la cuenta tiene una (`types` del flujo pendiente).
- Permisos: `useCan("app.codename")` (de `user.permissions`) oculta acciones que la API rechazaría,
  ej. emitir comprobantes (`billing.add_invoice`). La API es la que valida; esto es solo UI.
- Login y logout hacen `queryClient.clear()` para no mostrar datos de otra sesión, y redirigen
  con `navigate({ replace: true })`.
- El `QueryClient` (`src/components/react-query-provider.tsx`) vuelve a pedir la sesión ante
  cualquier 401/403, así una sesión vencida termina en `/login`.
- Los tipos de request/response vienen de `@workspace/api-client`; los enums y la validación de
  `@workspace/api-client/zod`.

## Páginas de listado
- Estado en la URL con `nuqs` (`useQueryState`, `parseAs*`; adapter de TanStack Router en
  `routes/__root.tsx`). El router deja los search params como strings (`parseSearch` /
  `stringifySearch` en `src/main.tsx`): con el parseo JSON por defecto, el adapter rompe los
  params JSON como `?filters=`. `vite.config.ts` deduplica `nuqs`, React y TanStack Query: si no,
  `@workspace/data-table` usa su propia copia y no ve el adapter.
- Hooks compartidos en `src/hooks/`: `usePagination`, `useOrdering`, `useFilters`, `useDebounce`,
  `useSearch` (param `search` de la URL; al cambiar vuelve a la página 1).
- Búsqueda: `SearchInput` con `value`/`onValueChange` de `useSearch()` y `count={data?.count}`
  para mostrar el total de resultados.
- Tablas: `@workspace/data-table` (`useDataTable`, `DataTable`, `DataTableAdvancedToolbar`,
  `DataTableSelectFilter` / `DataTableMultiSelectFilter`, `DataTableSortMenu`) + `SearchInput` de
  `src/components/`.
- Las row actions y sus diálogos pasan por `RowActionsProvider` (`src/context/row-actions-provider.tsx`).

## Formularios
- TanStack Form con `useAppForm` / `withForm` de `src/hooks/form.ts`; los componentes de campo
  (`TextField`, `SelectField`, `NumberField`...) están en `src/components/form.tsx`.
- Convención (la siguen todos los forms de recursos; orders solo tiene create):
  - Un form por operación: `<resource>-create-form.tsx` y `<resource>-edit-form.tsx`, cada uno
    con su hook (`useXCreateForm({ onSuccess })`, `useXEditForm({ x, onSuccess })`) y su `withForm`.
    Sin `variant` ni ramas `if (x)` dentro del hook.
  - `lib/<resource>-schema.ts`: schema del form que extiende el zod generado con las reglas de
    UX, su tipo, y `toXFormValues(x)` para mapear la entidad a los valores editables.
  - Los hooks reciben `onSuccess`, no `setOpen`; quien contiene el form decide cómo cerrarse.
  - `onSubmit` hace `try { await mutateAsync } catch { applyServerErrors(formApi, error) }`
    (`src/lib/utils.ts`): los errores de DRF van a cada campo, y el resto (`non_field_errors`,
    `detail`, red, 500) a un error del form que `form.Form` muestra arriba (`FormError`).

## Estructura de las secciones
- **orders es el patrón de referencia**: `routes/_admin/orders/` (`index.tsx`, `$number/index.tsx`,
  `new/index.tsx`) y `features/orders/` (`components/`, `hooks/`, `lib/`).
- `customers`, `products`, `brands` y `categories` también siguen este patrón, con row actions
  vía `RowActionsProvider`.
- Envíos: `shipping-zones` (Settings) edita las zonas, con las provincias en un combobox de chips
  (`ProvinceMultiSelect`; nombres en `src/lib/provinces.ts`). El alta y la edición comparten
  `ShippingZoneFields`. El detalle de la orden muestra el envío y carga el seguimiento
  (`OrderShipping`).
- `revocations` (Sales): los pedidos del botón de arrepentimiento, con filtros de estado y fecha
  (`DataTableFilter`, `lib/revocation-filters.tsx`). Se aprueban o rechazan desde el drawer (`RevocationActions`), solo con
  `revocations.add_revocationrequest`.
- Las órdenes de la tienda se pagan con Mercado Pago y se facturan solas: el detalle de la orden
  muestra sus pagos (`OrderPayments`, `lib/payment-status.ts`). Una factura automática que quedó
  `rejected` o `unverified` se resuelve con los botones de siempre.
- `invoices` no tiene alta: las facturas se emiten desde las row actions de una orden pagada (con
  vista previa, `order-invoice-dialog.tsx`) y las notas desde una factura autorizada
  (`invoices/$id/credit-note`, `debit-note`). Emitir devuelve 2xx también si ARCA rechaza: el
  resultado está en el `status` del comprobante (`toastEmission`).
- Las etiquetas de los códigos de ARCA (documento, condición de IVA, alícuota) están en
  `src/lib/fiscal.ts`; `SelectField` acepta opciones numéricas para esos enums.
- Las secciones nuevas necesitan una entrada en `src/components/app-sidebar.tsx`. `/new-admin-section` arma una.

## UI
- Componentes base de `@workspace/ui/components/*`. Los componentes nuevos de shadcn se agregan en
  `packages/ui`, no acá.
- Helpers en `src/lib/utils.ts` (`formatPrice` formatea en es-AR).
- Imágenes de productos y clientes: `MediaAvatarImage` (`src/components/media-avatar-image.tsx`)
  en lugar de `AvatarImage`, con la miniatura de la API y el tamaño en px en que se muestra:
  `<MediaAvatarImage src={x.image} thumbnail={x.image_thumbnail} size={24} />`. Usa la miniatura
  (128×128 WebP, la genera Django al guardar la imagen) si alcanza a 2x, y la original si no.
  Los serializers con `image` exponen también `image_thumbnail`; `manage.py generate_thumbnails`
  genera las que falten.
- Statuses: label y color de cada valor en `lib/<resource>-status` como
  `<resource>Statuses: Record<XStatus, StatusDefinition>` (el tipo generado), con los labels escritos
  a mano; nunca derivados del valor. Se muestran con `StatusBadge` / `StatusDot` de
  `src/components/status.tsx` (badge outline con un dot de color), que es el único lugar con las
  clases de cada color. Las opciones de selects, menús y filtros salen de
  `statusOptions(zXStatus.options, xStatuses)`, con el dot como ícono. Al regenerar la API, el
  typecheck marca los statuses nuevos que falten.

## Verificar
`pnpm --filter admin typecheck` y `pnpm --filter admin lint`; `pnpm --filter admin build` para el
bundle de producción.
