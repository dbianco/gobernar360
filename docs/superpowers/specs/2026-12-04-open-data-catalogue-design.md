# Catálogo de datos abiertos — diseño

Tarea `docs/tasks/12-open-data-catalogue.md`. Se apoya en la página pública (tarea 05), las fotos
mensuales (02) y los equipamientos de IDECOR (21). Lo que se sabe del perfil está en
`docs/standards/cordoba.md`, punto 1.

## Para qué

La guía nacional para provincias y localidades pide publicar datos abiertos con metadatos que un
portal pueda leer. Un municipio que lo hace gana visibilidad y el portal nacional puede cosecharlo.

## Objetivos, no objetivos y anti-objetivos

- **Objetivos:** que el administrador elija qué conjuntos publicar; una página para personas; un
  `data.json` en el perfil nacional; fechas de actualización reales; el historial de indicadores
  como serie de tiempo.
- **No objetivos:** el perfil regional o el de la Provincia (usa CKAN); una API con filtros. (Subir
  archivos propios no lo era al principio; ver *Segunda parte*.)
- **Anti-objetivos:** que una ruta pública lea tablas del municipio; que salga una fila por
  persona, un texto escrito por alguien o un conteo chico; que un conjunto parezca actualizado
  porque alguien abrió la página.

## Qué es un conjunto de datos

Lo define el código, no el usuario: `DatasetDefinition` (`platform/open_data/contract.py`), en
`DashboardModule.datasets` o entre los de la plataforma. Tiene clave, título, descripción, temas,
periodicidad, columnas y una consulta.

**No hay forma de declarar texto libre.** Una columna de texto dice a qué lista cerrada pertenece
(`values`) o que es oficial (`official`), copiada de la fuente que el conjunto nombra. Un número
dice si cuenta registros (`count`), para saber si se enmascara. Lo demás lo rechaza el
constructor. Y como una declaración puede estar mal, `catalogue.prepare` lo controla celda por
celda al copiar: lo que no es lo que su columna declara sale vacío.

Primeros conjuntos:

| Clave | Qué tiene | Tema | Periodicidad |
|---|---|---|---|
| `indicadores-mensuales` | una fila por mes cerrado, una columna por indicador publicado | GOVE | `R/P1M` |
| `establecimientos-de-salud` | nombre, tipo, domicilio, sector y ubicación | HEAL | `eventual` |
| `establecimientos-educativos` | nombre, nivel, domicilio, sector y ubicación | EDUC | `eventual` |

## Decisiones

- **El historial sigue a la página pública.** Tiene los indicadores que la página publica, como los
  informes publicados: una sola elección, no dos que se contradigan.
- **Solo meses cerrados.** El mes en curso cambia todos los días.
- **Sin períodos faltantes:** un mes que nadie registró tiene su fila, vacía. **Una serie espera a
  tener dos valores** que se puedan mostrar: el validador nacional (`series-tiempo-ar`) rechaza el
  archivo entero si una tiene menos.
- **Conteos chicos: celda vacía**, no «menos de 5», porque la columna es numérica. La descripción
  de la columna lo dice, con el umbral.
- **Nombres del padrón: celda vacía**, no el conjunto entero. Una escuela puede llamarse igual que
  un vecino. El administrador ve cuántas celdas quedaron vacías.
- **Fechas.** Al publicar por primera vez, la que dicen los datos. Después cambia solo si cambia el
  contenido (se guarda su hash en `published_datasets`), y al momento en que el cambio se pudo ver:
  con la fecha del dato, un portal que cosecha por fecha se perdería cambios. `modified` y
  `dataModified` son iguales, porque de un conjunto no cambia otra cosa que los datos.
- **El email de contacto es obligatorio** para publicar, porque lo es en el perfil
  (`publisher.mbox`). No puede ser el de alguien del padrón.
- **Un catálogo que se queda sin conjuntos responde vacío, no 404:** así el portal que los cosechó
  se entera de que ya no están.
- **Identificadores estables:** la clave del conjunto, el `slug` del municipio (que no cambia,
  aunque cambie la dirección de la página) y la clave del indicador en el `id` de cada serie.
- **`field` solo en el CSV:** el `id` de una serie no se puede repetir en el catálogo.
- **CSV sin BOM**, a diferencia de las descargas internas: los programas lo toman como parte del
  nombre de la primera columna. La ñ se escribe `ni` en los nombres (`prestaciones_del_anio`).
- **`HEAD` en cada dirección:** `pydatajson` revisa así los enlaces.
- **Licencias:** las seis que opendefinition.org recomienda para datos; por defecto CC BY 4.0.

## Modelo

