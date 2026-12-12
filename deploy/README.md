# Deploy: API y admin en un VPS, detrás de Cloudflare

Producción en modo solo admin (`STORE_ENABLED=false`): las órdenes se cargan y se facturan desde
el admin. **Etapa de prueba:** se factura en la homologación de ARCA (sección 3). Esos comprobantes
no tienen validez fiscal, y para facturar de verdad se arranca con la base vacía. Los checklists de configuración, cuentas y base están en
[`docs/production.md`](../docs/production.md). Acá está cómo se arma la infraestructura.

```
navegador ──HTTPS──> Cloudflare (Access) ──Tunnel──> cloudflared ──> api (gunicorn, :8000)
                                                                     el admin (/, /assets/*)
                                                                     y la API (/api/*)
                                             Postgres, Redis <──────────┘ │ └──> ARCA
                                                                          ▼
                                                        R2 (media.<dominio>, imágenes)
```

- El VPS no abre puertos web: cloudflared sale hacia Cloudflare y publica solo `admin.<dominio>`.
- Django sirve el admin: la imagen de `api` trae su build (Vite, `apps/admin/dist`), WhiteNoise
  manda sus archivos y `config.views.admin_spa` su página para cualquier ruta que no sea `/api/`.
  El admin y la API son el mismo origen sin ningún proxy en el medio.
- El servicio `worker` (`manage.py db_worker`, misma imagen y entorno que `api`) corre las tareas
  encoladas en Postgres: las emisiones a ARCA, su verificación y los mails que las esperan.
  Ningún request llama a ARCA para emitir. Al pararlo termina la tarea en curso (hasta 10 min,
  `stop_grace_period`); si muere a mitad de una emisión, el comprobante queda `unverified` y se
  verifica solo.
- Las imágenes van a un bucket R2 público. El admin muestra las miniaturas que genera Django
  (`image_thumbnail`).
- Archivos de este directorio:

  | Archivo | Para qué |
  | --- | --- |
  | `compose.yml` | Los servicios. |
  | `deploy.sh` | Cada deploy. |
  | `postgres/init.sh` | Crea el rol de la app, sin superusuario. |
  | `backup/` | Dump cifrado a R2 y restauración. |

## 1. Cloudflare

1. **Dominio:** agregar la zona.
   - Un `.com.ar` se registra en NIC.ar y se le ponen los nameservers que da Cloudflare.
   - Un `.com` se puede registrar directo en Cloudflare Registrar.
2. **SSL/TLS:**
   - Modo **Full**.
   - *Always Use HTTPS* activado.
   - *Minimum TLS Version* 1.2.
   - HSTS lo manda Django; no hace falta activarlo acá.
3. **R2:**
   - **`ecomm-media`:**
     - En *Settings > Custom Domains*, agregar `media.<dominio>`. Es la `MEDIA_URL`.
     - Crear un *API token* de R2 con *Object Read & Write* solo sobre este bucket. Da
       `R2_ACCESS_KEY_ID` y `R2_SECRET_ACCESS_KEY`.
     - El *Account ID* (`R2_ACCOUNT_ID`) está en la página de R2.
   - **`ecomm-backups`:**
     - Privado, sin dominio.
     - Una *Object lifecycle rule* que borre los objetos de más de 90 días.
     - Un token propio, también *Object Read & Write* solo sobre este bucket.
4. **Tunnel** (*Zero Trust > Networks > Tunnels*):
   - Crear uno de tipo *Cloudflared* y copiar su token a `cloudflared.env`.
   - En *Public hostnames*: `admin.<dominio>` → servicio `HTTP` → `api:8000`.
5. **Access** (*Zero Trust > Access > Applications*, gratis hasta 50 usuarios):
   - Una *Self-hosted application* sobre `admin.<dominio>`.
   - Política *Allow*: los emails del staff, con *One-time PIN* (o Google).
   - Otra aplicación sobre `admin.<dominio>/api/health/`, con una política *Bypass* para
     *Everyone*, así llega el monitor.
   - Es una capa delante del login con 2FA, no lo reemplaza. Las passkeys siguen atadas a
     `admin.<dominio>`.
6. **Mail:** cargar en el DNS los registros SPF, DKIM y DMARC que dé el proveedor de SMTP (Resend,
   Postmark, Brevo, SES). Cloudflare Email Routing solo recibe.
7. **Monitor:** un chequeo HTTP cada 5 minutos contra `https://admin.<dominio>/api/health/` en
   UptimeRobot, Better Stack o similar, con alerta por mail. Responde 200 si la API llega a
   Postgres y a Redis, y 503 si no.

