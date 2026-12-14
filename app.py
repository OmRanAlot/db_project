"""SmartHomeHub - menu-driven application for the CS331 project database.

Run:  python app.py      then open http://127.0.0.1:5000
"""
import os
import sqlite3
from datetime import date

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   url_for)

import db
from db import execute, next_id, query, query_one, transaction

app = Flask(__name__)
app.secret_key = "cs331-smarthomehub"
app.teardown_appcontext(db.close_db)

# subtype key -> (table, key column, required category)
SUBTYPES = {
    "camera": ("S_CAMERA", "SCID", "Security"),
    "lock": ("S_LOCK", "SLID", "Security"),
    "thermostat": ("THERMOSTAT", "THID", "Climate"),
}
SUBTYPE_LABEL = {"camera": "Smart Camera", "lock": "Smart Lock",
                 "thermostat": "Thermostat", None: "Generic", "": "Generic"}


# --------------------------------------------------------------------------
# SQL log plumbing: every page shows the SQL that produced it, and the SQL
# from the last form submission (POST -> redirect -> GET).
# --------------------------------------------------------------------------
@app.before_request
def _before():
    db.get_db()
    g.action_log = []
    if request.method == "GET" and request.endpoint not in (None, "static"):
        g.action_log = list(db.LAST_ACTION_LOG)
        db.LAST_ACTION_LOG.clear()


@app.after_request
def _after(resp):
    if request.method == "POST":
        db.LAST_ACTION_LOG[:] = g.get("sql_log", [])
    return resp


@app.context_processor
def _inject():
    return {"sql_log": g.get("sql_log", []), "action_log": g.get("action_log", []),
            "SUBTYPE_LABEL": SUBTYPE_LABEL}


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
class FormError(Exception):
    pass


def f_str(name, required=True):
    v = (request.form.get(name) or "").strip()
    if required and not v:
        raise FormError(f"{name.replace('_', ' ').title()} is required.")
    return v


def f_int(name, required=True):
    v = (request.form.get(name) or "").strip()
    if not v:
        if required:
            raise FormError(f"{name.replace('_', ' ').title()} is required.")
        return None
    try:
        return int(v)
    except ValueError:
        raise FormError(f"{name.replace('_', ' ').title()} must be a whole number.")


def f_float(name):
    v = (request.form.get(name) or "").strip()
    try:
        return float(v)
    except ValueError:
        raise FormError(f"{name.replace('_', ' ').title()} must be a number.")


def db_error_message(e):
    msg = str(e)
    if "UNIQUE" in msg or "PRIMARY KEY" in msg:
        return f"That ID (or unique value) already exists. Database said: {msg}"
    if "CHECK" in msg:
        return f"A CHECK constraint rejected the values. Database said: {msg}"
    if "FOREIGN KEY" in msg:
        return f"Referential integrity violation. Database said: {msg}"
    return f"Database error: {msg}"


def hubs_list():
    return query("SELECT H.HID, H.LOCATION, C.NAME FROM HUB H, CUSTOMER C "
                 "WHERE H.CID = C.CID ORDER BY H.HID")


def plans_list():
    return query("SELECT * FROM PLAN ORDER BY PID")


def devices_list():
    return query("SELECT D.DID, D.DEVNAME, D.HID FROM DEVICE D ORDER BY D.DID")


def categories_list():
    return [r["CATEGORY"] for r in
            query("SELECT DISTINCT CATEGORY FROM DEVICE ORDER BY CATEGORY")]


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@app.route("/")
def dashboard():
    counts = {}
    for t in ["CUSTOMER", "HUB", "DEVICE", "RULE", "EVENT", "READING"]:
        counts[t] = query_one(f"SELECT COUNT(*) AS N FROM {t}")["N"]
    status = query("SELECT STATUS, COUNT(*) AS N FROM DEVICE GROUP BY STATUS")
    by_cat = query("SELECT CATEGORY, COUNT(*) AS N FROM DEVICE "
                   "GROUP BY CATEGORY ORDER BY N DESC, CATEGORY")
    recent = query('SELECT D.DID, D.DEVNAME, E.EID, E."TIMESTAMP", E.DESCRIPTION '
                   'FROM DEVICE D, EVENT E WHERE D.DID = E.DID '
                   'ORDER BY E."TIMESTAMP" DESC LIMIT 6')
    revenue = query_one("SELECT SUM(P.COST) AS TOTAL FROM HUB H, PLAN P "
                        "WHERE H.PID = P.PID")["TOTAL"] or 0
    return render_template("dashboard.html", counts=counts,
                           status={r["STATUS"]: r["N"] for r in status},
                           by_cat=by_cat, recent=recent, revenue=revenue)


# --------------------------------------------------------------------------
# Device & Event Management
# --------------------------------------------------------------------------
DEVICE_SELECT = """
SELECT D.DID, D.DEVNAME, D.STATUS, D.CATEGORY, D.HID, H.LOCATION, H.CID,
       C.RESOLUTION, C.VIEWFIELD, L.LOCKTYPE, L.BATTERYLEVEL,
       T.MINTEMP, T.MAXTEMP,
       CASE WHEN C.SCID IS NOT NULL THEN 'camera'
            WHEN L.SLID IS NOT NULL THEN 'lock'
            WHEN T.THID IS NOT NULL THEN 'thermostat'
            ELSE NULL END AS DTYPE
FROM DEVICE D JOIN HUB H ON D.HID = H.HID
     LEFT OUTER JOIN S_CAMERA C ON C.SCID = D.DID
     LEFT OUTER JOIN S_LOCK L ON L.SLID = D.DID
     LEFT OUTER JOIN THERMOSTAT T ON T.THID = D.DID
"""


def get_device(did):
    return query_one(DEVICE_SELECT + " WHERE D.DID = ?", (did,))


@app.route("/devices")
def devices():
    hid = request.args.get("hid", "")
    category = request.args.get("category", "")
    status = request.args.get("status", "")
    search = request.args.get("q", "").strip()
    sql, params = DEVICE_SELECT + " WHERE 1 = 1", []
    if hid:
        sql += " AND D.HID = ?"; params.append(int(hid))
    if category:
        sql += " AND D.CATEGORY = ?"; params.append(category)
    if status:
        sql += " AND D.STATUS = ?"; params.append(status)
    if search:
        sql += " AND (D.DEVNAME LIKE ? OR CAST(D.DID AS TEXT) = ?)"
        params += [f"%{search}%", search]
    rows = query(sql + " ORDER BY D.DID", params)
    return render_template("devices.html", rows=rows, hubs=hubs_list(),
                           categories=categories_list(),
                           f={"hid": hid, "category": category,
                              "status": status, "q": search})