- Elección, datos del municipio con RLS: `catalog_settings` y `published_datasets`.
- Copias, que cualquiera lee y solo escribe su municipio (`enable_public_copy_rls`):
  `public_catalogs` y `public_datasets`, con el CSV y el JSON ya hechos.
- Se copian en `publication.refresh_site`, `refresh_indicators` (cada corrida de
  `snapshot-indicators`) y `refresh_datasets` (al elegir y al importar equipamientos).

## Validación

- En las pruebas, con los esquemas guardados en `docs/standards/schemas/ar-metadata-profile`.
- A mano, el 2026-12-04, sobre los datos de ejemplo: `pydatajson` 0.4.67 (`is_valid_catalog` y
  `validate_catalog` con `broken_links=True`) y `series-tiempo-ar` 0.4.0, sin errores. Las dos
  bibliotecas son viejas: hubo que usar una versión nueva de `pandas` y quitar un argumento que el
  `json` de Python 3.9 ya no acepta.

## Segunda parte: gestionar los datos (2026-12-04)

El responsable del producto pidió poder **subir y administrar** los datos del catálogo, y que el
público vea un **historial de cambios** con el número de versión, la fecha y la persona. Cambia dos
cosas de lo escrito arriba: hay conjuntos propios del municipio, y en los archivos que alguien sube
puede haber texto libre.

- **Permiso.** `memberships.manages_open_data`, además de quienes administran el municipio. No es un
  nivel de tablero: el catálogo no es un tablero. No incluye la página pública ni qué indicadores
  se publican.
- **Qué es una versión:** algo que el público pudo ver. Se crea al copiar, si lo que se va a mostrar
  es distinto de lo que mostró la última, sea por datos o por la ficha. Así las hay también de lo
  que la plataforma actualiza sola, y lo que se cambia con el conjunto oculto no inventa versiones
  que nadie vio: sale junto cuando se lo muestra, con la fecha de ese día.
- **Quién.** El nombre queda congelado en la versión, aunque la cuenta cambie o se vaya. Quien va a
  publicar ve antes que su nombre queda en el historial. Lo que hizo la plataforma (el cierre de un
  mes, una importación) dice «actualización automática». Antes de aplicar lo que alguien cambia se
  copia lo que ya había cambiado solo, para no atribuírselo.
- **Qué se puede subir.** Los conjuntos propios y los de `external=True` (escuelas y centros de
  salud): el archivo reemplaza lo de IDECOR hasta que alguien decida volver. El historial de
  indicadores no: sale de los tableros y se corrige ahí; su fecha tampoco se escribe a mano.
- **Archivos viejos.** Se conservan los de los conjuntos externos y se rehacen con las reglas de hoy
  (umbral y padrón). Los del historial de indicadores no se conservan: una versión vieja podría
  tener un indicador que ya no se publica. Los de una versión se pueden quitar para siempre; la
  entrada del historial queda.
- **El historial no delata al padrón:** que un nombre empiece a salir vacío no crea una versión.
- **Datos de personas en un archivo.** Lo que coincide con el padrón sale vacío, también los números
  de documento. Una columna que parece personal (por su nombre, o por tener emails o CUIL de
  personas) pide que quien sube el archivo confirme que se puede publicar, y queda en la auditoría.
  No se prohíbe: la nómina de funcionarios que pide la Provincia las tiene.
- **Conteos.** Una columna de números enteros «cuenta casos» hasta que se diga lo contrario: es el
  lado seguro. Se ve en la vista previa.
- **Cómo se lee un número.** Una columna se lee de una sola manera: si hay un `95,5` o un
  `1.250.300`, `95.400` son noventa y cinco mil. Si ninguno lo dice (`950`, `1.234`), se pregunta.

Modelo: `open_datasets` reemplaza a `published_datasets` (la migración 0027 conserva lo publicado y
quién lo publicó), `dataset_versions` guarda las versiones y `public_dataset_versions` es su copia
pública. `GET /api/public/<dirección>/datasets/<clave>/versions` es el historial y
`.../versions/<número>.csv` (o `.json`), los archivos de cada una.

## Confirmado por el responsable del producto (2026-12-04)

- **Los equipamientos de IDECOR se publican con la licencia que elija el municipio**, citando a
  IDECOR en `source`. Es una decisión suya, como la del 2026-11-25 sobre el uso de esos datos: en el
  repositorio no hay un documento de la Provincia.
- **Un texto que coincide con alguien del padrón sale vacío, aunque ya sea público** en su fuente.
  Se sabe lo que cuesta: quien compare el archivo con el de IDECOR puede deducir que alguien del
  padrón se llama así.

## Abierto

- Si la Provincia acepta este catálogo: preguntar a su Secretaría de Gobierno Abierto.
- `spatial`: falta el código oficial de cada municipio.
