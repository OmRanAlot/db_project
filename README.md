# SmartHomeHub: menu-driven application (CS331-H01, Deliverable 3 extra credit)

A web-based, menu-driven interface for the SmartHomeHub database. It uses the exact
CREATE TABLE and INSERT statements from Deliverable 3 (`schema.sql`, `seed.sql`) and runs
the same queries from the deliverable. Every page has a dark **SQL panel** at the bottom
that shows the exact statements it ran, with values filled in. After any add, update or
delete, the panel also shows the SQL from that action.

## Run it

Requires Python 3.9+.

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000

On first run the app creates `smarthomehub.db` (SQLite) from `schema.sql` + `seed.sql`.
Use **Tools → Reset sample data** at any time to rebuild it from scratch (do this right
before the demo).

## Files

| File | Purpose |
|---|---|
| `app.py` | All menus/routes and the SQL for each operation |
| `db.py` | DB connection (foreign keys ON for cascades), SQL logging, transactions |
| `schema.sql` | CREATE TABLE statements from Deliverable 3 |
| `seed.sql` | INSERT statements (sample data) from Deliverable 3 |
| `deliverable3_queries.sql` | All Deliverable 3 queries, used by the queries page |
| `templates/`, `static/` | HTML pages and styling |

## Menu → requirement map

**Device & Event Management**
- *Devices*: query (filter by hub, category, status, name/ID), add, update, remove.
  Adding a camera/lock/thermostat inserts into DEVICE plus the subclass table in one
  transaction. Remove uses the guarded DELETE from D3, so it is refused if a rule would
  lose its last action or trigger.
- *Device status*: online/offline, category, hub, location. There is an offline-only
  filter and a one-click status toggle.
- *Events*: all events, or the events for one device. You can log new events from a
  device's page.

**Rule & Automation Management**
- *Rules*: query (filter by customer or hub), add, rename, remove. A new rule is created
  together with its first trigger and action (new or reused) in one transaction, because
  every rule needs at least one of each.
- *Rule page*: manage triggers/actions. You can attach existing ones (same hub only),
  create new ones, detach them, or delete them permanently. These operations use the
  guarded D3 queries.
- *Triggers & actions*: edit or delete any trigger or action.
- *Customers → customer page*: shows the rules associated with that customer.

**Customer & Subscription Management**
- *Customers*: query/search, add (together with the customer's first hub, since every
  customer must own one), update, remove (cascades through hubs, devices, rules, etc.).
- *Customer page*: customer status. Shows hubs, plans, total monthly cost, device status
  per hub, devices and rules.
- *Subscriptions*: plans, current subscriptions, change a hub's plan, add a subscription
  (new hub), cancel (only an empty hub, and only if the customer keeps another hub).

**Reporting**: all five reports on one page:
events per category per month, average readings per device, top 10 devices by events,
customer(s) with the highest monthly cost, rules per customer.

**Tools**:
- *Deliverable 3 queries*: every SQL statement from the D3 doc (`deliverable3_queries.sql`), grouped by
  section. **Run the whole script** runs all of them in order on a fresh copy of the sample data and
  marks each one pass/fail (verification queries must return no rows, and each insert, update and
  delete must change the expected number of rows). Each statement also has its own **Run** button,
  which runs it on the live database.
- *SQL console*: run any single statement.
- *Reset sample data*: rebuild the database from `schema.sql` + `seed.sql`.

## Constraints enforced
- DB level: PKs, FKs with ON DELETE CASCADE, UNIQUE (email, plan name), CHECKs (status,
  cost ≥ 0, battery 0–100, field of view 0–360, MinTemp < MaxTemp).
- App level: a subclass device's category must match its subclass. A rule's
  triggers/actions must use devices in the rule's hub. Every rule keeps at least one
  trigger and one action. Every trigger/action belongs to at least one rule. Every
  customer keeps at least one hub. Multi-step operations run in a single transaction and
  roll back fully on error.