@app.route("/devices/<int:did>")
def device_detail(did):
    d = get_device(did)
    if not d:
        flash(f"Device {did} does not exist.", "error")
        return redirect(url_for("devices"))
    events = query('SELECT E.EID, E."TIMESTAMP", E.DESCRIPTION FROM EVENT E '
                   'WHERE E.DID = ? ORDER BY E."TIMESTAMP" DESC, E.EID', (did,))
    readings = query('SELECT READID, READSTATUS, "VALUE" FROM READING '
                     'WHERE DID = ? ORDER BY READID', (did,))
    triggers = query('SELECT T.TID, T."CONDITION", I.RID, R.RNAME '
                     'FROM "TRIGGER" T LEFT OUTER JOIN IS_ACTIVATED_BY I ON T.TID = I.TID '
                     'LEFT OUTER JOIN RULE R ON I.RID = R.RID WHERE T.DID = ? '
                     'ORDER BY T.TID', (did,))
    actions = query('SELECT A.AID, A.ACTIONTYPE, E.RID, R.RNAME '
                    'FROM ACTION A LEFT OUTER JOIN EXECUTES E ON A.AID = E.AID '
                    'LEFT OUTER JOIN RULE R ON E.RID = R.RID WHERE A.DID = ? '
                    'ORDER BY A.AID', (did,))
    return render_template("device_detail.html", d=d, events=events,
                           readings=readings, triggers=triggers, actions=actions,
                           now=date.today().isoformat() + "T12:00")


def parse_device_form(existing=None):
    """Read and validate the device form. Returns (device dict, subtype dict)."""
    dev = {
        "DID": existing["DID"] if existing else f_int("did"),
        "DEVNAME": f_str("devname"),
        "STATUS": f_str("status"),
        "CATEGORY": f_str("category"),
        "HID": f_int("hid"),
    }
    if dev["STATUS"] not in ("Online", "Offline"):
        raise FormError("Status must be Online or Offline.")
    dtype = existing["DTYPE"] if existing else (request.form.get("dtype") or None)
    sub = None
    if dtype:
        required_cat = SUBTYPES[dtype][2]
        if dev["CATEGORY"] != required_cat:
            raise FormError(f"A {SUBTYPE_LABEL[dtype]} must be in category "
                            f"'{required_cat}' (category must match the subclass).")
        if dtype == "camera":
            sub = {"RESOLUTION": f_str("resolution"), "VIEWFIELD": f_float("viewfield")}
            if not (0 < sub["VIEWFIELD"] <= 360):
                raise FormError("Field of view must be greater than 0 and at most 360.")
        elif dtype == "lock":
            sub = {"LOCKTYPE": f_str("locktype"), "BATTERYLEVEL": f_int("batterylevel")}
            if not (0 <= sub["BATTERYLEVEL"] <= 100):
                raise FormError("Battery level must be between 0 and 100.")
        elif dtype == "thermostat":
            sub = {"MINTEMP": f_float("mintemp"), "MAXTEMP": f_float("maxtemp")}
            if not sub["MINTEMP"] < sub["MAXTEMP"]:
                raise FormError("MinTemp must be lower than MaxTemp.")
    return dev, dtype, sub


@app.route("/devices/new", methods=["GET", "POST"])
def device_new():
    if request.method == "POST":
        try:
            dev, dtype, sub = parse_device_form()
            with transaction():
                execute("INSERT INTO DEVICE (DID, STATUS, CATEGORY, DEVNAME, HID) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (dev["DID"], dev["STATUS"], dev["CATEGORY"],
                         dev["DEVNAME"], dev["HID"]))
                if dtype:
                    table, key, _ = SUBTYPES[dtype]
                    cols = ", ".join(sub.keys())
                    marks = ", ".join("?" * len(sub))
                    execute(f"INSERT INTO {table} ({key}, {cols}) VALUES (?, {marks})",
                            (dev["DID"], *sub.values()))
            flash(f"Device {dev['DID']} '{dev['DEVNAME']}' added.", "success")
            return redirect(url_for("device_detail", did=dev["DID"]))
        except FormError as e:
            flash(str(e), "error")
        except sqlite3.Error as e:
            flash(db_error_message(e), "error")
    return render_template("device_form.html", d=None, form=request.form,
                           next_did=next_id("DEVICE", "DID"), hubs=hubs_list(),
                           categories=categories_list())


@app.route("/devices/<int:did>/edit", methods=["GET", "POST"])
def device_edit(did):
    d = get_device(did)
    if not d:
        flash(f"Device {did} does not exist.", "error")
        return redirect(url_for("devices"))
    if request.method == "POST":
        try:
            dev, dtype, sub = parse_device_form(existing=d)
            if dev["HID"] != d["HID"]:
                used = query_one(
                    'SELECT (SELECT COUNT(*) FROM ACTION WHERE DID = ?) + '
                    '(SELECT COUNT(*) FROM "TRIGGER" WHERE DID = ?) AS N', (did, did))["N"]
                if used:
                    raise FormError("This device is used by triggers/actions of rules in "
                                    f"hub {d['HID']}. Moving it would break the same-hub "
                                    "rule constraint. Remove those triggers/actions first.")
            with transaction():
                execute("UPDATE DEVICE SET STATUS = ?, CATEGORY = ?, DEVNAME = ?, HID = ? "
                        "WHERE DID = ?",
                        (dev["STATUS"], dev["CATEGORY"], dev["DEVNAME"], dev["HID"], did))
                if dtype:
                    table, key, _ = SUBTYPES[dtype]
                    sets = ", ".join(f"{c} = ?" for c in sub)
                    execute(f"UPDATE {table} SET {sets} WHERE {key} = ?",
                            (*sub.values(), did))
            flash(f"Device {did} updated.", "success")
            return redirect(url_for("device_detail", did=did))
        except FormError as e:
            flash(str(e), "error")
        except sqlite3.Error as e:
            flash(db_error_message(e), "error")
    return render_template("device_form.html", d=d, form=request.form,
                           hubs=hubs_list(), categories=categories_list())


@app.route("/devices/<int:did>/delete", methods=["POST"])
def device_delete(did):
    # Guarded delete from Deliverable 3: only delete if every affected rule
    # keeps at least one action and one trigger after the cascade.
    try:
        with transaction():
            n = execute("""
DELETE FROM DEVICE
WHERE DID = ?
  AND NOT EXISTS
      (SELECT *
       FROM EXECUTES E, ACTION A
       WHERE E.AID = A.AID AND A.DID = DEVICE.DID
         AND NOT EXISTS
             (SELECT *
              FROM EXECUTES E2, ACTION A2
              WHERE E2.RID = E.RID AND E2.AID = A2.AID
                AND A2.DID <> DEVICE.DID))
  AND NOT EXISTS
      (SELECT *
       FROM IS_ACTIVATED_BY I, "TRIGGER" T
       WHERE I.TID = T.TID AND T.DID = DEVICE.DID
         AND NOT EXISTS
             (SELECT *
              FROM IS_ACTIVATED_BY I2, "TRIGGER" T2
              WHERE I2.RID = I.RID AND I2.TID = T2.TID
                AND (T2.DID <> DEVICE.DID OR T2.DID IS NULL)))""", (did,))
    except sqlite3.Error as e:
        flash(db_error_message(e), "error")
        return redirect(url_for("device_detail", did=did))
    if n:
        flash(f"Device {did} deleted. Its readings, events, subclass row, and "
              "actions/triggers were removed by ON DELETE CASCADE.", "success")
        return redirect(url_for("devices"))
    blocking = query("""
SELECT DISTINCT R.RID, R.RNAME FROM RULE R
WHERE R.RID IN (SELECT E.RID FROM EXECUTES E, ACTION A
                WHERE E.AID = A.AID AND A.DID = ?
                  AND NOT EXISTS (SELECT * FROM EXECUTES E2, ACTION A2
                                  WHERE E2.RID = E.RID AND E2.AID = A2.AID AND A2.DID <> ?))
   OR R.RID IN (SELECT I.RID FROM IS_ACTIVATED_BY I, "TRIGGER" T
                WHERE I.TID = T.TID AND T.DID = ?
                  AND NOT EXISTS (SELECT * FROM IS_ACTIVATED_BY I2, "TRIGGER" T2
                                  WHERE I2.RID = I.RID AND I2.TID = T2.TID
                                    AND (T2.DID <> ? OR T2.DID IS NULL)))""",
                     (did, did, did, did))
    names = ", ".join(f"{r['RID']} ({r['RNAME']})" for r in blocking)
    flash(f"Device {did} was NOT deleted: rule(s) {names} would be left with no "
          "action or no trigger. Give those rules another action/trigger, or delete "
          "the rules first.", "error")
    return redirect(url_for("device_detail", did=did))


