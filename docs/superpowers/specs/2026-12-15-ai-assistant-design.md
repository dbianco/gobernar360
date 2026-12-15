# Asistente de IA sobre los tableros: diseño

Estado: borrador para aprobar (2026-12-15). Nada de esto está construido.

## Para qué

Quien abre el resumen general ve muchos números sueltos. El asistente los lee por esa
persona: escribe un **diagnóstico de la situación actual** y deja **hacerle preguntas**, como
en una ventana de Claude o de ChatGPT. Es para entender mejor los datos, no para decidir por
nadie.

Lo lee cualquier miembro que hoy ve el resumen general, con la misma regla de acceso: cada
uno recibe un análisis hecho **solo con los tableros a los que tiene acceso**.

## Objetivos

- Un diagnóstico por persona, en español rioplatense, sobre lo que hoy dicen los tableros.
- Un chat que responde **solo con esos datos**; si el dato no está, lo dice.
- El operador carga el token del proveedor una vez para toda la instalación. Cada municipio
  puede escribir su propio prompt (prioridades, tono, vocabulario) y apagar la función.
- **Se arma una sola vez por día** y solo se vuelve a armar si la persona aprieta
  «Regenerar informe IA»: no se gastan tokens en el mismo dato.

## No objetivos

- Que el modelo consulte los tableros por su cuenta (sin herramientas, sin agentes).
- Que opine con conocimiento general de gestión municipal. Solo datos de los tableros.
- Registros individuales. **Nunca** se envía una fila de personas, hogares, reclamos,
  postulantes ni actores: solo agregados.
- Publicarlo: ni la página pública, ni los informes mensuales, ni los datos abiertos.
- Token propio por municipio (se agrega después sin cambiar lo que sigue).
- Regeneración automática, avisos por email, comparación entre municipios.

## Lo que sería un fracaso aunque funcione

- Que el asistente diga una cifra que no está en los datos.
- Que alguien vea, en el diagnóstico o en el chat, algo de un tablero al que no tiene acceso.
- Que salga del servidor un nombre, un documento o un texto libre de una persona.
- Que el token aparezca en una respuesta, un log, la auditoría o un error.

## Qué ve el modelo (el contexto)

Se arma en el servidor, por persona, con **lo mismo que ya calcula el resumen general**:

1. Por cada tablero con nivel VIEWER o más (`access.effective_levels`): sus indicadores de hoy
   con evolución, metas y desvío (`indicators.dashboard_evolution`) y los semáforos recientes
   (`status.recent`).
2. Los indicadores que combinan tableros, solo para quien ve ambos (`indicators.visible_combined`).
3. Las tablas del informe mensual del mes en curso (`DashboardModule.report_tables`): ya están
   hechas sin datos personales, porque los informes se entregan y se publican.

**No** entra `get_summary` completo de un tablero: puede traer nombres de proyectos, actores o
zonas. Si más adelante hace falta más detalle, se agrega una función propia del módulo que
declare qué se puede enviar, nunca la filtración de lo que ya existe.

Los textos que escribió una persona (nombres de indicadores propios, títulos de tablas) van
dentro de un bloque delimitado y marcado como **datos**, no como instrucciones.

Se guarda junto al diagnóstico, tal como se envió: así el chat del día responde sobre
exactamente los mismos números, y se puede auditar qué salió del servidor.

## Cuándo se arma

Clave: `(municipio, tableros visibles ordenados, día argentino)`.

- Dos personas con los mismos tableros comparten el diagnóstico del día: es el mismo dato y
  se paga una vez. Quien tiene otros tableros tiene otro.
- La primera persona que lo pide en el día lo genera; las demás lo leen.
- **Regenerar** rehace contexto y diagnóstico para esa clave y reemplaza el del día. Con un tope
  por clave y por día (por defecto 3, el operador lo cambia) y un solo trabajo en curso a la
  vez: quien aprieta mientras otro genera recibe el que está en marcha.
