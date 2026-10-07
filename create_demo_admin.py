from werkzeug.security import generate_password_hash

from app import create_app
from app.models import db, Admin


app = create_app()


with app.app_context():

    existing_admin = Admin.query.filter_by(
        username="ADMIN001"
    ).first()

    if existing_admin:
        print("Admin already exists in admins table!")
        print("Username: ADMIN001")
        print("Password: admin123")

    else:

        admin = Admin(
            username="ADMIN001",
            password_hash=generate_password_hash("admin123"),
            full_name="Default Administrator",
            email="admin@biometricvoting.com",
            status="ACTIVE"
        )

        db.session.add(admin)
        db.session.commit()

        print("Demo admin created successfully in admins table!")
        print("Username: ADMIN001")
        print("Password: admin123")