@app.route("/devices/<int:did>/event", methods=["POST"])
def device_add_event(did):
    try:
        desc = f_str("description")
        ts = f_str("timestamp").replace("T", " ")
        if len(ts) == 16:
            ts += ":00"
        with transaction():
            eid = query_one("SELECT COALESCE(MAX(EID), 0) + 1 AS N FROM EVENT "
                            "WHERE DID = ?", (did,))["N"]
            execute('INSERT INTO EVENT (EID, DID, "TIMESTAMP", DESCRIPTION) '
                    'VALUES (?, ?, ?, ?)', (eid, did, ts, desc))
        flash(f"Event {eid} logged for device {did}.", "success")
    except FormError as e:
        flash(str(e), "error")
    except sqlite3.Error as e:
        flash(db_error_message(e), "error")
    return redirect(url_for("device_detail", did=did))


@app.route("/status")
def device_status():
    offline_only = request.args.get("offline") == "1"
    sql = ("SELECT D.DID, D.DEVNAME, D.STATUS, D.CATEGORY, H.HID, H.LOCATION\n"
           "FROM DEVICE D, HUB H\nWHERE D.HID = H.HID")
    if offline_only:
        sql += " AND D.STATUS = 'Offline'"
    rows = query(sql + "\nORDER BY D.DID")
    summary = query("SELECT CATEGORY, "
                    "SUM(CASE WHEN STATUS = 'Online' THEN 1 ELSE 0 END) AS ONLINE, "
                    "SUM(CASE WHEN STATUS = 'Offline' THEN 1 ELSE 0 END) AS OFFLINE "
                    "FROM DEVICE GROUP BY CATEGORY ORDER BY CATEGORY")
    return render_template("status.html", rows=rows, summary=summary,
                           offline_only=offline_only)


@app.route("/devices/<int:did>/toggle", methods=["POST"])
def device_toggle(did):
    with transaction():
        execute("UPDATE DEVICE SET STATUS = CASE WHEN STATUS = 'Online' "
                "THEN 'Offline' ELSE 'Online' END WHERE DID = ?", (did,))
    flash(f"Device {did} status toggled.", "success")
    return redirect(request.form.get("back") or url_for("device_status"))


@app.route("/events")
def events():
    did = request.args.get("did", "")
    sql = ('SELECT D.DID, D.DEVNAME, D.CATEGORY, E.EID, E."TIMESTAMP", E.DESCRIPTION\n'
           'FROM DEVICE D, EVENT E\nWHERE D.DID = E.DID')
    params = []
    if did:
        sql += " AND D.DID = ?"; params.append(int(did))
    rows = query(sql + '\nORDER BY E."TIMESTAMP" DESC, D.DID, E.EID', params)
    return render_template("events.html", rows=rows, devices=devices_list(), did=did)


# --------------------------------------------------------------------------
# Rule & Automation Management
# --------------------------------------------------------------------------
@app.route("/rules")
def rules():
    hid = request.args.get("hid", "")
    cid = request.args.get("cid", "")
    sql = """
SELECT R.RID, R.RNAME, R.HID, H.LOCATION, C.CID, C.NAME,
       (SELECT COUNT(*) FROM IS_ACTIVATED_BY I WHERE I.RID = R.RID) AS NUM_TRIGGERS,
       (SELECT COUNT(*) FROM EXECUTES E WHERE E.RID = R.RID) AS NUM_ACTIONS
FROM RULE R, HUB H, CUSTOMER C
WHERE R.HID = H.HID AND H.CID = C.CID"""
    params = []
    if hid:
        sql += " AND R.HID = ?"; params.append(int(hid))
    if cid:
        sql += " AND C.CID = ?"; params.append(int(cid))
    rows = query(sql + " ORDER BY H.HID, R.RID", params)
    customers = query("SELECT CID, NAME FROM CUSTOMER ORDER BY CID")
    return render_template("rules.html", rows=rows, hubs=hubs_list(),
                           customers=customers, f={"hid": hid, "cid": cid})


def rule_parts(rid):
    actions = query("""SELECT R.RID, R.RNAME, A.AID, A.ACTIONTYPE, D.DID, D.DEVNAME
FROM RULE R, EXECUTES E, ACTION A, DEVICE D
WHERE R.RID = E.RID AND E.AID = A.AID AND A.DID = D.DID
  AND R.RID = ?
ORDER BY A.AID""", (rid,))
    triggers = query("""SELECT R.RID, R.RNAME, T.TID, T."CONDITION", T.DID, D.DEVNAME
FROM RULE R, IS_ACTIVATED_BY I, "TRIGGER" T LEFT OUTER JOIN DEVICE D ON T.DID = D.DID
WHERE R.RID = I.RID AND I.TID = T.TID AND R.RID = ?
ORDER BY T.TID""", (rid,))
    return actions, triggers


@app.route("/rules/<int:rid>")
def rule_detail(rid):
    r = query_one("SELECT R.RID, R.RNAME, R.HID, H.LOCATION, C.CID, C.NAME "
                  "FROM RULE R, HUB H, CUSTOMER C "
                  "WHERE R.HID = H.HID AND H.CID = C.CID AND R.RID = ?", (rid,))
    if not r:
        flash(f"Rule {rid} does not exist.", "error")
        return redirect(url_for("rules"))
    actions, triggers = rule_parts(rid)
    # only offer actions/triggers whose device is in the same hub as the rule
    avail_actions = query("""SELECT A.AID, A.ACTIONTYPE, D.DEVNAME FROM ACTION A, DEVICE D
WHERE A.DID = D.DID AND D.HID = ?
  AND A.AID NOT IN (SELECT AID FROM EXECUTES WHERE RID = ?) ORDER BY A.AID""",
                          (r["HID"], rid))
    avail_triggers = query("""SELECT T.TID, T."CONDITION", D.DEVNAME
FROM "TRIGGER" T LEFT OUTER JOIN DEVICE D ON T.DID = D.DID
WHERE (D.HID = ? OR T.DID IS NULL)
  AND T.TID NOT IN (SELECT TID FROM IS_ACTIVATED_BY WHERE RID = ?) ORDER BY T.TID""",
                           (r["HID"], rid))
    hub_devices = query("SELECT DID, DEVNAME FROM DEVICE WHERE HID = ? ORDER BY DID",
                        (r["HID"],))
    return render_template("rule_detail.html", r=r, actions=actions,
                           triggers=triggers, avail_actions=avail_actions,
                           avail_triggers=avail_triggers, hub_devices=hub_devices,
                           next_aid=next_id("ACTION", "AID"),
                           next_tid=next_id('"TRIGGER"', "TID"))


