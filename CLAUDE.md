# ecomm

Monorepo pnpm + Turborepo: API REST en Django, dashboard de administración en React (Vite + TanStack
Router) y tienda en Next.js.
Corre dentro de un devcontainer (`.devcontainer/`): el contenedor `api` comparte la red de `db`, así que
Postgres y Redis (`redis://127.0.0.1:6379`) se acceden por localhost.

Responder en español. Código e identificadores en inglés, como el resto del repo.

## Estructura
- `apps/api` — Django 5.2 + DRF (apps `accounts`, `store`, `orders`, `billing`, `checkout`, `payments`,
  `assistant`), puerto 8000. Ver `apps/api/CLAUDE.md`.
- `apps/admin` — dashboard de administración, SPA con Vite + TanStack Router, puerto 3001 (en
  producción lo sirve Django). Ver `apps/admin/CLAUDE.md`.
- `apps/web` — tienda en Next.js 16, puerto 3000, con cuentas de clientes. Ver `apps/web/CLAUDE.md`.
- `packages/api-client` — generado con `@hey-api/openapi-ts` (cliente axios + zod + TanStack Query).
  Exports: `@workspace/api-client` (sdk/tipos), `/query` (query options), `/zod` (schemas), y
  lo mismo de django-allauth headless bajo `/allauth` (`/allauth/query`, `/allauth/zod`, `/allauth/client`).
- `packages/ui` — shadcn/ui con estilo `base-vega` (Base UI, sin Radix; lucide). `packages/data-table` — componentes y hooks compartidos de TanStack Table.
  La skill `shadcn` (`.claude/skills/shadcn`, copia oficial de shadcn-ui/ui) usa el CLI: correrlo con
  `pnpm dlx shadcn@latest <cmd> -c packages/ui` (o `apps/admin` / `apps/web`); desde la raíz falla por ser monorepo.
  `add` escribe los componentes de UI en `packages/ui` según los aliases del `components.json`.
  `cn` viene del paquete `cn` (`import { cn } from "cn"`), el mismo que usa el CLI; no hay utilidad
  propia. Composición con `render={<Button />}`, no `asChild`.
  Links con estilo de botón: `<Link className={buttonVariants({...})}>`, no `<Button render={<Link />}>`
  (el `Button` de Base UI fuerza `role="button"`; así lo indica la doc de shadcn).
- `packages/{eslint,prettier,typescript}-config` — configuración compartida de herramientas.
- `deploy/` — producción: Docker Compose en un VPS detrás de Cloudflare Tunnel (api, que también
  sirve el admin, Postgres, Redis), imágenes en R2 y backups. Ver `deploy/README.md`. La imagen es
  `apps/api/Dockerfile` (contexto `apps/api`, más la raíz como contexto `repo` para el build del
  admin: `docker build --build-context repo=. apps/api`). El CI está en `.github/workflows/ci.yml`.
  Dependabot (`.github/dependabot.yml`) abre un PR agrupado por ecosistema y semana; no actualiza las
  imágenes de `services` del CI: al subir Postgres o Redis en `deploy/compose.yml`, subirlas también ahí.

## Comandos (desde la raíz)
- `pnpm dev` — todas las apps; `pnpm --filter admin dev` para una sola. El de la API corre antes
  `apps/api/bin/dev-setup.sh`: instala `requirements.txt` si cambió (la imagen solo lo instala al
  hacer rebuild) y aplica las migraciones
- `pnpm lint`, `pnpm typecheck`, `pnpm format`
- `python apps/api/manage.py test [app]` — tests de la API
- `python apps/api/manage.py makemigrations` / `migrate`
- `python apps/api/manage.py seed [--reset [--purge-homologation]]` — datos de desarrollo desde
  `apps/api/seed/dev.json`; `--purge-homologation` borra también los comprobantes emitidos en
  homologación (consultar antes: se pierde el registro de esa numeración)
- `python apps/api/manage.py seed_conversations [--user USER] [--reset]` — conversaciones de ejemplo del
  asistente desde `apps/api/seed/conversations.json`

## Flujo del contrato de la API (importante)
Todo cambio en models/serializers/views que afecte a la API tiene que seguirse de:
1. `pnpm generate:schema` — escribe `packages/api-client/schema.yml` y la spec de allauth,
   `packages/api-client/allauth.json` (los dos en .gitignore)
2. `pnpm generate:api` — regenera `packages/api-client/src/**` (se commitea)
3. `pnpm typecheck` — corregir lo que se rompa en admin/web

Nunca editar a mano `packages/api-client/src/**/*.gen.ts`. La skill `/regen-api` corre este flujo.
El job `api-client` del CI regenera el cliente y falla si difiere de lo commiteado: el cambio de la
API y el cliente regenerado van en el mismo commit.

## Secretos y datos personales
- `apps/api/certs/` (certificado/clave de ARCA), `apps/api/.env`, `db.env` y `apps/api/media/` son
  solo locales. Nunca commitearlos ni mostrar su contenido.
- Nunca poner CUIT/CAE reales en código ni en tests; usar valores ficticios (ej. CUIT `20123456786`).

## ARCA (facturación)
- `arca-client` es un paquete externo fijado por commit en `apps/api/requirements.txt`. Su código
  está en `/workspace/arca-client` con su propio CLAUDE.md: leerlo para entender la API, pero no
  editar ese repo desde acá.
- La skill `arca-client` (`.claude/skills/arca-client`) tiene las reglas de uso de la librería: no
  duplicar facturas ante un corte, caché del ticket de acceso, verificación. Es una copia de
  `plugins/arca-client/skills/arca-client` de ese repo: no editarla acá; para actualizarla, volver a
  correr el `curl` de su README ("Uso con agentes").
- Homologación no es gratis: cada comprobante emitido consume numeración. No correr tests con
  `ARCA_INTEGRATION_TESTS=1` ni emitir facturas contra ARCA sin preguntar antes.
- Las órdenes pagadas con Mercado Pago se facturan solas (`AUTO_INVOICE`). En dev es `sample`
  (comprobantes inventados, nunca ARCA): no pasarlo a `arca` sin preguntar. Ver
  `docs/architecture/payments.md`.

## Git
- Conventional Commits con scope, mensajes en español:
  `refactor(admin): ...`, `fix(billing): ...`, `feat(api): ...`.
- El trabajo diario va en `main` (todavía no hay producción). Commitear o pushear solo cuando se pide.
