# Estándares públicos para los módulos de transparencia

Consultado el 2026-12-04. Reúne lo que se sabe de los estándares abiertos que conviene seguir en cuatro módulos propuestos en `docs/tasks/todo.md`: presupuesto (11), datos abiertos (12), inventarios de activos (10 y 16) y licitaciones (propuesta nueva). Sirve para trabajar sin conexión: los esquemas descargados están en `schemas/`.

**Qué se verificó y qué no.** Cada sección dice de dónde salió. Lo marcado **(sin verificar)** vino de un resultado de búsqueda o de la memoria y debe confirmarse en la fuente antes de apoyarse en ello. No hay un estándar internacional único para presupuesto ni para inventarios de activos; esas secciones lo dicen.

## Resumen: qué seguir en cada módulo

| Módulo | Estándar a seguir | Estado | Qué tomar |
|---|---|---|---|
| Licitaciones y contrataciones | **OCDS** (Open Contracting Data Standard) 1.1.5 | Maduro, usado en decenas de países | Modelo de proceso (planificación, licitación, adjudicación, contrato, ejecución), listas de códigos, formato de publicación |
| Obras públicas | **OC4IDS** 0.9.5 (OCDS + CoST IDS) | Versión 0.9, en uso | Ficha de proyecto de infraestructura con sus contratos |
| Datos abiertos (catálogo) | **DCAT 3** (W3C) y el **Perfil Nacional de Metadatos** de datos.gob.ar (`data.json`) | Recomendación W3C; perfil vigente | Campos de catálogo, dataset y distribución; el municipio podrá ser cosechado por el portal nacional |
| Presupuesto | **Fiscal Data Package** (formato) + clasificadores presupuestarios (COFOG y el manual argentino) | El paquete es borrador; los clasificadores son oficiales | Formato de intercambio y clasificaciones comparables |
| Inventarios de activos | **No hay estándar general.** Modelos por tipo de activo: FIWARE Smart Data Models (alumbrado); OC4IDS para obras | Fragmentado | Campos de cada tipo, no un esquema único |

Principios comunes a todos: la **Carta Internacional de Datos Abiertos** (abajo). La evidencia de la Provincia de Córdoba y de la Nación (portal de datos, transparencia activa de municipios, presupuesto, compras, Georef, Open311) está en `cordoba.md`.

## 1. OCDS: licitaciones y contrataciones

- **Qué es.** Un modelo común para publicar datos y documentos de todo el proceso de contratación. Versión 1.1.5. Documentación bajo licencia Apache 2.0. Fuente: <https://standard.open-contracting.org/latest/en/>. Esquema descargado: `schemas/release-schema.json` y `schemas/release-package-schema.json` (versión 1.1.5, JSON Schema).
- **Unidad de publicación.** Una *release* describe un momento de un proceso; el *record* junta todas las releases de un mismo proceso. Cada proceso tiene un `ocid` (identificador único; lleva un prefijo que identifica a quien lo publica).
- **Campos de primer nivel de una release:** `ocid`, `id`, `date`, `tag`, `initiationType`, `parties` (todas las organizaciones, referenciadas por `id`), `buyer`, `planning`, `tender`, `awards`, `contracts`, `language`, `relatedProcesses`.
- **Fases y campos principales:**
  - `planning`: `rationale`, `budget` (`id`, `description`, `amount`, `project`, `projectID`, `uri`), `documents`, `milestones`.
  - `tender`: `id`, `title`, `description`, `status`, `procuringEntity`, `items`, `value`, `minValue`, `procurementMethod` (+ `Details`, `Rationale`), `mainProcurementCategory`, `awardCriteria`, `submissionMethod`, `tenderPeriod`, `enquiryPeriod`, `awardPeriod`, `contractPeriod`, `numberOfTenderers`, `tenderers`, `documents`, `milestones`, `amendments`.
  - `awards[]`: `id`, `title`, `description`, `status`, `date`, `value`, `suppliers`, `items`, `contractPeriod`, `documents`, `amendments`.
  - `contracts[]`: `id`, `awardID`, `title`, `description`, `status`, `period`, `dateSigned`, `value`, `items`, `documents`, `milestones`, `amendments`, `implementation` (`transactions` con `id`, `date`, `value`, `payer`, `payee`; `milestones`; `documents`).
