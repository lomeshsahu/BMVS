# Biometric Voting System — Workspace Analysis & Project Overview

> **Audit Scope:** Full read-only inspection of `D:\Minor_Project\biometric-voting-system` (excluding `.git/`, `.venv/`, and `__pycache__/`). No existing files were modified during this pass.

---

## 1. What the Project Does (5 Lines)

1. A Flask + MySQL web-based electronic voting system where voters register without passwords using their Voter ID, statutory age validation, and a facial photograph.
2. Enforces 1:N facial biometric deduplication (`DeepFace` + `VGG-Face` + `MTCNN`) during registration so one individual cannot enroll multiple voter accounts.
3. Authenticates voters at login via a mandatory server-issued challenge nonce and client-side eye-blink liveness detection paired with server-side anti-replay MSE and face-matching checks.
4. Separates voter participation (`voting_status`) from anonymous vote storage (`ballots`) with row-level database locking (`with_for_update()`) to enforce single-vote limits while preserving ballot secrecy.
5. Provides an admin portal to manage elections, verify candidate statutory age (25+), toggle voter status, and tally results from anonymous ballots.

---

## 2. Folder Structure (with One-Line Purpose per File)

*(Excludes `.git/`, `.venv/`, and `__pycache__/`)*

### Root Directory
* `.env` — Local environment variables containing active MySQL host, port, user, password, and database name.
* `.env.example` — Sanitized environment variable template with placeholder values for setup.
* `.gitignore` — Git exclusion rules for secrets, `.venv/`, biometric images, SQL dumps, `.bak*` backups, and `scratch/`.
* `config.py` — Loads `.env` via `python-dotenv` and exposes `DB_CONFIG` dictionary for MySQL connection.
* `create_demo_admin.py` — Utility script that resets the `password_hash` of existing `ADMIN01` to `"admin123"`.
* `create_demo_voter.py` — Utility script that seeds a demo verified voter (`VOTER001`) and an active `BiometricCredential` record.
* `Procfile` — PaaS production entrypoint launching `gunicorn` with 1 worker, 4 threads, and a 120-second timeout on `run:app`.
* `README.md` — Project documentation covering architecture, 7-table schema, setup, testing, and academic disclaimer.
* `requirements.txt` — Pinned Python dependency list (71 packages including Flask, SQLAlchemy, PyMySQL, DeepFace, TensorFlow, OpenCV, Gunicorn).
* `run.py` — Development entrypoint creating the Flask app and starting `app.run(debug=True)`.

### `app/` (Core Application)
* `app/__init__.py` — Flask application factory (`create_app`), SQLAlchemy/session setup, election status auto-updater, and all voter/admin/biometric routes (1,558 lines).
* `app/models.py` — SQLAlchemy ORM definitions for all 7 database tables (`admins`, `biometric_credentials`, `voting_status`, `ballots`, `voters`, `elections`, `candidates`).

### `app/services/` (Business & Biometric Logic)
* `app/services/eligibility_service.py` — Indian election statutory age validation (18+ voter qualifying dates under RP Act 1950; 25+ candidate scrutiny date under RP Act 1951 / Constitution Art. 84(b), 173(b)).
* `app/services/face_service.py` — Base64 decoding, face image storage, `DeepFace` (`VGG-Face` / `MTCNN`) 1:1 verification, multi-frame MSE anti-spoofing, and 1:N deduplication.
* `app/services/face_service.py.bak` — Early backup snapshot of `face_service.py` (121 lines).
* `app/services/face_service.py.bak2` — Intermediate backup snapshot of `face_service.py` (142 lines).
* `app/services/face_service.py.bak3` — Pre-deduplication backup snapshot of `face_service.py` (234 lines).

### `app/static/css/`
* `app/static/css/style.css` — Unified responsive CSS stylesheet for public, voter, biometric camera, and admin interfaces.

