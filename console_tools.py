"""SQL helpers for Werkzeug's debugger console (/console when running in debug mode).

Once the console is unlocked with the debugger PIN, it runs SETUP_CODE in the
console (defining `conn` and `sql()`) and prints USAGE. While it is locked,
nothing runs.
"""
from werkzeug.debug import DebuggedApplication

import db

# check_same_thread=False: the dev server answers each console command on a
# new thread, and a default sqlite3 connection refuses to be shared.
SETUP_CODE = f'''
import sqlite3
conn = sqlite3.connect({db.DB_PATH!r}, check_same_thread=False)
conn.execute("PRAGMA foreign_keys = ON")

def sql(statement, *params):
    cur = conn.execute(statement, params)
    if cur.description is None:              # INSERT / UPDATE / DELETE
        conn.commit()
        print(f"{{cur.rowcount}} row(s) affected")
        return
    cols = [d[0] for d in cur.description]
    rows = [["NULL" if v is None else str(v) for v in r] for r in cur.fetchall()]
    widths = [max(len(c), *(len(r[i]) for r in rows)) if rows else len(c)
              for i, c in enumerate(cols)]
    print(" | ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(" | ".join(v.ljust(w) for v, w in zip(r, widths)))
    print(f"({{len(rows)}} row{{'s' if len(rows) != 1 else ''}})")

print(_SMARTHOME_USAGE)
'''

USAGE = """\
SmartHomeHub SQL helper is loaded (connected to smarthomehub.db).

Run SQL with  sql("...")  - one statement per call:
  sql("SELECT * FROM DEVICE")
  sql("SELECT DID, DEVNAME FROM DEVICE WHERE STATUS = ?", "Offline")
  sql('SELECT TID, "CONDITION" FROM "TRIGGER"')
  sql("UPDATE DEVICE SET STATUS = 'Online' WHERE DID = ?", 208)

Notes:
  - SELECT prints a table; INSERT/UPDATE/DELETE print rows affected.
  - Use ? placeholders for values; they are quoted for you.
  - Keyword names need double quotes: "TRIGGER", "DATE", "VALUE",
    "TIMESTAMP", "CONDITION" (wrap that SQL in '...' or triple quotes).
  - Changes commit immediately; "Reset sample data" in the app undoes them.
  - The raw connection is available as  conn."""

AUTORUN_COMMAND = "exec(_SMARTHOME_SETUP)"

# Polls Werkzeug's EVALEX_TRUSTED flag (true once the PIN is accepted, or on
# load if this browser is already trusted), then runs the setup exactly once
# and appends its output to the console, the same way a typed command is shown.
AUTORUN_SCRIPT = """
<script>
(function () {
  const timer = setInterval(function () {
    const output = document.querySelector("div.console div.output");
    if (!EVALEX_TRUSTED || !output) return;
    clearInterval(timer);
    fetch(makeDebugURL({cmd: "%s", frm: 0}))
      .then(function (res) { return res.text(); })
      .then(function (html) {
        const block = document.createElement("div");
        block.innerHTML = html;
        output.append(block);
      })
      .catch(function (err) { console.error("SQL helper setup failed", err); });
  }, 250);
})();
</script>
""" % AUTORUN_COMMAND


def console_namespace() -> dict:
    return {"_SMARTHOME_SETUP": SETUP_CODE, "_SMARTHOME_USAGE": USAGE}


class SqlConsoleDebugger(DebuggedApplication):
    """Werkzeug's debugger, with the SQL helper auto-loaded into /console."""

    def display_console(self, request):
        response = super().display_console(request)
        html = response.get_data(as_text=True)
        response.set_data(html.replace("</body>", AUTORUN_SCRIPT + "</body>", 1))
        return response


def wrap(wsgi_app):
    return SqlConsoleDebugger(wsgi_app, evalex=True,
                              console_init_func=console_namespace)
