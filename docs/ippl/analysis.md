# Los IPPL frente a gobernar360: qué responde hoy la plataforma

Análisis hecho el 2026-12-03 sobre los índices guardados en `docs/ippl/`. El detalle pregunta por pregunta está en `questions.tsv`.

## Resumen

- **39 índices distintos** (los 49 archivos repiten 10 de ellos en dos o tres secciones) y **2251 preguntas** de Sí/No.
- **Derivadas (122, 5 %)**: la plataforma las puede responder con sus propios datos, si el municipio usa ese tablero y carga esos datos.
- **Declaradas (1953, 87 %)**: solo el personal puede afirmarlas (existencia de ordenanzas, protocolos, planes, convenios, prácticas). Ningún tablero las deduce.
- **Brechas (176, 8 %)**: la plataforma no hace hoy algo que podría hacer.

**Lectura:** los IPPL miden sobre todo *capacidades institucionales*, no datos de gestión. Por eso nuestros tableros, que miden datos, responden una parte chica. Pero las preguntas declaradas son justamente lo que un módulo de autoevaluación con respaldo documental podría gestionar, y las brechas dan una lista de funciones que los propios índices piden.

## Método y límites

1. Se extrajeron las preguntas (empiezan con ¿ y terminan con ?). Algunas salieron deformadas por la conversión del PDF (dos preguntas unidas, números sueltos). **594 no tienen dimensión asignada** porque en los PDF el encabezado y las preguntas no siguen un orden fijo; por eso `dimension` está vacía en esos casos.
2. Tres revisores (modelos) clasificaron cada pregunta contra una lista de lo que la plataforma hace hoy (`CLAUDE.md`, README y código de cada tablero). Es un criterio de juicio, no una medición. Se revisaron 20 filas derivadas al azar y todas eran razonables.
3. **«Derivada» significa «puede responderla»**, no «ya la responde»: depende de que el municipio use ese tablero y cargue esos datos (por ejemplo, las variables de Ambiente las define cada municipio). Los clasificadores dudaron en unas 60 filas derivadas, sobre todo de Económico y Proyectos.
4. En las declaradas, el texto de respaldo sugerido (ordenanza, protocolo, plan...) se asignó por palabras clave y es orientativo.

## Por índice

| Índice | Preguntas | Derivadas | Brechas | Declaradas |
|---|---:|---:|---:|---:|
| Profesionalización | 39 | 21 % | 10 % | 69 % |
| Ecosistemas Emprendedores Sustentables | 48 | 19 % | 0 % | 81 % |
| Transformación Digital | 62 | 18 % | 6 % | 76 % |
| Herramientas para el Empleo | 41 | 15 % | 20 % | 66 % |
| Alumbrado Público | 37 | 14 % | 19 % | 68 % |
| Transición Energética | 83 | 13 % | 5 % | 82 % |
| Atención Ciudadana | 47 | 13 % | 21 % | 66 % |
| Desarrollo Económico | 71 | 13 % | 4 % | 83 % |
| Desarrollo Emprendedor | 54 | 11 % | 4 % | 85 % |
| Espacio Público | 80 | 9 % | 9 % | 82 % |
| Gestión Integral de los Residuos Sólidos Urbanos (GIRSU) | 80 | 9 % | 9 % | 82 % |
| Estrategia Exportadora para Gobiernos Locales | 39 | 8 % | 0 % | 92 % |
| Ciudades del Conocimiento | 65 | 6 % | 2 % | 92 % |
| Seguridad Local | 53 | 6 % | 8 % | 87 % |
| Naturaleza y Espacio Público | 62 | 5 % | 13 % | 82 % |
| Gestión del Suelo | 70 | 4 % | 20 % | 76 % |
| Ecosistema Agrotecnológico | 47 | 4 % | 0 % | 96 % |
| Educación | 50 | 4 % | 6 % | 90 % |
| Gobierno Abierto y Acceso a la Información | 51 | 4 % | 35 % | 61 % |
| Parques Industriales | 81 | 4 % | 1 % | 95 % |
| Servicios y Soluciones Digitales | 56 | 4 % | 16 % | 80 % |
| Comunicación Estratégica | 62 | 3 % | 5 % | 92 % |
| Primera infancia | 63 | 3 % | 5 % | 92 % |
| Biodiversidad | 65 | 3 % | 3 % | 94 % |
| Seguridad Vial | 39 | 3 % | 21 % | 77 % |
| Compras Gubernamentales | 41 | 2 % | 2 % | 95 % |
| Agricultura Familiar para el Abastecimiento Local | 64 | 2 % | 0 % | 98 % |
| Turismo Sostenible | 77 | 1 % | 0 % | 99 % |
| Atención Primaria de la Salud | 87 | 0 % | 5 % | 95 % |
| Autodiagnóstico de Capacidades Estratégicas | 16 | 0 % | 0 % | 100 % |
| Capital humano | 59 | 0 % | 0 % | 100 % |
| Conectividad | 47 | 0 % | 0 % | 100 % |
| Empleo Verde con Perspectiva de Género | 58 | 0 % | 2 % | 98 % |
| Gestión Eficiente de Flota de Gobiernos Locales | 58 | 0 % | 26 % | 74 % |
| Haciendas Eficientes | 43 | 0 % | 23 % | 77 % |
| Inclusión Financiera | 56 | 0 % | 2 % | 98 % |
| Inteligencia Artificial en Gobiernos Locales | 62 | 0 % | 5 % | 95 % |
| Movilidad Urbana | 69 | 0 % | 14 % | 86 % |
| Salud Perinatal y Materno Infantil | 69 | 0 % | 1 % | 99 % |