### `app/templates/` (18 Jinja2 HTML Templates)
* `app/templates/index.html` — Public landing page introducing the biometric voting system and navigation links.
* `app/templates/voter_register.html` — Voter registration form with client-side 18+ statutory age validation.
* `app/templates/voter_login.html` — Voter ID entry screen initiating the mandatory biometric verification flow.
* `app/templates/face_registration.html` — Webcam capture UI for enrolling a voter's face image with 1:N duplicate feedback.
* `app/templates/face_verification.html` — Webcam liveness UI implementing a client-side eye-blink state machine and challenge submission.
* `app/templates/voter_dashboard.html` — Authenticated voter portal showing active election, candidates, biometric status, and vote status.
* `app/templates/voter_profile.html` — Displays registered voter details and active `BiometricCredential` status.
* `app/templates/cast_vote.html` — Ballot selection page listing candidates for the active election.
* `app/templates/vote_success.html` — Confirmation screen displayed after atomic ballot submission.
* `app/templates/admin_login.html` — Administrator username/password login form.
* `app/templates/admin_dashboard.html` — Admin control panel linking to elections, candidates, voters, results, and profile.
* `app/templates/admin_profile.html` — Admin account page for updating username and changing password.
* `app/templates/admin_elections.html` — Admin interface to create elections, view schedules, and toggle election statuses.
* `app/templates/edit_election.html` — Form for editing an existing election's name, description, and start/end dates.
* `app/templates/admin_candidates.html` — Admin interface to add/list candidates with client-side 25+ age scrutiny validation.
* `app/templates/edit_candidate.html` — Form for editing candidate details with client-side 25+ age scrutiny validation.
* `app/templates/admin_results.html` — Election results dashboard computing vote counts, percentages, and winner from `ballots`.
* `app/templates/admin_voters.html` — Admin voter registry table with block/unblock toggle controls.

### `database/` (Local SQL Backups — Ignored by Git)
* `database/backup_v1_pre_migration_20260924.sql` — Pre-migration SQL dump from Version 1 schema.
* `database/backup_v2_pre_step5_cleanup_20261004.sql` — Pre-cleanup Version 2 SQL dump.
* `database/backup_v2_post_step5_final_20261005.sql` — Post-cleanup Version 2 SQL dump containing sample admin/voter/election records.
* `database/Dump20260903.sql` — Early MySQL Workbench export from September 2026.

### `face_data/` (Biometric Storage)
* `face_data/.gitkeep` — Empty directory placeholder tracked by Git so `face_data/` exists on clone.
* `face_data/V01.jpg`, `V02.jpg`, `V03.jpg`, `V05.jpg` — Enrolled voter reference photographs (ignored by Git).

### `tests/` (Automated Test Suites)
* `tests/test_age_eligibility.py` — Unit/integration tests for 18+ voter and 25+ candidate age rules including leap-year Feb 29 edge cases.
* `tests/test_biometric_login.py` — Integration tests for voter ID lookup, admin login, challenge-response liveness, replay rejection, and double-voting.
* `tests/test_duplicate_prevention.py` — Integration tests for 1:N biometric deduplication, non-face rejection, and varied-lighting match detection.
* `tests/test_biometric_login.py.bak`, `.bak2`, `.bak3` — Historical backup snapshots of `test_biometric_login.py`.

### `scratch/` (29 Development/Audit Scripts — Ignored by Git)
* `scratch/audit_comprehensive_tests.py`, `audit_db_state.py`, `audit_routes.py`, `check_app_init.py`, `check_backup_contents.py`, `check_buttons_css.py`, `check_dbs.py`, `check_endpoints.py`, `check_static.py`, `check_templates.py`, `create_post_step5_backup.py`, `create_pre_step5_backup.py`, `final_readonly_verification.py`, `find_css.py`, `find_legacy_refs.py`, `inspect_app_code.py`, `inspect_voters.py`, `restore_bio_vs.py`, `restore_v2_backup.py`, `step4_cleanup.py`, `step5_deep_diagnose.py`, `step5_diagnose.py`, `step5_execute.py`, `step5_final_verification.py`, `step5_restore_data.py`, `test_retake_ui.py`, `test_state_machine.py`, `test_step4_refactoring.py`, `update_admin_templates.py` — Temporary migration, DB backup/restore, UI audit, and verification scripts created during development.

