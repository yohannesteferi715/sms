# Riverside High Student Information System — User Manual

> **Audience:** Students, teachers, and school administrators using the Riverside High SIS web application.  
> **Companion reference:** For architecture, developer setup, and URL index, see [SYSTEM_GUIDE.md](../SYSTEM_GUIDE.md) in the same `docs` folder.

This manual explains **how to use** the system step by step. Figures are conceptual wireframes; your school’s branding and exact layout may differ slightly.

---

## Table of contents

1. [How to build this manual as PDF](#how-to-build-this-manual-as-pdf)
2. [Everyone: signing in and account basics](#everyone-signing-in-and-account-basics)
3. [Student guide](#student-guide)
4. [Teacher guide](#teacher-guide)
5. [Administrator guide](#administrator-guide)
6. [Analytics (administrators only)](#analytics-administrators-only)
7. [Appendix: quick URL reference](#appendix-quick-url-reference)
8. [Appendix: demo accounts (development)](#appendix-demo-accounts-development)
9. [Appendix: troubleshooting](#appendix-troubleshooting)

---

## How to build this manual as PDF

From the project root, with Python 3.12+ and the project virtual environment activated:

```bash
pip install -r docs/user_manual/requirements-pdf.txt
python docs/user_manual/build_manual.py
```

Outputs:

- `docs/user_manual/USER_MANUAL.html` — open in any browser; use **Print → Save as PDF** if you cannot install WeasyPrint.
- `docs/user_manual/USER_MANUAL.pdf` — generated when WeasyPrint is installed.

Figures live in `docs/user_manual/images/` as SVG files and are embedded in both HTML and PDF.

---

## Everyone: signing in and account basics

### Supported roles

| Role | After login you typically see |
|------|------------------------------|
| **Student** | Student portal (`/my/…`) — not the staff grade or roster screens |
| **Teacher** | Staff dashboard and **only your own** class sections for teaching tasks |
| **Administrator** | Full staff UI plus admin-only tools (enrollment charts, incidents, analytics link, etc.) |

Superuser accounts are treated as **administrators** for access checks.

### Sign-in page

1. Open your school’s site URL (your IT team provides this). The sign-in path is **`/login/`**.
2. Enter **username** and **password** exactly as issued (passwords are case-sensitive).
3. Click **Log in**. Students are redirected to **`/my/`**; staff stay in the main school UI (`/`).

![Conceptual sign-in screen](images/fig-01-login.svg)

### Sign out

Use **Logout** in the site header/footer. This clears your session on the server.

### Change your own password (any logged-in user)

1. While signed in, go to **`/account/password/`** (or follow **Change password** from the account menu if shown).
2. Enter your current password and the new password twice.
3. Save. Use a strong password and do not share it.

### If an administrator resets your password

Administrators can set a user’s password from **`/users/<user_id>/set-password/`** (staff workflow). After a reset, sign in with the new password and consider changing it again under **Account → password** if your school allows.

### Browsers and devices

Use a current version of Chrome, Firefox, Safari, or Edge. The interface is **responsive** (works on tablets and phones) but data-heavy screens (large grade grids, analytics) are more comfortable on a laptop or desktop.

---

## Student guide

Students use the **My portal** area. You **cannot** open staff sections, the school-wide grade grid, or analytics.

![Student portal overview](images/fig-02-student-portal.svg)

### First-time checklist

1. Obtain **username** and **password** from the school office (or from instructions sent home).
2. Sign in at **`/login/`** — you should land on **`/my/`**.
3. Confirm you see **your classes** and, when teachers have published grades, a **grades** area.
4. If something is missing, ask the office whether your **student record is linked** to your login (administrators use **Portal setup** on your student profile).

### Dashboard — `/my/`

**Purpose:** One place to see announcements meant for students, upcoming calendar items, your class list, and recent **published** grades.

**Typical steps:**

1. Read **announcements** and **school dates** at the top or side panels (layout varies by theme).
2. Under **My classes**, open a class to see detailed grades and attendance for that subject.
3. Review the **grades table** on the dashboard when present: each row is an assignment that your teacher has **published**. Unpublished work may not appear or may show as pending depending on the view.

### Schedule — `/my/schedule/`

**Purpose:** See your sections ordered by **period** (and related schedule fields your school uses).

**Steps:**

1. From the portal, open **Schedule** (or go directly to `/my/schedule/`).
2. Note period numbers, room names, and section titles for each day’s planning.
3. If a class is wrong, contact the registrar — only staff can change enrollments.

### Transcript-style view — `/my/transcript/`

**Purpose:** A consolidated list of **published** scores across classes (percentages derived from points ÷ max points where the system displays them).

**Steps:**

1. Open **Transcript** from the portal navigation.
2. Scan for each subject and assignment. Assignments that are **not published** may not show a score or may appear as pending — that is controlled by your teacher.
3. Use this view when meeting with counselors or applying for programs that ask for a summary of marks.

### One class in detail — `/my/class/<enrollment_id>/`

**Purpose:** Everything for **one** enrollment: grades grouped by assessment type (e.g. Quiz, Homework), attendance summary, and **materials** if the teacher uploaded a handout.

**Steps:**

1. From **`/my/`**, click the class name. The URL contains an internal enrollment id — bookmark it if your browser allows.
2. Review **grades** for that class. Only **published** assignments show full detail.
3. Open **handout** or **materials** links when present to download the file your teacher attached.
4. Scroll to **attendance** summary to see how you have been marked (present, absent, tardy, excused) for that section.

### Accepting or rejecting a published grade

Teachers can publish numeric **points** and an optional **comment**. After publication, you can respond so the teacher knows you have reviewed the mark.

**Steps:**

1. On **`/my/`** or **`/my/class/.../`**, find the row for the assignment in the grades table.
2. Choose one of:
   - **Accept mark** — you agree with the score; you may add an optional **note to the teacher** (e.g. thank-you or clarification).
   - **Reject mark** — you dispute the score; you should explain in the **note to the teacher** field. The **class teacher** receives an **in-app notification** on their dashboard.
3. Submit the form. Your choice and note are stored with a timestamp.
4. If the teacher **changes points or the teacher comment** later, your response may reset to **pending** so you can review again — see your teacher’s instructions.

**Privacy:** You never see other students’ scores. You only see **your** rows.

### What students cannot do

- Edit attendance or grades.
- View other students’ records.
- Access **`/analytics/`** or the Django **`/admin/`** site unless you also have a staff account (unusual).

---

## Teacher guide

Teachers use the **main school UI** (not `/my/`). You see **only sections where you are the assigned teacher** for day-to-day teaching actions.

![Teacher dashboard (conceptual)](images/fig-03-teacher-dashboard.svg)

### Dashboard — `/`

**Purpose:** Snapshot of announcements, links to **your** sections, shortcuts to attendance and assignments, and **grade feedback notifications** when students accept, reject, or comment on published marks.

**Steps:**

1. After login, read priority announcements.
2. Use section cards or lists to jump to a class.
3. If you see **grade feedback** alerts, open them to read student notes; use **mark read** when you have handled them (exact control names follow the live UI).

### Schedule — `/schedule/`

**Purpose:** Your teaching periods and sections in order.

**Steps:**

1. Open **Schedule** from the navigation.
2. Use it to confirm which room and period comes next; cross-check with the master schedule if something looks wrong and contact an administrator.

### Class list — `/sections/`

**Purpose:** All sections you may access; open one for roster, attendance, and assignments.

**Steps:**

1. Click **Classes** or **Sections** (wording depends on nav labels).
2. Choose your section. You land on **section detail** with enrollments.

### Section detail and roster export

**On the section page:**

- See enrolled students and quick actions your school configured.
- Download **roster CSV** from the roster export URL (from section detail: pattern **`/sections/<section_id>/roster.csv`**). Use it for mail merge or offline lists **in line with privacy policy**.

### Attendance — `/sections/<section_id>/attendance/`

![Flow from section to attendance and grades](images/fig-04-attendance-grades-flow.svg)

**Purpose:** Record **one status per student per calendar date** for this section.

**Detailed steps:**

1. Open the section → **Attendance**.
2. Choose the **date** (today or another instructional day) using the date control or `?date=YYYY-MM-DD` in the URL if you use bookmarks.
3. For each student, set **Present**, **Absent**, **Tardy**, or **Excused** (exact labels match the live form).
4. Optionally use **mark all** to set every student to the same status, then adjust individuals.
5. Click **Save**. The system stores **who** saved the sheet (`recorded_by`) for audit purposes.
6. Repeat for another date as needed; each date is stored separately.

### Assignments — `/sections/<section_id>/assignments/`

**Purpose:** Create and manage assignments (title, points, due date, assessment type, optional handout file, optional term linkage).

**Steps:**

1. Open **Assignments** from the section.
2. Click **Add assignment** (or equivalent).
3. Fill in **title**, **max points**, **assessment type**, optional **due date**, **description**, and optional **term**.
4. Upload a **handout** if students should download a file from the portal.
5. Save. Edit later via **`/assignments/<assignment_id>/edit/`** if dates or points change.

### Grade sheet — `/assignments/<assignment_id>/grades/`

![Publishing grades and student responses](images/fig-05-grade-publish-student.svg)

**Purpose:** Enter **points** and optional **per-student comments**, control **whether students see scores**, optionally **import Excel**, and export CSV.

**Manual entry:**

1. Open **Grades** from the assignment row on the section’s assignment list.
2. For each student row, type **points** (blank usually means no grade / clear grade — confirm with your school’s policy).
3. Add optional **comment** text.
4. Click **Save grades**. You may save many times while grading.

**Publishing:**

- Find **Grades published** (checkbox) on the same page.
- When **unchecked**, students typically do **not** see scores for this assignment on the portal.
- When **checked**, published scores appear on **`/my/`** and class pages.
- New assignments may default to published — turn publishing off while entering marks if you want them hidden until you are ready.

**Excel import (.xlsx):**

1. Prepare a spreadsheet whose **first row** contains headers: **`student_id`**, **`points`**, and optionally **`comment`**.
2. **Student IDs** must match roster IDs exactly.
3. On the grade sheet, use the **file upload** control and submit. Empty **points** can clear a student’s grade for that assignment.
4. The server needs the **openpyxl** library (installed on the school server for you).

**Export:** Use **Export CSV** for this assignment’s gradebook if you need a spreadsheet backup.

**Student responses:**

- Columns such as **Student response** and **Student → teacher** show accept/reject and notes.
- If you **change points or the teacher comment** after a student responded, their acknowledgment may reset to **pending** so they review again.

### Notifications from students

When a student **rejects** a mark or leaves a **note** (including on accept), you should see an alert on **Dashboard**. Open the notification, read the message, and work with the student or office as needed. Mark notifications read when processed.

### What teachers do not see

- Other teachers’ sections (for teaching actions), unless your deployment grants extra access.
- **`/analytics/`** — that dashboard is **administrator-only**.

---

## Administrator guide

Administrators manage **rosters, catalog, configuration, communication, discipline, and user accounts**. Superusers behave as administrators in the app.

![Administrator areas (conceptual)](images/fig-06-admin-overview.svg)

### Dashboard — `/`

**Extras compared to teachers** may include enrollment summaries, chronic absence highlights, open incident counts, current terms, and quick links across **all** sections (depending on data and theme).

### Students — `/students/`

**List and search:** Browse the student roster; open a student for detail.

**Add student:** `/students/add/` — enter demographic and roster fields. **Gender** in current versions is **Female** or **Male** only (legacy values may have been migrated).

**Edit / delete:** Use links from the student detail page. Deletion may be restricted by school policy; confirm before removing records.

**CSV export:** **`/students/export.csv`** — downloads the student list for reporting (handle per FERPA / local privacy rules).

**Transcript (staff):** From student detail, open **Transcript** (`/students/<id>/transcript/`) for a staff view of progress.

**Student portal account:** From the student record, use **Portal setup** (`/students/<id>/portal/`) to link a **User** with role **Student** to this **Student** record. Without this link, the pupil cannot use `/my/…`.

### Teachers — `/teachers/`

**List:** `/teachers/`  
**Add:** `/teachers/add/` — creates the user and teacher profile; initial password is set in the admin workflow.  
**Detail / edit:** `/teachers/<id>/`, `/teachers/<id>/edit/`

Ensure each teacher’s user account uses role **Teacher** so section restrictions apply correctly.

### Subjects — `/subjects/`

Maintain the **course catalog** (codes, names). Add, edit, or retire subjects as the curriculum changes.

### Sections (classes) — `/sections/`

**Create:** `/sections/add/` — assign **subject**, **teacher**, **school year**, **period**, optional **room** and **homeroom label**, **max students**, and section **name** as your school names classes.

**Enroll students:** Section detail → **Enroll** (`/sections/<id>/enroll/`). Add or remove enrollments carefully; grade and attendance data are tied to enrollments.

**Roster CSV:** `/sections/<id>/roster.csv`

**Shortcut:** **New class** in the header (when shown) jumps to section creation.

### Academic configuration

| Area | Typical path | Purpose |
|------|----------------|---------|
| Terms | `/academic/terms/` | Fall/Spring windows; assignments may reference a term |
| Assessment types | `/academic/assessment-types/` | Labels like Homework, Quiz, Project |
| Calendar | `/academic/calendar/` | School events with audience: staff, students, or everyone |
| Group types | `/academic/group-types/` | Club, Sports, Advisory, etc. |
| Groups | `/academic/groups/` | Rosters of students per group for a year |

### Announcements — `/announcements/`

Create posts with rich text. Control **staff visibility**, **pin** important items, optional **expiry**, and **visible to students** when students should see the post on the portal.

### Discipline (incidents) — `/incidents/`

Create **incidents** linked to a **student** and optionally a **related section**. Track categories, severity, narrative, and **resolved** status. The dashboard can surface **open** counts for follow-up.

### Set another user’s password

Use **`/users/<user_pk>/set-password/`** for staff/student users per your policy. The view prevents unsafe escalation against superuser accounts — follow local IT rules.

### Django admin — `/admin/`

Power users with **`is_staff`** and permissions can edit raw models. Day-to-day work should stay in the Tailwind **school** UI; use `/admin/` for bulk fixes or rare data repair.

---

## Analytics (administrators only)

**URL:** **`/analytics/`**  
Non-administrators receive **404** — access is enforced in code.

![Analytics dashboard (conceptual)](images/fig-07-analytics-dashboard.svg)

**Steps:**

1. Sign in as an **administrator** (or superuser).
2. Open **Analytics** from the navigation (if present) or browse to `/analytics/`.
3. Choose **term**, **subject**, and adjust **threshold** sliders (e.g. passing grade, honor roll) as needed.
4. Review **grade distributions**, **gender breakdown**, **section performance**, **at-risk** and **honor** lists, **attendance** summaries, and **incident** summaries (exact widgets match the live deployment).
5. To download data, append **`?export=csv`** to the analytics URL **including your current filter query string** so the export matches what you see on screen.

---

## Appendix: quick URL reference

| Path | Who | Purpose |
|------|-----|---------|
| `/login/` | All | Sign in |
| `/logout/` | All | Sign out (POST) |
| `/` | Staff | Dashboard |
| `/my/` | Student | Portal home |
| `/my/schedule/` | Student | Schedule |
| `/my/transcript/` | Student | Transcript-style grades |
| `/my/class/<enrollment_id>/` | Student | One class detail |
| `/my/grades/<grade_id>/respond/` | Student | POST accept/reject (form on portal) |
| `/schedule/` | Staff | Teacher schedule |
| `/sections/` | Staff | Section list |
| `/sections/<id>/attendance/` | Staff | Attendance grid |
| `/sections/<id>/assignments/` | Staff | Assignments |
| `/assignments/<id>/grades/` | Staff | Grade sheet + publish + Excel |
| `/students/` | Admin-focused | Students |
| `/teachers/` | Admin-focused | Teachers |
| `/subjects/` | Staff | Subjects |
| `/academic/terms/` | Staff | Terms |
| `/announcements/` | Staff | Announcements |
| `/incidents/` | Staff | Discipline |
| `/analytics/` | Admin only | Analytics |
| `/admin/` | Staff (permissions) | Django admin |

Full routing lives in `school/urls.py` and `analytics/urls.py`.

---

## Appendix: demo accounts (development)

When **`python manage.py seed_school`** has been run on a **development** database, typical accounts include:

| Username | Password | Role |
|----------|----------|------|
| `admin` | `admin123` | Superuser / administrator |
| `mgarcia` | `teacher123` | Teacher |
| `jchen` | `teacher123` | Teacher |
| `jlee` | `student123` | Student portal (if created) |

**Never use default passwords in production.** Change all credentials before go-live.

Optional demo helper for the student portal:

```bash
python manage.py ensure_student_portal_demo
```

(Links sample published grades for the demo student when available.)

---

## Appendix: troubleshooting

| Problem | What to try |
|---------|-------------|
| Student lands on staff UI or vice versa | Role on the **User** must be **Student** vs **Teacher**/**Administrator**; students need portal link on **Student** record. |
| Student sees no grade | Assignment may be **unpublished**; or no points entered yet. |
| Teacher cannot see a section | Teacher must be the **assigned teacher** on that section. |
| Analytics 404 | Only **administrators** (and superusers) may access `/analytics/`. |
| Styles look broken | After CSS changes, ops runs **`python manage.py tailwind build`**. |
| Session / database errors | Server operator runs **`python manage.py migrate`**. |
| CSRF or 403 on login in production | Check HTTPS, `DJANGO_CSRF_TRUSTED_ORIGINS`, and `ALLOWED_HOSTS`. |

For deeper technical detail, see **SYSTEM_GUIDE.md** §24 (Troubleshooting) and the rest of that document.

---

*End of user manual. Figures are illustrative; refer to the live system for exact labels and layout.*
