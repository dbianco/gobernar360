# Evidencia de la Provincia de Córdoba y del nivel nacional (2026-12-04)

Segunda ruta de búsqueda, orientada a lo que ya hace o exige el Gobierno de Córdoba y la Nación, para ver qué formatos conviene seguir en las propuestas de `docs/tasks/todo.md`. Complementa `README.md` de esta carpeta. Los portales provinciales bloquean las descargas automáticas (error 403); se leyeron con el Playwright del proyecto (`frontend/node_modules/playwright`), que se identifica como un navegador común. Fuentes con enlace en cada punto. Lo marcado **(sin verificar)** debe confirmarse.

## Lo más útil, en pocas líneas

1. **Noetinger ya está en el portal provincial de datos abiertos**, con la ficha «Municipalidad de Noetinger - Transparencia activa» (CKAN, licencia ODC-PDDL). Publica cuatro conjuntos, los mismos que pide la Provincia a todos los municipios y comunas que se suman: nómina de funcionarios, escala salarial, ordenanza presupuestaria y ordenanza tarifaria. Es el **formato mínimo que el municipio ya cumple**, y un módulo de datos abiertos puede generar esos archivos en lugar de cargarlos a mano.
2. **La Provincia usa CKAN 2.11.5** y ofrece su API estándar (`/api/3/action/...`). No publica `data.json` (da 404): el catálogo de la Provincia no sigue el perfil nacional de metadatos tal cual, sino el modelo de CKAN. Para que un municipio sea «cosechable» por la Provincia habría que dar un catálogo CKAN o contactar a su Secretaría de Gobierno Abierto **(sin verificar cómo cosecha)**.
3. **Los municipios con control propio.** La Constitución provincial (arts. 183 y 184) garantiza que cada municipio tenga un **Tribunal de Cuentas propio** (o un organismo similar), elegido con representación de la minoría. Es decir: la rendición de cuentas de Noetinger se hace ante su Tribunal de Cuentas municipal, no ante el provincial. Esto **corrige** lo que decía `README.md` sobre el Tribunal de Cuentas provincial. Qué plan de cuentas y qué formato usa ese Tribunal **sigue sin averiguarse**: hay que preguntarlo en el municipio.
4. **La Provincia ya integra CiDi con las compras** (portal `compraspublicas.cba.gov.ar`, vinculación de representantes legales en CiDi). Es un dato más a favor de que el módulo de licitaciones y las propuestas 22 a 24 de CiDi vayan juntas.
5. **El estándar nacional de metadatos está verificado**: descargué el esquema oficial (carpeta `schemas/ar-metadata-profile/`). Ver el punto siguiente.

## 1. Perfil de Aplicación Nacional de Metadatos para Datos Abiertos (verificado)

Fuente: <https://datosgobar.github.io/paquete-apertura-datos/perfil-metadatos/>. Esquemas JSON oficiales (de `pydatajson`, <https://github.com/datosgobar/pydatajson>): `schemas/ar-metadata-profile/*.json` (catálogo, dataset, distribución, campo, vocabularios de periodicidad y supertemas). **Reemplaza** lo que `README.md` tomaba del perfil regional.