---

## 3. Database Tables & Columns (as Defined in `app/models.py`)

**Yes — there are exactly 7 tables** defined in `app/models.py`:

1. **`admins`**
   * `admin_id` (`Integer`, PK, autoincrement)
   * `username` (`String(50)`, unique, not null)
   * `password_hash` (`String(255)`, not null)
   * `full_name` (`String(100)`, nullable)
   * `email` (`String(100)`, nullable)
   * `created_at` (`DateTime`, default `datetime.utcnow`)
   * `status` (`Enum("ACTIVE", "INACTIVE")`, default `"ACTIVE"`)

2. **`voters`**
   * `voter_id` (`Integer`, PK, autoincrement)
   * `voter_number` (`String(50)`, unique, not null)
   * `full_name` (`String(100)`, not null)
   * `date_of_birth` (`Date`, nullable)
   * `gender` (`String(20)`, nullable)
   * `mobile` (`String(15)`, nullable)
   * `address` (`String(255)`, nullable)
   * `status` (`Enum("PENDING", "VERIFIED", "BLOCKED")`, default `"PENDING"`)
   * `created_at` (`DateTime`, default `datetime.utcnow`)

3. **`biometric_credentials`**
   * `biometric_id` (`Integer`, PK, autoincrement)
   * `voter_id` (`Integer`, FK -> `voters.voter_id`, not null)
   * `biometric_type` (`Enum("FACE", "FINGERPRINT")`, not null)
   * `biometric_data` (`Text`, not null — stores relative path e.g. `face_data/<voter_number>.jpg`)
   * `registered_at` (`DateTime`, default `datetime.utcnow`)
   * `status` (`Enum("ACTIVE", "INACTIVE")`, default `"ACTIVE"`)

4. **`elections`**
   * `election_id` (`Integer`, PK, autoincrement)
   * `election_name` (`String(150)`, not null)
   * `description` (`Text`, nullable)
   * `start_date` (`DateTime`, not null)
   * `end_date` (`DateTime`, not null)
   * `status` (`Enum("UPCOMING", "ACTIVE", "COMPLETED")`, default `"UPCOMING"`)
   * `created_at` (`DateTime`, default `datetime.utcnow`)

5. **`candidates`**
   * `candidate_id` (`Integer`, PK, autoincrement)
   * `election_id` (`Integer`, FK -> `elections.election_id`, not null)
   * `candidate_name` (`String(100)`, not null)
   * `party_name` (`String(100)`, nullable)
   * `symbol` (`String(255)`, nullable)
   * `description` (`Text`, nullable)
   * `created_at` (`DateTime`, default `datetime.utcnow`)

6. **`voting_status`**
   * `status_id` (`Integer`, PK, autoincrement)
   * `voter_id` (`Integer`, FK -> `voters.voter_id`, not null)
   * `election_id` (`Integer`, FK -> `elections.election_id`, not null)
   * `has_voted` (`Boolean`, default `False`, not null)
   * `voted_at` (`DateTime`, nullable)
   * *Constraint:* `UniqueConstraint("voter_id", "election_id", name="uq_voter_election")`

7. **`ballots`**
   * `ballot_id` (`BigInteger`, PK, autoincrement)
   * `election_id` (`Integer`, FK -> `elections.election_id`, not null)
   * `candidate_id` (`Integer`, FK -> `candidates.candidate_id`, not null)
   * `ballot_token` (`String(128)`, unique, not null)
   * `cast_at` (`DateTime`, default `datetime.utcnow`)