## Qué tableros responden más

| Tablero | Preguntas derivadas |
|---|---:|
| Económico | 42 |
| Proyectos | 21 |
| Ambiente | 16 |
| Trámites | 15 |
| Reclamos | 10 |
| Página pública | 5 |
| Gabinete | 4 |
| Social | 3 |
| Plataforma (otros) | 3 |
| Mapas | 1 |
| Indicadores (historial y metas) | 1 |
| Informe mensual | 1 |

**Atención Ciudadana** es el índice donde Reclamos y Trámites aportan más (reloj de servicio, estadísticas por área y tipo, trámites digitalizados, avisos al vecino). Económico responde las preguntas sobre registro de actores, herramientas de apoyo y empleo. Proyectos responde las de obras de espacio público y ejes del plan de gobierno.

## Brechas: lo que los índices piden y la plataforma no tiene

| Tema | Preguntas | Propuesta relacionada |
|---|---:|---|
| Presupuesto y ejecución presupuestaria (propuesta 11) | 33 | propuesta 11; propuesta 18 |
| Datos abiertos y portal público (propuesta 12) | 32 | propuesta 12 |
| Inventarios de activos: flota, alumbrado, verde, inmuebles | 28 | propuesta 10; propuesta 16 |
| Otros | 24 | propuesta 11; propuesta 12; propuesta 14; propuesta 15; propuesta 16; propuesta 22; propuesta 23 |
| Siniestros, tránsito e infracciones (registro georreferenciado) | 17 | ninguna |
| Atención al vecino: canales, turnos, chatbot, autogestión (propuesta 14) | 15 | propuesta 14; propuesta 19 |
| Encuestas a vecinos (propuesta 13) | 8 | propuesta 13 |
| Relevamientos en terreno con fotos (propuesta 16) | 8 | propuesta 16 |
| Empleo: bolsa de trabajo y postulantes | 8 | ninguna |
| Salud: consultas, historia clínica | 3 | ninguna |

Los temas con más preguntas son **ejecución presupuestaria** y **datos abiertos**, ambos ya propuestos en `docs/tasks/todo.md` (11 y 12). Los inventarios de flota y de alumbrado aparecen en los índices de Servicios públicos y no tienen propuesta. Los índices con más brechas relativas son Gobierno Abierto (35 %), Gestión eficiente de flota (26 %), Haciendas eficientes (23 %), Seguridad vial y Atención ciudadana (21 %).

## Derechos de uso

Los PDF vienen del portal RIL (`portalril.org`) y no se sabe con qué términos pueden reutilizarse. Antes de poner sus preguntas dentro del producto hay que **pedir autorización a quien los publica**. Si no la dan, se pueden escribir cuestionarios propios inspirados en los mismos temas.

## Recomendación

- **Un módulo de autoevaluación sí tiene sentido**, pero su valor no está en las preguntas derivadas (5 %) sino en gestionar las declaradas con respaldo documental, ver el avance por dimensión y repetirlo cada año. Las respuestas derivadas se llenarían solas con su evidencia, y eso diferencia a la plataforma de un formulario en papel.
- **Empezar chico:** los índices donde la plataforma ya responde más: Atención Ciudadana, Profesionalización, Transformación Digital, Desarrollo Económico y Alumbrado Público (donde además falta el inventario).
- **Resolver antes el tema de derechos** y decidir si el motor de cuestionarios se hace general, para que sirva también a las encuestas a vecinos (propuesta 13).
- Las brechas más pedidas (ejecución presupuestaria, datos abiertos) ya están en la lista de propuestas; este análisis refuerza su prioridad.