- **Bloques reutilizables:** `Organization` (`name`, `id`, `identifier` {`scheme`, `id`, `legalName`, `uri`}, `address`, `contactPoint`, `roles`), `Item` (`id`, `description`, `classification`, `quantity`, `unit`), `Value` (`amount`, `currency`), `Document` (`documentType`, `title`, `url`, `datePublished`, `format`), `Period` (`startDate`, `endDate`, `durationInDays`), `Milestone`.
- **Listas de códigos relevantes:**
  - Estado de licitación: `planning`, `planned`, `active`, `cancelled`, `unsuccessful`, `complete`, `withdrawn`.
  - Estado de adjudicación: `pending`, `active`, `cancelled`, `unsuccessful`.
  - Estado de contrato: `pending`, `active`, `cancelled`, `terminated`.
  - Método: `open` (abierta), `selective` (selectiva), `limited` (restringida), `direct` (contratación directa).
  - Categoría: `goods`, `works`, `services`.
  - Criterio de adjudicación: `priceOnly`, `costOnly`, `qualityOnly`, `ratedCriteria`.
  - Roles de las partes: `buyer`, `procuringEntity`, `supplier`, `tenderer`, `funder`, `enquirer`, `payer`, `payee`, `reviewBody`, `interestedParty`.
  - Etiquetas de release: `planning`, `planningUpdate`, `tender`, `tenderAmendment`, `tenderUpdate`, `tenderCancellation`, `award`, `awardUpdate`, `awardCancellation`, `contract`, `contractUpdate`, `contractAmendment`, `implementation`, `implementationUpdate`, `contractTermination`, `compiled`.
- **Contexto argentino.** El plan de gobierno abierto 2017-2019 de la Nación incluyó implementar OCDS en el sistema nacional de compras; una evaluación posterior lo da por cumplido solo en parte. Rosario (Santa Fe) trabajó un compromiso municipal de contrataciones abiertas desde 2021. Mendoza publica datos de contrataciones de su dirección provincial en el portal de datos de Open Contracting Partnership. No se encontró evidencia de que Córdoba, su provincia o sus municipios usen OCDS **(sin verificar: la búsqueda no fue exhaustiva)**. Fuentes: <https://www.open-contracting.org/country/argentina/>, <https://data.open-contracting.org/en/publication/137>.
- **Construido el 2026-12-05**: el tablero Compras (`docs/tasks/29-tenders-and-procurement.md`) exporta y publica *releases* 1.1.5 válidas contra `schemas/`. Falta confirmar con internet el prefijo `ocid`, que hoy es provisorio, y el código `AR-CUIT` del registro de CUIT en org-id.guide **(sin verificar)**.
- **Qué implica para gobernar360.** Un módulo de licitaciones municipal no necesita implementar todo OCDS. Conviene que sus tablas se puedan **exportar** como releases (un proceso por licitación) y que use las mismas listas de códigos, para que el municipio pueda publicar en el formato sin rehacer nada. `planning.budget.id` y `projectID` son el punto de unión con presupuesto y con proyectos.

## 2. OC4IDS: obras públicas

- **Qué es.** Juntar los contratos (OCDS) con la ficha del proyecto de infraestructura (CoST IDS). Versión 0.9.5, Apache 2.0, de Open Contracting Partnership y CoST. Fuente: <https://standard.open-contracting.org/infrastructure/latest/en/>.
- **Campos de un proyecto:** `id`, `updated`, `identifiers`, `publicAuthority`, `title`, `description`, `budget` (`amount`, `requestDate`, `approvalDate`, `budgetBreakdowns`, `finance`), `period`, `assetLifetime`, `locations`, `status`, `type`, `sector` (con subsectores como `transport.road`), `purpose`, `parties`, `relatedProjects`, `contractingProcesses`, `documents`, `forecasts`, `metrics`, `milestones`, `costMeasurements`, `transactions`, `completion` (`endDate`, `finalValue`, `finalScope`), `policyAlignment`, `benefits`, `social`, `environment`.
- **Fases (cada una con su período):** identificación, preparación, ejecución, finalización, mantenimiento, baja.
- **No se descargó su esquema JSON** (la dirección probada daba 404). Valores exactos de las listas de códigos **(sin verificar)**: están en la página de referencia de OC4IDS.
- **Relación con la plataforma.** El tablero de Proyectos ya tiene hitos, presupuesto por proyecto y ubicación. OC4IDS es la referencia si se quiere que un proyecto de obra se pueda exportar en formato estándar.

## 3. Datos abiertos: DCAT y el perfil argentino

