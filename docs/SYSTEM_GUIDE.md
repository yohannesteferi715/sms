# Riverside High SIS — System guide

This document is the **end-to-end reference** for the Riverside High Student Information System: who uses it, what it stores, and how to complete everyday tasks. For developer setup and deployment flags, see the project [README](../README.md). For milestone-level release notes, see [CHANGELOG](../CHANGELOG.md).

---

## Table of contents

1. [What this system is](#1-what-this-system-is)
2. [Architecture](#2-architecture)
3. [User roles and access](#3-user-roles-and-access)
4. [Getting started (local)](#4-getting-started-local)
5. [Demo data and test accounts](#5-demo-data-and-test-accounts)
6. [Core concepts (data model)](#6-core-concepts-data-model)
7. [School administrator workflows](#7-school-administrator-workflows)
8. [Teacher workflows](#8-teacher-workflows)
9. [Student portal](#9-student-portal)
10. [Grades: entering, Excel, publishing, student response](#10-grades-entering-saving-publishing-excel-and-student-response)
11. [Attendance](#11-attendance)
12. [Announcements and calendar](#12-announcements-and-calendar)
13. [Discipline (incidents)](#13-discipline-incidents)
14. [Student groups](#14-student-groups)
15. [Analytics dashboard](#15-analytics-dashboard)
16. [Exports (CSV)](#16-exports-csv)
17. [Django admin (`/admin/`)](#17-django-admin-admin)
18. [Accounts and passwords](#18-accounts-and-passwords)
19. [Environment variables](#19-environment-variables)
20. [Static files, media, and Tailwind](#20-static-files-media-and-tailwind)
21. [Testing and quality checks](#21-testing-and-quality-checks)
22. [URL quick reference](#22-url-quick-reference)
23. [Limitations (what the system is not)](#23-limitations-what-the-system-is-not)
24. [Troubleshooting](#24-troubleshooting)

---

## 1. What this system is

The application is a **Django-based student information system** for a single school. It supports:

- **Rosters and scheduling** (subjects, class sections, enrollments, period-based staff/student schedules)
- **Grades** (assignments per section, one score and optional comment per student; optional **publish** step for the student portal)
- **Attendance** (per section, per day, with bulk actions and tracking of who recorded it)
- **Staff communication** (announcements with staff/student visibility)
- **School calendar** (events with audience: staff, students, or everyone)
- **Discipline records** (incidents linked to students and optionally to a class)
- **Student groups** (clubs, sports, advisory, etc., with configurable group types)
- **Analytics** (aggregated grade and attendance views for administrators)
- **Student portal** (limited views for students who have a linked login)

It is **not** a full learning management system (LMS): there is no built-in quiz engine, question bank, or automated grading beyond storing numeric points you enter.

---

## 2. Architecture

| Piece | Purpose |
|--------|---------|
| **`config/`** | Django project settings, root `urls.py`, WSGI/ASGI. |
| **`school/`** | Main app: models, views, forms, templates for the SIS UI and business logic. |
| **`analytics/`** | Admin-only analytics dashboard and CSV export services. |
| **`theme/`** | `django-tailwind` app; Tailwind source in `theme/static_src/src/styles.css`, built CSS in `theme/static/css/dist/styles.css`. |

**Front door:** `path('', include('school.urls'))` — the main site lives at the site root (e.g. `/` is the staff/student dashboard after login).

**Analytics:** mounted at **`/analytics/`** (not at the root).

**Django admin:** **`/admin/`** — full model access for superusers/staff as configured.

---

## 3. User roles and access

Users are `school.User` records extending Django’s user model with a **`role`**:

| Role | Typical use | Staff UI (`/`, sections, grades, …) | Student portal (`/my/…`) | Analytics (`/analytics/`) |
|------|-------------|-------------------------------------|---------------------------|----------------------------|
| **Administrator** | Office / IT | Yes (full school UI + admin-only screens) | No (unless also a student user) | Yes |
| **Teacher** | Classroom staff | Yes, **limited to their own class sections** for teaching actions | No | No |
| **Student** | Pupil with portal login | No (redirected to portal) | Yes | No |

**Superuser** accounts are treated as administrators for role checks.

**Important:** Teachers do **not** automatically see every section in the school—only sections where they are the assigned teacher (and admins see broader access where the code allows).

---

## 4. Getting started (local)

1. Python **3.12+**, virtualenv, `pip install -r requirements.txt`.
2. Copy **`.env.example`** to **`.env`** and set variables as needed (see [§19](#19-environment-variables)).
3. **`python manage.py migrate`**
4. **`python manage.py seed_school`** (optional demo data)
5. **`python manage.py runserver`**
6. After changing Tailwind source: **`python manage.py tailwind build`** (see [§20](#20-static-files-media-and-tailwind)).

---

## 5. Demo data and test accounts

Running **`python manage.py seed_school`** creates sample subjects, teachers, students, sections, enrollments, a sample quiz assignment with grades, calendar events, an announcement, and a student portal user **if** the `admin` user did not already exist.

Typical seeded credentials (change in production):

| Username | Password | Role |
|----------|----------|------|
| `admin` | `admin123` | Superuser / administrator |
| `mgarcia` | `teacher123` | Teacher (Algebra / English sections in seed) |
| `jchen` | `teacher123` | Teacher (Biology section in seed) |
| `jlee` | `student123` | Student portal (linked to student **S001** — Jordan Lee), only created if not already present |

If `admin` already exists, the command may **skip** creating the admin user and still add or update other demo objects.

---

## 6. Core concepts (data model)

- **Subject** — Course catalog entry (e.g. code `MATH101`, name “Algebra I”).
- **Student** — Roster record; **gender** is **Female** or **Male** only (defaults to male if unset in older data until migrated).
- **Teacher profile** — One-to-one with a user; `employee_id`, department, phone.
- **Class section** — A concrete offering: subject + teacher + name + school year + optional room, **period**, **homeroom label** (e.g. 9A), max students.
- **Enrollment** — Student placed in a section (unique per student + section).
- **Academic class** — Grade 1–12 homeroom section for one school year (e.g. Grade 8B).
- **Class subject** — Subject and assigned teacher attached to one academic class. The subject list is class-specific and remains attached to its year for historical records.
- **Annual enrollment** — Student registered once in an academic class for the full year; the student's subjects are inherited from that class.
- **School period** — Configurable bell-schedule period with a name, start/end times, type, and display order.
- **Timetable version** — A dated draft or published weekly schedule for one academic class. Published versions snapshot period times, subject names, and assigned teachers so older schedules remain readable.
- **Timetable entry** — A weekday lesson attached to a version's period and one of that class's subject/teacher assignments, with an optional room.
- **Academic term** — One of exactly two semesters in a school year (1st Semester and 2nd Semester).
- **Assessment type** — Configurable label for assignments (e.g. Homework, Quiz, Final); used for grouping and reporting, not for different grading rules.
- **Assessment rule / mark** — Per class subject and semester assessment type with configurable maximum points; one mark per annual enrollment and rule.
- **Promotion rule** — Per-year minimum overall average, optional minimum subject average, and allowed number of failed subjects.
- **Assignment** — Belongs to one section; has title, description, optional **handout file**, **max points**, optional due date, optional term, **assessment type**, and **`grades_published`** (controls student visibility of scores).
- **Grade** — One row per (enrollment, assignment): **points** (decimal) and optional **comment** (short text).
- **Attendance record** — One row per (enrollment, **date**): status (present / absent / tardy / excused), optional note, **`recorded_by`** (the user who saved it).
- **Announcement** — Authored by a user; visibility for staff; optional **visible to students** and expiry.
- **School calendar event** — Date + audience (staff / students / everyone).
- **Discipline record** — Incident for a student; category, severity, narrative, optional related section, resolved flag.
- **Student group type** + **Student group** — Many-to-many grouping of students for a school year.

---

## 7. School administrator workflows

### 7.1 Students

- **List / add / edit / delete:** **Students** in the nav → `/students/`, `/students/add/`, etc.
- **CSV export:** `/students/export.csv`
- **Transcript (staff view):** student detail → transcript link (`/students/<id>/transcript/`)
- **Portal account:** set up or manage the link between a **Student** and a **User** with role Student (see [§18](#18-accounts-and-passwords)); the UI includes portal setup from the student record.

### 7.2 Teachers

- **List / add / edit:** **Teachers** → `/teachers/`, `/teachers/add/`, etc. New teachers receive usernames and passwords set at creation (admin workflow).

### 7.3 Subjects and sections

- **Subjects:** `/subjects/` — catalog of courses.
- **Sections:** `/sections/` — create a class; assign teacher, subject, year, period, room, homeroom label.
- **Enroll students:** from the section detail, use **enroll** (`/sections/<id>/enroll/`) to add students to the roster.
- **New class shortcut:** **New class** in the header (admins).

### 7.4 Academic configuration

- **Terms:** `/academic/terms/`
- **Assessment types:** `/academic/assessment-types/` (e.g. Quiz, Assignment)
- **Calendar:** `/academic/calendar/`
- **Group types & groups:** `/academic/group-types/`, `/academic/groups/`

The Grade 1–12 annual structure is managed from the **Annual academics** menu: create an **Academic class** for each year/grade/section, add its **Class subjects** with teacher assignments, then create **Annual enrollments**. Add exactly two semesters through `/academic/terms/` (or the setup-semesters action), configure **Assessment rules** for each class subject and semester, and set **Promotion rules** for the year. At year end, update the student's grade and set the prior enrollment to Promoted or Repeating before creating the next year's enrollment. A student receives the subjects attached to their annual class enrollment; no per-subject registration is needed. Changing class subjects should be done on the relevant year's class so prior years remain intact.

**Class management** (`/academic/classes/`) accepts any section name for each grade and year; section counts and labels are not fixed. Open a class to use its **Overview**, **Students**, **Subjects**, **Teachers**, **Timetable**, **Assessments**, and **Results** tabs. Add a student directly from the class roster or choose a class while creating a student. When an administrator leaves Student ID blank during registration, the system assigns a unique ID such as `RH-2026-00001`. The administrator enters the student's portal username and password; saving the registration creates and links the active portal account so the student can sign in with those credentials. To transfer a student, edit their active annual enrollment and select the destination section in the same grade and year; the previous enrollment is marked **Transferred** and retained in history. To promote a student, update the prior enrollment status, update the student's grade, and add an enrollment for the next academic year.

**Official results:** Teachers enter assessment marks from `/assessments/marks/`; an administrator uses **Save and finalize marks** once the class subject and semester are complete. Only finalized marks feed official generation. Administrators use **Result management** (`/academic/results/`) to preview and generate semester or annual class rosters. Missing marks or missing promotion rules block generation. Every successful generation saves and publishes an immutable version with the generating administrator and timestamp; regenerating creates a new version while retaining prior versions. The class roster is the class-wide result calculation. To produce an individual transcript, open the student's profile and choose **Individual transcript**, or search one student at a time from **Student transcripts** (`/academic/results/transcripts/`). Official PDFs include the physical verification notice and blank school signature and stamp lines.

For demo data, run `python manage.py seed_annual_results_demo`. It idempotently creates ten sample student profiles, two years of Grade 8/9 classes, semester subjects and finalized marks, and semester/annual published result snapshots for 2024/2025 and 2025/2026. It does not create student login accounts.

### 7.5 Class timetables

- Configure the daily bell schedule at `/academic/timetable/periods/`. Teaching periods, breaks, lunch, and assembly are supported; period times are copied into each timetable version.
- Open **Timetable management** at `/academic/timetable/`, choose a Grade 1–12 class, and create a draft. A draft copies the latest published version when one exists.
- Add lessons by weekday and teaching period. Select a subject/teacher assignment already attached to that class; optionally add a room. The system blocks class overlaps, teacher overlaps, and simultaneous use of the same room.
- Set the version's effective dates and choose **Publish timetable**. A new version cannot overlap another published version for the same class. Adjust the old version's end date before publishing a replacement.
- Academic classes can be archived from their edit page after active students have been moved or their enrollment statuses updated. Archived classes retain history and cannot receive new active enrollments or timetable drafts.
- The management page filters current published entries by year, grade, section, teacher, and weekday, and offers class, teacher, and school-wide views.

### 7.6 Communication and discipline

- **Announcements:** `/announcements/` — choose staff visibility; optionally show to students; pin; expiry.
- **Incidents:** `/incidents/` — create and track discipline records; filter open items from the dashboard.

### 7.7 Dashboard extras (admin)

- **Enrollment by grade** chart (when data exists)
- **Chronic absence** list (students with many absences in a recent window — see attendance logic in the codebase)
- **Current terms** banner
- Links to calendar, roster, grades, attendance per section

---

## 8. Teacher workflows

### 8.1 Daily navigation

- **Dashboard** (`/`): overview, announcements, quick links to **your** sections, attendance and grades shortcuts.
- **Schedule** (`/schedule/`): legacy class sections ordered by period.
- **My Teaching Timetable** (`/teaching/timetable/`): published annual-class lessons assigned to you. Open a lesson for its active roster, assessment/homework links, and prior class-session attendance records.
- **Classes** (`/sections/`): list of sections; open your class for detail.

### 8.2 Roster

- Section detail shows enrollments. Roster CSV: `/sections/<id>/roster.csv`.

### 8.3 Attendance

1. Open the section → **Attendance** → `/sections/<id>/attendance/`
2. Pick the **date** (query string `?date=YYYY-MM-DD` or the UI date control).
3. Set each student’s status (or use **mark all** present/absent/tardy).
4. Save. The system records **who** submitted (`recorded_by`).

### 8.4 Assignments and materials

1. Section → **Assignments** → `/sections/<id>/assignments/`
2. Add an assignment: title, assessment type, term (optional), max points, due date, description, optional **handout** upload.
3. **Edit assignment:** `/assignments/<id>/edit/` (handout, dates, points, etc.)

### 8.5 Entering grades

1. From the section’s assignment list, open **Grades** for an assignment → `/assignments/<id>/grades/`
2. Enter **Points** and optional **Comment** per student.
3. **Save grades.**
4. Use **Grades published** on that page to control whether students see scores (see [§10](#10-grades-entering-saving-and-publishing)).
5. Optional: **Export CSV** for that assignment’s gradebook.

Teachers can save grades **multiple times** (e.g. during class); publishing is a separate checkbox saved with the same form.

For the annual Grade 1–12 assessment structure, use **Assessment marks** (`/assessments/marks/`). The page only lists class subjects assigned to the signed-in teacher. Select a semester and enter marks for its configured assessment rules; the system checks each mark against its maximum. Class averages and completion counts are shown above the mark grid.

For annual-class homework and assignments, use **Assignments & Homework** (`/teaching/tasks/`). Choose one of your assigned class subjects, set the academic year through that class, topic, textbook pages, date, optional deadline and semester, and optionally link an assessment rule. Publish when ready. Tasks with an assessment rule feed their graded submission into the corresponding semester assessment mark; other tasks remain coursework only. Open **Submissions** to review work and enter marks and feedback.

For annual class-session attendance, use **Class attendance** (`/teaching/attendance/`). Select an assigned class subject, semester, date, and period; mark the roster and optionally record an absence reason and notes. Corrections retain the previous values in the audit history. Administrators use **Attendance analytics** (`/analytics/attendance/`) for school filters, charts, corrections, policy settings, and Excel/PDF exports. Students use **My Attendance** (`/my/attendance/`) to review their own records and charts.

---

## 9. Student portal

Students with a linked user log in at **`/login/`** and are sent to **`/my/`** (dashboard).

Typical URLs:

| URL | Purpose |
|-----|---------|
| `/my/` | Dashboard: classes, messages, school dates, recent published grades |
| `/my/schedule/` | Period-ordered schedule |
| `/my/timetable/` | Published timetable for the student's active annual class enrollment |
| `/my/transcript/` | Full transcript-style view (published scores; unpublished may show as pending) |
| `/my/class/<enrollment_id>/` | One class: grades by assessment type, attendance summary, materials link if handout exists |

The dashboard shows annual-class enrollment and the latest published annual result snapshot when one exists. Students can use **Academic Results** to view published semester and annual snapshots for any of their annual enrollments. These screens are read-only; students cannot generate or download official rosters or transcripts. Older annual enrollments remain selectable after promotion.

Students **cannot** access staff sections, grade grids, or analytics.

The student sidebar also links to **Assignments**, **Homework**, **Academic Results**, and **Academic History**. Task lists are filtered to the student's annual class enrollments and can be filtered by academic year. A task may accept a text response or PDF/image/Word attachment when submissions are enabled. Academic Results lists only published official result snapshots; the final annual PASS/FAIL status uses the configured promotion rules. New-task, approaching-deadline, and graded-submission notices are shown on the relevant task page.

---

## 10. Grades: entering, saving, publishing, Excel, and student response

- **Storage:** Each grade is numeric **points** out of the assignment’s **max_points**, plus an optional **teacher comment** (`Grade.comment`).
- **Manual entry:** Open the assignment’s **grade sheet** (`/assignments/<id>/grades/`). Enter points and comments per student, then **Save grades**.
- **Excel import (.xlsx):** On the same page, upload a spreadsheet whose **first row** has headers **`student_id`**, **`points`**, and optionally **`comment`**. Rows must use the same student IDs as the class roster. Empty **points** clears that student’s grade. Requires the **openpyxl** dependency (`requirements.txt`).
- **Saving:** Empty points in the grid **remove** that student’s grade for that assignment.
- **Publishing:** `Assignment.grades_published`:
  - When **unchecked**, students do not see scores for that assignment on the portal (pending / hidden per view logic).
  - When **checked**, published scores appear on the portal and class pages.

**After publication — student accept / reject and comments:**

- On **My portal** and each **My class** page, students see a table of published marks. For each score they can:
  - **Accept mark** (optional note to the teacher).
  - **Reject mark** — the **class teacher** is always notified in-app on their **Dashboard**; the student can explain why in the note field.
  - **Note only:** If they **accept** and type a note, the teacher is also notified (feedback).  
- Teacher grade sheet shows **Student response** and **Student → teacher** columns. Changing points or the teacher comment **resets** the student’s response to **pending** so they can review again.

**Default on new assignments:** `grades_published` defaults to **True** in the model — turn it off while entering marks if you want them hidden until you are ready.

**Legacy data:** Existing grades created before this feature were migrated to **accepted** so current students were not forced to act on old rows.

There is **no** separate letter-grade field in the core model; reporting uses **percentages** from points / max points where implemented.

---

## 11. Attendance

- Recorded **per enrollment per calendar date** within a section.
- Status values: Present, Absent, Tardy, Excused.
- **Bulk actions:** mark all students on a date with one status.
- **Recorded by:** the logged-in user at save time (audit trail).

Administrative dashboards may surface **chronic absence** patterns using recent attendance history (see staff dashboard when logged in as admin).

---

## 12. Announcements and calendar

- **Announcements:** Rich text body; **pinned** posts sort first; optional **expires_at**; **visible_to_students** mirrors selected posts to the student portal.
- **Calendar events:** Shown on staff and/or student dashboards when in range; **audience** restricts who sees each event.

---

## 13. Discipline (incidents)

- Create incidents from **Incidents**; link a **student** and optionally a **related section**.
- Track **resolved** vs open; dashboard can highlight open counts for admins.
- Categories include conduct, academic integrity, safety, attendance-related, other; **severity** levels are stored for reporting.

---

## 14. Student groups

- Admins maintain **group types** (e.g. Club, Sports team, Advisory).
- **Groups** belong to a type and school year; assign many students to each group.
- Used for cohort tracking and reporting, not for automatic grade rules.

---

## 15. Analytics dashboard

- **URL:** `/analytics/` (name: `analytics:dashboard`).
- **Access:** School administrators only (`is_school_admin`); others get 404.
- **Features:** Term and subject filters, threshold sliders (e.g. passing grade, honor roll), grade distributions, gender breakdown, section performance, at-risk and honor lists, attendance overview, incident summaries, subject means, CSV export via query parameter `export=csv`.

Exact metrics are implemented in `analytics/services.py` and templates under `templates/analytics/`.

---

## 16. Exports (CSV)

| Export | Typical URL |
|--------|-------------|
| All students | `/students/export.csv` |
| Section roster | `/sections/<id>/roster.csv` |
| Assignment grades | `/assignments/<id>/grades.csv` |
| Analytics bundle | `/analytics/?export=csv` (with current filter query string) |

Use these for spreadsheets, backups, or mail merge. Respect FERPA/local privacy rules when downloading.

---

## 17. Django admin (`/admin/`)

Staff with **`is_staff`** can access Django admin if permissions allow. The custom **`school.User`** and all major models are available for power users. Day-to-day work is intended through the Tailwind staff UI, but admin is useful for bulk edits and raw data fixes.

---

## 18. Accounts and passwords

- **Login / logout:** `/login/`, POST to `/logout/` (CSRF-protected).
- **Self-service password change:** `/account/password/` (authenticated).
- **Admin-set password:** administrators can set another user’s password via **`/users/<user_pk>/set-password/`** (guarded: cannot use it to hijack superuser accounts improperly — see `school.views.auth`).

**Students** and **teachers** are generally created by admins with initial passwords; students need their **`Student.user`** link set for portal access.

---

## 19. Environment variables

See **`.env.example`**. Common variables:

- **`DJANGO_DEBUG`** — `true` in dev; `false` in production.
- **`DJANGO_SECRET_KEY`** — required for production; use a long random string.
- **`DJANGO_ALLOWED_HOSTS`** — comma-separated hostnames (required when debug is off).
- **`DJANGO_CSRF_TRUSTED_ORIGINS`** — HTTPS origins for CSRF (production).
- Optional TLS / HSTS / proxy flags as documented in `.env.example` and `README.md`.

---

## 20. Static files, media, and Tailwind

- **Tailwind:** Edit `theme/static_src/src/styles.css`, then run **`python manage.py tailwind build`** so `theme/static/css/dist/styles.css` updates.
- **Assignment handouts:** Stored under **`MEDIA_ROOT`**; in `DEBUG`, Django serves media via `config/urls.py`.

Production: run **`collectstatic`** and serve static/media from the web server or object storage.

---

## 21. Testing and quality checks

```bash
python manage.py check
python manage.py migrate --noinput
python manage.py test school analytics
```

CI (`.github/workflows/django.yml`) runs migrate, check, and tests for **`school`** and **`analytics`** apps.

---

## 22. URL quick reference

Root app name: **`school:`** (except analytics **`analytics:`**).

| Path | Name (app:url) | Notes |
|------|----------------|-------|
| `/` | `school:dashboard` | Staff/student landing after login |
| `/login/` | `school:login` | |
| `/my/` | `school:my_dashboard` | Student portal |
| `/sections/` | `school:section_list` | |
| `/academic/classes/` | `school:academic_class_list` | Dynamic class and section management |
| `/academic/classes/<id>/` | `school:academic_class_detail` | Class workspace tabs |
| `/sections/<id>/attendance/` | `school:section_attendance` | |
| `/sections/<id>/assignments/` | `school:section_assignments` | |
| `/academic/timetable/` | `school:admin_timetable` | Timetable filters and class/teacher/school views |
| `/academic/timetable/periods/` | `school:period_list` | Configure daily periods |
| `/academic/timetable/classes/<id>/` | `school:class_timetable` | Draft, publish, and browse class timetable history |
| `/teaching/timetable/` | `school:teacher_timetable` | Teacher's effective published timetable |
| `/my/timetable/` | `school:student_timetable` | Student's automatically selected class timetable |
| `/assignments/<id>/grades/` | `school:assignment_grades` | Grade grid |
| `/analytics/` | `analytics:dashboard` | Admin only |
| `/admin/` | Django admin | |

Full routing: `school/urls.py`, `analytics/urls.py`, `config/urls.py`.

---

## 23. Limitations (what the system is not)

- No **online quiz** delivery or per-question scoring in-app.
- No **parent/guardian** portal (only staff and linked students).
- No **native mobile app** (responsive web only).
- **Grades** are fundamentally **points-based** in the database; letter marks on reports would be a customization.
- **Multi-school** tenancy is not the focus; one deployment assumes one school’s data.

---

## 24. Troubleshooting

| Issue | Things to check |
|-------|-----------------|
| Teacher cannot see a section | Teacher must be the section’s assigned teacher; admins have broader UI. |
| Student sees “pending” or no score | Assignment may be **unpublished**; or no grade row / blank points. |
| Styles look broken after CSS edits | Run **`python manage.py tailwind build`**. |
| 403 / CSRF on login | `DJANGO_CSRF_TRUSTED_ORIGINS` and HTTPS origin in production. |
| Media / handouts 404 in production | `MEDIA_ROOT` / URL configuration and web server. |
| Migrations pending | `python manage.py migrate`. |

For development questions, inspect `school/views/` (split by area), `school/models.py`, and `analytics/services.py`.

---

*Document version: aligned with the Django SIS in this repository. Update this file when you add major features or change URLs.*
