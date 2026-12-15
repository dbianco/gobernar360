# Instalar y mantener gobernar360

Para quien administra servidores. No hace falta conocer el código. Todo corre en una sola máquina
con Docker; no se necesita ningún servicio en la nube.

## Qué necesitás

- Un servidor Linux (amd64 o arm64) con 2 procesadores, 4 GB de memoria y 40 GB de disco.
- [Docker Engine](https://docs.docker.com/engine/install/) 24 o posterior, con el complemento
  Compose.
- Los puertos 80 y 443 libres y abiertos a los usuarios.
- Un dominio que apunte al servidor, por ejemplo `gestion.municipio.gob.ar`. El certificado de
  HTTPS se pide y se renueva solo, y para eso el servidor tiene que ser alcanzable desde internet
  por el puerto 80.
- Una cuenta en un servidor de correo (SMTP). Sin ella nadie recibe su invitación para entrar.

## Instalar

1. Copiá el proyecto al servidor y entrá a su carpeta.

2. Prepará la configuración:

   ```bash
   cp deploy/.env.example deploy/.env
   chmod 600 deploy/.env
   ```

   Completala con un editor. Cada valor tiene su explicación, y los que dicen `CAMBIAR` son
   obligatorios:

   ```bash
   openssl rand -hex 24                         # para cada clave DB_..._PASSWORD, una distinta
   openssl rand -base64 32 | tr '+/' '-_'       # para cada clave GOBERNAR360_..._KEY, una distinta
   ```

   **Guardá una copia de `GOBERNAR360_SECRETS_KEY` y de `GOBERNAR360_BACKUP_KEY` fuera del
   servidor.** Sin la segunda, los respaldos no se pueden abrir, ni siquiera con acceso a todo lo
   demás.

3. Iniciá:

   ```bash
   alias g360='docker compose --env-file deploy/.env -f docker-compose.prod.yml'
   g360 up -d --build
   ```

   La primera vez tarda varios minutos. Si falta algo en la configuración, no inicia nada y lo dice:

   ```bash
   g360 logs check
   ```

4. Creá la primera cuenta, la del operador de la plataforma. Pide una clave:

   ```bash
   g360 exec api gobernar360 create-operator --email vos@municipio.gob.ar --full-name "Tu Nombre"
   ```

5. Entrá en `https://` y tu dominio con esa cuenta, creá el municipio, habilitá sus tableros y agregá
   a quien lo va a administrar. Le llega una invitación por email.

Para probarlo en tu computadora dejá `SITE_ADDRESS=localhost` y abrí `https://localhost`. El
navegador avisa que no conoce el certificado: es esperable, porque lo firma la propia instalación.

## Qué corre

| Servicio | Qué hace |
|---|---|
| `check` | Revisa la configuración y termina. Si no está en orden, nada más se inicia |
| `db` | La base de datos. No tiene salida ni entrada desde afuera |
| `migrate` | Pone la base al día y termina. Recién después inicia la API |
| `api` | La aplicación |
| `work` | Entrega los emails y los avisos, y hace el trabajo de cada día (indicadores a las 2:30, limpieza a las 3:00, avisos a las 7:30) |
| `backup` | El respaldo de cada día, a la hora de `BACKUP_AT` |
| `web` | Lo único expuesto: HTTPS, las páginas y el acceso a la API |

```bash
g360 ps                     # cómo está cada uno
g360 logs -f api work       # qué dicen, una línea en JSON por mensaje
```

Los registros no tienen datos de personas: de cada pedido se guarda la ruta, la respuesta y cuánto
tardó, sin direcciones, documentos ni identificadores.

Para vigilarla desde otro sistema:

- `https://tu-dominio/api/health/ready` responde 200 cuando puede atender, y 503 si no llega a la
  base (`database`) o si la base no está al día (`schema`).
- `g360 ps` muestra `backup` como `unhealthy` cuando pasa más de un día sin un respaldo.

## Respaldos

Cada día se hace una copia cifrada de toda la base, se comprueba que se pueda leer y se borran las
que sobran. Se conserva la última de cada uno de los últimos 7 días, 4 semanas y 12 meses.

```bash
g360 exec backup gobernar360 backup            # hacer uno ahora
g360 exec backup gobernar360 list-backups      # cuáles hay
```

Quedan en el volumen `gobernar360_backups`, **en el mismo servidor**: si se pierde la máquina, se
pierden. Completá `GOBERNAR360_BACKUP_S3_...` para que cada uno vaya también a otro lado (cualquier
servicio compatible con S3), o copiá los archivos vos:

```bash
docker run --rm -v gobernar360_backups:/de:ro -v "$PWD":/a alpine sh -c 'cp /de/*.enc /a/'
```

Hacé una restauración de prueba cada tanto, en otra máquina. Un respaldo que nunca se restauró es
una suposición.

## Restaurar

Con los servicios que usan la base detenidos:

```bash
g360 stop api work backup web
g360 up -d --wait db
g360 run --rm backup restore latest            # o el nombre de uno, como los lista list-backups
g360 up -d
```

Pregunta antes de reemplazar. La base que había no se borra: queda con otro nombre, que el comando
dice, para volver atrás. Si el respaldo está dañado o la clave no es la suya, no toca nada.

**En un servidor nuevo**: instalá hasta el paso 2 con las mismas `GOBERNAR360_SECRETS_KEY` y
`GOBERNAR360_BACKUP_KEY` (las claves de la base pueden ser otras), y restaurá con los comandos de
arriba. Si los respaldos están en S3 los encuentra solo. Si los tenés en archivos, ponelos primero en
el volumen:

```bash
docker run --rm -v gobernar360_backups:/a -v "$PWD":/de:ro alpine \
  sh -c 'cp /de/*.enc /a/ && chown 10001:10001 /a /a/*.enc && chmod 700 /a'
```

## Actualizar

```bash
g360 exec backup gobernar360 backup            # por las dudas
# traé la versión nueva del proyecto a esta carpeta, sin tocar deploy/.env
g360 up -d --build
```

La base se pone al día sola antes de que la API inicie; mientras tanto nadie puede entrar, en
general menos de un minuto. Mirá si `deploy/.env.example` trae algo que tu `deploy/.env` no tiene.

Para volver a la versión anterior: dejá el proyecto como estaba, restaurá el respaldo que hiciste
antes y volvé a iniciar.

## Cambios frecuentes

- **Las claves de la base `DB_APP_PASSWORD` y `DB_PUBLIC_PASSWORD`**: cambialas en `deploy/.env` y
  corré `g360 up -d --force-recreate`.
- **La del dueño, `DB_OWNER_PASSWORD`**: primero en la base
  (`g360 exec db psql -U gobernar360 -c '\password gobernar360'`) y después en `deploy/.env`.
- **El dominio**: `SITE_ADDRESS`, y `g360 up -d`. Los enlaces de los emails ya enviados apuntan al
  anterior.
- **`GOBERNAR360_SECRETS_KEY`**: al cambiarla, los municipios tienen que volver a cargar los datos
  secretos de sus conexiones, y quienes ingresan con CiDi, vincular de nuevo su cuenta.
- **El asistente de IA**: el token del proveedor no va en `deploy/.env`: lo carga quien opera la
  plataforma, una sola vez, en la página de la plataforma (*Asistente de IA*), y queda cifrado con
  `GOBERNAR360_SECRETS_KEY`. Al cambiar esa clave hay que cargarlo de nuevo. `GOBERNAR360_AI_MODE`
  tiene que quedar en `live` (la instalación no inicia con `fake`, que responde texto de prueba).
  Cada municipio decide después si lo activa.
- **`GOBERNAR360_BACKUP_KEY`**: los respaldos anteriores se abren solo con la anterior. Guardala.

## Si algo no anda

| Qué se ve | Qué mirar |
|---|---|
| No inicia nada | `g360 logs check`: dice qué falta en `deploy/.env` |
| El navegador no acepta el certificado | Que el dominio apunte al servidor y el puerto 80 sea alcanzable desde internet; `g360 logs web` |
| `api` se reinicia | `g360 logs api`. Si habla de un rol que ve todos los municipios, las conexiones se cambiaron a mano |
| No llegan los emails | `g360 logs work`, y la sección del correo en `deploy/.env`. Lo que no salió se reintenta solo |
| «Demasiados intentos» al entrar | Diez claves equivocadas en quince minutos. Se libera solo |

## Lo que protege esta instalación

- La API se conecta con un rol que no es dueño de las tablas y que no puede saltear las reglas que
  separan a los municipios. Si no fuera así, se niega a iniciar.
- Ningún proceso corre como administrador del contenedor, y sus sistemas de archivos son de solo
  lectura.
- El navegador solo puede pedir recursos a este servidor y a los de los mapas de fondo.
- Lo que queda a tu cargo: mantener al día el sistema operativo y Docker, limitar quién entra al
  servidor y guardar las claves.
