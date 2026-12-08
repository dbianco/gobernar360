# Task 14: Public service-request intake and tracking - DONE

## Task description

Residents report a problem (a pothole, a broken street light) from the municipality's public page,
from their phone and without an account, and follow it with a code. The staff side already existed
(task 03: states, service clock, queues by area); this is its front door. Complaints also get a
place on the map.

Decided with the project's owner on 2026-12-07:

- **Nobody has to identify themselves.** A name, an email and a phone can be left, only to be told.
- **Photos are accepted**: up to three, seen only by the municipality.
- **It enters directly as "received"**, marked as coming from the web, with limits against abuse.
  Nobody reviews it first.

## What was built

- **The form** is at `/p/<address>/reclamos`, linked from the public page. It needs the page to be on,
  the dashboard enabled and the dashboard's administrator to open it (Reclamos > Parámetros; closed
  by default), and offers the types in use that the municipality shows to residents.
- **The complaint** goes to the queue of its type, with its target, by nobody (`origin = web`). The
  address is text; the point on the map is optional. The database puts it in the zones of the map, and
  if one is called like one of the dashboard's own list, that zone is set; otherwise it has none until
  an employee chooses it (`zone_id` may be null now).
- **The code** (10 characters out of 31) is told once; only its hash is kept. It travels in a header
  and, in links, after the `#`, so that it is not written in logs. With it anybody sees the number, the
  type, the dates, the states and the *message for the resident*. Never a note, an area, an employee,
  the address, the contact or the photos.
- **Messages.** In a complaint from the web any move can carry a message for the resident, who reads
  it with the code. If they left an email, they are also written to when it is resolved or rejected,
  with the municipality's own templates, unless it only uses CiDi.
- **Photos** (`platform/photos.py`) are drawn again by the browser and by the server, which keeps a new
  JPEG of at most 1600 pixels a side: nothing that the file said stays (place, date, device). They are
  sent after the complaint, one by one, within an hour, so that a bad signal loses a photo and not the
  complaint. They are in the database: isolation, backups and archives cover them.
- **Against abuse:** at most 10 complaints an hour from an address and 300 a day for a municipality
  (`GOBERNAR360_COMPLAINTS_PER_ADDRESS`, `GOBERNAR360_COMPLAINTS_PER_MUNICIPALITY`), counted in the
  database with a hash of the address kept for a day and tied to no complaint; a field people do not
  see; limits of length and size; and the 120 requests a minute of every public route.
- **`platform/public_door.py`** is how a visitor gets a context to write with. The public role still
  only reads the published copies.
- Staff: the mark "Web", the filter by origin, contact and photos in the detail, a map tab, the figures
  by zone and the location of each complaint.

## How to judge completion

Automated:

- [x] A public submission creates a complaint in "received", in the queue of its type, with the zone of
      the map filled in by the trigger.
- [x] The code shows the states and what was written for the resident, and nothing else.
- [x] The limits, the hidden field, and the size and kind of photos are enforced; nothing of a photo but
      the image is kept.
- [x] Contact data and photos are in no public route, in no export and not in the audit log.
- [x] A code, a complaint and a photo of one municipality are not reachable from another.
- [x] The common gate of `todo.md`.

By hand, on the demo data: as `operador@gobernar360.test` enable Reclamos for Noetinger; open
`/p/noetinger/reclamos` in a phone (or a browser as narrow as one) and send a complaint with a photo and
a place; find it as `admin@noetinger.test` among those that came from the web; move it with a message;
and see both on the page of its code. The demo has one that waits for its resident, with the code
`VECNA-23456`.

## Notes

- The network address is what the proxy says: behind another proxy that hides it, everybody would share
  one limit.
- Many phones share one address. If a neighbourhood reaches the limit of ten an hour, raise it.
- **Contact data is deleted** some days after the complaint ends: 365 unless the municipality says otherwise
  (30 to 3650, Reclamos > Parámetros), as the project's owner decided on 2026-12-07. `gobernar360
  purge-contacts` does it every day, with the sent emails of that complaint. Photos and the description
  stay with the complaint, and the backups keep what they had until they are replaced.
- **With CiDi** (task 22), where the municipality lets residents sign in: whoever has their identity verified can send
  it with the name CiDi gives, which employees see as verified. It is a choice, and nobody has to sign in.
- A QR code of the form's address, for posters, is in Parámetros (built with task 13).
- Not built: telling employees by email that one arrived, and following the complaints registered at
  the counter with a code.