- **DCAT 3** (W3C Recommendation, 22 de agosto de 2024; reemplaza a DCAT 2 sin invalidarlo). Clases: `Catalog`, `Dataset`, `Distribution`, `DataService`, `Resource`, `DatasetSeries`, `CatalogRecord`. Reutiliza Dublin Core (`title`, `description`, `issued`, `modified`, `publisher`, `license`, `language`), más FOAF, PROV-O, SKOS y ODRL. En una distribución, `downloadURL` es el enlace directo y `accessURL` puede ser una página de acceso. Fuente: <https://www.w3.org/TR/vocab-dcat-3/>. Vocabulario descargado: `schemas/dcat3.ttl`.
- **Perfil de Aplicación Nacional de Metadatos para Datos Abiertos** (datos.gob.ar): extensión de DCAT-AP; el catálogo se publica como `data.json` y se valida con `pydatajson`. **Verificado en una segunda ronda de búsqueda**: el detalle completo (campos obligatorios y recomendados, supertemas, periodicidades, series de tiempo) y los esquemas oficiales están en `cordoba.md` (punto 1) y en `schemas/ar-metadata-profile/`. Los campos del perfil *regional* que figuraban aquí antes se quitaron: tenían diferencias (por ejemplo, el nacional exige `superTheme` y `superThemeTaxonomy`).
- **Relación con `todo.md` 12.** Coincide con lo allí escrito: seguir el perfil nacional y validar con `pydatajson`. La regla de "sin datos personales y conteos pequeños enmascarados" no viene del estándar; es de la plataforma.

## 4. Presupuesto

No existe un esquema internacional único aceptado. Lo que hay:

- **Fiscal Data Package** (Frictionless Data / Open Knowledge). Extiende el *Tabular Data Package*: un `datapackage.json` que describe archivos CSV y asigna cada columna a un tipo fiscal (`value`, `value-currency:code`, `date:fiscal-year`, `administrative-classification`, `functional-classification`, `economic-classification`, `phase:id`, `geo:...`). Versión 1.0-rc.1, **borrador sin actualizar desde abril de 2018**. Fuente: <https://specs.frictionlessdata.io/fiscal-data-package/>. Sirve como formato de intercambio; no define las clasificaciones.
- **COFOG** (Clasificación de las Funciones del Gobierno, Naciones Unidas): diez divisiones, de 01 *servicios públicos generales* a 10 *protección social*, con grupos (69 según una oficina nacional de estadística) y clases. Publicada en 1980, revisada en 1999. Fuente: <https://unstats.un.org/unsd/classifications/cofog/revision>. Es la base de las comparaciones internacionales por función. La lista de las diez divisiones no se copió acá: consultarla en la fuente.
- **Clasificadores argentinos.** El *Manual de Clasificaciones Presupuestarias para el Sector Público Nacional* (quinta edición 2003, sexta 2013, y una séptima citada en el Boletín Oficial **(sin verificar la fecha)**) define la clasificación por **finalidad y función**, por **objeto del gasto** (incisos, partidas principales, parciales y subparciales; se aprueba hasta el tercer nivel) y por **carácter económico**. Los clasificadores contemplan provincias y municipios para consolidar información. Fuentes: <https://www.argentina.gob.ar/normativa/nacional/norma-85332/texto>, <https://www.argentina.gob.ar/normativa/recurso/85332/res71-2003clasifobjgasto/htm>.
- **Lo que falta saber, y es lo más importante para Noetinger:** qué clasificador y qué plan de cuentas usa el municipio y ante quién rinde. La Constitución de Córdoba (arts. 183 y 184) manda que cada municipio tenga **su propio Tribunal de Cuentas**, de modo que no es el Tribunal provincial; ver `cordoba.md`. El formato y el clasificador siguen sin encontrarse: hay que preguntarlo al municipio, porque define las columnas del archivo de carga de la propuesta 11.
- **No verificado:** el Manual de Estadísticas de Finanzas Públicas del FMI (GFSM 2014) y el Open Budget Survey. No se consultaron.

## 5. Inventarios de activos

