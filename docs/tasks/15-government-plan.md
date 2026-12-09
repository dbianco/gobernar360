# Task 15: Government plan and objectives tracker - DONE

## Task description

The municipality writes its plan once (axes, objectives, what it commits to in each), links each objective to
what measures it, and sees the progress rolled up. Residents can read it on the public page if the
municipality chooses to show it, as the project's owner decided on 2026-12-07.

## What was built

It is a tab of the Projects dashboard, **Plan de gobierno**, and not a dashboard of its own: terms, axes,
objectives, strategic indicators and the objective of each project were already there, and typing them
again somewhere else is what the task wanted to avoid.

- **An objective** has now what the municipality commits to, in words for residents
  (`Objective.description`), and its own page, with everything that measures it and what each thing adds.
- **Its progress is worked out** (`dashboards/projects/plan.py`, `rules.py`), never typed. It is the average
  of, each from 0 to 100:
  - its **projects**: milestones completed of the total, 100 when finished;
  - its **strategic indicators**: how much of the way from the baseline to the target has been gone;
  - **indicators of other dashboards** an administrator adds (`ObjectiveMeasure`): today's value against this
    year's target. Only those that summarise many records and have a better direction.

  An axis and the plan are the average of their objectives. What has no figure does not count, and an
  objective with nothing that counts has no progress rather than zero. Every part is rounded before it is
  averaged, so whoever adds up the screen gets the same.
- **Objectives are linkable subjects** (`kind="objective"`): commitments, of the cabinet or informal, can be
  about one, and its page shows them.
- **On the home page**, a block with the progress of the latest term's plan, its last twelve months and a bar for
  each axis (`PlanOverview`, the `overview` of the dashboard's entry in `registry.ts`). The progress is the
  indicator `projects.plan_progress`: it has targets and can be published like any other. Its history starts
  when the plan is first measured, because nothing says how each project was before.
- **On the public page**, one choice per term in *Página pública*, off at first, and another to name the
  projects. Of the indicators of other dashboards it says the name and how near the target they are, never the
  figure, which is another choice. Never budgets, milestones, people in charge or commitments. It is
  written again with every change, and once a day for what changes by itself.

Fixed on the way: *Cumplimiento*, in the Indicators tab, divided the value by the target although its own
help said it measured from the baseline (152 of 200 blocks, from 120, said 76 % and is 40 %). It is now the
same figure as in the plan.

## Worth knowing

- A project **without milestones** counts with the progress somebody typed in it, as everywhere else; the
  objective's page marks it "avance cargado a mano". With milestones nobody can.
- Everything weighs the same: a small project as much as a large one.
- A member who does not see a dashboard learns that one of its indicators measures the objective, and
  nothing of it. The progress is the same for everybody.
- A target changed in another dashboard reaches the public page the next day.

## How to judge completion

- [x] An objective's progress is computed from its projects and its indicators' targets, and no route takes it.
- [x] Changing a project's state changes its objective, and the public page if it is published.
- [x] Commitments can point at an objective.
- [x] The plan is not on the public page until it is chosen, and disappears when it is not.
- [x] The common gate of `todo.md`.

By hand, on the demo data, as `admin@noetinger.test`: open *Proyectos > Plan de gobierno*, an objective with
two projects and an indicator, and compare the average with a calculator; finish a project and look again;
then publish the plan in *Página pública* and read `/p/noetinger`.