- **Base:** extensión de **DCAT-AP** de la Unión Europea, con elementos del perfil regional. Tres clases obligatorias (Catalog, Dataset, Distribution) y dos recomendadas (Field, Theme). La versión se declara en el campo `version` del catálogo (ejemplo `1.1`); el documento no declara una versión propia.
- **Discrepancia que el documento reconoce:** el diagrama y las tablas no coinciden en `source`, `landingPage`, `language` y `spatial` del dataset. Seguir las tablas.
- **Catálogo.** Obligatorios: `title`, `description`, `publisher` {`name`, `mbox`}, `dataset`, `superThemeTaxonomy` (`https://datos.gob.ar/superThemeTaxonomy.json`). Recomendados: `identifier` (minúsculas y guiones), `issued`, `modified`, `version`, `language`, `license`, `homepage`, `themeTaxonomy` (obligatorio si algún dataset usa `theme`). Opcionales: `rights`, `spatial`.
- **Dataset.** Obligatorios: `identifier`, `title` (≤100 recomendado, máximo 200), `description` (≤500 recomendado, máximo 1500), `publisher.name` (jerarquía separada por puntos), `distribution`, `superTheme`, `issued`, `accrualPeriodicity`. Recomendados: `publisher.mbox`, `contactPoint` {`fn`, `hasEmail`}, `theme`, `modified`, `keyword`, `temporal`, `license`. Opcionales: `source`, `landingPage`, `language`, `spatial`.
- **Distribución.** Obligatorios: `identifier` (solo a-z sin tildes, números, `_`, `-`, `.`), `title`, `downloadURL`, `accessURL`, `issued`. Recomendados: `description`, `type` (`file`, `api`, `code`, `documentation`), `field`, `modified`, `format`, `fileName`, `hash` (SHA-512), `license`. Opcionales: `mediaType`, `byteSize`, `rights`.
- **Campo (`field`).** `title` (a-z, números y `_`, ≤40 recomendado), `type` (`string`, `number`, `integer`, `date` `YYYY-MM-DD`, `time`, `date-time`, `boolean`, `binary`, `geo_point`, `geojson`, `array`, `object`, `any`), `description`; opcionales `id`, `units`, `specialType`, `specialTypeDetail`.
- **Supertemas (13):** `AGRI` agroganadería, pesca y forestación; `ECON` economía y finanzas; `EDUC` educación, cultura y deportes; `ENER` energía; `ENVI` medio ambiente; `GOVE` gobierno y sector público; `HEAL` salud; `INTR` asuntos internacionales; `JUST` justicia, seguridad y legales; `REGI` regiones y ciudades; `SOCI` población y sociedad; `TECH` ciencia y tecnología; `TRAN` transporte.
- **Periodicidad (ISO 8601):** `R/P1Y` anual, `R/P6M` semestral, `R/P3M` trimestral, `R/P1M` mensual, `R/P1W` semanal, `R/P1D` diaria, `R/PT1H` cada hora, `R/PT1S` continua, `eventual`; también `R/P10Y`, `R/P4Y`, `R/P3Y`, `R/P2Y`, `R/P4M`, `R/P2M`, `R/P0.5M`, `R/P0.33M`, `R/P0.5W`, `R/P0.33W`.
- **Licencia:** recomendada Creative Commons Attribution 4.0; se acepta cualquiera de opendefinition.org. **Herencia:** el dataset hereda licencia e idioma del catálogo; la distribución hereda del dataset.
- **Cobertura geográfica (`spatial`):** códigos argentinos de la *Guía de entidades interoperables* (por ejemplo `ARG`, `06007`), caja `[minLon, minLat, maxLon, maxLat]`, punto `[lon, lat]` o URI de GeoNames.
- **Cumplimiento.** El catálogo se publica como `data.json` (o XLSX compatible) con certificado SSL, y debe documentar todos los archivos tabulares y de datos (CSV, XLS/XLSX, JSON, GeoJSON, KML, SHP...), la documentación metodológica y las APIs.
- **Extensión de series de tiempo (`specialType: time_index`).** CSV en UTF-8, separador `,`, decimal `.`. Primera columna: índice temporal único y ordenado, con `specialType: "time_index"` y `specialTypeDetail` = frecuencia ISO. Sin períodos faltantes. Cada otra columna es una serie con `id` único. La **API de Series de Tiempo** de la Nación lee estas distribuciones. **Para gobernar360:** el historial mensual de indicadores (`indicator_snapshots`) encaja exactamente con este formato y se podría publicar como series de tiempo.
- **Pendiente:** el esquema de `pydatajson` no incluye el vocabulario completo de la extensión de series de tiempo ni la *Guía de entidades interoperables* (códigos de municipios). Falta bajar esa guía.

## 2. Guía para gobiernos provinciales y locales (verificado)

Fuente: <https://datosgobar.github.io/paquete-apertura-datos/guia-subnacionales/>.

- **Etapas 0 a 9:** concientización, equipo, capacitación, relevamiento, priorización, portal, preparación de datos, publicación, fomento del uso.
- **Datasets recomendados:**
  - Gobierno y sector público: nómina de funcionarios y salarios, declaraciones juradas, organigrama, registro de proveedores, contrataciones, pagos de contrataciones, servicios, trámites, denuncias, permisos.
  - Economía y finanzas: **presupuesto por área, programa o función, con modificaciones y ejecución trimestral.**
  - Obras públicas: dentro de contrataciones, vincular los contratos de diseño, construcción y fiscalización de una misma obra.
  - Regiones y ciudades: límites, mapa de la ciudad (salud, educación, espacios públicos), catastro y titulares.
  - Transporte: horarios y recorridos (GTFS). Justicia y seguridad: normativa (ordenanzas, decretos) y estadísticas de delito. Medio ambiente: calidad de aire y agua. Educación y salud: estadísticas y disponibilidad.