def device_hub(did):
    row = query_one("SELECT HID FROM DEVICE WHERE DID = ?", (did,))
    if not row:
        raise FormError(f"Device {did} does not exist.")
    return row["HID"]


@app.route("/rules/new", methods=["GET", "POST"])
def rule_new():
    if request.method == "POST":
        try:
            rid, rname, hid = f_int("rid"), f_str("rname"), f_int("hid")
            tmode, amode = request.form.get("tmode"), request.form.get("amode")
            with transaction():
                execute("INSERT INTO RULE (RID, RNAME, HID) VALUES (?, ?, ?)",
                        (rid, rname, hid))
                # trigger (every rule needs at least one)
                if tmode == "existing":
                    tid = f_int("tid_existing")
                else:
                    tid, cond = f_int("tid_new"), f_str("condition")
                    tdid = f_int("tdid", required=False)
                    if tdid is not None and device_hub(tdid) != hid:
                        raise FormError("The trigger's device must be in the rule's hub.")
                    execute('INSERT INTO "TRIGGER" (TID, "CONDITION", DID) VALUES (?, ?, ?)',
                            (tid, cond, tdid))
                execute("INSERT INTO IS_ACTIVATED_BY (TID, RID) VALUES (?, ?)", (tid, rid))
                # action (every rule needs at least one)
                if amode == "existing":
                    aid = f_int("aid_existing")
                else:
                    aid, atype, adid = f_int("aid_new"), f_str("actiontype"), f_int("adid")
                    if device_hub(adid) != hid:
                        raise FormError("The action's device must be in the rule's hub.")
                    execute("INSERT INTO ACTION (AID, ACTIONTYPE, DID) VALUES (?, ?, ?)",
                            (aid, atype, adid))
                execute("INSERT INTO EXECUTES (AID, RID) VALUES (?, ?)", (aid, rid))
            flash(f"Rule {rid} '{rname}' created with trigger {tid} and action {aid}.",
                  "success")
            return redirect(url_for("rule_detail", rid=rid))
        except FormError as e:
            flash(str(e), "error")
        except sqlite3.Error as e:
            flash(db_error_message(e), "error")
    all_actions = query("SELECT A.AID, A.ACTIONTYPE, D.DEVNAME, D.HID "
                        "FROM ACTION A, DEVICE D WHERE A.DID = D.DID ORDER BY A.AID")
    all_triggers = query('SELECT T.TID, T."CONDITION", D.DEVNAME, D.HID '
                         'FROM "TRIGGER" T LEFT OUTER JOIN DEVICE D ON T.DID = D.DID '
                         'ORDER BY T.TID')
    all_devices = query("SELECT DID, DEVNAME, HID FROM DEVICE ORDER BY DID")
    return render_template("rule_form.html", form=request.form, hubs=hubs_list(),
                           all_actions=all_actions, all_triggers=all_triggers,
                           all_devices=all_devices,
                           next_rid=next_id("RULE", "RID"),
                           next_aid=next_id("ACTION", "AID"),
                           next_tid=next_id('"TRIGGER"', "TID"))


@app.route("/rules/<int:rid>/rename", methods=["POST"])
def rule_rename(rid):
    try:
        name = f_str("rname")
        with transaction():
            execute("UPDATE RULE SET RNAME = ? WHERE RID = ?", (name, rid))
        flash(f"Rule {rid} renamed.", "success")
    except FormError as e:
        flash(str(e), "error")
    return redirect(url_for("rule_detail", rid=rid))


@app.route("/rules/<int:rid>/attach", methods=["POST"])
def rule_attach(rid):
    kind = request.form.get("kind")
    try:
        with transaction():
            if kind == "action":
                aid = f_int("aid")
                execute("INSERT INTO EXECUTES (AID, RID) VALUES (?, ?)", (aid, rid))
                flash(f"Action {aid} attached to rule {rid}.", "success")
            else:
                tid = f_int("tid")
                execute("INSERT INTO IS_ACTIVATED_BY (TID, RID) VALUES (?, ?)", (tid, rid))
                flash(f"Trigger {tid} attached to rule {rid}.", "success")
    except FormError as e:
        flash(str(e), "error")
    except sqlite3.Error as e:
        flash(db_error_message(e), "error")
    return redirect(url_for("rule_detail", rid=rid))


@app.route("/rules/<int:rid>/create-part", methods=["POST"])
def rule_create_part(rid):
    kind = request.form.get("kind")
    try:
        hid = query_one("SELECT HID FROM RULE WHERE RID = ?", (rid,))["HID"]
        with transaction():
            if kind == "action":
                aid, atype, adid = f_int("aid"), f_str("actiontype"), f_int("did")
                if device_hub(adid) != hid:
                    raise FormError("The action's device must be in the rule's hub.")
                execute("INSERT INTO ACTION (AID, ACTIONTYPE, DID) VALUES (?, ?, ?)",
                        (aid, atype, adid))
                execute("INSERT INTO EXECUTES (AID, RID) VALUES (?, ?)", (aid, rid))
                flash(f"New action {aid} created and attached to rule {rid}.", "success")
            else:
                tid, cond = f_int("tid"), f_str("condition")
                tdid = f_int("did", required=False)
                if tdid is not None and device_hub(tdid) != hid:
                    raise FormError("The trigger's device must be in the rule's hub.")
                execute('INSERT INTO "TRIGGER" (TID, "CONDITION", DID) VALUES (?, ?, ?)',
                        (tid, cond, tdid))
                execute("INSERT INTO IS_ACTIVATED_BY (TID, RID) VALUES (?, ?)", (tid, rid))
                flash(f"New trigger {tid} created and attached to rule {rid}.", "success")
    except FormError as e:
        flash(str(e), "error")
    except sqlite3.Error as e:
        flash(db_error_message(e), "error")
    return redirect(url_for("rule_detail", rid=rid))


