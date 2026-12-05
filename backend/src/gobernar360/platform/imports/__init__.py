"""Loading records from a municipality's own spreadsheets.

The pipeline of task 06: a file is read, its columns are mapped to fields, every row is
checked and shown, and only then is it applied, whole and in one transaction; it can be undone
while nobody changed what it brought. It knows no dashboard: each one declares what can be
loaded (`contract.ImportableEntity`, in `DashboardModule.importable`).
"""
