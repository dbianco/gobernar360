# Compromisos y visitas juntos (diseño corto)

## Por qué

Una visita es, para quien la recibe, un encargo más sobre un registro. Hoy aparece aparte: un ícono propio en la
cabecera y una página propia (`/visits`). Se quiere que se vean juntas, sin cambiar lo que cada una es.

## Enfoques considerados

1. **Solo la pantalla (elegido):** los datos siguen separados; la pantalla de compromisos suma una pestaña
   *Visitas* y la cabecera tiene un solo ícono para los dos. Barato, no toca la base ni la entrega 2 sin señal.
2. La visita como un tipo de compromiso (`kind`, la inspección como forma de cumplirlo): daría fecha, seguidores y
   avisos a la visita, pero mueve datos y reglas de acceso. Se retoma solo si se quiere fecha límite y seguimiento
   de las visitas.
3. Dejar todo como está.

## Qué cambia

- **Pestaña *Visitas*** en `/commitments`, junto a *A mi cargo*, *Los que asigné* y *Los que sigo*
  (`?relation=visits`). Muestra lo mismo que la página de visitas de hoy: tarjetas, subir y bajar, cómo llegar,
  inspeccionar, descartar y las hechas. La página `/visits` desaparece; su dirección redirige a la pestaña.
- **Un solo ícono** en la cabecera (el de la lista de tareas): su número suma lo que se debe y las visitas
  abiertas, en rojo si hay algo vencido. Al pasar el mouse muestra dos bloques cortos (compromisos, visitas) y
  "Ver la lista completa"; al hacer clic abre `/commitments`. Sin ninguno, no hay número.
- La **campana** sigue igual (novedades), y el ícono del mapa se va.
- El menú lateral no cambia (*Compromisos*). La guía (`guide.sections.visits` y `commitments`) dice dónde están
  las visitas ahora.

## Qué no cambia

Tablas, API de `/field/visits` y `/commitments`, reglas de quién da y quién recibe una visita, la inspección y su
cola sin señal. Los compromisos y las visitas no comparten fecha, seguidores ni avisos.

## Fuera de alcance (a propósito)

Fecha límite, seguidores o avisos para visitas; mezclar visitas y compromisos en una sola tabla.

## Pruebas

Vitest: la pestaña, la redirección de `/visits`, el ícono con la suma y su vista previa (con y sin vencidos, sin
nada). Se actualizan los snapshots y los e2e que usaban el ícono *Visitas pendientes* o `/visits`
(`e2e/field.spec.ts`).

## Rama

Se apila sobre `header-icons` (la corrección de íconos, aún sin push), que a su vez depende del PR #17.
