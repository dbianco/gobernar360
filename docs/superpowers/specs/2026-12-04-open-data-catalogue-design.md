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
- **No objetivos:** el perfil regional o el de la Provincia (usa CKAN); una API con filtros; que el
  municipio suba archivos propios.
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