## 2. VPS

Ubuntu 24.04 LTS, 2 vCPU y 4 GB de RAM.

1. **Acceso:**
   - un usuario propio con `sudo` y clave SSH;
   - en `/etc/ssh/sshd_config`: `PasswordAuthentication no` y `PermitRootLogin no`;
   - `ufw default deny incoming`, `ufw allow OpenSSH` y `ufw enable`. Nada más: la web entra por
     el túnel.
   - `apt install unattended-upgrades`.
2. **Docker:** Docker Engine con el plugin de compose (repo oficial de Docker). Agregar el
   usuario al grupo `docker`.
3. **Repo:** `git clone https://github.com/fzurs/ecomm.git /srv/ecomm`, o la URL que corresponda.
4. **Secretos:** van en `/etc/ecomm/`, carpeta `750` del usuario. Cada archivo con `chmod 600`.
   Las claves nuevas se generan con
   `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.

   `compose.env` es para variables de Compose. Hoy no hace falta ninguna (el admin se buildea sin
   variables), pero `deploy.sh` y los comandos de acá lo pasan siempre: crearlo vacío.

   `db.env`:
   ```
   POSTGRES_PASSWORD=<clave nueva>      # superusuario: solo para administrar
   ECOMM_DB_PASSWORD=<otra clave nueva> # el rol de la app, sin SUPERUSER (postgres/init.sh)
   ```

   `api.env` (ver también [`apps/api/.env.example`](../apps/api/.env.example)):
   ```
   SECRET_KEY=<clave nueva>
   STORE_ENABLED=false
   ALLOWED_HOSTS=admin.<dominio>,api
   FRONTEND_ORIGINS=https://admin.<dominio>
   SECURE_PROXY_SSL_HEADER=true
   DATABASE_URL=postgres://ecomm:<ECOMM_DB_PASSWORD>@db:5432/ecomm
   REDIS_URL=redis://redis:6379
   MEDIA_URL=https://media.<dominio>/
   R2_ACCOUNT_ID=...
   R2_BUCKET=ecomm-media
   R2_ACCESS_KEY_ID=...
   R2_SECRET_ACCESS_KEY=...
   ARCA_ENVIRONMENT=homologacion        # etapa de prueba; produccion al facturar de verdad (sección 3)
   ARCA_CERTIFICATE_PATH=/run/arca/homologacion/ecomm-server.crt
   ARCA_PRIVATE_KEY_PATH=/run/arca/homologacion/ecomm-server.key
   ARCA_POINT_OF_SALE=1                 # en producción, el punto de venta para web services
   ARCA_ISSUER_VAT_CONDITION=responsable_inscripto   # o monotributo
   ARCA_ISSUER_LEGAL_NAME=...
   ARCA_ISSUER_ADDRESS=...
   ARCA_ISSUER_ACTIVITY_START=AAAA-MM-DD
   ARCA_ISSUER_GROSS_INCOME=...
   EMAIL_URL=smtp+tls://<usuario>:<clave>@<host>:587
   DEFAULT_FROM_EMAIL=<Nombre> <no-reply@<dominio>>
   STORE_NAME=<Nombre>
   WEB_CONCURRENCY=2                    # workers de gunicorn (3 si se omite); 2 en un servidor de 1 GB
   ```
   Notas sobre `api.env`:
   - `ALLOWED_HOSTS=admin.<dominio>,api`: el admin llega con su dominio (cloudflared no cambia el
     `Host`); `api` es el del healthcheck y la red de Docker.
   - `SECURE_PROXY_SSL_HEADER=true`: cloudflared manda el `X-Forwarded-Proto: https` de Cloudflare.

   `cloudflared.env`:
   ```
   TUNNEL_TOKEN=<token del túnel>
   ```

   `backup.env`:
   ```
   PGPASSWORD=<ECOMM_DB_PASSWORD>
   AGE_RECIPIENT=age1...                # clave pública (ver Backups)
   R2_BACKUP_BUCKET=ecomm-backups
   RCLONE_CONFIG_R2_TYPE=s3
   RCLONE_CONFIG_R2_PROVIDER=Cloudflare
   RCLONE_CONFIG_R2_ENDPOINT=https://<R2_ACCOUNT_ID>.r2.cloudflarestorage.com
   RCLONE_CONFIG_R2_ACCESS_KEY_ID=<token de ecomm-backups>
   RCLONE_CONFIG_R2_SECRET_ACCESS_KEY=...
   RCLONE_CONFIG_R2_NO_CHECK_BUCKET=true
   ```
5. **Carpeta del certificado de ARCA:** la escribe el contenedor de la API (uid 10001):
   `sudo install -d -o 10001 -g 10001 -m 700 /etc/ecomm/arca`.

## 3. Certificado de ARCA

El certificado se genera en el servidor: su clave no pasa por otra máquina. El asistente
(`arca-setup`, de arca-client) es interactivo. La clave va **sin contraseña**, porque la API no la
soporta.

```bash
cd /srv/ecomm
docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env build api
docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env run --rm --no-deps \
  -v /etc/ecomm/arca:/arca-setup -w /arca-setup api arca-setup