**Does `ballots` contain any voter reference?**  
**No.** The `Ballot` model has only `ballot_id`, `election_id`, `candidate_id`, `ballot_token`, and `cast_at`. There is no `voter_id` column or foreign key to `voters` or `voting_status`.

---

## 4. All Routes (`app/__init__.py`)

| URL | Methods | Auth Required | Purpose |
|---|---|---|---|
| `/` | `GET` | None (Public) | Renders landing page (`index.html`). |
| `/voter-login/check` | `POST` | None (Public) | Validates Voter ID, checks not `BLOCKED`, sets `pending_voter_*` session, returns redirect to `/face-verification`. |
| `/voter-login/verify` | `POST` | None (Public) | Deprecated single-image endpoint; always returns `400` and redirects to `/face-verification`. |
| `/voter-login` | `GET`, `POST` | None (Public) | Renders voter login page; `POST` checks Voter ID (or delegates image payloads to deprecated check) and sets pending session. |
| `/voter-logout` | `GET` | None | Clears `session` and redirects to `/voter-login`. |
| `/voter-register` | `GET`, `POST` | None (Public) | Registers a new voter with 18+ statutory age check, optional 1:N face check, creates `Voter` + `BiometricCredential`, sets voter session. |
| `/voter-dashboard` | `GET` | Voter (`session["voter_id"]`, `role=="VOTER"`) | Updates election statuses, shows active election, candidates, and whether voter has voted. |
| `/voter-profile` | `GET` | Voter (`session["voter_id"]`, `role=="VOTER"`) | Displays voter profile and `BiometricCredential` status. |
| `/face-registration` | `GET`, `POST` | Voter (`voter_id` or `pending_voter_id`) | Captures face image, runs `check_duplicate_face` (1:N), saves `face_data/<voter_number>.jpg`, sets `BiometricCredential` `ACTIVE` and voter `VERIFIED`. |
| `/face-verification` | `GET` | Voter (`voter_id` or `pending_voter_id`) | Issues a fresh `liveness_challenge` token in session and renders `face_verification.html`. |
| `/face-verification/challenge` | `GET`, `POST` | Voter (`voter_id` or `pending_voter_id`) | Issues and returns a fresh JSON `challenge_token` stored in `session["liveness_challenge"]`. |
| `/face-verification/check` | `POST` | Voter (`voter_id` or `pending_voter_id`) | Validates challenge token + 90s TTL, verifies multi-frame liveness & DeepFace match, upgrades session to authenticated `VOTER`. |
| `/cast-vote` | `GET` | Voter (`role=="VOTER"` + active `FACE` credential) | Verifies active election and that voter has not voted in `voting_status`, then renders `cast_vote.html`. |
| `/submit-vote` | `POST` | Voter (`role=="VOTER"` + active `FACE` credential) | Atomically inserts anonymous `Ballot` and marks `VotingStatus.has_voted = True` under a row lock. |
| `/admin-login` | `GET`, `POST` | None (Public) | Authenticates `Admin` (`status=="ACTIVE"`) via `check_password_hash` and sets `session["admin_id"]`, `role="ADMIN"`. |
| `/admin-logout` | `GET` | None | Clears `session` and redirects to `/admin-login`. |
| `/admin-dashboard` | `GET` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Renders admin dashboard (`admin_dashboard.html`). |
| `/admin-profile` | `GET`, `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Updates admin username or changes salted password hash (min 6 chars). |
| `/admin/elections` | `GET`, `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Lists elections and creates new `UPCOMING` elections (`end_date > start_date`). |
| `/admin/elections/<int:election_id>/status` | `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Updates election status (`UPCOMING`, `ACTIVE`, `COMPLETED`), enforcing only one `ACTIVE` election at a time. |
| `/admin/elections/<int:election_id>/edit` | `GET`, `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Edits election metadata and start/end datetimes. |
| `/admin/elections/<int:election_id>/delete` | `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Deletes election + its candidates/voting statuses only if `Ballot` count is `0`. |
| `/admin/candidates` | `GET`, `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Lists candidates/elections; `POST` validates candidate 25+ age on scrutiny date and adds `Candidate`. |
| `/admin/candidates/<int:candidate_id>/edit` | `GET`, `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Updates candidate details (re-validating 25+ age if `date_of_birth` is provided). |
| `/admin/candidates/<int:candidate_id>/delete` | `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Deletes candidate only if `Ballot` count for that candidate is `0`. |
| `/admin/results` | `GET` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Counts votes per candidate directly from `ballots`, calculates percentages, and determines winner. |
| `/admin/voters` | `GET` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Lists all voters ordered by `created_at` descending. |
| `/admin/voters/<int:voter_id>/toggle-status` | `POST` | Admin (`session["admin_id"]`, `role=="ADMIN"`) | Toggles voter status between `BLOCKED` and `VERIFIED`. |