@app.route("/rules/<int:rid>/detach", methods=["POST"])
def rule_detach(rid):
    kind = request.form.get("kind")
    with transaction():
        if kind == "action":
            aid = f_int("aid")
            n = execute("""DELETE FROM EXECUTES
WHERE AID = ? AND RID = ?
  AND EXISTS (SELECT * FROM EXECUTES E
              WHERE E.RID = ? AND E.AID <> ?)
  AND EXISTS (SELECT * FROM EXECUTES E
              WHERE E.AID = ? AND E.RID <> ?)""", (aid, rid, rid, aid, aid, rid))
            part, pid, others = "action", aid, query_one(
                "SELECT COUNT(*) AS N FROM EXECUTES WHERE RID = ? AND AID <> ?",
                (rid, aid))["N"]
        else:
            tid = f_int("tid")
            n = execute("""DELETE FROM IS_ACTIVATED_BY
WHERE TID = ? AND RID = ?
  AND EXISTS (SELECT * FROM IS_ACTIVATED_BY I
              WHERE I.RID = ? AND I.TID <> ?)
  AND EXISTS (SELECT * FROM IS_ACTIVATED_BY I
              WHERE I.TID = ? AND I.RID <> ?)""", (tid, rid, rid, tid, tid, rid))
            part, pid, others = "trigger", tid, query_one(
                "SELECT COUNT(*) AS N FROM IS_ACTIVATED_BY WHERE RID = ? AND TID <> ?",
                (rid, tid))["N"]
    if n:
        flash(f"{part.title()} {pid} detached from rule {rid} (it is still used by "
              "other rules).", "success")
    elif not others:
        flash(f"Not detached: {part} {pid} is the only {part} of rule {rid}, and every "
              f"rule needs at least one {part}.", "error")
    else:
        flash(f"Not detached: {part} {pid} isn't used by any other rule, so detaching "
              f"would leave it orphaned. Use 'Delete' to remove it permanently instead.",
              "error")
    return redirect(url_for("rule_detail", rid=rid))


@app.route("/rules/<int:rid>/delete", methods=["POST"])
def rule_delete(rid):
    with transaction():
        execute("""DELETE FROM ACTION
WHERE AID IN (SELECT E.AID FROM EXECUTES E WHERE E.RID = ?)
  AND NOT EXISTS (SELECT * FROM EXECUTES E
                  WHERE E.AID = ACTION.AID AND E.RID <> ?)""", (rid, rid))
        execute("""DELETE FROM "TRIGGER"
WHERE TID IN (SELECT I.TID FROM IS_ACTIVATED_BY I WHERE I.RID = ?)
  AND NOT EXISTS (SELECT * FROM IS_ACTIVATED_BY I
                  WHERE I.TID = "TRIGGER".TID AND I.RID <> ?)""", (rid, rid))
        execute("DELETE FROM RULE WHERE RID = ?", (rid,))
    flash(f"Rule {rid} deleted, along with the actions/triggers only it used. "
          "Shared actions/triggers were kept.", "success")
    return redirect(url_for("rules"))


@app.route("/automation")
def automation():
    actions = query("""SELECT A.AID, A.ACTIONTYPE, A.DID, D.DEVNAME, D.HID,
       (SELECT GROUP_CONCAT(E.RID, ', ') FROM EXECUTES E WHERE E.AID = A.AID) AS RULES
FROM ACTION A, DEVICE D WHERE A.DID = D.DID ORDER BY A.AID""")
    triggers = query("""SELECT T.TID, T."CONDITION", T.DID, D.DEVNAME, D.HID,
       (SELECT GROUP_CONCAT(I.RID, ', ') FROM IS_ACTIVATED_BY I WHERE I.TID = T.TID) AS RULES
FROM "TRIGGER" T LEFT OUTER JOIN DEVICE D ON T.DID = D.DID ORDER BY T.TID""")
    return render_template("automation.html", actions=actions, triggers=triggers,
                           devices=query("SELECT DID, DEVNAME, HID FROM DEVICE ORDER BY DID"))


def rule_hubs_for(kind, pid):
    if kind == "action":
        rows = query("SELECT DISTINCT R.HID FROM RULE R, EXECUTES E "
                     "WHERE R.RID = E.RID AND E.AID = ?", (pid,))
    else:
        rows = query("SELECT DISTINCT R.HID FROM RULE R, IS_ACTIVATED_BY I "
                     "WHERE R.RID = I.RID AND I.TID = ?", (pid,))
    return {r["HID"] for r in rows}


@app.route("/automation/<kind>/<int:pid>/edit", methods=["POST"])
def part_edit(kind, pid):
    back = request.form.get("back") or url_for("automation")
    try:
        if kind == "action":
            atype, did = f_str("actiontype"), f_int("did")
            hubs = rule_hubs_for("action", pid)
            if hubs and hubs != {device_hub(did)}:
                raise FormError("That device is in a different hub than the rule(s) "
                                "using this action.")
            with transaction():
                execute("UPDATE ACTION SET ACTIONTYPE = ?, DID = ? WHERE AID = ?",
                        (atype, did, pid))
        else:
            cond, did = f_str("condition"), f_int("did", required=False)
            hubs = rule_hubs_for("trigger", pid)
            if did is not None and hubs and hubs != {device_hub(did)}:
                raise FormError("That device is in a different hub than the rule(s) "
                                "using this trigger.")
            with transaction():
                execute('UPDATE "TRIGGER" SET "CONDITION" = ?, DID = ? WHERE TID = ?',
                        (cond, did, pid))
        flash(f"{kind.title()} {pid} updated.", "success")
    except FormError as e:
        flash(str(e), "error")
    except sqlite3.Error as e:
        flash(db_error_message(e), "error")
    return redirect(back)


@app.route("/automation/<kind>/<int:pid>/delete", methods=["POST"])
def part_delete(kind, pid):
    back = request.form.get("back") or url_for("automation")
    with transaction():
        if kind == "action":
            n = execute("""DELETE FROM ACTION
WHERE AID = ?
  AND NOT EXISTS
      (SELECT * FROM EXECUTES E
       WHERE E.AID = ACTION.AID
         AND NOT EXISTS
             (SELECT * FROM EXECUTES E2
              WHERE E2.RID = E.RID AND E2.AID <> ACTION.AID))""", (pid,))
        else:
            n = execute("""DELETE FROM "TRIGGER"
WHERE TID = ?
  AND NOT EXISTS
      (SELECT * FROM IS_ACTIVATED_BY I
       WHERE I.TID = "TRIGGER".TID
         AND NOT EXISTS
             (SELECT * FROM IS_ACTIVATED_BY I2
              WHERE I2.RID = I.RID AND I2.TID <> "TRIGGER".TID))""", (pid,))
    if n:
        flash(f"{kind.title()} {pid} deleted permanently.", "success")
    else:
        flash(f"{kind.title()} {pid} was NOT deleted: at least one rule would be left "
              f"with no {kind}. Add another {kind} to that rule first.", "error")
    return redirect(back)


# --------------------------------------------------------------------------
# Customer & Subscription Management
# --------------------------------------------------------------------------
@app.route("/customers")
def customers():
    search = request.args.get("q", "").strip()
    sql = """
SELECT C.CID, C.NAME, C.EMAIL, C.ADDRESS,
       COUNT(DISTINCT H.HID) AS NUM_HUBS,
       (SELECT SUM(P.COST) FROM HUB H2, PLAN P
        WHERE H2.PID = P.PID AND H2.CID = C.CID) AS MONTHLY_COST,
       (SELECT COUNT(*) FROM DEVICE D, HUB H3
        WHERE D.HID = H3.HID AND H3.CID = C.CID) AS NUM_DEVICES
FROM CUSTOMER C LEFT OUTER JOIN HUB H ON C.CID = H.CID"""
    params = []
    if search:
        sql += " WHERE C.NAME LIKE ? OR C.EMAIL LIKE ? OR CAST(C.CID AS TEXT) = ?"
        params = [f"%{search}%", f"%{search}%", search]
    rows = query(sql + " GROUP BY C.CID, C.NAME, C.EMAIL, C.ADDRESS ORDER BY C.CID",
                 params)
    return render_template("customers.html", rows=rows, q=search)


