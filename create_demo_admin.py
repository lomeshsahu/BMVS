from werkzeug.security import generate_password_hash
from app import create_app
from app.models import db, Admin

app = create_app()

with app.app_context():
    # 1. Locate the existing ADMIN01 account
    admin = Admin.query.filter_by(username="ADMIN01").first()

    if not admin:
        # Strict safety check: stop immediately if ADMIN01 is not found
        print("ERROR: Administrator account 'ADMIN01' was not found in the database.")
        print("No changes were made.")
        exit(1)

    # 2. Update ONLY password_hash; preserve admin_id, status, full_name, email, and created_at
    admin.password_hash = generate_password_hash("admin123")
    db.session.commit()

    print(f"Password hash updated successfully for: {admin.username} (admin_id: {admin.admin_id})")
    print("Username: ADMIN01")
    print("Password: admin123")