```

La carpeta va en `/arca-setup` y no en `/run/arca`: ahí el servicio ya la monta de solo lectura.
En el servidor queda en el mismo lugar (`/etc/ecomm/arca`), que la API ve como `/run/arca`.
Al final, el asistente ofrece probar un login contra el WSAA: **responder que no**. El ticket que
obtiene quedaría en el contenedor descartable, y ARCA no entrega otro a la API por hasta 12 h.

### Etapa de prueba: homologación

El servidor usa **su propio** certificado de homologación, no el de desarrollo. ARCA no entrega
otro ticket de acceso mientras haya uno vigente para ese certificado (hasta 12 h), y el servidor
y tu máquina guardan el suyo en distintos Redis: compartiendo el certificado, uno de los dos se
queda sin poder facturar.

1. En el asistente, responder:
   - ambiente `homologacion`;
   - la misma CUIT que en desarrollo;
   - alias `ecomm-server`;
   - carpeta base `/arca-setup`.

   Los archivos quedan en `/etc/ecomm/arca/homologacion/ecomm-server.{key,crt}`.
2. Pegar el CSR en *WSASS - Autogestión Certificados Homologación* y pegar el certificado
   emitido.
3. En WSASS, autorizar el certificado al servicio `wsfe`.

Lo que hay que saber de esta etapa:
- **Los comprobantes no tienen validez fiscal:** el CAE es de prueba. No se le entregan a un
  cliente como factura, y esas ventas no quedan facturadas ante ARCA.
- **Cada emisión consume numeración de homologación**, igual que en desarrollo. Los números los
  da ARCA, así que compartir el punto de venta con desarrollo no genera choques.
- **No se pueden borrar después:** los triggers protegen a los comprobantes con CAE, también por
  SQL.

### Pasar a facturar de verdad

1. Generar el certificado de producción con el mismo asistente:
   - ambiente `produccion`, alias `ecomm` y carpeta base `/arca-setup`;
   - el CSR se pega en *Administración de Certificados Digitales*, con clave fiscal;
   - en *Administrador de Relaciones de Clave Fiscal*, asociar el certificado al servicio `wsfe`.
2. Dar de alta un punto de venta para **web services** (*Administración de puntos de venta y
   domicilios*, sistema "RECE para aplicativo y web services").
3. **Arrancar con la base vacía.** Los comprobantes de homologación no se mezclan con los reales
   y no se pueden borrar uno por uno.
   - Lo que se quiera conservar (productos, clientes) se vuelve a cargar desde el admin. No hay
     exportación: no se copia la base para eso.
   - Bajar el stack, borrar el volumen de Postgres (`docker compose ... down` y
     `docker volume rm ecomm_postgres-data`) y correr `deploy.sh`. Se vuelve a ejecutar
     `postgres/init.sh`.
   - Repetir lo de "Después, una sola vez" de la sección 4.
   - Las imágenes de la etapa de prueba quedan en el bucket `ecomm-media`: vaciarlo desde el
     dashboard de R2 antes de volver a cargar.
4. En `api.env`:
   - `ARCA_ENVIRONMENT=produccion`;
   - las rutas `/run/arca/produccion/ecomm.{crt,key}`;
   - el punto de venta nuevo en `ARCA_POINT_OF_SALE`.
5. Redis puede quedar como está: los tickets se guardan por ambiente y certificado.
6. La primera factura real se hace con cuidado (sección 4, punto 4).

Si una clave se filtra: revocar su certificado (en WSASS o en ARCA) y generar otro.

## 4. Primer deploy

```bash
/srv/ecomm/deploy/deploy.sh
```

Hace `git pull` y el build de las imágenes, levanta Postgres y Redis, corre `migrate` y
`check --deploy` (falla con cualquier warning), y levanta todo esperando los healthchecks.

Después, una sola vez:

1. **Rol de solo lectura:** el rol lo crea el superusuario (el de la app no puede crear roles), y
   los permisos los da el dueño de las tablas, con las tablas ya hechas.
   ```bash
   docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env exec -T db \
     psql -U postgres -c "CREATE ROLE ecomm_readonly NOLOGIN;"
   docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env exec -T db \
     psql -U ecomm ecomm < docs/sql/readonly_role.sql
   ```
2. **Cuentas del staff:** una por persona. En su primer login, cada una configura el 2FA.
   ```bash
   docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env exec api \
     python manage.py create_operator <usuario> --role Administración
   ```
   Además, agregar su email a la política de Access.
3. **Verificación:**
   - `https://admin.<dominio>` pide Access y después el login. El login no tiene que entrar en
     loop: si redirige a sí mismo, Django no está viendo HTTPS (`SECURE_PROXY_SSL_HEADER`).
   - Registrar una passkey, subir la imagen de un producto y verla en el listado.
   - Despachar una orden de prueba a un email propio: el mail llega y pasa SPF y DKIM.
   - `/api/cart/` responde 404 (modo solo admin).
