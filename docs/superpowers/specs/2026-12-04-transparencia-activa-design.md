# Transparencia activa asistida — diseño

Tarea `docs/tasks/30-transparencia-activa.md`. Se apoya en el catálogo de datos abiertos (tarea 12).
Lo que se sabe de la plantilla de la Provincia está en `docs/standards/cordoba.md`, punto 2.

## Para qué

La Provincia de Córdoba invita a municipios y comunas, de forma voluntaria (compromiso 3), a
publicar cuatro conjuntos en su portal. Noetinger los armó a mano en agosto de 2025 y no los volvió
a actualizar. La plataforma los arma en la plantilla de la Provincia y los mantiene al día.

## Objetivos, no objetivos y anti-objetivos

- **Objetivos:** cargar cada cosa una sola vez; que un aumento o una ordenanza nueva se publiquen al
  guardarlos; dar a la Provincia archivos listos para subir; que se vea qué falta.
- **No objetivos:** subirlos al portal de la Provincia (no se sabe cómo los recibe); liquidar
  sueldos; la planta completa de empleados.
- **Anti-objetivos:** que salga un nombre sin que el municipio lo haya decidido; que algo se publique
  porque está cargado; que una versión vieja conserve un nombre que se dejó de publicar.

## Los cuatro conjuntos

| Clave | Sale de | Columnas | Además |
|---|---|---|---|
| `nomina-de-funcionarios` | `officials` y la escala vigente | `cargo`, `categoria`, `salario_basico`; con la decisión, las ocho de la plantilla | |
| `escala-salarial` | `salary_scales` y sus filas | `denominacion_cargo`, `categoria`, `salario_basico` | cada escala anterior, en CSV, XLSX y JSON |
| `ordenanza-presupuestaria` | `ordinances` | `anio`, `ordenanza`, `fecha_aprobacion`, `archivo`, `enlace` | el PDF de cada año, o su enlace |
| `ordenanza-tarifaria` | `ordinances` | las mismas | lo mismo |

Son de la plataforma, no de un tablero: `platform/transparency/`. Tema `GOVE`, periodicidad
`eventual`, formatos CSV, XLSX y JSON.

## Decisiones

- **Publicar es una decisión por conjunto**, con el mismo interruptor que los demás. Cargar no
  publica. Ocultarlo lo saca en el momento, con sus PDF.
- **Los nombres de los funcionarios.** Por omisión no salen: se publica qué cargos están ocupados,
  con categoría y sueldo básico. Los nombres necesitan una decisión expresa, que toma **quien
  administra el municipio** (no alcanza con gestionar los datos abiertos) y queda en
  `staff_names_decisions` con quién, cuándo y, si se quiere, la norma. Se puede dar marcha atrás: los
  nombres desaparecen en el momento, también de las versiones anteriores, porque la nómina no
  conserva los archivos viejos (`keeps_versions=False`). La decisión es del municipio y no se publica.
- **Por omisión, las filas van en el orden de la escala**, no en el de la lista, que suele estar por
  apellido y dejaría deducir quién es quién.
- **Ningún otro texto nombra a nadie.** Cargos, funciones, categorías, números de ordenanza y notas
  se comparan con el padrón (`PersonFinder`) y con la propia nómina (`NameFinder`); se rechaza al
  guardar, diciendo la fila y la columna. Las dos columnas de nombres (`official_name`) son las
  únicas que no se comparan.
- **Solo quien está en funciones:** quien todavía no empezó o ya terminó no sale, ni por omisión ni
  con nombres.
- **El sueldo sale de la escala vigente** por cargo y categoría, sin distinguir mayúsculas ni
  espacios. No se escribe dos veces. Si no está en la escala, queda vacío y el resumen lo avisa.
- **Una escala por mes.** La de un mes que no llegó espera y se publica sola ese día (la corrida de
  `snapshot-indicators`). La vigente es el archivo principal; las anteriores, archivos del mismo
  conjunto, con el nombre del mes como lo escribe la Provincia (`jul-25`, `sept-26`).
- **Se guarda la tabla entera**, como una sola versión pública: una por aumento, no una por fila. Se
  manda la huella de lo que se abrió (`base`): si otra persona la cambió mientras tanto, se rechaza.
- **`salario_basico` es un número con punto**, como pide el perfil nacional. En la plantilla de la
  Provincia es un texto con coma. La descripción del conjunto lo dice. En XLSX es un número de Excel.
- **Ordenanzas: una por año y tipo**, con el PDF (hasta 25 MB) o con el enlace a donde está. Los años
  anteriores quedan. Se comprueba que el archivo sea un PDF, no lo que dice: se publica tal cual.
- **Traer lo que ya existe.** Se lee un CSV en la plantilla de la Provincia y se muestra en la tabla
  para revisarlo; no se guarda solo. `1.250.300` son pesos, no decimales.
- **Qué falta.** El resumen avisa si no hay escala, si la última tiene 6 meses o más, si hay cargos
  sin sueldo, si alguien terminó su función o si falta la ordenanza del año.
- **La entrega a la Provincia es un ZIP** con lo que está publicado y nada más (se arma leyendo las
  copias públicas): los CSV y XLSX con el número de cada plantilla, los PDF, un `data.json` con los
  cuatro y un `LEEME.txt` con el título y la dirección de cada archivo. Sirve para cargar a mano en
  CKAN o para que la Provincia tome las direcciones. Cuando se sepa cómo los recibe, se agrega.

## Qué cambió en el catálogo (tarea 12)

- Un conjunto puede tener **otros archivos** (`Resource`): una tabla, un documento guardado o un
  enlace. Salen como distribuciones en `data.json` y se descargan de
  `/datasets/<clave>/files/<nombre>`. Se copian a `public_dataset_files`, una vez: si no cambió, no se
  escribe de nuevo.
- **Partes.** El historial público dice cuál se agregó, corrigió o quitó («Se agregó: sept-26»). Que
  una escala deje de ser la vigente no la cambia.
- **Formato XLSX** (`open_data/xlsx.py`), para los conjuntos que lo piden. El mismo contenido da
  siempre el mismo archivo.
- **Columnas `kept` y `official_name`:** textos que alguien escribió para publicar, en una pantalla
  de la plataforma (`kept_in`). Siguen pasando por `prepare`. Un tablero no las usa.
- Un municipio que ya tenía un conjunto propio con una de estas cuatro claves lo conserva con
  `-propia` al final (migración 0028): su dirección cambia.

## Modelo

`salary_scales`, `salary_scale_items`, `officials`, `staff_names_decisions`, `ordinances` y
`ordinance_files` (el PDF aparte, para no leerlo al listar), con RLS por municipio. El rol público no
lee ninguna. `public_dataset_files` es una copia pública (`enable_public_copy_rls`).

## Abierto

- **Si la Provincia acepta la nómina sin nombres.** Su plantilla los lleva. Si no, el municipio decide.
- **Cómo quiere recibirlos:** carga a mano en CKAN, un correo, o cosechar `data.json`. Preguntar a la
  Secretaría de Gobierno Abierto, junto con el Protocolo y Manual de Apertura de Datos.
- **El formato de las fechas** de la nómina en la plantilla: acá salen `AAAA-MM-DD`, como pide el
  perfil nacional.