@app.route("/customers/<int:cid>")
def customer_detail(cid):
    c = query_one("SELECT * FROM CUSTOMER WHERE CID = ?", (cid,))
    if not c:
        flash(f"Customer {cid} does not exist.", "error")
        return redirect(url_for("customers"))
    hubs = query("""SELECT C.CID, C.NAME, H.HID, H.LOCATION, H."DATE", P.PID, P.PNAME, P.COST
FROM CUSTOMER C, HUB H, PLAN P
WHERE C.CID = H.CID AND H.PID = P.PID AND C.CID = ?
ORDER BY H.HID""", (cid,))
    total = query_one("""SELECT C.CID, C.NAME, COUNT(*) AS NUM_HUBS, SUM(P.COST) AS MONTHLY_COST
FROM CUSTOMER C, HUB H, PLAN P
WHERE C.CID = H.CID AND H.PID = P.PID AND C.CID = ?
GROUP BY C.CID, C.NAME""", (cid,))
    dev_status = query("""SELECT H.HID, D.STATUS, COUNT(D.DID) AS NUM_DEVICES
FROM HUB H LEFT OUTER JOIN DEVICE D ON H.HID = D.HID
WHERE H.CID = ?
GROUP BY H.HID, D.STATUS
ORDER BY H.HID, D.STATUS""", (cid,))
    rules_ = query("""SELECT C.CID, C.NAME, H.HID, R.RID, R.RNAME
FROM CUSTOMER C, HUB H, RULE R
WHERE C.CID = H.CID AND H.HID = R.HID AND C.CID = ?
ORDER BY H.HID, R.RID""", (cid,))
    devices_ = query(DEVICE_SELECT + " WHERE H.CID = ? ORDER BY D.DID", (cid,))
    return render_template("customer_detail.html", c=c, hubs=hubs, total=total,
                           dev_status=dev_status, rules=rules_, devices=devices_,
                           plans=plans_list())


@app.route("/customers/new", methods=["GET", "POST"])
def customer_new():
    if request.method == "POST":
        try:
            cid = f_int("cid")
            name, email, address = f_str("name"), f_str("email"), f_str("address")
            hid, loc, dt, pid = f_int("hid"), f_str("location"), f_str("date"), f_int("pid")
            with transaction():
                execute("INSERT INTO CUSTOMER (CID, NAME, ADDRESS, EMAIL) "
                        "VALUES (?, ?, ?, ?)", (cid, name, address, email))
                execute('INSERT INTO HUB (HID, LOCATION, "DATE", PID, CID) '
                        'VALUES (?, ?, ?, ?, ?)', (hid, loc, dt, pid, cid))
            flash(f"Customer {cid} '{name}' added with hub {hid}.", "success")
            return redirect(url_for("customer_detail", cid=cid))
        except FormError as e:
            flash(str(e), "error")
        except sqlite3.Error as e:
            flash(db_error_message(e), "error")
    return render_template("customer_form.html", c=None, form=request.form,
                           plans=plans_list(), next_cid=next_id("CUSTOMER", "CID"),
                           next_hid=next_id("HUB", "HID"), today=date.today().isoformat())


@app.route("/customers/<int:cid>/edit", methods=["GET", "POST"])
def customer_edit(cid):
    c = query_one("SELECT * FROM CUSTOMER WHERE CID = ?", (cid,))
    if not c:
        flash(f"Customer {cid} does not exist.", "error")
        return redirect(url_for("customers"))
    if request.method == "POST":
        try:
            name, email, address = f_str("name"), f_str("email"), f_str("address")
            with transaction():
                execute("UPDATE CUSTOMER SET NAME = ?, ADDRESS = ?, EMAIL = ? "
                        "WHERE CID = ?", (name, address, email, cid))
            flash(f"Customer {cid} updated.", "success")
            return redirect(url_for("customer_detail", cid=cid))
        except FormError as e:
            flash(str(e), "error")
        except sqlite3.Error as e:
            flash(db_error_message(e), "error")
    return render_template("customer_form.html", c=c, form=request.form,
                           plans=plans_list())


@app.route("/customers/<int:cid>/delete", methods=["POST"])
def customer_delete(cid):
    # same-hub validation must return no rows before the cascade
    bad = query("""SELECT R.RID, A.AID AS PART
FROM RULE R, EXECUTES E, ACTION A, DEVICE D
WHERE R.RID = E.RID AND E.AID = A.AID AND A.DID = D.DID
  AND R.HID <> D.HID""") + query("""SELECT R.RID, T.TID AS PART
FROM RULE R, IS_ACTIVATED_BY I, "TRIGGER" T, DEVICE D
WHERE R.RID = I.RID AND I.TID = T.TID AND T.DID = D.DID
  AND R.HID <> D.HID""")
    if bad:
        flash("Customer NOT deleted: some rules use actions/triggers from another hub. "
              "Fix those associations first.", "error")
        return redirect(url_for("customer_detail", cid=cid))
    with transaction():
        execute("DELETE FROM CUSTOMER WHERE CID = ?", (cid,))
        execute("""DELETE FROM "TRIGGER"
WHERE NOT EXISTS (SELECT * FROM IS_ACTIVATED_BY I
                  WHERE I.TID = "TRIGGER".TID)""")
    flash(f"Customer {cid} deleted. Hubs, devices, readings, events, rules, actions "
          "and triggers were removed by cascade.", "success")
    return redirect(url_for("customers"))


@app.route("/subscriptions")
def subscriptions():
    subs = query("""SELECT C.CID, C.NAME, H.HID, H.LOCATION, H."DATE", P.PID, P.PNAME, P.COST,
       (SELECT COUNT(*) FROM DEVICE D WHERE D.HID = H.HID) AS NUM_DEVICES,
       (SELECT COUNT(*) FROM RULE R WHERE R.HID = H.HID) AS NUM_RULES
FROM CUSTOMER C, HUB H, PLAN P
WHERE C.CID = H.CID AND H.PID = P.PID
ORDER BY C.CID, H.HID""")
    plan_usage = query("""SELECT P.PID, P.PNAME, P.COST, COUNT(H.HID) AS NUM_HUBS
FROM PLAN P LEFT OUTER JOIN HUB H ON P.PID = H.PID
GROUP BY P.PID, P.PNAME, P.COST ORDER BY P.PID""")
    customers_ = query("SELECT CID, NAME FROM CUSTOMER ORDER BY CID")
    return render_template("subscriptions.html", subs=subs, plans=plan_usage,
                           customers=customers_, next_hid=next_id("HUB", "HID"),
                           today=date.today().isoformat(),
                           preset_cid=request.args.get("cid", ""))


