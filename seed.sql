-- SmartHomeHub sample data (taken from Project Deliverable 3)

INSERT INTO CUSTOMER (CID, NAME, ADDRESS, EMAIL)
VALUES
  (1, 'Alice Morgan', '12 Oak Street, Newark, NJ', 'alice.morgan@example.com'),
  (2, 'Ben Patel', '35 Maple Avenue, Jersey City, NJ', 'ben.patel@example.com'),
  (3, 'Cara Lee', '48 Pine Road, Edison, NJ', 'cara.lee@example.com'),
  (4, 'Daniel Brooks', '70 Elm Street, Hoboken, NJ', 'daniel.brooks@example.com'),
  (5, 'Elena Rivera', '91 Cedar Lane, Clifton, NJ', 'elena.rivera@example.com');

INSERT INTO PLAN (PID, PNAME, COST)
VALUES
  (1, 'Basic', 9.99),
  (2, 'Premium', 19.99),
  (3, 'SecurityPlus', 29.99);

INSERT INTO HUB (HID, LOCATION, "DATE", PID, CID)
VALUES
  (101, 'Newark primary home', '2026-06-01', 2, 1),
  (102, 'Newark second home', '2026-06-15', 3, 1),
  (103, 'Jersey City home', '2026-07-01', 1, 2),
  (104, 'Edison primary home', '2026-07-10', 2, 3),
  (105, 'Edison second home', '2026-07-20', 1, 3),
  (106, 'Hoboken home', '2026-08-01', 3, 4),
  (107, 'Clifton home', '2026-08-05', 1, 5);

INSERT INTO RULE (RID, RNAME, HID)
VALUES
  (301, 'Motion activates porch light', 101),
  (302, 'Motion and unlocked door activate security', 101),
  (303, 'High temperature cooling', 102),
  (304, 'Hallway motion lighting', 103),
  (305, 'High power shuts off plug', 103),
  (306, 'Climate adjustment', 104),
  (307, 'Motion activates door lock', 105),
  (308, 'Driveway motion lighting', 106);

INSERT INTO DEVICE (DID, STATUS, CATEGORY, DEVNAME, HID)
VALUES
  (201, 'Online', 'Security', 'Front Door Camera', 101),
  (202, 'Online', 'Security', 'Front Door Lock', 101),
  (203, 'Online', 'Lighting', 'Porch Light', 101),
  (204, 'Online', 'Climate', 'Living Room Thermostat', 102),
  (205, 'Online', 'Climate', 'Temperature Sensor', 102),
  (206, 'Online', 'Security', 'Hallway Motion Sensor', 103),
  (207, 'Online', 'Lighting', 'Hallway Light', 103),
  (208, 'Offline', 'Energy', 'Kitchen Smart Plug', 103),
  (209, 'Online', 'Climate', 'Bedroom Thermostat', 104),
  (210, 'Online', 'Climate', 'Humidity Sensor', 104),
  (211, 'Online', 'Security', 'Garage Camera', 105),
  (212, 'Online', 'Security', 'Garage Lock', 105),
  (213, 'Offline', 'Security', 'Driveway Camera', 106),
  (214, 'Online', 'Lighting', 'Driveway Light', 106),
  (215, 'Online', 'Energy', 'Office Smart Plug', 107),
  (216, 'Offline', 'Lighting', 'Desk Light', 107);

INSERT INTO ACTION (AID, ACTIONTYPE, DID)
VALUES
  (401, 'Lock door', 202),
  (402, 'Turn on light', 203),
  (403, 'Set temperature to 22 C', 204),
  (404, 'Turn on light', 207),
  (405, 'Turn off plug', 208),
  (406, 'Set temperature to 21 C', 209),
  (407, 'Lock door', 212),
  (408, 'Turn on light', 214);

INSERT INTO "TRIGGER" (TID, "CONDITION", DID)
VALUES
  (501, 'Motion detected', 201),
  (502, 'Door unlocked', 202),
  (503, 'Temperature > 26 C', 205),
  (504, 'Motion detected', 206),
  (505, 'Power > 500 W', 208),
  (506, 'Humidity > 65 percent', 210),
  (507, 'Motion detected', 211),
  (508, 'Motion detected', 213),
  (509, 'Temperature > 25 C', 209);

INSERT INTO EXECUTES (AID, RID)
VALUES
  (402, 301), (401, 302), (402, 302), (403, 303), (404, 304),
  (405, 305), (406, 306), (407, 307), (408, 308);

INSERT INTO IS_ACTIVATED_BY (TID, RID)
VALUES
  (501, 301), (501, 302), (502, 302), (503, 303), (504, 304),
  (505, 305), (506, 306), (509, 306), (507, 307), (508, 308);

