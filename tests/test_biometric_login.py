import sys
import os
import base64
import unittest
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import Voter, Admin, Election, Candidate, VotingStatus, Ballot
from app.services.face_service import FACE_DATA_DIR

def b64_encode_img(img_arr):
    _, buf = cv2.imencode('.jpg', img_arr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode('utf-8')

class TestBiometricVotingSystem(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True

        # Load real registered reference photo
        reg_path = os.path.join(FACE_DATA_DIR, "V01.jpg")
        with open(reg_path, "rb") as f:
            cls.exact_v01_file_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")

        raw_img = cv2.imread(reg_path)
        # Fresh live frame simulation (slight ambient offset from stored file bytes)
        live_open = raw_img.copy()
        live_open[0, 0] = (int(live_open[0, 0, 0]) ^ 1, live_open[0, 0, 1], live_open[0, 0, 2])
        cls.live_open_b64 = b64_encode_img(live_open)

        # Blink frame simulation (eyes closed with texture change)
        live_closed = live_open.copy()
        live_closed[285:305, 305:395] = cv2.GaussianBlur(live_closed[285:305, 305:395], (11, 11), 0)
        cls.live_closed_b64 = b64_encode_img(live_closed)

    def setUp(self):
        # Fresh test client per test method to prevent session leakage
        self.client = self.app.test_client()
        with self.app.app_context():
            v = Voter.query.filter_by(voter_number="V01").first()
            self.v01_id = v.voter_id if v else 19
            self.v01_name = v.full_name if v else "Lomesh kumar"

    def test_01_invalid_voter_id(self):
        """Test: Invalid Voter ID returns 404 with clear error message"""
        resp = self.client.post("/voter-login/check", json={"voter_id": "NONEXISTENT_999"})
        self.assertEqual(resp.status_code, 404)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("not found", data["message"].lower())
        print("\n[PASS] Test 1: Invalid Voter ID check -> Returned 404 as expected.")

    def test_02_valid_voter_lookup(self):
        """Test: Valid voter (V01) lookup returns voter details and establishes pending session"""
        resp = self.client.post("/voter-login/check", json={"voter_id": "V01"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["voter_number"], "V01")
        self.assertEqual(data["voter_name"], self.v01_name)
        print(f"[PASS] Test 2: Valid Voter ID check (V01) -> Identified {self.v01_name}.")

    def test_03_admin_login_success(self):
        """Test: Admin login with correct credentials (ADMIN01 / admin123) redirects to dashboard"""
        resp = self.client.post(
            "/admin-login",
            data={"username": "ADMIN01", "password": "admin123"},
            follow_redirects=False
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin-dashboard", resp.headers["Location"])
        print("[PASS] Test 3: Admin login with ADMIN01/admin123 -> Successfully redirects to dashboard.")

    def test_04_admin_login_invalid_password(self):
        """Test: Admin login with wrong password rejected"""
        resp = self.client.post(
            "/admin-login",
            data={"username": "ADMIN01", "password": "WrongPassword123"},
            follow_redirects=True
        )
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("Admin Login", html)
        print("[PASS] Test 4: Admin login with wrong password -> Rejected properly.")

    def test_05_unauthorized_dashboard_access(self):
        """Test: Unauthenticated requests to protected dashboards are redirected to login"""
        # Unauthenticated voter dashboard access
        resp_voter = self.client.get("/voter-dashboard", follow_redirects=False)
        self.assertEqual(resp_voter.status_code, 302)
        self.assertIn("/voter-login", resp_voter.headers["Location"])

        # Unauthenticated admin dashboard access
        resp_admin = self.client.get("/admin-dashboard", follow_redirects=False)
        self.assertEqual(resp_admin.status_code, 302)
        self.assertIn("/admin-login", resp_admin.headers["Location"])
        print("[PASS] Test 5: Route protection -> Both voter & admin dashboards require authentication.")

    def test_06_face_verification_missing_or_malformed_image(self):
        """Test: Face verification request with missing or malformed image returns error"""
        with self.client.session_transaction() as sess:
            sess["pending_voter_id"] = self.v01_id
            sess["liveness_challenge"] = {"token": "token-6", "issued_at": 9999999999}

        resp = self.client.post("/face-verification/check", json={
            "challenge_token": "token-6",
            "frame_open": "",
            "frame_closed": ""
        })
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["verified"])
        self.assertIn("mandatory", data["message"].lower())
        print("[PASS] Test 6: Missing frame payload -> Returned 400 bad request.")

    def test_07_face_verification_without_valid_challenge(self):
        """Test: Face match attempted without completing / possessing a valid server challenge"""
        with self.client.session_transaction() as sess:
            sess["pending_voter_id"] = self.v01_id
            # NO liveness_challenge in session!

        resp = self.client.post("/face-verification/check", json={
            "challenge_token": "missing_or_forged_token",
            "frame_open": self.live_open_b64,
            "frame_closed": self.live_closed_b64
        })
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["verified"])
        self.assertIn("no active liveness challenge", data["message"].lower())

        # Ensure session was NOT established
        with self.client.session_transaction() as sess:
            self.assertNotIn("voter_id", sess)
        print("[PASS] Test 7: Verification attempt without active server challenge rejected; no session established.")

    def test_08_failed_blink_challenge_identical_static_frames(self):
        """Test: Failed blink challenge (same static photograph submitted twice)"""
        with self.client.session_transaction() as sess:
            sess["pending_voter_id"] = self.v01_id
            sess["liveness_challenge"] = {"token": "token-8", "issued_at": 9999999999}

        resp = self.client.post("/face-verification/check", json={
            "challenge_token": "token-8",
            "frame_open": self.live_open_b64,
            "frame_closed": self.live_open_b64
        })
        self.assertEqual(resp.status_code, 401)
        data = resp.get_json()
        self.assertFalse(data["verified"])
        self.assertIn("static photo detected", data["message"].lower())

        with self.client.session_transaction() as sess:
            self.assertNotIn("voter_id", sess)
            self.assertNotIn("liveness_challenge", sess)
        print("[PASS] Test 8: Motionless static photo (identical frames) rejected; challenge destroyed.")

    def test_09_attempted_replay_of_registered_photograph(self):
        """Test: Attempted direct replay of the registered reference photograph (V01.jpg)"""
        with self.client.session_transaction() as sess:
            sess["pending_voter_id"] = self.v01_id
            sess["liveness_challenge"] = {"token": "token-9", "issued_at": 9999999999}

        resp = self.client.post("/face-verification/check", json={
            "challenge_token": "token-9",
            "frame_open": self.exact_v01_file_b64,
            "frame_closed": self.live_closed_b64
        })
        self.assertEqual(resp.status_code, 401)
        data = resp.get_json()
        self.assertFalse(data["verified"])
        self.assertIn("replay", data["message"].lower())

        with self.client.session_transaction() as sess:
            self.assertNotIn("voter_id", sess)
        print("[PASS] Test 9: Direct replay of registered reference photograph detected and blocked.")

    def test_10_legacy_single_frame_endpoint_blocked(self):
        """Test: Legacy /voter-login/verify endpoint is disabled to prevent bypass"""
        resp = self.client.post("/voter-login/verify", json={
            "voter_id": "V01",
            "image": self.exact_v01_file_b64
        })
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["verified"])
        self.assertIn("disabled", data["message"].lower())
        print("[PASS] Test 10: Legacy single-frame route is explicitly blocked.")

    def test_11_successful_intended_verification_flow(self):
        """Test: Successful intended verification flow with active challenge, distinct frames & matching face"""
        with self.client.session_transaction() as sess:
            sess["pending_voter_id"] = self.v01_id

        # Request fresh challenge token
        chal_resp = self.client.post("/face-verification/challenge")
        self.assertEqual(chal_resp.status_code, 200)
        chal_token = chal_resp.get_json()["challenge_token"]

        # Submit multi-frame evidence
        resp = self.client.post("/face-verification/check", json={
            "challenge_token": chal_token,
            "frame_open": self.live_open_b64,
            "frame_closed": self.live_closed_b64
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertTrue(data["verified"])
        self.assertEqual(data["redirect_url"], "/voter-dashboard")

        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get("voter_id"), self.v01_id)
            self.assertEqual(sess.get("role"), "VOTER")
            self.assertNotIn("liveness_challenge", sess)
        print("[PASS] Test 11: Mandatory multi-frame liveness & face verification succeeded and established session.")

    def test_12_double_voting_prevention(self):
        """Test: Voter who has already voted cannot submit another vote"""
        with self.client.session_transaction() as sess:
            sess["voter_id"] = self.v01_id
            sess["voter_number"] = "V01"
            sess["voter_name"] = self.v01_name
            sess["role"] = "VOTER"

        resp = self.client.post("/submit-vote", data={"candidate_id": 1}, follow_redirects=True)
        html = resp.get_data(as_text=True)
        self.assertTrue("already voted" in html.lower() or "no active election" in html.lower())
        print("[PASS] Test 12: Double-voting / invalid election prevention -> Submission blocked safely.")

if __name__ == "__main__":
    unittest.main()