---

## 5. Registration, 1:N Deduplication, Blink Liveness, and Login Flow

### Registration & Age Eligibility
* **Route:** `/voter-register` -> calls `get_voter_qualifying_date()` and `validate_voter_eligibility(date_of_birth, qualifying_date)` in `app/services/eligibility_service.py`.
* **Rules:** `VOTER_MIN_AGE_YEARS = 18` evaluated on statutory qualifying date (Jan 1 of election/current year by default, or explicit `voter_qualifying_date`). Voter number must match `^[A-Z0-9_-]{3,30}$`.
* **Initial State:** If no `image` is posted with `/voter-register`, creates `Voter(status="PENDING")` and `BiometricCredential(status="INACTIVE")`, then redirects to `/face-registration`.

### 1:N Biometric Deduplication (`check_duplicate_face` in `app/services/face_service.py`)
* **Triggered by:** `/voter-register` (when `image` is provided) and `/face-registration` (`POST`).
* **Temp File:** `create_temporary_face_path()` + `save_image_to_path()` writes a temporary JPEG in `face_data/` and removes it in a `finally` block.
* **Face Presence & Uniqueness:** `DeepFace.extract_faces(img_path=..., detector_backend="mtcnn", enforce_detection=True)`. Rejects `0` faces (`NO_FACE`) or `> 1` faces (`MULTIPLE_FACES`).
* **1:N Comparison:** Iterates over all `BiometricCredential` records where `biometric_type == "FACE"` and `status == "ACTIVE"` (excluding `exclude_voter_id` on `/face-registration` and skipping `BLOCKED` voters).
* **Model & Threshold:** `DeepFace.verify(model_name="VGG-Face", detector_backend="mtcnn", distance_metric="cosine", enforce_detection=False)` with benchmark threshold `THRESHOLD = 0.68`. A match (`verified == True` or `distance <= threshold`) returns HTTP `409` (`duplicate: True`) and blocks registration.
* **Persistence:** If unique, `save_face_image()` writes `face_data/<voter_number>.jpg` (with `os.path.abspath` path-traversal check) and activates `BiometricCredential(status="ACTIVE")` and `Voter(status="VERIFIED")`.