- Cambiar el prompt del municipio no regenera solo: el informe del día dice con qué versión
  del prompt se hizo y muestra que quedó desactualizado.
- Fallar no ocupa el cupo ni deja un informe vacío: se muestra el error y se puede reintentar.

## El chat

- Cada pregunta se envía con el contexto y el diagnóstico **del informe del día** más la
  conversación; el bloque fijo (reglas + prompt del municipio + contexto) va marcado para el
  caché del proveedor.
- Una conversación es de quien la tuvo: ni los administradores ni el operador la leen. Está
  atada al informe del día en que empezó; al regenerar o cambiar de día, se sigue en una
  conversación nueva (la anterior queda de consulta, indicando con qué datos fue).
- Tope de mensajes por persona y por día y por municipio (por defecto 30 y 300; el operador
  los cambia). Largo máximo de una pregunta.
- La respuesta llega por partes (streaming) para que no parezca colgado.

## Reglas fijas del asistente

Escritas en el código (inglés) y **no editables** por un municipio. El prompt del municipio se
agrega después, como «prioridades y tono», y no puede pedir lo que las reglas prohíben:

- Responde solo con lo que está en el contexto; si no está, dice «no tengo ese dato».
- Cita de dónde sale cada cifra (tablero, indicador, mes).
- No inventa causas: puede señalar qué cambió y qué está lejos de la meta, y plantea lo que
  habría que mirar.
- No pide ni acepta datos de personas; si se los dan en una pregunta, no los repite.
- Responde en español rioplatense.

## Quién configura qué

| | Operador | Administrador del municipio | Miembro |
|---|---|---|---|
| Token, modelo, topes por defecto | sí | no | no |
| Encender o apagar para un municipio | sí | sí (el suyo) | no |
| Prompt del municipio (hasta 5000 caracteres) | ve | sí | no |
| Ver diagnóstico y chatear | no (nunca opera tableros) | sí | sí |
| Regenerar | no | sí | sí, con el tope |

El operador puede apagar la función de un municipio aunque su administrador la haya encendido.
Por defecto **apagada** en cada municipio, hasta que el administrador la enciende.

## Piezas

**Datos** (migración nueva; sube `SCHEMA_REVISION`):

- `ai_installation_settings` (tabla de plataforma, una fila): token cifrado con
  `core/secrets`, modelo, topes por defecto. El token nunca vuelve en una respuesta; se
  muestra «cargado / no cargado» y sus últimos 4 caracteres no se guardan.
- `ai_municipality_settings` (tabla de plataforma, como `municipality_settings`): `enabled`,
  `prompt`, `prompt_version`, topes opcionales (menores o iguales a los del operador).
- `ai_reports` (tabla de inquilino con RLS): día, clave de tableros, contexto enviado (JSON),
  diagnóstico, versión del prompt, modelo, tokens de entrada y salida, quién lo generó, cuántas
  veces se regeneró. Único por `(municipio, clave, día)`.
- `ai_conversations`, `ai_messages` (inquilino con RLS, de una persona): mensajes y tokens.
  Una consulta que no sea de la persona es 404.

**Proveedor:** un puerto (`platform/ai/ports.py`) con la API de mensajes de Anthropic y un
falso (`GOBERNAR360_AI_MODE=fake`, que producción rechaza, como CiDi e IDECOR). Usa el cliente
HTTP inyectable (`get_http_client`) para probar sin red. El modelo lo elige el operador.

**Rutas** (`/api/assistant/...`, con `Context`, sin nivel de tablero):

- `GET /report`: el informe del día de la persona, o «aún no generado» y su estado.
- `POST /report`: lo genera si no existe; `POST /report/regenerate` lo rehace.
- `GET/POST /conversations`, `POST /conversations/{id}/messages` (streaming).
- Operador: `PUT /api/platform/ai` (token, modelo, topes) y uso por municipio.
- Administrador: `PUT /api/admin/settings/ai` (encendido y prompt).

