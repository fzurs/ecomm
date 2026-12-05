# Admin: de Next.js a una SPA servida por Django

Decisión de diciembre de 2026. El admin (`apps/admin`) dejó Next.js 16 y pasó a ser una SPA de
React con Vite y TanStack Router. En producción la sirve Django, en el mismo origen que la API.
La tienda (`apps/web`) sigue en Next.js: ahí el render en el servidor y el SEO sí importan.

## Por qué

El admin ya era una SPA que corría dentro de Next:

- De 178 archivos, solo 2 eran componentes de servidor de verdad (el layout raíz y una home
  vacía), y ninguno pedía datos.
- No había server actions, route handlers, `cookies()`/`headers()` ni prefetch en el servidor.
  Todos los datos iban por TanStack Query desde el navegador.
- Next hacía cinco cosas concretas:
  - el rewrite de `/api` a Django;
  - el redirect optimista de `proxy.ts`;
  - el optimizador de `next/image`;
  - `next/font`;
  - el error boundary de `error.tsx`.

Por esas cinco cosas, producción pagaba un servidor de Node, un contenedor, un volumen de
caché y un build pesado.

## Ventajas

### Producción más liviana
- **Un contenedor menos y sin Node en producción.** El servicio `admin` de `deploy/compose.yml`
  ya no existe. La imagen de la API trae el build del admin (`apps/admin/dist`), y gunicorn lo
  sirve con WhiteNoise. Es lo que más ayuda en el VPS chico: un proceso de Node menos en memoria.
- **Build sin problemas de memoria.** El build de Next necesitaba `--max-old-space-size=3072`
  para no quedarse sin memoria en servidores chicos (commit `8e555d39`). El de Vite tarda unos 2 s
  y no necesita ajustes. `pnpm --filter admin build`, que incluye el typecheck, tarda unos 17 s.
- **Sin volumen de imágenes.** `next/image` achicaba las fotos en el servidor de Next y guardaba
  el resultado en un volumen (`admin-images`). Ahora Django genera una miniatura de 128×128 en
  WebP al guardar cada imagen (`image_thumbnail`). Se calcula una vez y se sirve desde R2 como
  cualquier imagen.
- **Una sola imagen para construir y deployar** (`apps/api/Dockerfile`). El admin no necesita
  variables de build (`API_URL`, `MEDIA_URL`).

### Sin proxy entre el admin y la API
Antes, el navegador hablaba con Next, que reenviaba `/api` a Django. Ese reenvío tenía que
mantener varias cosas a mano:

- el `Host` (`ALLOWED_HOSTS=api`);
- el `X-Forwarded-Host`, del que dependen las passkeys;
- el `X-Forwarded-Proto`, para que Django sepa que el request vino por HTTPS;
- la barra final de las URLs de DRF (`skipTrailingSlashRedirect`);
- el streaming del asistente, que no tiene que quedar en un buffer.

Ahora el admin y la API son el mismo origen, sin nada en el medio:
- Las cookies (`sessionid`, `csrftoken`) siguen en el dominio del admin y CORS sigue vacío.
- La passkey toma el dominio del `Host`, que ya es el correcto (`accounts/adapter.py`).
- Desaparece una clase entera de errores de configuración del rewrite.

### Desarrollo
- **Rutas tipadas.** Un `<Link to>` o un `navigate` a una ruta que no existe, o sin sus params,
  no compila. Antes eran strings (`` href={`/orders/${n}`} ``).
- **Loaders.** Las páginas de detalle piden sus datos al entrar a la ruta (`ensureQueryData`), en
  paralelo con la carga del código de la página. Los errores y la carga tienen un solo componente
  cada uno (`src/components/route-error.tsx`), en lugar de depender de los boundaries implícitos
  de Next.
- **Menos lo que hay que saber del framework.** No hay que razonar sobre `"use client"`, server
  components, caché de Next ni middleware para una app que es 100% cliente. Los 57 `"use client"`
  se fueron.
- **Código de cada sección separado de las rutas.** `src/routes/` tiene las páginas, y
  `src/features/<sección>/` los componentes, hooks y lógica, con imports `@/`.

### API más ordenada
- **Toda la API bajo `/api/`** también en Django (`config/urls.py`), el mismo path que ven los
  navegadores.
- El cliente generado no cambió de nombres: el schema y la spec de allauth recortan el prefijo.

## Lo que cuesta

- **Sin redirect optimista.** `proxy.ts` mandaba a `/login` antes de renderizar si faltaba la
  cookie `sessionid`. Una SPA no puede leerla (es HttpOnly), así que `AuthGuard` pregunta la sesión
  y recién ahí redirige: se ve un spinner un instante.
- **El admin se deploya con la API.** Un cambio solo del admin igual reconstruye y reinicia la
  imagen de la API.
- **gunicorn sirve los archivos del admin.** Son pocos y con nombres con hash: se cachean como
  inmutables en el navegador y en Cloudflare (`WHITENOISE_IMMUTABLE_FILE_TEST`), y la página
  (`index.html`) va sin caché, así un deploy se ve en la próxima carga.
- **Bundle inicial grande.** El chunk principal pesa unos 930 kB (290 kB con gzip). Las páginas ya
  se cargan por separado (`autoCodeSplitting`). Si hace falta, se puede partir más.
- **Dos copias de paquetes con pnpm.** `@workspace/data-table` resolvía su propia copia de `nuqs`
  y no veía el adapter del router. Se resolvió con `resolve.dedupe` en `vite.config.ts`: un
  paquete nuevo con contexto compartido puede necesitar lo mismo.

## Dónde está cada cosa

| Qué | Dónde |
| --- | --- |
| Rutas, loaders, navegación | `apps/admin/CLAUDE.md`, `apps/admin/src/routes/` |
| Servidor de dev y proxy a Django | `apps/admin/vite.config.ts` |
| Cómo lo sirve Django | `config.views.admin_spa`, `WHITENOISE_ROOT` en `config/settings/prod.py` |
| Imagen y deploy | `apps/api/Dockerfile`, `deploy/compose.yml`, `deploy/README.md` (incluye cómo migrar un servidor con el deploy anterior) |
| Sesión y same-origin | [`auth.md`](auth.md) |
| Miniaturas | `store.models.ImageThumbnailMixin`, `manage.py generate_thumbnails` |
