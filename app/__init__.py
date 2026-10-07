import os
import uuid
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify
)

from sqlalchemy.engine import URL

from config import DB_CONFIG

from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from datetime import datetime

from app.models import (
    db,
    Admin,
    Voter,
    BiometricCredential,
    Election,
    Candidate,
    VotingStatus,
    Ballot
)

from app.services.face_service import (
    save_face_image,
    verify_face,
    create_temporary_face_path,
    save_image_to_path,
    FACE_DATA_DIR
)


def update_election_statuses():
    """
    Automatically transitions upcoming elections to ACTIVE
    and active elections past their end date to COMPLETED.
    """
    now = datetime.now()
    elections = Election.query.all()
    changed = False

    for election in elections:
        if election.status == "COMPLETED":
            continue

        if now >= election.end_date:
            election.status = "COMPLETED"
            changed = True
        elif now >= election.start_date:
            if election.status == "UPCOMING":
                election.status = "ACTIVE"
                changed = True

    if changed:
        db.session.commit()


def create_app():

    app = Flask(__name__)

    # MySQL Database Configuration
    app.config["SQLALCHEMY_DATABASE_URI"] = URL.create(
        drivername="mysql+pymysql",
        username=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        database=DB_CONFIG["database"]
    )

    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Secret key for session and flash messages
    app.config["SECRET_KEY"] = "minor-project-secret-key"

    # Initialize Database
    db.init_app(app)

    # =========================================================================
    # PUBLIC ROUTES
    # =========================================================================

    @app.route("/")
    def home():
        return render_template("index.html")

    # =========================================================================
    # VOTER AUTHENTICATION (VERSION 2: Voter ID + Biometrics, NO Password)
    # =========================================================================

    def get_voter_by_identifier(identifier):
        """
        Locates a voter by voter_number (case-insensitive) or voter_id (numeric).
        Does NOT rely on legacy User model.
        """
        if not identifier:
            return None
        identifier_str = str(identifier).strip()

        # 1. Check voter_number
        voter = Voter.query.filter(Voter.voter_number.ilike(identifier_str)).first()
        if voter:
            return voter

        # 2. Check voter_id if numeric
        if identifier_str.isdigit():
            voter = Voter.query.get(int(identifier_str))
            if voter:
                return voter

        return None

    def is_voter_biometrically_verified(voter):
        """
        Determines whether a voter already has an active, valid biometric verification.
        Requires:
        1. voter status is VERIFIED (not BLOCKED, not PENDING)
        2. active BiometricCredential record of type FACE
        3. registered face image file exists on disk
        """
        if not voter or voter.status != "VERIFIED":
            return False

        bio_cred = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE"
        ).first()

        if not bio_cred or bio_cred.status != "ACTIVE":
            return False

        registered_image_path = os.path.join(FACE_DATA_DIR, f"{voter.voter_number}.jpg")
        return os.path.exists(registered_image_path)

    @app.route("/voter-login/check", methods=["POST"])
    def voter_login_check():
        """
        Step 1 of Voter Login:
        Validates Voter ID, verifies voter is not blocked,
        and checks whether voter is already biometrically verified or requires verification.
        """
        if request.is_json:
            voter_identifier = (request.get_json() or {}).get("voter_id")
        else:
            voter_identifier = request.form.get("voter_id")

        if not voter_identifier:
            return jsonify({
                "success": False,
                "message": "Please enter your Voter ID."
            }), 400

        voter = get_voter_by_identifier(voter_identifier)

        if not voter:
            return jsonify({
                "success": False,
                "message": "Voter not found. Please check your Voter ID."
            }), 404

        if voter.status == "BLOCKED":
            return jsonify({
                "success": False,
                "message": "Your voter account is blocked. Please contact election administration."
            }), 403

        # Branch based on biometric verification status
        if is_voter_biometrically_verified(voter):
            # Voter is already verified -> Establish voter session and route to dashboard
            session.clear()
            session["voter_id"] = voter.voter_id
            session["voter_number"] = voter.voter_number
            session["voter_name"] = voter.full_name
            session["role"] = "VOTER"

            return jsonify({
                "success": True,
                "already_verified": True,
                "voter_id": voter.voter_id,
                "voter_number": voter.voter_number,
                "voter_name": voter.full_name,
                "message": f"Welcome back, {voter.full_name}! Redirecting to dashboard...",
                "redirect_url": url_for("voter_dashboard")
            })
        else:
            # Biometric verification required -> Store temporary state ONLY (no voter_id session)
            session.clear()
            session["pending_voter_id"] = voter.voter_id
            session["pending_voter_number"] = voter.voter_number
            session["pending_voter_name"] = voter.full_name

            return jsonify({
                "success": True,
                "already_verified": False,
                "voter_id": voter.voter_id,
                "voter_number": voter.voter_number,
                "voter_name": voter.full_name,
                "message": "Biometric verification required. Redirecting to face verification...",
                "redirect_url": url_for("face_verification")
            })

    @app.route("/voter-login/verify", methods=["POST"])
    def voter_login_verify():
        """
        Step 2 of Voter Login:
        Captures live camera face image, runs DeepFace verification
        against registered face in biometric_credentials, and creates voter session.
        """
        if request.is_json:
            data = request.get_json() or {}
            voter_identifier = data.get("voter_id")
            image_data = data.get("image")
        else:
            voter_identifier = request.form.get("voter_id")
            image_data = request.form.get("image")

        if not voter_identifier:
            return jsonify({
                "success": False,
                "message": "Voter ID is required."
            }), 400

        if not image_data:
            return jsonify({
                "success": False,
                "message": "No face image received. Please allow camera access and capture your face."
            }), 400

        voter = get_voter_by_identifier(voter_identifier)

        if not voter:
            return jsonify({
                "success": False,
                "message": "Invalid Voter ID. Voter not found."
            }), 404

        if voter.status == "BLOCKED":
            return jsonify({
                "success": False,
                "message": "Your voter account is blocked."
            }), 403

        # Check Version 2 biometric credential
        bio_cred = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE"
        ).first()

        registered_image_path = os.path.join(FACE_DATA_DIR, f"{voter.voter_number}.jpg")
        if not bio_cred or not os.path.exists(registered_image_path):
            return jsonify({
                "success": False,
                "message": "No registered face found for this voter. Please register your face first."
            }), 400

        captured_path = None
        try:
            captured_path = create_temporary_face_path(voter.voter_number)
            save_face_image(
                os.path.basename(captured_path).replace(".jpg", ""),
                image_data
            )

            result = verify_face(voter.voter_number, captured_path)

            if result.get("verified"):
                # Version 2 Session: Exclusive voter_id session, NO user_id
                session.clear()
                session["voter_id"] = voter.voter_id
                session["voter_number"] = voter.voter_number
                session["voter_name"] = voter.full_name
                session["role"] = "VOTER"

                # Update biometric credential status to ACTIVE
                bio_cred.status = "ACTIVE"

                # Update voter status from PENDING to VERIFIED
                if voter.status == "PENDING":
                    voter.status = "VERIFIED"

                db.session.commit()

                return jsonify({
                    "success": True,
                    "verified": True,
                    "message": "Biometric face verification successful! Logging in...",
                    "redirect_url": url_for("voter_dashboard")
                })
            else:
                return jsonify({
                    "success": False,
                    "verified": False,
                    "message": "Face verification failed. Captured face does not match registered voter."
                }), 401

        except Exception as error:
            db.session.rollback()
            return jsonify({
                "success": False,
                "message": f"Biometric verification error: {error}"
            }), 500
        finally:
            if captured_path and os.path.exists(captured_path):
                try:
                    os.remove(captured_path)
                except OSError:
                    pass

    @app.route("/voter-login", methods=["GET", "POST"])
    def voter_login():
        """
        Voter login page.
        GET renders biometric login page (or redirects to dashboard if already authenticated).
        POST delegates to check or verify, supporting both JSON and Form submissions.
        """
        if request.method == "POST":
            if request.is_json:
                data = request.get_json() or {}
                if data.get("image"):
                    return voter_login_verify()
                else:
                    return voter_login_check()
            else:
                image_data = request.form.get("image")
                if image_data:
                    return voter_login_verify()

                voter_identifier = (request.form.get("voter_id") or "").strip()
                if not voter_identifier:
                    flash("Please enter your Voter ID.")
                    return redirect(url_for("voter_login"))

                voter = get_voter_by_identifier(voter_identifier)
                if not voter:
                    flash("Voter not found. Please check your Voter ID.")
                    return redirect(url_for("voter_login"))

                if voter.status == "BLOCKED":
                    flash("Your voter account is blocked. Please contact election administration.")
                    return redirect(url_for("voter_login"))

                if is_voter_biometrically_verified(voter):
                    session.clear()
                    session["voter_id"] = voter.voter_id
                    session["voter_number"] = voter.voter_number
                    session["voter_name"] = voter.full_name
                    session["role"] = "VOTER"
                    return redirect(url_for("voter_dashboard"))
                else:
                    session.clear()
                    session["pending_voter_id"] = voter.voter_id
                    session["pending_voter_number"] = voter.voter_number
                    session["pending_voter_name"] = voter.full_name
                    return redirect(url_for("face_verification"))

        # GET: If already authenticated voter, redirect to dashboard
        if session.get("voter_id") and session.get("role") == "VOTER":
            return redirect(url_for("voter_dashboard"))

        return render_template("voter_login.html")

    @app.route("/voter-logout")
    def voter_logout():
        """
        Clears voter session and redirects to voter login.
        """
        session.clear()
        return redirect(url_for("voter_login"))

    # =========================================================================
    # VOTER REGISTRATION (VERSION 2: No voter passwords)
    # =========================================================================

    @app.route("/voter-register", methods=["GET", "POST"])
    def voter_register():
        """
        Version 2 Voter Registration:
        Registers a voter profile and sets up initial BiometricCredential record.
        No voter username or password required.
        Safely populates placeholder User foreign key until Step 5 alters the table.
        """
        if request.method == "POST":
            voter_number = (request.form.get("voter_number") or "").strip().upper()
            full_name = (request.form.get("full_name") or "").strip()
            date_of_birth = request.form.get("date_of_birth")
            gender = request.form.get("gender")
            mobile = (request.form.get("mobile") or "").strip()
            address = (request.form.get("address") or "").strip()

            if not voter_number or not full_name:
                flash("Voter Number and Full Name are required.")
                return redirect(url_for("voter_register"))

            try:
                # Check duplicate voter number
                existing_voter = Voter.query.filter_by(
                    voter_number=voter_number
                ).first()

                if existing_voter:
                    flash("Voter number already exists.")
                    return redirect(url_for("voter_register"))

                # Parse date of birth
                dob = None
                if date_of_birth:
                    dob = datetime.strptime(date_of_birth, "%Y-%m-%d").date()

                # Create Voter record
                voter = Voter(
                    voter_number=voter_number,
                    full_name=full_name,
                    date_of_birth=dob,
                    gender=gender,
                    mobile=mobile,
                    address=address,
                    status="PENDING"
                )
                db.session.add(voter)
                db.session.flush()

                # Create initial BiometricCredential record (INACTIVE until face is captured)
                rel_path = f"face_data/{voter.voter_number}.jpg"
                bio_cred = BiometricCredential(
                    voter_id=voter.voter_id,
                    biometric_type="FACE",
                    biometric_data=rel_path,
                    status="INACTIVE"
                )
                db.session.add(bio_cred)

                db.session.commit()

                # Establish voter session to proceed directly to Face Registration
                session.clear()
                session["voter_id"] = voter.voter_id
                session["voter_number"] = voter.voter_number
                session["voter_name"] = voter.full_name
                session["role"] = "VOTER"

                return redirect(url_for("face_registration"))

            except ValueError:
                db.session.rollback()
                flash("Invalid date of birth.")
                return redirect(url_for("voter_register"))

            except Exception as error:
                db.session.rollback()
                flash(f"Registration error: {error}")
                return redirect(url_for("voter_register"))

        return render_template("voter_register.html")

    # =========================================================================
    # VOTER PROTECTED ROUTES (Using session["voter_id"])
    # =========================================================================

    @app.route("/voter-dashboard")
    def voter_dashboard():
        if "voter_id" not in session or session.get("role") != "VOTER":
            return redirect(url_for("voter_login"))

        voter = Voter.query.get(session["voter_id"])
        if not voter:
            session.clear()
            return redirect(url_for("voter_login"))

        update_election_statuses()

        active_election = Election.query.filter_by(
            status="ACTIVE"
        ).first()

        candidates = []
        has_voted = False

        if active_election:
            candidates = Candidate.query.filter_by(
                election_id=active_election.election_id
            ).all()

            # Check if voter has already voted via Version 2 voting_status
            v_status = VotingStatus.query.filter_by(
                voter_id=voter.voter_id,
                election_id=active_election.election_id
            ).first()
            if v_status and v_status.has_voted:
                has_voted = True

        return render_template(
            "voter_dashboard.html",
            election=active_election,
            candidates=candidates,
            has_voted=has_voted
        )

    @app.route("/voter-profile")
    def voter_profile():
        if "voter_id" not in session or session.get("role") != "VOTER":
            return redirect(url_for("voter_login"))

        voter = Voter.query.get(session["voter_id"])

        if not voter:
            flash("Voter profile not found.")
            return redirect(url_for("voter_dashboard"))

        # Version 2 biometric credential
        bio_cred = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE"
        ).first()

        return render_template(
            "voter_profile.html",
            voter=voter,
            biometric=bio_cred
        )

    @app.route("/face-registration", methods=["GET", "POST"])
    def face_registration():
        voter_id = session.get("voter_id") or session.get("pending_voter_id")
        if not voter_id:
            return redirect(url_for("voter_login"))

        voter = Voter.query.get(voter_id)

        if not voter:
            session.clear()
            flash("Voter profile not found.")
            return redirect(url_for("voter_login"))

        if voter.status == "BLOCKED":
            session.clear()
            flash("Your voter account is blocked.")
            return redirect(url_for("voter_login"))

        if request.method == "POST":
            image_data = request.form.get("image")

            if not image_data:
                return jsonify({
                    "success": False,
                    "message": "No face image received."
                }), 400

            try:
                # Save physical face image to face_data/<voter_number>.jpg
                save_face_image(
                    voter.voter_number,
                    image_data
                )

                # Version 2: Update BiometricCredential record
                rel_path = f"face_data/{voter.voter_number}.jpg"
                bio_cred = BiometricCredential.query.filter_by(
                    voter_id=voter.voter_id,
                    biometric_type="FACE"
                ).first()

                if bio_cred:
                    bio_cred.biometric_data = rel_path
                    bio_cred.status = "ACTIVE"
                else:
                    bio_cred = BiometricCredential(
                        voter_id=voter.voter_id,
                        biometric_type="FACE",
                        biometric_data=rel_path,
                        status="ACTIVE"
                    )
                    db.session.add(bio_cred)

                voter.status = "VERIFIED"
                db.session.commit()

                return jsonify({
                    "success": True,
                    "message": "Face registered successfully."
                })

            except Exception as error:
                db.session.rollback()
                return jsonify({
                    "success": False,
                    "message": str(error)
                }), 500

        return render_template(
            "face_registration.html",
            voter=voter
        )

    @app.route("/face-verification")
    def face_verification():
        voter_id = session.get("voter_id") or session.get("pending_voter_id")
        if not voter_id:
            flash("Please enter your Voter ID first.")
            return redirect(url_for("voter_login"))

        voter = Voter.query.get(voter_id)
        if not voter or voter.status == "BLOCKED":
            session.clear()
            flash("Your voter account is blocked or invalid.")
            return redirect(url_for("voter_login"))

        biometric = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE"
        ).first()

        return render_template(
            "face_verification.html",
            voter=voter,
            biometric=biometric
        )

    @app.route("/face-verification/check", methods=["POST"])
    def face_verification_check():
        voter_id = session.get("voter_id") or session.get("pending_voter_id")
        if not voter_id:
            return jsonify({
                "success": False,
                "message": "Please enter your Voter ID first."
            }), 401

        voter = Voter.query.get(voter_id)

        if not voter:
            session.clear()
            return jsonify({
                "success": False,
                "message": "Voter profile not found."
            }), 404

        if voter.status == "BLOCKED":
            session.clear()
            return jsonify({
                "success": False,
                "message": "Your voter account is blocked."
            }), 403

        image_data = request.form.get("image")
        if not image_data and request.is_json:
            image_data = (request.get_json() or {}).get("image")

        if not image_data:
            return jsonify({
                "success": False,
                "message": "No face image received."
            }), 400

        bio_cred = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE"
        ).first()

        registered_image_path = os.path.join(FACE_DATA_DIR, f"{voter.voter_number}.jpg")
        if not os.path.exists(registered_image_path):
            return jsonify({
                "success": False,
                "verified": False,
                "message": "No registered face photo found on system. Please register your face first."
            }), 400

        captured_path = None
        try:
            captured_path = create_temporary_face_path(voter.voter_number)
            save_face_image(
                os.path.basename(captured_path).replace(".jpg", ""),
                image_data
            )

            result = verify_face(voter.voter_number, captured_path)

            if result.get("verified"):
                # Successful verification -> Establish authenticated voter session
                session.clear()
                session["voter_id"] = voter.voter_id
                session["voter_number"] = voter.voter_number
                session["voter_name"] = voter.full_name
                session["role"] = "VOTER"

                if bio_cred:
                    bio_cred.status = "ACTIVE"
                voter.status = "VERIFIED"
                db.session.commit()

                return jsonify({
                    "success": True,
                    "verified": True,
                    "message": "Face verification successful! Logging in...",
                    "confidence": result.get("confidence", 100),
                    "redirect_url": url_for("voter_dashboard")
                })
            else:
                # Failed verification -> Remain unauthenticated, allow retry
                return jsonify({
                    "success": True,
                    "verified": False,
                    "message": "Face verification failed. Captured face does not match registered voter."
                })

        except Exception as error:
            db.session.rollback()
            return jsonify({
                "success": False,
                "message": f"Verification error: {error}"
            }), 500
        finally:
            if captured_path and os.path.exists(captured_path):
                try:
                    os.remove(captured_path)
                except OSError:
                    pass

    # =========================================================================
    # VOTING FLOW (VERSION 2: Anonymous Ballots & voting_status)
    # =========================================================================

    @app.route("/cast-vote")
    def cast_vote():
        """
        Cast vote screen:
        1. Verifies voter is logged in via session["voter_id"]
        2. Verifies voter status is not BLOCKED
        3. Verifies active biometric credential exists
        4. Verifies election is active
        5. Verifies voter has NOT already voted in this election via voting_status
        """
        if "voter_id" not in session or session.get("role") != "VOTER":
            return redirect(url_for("voter_login"))

        voter = Voter.query.get(session["voter_id"])
        if not voter:
            flash("Voter profile not found.")
            return redirect(url_for("voter_dashboard"))

        if voter.status == "BLOCKED":
            flash("Your voter account is blocked.")
            return redirect(url_for("voter_dashboard"))

        # Verify active biometric credential
        bio_cred = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE",
            status="ACTIVE"
        ).first()

        if not bio_cred:
            flash("Please complete face verification first.")
            return redirect(url_for("face_verification"))

        # Automatically update election statuses
        update_election_statuses()

        # Get active election
        election = Election.query.filter_by(status="ACTIVE").first()

        if not election:
            flash("There is currently no active election.")
            return redirect(url_for("voter_dashboard"))

        # Check whether voter has already voted via Version 2 voting_status
        v_status = VotingStatus.query.filter_by(
            voter_id=voter.voter_id,
            election_id=election.election_id
        ).first()

        if v_status and v_status.has_voted:
            flash("You have already voted in this election.")
            return redirect(url_for("voter_dashboard"))

        candidates = Candidate.query.filter_by(
            election_id=election.election_id
        ).all()

        return render_template(
            "cast_vote.html",
            voter=voter,
            election=election,
            candidates=candidates
        )

    @app.route("/submit-vote", methods=["POST"])
    def submit_vote():
        """
        Cast Vote Submission:
        Executes an atomic database transaction:
        1. Checks voting_status with row-level lock (with_for_update) to prevent race conditions.
        2. Generates an anonymous cryptographic ballot_token.
        3. Inserts an anonymous Ballot into 'ballots' (NO voter_id).
        4. Updates/Inserts 'voting_status' recording that this voter has voted (has_voted=True).
        5. Commits atomically.
        """
        if "voter_id" not in session or session.get("role") != "VOTER":
            return redirect(url_for("voter_login"))

        voter = Voter.query.get(session["voter_id"])
        if not voter:
            flash("Voter profile not found.")
            return redirect(url_for("voter_dashboard"))

        if voter.status == "BLOCKED":
            flash("Your voter account is blocked.")
            return redirect(url_for("voter_dashboard"))

        # Verify active biometric credential
        bio_cred = BiometricCredential.query.filter_by(
            voter_id=voter.voter_id,
            biometric_type="FACE",
            status="ACTIVE"
        ).first()

        if not bio_cred:
            flash("Please complete face verification first.")
            return redirect(url_for("face_verification"))

        # Get active election
        election = Election.query.filter_by(status="ACTIVE").first()

        if not election:
            flash("There is currently no active election.")
            return redirect(url_for("voter_dashboard"))

        # Get selected candidate
        candidate_id = request.form.get("candidate_id")

        if not candidate_id:
            flash("Please select a candidate.")
            return redirect(url_for("cast_vote"))

        candidate = Candidate.query.filter_by(
            candidate_id=int(candidate_id),
            election_id=election.election_id
        ).first()

        if not candidate:
            flash("Invalid candidate selected.")
            return redirect(url_for("cast_vote"))

        # ATOMIC TRANSACTION: Cast anonymous ballot and update voting_status
        try:
            with db.session.begin_nested():
                # Query voting_status with row lock to prevent race condition double-voting
                v_status = VotingStatus.query.filter_by(
                    voter_id=voter.voter_id,
                    election_id=election.election_id
                ).with_for_update().first()

                if v_status and v_status.has_voted:
                    flash("You have already voted in this election.")
                    return redirect(url_for("voter_dashboard"))

                # Generate anonymous cryptographic ballot token
                ballot_token = f"ballot_{uuid.uuid4().hex}"

                # Insert anonymous Ballot (NO voter_id column)
                ballot = Ballot(
                    election_id=election.election_id,
                    candidate_id=candidate.candidate_id,
                    ballot_token=ballot_token,
                    cast_at=datetime.utcnow()
                )
                db.session.add(ballot)

                # Record participation in voting_status
                if v_status:
                    v_status.has_voted = True
                    v_status.voted_at = datetime.utcnow()
                else:
                    v_status = VotingStatus(
                        voter_id=voter.voter_id,
                        election_id=election.election_id,
                        has_voted=True,
                        voted_at=datetime.utcnow()
                    )
                    db.session.add(v_status)

            # Commit outer transaction
            db.session.commit()

            return render_template(
                "vote_success.html",
                voter=voter,
                election=election,
                candidate=candidate
            )

        except Exception as error:
            db.session.rollback()
            flash(f"An error occurred while submitting your vote: {error}")
            return redirect(url_for("cast_vote"))

    # =========================================================================
    # ADMIN AUTHENTICATION (VERSION 2: Using 'admins' table and session["admin_id"])
    # =========================================================================

    @app.route("/admin-login", methods=["GET", "POST"])
    def admin_login():
        """
        Version 2 Admin Login:
        Authenticates against the 'admins' table using username and password.
        Sets session["admin_id"]. Does NOT use session["user_id"].
        """
        if request.method == "POST":
            username = (request.form.get("username") or "").strip()
            password = request.form.get("password")

            if not username or not password:
                flash("Please enter username and password.")
                return render_template("admin_login.html")

            admin = Admin.query.filter_by(
                username=username
            ).first()

            if not admin or admin.status != "ACTIVE":
                flash("Invalid admin credentials.")
                return render_template("admin_login.html")

            if not check_password_hash(admin.password_hash, password):
                flash("Invalid admin credentials.")
                return render_template("admin_login.html")

            session.clear()
            session["admin_id"] = admin.admin_id
            session["username"] = admin.username
            session["role"] = "ADMIN"

            return redirect(url_for("admin_dashboard"))

        return render_template("admin_login.html")

    @app.route("/admin-logout")
    def admin_logout():
        """
        Clears admin session and redirects to admin login.
        """
        session.clear()
        return redirect(url_for("admin_login"))

    # =========================================================================
    # ADMIN PROTECTED ROUTES (Using session["admin_id"])
    # =========================================================================

    @app.route("/admin-dashboard")
    def admin_dashboard():
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        return render_template("admin_dashboard.html")

    @app.route("/admin-profile", methods=["GET", "POST"])
    def admin_profile():
        """
        Admin Profile management:
        Updates username or password in the 'admins' table.
        """
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        admin = Admin.query.get(session["admin_id"])

        if not admin:
            return redirect(url_for("admin_login"))

        if request.method == "POST":
            action = request.form.get("action")

            # Update Username
            if action == "update_username":
                new_username = (request.form.get("username") or "").strip()

                if not new_username:
                    flash("Username cannot be empty.", "error")
                elif Admin.query.filter(
                    Admin.username == new_username,
                    Admin.admin_id != admin.admin_id
                ).first():
                    flash("Username already exists.", "error")
                else:
                    admin.username = new_username
                    db.session.commit()
                    session["username"] = new_username
                    flash("Username updated successfully.", "success")

            # Change Password
            elif action == "change_password":
                current_password = request.form.get("current_password", "")
                new_password = request.form.get("new_password", "")
                confirm_password = request.form.get("confirm_password", "")

                if not check_password_hash(admin.password_hash, current_password):
                    flash("Current password is incorrect.", "error")
                elif new_password != confirm_password:
                    flash("New passwords do not match.", "error")
                elif len(new_password) < 6:
                    flash("New password must be at least 6 characters.", "error")
                else:
                    admin.password_hash = generate_password_hash(new_password)
                    db.session.commit()
                    flash("Password changed successfully.", "success")

        return render_template(
            "admin_profile.html",
            admin=admin
        )

    @app.route("/admin/elections", methods=["GET", "POST"])
    def admin_elections():
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        update_election_statuses()

        if request.method == "POST":
            election_name = request.form.get("election_name")
            description = request.form.get("description")
            start_date = request.form.get("start_date")
            end_date = request.form.get("end_date")

            if not election_name or not start_date or not end_date:
                flash("Please fill all required fields.")
                return redirect(url_for("admin_elections"))

            try:
                start_datetime = datetime.strptime(
                    start_date,
                    "%Y-%m-%dT%H:%M"
                )
                end_datetime = datetime.strptime(
                    end_date,
                    "%Y-%m-%dT%H:%M"
                )

                if end_datetime <= start_datetime:
                    flash("End date must be after start date.")
                    return redirect(url_for("admin_elections"))

                election = Election(
                    election_name=election_name,
                    description=description,
                    start_date=start_datetime,
                    end_date=end_datetime,
                    status="UPCOMING"
                )

                db.session.add(election)
                db.session.commit()

                flash("Election created successfully!")
                return redirect(url_for("admin_elections"))

            except ValueError:
                flash("Invalid date and time format.")
                return redirect(url_for("admin_elections"))

            except Exception as error:
                db.session.rollback()
                flash(f"Error creating election: {error}")
                return redirect(url_for("admin_elections"))

        elections = Election.query.order_by(
            Election.created_at.desc()
        ).all()

        return render_template(
            "admin_elections.html",
            elections=elections
        )

    @app.route("/admin/elections/<int:election_id>/status", methods=["POST"])
    def update_election_status(election_id):
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        election = Election.query.get(election_id)

        if not election:
            flash("Election not found.")
            return redirect(url_for("admin_elections"))

        new_status = request.form.get("status")
        allowed_statuses = ["UPCOMING", "ACTIVE", "COMPLETED"]

        if new_status not in allowed_statuses:
            flash("Invalid election status.")
            return redirect(url_for("admin_elections"))

        # Only one election can be ACTIVE at a time
        if new_status == "ACTIVE":
            active_election = Election.query.filter(
                Election.status == "ACTIVE",
                Election.election_id != election.election_id
            ).first()

            if active_election:
                flash(
                    f"Another election is already active: {active_election.election_name}"
                )
                return redirect(url_for("admin_elections"))

        election.status = new_status
        db.session.commit()

        flash("Election status updated successfully!")
        return redirect(url_for("admin_elections"))

    @app.route("/admin/elections/<int:election_id>/edit", methods=["GET", "POST"])
    def edit_election(election_id):
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        election = Election.query.get(election_id)

        if not election:
            flash("Election not found.")
            return redirect(url_for("admin_elections"))

        if request.method == "POST":
            election_name = request.form.get("election_name")
            description = request.form.get("description")
            start_date = request.form.get("start_date")
            end_date = request.form.get("end_date")

            if not election_name or not start_date or not end_date:
                flash("Please fill all required fields.")
                return redirect(url_for("edit_election", election_id=election_id))

            try:
                start_datetime = datetime.strptime(
                    start_date, "%Y-%m-%dT%H:%M"
                )
                end_datetime = datetime.strptime(
                    end_date, "%Y-%m-%dT%H:%M"
                )

                if end_datetime <= start_datetime:
                    flash("End date must be after start date.")
                    return redirect(url_for("edit_election", election_id=election_id))

                election.election_name = election_name
                election.description = description
                election.start_date = start_datetime
                election.end_date = end_datetime

                db.session.commit()

                flash("Election updated successfully!")
                return redirect(url_for("admin_elections"))

            except ValueError:
                flash("Invalid date and time format.")
                return redirect(url_for("edit_election", election_id=election_id))

            except Exception as error:
                db.session.rollback()
                flash(f"Error updating election: {error}")
                return redirect(url_for("edit_election", election_id=election_id))

        return render_template(
            "edit_election.html",
            election=election
        )

    @app.route("/admin/elections/<int:election_id>/delete", methods=["POST"])
    def delete_election(election_id):
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        election = Election.query.get(election_id)

        if not election:
            flash("Election not found.")
            return redirect(url_for("admin_elections"))

        # Version 2: Check ballots cast in this election
        ballot_count = Ballot.query.filter_by(
            election_id=election.election_id
        ).count()

        if ballot_count > 0:
            flash("Election cannot be deleted because ballots have already been cast.")
            return redirect(url_for("admin_elections"))

        try:
            # Delete candidates belonging to this election first
            Candidate.query.filter_by(
                election_id=election.election_id
            ).delete()

            # Delete any participation statuses if any
            VotingStatus.query.filter_by(
                election_id=election.election_id
            ).delete()

            db.session.delete(election)
            db.session.commit()

            flash("Election deleted successfully!")

        except Exception as error:
            db.session.rollback()
            flash(f"Error deleting election: {error}")

        return redirect(url_for("admin_elections"))

    @app.route("/admin/candidates", methods=["GET", "POST"])
    def admin_candidates():
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        if request.method == "POST":
            election_id = request.form.get("election_id")
            candidate_name = request.form.get("candidate_name")
            party_name = request.form.get("party_name")
            symbol = request.form.get("symbol")
            description = request.form.get("description")

            if not election_id or not candidate_name:
                flash("Election and candidate name are required.")
                return redirect(url_for("admin_candidates"))

            try:
                election = Election.query.get(int(election_id))

                if not election:
                    flash("Election not found.")
                    return redirect(url_for("admin_candidates"))

                candidate = Candidate(
                    election_id=election.election_id,
                    candidate_name=candidate_name,
                    party_name=party_name,
                    symbol=symbol,
                    description=description
                )

                db.session.add(candidate)
                db.session.commit()

                flash("Candidate added successfully!")
                return redirect(url_for("admin_candidates"))

            except Exception as error:
                db.session.rollback()
                flash(f"Error adding candidate: {error}")
                return redirect(url_for("admin_candidates"))

        elections = Election.query.order_by(
            Election.created_at.desc()
        ).all()

        candidates = Candidate.query.order_by(
            Candidate.created_at.desc()
        ).all()

        return render_template(
            "admin_candidates.html",
            elections=elections,
            candidates=candidates
        )

    @app.route("/admin/candidates/<int:candidate_id>/edit", methods=["GET", "POST"])
    def edit_candidate(candidate_id):
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        candidate = Candidate.query.get(candidate_id)

        if not candidate:
            flash("Candidate not found.")
            return redirect(url_for("admin_candidates"))

        elections = Election.query.order_by(Election.created_at.desc()).all()

        if request.method == "POST":
            election_id = request.form.get("election_id")
            candidate_name = request.form.get("candidate_name")
            party_name = request.form.get("party_name")
            symbol = request.form.get("symbol")
            description = request.form.get("description")

            if not election_id or not candidate_name:
                flash("Election and candidate name are required.")
                return redirect(url_for("edit_candidate", candidate_id=candidate_id))

            election = Election.query.get(int(election_id))

            if not election:
                flash("Election not found.")
                return redirect(url_for("edit_candidate", candidate_id=candidate_id))

            candidate.election_id = election.election_id
            candidate.candidate_name = candidate_name
            candidate.party_name = party_name
            candidate.symbol = symbol
            candidate.description = description

            try:
                db.session.commit()
                flash("Candidate updated successfully!")
                return redirect(url_for("admin_candidates"))
            except Exception as error:
                db.session.rollback()
                flash(f"Error updating candidate: {error}")
                return redirect(url_for("edit_candidate", candidate_id=candidate_id))

        return render_template(
            "edit_candidate.html",
            candidate=candidate,
            elections=elections
        )

    @app.route("/admin/candidates/<int:candidate_id>/delete", methods=["POST"])
    def delete_candidate(candidate_id):
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        candidate = Candidate.query.get(candidate_id)

        if not candidate:
            flash("Candidate not found.")
            return redirect(url_for("admin_candidates"))

        # Check if ballots exist for this candidate
        ballot_count = Ballot.query.filter_by(
            candidate_id=candidate.candidate_id
        ).count()

        if ballot_count > 0:
            flash("Candidate cannot be deleted because ballots have been cast for them.")
            return redirect(url_for("admin_candidates"))

        try:
            db.session.delete(candidate)
            db.session.commit()
            flash("Candidate deleted successfully!")
        except Exception as error:
            db.session.rollback()
            flash(f"Error deleting candidate: {error}")

        return redirect(url_for("admin_candidates"))

    @app.route("/admin/results")
    def admin_results():
        """
        Version 2 Election Results:
        Calculates vote counts and percentages directly from the 'ballots' table.
        """
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        elections = Election.query.order_by(
            Election.created_at.desc()
        ).all()

        selected_election_id = request.args.get("election_id")

        if selected_election_id:
            election = Election.query.get(int(selected_election_id))
        else:
            election = Election.query.filter_by(status="ACTIVE").first()
            if not election and elections:
                election = elections[0]

        results = []
        total_votes = 0

        if election:
            candidates = Candidate.query.filter_by(
                election_id=election.election_id
            ).all()

            for candidate in candidates:
                # Count ballots from Version 2 'ballots' table
                vote_count = Ballot.query.filter_by(
                    election_id=election.election_id,
                    candidate_id=candidate.candidate_id
                ).count()

                results.append({
                    "candidate": candidate,
                    "vote_count": vote_count
                })

                total_votes += vote_count

            for item in results:
                if total_votes > 0:
                    item["percentage"] = round(
                        (item["vote_count"] / total_votes) * 100,
                        2
                    )
                else:
                    item["percentage"] = 0

        winner = None
        if results and total_votes > 0:
            winner = max(results, key=lambda item: item["vote_count"])

        return render_template(
            "admin_results.html",
            elections=elections,
            election=election,
            results=results,
            total_votes=total_votes,
            winner=winner
        )

    @app.route("/admin/voters")
    def admin_voters():
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        voters = Voter.query.order_by(
            Voter.created_at.desc()
        ).all()

        return render_template(
            "admin_voters.html",
            voters=voters
        )

    @app.route("/admin/voters/<int:voter_id>/toggle-status", methods=["POST"])
    def toggle_voter_status(voter_id):
        if "admin_id" not in session or session.get("role") != "ADMIN":
            return redirect(url_for("admin_login"))

        voter = Voter.query.get(voter_id)

        if not voter:
            flash("Voter not found.")
            return redirect(url_for("admin_voters"))

        if voter.status == "BLOCKED":
            voter.status = "VERIFIED"
            flash("Voter unblocked successfully.")
        else:
            voter.status = "BLOCKED"
            flash("Voter blocked successfully.")

        db.session.commit()
        return redirect(url_for("admin_voters"))

    return app