### Blink Liveness & Login Flow
1. **Voter ID Check:** `/voter-login` or `/voter-login/check` looks up voter via `get_voter_by_identifier()`, rejects `BLOCKED` voters (`403`), clears session, and sets `session["pending_voter_id"]`.
2. **Challenge Issuance:** `/face-verification` and `/face-verification/challenge` generate `challenge_token = uuid.uuid4().hex` and store `{"token": challenge_token, "issued_at": timestamp}` in `session["liveness_challenge"]`.
3. **Client-Side Blink State Machine (`app/templates/face_verification.html`):**
   * Polls webcam every `80ms` on a `160x120` canvas cropped to eye region `(40, 35, 80, 30)`.
   * Computes pixel luminance (`0.299R + 0.587G + 0.114B`) and horizontal luminance `edgeVariance`, updating `baselineLuminance = 0.85 * baseline + 0.15 * current`.
   * `WAIT_OPEN`: requires `edgeVariance > 6.0` for `consecutiveOpenFrames >= 3` -> captures `frameOpenData`.
   * `LOOKING_FOR_BLINK`: triggers when `edgeVariance < 5.2` OR `currentLuminance < baselineLuminance * 0.92` (`consecutiveClosedFrames >= 1`) -> captures `frameClosedData`.
   * `EYES_CLOSED`: triggers when `edgeVariance > 6.0` -> submits `challenge_token`, `frame_open`, and `frame_closed` to `/face-verification/check`.
4. **Server-Side Verification (`/face-verification/check` & `verify_liveness_and_identity`):**
   * Checks `session["liveness_challenge"]` exists, TTL `<= 90` seconds, and `submitted_token == challenge["token"]`, then immediately pops `liveness_challenge` (single-use).
   * `decode_base64_image()` decodes both frames via OpenCV.
   * **Anti-Static Check:** Computes `mse_frames = np.mean((img_open - img_closed) ** 2)`. Rejects if `mse_frames < 0.02`.
   * **Anti-Replay Check:** Compares `img_open` against stored `face_data/<voter_number>.jpg`. Rejects if `mse_reg < 0.05`.
   * **1:1 Face Match:** `verify_face()` runs `DeepFace.verify(model_name="VGG-Face", detector_backend="mtcnn", distance_metric="cosine", enforce_detection=True)` (threshold `0.68`).
   * On success, clears session and sets `voter_id`, `voter_number`, `voter_name`, and `role = "VOTER"`.

---

## 6. Voting Flow & Double-Vote Protection

1. **Pre-Ballot Gate (`/cast-vote` GET):**
   * Requires `session["voter_id"]` and `session["role"] == "VOTER"`.
   * Confirms voter exists and `status != "BLOCKED"`.
   * Confirms an `ACTIVE` `BiometricCredential` of type `FACE` exists.
   * Calls `update_election_statuses()` and fetches the `ACTIVE` `Election`.
   * Queries `VotingStatus(voter_id, election_id)`; if `has_voted` is `True`, redirects to `/voter-dashboard` with a flash message.
2. **Atomic Ballot Submission (`/submit-vote` POST):**
   * Re-runs all session, status, biometric, active election, and candidate ownership checks.
   * Opens a nested transaction (`with db.session.begin_nested():`) and queries `VotingStatus` with a **row-level database lock** (`.with_for_update().first()`) to prevent concurrent race-condition double voting.
   * If `v_status and v_status.has_voted`, aborts and redirects to `/voter-dashboard`.
   * Generates `ballot_token = f"ballot_{uuid.uuid4().hex}"`.
   * Inserts `Ballot(election_id, candidate_id, ballot_token, cast_at)` — containing **no `voter_id`**.
   * Updates existing `VotingStatus` or inserts a new `VotingStatus(voter_id, election_id, has_voted=True, voted_at=datetime.utcnow())`.
   * Database schema also enforces `UniqueConstraint("voter_id", "election_id", name="uq_voter_election")` on `voting_status`.
   * Commits outer transaction (`db.session.commit()`) and renders `vote_success.html`.

---

## 7. Security Audit: Anything Unsafe to Publish on Public GitHub