**Pantalla** (opción A de los diseños, elegida): una página «Asistente», una pestaña más del
resumen general, que se lee de arriba hacia abajo. Primero una tarjeta con el diagnóstico (fecha
y hora de armado, regeneraciones que quedan, el botón «Regenerar informe IA», el aviso de
informe desactualizado si cambió el prompt, el aviso de que los datos agregados van a un
proveedor externo, y de dónde sale cada cifra). Debajo, la tarjeta «Preguntale al asistente»
con la conversación, preguntas sugeridas y la caja de texto.

- **El chat se puede colapsar** desde su encabezado (flecha y cantidad de mensajes): cerrado,
  queda solo el encabezado, así el informe se lee entero sin bajar. Por defecto abierto en
  pantallas anchas y cerrado en el teléfono; lo que elija la persona se recuerda en su
  navegador (`localStorage`, solo comodidad: la página funciona sin él).
- Un mismo diseño para web y teléfono: una sola columna, sin versión aparte.
- Textos en `es-AR.json`; la sección de Ayuda se actualiza. Configuración gana la pestaña del
  prompt; la pantalla del operador, la del token y el uso.

## Privacidad y seguridad

- El contexto sale de las mismas funciones del resumen, que ya corren dentro de la sesión con
  RLS: no puede traer otro municipio. Un test recorre el contexto buscando nombres, documentos
  y textos libres sembrados en todos los tableros.
- No se registra en logs ni en auditoría el token, el prompt, la pregunta ni la respuesta;
  solo ids, tamaños y tokens usados.
- Aviso en pantalla y en Ayuda: los datos agregados se envían a un proveedor externo.
- Las conversaciones y los informes entran al archivo del municipio (exportar/restaurar y
  borrado) sin trabajo extra: son tablas de inquilino. `ai_*` de plataforma lleva
  `not_exported` el token.
- Límites de uso por persona y municipio contra el abuso y el costo.

## Alternativas consideradas

- **El modelo consulta los tableros con herramientas.** Gasta menos al empezar y profundiza,
  pero tiene más piezas, es más difícil de auditar y cada pregunta hace varias idas y vueltas.
  Se descartó por ahora; se puede agregar sin cambiar lo que ve el usuario.
- **Un token por municipio, o ambos.** Cada municipio tendría que conseguir y mantener su
  cuenta. Se eligió el token de la instalación (B); el propio por municipio queda para después.
- **Un diagnóstico por persona, cada día.** Gasta más sin aportar nada: dos personas con los
  mismos tableros ven el mismo dato.

## Decisiones mías para revisar

- Sin herramientas, contexto armado y fijo por día (la elección de tu parte fue A).
- El diagnóstico se comparte entre quienes tienen los mismos tableros; no es «por usuario».
- Apagada por defecto; el operador puede apagarla por municipio.
- Topes por defecto: 3 regeneraciones por clave y día; 30 mensajes por persona y día; 300 por
  municipio y día.
- Las conversaciones son privadas, también frente a los administradores.
- Streaming de la respuesta.
- El chat arranca abierto en pantallas anchas y cerrado en el teléfono.
- El modelo y los topes los pone el operador; el modelo por defecto es el más reciente de
  tamaño medio.

## Para quien lo construya

- Cuerpo del prompt de reglas, formato del bloque de contexto, forma del streaming (SSE),
  manejo de errores del proveedor (cuota, límite, caída) y los textos: a criterio, con tests
  que fijen lo que ve quien lo usa.
- Probar con el proveedor falso y con `get_http_client` falso; ningún test llama a la red.
- Cubrir: un miembro con menos tableros nunca ve contenido de los demás; dos miembros con la
  misma clave comparten el informe; regenerar respeta el tope y la concurrencia; el prompt
  nuevo marca el informe como desactualizado; apagarla corta rutas y pantalla; nada personal
  en el contexto; el token no aparece en ninguna respuesta ni en logs.
- Cubrir el e2e con el falso: abrir el asistente, ver el diagnóstico, regenerar, preguntar.
