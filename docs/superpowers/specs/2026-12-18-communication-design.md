# Tablero de Comunicación: diseño

Estado: borrador para aprobar. Origen: propuestas A + B de `docs/design/comunicacion-2026-12/index.html`.

## Para qué

El equipo del municipio y del intendente quiere saber dos cosas: **si lo que publica en redes sale con el ritmo y el alcance que planeó** (A), y **qué logros de la gestión todavía no contó** (B). Las redes ya dan estadísticas de cada publicación; lo que solo esta plataforma tiene son los datos de gestión, así que el valor está en cruzarlos.

Quién lo usa: el equipo de prensa y comunicación (carga y mira), el intendente y el gabinete (miran), la administración del municipio (configura cuentas y metas).

## Alcance

Dentro:
- Un tablero nuevo `communication` («Comunicación»), activable por municipio como los demás.
- Cuentas (del municipio y del intendente) y publicaciones con sus cifras agregadas, cargadas a mano o por planilla.
- Logros de la gestión: candidatos calculados desde los tableros, que el equipo confirma vinculándolos a una publicación o descarta.
- Resumen con indicadores, metas, historial y semáforo mensual; línea de tiempo de logros frente a publicaciones; lista de logros sin contar.

Fuera (decidido a propósito):
- **Lectura automática por API de las redes.** Es cara de mantener, exige revisión de las plataformas y no llega a cuentas personales. La carga es manual o por planilla; si más adelante se automatiza, el modelo no cambia.
- Cualquier dato de **personas que reaccionan**: comentarios, nombres, usuarios. Solo se guardan cifras por publicación.
- Publicar desde la plataforma, redactar textos con IA (propuesta D), balance por área (C) e informe mensual propio (E). El diseño no los impide: ver «Qué queda preparado».
- Página pública: los indicadores no son `aggregate`, así que no se pueden publicar.

## Enfoques considerados

**Cómo entran los logros**
1. *Solo carga manual.* Simple, pero el equipo tendría que mirar los demás tableros para enterarse de qué contar; pierde el sentido del cruce.
2. *Candidatos calculados + el equipo confirma o descarta* (elegido). Los tableros dicen qué pasó; una persona decide qué vale la pena contar y con qué publicación. Evita contar como «sin publicar» algo que no merece publicarse.
3. *Todo automático, sin intervención.* Cualquier mejora menor aparecería como deuda de comunicación y el tablero se vuelve ruido.

**Cómo entran las publicaciones**
1. *API de las redes*: descartado arriba.
2. *Formulario + importador de planillas* (elegido): se apoya en `platform/imports`, que ya maneja validación, conflictos y deshacer.

## Modelo

Todas son tablas de tenant (RLS) con `TenantMixin` y `AuditMixin`; las escrituras pasan por `tenant_crud`.

- `communication_accounts`: `network` (`instagram`, `facebook`, `x`, `tiktok`, `youtube`, `other`), `kind` (`municipality`, `mayor`), `label` (nombre a mostrar), `active`.
- `communication_posts`: `account_id`, `published_on` (fecha), `url` (solo `http(s)`), `format` (`text`, `photo`, `video`, `reel`, `story`, `other`), `summary` (texto interno, hasta 200 caracteres), y cifras nulas hasta que se cargan: `reach`, `impressions`, `likes`, `comments`, `shares`, `saves`, `link_clicks`, más `metrics_as_of` (fecha en que se copiaron). Una publicación tiene un único juego de cifras, el último; no hay historial de cifras en esta versión.
- `communication_achievements`: un logro **materializado**. `source_kind` (`project_finished`, `target_met`, `manual`), `ref` (identificador estable de la fuente, p. ej. el id del proyecto o `indicator:mes`), `title`, `occurred_on`, `state` (`open`, `dismissed`), `dismissed_reason` opcional. Clave única `(municipality, source_kind, ref)` para que un mismo hecho no se duplique.
- `communication_post_achievements`: vínculo muchos a muchos entre publicaciones y logros.

Lo derivado no se guarda: un logro está **contado** si tiene al menos una publicación vinculada, y **sin contar** si está abierto y sin vínculos. Los candidatos todavía no tocados se calculan al leer y solo se materializan cuando alguien los vincula o los descarta.

## De dónde salen los candidatos

Contrato nuevo y opcional en `DashboardModule`: `achievements(ctx, first, last) -> list[AchievementCandidate]` (`source_kind`, `ref`, `title`, `occurred_on`, `dashboard_key`). `platform` llega a los tableros solo por el registro, como con `alert_kinds` o `get_digest`.

Reglas de la primera versión, y cada una cae sola si el tablero no está activado:
- **Proyecto terminado** (Proyectos): un proyecto con `completed_on` en el período. El título es el nombre del proyecto.
- **Meta alcanzada** (plataforma, `platform/indicators.py`): un indicador con meta del año que la alcanza en el último mes cerrado, y no la alcanzaba el anterior. El título sale del catálogo («Reclamos resueltos en plazo: 62 % frente a una meta de 60 %»).
- **Manual**: el equipo puede cargar un logro que ningún tablero conoce (un convenio, una visita).

