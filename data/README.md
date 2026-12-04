# Data

This directory holds synthetic CSV inputs used for development and the demo.
No real student, guardian, or staff data may be stored here.

## Planned files

| File | Purpose | Status |
|---|---|---|
| `students.csv` | Synthetic student roster | Task 1 |
| `staff.csv` | Synthetic staff roster and subjects | Task 1 |
| `timetable.csv` | Weekly timetable slots | Task 1 |
| `attendance.csv` | Daily attendance history | Task 1 |
| `rooms.csv` | Rooms and resources | Task 1 |

Generated datasets must be reproducible from the seed script. Files produced at
runtime belong in `data/generated/`, which is ignored by Git.

## Attendance CSV (v1)

```csv
student_external_id,date,status,note
STU-0001,2026-11-02,absent,
STU-0002,2026-11-02,late,Arrived 15 minutes late
```

Allowed `status` values: `present`, `absent`, `late`, `excused`.

## Timetable CSV (v1)

```csv
class_external_id,subject,staff_external_id,room_external_id,day,start_time,end_time
CLS-08A,Mathematics,STF-010,RM-12,Monday,09:00,09:45
```

`day` uses the full English weekday name. Times use 24-hour `HH:MM`.

## Validation rules

- Reject rows with missing required fields and report the row number.
- Reject unknown student, staff, class, or room identifiers.
- Reject duplicate timetable slots for the same room, day, and time range.
- Reject attendance dates outside the documented import window.
- Keep imports atomic: a failed file must not leave partial data behind.

Detailed formats are finalized by Task 1 and recorded here before use.