@app.route("/subscriptions/change", methods=["POST"])
def subscription_change():
    try:
        hid, pid = f_int("hid"), f_int("pid")
        with transaction():
            execute("UPDATE HUB SET PID = ? WHERE HID = ?", (pid, hid))
        flash(f"Hub {hid} now subscribes to plan {pid}.", "success")
    except (FormError, sqlite3.Error) as e:
        flash(str(e), "error")
    return redirect(request.form.get("back") or url_for("subscriptions"))


@app.route("/subscriptions/add", methods=["POST"])
def subscription_add():
    try:
        cid, hid = f_int("cid"), f_int("hid")
        loc, dt, pid = f_str("location"), f_str("date"), f_int("pid")
        with transaction():
            execute('INSERT INTO HUB (HID, LOCATION, "DATE", PID, CID) '
                    'VALUES (?, ?, ?, ?, ?)', (hid, loc, dt, pid, cid))
        flash(f"New subscription: hub {hid} for customer {cid} on plan {pid}.", "success")
    except FormError as e:
        flash(str(e), "error")
    except sqlite3.Error as e:
        flash(db_error_message(e), "error")
    return redirect(request.form.get("back") or url_for("subscriptions"))


@app.route("/subscriptions/<int:hid>/cancel", methods=["POST"])
def subscription_cancel(hid):
    hub = query_one("SELECT CID FROM HUB WHERE HID = ?", (hid,))
    if not hub:
        flash(f"Hub {hid} does not exist.", "error")
        return redirect(url_for("subscriptions"))
    cid = hub["CID"]
    with transaction():
        n = execute("""DELETE FROM HUB
WHERE HID = ? AND CID = ?
  AND EXISTS (SELECT * FROM HUB H WHERE H.CID = ? AND H.HID <> ?)
  AND NOT EXISTS (SELECT * FROM DEVICE D WHERE D.HID = ?)
  AND NOT EXISTS (SELECT * FROM RULE R WHERE R.HID = ?)""",
                    (hid, cid, cid, hid, hid, hid))
    if n:
        flash(f"Subscription for hub {hid} cancelled (hub removed).", "success")
    else:
        reasons = []
        if not query_one("SELECT COUNT(*) AS N FROM HUB WHERE CID = ? AND HID <> ?",
                         (cid, hid))["N"]:
            reasons.append("it is the customer's only hub (every customer must own at "
                           "least one)")
        if query_one("SELECT COUNT(*) AS N FROM DEVICE WHERE HID = ?", (hid,))["N"]:
            reasons.append("it still has devices")
        if query_one("SELECT COUNT(*) AS N FROM RULE WHERE HID = ?", (hid,))["N"]:
            reasons.append("it still has rules")
        flash(f"Hub {hid} NOT cancelled: " + "; ".join(reasons) + ".", "error")
    return redirect(request.form.get("back") or url_for("subscriptions"))


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------
def _next_month(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}"


@app.route("/reports")
def reports():
    # 1. events per category per month (same UNION ALL pattern as Deliverable 3,
    #    generated for every month that has events)
    months = [r["M"] for r in query(
        'SELECT DISTINCT SUBSTR("TIMESTAMP", 1, 7) AS M FROM EVENT ORDER BY M')]
    r1 = []
    if months:
        parts = []
        for m in months:
            parts.append(f"""SELECT '{m}' AS EVENT_MONTH,
       D.CATEGORY, COUNT(E.EID) AS TOTAL_EVENTS
FROM DEVICE D LEFT OUTER JOIN EVENT E
  ON D.DID = E.DID
 AND E."TIMESTAMP" >= '{m}-01 00:00:00'
 AND E."TIMESTAMP" < '{_next_month(m)}-01 00:00:00'
GROUP BY D.CATEGORY""")
        r1 = query("\nUNION ALL\n".join(parts) + "\nORDER BY EVENT_MONTH, CATEGORY")
    cats = sorted({r["CATEGORY"] for r in r1})
    pivot = {m: {c: 0 for c in cats} for m in months}
    for r in r1:
        pivot[r["EVENT_MONTH"]][r["CATEGORY"]] = r["TOTAL_EVENTS"]

    # 2. average readings per device
    r2 = query_one("""SELECT AVG(RC.NUM_READINGS) AS AVG_READINGS
FROM
(
  SELECT D.DID, COUNT(R.READID) AS NUM_READINGS
  FROM DEVICE D LEFT OUTER JOIN READING R
    ON D.DID = R.DID
  GROUP BY D.DID
) AS RC""")
    r2_detail = query("""SELECT D.DID, D.DEVNAME, COUNT(R.READID) AS NUM_READINGS
FROM DEVICE D LEFT OUTER JOIN READING R ON D.DID = R.DID
GROUP BY D.DID, D.DEVNAME ORDER BY NUM_READINGS DESC, D.DID""")

    # 3. top 10 devices by events
    r3 = query("""SELECT D1.DID, D1.DEVNAME, D1.NUM_EVENTS
FROM
(
  SELECT D.DID, D.DEVNAME, COUNT(*) AS NUM_EVENTS
  FROM DEVICE D, EVENT E
  WHERE D.DID = E.DID
  GROUP BY D.DID, D.DEVNAME
) AS D1
WHERE
(
  SELECT COUNT(*)
  FROM
  (
    SELECT E.DID, COUNT(*) AS NUM_EVENTS
    FROM EVENT E
    GROUP BY E.DID
  ) AS D2
  WHERE D2.NUM_EVENTS > D1.NUM_EVENTS
     OR (D2.NUM_EVENTS = D1.NUM_EVENTS AND D2.DID < D1.DID)
) < 10
ORDER BY D1.NUM_EVENTS DESC, D1.DID""")

    # 4. customers with the highest monthly cost
    r4 = query("""SELECT C.CID, C.NAME, SUM(P.COST) AS MONTHLY_COST
FROM CUSTOMER C, HUB H, PLAN P
WHERE C.CID = H.CID AND H.PID = P.PID
GROUP BY C.CID, C.NAME
HAVING SUM(P.COST) =
(
  SELECT MAX(CT.MONTHLY_COST)
  FROM
  (
    SELECT H2.CID, SUM(P2.COST) AS MONTHLY_COST
    FROM HUB H2, PLAN P2
    WHERE H2.PID = P2.PID
    GROUP BY H2.CID
  ) AS CT
)
ORDER BY C.CID""")
    r4_all = query("""SELECT C.CID, C.NAME, SUM(P.COST) AS MONTHLY_COST
FROM CUSTOMER C, HUB H, PLAN P
WHERE C.CID = H.CID AND H.PID = P.PID
GROUP BY C.CID, C.NAME ORDER BY MONTHLY_COST DESC, C.CID""")

    # 5. rules per customer
    r5 = query("""SELECT C.CID, C.NAME, COUNT(R.RID) AS NUM_RULES
FROM CUSTOMER C LEFT OUTER JOIN HUB H
  ON C.CID = H.CID
  LEFT OUTER JOIN RULE R
  ON H.HID = R.HID
GROUP BY C.CID, C.NAME
ORDER BY C.CID""")
    return render_template("reports.html", months=months, cats=cats, pivot=pivot,
                           r2=r2, r2_detail=r2_detail, r3=r3, r4=r4, r4_all=r4_all,
                           r5=r5)