- **Formatos:** CSV o JSON antes que formatos propietarios; si se da XLSX, sumar CSV; evitar PDF e imágenes escaneadas.
- **Licencia:** libre y explícita; recomienda CC BY 4.0. Aclara que algunos datos no deben publicarse (datos personales, secreto estadístico, propiedad intelectual).
- **Estándares de referencia que nombra:** Contrataciones Abiertas (OCDS), **GTFS**, el estándar de femicidios de ILDA; entidades con nombres y códigos oficiales (guía de entidades interoperables).
- **Plataforma:** **Andino** (una versión de CKAN del equipo de datos abiertos nacional) y CKAN.
- **Índices con los que se mide la apertura:** Barómetro de Datos Abiertos, Índice de Datos Abiertos Global, **Índice de Datos Abiertos de Ciudades de Argentina**, OURdata de la OCDE. Indicadores de seguimiento: pedidos de datos nuevos, consultas a la API, actualización, conjuntos por mes, proyectos que reutilizan.

## 3. Provincia de Córdoba

### Portal de Gestión Abierta y portal de datos

- **Portal:** <https://gestionabierta.cba.gov.ar/> (marco del II Plan de Acción de Gobierno Abierto 2024-2027, Alianza para el Gobierno Abierto). **181 conjuntos de datos** el 2026-12-04; la nota oficial de la Provincia dice «más de 140» y desde 2018 hay política de datos abiertos. Datos en <https://datosgestionabierta.cba.gov.ar/>, que corre **CKAN 2.11.5**.
- **Categorías (grupos de CKAN):** gobierno y sector público; Poder Legislativo; Poder Judicial; **municipios y comunas (43 conjuntos)**; sociedad; salud; educación; ambiente; **presupuesto y finanzas (6)**; infraestructura y servicios públicos (10); economía y producción (18); seguridad; memorias de gestión (55).
- **API:** la de CKAN (`/api/3/action/package_list`, `package_show`, `package_search`, `group_show`, `datastore_search`). Sin `data.json` ni `catalog.jsonld` (ambos 404).
- **Licencias:** casi todo con ODC-PDDL; el presupuesto, con CC BY.
- **Caja de herramientas** (<https://gestionabierta.cba.gov.ar/caja-de-herramientas/>), pensada «para la gestión pública local»: buenas prácticas locales, **kits de gestión municipal**, digesto normativo y biblioteca virtual. No se abrieron sus contenidos **(sin verificar)**.
- **Compromiso 1 del plan: fortalecimiento del portal.** Hitos completados en 2025: diagnóstico de los portales y datos existentes, consulta ciudadana sobre qué datos se necesitan, **Protocolo y Manual de Apertura de Datos**, catalogación y publicación de nuevos conjuntos, mesa interministerial de gobierno abierto, campaña de comunicación. El **Perfil de Datos del Gobierno de Córdoba** (documento de trabajo del manual) y el manual final **no se encontraron en línea**; se ven solo mencionados en la planilla de seguimiento de la OGP. Vale pedirlos a la Secretaría de Gobierno Abierto, porque son el estándar provincial real. Fuente: planilla <https://www.opengovpartnership.org/wp-content/uploads/gravity_forms/29-0e9f68e16ea0d3f95fde8489616a2fcb/2025/11/1.1-Tracking-Sheet-Commitment-1.pdf>.
- **Compromiso 3: transparencia activa de municipios y comunas.** La Provincia **invita a municipios y comunas, de forma voluntaria**, a publicar cuatro conjuntos en su portal. Es el estándar de hecho para un gobierno local de Córdoba:

| Conjunto | Campos del archivo (CSV de Noetinger, leídos por la API de CKAN) |
|---|---|
| Nómina de funcionarios (`plantilla 1`) | `apellido`, `nombre`, `nivel_jerarquico`, `cargo`, `funciones`, `dependencia_jerarquica`, `fecha_inicio`, `fecha_fin` |
| Escala salarial (`plantilla 3`) | `denominacion_cargo`, `categoria`, `salario_basico` (con coma decimal, texto) |
| Ordenanza presupuestaria | PDF del texto aprobado, uno por año |
| Ordenanza tarifaria | PDF del texto aprobado, uno por año, con anexos |

  Cada municipio es **un dataset** con varios recursos (cada recurso, en CSV y XLSX), la frecuencia declarada es «ocasional» y la escala salarial se publica por fecha (`jul-25`, `sept-26`). Hay 43 conjuntos de municipios y comunas; se vieron los de Oncativo (21 recursos), La Calera, Villa del Rosario, Agua de Oro y otros. El archivo de Noetinger quedó guardado en `cordoba-evidence/noetinger-package.json`. Su última carga de datos fue el 2025-08-25.
- **Observación sobre la plantilla de salarios:** `salario_basico` viene como texto con coma decimal, lo que contradice el perfil nacional (`number` con punto). Un módulo propio debería exportar números.

### Presupuesto: Portal de Transparencia

- **Portal:** <https://transparencia.cba.gov.ar/> (Ministerio de Economía y Gestión Pública): *Presupuesto*, *Ejecuciones presupuestarias*, *Deuda pública*, *Responsabilidad fiscal*.
- **Presupuesto 2027** publica: mensaje de elevación, proyecto de ley, ley impositiva, **documentación presupuestaria** (ingresos de la Administración Central, análisis global del gasto, **mapas y distribución del gasto por programa**, descripción y metas por jurisdicción y programa, planta de personal, plan de inversiones públicas, cuentas de ahorro-inversión-financiamiento, presupuesto plurianual, **presupuesto ciudadano**) y los **clasificadores presupuestarios**.
- **Ejecución presupuestaria:** informes **trimestrales** (marzo, junio, septiembre) y la **cuenta de inversión** de diciembre, en datos abiertos, más una herramienta interactiva de consulta **por jurisdicción, por ubicación geográfica, sueldos y transferencias a municipios y comunas**. La nota del dataset dice que se presenta de forma trimestral.
- **Responsabilidad fiscal:** Córdoba adhirió al Régimen Federal de Responsabilidad Fiscal por las leyes 9.237 y 10.538 (la nacional es la 25.917, modificada por la 27.428); la Provincia debe publicar información de la Administración Pública No Financiera y del Sector Público No Financiero.
- **Alcance:** todo lo anterior es de la **Administración provincial**, no de los municipios. Sirve como **modelo de qué publicar y con qué periodicidad**, no como formato de carga.
- **Clasificadores presupuestarios provinciales:** hay una sección con ese nombre en la página de presupuesto, **no se abrió** **(sin verificar)**. Es el primer lugar donde buscar la estructura de programas y partidas que usa la Provincia.

### Compras y contrataciones

- **Portal:** <https://compraspublicas.cba.gov.ar/> (Dirección General de Compras y Contrataciones). Registro de proveedores y contratistas del Estado (ROPyCE), subasta electrónica inversa, cotizaciones, firma digital, **vinculación de representantes legales en CiDi**.
- **Ley 10.155** (régimen de compras provincial), reglamentada por el **Decreto 305/2014** y modificada por la Ley 10.620. Portal de licitaciones finalizadas: `webecommerce.cba.gov.ar`.
- **Datos abiertos:** el conjunto «Compras públicas» del portal de datos **solo contiene un enlace** a las licitaciones finalizadas, actualizado semanalmente. **No hay descarga estructurada ni OCDS.** Ni la Provincia ni sus municipios publican contrataciones en formato estándar, hasta donde se pudo ver. Esto convierte a un módulo de licitaciones que exporte OCDS en una **ventaja diferencial**, no en una obligación.

### Marco legal y control

- **Ley 8803 (1999)** regula el acceso a la información pública provincial y está desactualizada. El compromiso **ARPCR0009** (octubre de 2024 a septiembre de 2027) redacta un nuevo proyecto de ley de acceso, que ya se abrió a aportes ciudadanos el 2026-10-13. Mientras tanto rige la Ley 10.618 de modernización y simplificación de la administración, artículo 17. **Qué obligaciones de publicación traerá la nueva ley para los municipios es una pregunta abierta.** Fuente: <https://www.opengovpartnership.org/es/members/cordoba-province-argentina/commitments/ARPCR0009/>.
- **Control de los municipios:** Constitución de Córdoba, arts. 180 a 186: autonomía de los municipios de más de 2000 habitantes; el art. 183 inciso 3 y el art. 184 exigen un **Tribunal de Cuentas o un organismo similar**. Régimen municipal reunido en <https://www.cba.gov.ar/wp-content/4p96humuzp/2012/06/Regimen-Municipal.pdf>. La ley orgánica municipal aplicable a Noetinger (sin carta orgánica) **no se leyó** **(sin verificar: las búsquedas dieron números de ley que no coinciden entre sí)**.
- **Tribunal de Cuentas provincial:** Ley 7630, ley 10.930 de 2023 sobre su organización, Resolución 185/2021 que reconoce los documentos y firmas electrónicas en la rendición. Controla a la Administración provincial.
- **Ley 10.835 (2022):** administración financiera y control del sector público no financiero provincial; incluye entre sus principios un presupuesto abierto. Alcance sobre municipios, **sin verificar**.

## 4. Nivel nacional

- **Presupuesto Abierto de la Nación** (Subsecretaría de Presupuesto): ejecución desde 2002, actualizada a diario, en formatos abiertos y con API; clasificador propio. Fuente: <https://datos.gob.ar/ar/dataset/sspre-api-presupuesto-abierto>. Detalles de la API sin verificar. Es la referencia de estructura de un presupuesto público (jurisdicción, programa, finalidad-función, objeto del gasto, fuente de financiamiento).
- **Georef** (servicio gratuito de la Nación, <https://www.argentina.gob.ar/georef>): normaliza y codifica provincias, departamentos, municipios y localidades, normaliza direcciones (`/direcciones`, con la librería `georef-ar-address`) y georreferencia, con consultas por lotes; especificación OpenAPI publicada. Requiere citar «Servicio Georef – argentina.gob.ar/georef». **Para gobernar360:** las ubicaciones tipeadas de reclamos, comercios e inventarios se pueden normalizar con Georef, y el código oficial de municipio sirve para el campo `spatial` del perfil de metadatos. Si los identificadores coinciden con los códigos del INDEC **no se verificó**.
- **Open311 GeoReport v2** (<https://wiki.open311.org/GeoReport_v2>): estándar internacional para recibir y consultar pedidos de servicio (`/services`, `/requests`, `/requests/{id}`, con descubrimiento y formatos JSON y XML). Es el modelo para la **propuesta 14** (ingreso y seguimiento de pedidos de servicio) y para exportar los reclamos. Los campos exactos de la especificación **no se pudieron leer** **(sin verificar)**.

## 5. Qué cambia en las propuestas de `todo.md`

| Propuesta | Qué suma esta evidencia |
|---|---|
| **12. Catálogo de datos abiertos** | El perfil nacional es el verificado (esquemas descargados). Los cuatro conjuntos de transparencia activa de la Provincia son el **primer contenido natural**: nómina de funcionarios, escala salarial, ordenanza presupuestaria y tarifaria. Los números como número, no como texto con coma. El catálogo debe ofrecer CSV además de XLSX. Publicar las series de indicadores como series de tiempo (`time_index`). |
| **11. Presupuesto** | El municipio ya publica la **ordenanza presupuestaria** en PDF; cargar el presupuesto estructurado permitiría generarla y mostrar ejecución trimestral, como hace la Provincia. Modelo de contenido: la sección de presupuesto de la Provincia (jurisdicción, programa, presupuesto ciudadano). Sigue faltando el clasificador municipal y quién lo exige. |
| **Licitaciones (nueva)** | Nadie en la Provincia publica OCDS; el módulo sería pionero. Debe ir junto con la integración CiDi. |
| **10 y 16. Inventarios** | Sin cambios: no hay estándar provincial. |
| **14. Pedidos de servicio** | Open311 como modelo de interfaz. |
| **30. Transparencia activa asistida** (hecha) | Un asistente que arme y mantenga los cuatro conjuntos de la Provincia (y los que pida la nueva ley de acceso) desde datos que el municipio ya carga. Es lo más cercano a algo que un municipio pequeño necesita hoy y no tiene. |
| **30. Nómina y escala salarial** (hecha) | Dato personal de funcionarios: la Provincia ya lo publica por municipio, pero la plataforma debería publicar solo cargo, categoría y salario básico, y la nómina completa solo con la decisión expresa del municipio. Así quedó: los nombres salen solo si quien administra el municipio lo decide. |

## 6. Pendientes

- Preguntar a la Secretaría de Gobierno Abierto si acepta la nómina **sin nombres** y cómo quiere recibir los cuatro conjuntos (carga a mano en su CKAN, correo, o cosechar `data.json`).
- Pedir a la Secretaría de Gobierno Abierto el **Protocolo y Manual de Apertura de Datos** y el **Perfil de Datos del Gobierno de Córdoba**: son el estándar provincial.
- Preguntar en la Municipalidad de Noetinger qué normas y formatos usa su Tribunal de Cuentas, y qué clasificador presupuestario aplica: las preguntas están en `docs/budget/questions-for-municipality.md`.
- Leer la ley orgánica municipal que rige a Noetinger y la nueva ley de acceso a la información cuando se publique.
- Abrir la sección «Clasificadores presupuestarios» del Portal de Transparencia y la «Caja de herramientas» (kits de gestión municipal).
- Bajar la *Guía de entidades interoperables* (códigos de municipios) y la documentación de Georef.
- Bajar la especificación de Open311.
- La ficha de Noetinger en CKAN tiene datos de agosto de 2025; ver si el municipio sabe que existe y quién la mantiene.
