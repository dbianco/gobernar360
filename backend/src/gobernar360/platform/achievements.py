"""What the administration achieved that may be worth telling, and where it is found.

The dashboards offer theirs through `DashboardModule.achievements`; the platform adds the one
rule that needs no dashboard: an indicator that reaches the target of its year. It reads every
dashboard the municipality has, whatever the reader may open: what comes out is a title and a
day, nothing of any record. `last` must not be in the future, so that no month still open counts.
"""

from datetime import date

from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import AchievementCandidate, DashboardModule
from gobernar360.platform import indicators
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys

TARGET_MET = "target_met"


def _value(value: float | int, unit: str | None) -> str:
    """A figure as it is told: ratios as a percentage, the rest as they come."""
    return f"{round(value * 100):g} %" if unit == "ratio" else f"{value:g}"


def target_met(
    ctx: RequestContext, modules: list[DashboardModule], first: date, last: date
) -> list[AchievementCandidate]:
    """Indicators that reached their yearly target, in the first month they did."""
    definitions = {
        definition.key: (module.key, definition)
        for module in modules
        for definition in module.indicators
        if definition.higher_is_better is not None
    }
    years = range(first.year, last.year + 1)
    goals = indicators.targets(ctx.db, definitions, years)
    found = []
    for year in years:
        keys = [key for key in definitions if year in goals[key]]
        series = indicators.history(ctx.db, keys, (year, 1), (year, 12))
        for key in keys:
            dashboard_key, definition = definitions[key]
            target = goals[key][year]
            for month in range(1, 13):
                value = series[key].get((year, month))
                if value is None or not (
                    value >= target if definition.higher_is_better else value <= target
                ):
                    continue
                day = indicators.last_day((year, month))
                if first <= day <= last:
                    found.append(
                        AchievementCandidate(
                            TARGET_MET,
                            f"{key}:{year}",
                            f"{definition.display_name}: {_value(value, definition.unit)} "
                            f"frente a una meta de {_value(target, definition.unit)}",
                            day,
                            dashboard_key,
                        )
                    )
                # Only the first month it was reached.
                break
    return found


def candidates(ctx: RequestContext, first: date, last: date) -> list[AchievementCandidate]:
    modules = [
        module
        for key in sorted(enabled_dashboard_keys(ctx.db, ctx.municipality_id))
        if (module := registry.get_module(key)) is not None
    ]
    found = target_met(ctx, modules, first, last)
    for module in modules:
        if module.achievements is not None:
            found += module.achievements(ctx, first, last)
    return sorted(found, key=lambda row: (row.occurred_on, row.ref))