| Item | Location | Details & Risk |
|---|---|---|
| **Local `.env` Credentials** | `.env` | Contains `DB_USER=root` and plaintext `DB_PASSWORD=<YOUR_MYSQL_PASSWORD>`. Must **never** be committed. |
| **Hardcoded Fallback `SECRET_KEY`** | `app/__init__.py:99` | `os.getenv("SECRET_KEY", "minor-project-secret-key")`. Anyone reading the public code could forge Flask session cookies if `SECRET_KEY` is not set in production. |
| **Hardcoded Default Admin Password** | `create_demo_admin.py:18`, `tests/test_biometric_login.py:72`, `scratch/test_step4_refactoring.py:56` | Hardcodes `"ADMIN01"` / `"admin123"`. Safe only as a local demo helper if clearly documented, but unsafe if left unchanged in any live deployment. |
| **Personal Name in Test Fallback** | `tests/test_biometric_login.py:47` | Contains fallback string `"Lomesh kumar"`. |
| **Biometric Images (`face_data/`)** | `face_data/V01.jpg`, `V02.jpg`, `V03.jpg`, `V05.jpg` | Real photographs of individuals. Must **never** be committed. |
| **SQL Dumps (`database/*.sql`)** | `database/*.sql` | Contains real voter names, dates of birth, mobile numbers, addresses, and admin password hashes. |
| **Personal Info in `scratch/`** | `scratch/step5_restore_data.py:54` | Contains hardcoded voter name, DOB, phone number (`8745123791`), and city (`RAIPUR`). |
| **Debug Mode Enabled** | `run.py:7` | `app.run(debug=True)` is hardcoded. Must not be used in production (exposes interactive Werkzeug debugger); `Procfile` correctly uses `gunicorn` instead. |

---

## 8. Files That Should NOT Be Pushed to GitHub & Ready-to-Use `.gitignore`

**Should NOT be pushed:**
* `.env`
* `.venv/` and `__pycache__/`
* `face_data/*.jpg` (keep only `face_data/.gitkeep`)
* `database/*.sql`
* `scratch/` (all 29 temporary scripts)
* Backup files: `app/services/face_service.py.bak*`, `tests/test_biometric_login.py.bak*`
* `PROJECT_OVERVIEW.md` (if intended only as a local audit report, or exclude if not part of public docs)

**Ready-to-use `.gitignore`** *(matches the existing `.gitignore` in the workspace, which already covers all of these exclusions)*:

```gitignore
# Python Virtual Environments & Packages
.venv/
venv/
env/
ENV/
build/
dist/
*.egg-info/

# Bytecode & Cache Files
__pycache__/
*.py[cod]
*$py.class
*.so
.pytest_cache/
.coverage
htmlcov/

# Environment Secrets & Credentials
.env
.env.*
!.env.example
*.pem
*.key
*.cert

# Biometric Data & Captured Facial Images
face_data/*
!face_data/.gitkeep
*.jpg
*.jpeg
*.png
!app/static/**/*.jpg
!app/static/**/*.png
!app/static/**/*.svg
!app/static/**/*.ico
!docs/screenshots/**/*.png
!docs/screenshots/**/*.jpg

# Deep Learning Weights & Local Cache
.deepface/
weights/
*.h5
*.tflite
*.onnx

# Database Backups, Local Dumps & SQLite Files
database/*.sql
*.sql.bak
*.db
*.sqlite
*.sqlite3

# Unnecessary Backup & Temporary Files
*.bak
*.bak*
*.old
*.old*
*.orig
*.tmp
*~
*.swp
*.swo

# Temporary Development & Migration Scratch Scripts
scratch/

# Logs & Runtime Artifacts
*.log
npm-debug.log*
yarn-debug.log*
yarn-error.log*

# IDE & OS Metadata
.vscode/
.idea/
*.sublime-project
*.sublime-workspace
.DS_Store
Thumbs.db
desktop.ini

# Large Project Documentation Binaries
BMVS.pdf
BMVS.pptx
BMVS_REPORT.pdf
MInor_Project_formatted.docx
*.docx
*.pptx
```

---

## 9. Missing Packages in `requirements.txt`

All directly imported libraries (`Flask`, `Flask-SQLAlchemy`, `SQLAlchemy`, `Werkzeug`, `python-dotenv`, `deepface`, `opencv-python`, `numpy`, `PyMySQL`, `gunicorn`, `mtcnn`, `tensorflow`, `tf_keras`, `keras`) are present in `requirements.txt`.

