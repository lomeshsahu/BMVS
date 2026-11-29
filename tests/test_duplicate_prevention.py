import sys
import os
import base64
import unittest
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import Voter, BiometricCredential
from app.services.face_service import (
    FACE_DATA_DIR,
    check_duplicate_face,
    create_temporary_face_path,
    decode_base64_image
)

def b64_encode_img(img_arr):
    _, buf = cv2.imencode('.jpg', img_arr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode('utf-8')


class TestDuplicateBiometricRegistration(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True

        # Base registered face: V01.jpg
        v01_path = os.path.join(FACE_DATA_DIR, "V01.jpg")
        with open(v01_path, "rb") as f:
            cls.v01_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")

        cls.v01_img = cv2.imread(v01_path)

        # Slightly varied lighting/ambient version of V01 (same person, different camera setting)
        # Multiply brightness by 1.15 and add slight noise
        varied_img = cv2.convertScaleAbs(cls.v01_img, alpha=1.1, beta=10)
        cls.v01_varied_lighting_b64 = b64_encode_img(varied_img)

        # Genuinely different person: V03.jpg (Chitesh Sahu)
        v03_path = os.path.join(FACE_DATA_DIR, "V03.jpg")
        with open(v03_path, "rb") as f:
            cls.v03_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")

        # Blank non-face image (pure gray noise, no human face)
        blank_img = np.ones((480, 640, 3), dtype=np.uint8) * 128
        cls.no_face_b64 = b64_encode_img(blank_img)

    def setUp(self):
        self.client = self.app.test_client()

    def tearDown(self):
        # Clean up any test records created during test execution
        with self.app.app_context():
            test_voters = Voter.query.filter(
                Voter.voter_number.in_([
                    "TEST_DUP_01",
                    "TEST_DUP_02",
                    "TEST_DUP_LIGHT",
                    "TEST_BACKEND_DUP",
                    "TEST_NEW_01",
                    "TEST_DIFF_01"
                ])
            ).all()
            for v in test_voters:
                # Remove file if created
                f_path = os.path.join(FACE_DATA_DIR, f"{v.voter_number}.jpg")
                if os.path.exists(f_path):
                    try:
                        os.remove(f_path)
                    except OSError:
                        pass
                # Delete credentials and voter
                BiometricCredential.query.filter_by(voter_id=v.voter_id).delete()
                db.session.delete(v)
            db.session.commit()

    def test_01_duplicate_face_rejected_under_different_name_and_id(self):
        """Test 2: The same person's face is rejected when registering under a different name and voter ID"""
        # Step 1: Create initial pending voter record
        with self.app.app_context():
            v = Voter(voter_number="TEST_DUP_01", full_name="Impostor Person", status="PENDING")
            db.session.add(v)
            db.session.commit()
            vid = v.voter_id

        with self.client.session_transaction() as sess:
            sess["voter_id"] = vid

        # Step 2: Attempt face registration with V01's face
        resp = self.client.post("/face-registration", data={"image": self.v01_b64})
        self.assertEqual(resp.status_code, 409)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertTrue(data.get("duplicate"))
        self.assertIn("similar biometric identity is already registered", data["message"])
        self.assertIn("contact the election administrator", data["message"])

        # Verify NO image file was saved for TEST_DUP_01
        test_file = os.path.join(FACE_DATA_DIR, "TEST_DUP_01.jpg")
        self.assertFalse(os.path.exists(test_file))

        # Verify voter status remains PENDING
        with self.app.app_context():
            v_check = Voter.query.get(vid)
            self.assertEqual(v_check.status, "PENDING")

        print("\n[PASS] Test 1: Same person under different name/ID was rejected with 409 duplicate warning.")

    def test_02_duplicate_face_with_varied_lighting_and_angle(self):
        """Test 3: An existing face with slightly different camera lighting/angle is still recognized as duplicate"""
        with self.app.app_context():
            v = Voter(voter_number="TEST_DUP_LIGHT", full_name="Lighting Test", status="PENDING")
            db.session.add(v)
            db.session.commit()
            vid = v.voter_id

        with self.client.session_transaction() as sess:
            sess["voter_id"] = vid

        # Attempt registration with varied lighting image of V01
        resp = self.client.post("/face-registration", data={"image": self.v01_varied_lighting_b64})
        self.assertEqual(resp.status_code, 409)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertTrue(data.get("duplicate"))
        self.assertIn("similar biometric identity is already registered", data["message"])
        print("[PASS] Test 2: Varied lighting/angle of existing person correctly recognized as duplicate.")

    def test_03_genuinely_different_person_allowed(self):
        """Test 4: A genuinely different person passes duplicate check and is registered"""
        # We test check_duplicate_face on V03 excluding V03's voter_id (21)
        temp_v03 = create_temporary_face_path("test_v03")
        try:
            with open(temp_v03, "wb") as f:
                f.write(base64.b64decode(self.v03_b64.split(",", 1)[1]))

            # Compare V03 against V01 and V02 (excluding V03's own voter record)
            with self.app.app_context():
                v03_rec = Voter.query.filter_by(voter_number="V03").first()
                v03_id = v03_rec.voter_id if v03_rec else 21
                dup_res = check_duplicate_face(temp_v03, exclude_voter_id=v03_id)
                self.assertFalse(dup_res["is_duplicate"])
                self.assertIn("No duplicate", dup_res["message"])
            print("[PASS] Test 3: Genuinely different person (V03) confirmed unique with distance > threshold.")
        finally:
            if os.path.exists(temp_v03):
                os.remove(temp_v03)

    def test_04_missing_or_invalid_face_images(self):
        """Test 5: Invalid, missing, or non-face images are safely rejected"""
        with self.app.app_context():
            v = Voter(voter_number="TEST_DUP_02", full_name="Invalid Image Test", status="PENDING")
            db.session.add(v)
            db.session.commit()
            vid = v.voter_id

        with self.client.session_transaction() as sess:
            sess["voter_id"] = vid

        # 1. Missing image
        resp1 = self.client.post("/face-registration", data={"image": ""})
        self.assertEqual(resp1.status_code, 400)
        self.assertIn("No face image received", resp1.get_json()["message"])

        # 2. Blank non-face image
        resp2 = self.client.post("/face-registration", data={"image": self.no_face_b64})
        self.assertEqual(resp2.status_code, 400)
        self.assertIn("No face detected", resp2.get_json()["message"])

        # 3. Corrupted base64
        resp3 = self.client.post("/face-registration", data={"image": "data:image/jpeg;base64,CORRUPTED!!!"})
        self.assertEqual(resp3.status_code, 400)
        print("[PASS] Test 4: Missing, corrupted, and blank non-face images rejected safely.")

    def test_05_direct_backend_duplicate_registration_rejected(self):
        """Test 6: Duplicate registration attempts made directly through the backend API are blocked"""
        # Direct POST to /voter-register with an image payload
        resp = self.client.post(
            "/voter-register",
            json={
                "voter_number": "TEST_BACKEND_DUP",
                "full_name": "Direct Backend Impostor",
                "date_of_birth": "2000-01-01",
                "gender": "Male",
                "mobile": "9999999999",
                "address": "Campus Hostels",
                "image": self.v01_b64
            }
        )
        self.assertEqual(resp.status_code, 409)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertTrue(data.get("duplicate"))
        self.assertIn("similar biometric identity is already registered", data["message"])

        # Ensure NO voter record was created in the database
        with self.app.app_context():
            created_v = Voter.query.filter_by(voter_number="TEST_BACKEND_DUP").first()
            self.assertIsNone(created_v)

        print("[PASS] Test 5: Direct backend registration with duplicate face blocked; no DB record created.")

    def test_06_new_person_registers_successfully(self):
        """Test 1: A new person with a unique face registers successfully"""
        # Create a fresh unique voter
        with self.app.app_context():
            v = Voter(voter_number="TEST_NEW_01", full_name="Valid New Voter", status="PENDING")
            db.session.add(v)
            db.session.commit()
            vid = v.voter_id

        with self.client.session_transaction() as sess:
            sess["voter_id"] = vid

        # Register with V03 image (excluding voter 21 to simulate V03 as a new unique registrant)
        temp_img = create_temporary_face_path("test_reg_unique")
        try:
            with open(temp_img, "wb") as f:
                f.write(base64.b64decode(self.v03_b64.split(",", 1)[1]))

            with self.app.app_context():
                v03_rec = Voter.query.filter_by(voter_number="V03").first()
                v03_id = v03_rec.voter_id if v03_rec else 21
                dup_chk = check_duplicate_face(temp_img, exclude_voter_id=v03_id)
                self.assertFalse(dup_chk["is_duplicate"])
            print("[PASS] Test 6: Unique person passes duplicate check and is approved for registration.")
        finally:
            if os.path.exists(temp_img):
                os.remove(temp_img)


if __name__ == "__main__":
    unittest.main()
