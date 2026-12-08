# Task 10: Built-up area dashboard ("Superficie edificada", with GeoMiner)

Priority: **high**: it was agreed with the project's owner. **Blocked by two answers of theirs**, below.
Read first: `docs/tasks/07-geographic-layer.md`, `docs/tasks/06-bulk-import.md`; in `CLAUDE.md`, "Geographic layer" (above all
"Sensitive records") and "Adding a dashboard". GeoMiner is another project of the owner and is not in this
repository.

## Task description

GeoMiner works out, from satellite images, what is built on each parcel. This dashboard compares it with what each
parcel declares, so that the municipality sees where there is construction nobody declared.

1. **Parcels** with their boundary, declared area and estimated area; the building footprints that were found.
2. **Summary:** declared against estimated area, and the share of parcels with a gap over a threshold of the
   municipality.
3. **Map and zones:** by zone for everybody; parcel by parcel for whoever may.
4. **Follow-up** of a gap: to check, explained (the image was wrong), declared.

## Answers needed

1. **How the data gets in.** A command that reads GeoMiner's database, or a file somebody uploads? Suggested: a GeoJSON
   file with a documented shape, so that it does not depend on both being in the same place. It may reuse the files
   of `platform/imports`, which today do not read geometry.
2. **Who may see one parcel.** It ties somebody's property to a discrepancy. Suggested: as the households of Social,
   `individual_level` editor, and viewers get counts by zone with the small ones hidden.

## Known limits

- GeoMiner's `localities` only know Noetinger (3,086 parcels, urban ones under 3,000 m²).
- An estimate is not a measurement: the screen must say so, and nothing may call a gap an infraction.
- A located record is a point or a line today (`LocatedMixin.location_kinds`). Parcels are polygons: decide between
  adding them to the contract and keeping the point that represents each one, with its boundary apart.
- Whose parcel it is is not stored, unless it is decided and written here first.

## How to judge completion

- A municipality that has run GeoMiner loads its parcels, and loading them again updates them without duplicates.
- The summary adds up to the loaded file; a viewer only gets totals by zone with small counts hidden and no parcel
  from any route, file, report or public copy; another municipality sees nothing.
- The common gate of `todo.md`.

By hand: compare the estimated area of one block with what GeoMiner says.