Los compromisos del gabinete quedan fuera a propósito: son internos y el texto puede no ser apto para publicar.

## Indicadores

En el catálogo del tablero, todos con nombre en `overview.indicators.<key>` (el test de nombres lo exige):
- `communication.posts_month`: publicaciones del mes (reconstructible: tienen fecha propia).
- `communication.interactions_month`: interacciones (likes, comentarios, compartidos y guardados) de las publicaciones del mes. No reconstructible, porque las cifras son las últimas cargadas.
- `communication.engagement_rate`: interacciones sobre alcance. Ratio; solo se calcula con publicaciones que tienen ambas cifras.
- `communication.achievements_told`: proporción de logros de los últimos 90 días que tienen al menos una publicación; sin logros, no hay valor.

Metas, historial mensual (`snapshot-indicators`) y semáforo salen de la plataforma sin código nuevo. Como `get_summary` y los indicadores ya alimentan el resumen general, **el asistente de IA ve este tablero sin cambios**.

## Pantallas (`frontend/src/dashboards/communication`)

- **Resumen:** `StatusStrip`, `HeadlineIndicators`, publicaciones por semana y cuenta, y la cantidad de días desde la última publicación de cada cuenta.
- **Publicaciones:** lista con buscador y paginador, formulario, y vínculo a logros desde la ficha. Edición solo de quien carga.
- **Logros:** línea de tiempo del año con tres carriles (logros, publicaciones, sin contar, como la maqueta B), la lista de pendientes con acciones «Vincular a una publicación», «Descartar» y «Crear publicación», y un filtro por tablero de origen.
- **Cargar:** `<ImportsPage>` con una planilla de publicaciones y su plantilla descargable. Una fila con una URL ya cargada actualiza las cifras (conflicto resuelto con las reglas existentes del importador).
- **Parámetros:** cuentas, metas por indicador (`<IndicatorTargets>`).

Los estados se muestran con forma y texto, nunca solo con color. Las fechas siguen DD/MM/YYYY y los textos van en `es-AR.json`.

## Permisos y privacidad

- VIEWER mira todo. EDITOR carga y vincula publicaciones y logros. ADMIN configura cuentas y metas.
- **Quien tiene Comunicación ve los títulos de los logros de todos los tableros**, aunque no tenga acceso a esos tableros. Es una decisión de diseño: el equipo de prensa necesita saber qué hay para contar. Por eso los títulos son solo nombres de proyecto, nombres del catálogo de indicadores y cifras agregadas; nunca registros, personas ni texto libre de otros tableros. Un test recorre las fuentes y busca datos personales, como el del contexto de la IA.
- `summary` es texto libre interno: se rechaza si nombra a alguien del registro (`platform/names.py`), igual que otros textos libres de la plataforma.
- Ninguna tabla de este tablero entra en publicación, informes ni datos abiertos; un test lo comprueba, como en el trabajo de campo.
- Los datos viajan con el archivo del municipio sin cambios (las tablas se descubren por los modelos).

## Qué queda preparado

- **E (informe mensual):** `report_tables` es un gancho opcional; sumarlo después no cambia el modelo.
- **D (asistente que propone qué contar):** los logros sin contar ya son el material; el asistente podría recibirlos en su contexto.
- **C (balance por área):** pide un `topic` por publicación; se agrega como columna nula sin migrar datos.
- **Lectura por API:** agregaría una carga automática sobre las mismas tablas.

## Cómo se prueba

- Backend: contrato del tablero (`tests/communication/test_contract.py` con las comprobaciones comunes), aislamiento entre municipios de cada recurso, derivación de candidatos con fechas fijas, unicidad de logros, importador (válida todo antes de aplicar, actualiza por URL, deshacer), permisos por nivel, y que ninguna tabla salga en publicaciones.
- Frontend: pruebas de componente con `renderApp`, incluidos estados vacíos, errores y cancelación, y un e2e que carga publicaciones, vincula un logro y ve bajar los «sin contar».
- Se cierra con los controles de siempre: cobertura por archivo, lint, build y e2e.

## Decisiones que tomé yo, para revisar

1. **Quién ve los títulos de los logros** (sección Permisos): todos los que tienen Comunicación. La alternativa, mostrar solo los de tableros que la persona ya puede abrir, deja a prensa sin la mitad de la lista.
2. **Solo dos reglas de logro** (proyecto terminado, meta alcanzada) más la carga manual. Es poco a propósito; cada tablero puede sumar la suya con el gancho.
3. **Un único juego de cifras por publicación**, sin historial de cómo crecen. Se puede cambiar después sin tocar lo demás.
4. **Redes cerradas por lista** (`instagram`, `facebook`, `x`, `tiktok`, `youtube`, `other`).
5. **Nombre y grupo del menú:** «Comunicación», en el grupo de transparencia.