- **No se encontró ningún estándar general para inventarios municipales** de flota, alumbrado, espacios verdes o inmuebles. Las ciudades que publican (Dublín, Nueva Gales del Sur, Washington D. C.) usan columnas propias (id, nombre, latitud, longitud). Lo único general de la zona es la norma ISO 55000 de gestión de activos, que es de gestión, no de datos **(sin verificar)**. Fuentes de las observaciones: resultados de búsqueda de 2026-12-04, no revisados uno por uno.
- **Alumbrado: FIWARE Smart Data Models**, licencia CC BY 4.0, repositorio original archivado y continuado en el proyecto Smart Data Models. Fuente: <https://fiware-datamodels.readthedocs.io/en/latest/StreetLighting/Streetlight/doc/spec.html>. Entidad `Streetlight` (la parte estructural va aparte, en `StreetlightModel`; hay también `StreetlightGroup` y `StreetlightControlCabinet`):
  - Obligatorios: `id`, `type`, `status` (`ok`, `defectiveLamp`, `columnIssue`, `brokenLantern`...), y `location` (Point GeoJSON) o `address`.
  - Opcionales útiles: `circuit`, `powerState`, `refStreetlightModel`, `refStreetlightGroup`, `refStreetlightControlCabinet`, `controllingMethod` (`group` o `individual`), `dateLastLampChange`, `dateServiceStarted`, `locationCategory` (`road`, `park`, `bridge`...), `lanternHeight`, `illuminanceLevel`, `image`, `annotations`, `areaServed`.
- **Otros tipos (vehículos, parques y jardines):** Smart Data Models tiene modelos para algunos, pero **no se consultaron** **(sin verificar)**.
- **Obras e infraestructura vial:** OC4IDS cubre el proyecto, no el inventario del activo. El *Austroads Data Standard for Road Management* (Australia y Nueva Zelanda) es la especificación pública de datos viales más completa que apareció, pero es de otra región y solo para caminos.
- **Qué implica.** Para estos módulos conviene un **núcleo común propio** (tipo de activo, identificador, ubicación en el mapa, estado, fecha de alta, responsable, foto) y campos por tipo tomados de los modelos existentes cuando los haya. Un inventario con ubicación entra en los mapas y zonas de `platform/geo` sin código extra (ver `CLAUDE.md`, *Located records*). Publicarlo es un dataset más del catálogo de datos abiertos.

## 6. Carta Internacional de Datos Abiertos

Seis principios, desarrollados en 2015 por gobiernos, sociedad civil y expertos (fuente: <https://opendatacharter.org/principles/>):

1. **Abiertos por defecto:** se presume público, con excepciones justificadas.
2. **Oportunos y completos:** publicados pronto, completos y, si es posible, en su forma original.
3. **Accesibles y utilizables:** fáciles de encontrar, en formatos legibles por máquina.
4. **Comparables e interoperables:** estándares compartidos para poder combinar y comparar.
5. **Para mejorar la gobernanza y la participación ciudadana.**
6. **Para el desarrollo inclusivo y la innovación.**

## 7. Cómo se unen los cuatro módulos

- Una **licitación** (OCDS) nace de una línea del **presupuesto** (`planning.budget`), se paga contra ella (`contracts[].implementation.transactions`) y, si es una obra, pertenece a un **proyecto** (OC4IDS, `projectID`). El vínculo entre módulos pasa por el contrato de *subjects* de `platform/subjects.py`, no por importaciones.
- Un **activo** del inventario (alumbrado, flota) se compra o se repara por una licitación y se mantiene con una partida del presupuesto.
- Todo lo que se publica es un **dataset** del catálogo (DCAT) y respeta las reglas de publicación de `platform/publication.py`: sin datos personales, conteos pequeños enmascarados.

## 8. Pendientes de esta investigación

- Averiguar el clasificador presupuestario y el formato de rendición del municipio y de su Tribunal de Cuentas (ver `cordoba.md`).
- Los demás pendientes de la ruta provincial están al final de `cordoba.md`.
- Descargar el esquema OC4IDS y sus listas de códigos si se decide construir obras.
- Revisar el Manual de Estadísticas de Finanzas Públicas (FMI) y el Open Budget Survey.
- Revisar Smart Data Models para flota y espacios verdes, y la ISO 55000.
- Los esquemas de `schemas/` se bajaron el 2026-12-04 de los repositorios oficiales; si cambian de versión hay que volver a bajarlos.

## Archivos descargados (`schemas/`)

| Archivo | Qué es | Fuente |
|---|---|---|
| `release-schema.json` | Esquema JSON de una release OCDS 1.1.5 | <https://standard.open-contracting.org/schema/1__1__5/release-schema.json> |
| `release-package-schema.json` | Esquema del paquete de releases OCDS 1.1.5 | <https://standard.open-contracting.org/schema/1__1__5/release-package-schema.json> |
| `dcat3.ttl` | Vocabulario DCAT 3 en Turtle | <https://www.w3.org/ns/dcat3.ttl> |