**Potential missing / deployment-critical packages:**
1. **`cryptography`** — **Missing.** Required by `PyMySQL` when connecting to MySQL 8.0+ servers using `caching_sha2_password` or `sha256_password` authentication. Without it, remote/cloud MySQL connections fail with `RuntimeError: 'cryptography' package is required`.
2. **`opencv-python-headless`** *(alternative to `opencv-python`)* — `requirements.txt` specifies `opencv-python==5.0.0.93`, which requires system `libGL.so.1` / X11 libraries on Linux servers unless `opencv-python-headless` is used or `libgl1-mesa-glx` is installed at the OS level.

---

## 10. Differences Between `README.md` and the Actual Code

1. **Database Table Creation Gap:** `README.md` instructs users to create an empty `biometric_voting` database and immediately run `python create_demo_admin.py`. However, **neither `app/__init__.py`, `create_demo_admin.py`, nor `create_demo_voter.py` calls `db.create_all()`**, and no `schema.sql` is tracked in Git (since `database/*.sql` is ignored). On a fresh database, `create_demo_admin.py` will fail with a missing table error.
2. **Unused `.env` Variables Documented:** `README.md` (and `.env.example`) documents `FLASK_ENV`, `FLASK_DEBUG`, `DEFAULT_ADMIN_USERNAME`, and `DEFAULT_ADMIN_PASSWORD`, but none of these 4 variables are read by `config.py`, `run.py`, `app/__init__.py`, or `create_demo_admin.py`. (`run.py` hardcodes `debug=True`; `create_demo_admin.py` hardcodes `"ADMIN01"` and `"admin123"`.)
3. **Candidate `date_of_birth` Not Persisted:** `app/__init__.py` (lines 1334–1335, 1403–1404) checks `if hasattr(Candidate, "date_of_birth"):` and validates candidate age against `election`, **but `Candidate` in `app/models.py` has no `date_of_birth` column**. Candidate DOB is validated at submission time and discarded rather than stored.
4. **Repository Clone URL Mismatch:** `README.md` lists `https://github.com/lomeshsahu/biometric-voting-system.git`, whereas `git remote -v` currently points to `https://github.com/lomeshsahu/BMVS.git`.
5. **Docstring vs. Code Thresholds in `face_service.py`:** `verify_liveness_and_identity` docstring mentions `MSE >= 0.5` (static frame check) and `MSE >= 1.0` (replay check), while the actual implementation enforces `mse_frames < 0.02` and `mse_reg < 0.05`.
6. **Screenshots Section:** `README.md` includes "User Interfaces & Workflow" text rather than actual embedded image screenshots.

---

## Unanswered Questions

1. **Fresh Database Schema Initialization:** How should a new contributor or cloud deployment create the 7 MySQL tables on a blank database—should a sanitized `database/schema.sql` (DDL only, no `INSERT` statements) be added, or should `db.create_all()` be invoked in an initialization script?
2. **Candidate `date_of_birth` Column:** Is `candidates.date_of_birth` intentionally omitted from `app/models.py` (validation-only at nomination time), or is the column present in your local MySQL database without being reflected in `Candidate`?
3. **Target GitHub Repository Name:** Do you want to push to the existing `lomeshsahu/BMVS.git` remote (and optionally rename it), or create a new repository named `lomeshsahu/biometric-voting-system.git`?
4. **Cloud Deployment Headless OpenCV & MySQL Auth:** For your target hosting platform, do you plan to add `cryptography` to `requirements.txt` and use `opencv-python-headless` (or a Dockerfile installing `libgl1`)?
5. **Tracking `PROJECT_OVERVIEW.md`:** Should `PROJECT_OVERVIEW.md` be kept local only (added to `.gitignore` / deleted after review) or committed to GitHub?
