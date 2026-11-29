# Biometric Voting System (BMVS)

> **MCA Minor Project**  
> A secure, web-based electronic voting system integrating facial biometric verification, challenge-response liveness detection, statutory age scrutiny, and privacy-separated anonymous ballot storage.

---

## Table of Contents
1. [Project Overview](#project-overview)
2. [Key Features](#key-features)
3. [Technology Stack](#technology-stack)
4. [System Architecture](#system-architecture)
5. [Database Schema (Seven Tables)](#database-schema-seven-tables)
6. [Installation & Setup](#installation--setup)
7. [Environment Variables](#environment-variables)
8. [Database Initialization](#database-initialization)
9. [Running the Application](#running-the-application)
10. [Running Automated Tests](#running-automated-tests)
11. [User Interfaces & Workflow](#user-interfaces--workflow)
12. [Project Limitations](#project-limitations)
13. [Future Enhancements](#future-enhancements)
14. [Academic Project Disclaimer](#academic-project-disclaimer)

---

## Project Overview

Traditional electronic and paper-based voting mechanisms often face vulnerabilities related to physical voter impersonation, fraudulent proxy voting, duplicate registrations, and administrative manipulation. The **Biometric Voting System (BMVS)** is an academic research prototype engineered to address these challenges by replacing passwords with **Voter ID + Facial Biometrics** and strictly decoupling voter identification from ballot casting to uphold the constitutional guarantee of ballot secrecy.

---

## Key Features

1. **Passwordless Voter Identification:**
   - Voters authenticate using their official Electoral Photo Identity Card (EPIC) / Voter ID number, eliminating password fatigue and credential theft.

2. **Multi-Frame Liveness Verification (Anti-Spoofing):**
   - Utilizes an active eye-blink challenge-response protocol.
   - Anti-static and anti-replay validation: Computes Mean Squared Error (MSE) differentials between open-eye and closed-eye frames to block static photographs, video screen replays, and cloned digital assets.

3. **1:N Biometric Deduplication:**
   - Evaluates prospective voter faces against all existing active registered biometric templates in the database using deep neural representations (`DeepFace` with `VGG-Face` model and `MTCNN` face detector, cosine distance threshold 0.68) to prevent one person from registering under multiple voter IDs.

4. **Constitutional Ballot Secrecy (Decoupled Data Architecture):**
   - Voter participation is recorded in `voting_status` (`voter_id`, `election_id`, `has_voted=True`), while cast votes are deposited into `ballots` (`election_id`, `candidate_id`, `ballot_token`) **without any voter identifier**, making it mathematically and structurally impossible to trace a cast vote back to a voter.

5. **Statutory Age Eligibility Scrutiny (Indian Election Law):**
   - **Voters:** Enforces statutory minimum 18 years of age evaluated against the statutory qualifying dates (1st January, 1st April, 1st July, 1st October) under Section 14(b) of the *Representation of the People Act, 1950* (amended 2021).
   - **Candidates:** Enforces statutory minimum 25 years of age on the official Date of Nomination Scrutiny under *Article 84(b) / 173(b) of the Constitution of India* read with Section 36(2)(a) of the *Representation of the People Act, 1951*.

6. **Comprehensive Election Administration Portal:**
   - Administrative login with salted password hashing (`werkzeug.security`).
   - Election scheduling with automatic status lifecycle transitions (`UPCOMING` -> `ACTIVE` -> `COMPLETED`).
   - Candidate nomination management with party symbols and agenda descriptions.
   - Real-time certified vote counting and winner computation.

7. **Double-Voting Prevention:**
   - Strict database-level unique constraints preventing a voter from casting more than one ballot in any single election.

---

## Technology Stack

| Layer | Technology / Library | Description |
|---|---|---|
| **Backend Framework** | Python 3.10+, Flask 3.1 | Core application server and HTTP request routing |
| **Database ORM** | Flask-SQLAlchemy 3.1, SQLAlchemy 2.0 | Declarative relational database mapping and connection management |
| **Relational Database** | MySQL 8.0+ / PyMySQL | Persistent storage for users, credentials, elections, and ballots |
| **Computer Vision** | OpenCV (`cv2`), NumPy | Real-time image decoding, resizing, and pixel difference analysis |
| **Deep Learning** | DeepFace 0.0.100, TensorFlow 2.x, Keras 3.x | MTCNN facial landmark detection & VGG-Face deep feature verification |
| **Production Server** | Gunicorn 26.0 | WSGI production HTTP server |
| **Frontend** | HTML5, CSS3 (Modern Dark Theme), Vanilla JS | Responsive client interface, HTML5 Canvas, MediaDevices Webcam API |
| **Testing** | `unittest` (Standard Library) | Automated test suites covering eligibility, biometrics, and security |

---

## System Architecture

```text
+--------------------------------------------------------------------------+
|                              Voter Client                                |
|  - HTML5 Camera Capture (getUserMedia)                                   |
|  - Eye-Blink Challenge Sequence & Canvas Base64 Serialization            |
+------------------------------------+-------------------------------------+
                                     |
                                     v HTTP POST (JSON / Multipart)
+--------------------------------------------------------------------------+
|                        Flask Application Server                          |
|                                                                          |
|  [ Authentication Layer ]                                                |
|    - Voter ID Lookup -> Verify Registration & Status                     |
|                                                                          |
|  [ Biometric & Anti-Spoofing Service ]                                   |
|    - decode_base64_image() via OpenCV                                    |
|    - MSE Differential Analysis (Anti-Static & Anti-Replay Check)         |
|    - DeepFace Verification (VGG-Face + MTCNN, Cosine Distance <= 0.68)   |
|                                                                          |
|  [ Election & Ballot Engine ]                                            |
|    - Double-Voting Gatekeeper (voting_status lookup)                     |
|    - Anonymous Ballot Token Generation (UUID4)                           |
+-------------------+----------------------------------+-------------------+
                    |                                  |
                    v                                  v
+------------------------------------+  +----------------------------------+
|           voting_status            |  |             ballots              |
|  - voter_id: 101                   |  |  - ballot_id: 5042               |
|  - election_id: 1                  |  |  - election_id: 1                |
|  - has_voted: True                 |  |  - candidate_id: 3               |
|  - voted_at: 2026-11-05 14:00      |  |  - ballot_token: "d9e8f7..."     |
|  (NO CANDIDATE REFERENCE)          |  |  (NO VOTER REFERENCE)            |
+------------------------------------+  +----------------------------------+
```

---

## Database Schema (Seven Tables)

The application utilizes a normalized MySQL relational schema comprising exactly seven tables:

1. **`admins`**:
   - `admin_id` (PK, INT, AUTO_INCREMENT)
   - `username` (VARCHAR(50), UNIQUE)
   - `password_hash` (VARCHAR(255))
   - `full_name`, `email`, `created_at`, `status` (`ACTIVE`/`INACTIVE`)

2. **`voters`**:
   - `voter_id` (PK, INT, AUTO_INCREMENT)
   - `voter_number` (VARCHAR(50), UNIQUE) — e.g. `V01`, `EPIC12345`
   - `full_name`, `date_of_birth`, `gender`, `mobile`, `address`
   - `status` (`PENDING`, `VERIFIED`, `BLOCKED`)
   - `created_at` (DATETIME)

3. **`biometric_credentials`**:
   - `biometric_id` (PK, INT, AUTO_INCREMENT)
   - `voter_id` (FK -> `voters.voter_id`)
   - `biometric_type` (`FACE`, `FINGERPRINT`)
   - `biometric_data` (TEXT) — Relative storage path (e.g. `face_data/V01.jpg`)
   - `registered_at`, `status` (`ACTIVE`/`INACTIVE`)

4. **`elections`**:
   - `election_id` (PK, INT, AUTO_INCREMENT)
   - `election_name` (VARCHAR(150))
   - `description` (TEXT)
   - `start_date` (DATETIME), `end_date` (DATETIME)
   - `status` (`UPCOMING`, `ACTIVE`, `COMPLETED`)
   - `created_at` (DATETIME)

5. **`candidates`**:
   - `candidate_id` (PK, INT, AUTO_INCREMENT)
   - `election_id` (FK -> `elections.election_id`)
   - `candidate_name` (VARCHAR(100))
   - `party_name`, `symbol`, `description`
   - `created_at` (DATETIME)

6. **`voting_status`** *(Voter Participation Tracking)*:
   - `status_id` (PK, INT, AUTO_INCREMENT)
   - `voter_id` (FK -> `voters.voter_id`)
   - `election_id` (FK -> `elections.election_id`)
   - `has_voted` (BOOLEAN, default `False`)
   - `voted_at` (DATETIME)
   - *Constraint:* `UNIQUE (voter_id, election_id)` — strictly enforces single vote per election.

7. **`ballots`** *(Anonymous Ballot Box)*:
   - `ballot_id` (PK, BIGINT, AUTO_INCREMENT)
   - `election_id` (FK -> `elections.election_id`)
   - `candidate_id` (FK -> `candidates.candidate_id`)
   - `ballot_token` (VARCHAR(128), UNIQUE) — Cryptographic receipt token
   - `cast_at` (DATETIME)
   - *Security Note:* Contains zero voter references to preserve constitutional ballot secrecy.

---

## Installation & Setup

### Prerequisites
- Python 3.10, 3.11, or 3.12
- MySQL Server 8.0+
- Modern Web Browser (Chrome, Edge, Firefox) with WebRTC camera permissions
- Git

### 1. Clone the Repository
```bash
git clone https://github.com/lomeshsahu/biometric-voting-system.git
cd biometric-voting-system
```

### 2. Create and Activate Virtual Environment
```bash
# On Linux / macOS:
python3 -m venv .venv
source .venv/bin/activate

# On Windows (PowerShell):
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

> **Note for Linux / Cloud Hosting:** If installing OpenCV on headless Linux systems, ensure system OpenGL and GLib libraries are installed:
> ```bash
> sudo apt-get update && sudo apt-get install -y libgl1-mesa-glx libglib2.0-0
> ```

---

## Environment Variables

Copy the provided `.env.example` template to `.env`:

```bash
cp .env.example .env
```

Open `.env` and configure your local or cloud database credentials:

```ini
# Flask Security
SECRET_KEY=generate_a_secure_random_key_here
FLASK_ENV=development
FLASK_DEBUG=1

# MySQL Database Settings
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=biometric_voting
```

---

## Database Initialization

Log into MySQL and create the database:

```sql
CREATE DATABASE biometric_voting CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Initialize tables and seed default demonstration credentials:

```bash
# Seed default administrator (ADMIN01 / admin123)
python create_demo_admin.py

# Optional: Seed demo voter profile
python create_demo_voter.py
```

---

## Running the Application

### Development Server
```bash
python run.py
```
Open your browser and navigate to: `http://127.0.0.1:5000`

### Production Server (WSGI)
```bash
gunicorn --bind 0.0.0.0:5000 --workers 1 --threads 4 --timeout 120 run:app
```

> **Important for Facial Verification in Production:** Web browsers restrict webcam access (`navigator.mediaDevices.getUserMedia`) to secure contexts (**`https://`** or `localhost`). When hosting on the cloud, ensure your deployment has an SSL/TLS certificate configured.

---

## Running Automated Tests

The project includes unit and integration test suites:

```bash
# 1. Statutory Age Eligibility Unit Tests (Indian Election Law)
python -m unittest tests/test_age_eligibility.py

# 2. End-to-End Biometric Verification & Login Tests
python -m unittest tests/test_biometric_login.py

# 3. 1:N Biometric Duplicate Prevention Tests
python -m unittest tests/test_duplicate_prevention.py

# 4. Run all suites together:
python -m unittest discover tests
```

---

## User Interfaces & Workflow

1. **Public Portal:** Landing page with system overview and navigation to voter and administrator portals.
2. **Voter Registration:** Form validating statutory age eligibility against electoral roll qualifying dates.
3. **Face Registration:** High-resolution biometric enrollment with 1:N deduplication against existing voter templates.
4. **Voter Authentication:** Voter ID entry followed by mandatory real-time blink-based liveness verification.
5. **Voter Dashboard:** Displays active elections, candidate cards with official symbols, and voting status.
6. **Anonymous Ballot Casting:** Single-ballot submission with real-time feedback and double-voting prevention.
7. **Admin Portal:** Election scheduling, candidate scrutiny, voter registry management, and certified results.

---

## Project Limitations

1. **Hardware & Lighting Dependency:** Facial recognition accuracy is dependent on ambient illumination, camera resolution, and unobstructed facial orientation.
2. **Model Weight Size & Cloud RAM Footprint:** `DeepFace` with `TensorFlow` and `VGG-Face` requires approximately 1 GB – 1.5 GB of RAM during model inference. Free-tier cloud hosts with strict 512 MB limits (e.g. Render Free) may experience Out-Of-Memory (OOM) termination.
3. **Storage Architecture:** In this prototype, enrolled facial images are stored on the local filesystem (`face_data/`). Production multi-server deployments require distributed object storage (such as AWS S3 or Google Cloud Storage).
4. **Single-Factor Biometrics:** Current implementation focuses on facial geometry and eye liveness; it does not currently integrate physical hardware fingerprint or iris scanners.

---

## Future Enhancements

- **Decentralized Ballot Ledger:** Integrating a permissioned blockchain (e.g. Hyperledger Fabric) to make recorded ballot tokens immutably verifiable.
- **Multimodal Biometrics:** Combining facial verification with optical fingerprint and voice biometrics for multi-factor biometric authentication.
- **Homomorphic Encryption:** Encrypting votes before storage so that tallies can be calculated without decrypting individual ballots.
- **Mobile PWA Support:** Native Progressive Web App wrapping with on-device biometric sensor access (Face ID / Android BiometricPrompt).

---

## Academic Project Disclaimer

> **ACADEMIC PROTOTYPE NOTICE:**  
> This software is an academic engineering prototype developed exclusively for Master of Computer Applications (MCA) Minor Project demonstration, academic evaluation, and research purposes. It is **not certified or licensed for conducting public, municipal, parliamentary, or official governmental elections**. The creators and contributors assume no liability for unauthorized or production electoral usage.

---

## License & Author

- **Author:** MCA Minor Project Team
- **Institution:** Department of Computer Applications
- **Repository:** [biometric-voting-system](https://github.com/lomeshsahu/biometric-voting-system)