INSERT INTO READING (READID, DID, READSTATUS, "VALUE")
VALUES
  (1, 201, 'Motion', 1), (2, 201, 'Motion', 0), (3, 201, 'Motion', 1),
  (1, 202, 'DoorOpening', 1), (2, 202, 'DoorOpening', 0),
  (1, 204, 'Temperature', 21.5), (2, 204, 'Temperature', 22.0),
  (3, 204, 'Temperature', 23.2), (4, 204, 'Temperature', 24.0),
  (1, 205, 'Temperature', 23.1), (2, 205, 'Temperature', 26.7),
  (3, 205, 'Temperature', 24.5),
  (1, 206, 'Motion', 0), (2, 206, 'Motion', 1), (3, 206, 'Motion', 1),
  (4, 206, 'Motion', 0), (5, 206, 'Motion', 1),
  (1, 208, 'Power', 125.0), (2, 208, 'Power', 540.0),
  (1, 209, 'Temperature', 20.5), (2, 209, 'Temperature', 25.5),
  (1, 210, 'Humidity', 48.0), (2, 210, 'Humidity', 67.0), (3, 210, 'Humidity', 52.0),
  (1, 211, 'Motion', 1), (2, 211, 'Motion', 0),
  (1, 212, 'DoorOpening', 1),
  (1, 213, 'Motion', 1),
  (1, 215, 'Power', 78.5), (2, 215, 'Power', 82.0);

INSERT INTO EVENT (EID, DID, "TIMESTAMP", DESCRIPTION)
VALUES
  (1, 201, '2026-09-03 07:10:00', 'Motion detected'),
  (2, 201, '2026-09-12 18:45:00', 'Motion detected'),
  (3, 201, '2026-09-25 20:05:00', 'Recording started'),
  (4, 201, '2026-10-04 06:30:00', 'Motion detected'),
  (5, 201, '2026-10-18 21:15:00', 'Recording started'),
  (6, 201, '2026-11-02 17:20:00', 'Motion detected'),
  (7, 201, '2026-11-20 19:00:00', 'Motion detected'),
  (1, 202, '2026-09-03 07:12:00', 'Door locked'),
  (2, 202, '2026-09-15 08:00:00', 'Door unlocked'),
  (3, 202, '2026-10-04 06:31:00', 'Door locked'),
  (4, 202, '2026-11-02 17:25:00', 'Door unlocked'),
  (5, 202, '2026-11-20 19:02:00', 'Door locked'),
  (1, 203, '2026-09-03 07:11:00', 'Light turned on'),
  (2, 203, '2026-09-03 07:30:00', 'Light turned off'),
  (3, 203, '2026-10-04 06:31:00', 'Light turned on'),
  (4, 203, '2026-11-20 19:01:00', 'Light turned on'),
  (1, 204, '2026-09-10 14:00:00', 'Cooling started'),
  (2, 204, '2026-10-06 15:02:00', 'Setpoint changed to 22 C'),
  (3, 204, '2026-11-05 08:00:00', 'Cooling stopped'),
  (1, 205, '2026-10-06 15:00:00', 'High temperature detected'),
  (1, 206, '2026-09-05 08:00:00', 'Motion detected'),
  (2, 206, '2026-09-16 21:00:00', 'Motion detected'),
  (3, 206, '2026-10-02 07:15:00', 'Motion detected'),
  (4, 206, '2026-10-14 18:00:00', 'Motion detected'),
  (5, 206, '2026-11-01 06:30:00', 'Motion detected'),
  (6, 206, '2026-11-22 20:10:00', 'Motion detected'),
  (1, 207, '2026-09-05 08:01:00', 'Light turned on'),
  (2, 207, '2026-10-02 07:16:00', 'Light turned on'),
  (3, 207, '2026-10-14 18:01:00', 'Light turned on'),
  (4, 207, '2026-11-22 20:11:00', 'Light turned on'),
  (1, 208, '2026-10-12 12:00:00', 'High power detected'),
  (2, 208, '2026-10-12 12:01:00', 'Plug turned off'),
  (1, 209, '2026-09-11 16:00:00', 'Cooling started'),
  (2, 209, '2026-10-20 13:30:00', 'Setpoint changed to 21 C'),
  (3, 209, '2026-11-12 10:00:00', 'Cooling stopped'),
  (1, 210, '2026-10-20 13:29:00', 'High humidity detected'),
  (1, 211, '2026-09-08 22:00:00', 'Motion detected'),
  (2, 211, '2026-11-18 19:10:00', 'Motion detected'),
  (1, 212, '2026-09-08 22:01:00', 'Door locked'),
  (2, 212, '2026-11-18 19:11:00', 'Door locked'),
  (1, 213, '2026-11-25 16:30:00', 'Camera disconnected');

INSERT INTO S_CAMERA (SCID, RESOLUTION, VIEWFIELD)
VALUES (201, '1920x1080', 120.0), (211, '2560x1440', 135.0), (213, '3840x2160', 150.0);

INSERT INTO S_LOCK (SLID, LOCKTYPE, BATTERYLEVEL)
VALUES (202, 'Keypad', 85), (212, 'Fingerprint', 42);

INSERT INTO THERMOSTAT (THID, MINTEMP, MAXTEMP)
VALUES (204, 16.0, 30.0), (209, 15.0, 29.0);
