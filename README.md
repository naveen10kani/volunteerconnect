# VolunteerConnect – Live Shift Planner (Django, SRS 10)

Multi-role roster and live coordination portal. Roles: **Volunteer, Organizer, Zone lead, Administrator**.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # then export the variables (or set them in your shell)
export DEBUG=1 DEMO_MODE=1 DEMO_PASSWORD=pick-a-password
python manage.py makemigrations planner   # commit planner/migrations/ afterwards
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
python manage.py test planner             # 40+ checks incl. overlap, capacity, roles, CSRF, audit
```
Demo users (all share DEMO_PASSWORD): `organizer_maya`, `lead_north`, `lead_south`, `vol01`…`vol10`, `admin_demo`.

## Deploy on Render
**Live:** https://volunteerconnect-3t2p.onrender.com · **Repo:** https://github.com/naveen10kani/volunteerconnect

1. Push this folder to GitHub (include `planner/migrations/`).
2. Render → New → **Blueprint** → select the repo (`render.yaml`: free Python web service, `./build.sh` to build, `migrate + seed_demo` before `gunicorn`, health check on `/health/`).
3. No database is required: SQLite ships inside the build artifact and is re-migrated + re-seeded on **every boot**, so a freshly provisioned free instance always comes up with demo data. Set `DATABASE_URL` to a managed Postgres when you need durable data.
4. Demo logins use `DEMO_PASSWORD` (`volunteer-demo-2026`) and are listed on the login page while `DEMO_MODE=1`. Set `DEMO_MODE=0` for real use.

## UI highlights

* **Ambient aurora background** — a fixed, never-empty canvas behind every page: four slowly drifting
  colour blobs (iris / mint / coral / gold), a masked technical grid, a periodic light sweep, film grain,
  and a live particle constellation on a canvas that parallaxes with your pointer.
* **Glass surfaces** — panels, stat cards, shift cards, modals and inputs are translucent with
  `backdrop-filter` blur and a gradient hairline border, so the aurora reads through the whole UI.
  The top bar gets a rainbow hairline; every page heading sits in an aurora halo with an animated
  gradient title and an underline that draws in.
* **Command menu** — `Ctrl/⌘ + K` (or the search button) jumps to any page or action; type to search the board too.
* **Keyboard shortcuts** — `/` search, `t` theme, `?` help, `g` then `d/s/r/u/e/a` to move around.
* **Shift board toolbar** — live result count, sorting (soonest / most open seats / A–Z) and a list ⇄ grid toggle that remembers your choice.
* **Motion design** — an intro splash (once per tab), staggered card/stat/panel entrances, 3D card tilt with a glare that follows the pointer, magnetic buttons, a cursor spotlight on the hero, count-up stats, an animated fill ring, shimmering zone bars, flip-board vacancy tiles, seat pips, confetti on a confirmed sign-up, scroll progress, and cross-page fade transitions. All of it honours `prefers-reduced-motion`.
* **Live polling** — when another browser changes something you get a “seats changed live” toast, the unread badge pulses, and a stale banner appears if the server goes quiet.

## Design decisions (for viva)
* **Why Django?** ORM + migrations + constraints + auth/CSRF/session security built in; admin for free.
* **Live updates:** short polling of `/api/pulse/` (a version counter bumped on every accepted change). On change the page fetches an HTML partial and swaps it. Chosen over SSE/WebSockets because gunicorn sync/thread workers on Render's free tier hold SSE connections open. The navbar shows *Live · last update time* and flips to *Stale* plus a banner when the server is unreachable.
* **Simultaneous updates:** `services.sign_up` runs in a transaction, locks the shift row (`select_for_update`, row-level on PostgreSQL), re-checks skill, overlap and capacity inside the lock. Last seat → one *confirmed*, others *waitlisted*.
* **Idempotency:** repeat request returns `duplicate`; DB partial unique constraint `one_active_signup_per_shift` backs it up.
* **Mid-session capacity change:** latest signups move to the waitlist (nothing deleted); raising capacity promotes the waitlist; every step is in `AuditLog`.
* **Who can change what:** volunteers sign up/withdraw only for themselves; zone leads manage shifts in their zone; organizers/admins manage everything. All checks are server-side.
* **Audit:** `AuditLog` stores actor, time, action, old/new state, accepted/rejected.
* **Privacy:** synthetic data only; no Aadhaar, health, financial or address fields.

## Evidence checklist (CP-4/CP-5)
Open two browsers (organizer + volunteer), change capacity, sign up, withdraw → three timestamped changes appear in `/audit/`. Stop the server to show the Stale banner.
