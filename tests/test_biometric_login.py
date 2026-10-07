import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import base64
import unittest
from app import create_app, db
from app.models import Voter, User, FaceVerification
from app.services.face_service import FACE_DATA_DIR

class TestBiometricVoterLogin(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

        # Load real registered face images for testing
        voter1_img_path = os.path.join(FACE_DATA_DIR, "VOTER001.jpg")
        with open(voter1_img_path, "rb") as f:
            cls.voter1_face_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")

        voter2_img_path = os.path.join(FACE_DATA_DIR, "VOTER002.jpg")
        with open(voter2_img_path, "rb") as f:
            cls.voter2_face_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")

    def test_01_invalid_voter_id(self):
        """Test 3: Invalid Voter ID returns clear error"""
        resp = self.client.post("/voter-login/check", json={"voter_id": "INVALID_VOTER_999"})
        self.assertEqual(resp.status_code, 404)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("Invalid Voter ID", data["message"])
        print("\n[PASS] Test 3: Invalid Voter ID -> Clear error message:", data["message"])

    def test_02_voter_without_registered_face(self):
        """Test 4: Voter without registered face returns clear error"""
        with self.app.app_context():
            user = User(username="NO_FACE_TEST", password_hash="dummy", role="VOTER")
            db.session.add(user)
            db.session.flush()
            voter = Voter(user_id=user.user_id, voter_number="NO_FACE_TEST", full_name="No Face User", status="PENDING")
            db.session.add(voter)
            db.session.commit()
            voter_num = voter.voter_number

        try:
            resp = self.client.post("/voter-login/check", json={"voter_id": voter_num})
            self.assertEqual(resp.status_code, 400)
            data = resp.get_json()
            self.assertFalse(data["success"])
            self.assertIn("No registered face found", data["message"])
            print("[PASS] Test 4: Voter without registered face -> Clear error message:", data["message"])
        finally:
            with self.app.app_context():
                v = Voter.query.filter_by(voter_number=voter_num).first()
                if v:
                    u = User.query.get(v.user_id)
                    db.session.delete(v)
                    if u:
                        db.session.delete(u)
                    db.session.commit()

    def test_03_valid_voter_id_check_success(self):
        """Valid Voter ID check succeeds and identifies voter"""
        resp = self.client.post("/voter-login/check", json={"voter_id": "VOTER001"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["voter_number"], "VOTER001")
        self.assertEqual(data["voter_name"], "Demo Voter")
        print("[PASS] Valid Voter ID check -> Found Demo Voter (VOTER001)")

    def test_04_valid_voter_id_wrong_face(self):
        """Test 2: Valid Voter ID + wrong face -> login rejected"""
        resp = self.client.post("/voter-login/verify", json={
            "voter_id": "VOTER001",
            "image": self.voter2_face_b64  # Wrong face (VOTER002's face)
        })
        self.assertEqual(resp.status_code, 401)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertFalse(data["verified"])
        self.assertIn("Face verification failed", data["message"])

        # Ensure session was NOT created
        with self.client.session_transaction() as sess:
            self.assertNotIn("user_id", sess)
            self.assertNotIn("voter_id", sess)

        # Ensure voter cannot access dashboard
        dash_resp = self.client.get("/voter-dashboard")
        self.assertEqual(dash_resp.status_code, 302)
        self.assertIn("/voter-login", dash_resp.headers["Location"])
        print("[PASS] Test 2: Valid Voter ID + wrong face -> Login rejected (401), no session created, dashboard redirect protected")

    def test_05_valid_voter_id_matching_face(self):
        """Test 1 & 6: Valid Voter ID + matching face -> successful login and dashboard access"""
        resp = self.client.post("/voter-login/verify", json={
            "voter_id": "VOTER001",
            "image": self.voter1_face_b64  # Matching face (VOTER001's face)
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertTrue(data["verified"])
        self.assertIn("face verification successful", data["message"].lower())
        self.assertEqual(data["redirect_url"], "/voter-dashboard")
        print("[PASS] Test 1: Valid Voter ID + matching face -> Successful biometric verification")

        # Test 6: Verify voter session and dashboard access
        dash_resp = self.client.get("/voter-dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_html = dash_resp.get_data(as_text=True)
        self.assertIn("Welcome, Demo Voter", dash_html)
        self.assertIn("VOTER DASHBOARD", dash_html)
        print("[PASS] Test 6: Correct Voter Dashboard loaded with voter name 'Welcome, Demo Voter'")

    def test_06_missing_image_payload(self):
        """Camera error simulation: voter attempts verification without image"""
        resp = self.client.post("/voter-login/verify", json={
            "voter_id": "VOTER001",
            "image": ""
        })
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("No face image received", data["message"])
        print("[PASS] Missing image payload -> Clear error message:", data["message"])

if __name__ == "__main__":
    unittest.main()