# --------------------------------------------------------------------------
# Deliverable 3 queries: every statement from the D3 doc, runnable one at a
# time against the live DB, or all in order against a fresh scratch copy.
# --------------------------------------------------------------------------
def load_d3_queries():
    """Parse deliverable3_queries.sql into [{id, section, title, sql, expect}]."""
    path = os.path.join(db.BASE_DIR, "deliverable3_queries.sql")
    queries, section, cur = [], "", None
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("-- @section"):
                section = s[len("-- @section"):].strip()
            elif s.startswith("-- @query"):
                cur = {"id": len(queries), "section": section,
                       "title": s[len("-- @query"):].strip(), "lines": [], "expect": None}
                queries.append(cur)
            elif s.startswith("-- @expect") and cur is not None:
                cur["expect"] = s[len("-- @expect"):].strip()
            elif cur is not None and not (s.startswith("--") and not cur["lines"]):
                cur["lines"].append(line.rstrip())
    for q in queries:
        q["sql"] = "\n".join(q.pop("lines")).strip().rstrip(";").strip()
    return queries


SEED_SECTION = "Sample data (seed.sql)"


def _count_value_rows(sql: str) -> int:
    """Count the row tuples after VALUES, ignoring parentheses inside strings."""
    body = sql[sql.upper().index("VALUES") + len("VALUES"):]
    depth, rows, in_str = 0, 0, False
    for ch in body:
        if ch == "'":
            in_str = not in_str
        elif in_str:
            continue
        elif ch == "(":
            rows += depth == 0
            depth += 1
        elif ch == ")":
            depth -= 1
    return rows


def load_seed_queries() -> list[dict]:
    """Split seed.sql into one INSERT per entry, in file order."""
    path = os.path.join(db.BASE_DIR, "seed.sql")
    statements, lines = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or (s.startswith("--") and not lines):
                continue
            lines.append(line.rstrip())
            if s.endswith(";"):
                statements.append("\n".join(lines).rstrip(";").strip())
                lines = []
    seeds = []
    for sql in statements:
        table = sql.split()[2].strip('"')
        rows = _count_value_rows(sql)
        seeds.append({"section": SEED_SECTION, "seed": True,
                      "title": f"Load {table} ({rows} rows)",
                      "sql": sql, "expect": f"affected {rows}"})
    return seeds


def load_all_queries() -> list[dict]:
    """Seed inserts first, then the Deliverable 3 statements, with page-wide ids."""
    qs = load_seed_queries() + load_d3_queries()
    return [{**q, "id": i, "seed": q.get("seed", False)} for i, q in enumerate(qs)]


def run_statement(conn, sql, expect):
    """Execute one statement; return a result dict with a pass/fail verdict."""
    res = {"cols": [], "rows": [], "affected": None, "error": None, "ok": True,
           "verdict": ""}
    try:
        cur = conn.execute(sql)
        if cur.description:
            res["cols"] = [d[0] for d in cur.description]
            res["rows"] = [list(r) for r in cur.fetchall()]
        else:
            res["affected"] = cur.rowcount
        conn.commit()
    except sqlite3.Error as e:
        conn.rollback()
        res["error"], res["ok"] = str(e), False
        res["verdict"] = "Error"
        return res
    if expect == "empty":
        res["ok"] = not res["rows"]
        res["verdict"] = "No rows, as expected" if res["ok"] else \
            f"Expected no rows, got {len(res['rows'])}"
    elif expect and expect.startswith("affected"):
        n = int(expect.split()[1])
        res["ok"] = res["affected"] == n
        res["verdict"] = (f"{res['affected']} row(s) affected, as expected" if res["ok"]
                          else f"Expected {n} row(s) affected, got {res['affected']}")
    else:
        res["verdict"] = (f"{len(res['rows'])} row(s) returned" if res["cols"]
                          else f"{res['affected']} row(s) affected")
    return res


def _group(queries):
    sections = []
    for q in queries:
        if not sections or sections[-1][0] != q["section"]:
            sections.append((q["section"], []))
        sections[-1][1].append(q)
    return sections


@app.route("/queries")
def d3_queries():
    qs = load_all_queries()
    return render_template("queries.html", sections=_group(qs), results={},
                           summary=None, total=len(qs))


@app.route("/queries/run/<int:qid>", methods=["POST"])
def d3_query_run(qid):
    qs = load_all_queries()
    if not 0 <= qid < len(qs) or qs[qid]["seed"]:
        abort(404)
    q = qs[qid]
    g.sql_log.append(q["sql"])
    result = run_statement(db.get_db(), q["sql"], q["expect"])
    return render_template("queries.html", sections=_group(qs), results={qid: result},
                           summary=None, total=len(qs), mode="live", focus=qid)


@app.route("/queries/run-all", methods=["POST"])
def d3_query_run_all():
    """Load seed.sql then run the D3 script, in order, on a fresh in-memory DB."""
    qs = load_all_queries()
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(db.BASE_DIR, "schema.sql")) as fh:
        conn.executescript(fh.read())
    results = {q["id"]: run_statement(conn, q["sql"], q["expect"]) for q in qs}
    conn.close()
    passed = sum(1 for r in results.values() if r["ok"])
    g.sql_log.append(f"-- ran all {len(qs)} Deliverable 3 statements on a fresh "
                     "scratch copy of the sample database (live data untouched)")
    return render_template("queries.html", sections=_group(qs), results=results,
                           summary={"passed": passed, "total": len(qs)},
                           total=len(qs), mode="scratch")


# --------------------------------------------------------------------------
# Tools: SQL console + reset
# --------------------------------------------------------------------------
@app.route("/console", methods=["GET", "POST"])
def console():
    sql = request.form.get("sql", "").strip()
    result, error, affected = None, None, None
    if request.method == "POST" and sql:
        conn = db.get_db()
        g.sql_log.append(sql)
        try:
            cur = conn.execute(sql)
            if cur.description:
                result = ([d[0] for d in cur.description], cur.fetchall())
            else:
                conn.commit()
                affected = cur.rowcount
        except sqlite3.Error as e:
            conn.rollback()
            error = str(e)
    tables = [r["name"] for r in query(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return render_template("console.html", sql=sql, result=result, error=error,
                           affected=affected, tables=tables)


@app.route("/reset", methods=["POST"])
def reset():
    db.close_db()
    db.init_db(force=True)
    g.sql_log = ["-- database rebuilt from schema.sql + seed.sql"]
    flash("Database reset to the original sample data.", "success")
    return redirect(url_for("dashboard"))


@app.template_filter("money")
def money(v):
    return f"${(v or 0):,.2f}"


db.init_db()

if __name__ == "__main__":
    # Werkzeug's debugger, plus the sql() helper in its /console once unlocked.
    import console_tools
    app.wsgi_app = console_tools.wrap(app.wsgi_app)
    app.run(debug=True, use_debugger=False)
