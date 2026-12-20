# Compromisos y visitas juntos: plan de implementación

> **Para quien ejecute:** usar superpowers:executing-plans. Los pasos usan casillas (`- [ ]`).

**Objetivo:** las visitas pasan a ser una pestaña de `/commitments` y la cabecera tiene un solo ícono de pendientes.

**Arquitectura:** solo frontend. Los datos y la API siguen separados; `HeaderNotices` muestra un ícono que suma
`useNotifications().mine` y las visitas abiertas de `useVisits()`.

**Stack:** React 19, Mantine, TanStack Query, vitest + msw, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-20-pendientes-juntos-design.md`

## Restricciones globales

- Código, comentarios y tests en inglés; textos de pantalla solo en `frontend/src/locales/es-AR.json`.
- Nunca `npx prettier`. Snapshots: revisar el diff y recién ahí `-u`.
- La pestaña usa el parámetro que ya existe en la pantalla, `?list=visits` (no `relation`; el spec lo nombró mal).
- Nada de backend. Visitas sin fecha, seguidores ni avisos.

## Revisión (casos que ningún test del spec cubre)

- Visitas todavía cargando o con error: el ícono cuenta solo compromisos, sin romper.
- Visitas hechas/descartadas no suman al número.
- `/visits` conserva la pestaña al redirigir (`replace`, sin dejar `/visits` en el historial).

### Tarea 1: pestaña Visitas y redirección

**Archivos:** modificar `frontend/src/platform/commitments/types.ts`, `CommitmentsPage.tsx`,
`field/VisitsPage.tsx` (pasa a exportar `VisitsList` sin título), `App.tsx`; tests en `CommitmentsPage.test.tsx`,
`field/VisitsPage.test.tsx` y un test de la redirección en `App`/`AppShell.test.tsx`.

**Interfaces:** produce `TABS = [...RELATIONS, 'visits'] as const` y `VisitsList` (sin props).

- [ ] Tests: en `/commitments?list=visits` aparecen las tarjetas de visitas (y no la tabla de compromisos); la
  pestaña *Visitas* existe y al elegirla navega a `?list=visits`; `/visits` termina en `/commitments?list=visits`.
- [ ] Ver que fallan; implementar: `VisitsList` es el cuerpo de la página de hoy sin `<Title>`; `CommitmentsPage`
  recorre `TABS`, rotula `visits` con `commitments.relations.visits` y muestra `VisitsList` en esa pestaña;
  la ruta `visits` pasa a `<Navigate to="/commitments?list=visits" replace />`.
- [ ] Locale: `commitments.relations.visits` = "Visitas". Pasar tests y commit.

### Tarea 2: un solo ícono

**Archivos:** modificar `commitments/HeaderNotices.tsx`, `AppShell.tsx` (quitar `HeaderVisits`), locale;
borrar `field/HeaderVisits.tsx` y su test; tests en `HeaderNotices.test.tsx`.

**Interfaces:** consume `useVisits()` (`field/api.ts`) y `HeaderIcon`.

- [ ] Tests: con 2 compromisos y 1 visita abierta el ícono se llama "Pendientes: 3 (compromisos: 2, visitas: 1)";
  con un vencido, rojo y el nombre agrega "vencidos: N"; las visitas hechas no suman; sin nada no hay número y la
  vista previa dice que no hay pendientes; la vista previa tiene los dos bloques y "y N más" por bloque; el ícono
  del mapa ya no existe; la campana sigue igual.
- [ ] Ver que fallan; implementar. Locale `notices.pending*` (`pendingLabel`, `pendingOverdueLabel`, títulos de
  bloque `sections.visits`, `empty.pending`); retirar claves de `field.headerLabel*` y `notices.mine*Label` si
  quedan sin uso.
- [ ] Pasar tests y commit.

### Tarea 3: guía, e2e, snapshots, CLAUDE.md

- [ ] Guía: `guide.sections.visits` y `commitments` dicen dónde están las visitas (pestaña de Compromisos, ícono de
  pendientes).
- [ ] `e2e/field.spec.ts` (`/visits` y el ícono "Visitas pendientes") y `e2e/commitments.spec.ts` (regex
  `/^Compromisos a mi cargo:/`) pasan a la pestaña y a `/^Pendientes:/`.
- [ ] CLAUDE.md: la nota de Commitments sobre íconos (la lista de tareas lleva compromisos y visitas, la campana a
  las novedades; las visitas son una pestaña).
- [ ] Suite completa `npx vitest --run --maxWorkers=3`, `npm run lint`, `npx tsc -b`, e2e `field`, `commitments`,
  `help`; revisar snapshots y `-u`; commit.
