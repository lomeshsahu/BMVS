from app import create_app
from app.models import db, Voter, BiometricCredential


app = create_app()

with app.app_context():

    # Check if demo voter already exists
    existing_voter = Voter.query.filter_by(
        voter_number="VOTER001"
    ).first()

    if existing_voter:
        print("Demo voter already exists!")
        print("Voter Number:", existing_voter.voter_number)
        print("Full Name:", existing_voter.full_name)
        print("Authentication: Biometric Face Authentication (no password required)")
    else:

        # Create voter profile (Version 2: No User model, No password)
        voter = Voter(
            voter_number="VOTER001",
            full_name="Demo Voter",
            status="VERIFIED"
        )
        db.session.add(voter)
        db.session.flush()

        # Create BiometricCredential record
        bio_cred = BiometricCredential(
            voter_id=voter.voter_id,
            biometric_type="FACE",
            biometric_data="face_data/VOTER001.jpg",
            status="ACTIVE"
        )
        db.session.add(bio_cred)
        db.session.commit()

        print("Demo voter created successfully with Version 2 architecture!")
        print("Voter Number: VOTER001")
        print("Full Name: Demo Voter")
        print("Authentication: Biometric Face Authentication (no password required)")