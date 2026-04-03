# Changelog

All notable changes to this project are grouped below by delivery milestone.  
Git history in this repository uses a small number of commits; each milestone lists what it contains so you can match work to features.

## Milestone 1 — Core SIS

- Django project with `config`, custom `school.User` (admin / teacher), Tailwind via `django-tailwind` theme app.
- Models: `Student`, `TeacherProfile`, `Subject`, `ClassSection`, `Enrollment`, `Assignment`, `Grade`, `AttendanceRecord`.
- Staff UI: dashboard, roster, classes, subjects, attendance, assignment grade grid, Django admin.
- Demo data: `python manage.py seed_school`.

## Milestone 2 — Exports and account security

- Staff password change (`/account/password/`).
- CSV exports: full student list, section roster, assignment gradebook.
- Enrollment POST shows validation errors on the section page.

## Milestone 3 — Academic operations and analytics

- `AcademicTerm`, assignment categories and optional term on assignments.
- `Announcement` and `DisciplineRecord`; terms, news, incidents UI.
- Admin transcript view; dashboard charts, 7-day attendance snapshot, at-risk list per section (with term filter).

## Milestone 4 — Student portal and teacher evaluation

- `User.Role.STUDENT`, optional `Student.user` link for portal login; admin “Student portal” setup on student profile.
- Student routes: `/my/`, `/my/transcript/`, `/my/class/<enrollment>/` (grades, pending publication, attendance).
- `Assignment.grades_published` and `Announcement.visible_to_students`; teachers evaluate via grade grid with UI guidance.

Migration `0003_student_portal_and_grade_visibility` adds portal-related fields and extends `User.role` choices.

## Milestone 5 — Calendar, schedule, attendance shortcuts, assignment files

- `SchoolCalendarEvent` with audience (staff / students / everyone); admin UI under **Academic → Calendar**; events surface on staff and student dashboards when in range.
- **Schedule** nav: staff `/schedule/` and student `/my/schedule/` (sections sorted by period).
- Attendance: **Mark all present / absent / tardy** for the selected date.
- `Assignment.handout` optional file upload; `MEDIA_URL` / `MEDIA_ROOT` and dev media serving; student class page **Materials** download link.
- **Edit assignment** (`/assignments/<id>/edit/`); grade grid **Grades published** checkbox saved with the same form as scores.

Migration `0004_calendar_handout_schedule` adds the above.

## Milestone 6 — Formal configuration and quality

- Environment-based settings via `.env` ([python-dotenv](https://pypi.org/project/python-dotenv/)): `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, and optional production TLS / proxy flags.
- `SECRET_KEY` is required when `DEBUG` is off; deployment `check --deploy` passes when variables are set correctly.
- `STATIC_ROOT`, `DEFAULT_AUTO_FIELD`, structured logging, and production security defaults (HSTS, secure cookies, SSL redirect) when not in debug mode.
- `.env.example` documents variables; `.gitignore` allows committing `.env.example` while keeping `.env` private.
- `README.md` with setup, Tailwind, tests, and deployment checklist.
- Automated tests for login, dashboard redirect, and announcement visibility rules for students.

## Milestone 7 — Public-facing UI polish

- Login page: centered layout, school branding (monogram), clearer production copy, field-level errors, and office contact guidance.
- Site footer: institutional wording only (no framework names); default document title uses “Student Information System.”
- Student portal setup copy avoids developer jargon; theme package placeholder template no longer shows informal stack marketing.

## Milestone 8 — UI shell and consistency

- Light, conventional header (white bar, teal “RH” mark, readable nav) instead of heavy dark chrome; log out labeled clearly.
- Login: single centered card on a soft gradient, calmer typography, no shouty button styling; slim institutional footer.
- Teal accent used consistently (templates + form focus rings); dashboard and student portal home use clearer page titles and rounded cards.

## Milestone 9 — Admin analytics and password support

- `Student.gender` (female or male only) for demographic reporting; included on student forms and Django admin.
- **`analytics`** app (`/analytics/`): grade × gender table, per-subject pass rates (course average vs. threshold), and count of students passing **all** selected subjects; filters for threshold % and subject checkboxes (administrators only).
- **Reset password** (administrators): `/users/<id>/set-password/` with links from student (portal) and teacher profiles; sets Django password when someone forgets credentials.

Migration `0005_student_gender_analytics_support` adds `gender`.

## Milestone 10 — Advanced analytics

- Term filter for grade-based metrics; separate honor-roll threshold and attendance lookback (days).
- KPI strip: school mean overall %, attendance rate, open incidents; overall grade distribution chart; incidents by grade.
- Mean course % by subject; class-section table with pass rate, mean %, links to sections; at-risk and honor lists with student links.
- CSV export includes summary, subject pass rates, section rows, at-risk and honor lists.

## Milestone 11 — Admin-only student and teacher creation with passwords

- **Add student** (administrators only): roster fields plus required portal username and matching passwords; creates the linked `User` in one step.
- **Add teacher** (administrators only, unchanged access): password and confirmation fields; passwords must match before the account is created.
- **Student portal setup** page explains it is for legacy students or after portal removal; new students get credentials when added.

## Milestone 12 — Student group types and groups

- **`StudentGroupType`**: named categories (e.g. Club, Sports team, Advisory, Intervention) with optional description and sort order.
- **`StudentGroup`**: named cohort per school year and type, many-to-many students, optional notes; unique on type + year + name.
- Staff UI under **Academic** (admin nav: **Groups**, **Group types** at `/academic/groups/` and `/academic/group-types/`); Django admin with `filter_horizontal` for members.
- Student profile shows linked groups; `seed_school` creates default types and a demo “Coding Club” with sample members.

Migration `0006_student_groups`.

## Milestone 14 — Teacher attendance, chronic absence, assessment types, homeroom sections

- **`AssessmentType`** model (admin-managed list): teachers choose a type for every graded item; defaults seeded from former categories (Assignment, Quiz, Final exam, Project, Participation). CRUD under **Academic → Assess types**.
- **`Assignment.assessment_type`** replaces the fixed `category` enum; gradebook and **student portal** group results by type (assignments vs quizzes vs finals, etc.).
- **`ClassSection.homeroom_section`**: optional label such as **9A**, **9B**, **10C** on section forms, schedules, and class pages.
- **Attendance**: each save records **`recorded_by`** (the signed-in teacher). **Admin dashboard** lists students with **4+ absences in the last 30 days** (across all classes). Teachers already take attendance only for their own sections.
- **`school.forms` package**: form classes split into `auth_forms`, `student_forms`, `curriculum_forms`, and `operations_forms` with shared `common` helpers; `from school.forms import …` unchanged.

Migration `0007_assessment_types_attendance`.

## Milestone 13 — Modular views, analytics layers, CI

- **`school.views` package**: views grouped by concern (`auth`, `portal`, `sections`, `assignments`, `academic_admin`, `communications`, …) with shared `mixins` and `access` helpers; `school.views` remains the stable import surface for URLconf.
- **`analytics`**: `parameters` (GET parsing), `csv_export` (CSV response), `services` (aggregations); thin `views` orchestration.
- **GitHub Actions**: install deps, **`migrate --noinput`**, `check`, then `test school analytics`.
- Theme preview template aligned with production wording; student add / portal setup copy clarifies admin-only portal credentials.