4. **Primera factura:**
   - **En homologación:** emitir una orden y ver que llegue a `authorized` con CAE. Los
     comprobantes de homologación no aparecen en *Comprobantes en línea*.
   - **En producción, con cuidado:** consume numeración real y un comprobante con CAE no se
     borra. Hacer una orden real de monto chico, emitirla y buscarla en *Comprobantes en línea*.
     Si era de prueba, se anula con una nota de crédito desde el admin.

## Deploys siguientes

`deploy/deploy.sh`. Las migraciones corren antes de reemplazar los contenedores.

`compose.env` (`MEDIA_URL`) entra en el build del admin: si cambia, el script lo rebuildea solo,
porque cambian los build args.

## Backups

1. **Par de claves de age** (en tu máquina, no en el servidor): `age-keygen -o ecomm-backups.key`.
   - La clave privada va al gestor de contraseñas.
   - La pública (`age1...`) va en `AGE_RECIPIENT`.
2. **Cron del servidor** (`crontab -e`), todos los días a las 4 (UTC):
   ```
   0 4 * * * docker compose -f /srv/ecomm/deploy/compose.yml --env-file /etc/ecomm/compose.env run --rm backup >> $HOME/ecomm-backup.log 2>&1
   ```
3. **Restauración, probada al menos una vez antes de cargar datos reales.**
   - Se hace en una base aparte. **Nunca se copia la base de producción a una máquina local**
     (`docs/production.md`).
   - Para listar los backups:
     ```bash
     docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env run --rm \
       --entrypoint restore.sh backup
     ```
   - Para bajar uno y restaurarlo en una base nueva:
     ```bash
     mkdir -m 700 /tmp/restore && cp ecomm-backups.key /tmp/restore/key.txt  # la privada, solo un rato
     docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env run --rm \
       -v /tmp/restore:/restore --entrypoint restore.sh backup <nombre>.dump.age
     docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env exec db \
       createdb -U postgres ecomm_restore
     docker compose -f deploy/compose.yml --env-file /etc/ecomm/compose.env exec -T db \
       pg_restore -U postgres -d ecomm_restore --no-owner < /tmp/restore/ecomm.dump
     # revisar, y después: dropdb ecomm_restore y rm -rf /tmp/restore
     ```

## Logs

Van a stdout y Docker los guarda en el servidor, rotados (`local`: 20 archivos de 50 MB por
servicio). Para leerlos: `docker compose ... logs api`.

Los loggers que importan son `audit` (logins, 2FA, operadores) y `billing` (autorizaciones de
ARCA).

## Migrar un servidor con el admin en Next (una vez)

Hasta diciembre de 2026 el admin era un contenedor de Next (`admin:3000`) que reenviaba `/api` a
Django. Ahora lo sirve Django. En un servidor que ya tenía el deploy anterior:

1. En `api.env`, `ALLOWED_HOSTS=admin.<dominio>,api`.
2. `deploy.sh`: construye la imagen de `api` con el admin adentro, y `--remove-orphans` baja el
   contenedor `admin`. El volumen `ecomm_admin-images` queda huérfano: `docker volume rm
   ecomm_admin-images`.
3. En el tunnel, el hostname `admin.<dominio>` pasa de `admin:3000` a `api:8000`. Access, el Bypass
   de `/api/health/` y el monitor no cambian. Las passkeys siguen sirviendo: el dominio es el mismo.
4. Las miniaturas de las imágenes que ya estaban: `compose exec api python manage.py
   generate_thumbnails`.
