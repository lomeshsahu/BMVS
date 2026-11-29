"""
Unit and Integration Test Suite: Indian General Election Age Eligibility Rules
==============================================================================
Tests statutory requirements:
1. Voter eligibility:
   - Minimum age: 18 years on electoral roll qualifying date (RP Act 1950, Sec 14(b))
   - 17 years old -> REJECT
   - Exactly 18 years old on qualifying date -> ACCEPT
   - 18 years and older -> ACCEPT
   - Invalid or future DOB -> REJECT
2. Candidate eligibility:
   - Minimum age: 25 years on nomination scrutiny date (Article 84(b)/173(b) & RP Act 1951, Sec 36(2)(a))
   - 24 years old on scrutiny date -> REJECT
   - Exactly 25 years old on scrutiny date -> ACCEPT
   - 25 years and older -> ACCEPT
   - Invalid or future DOB -> REJECT
3. Leap-year birthday handling:
   - Feb 29 edge cases correctly calculated across common and leap years.
4. Flask Route & Client integration:
   - Frontend form requirements and backend rejection of ineligible submissions.
"""

import sys
import os
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from app.models import db, Election, Candidate, Voter
from app.services.eligibility_service import (
    calculate_exact_age,
    get_voter_qualifying_date,
    get_candidate_scrutiny_date,
    validate_voter_eligibility,
    validate_candidate_eligibility,
    parse_date
)


class TestAgeEligibility(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.app.config["WTF_CSRF_ENABLED"] = False
        cls.client = cls.app.test_client()

    # =========================================================================
    # 1. VOTER ELIGIBILITY UNIT TESTS
    # =========================================================================

    def test_voter_17_years_old_rejected(self):
        """Voter: 17 years old on qualifying date must be REJECTED."""
        qualifying_date = date(2026, 1, 1)
        today = date(2026, 11, 3)

        # Born 1 day after the 18-year cutoff (17 years, 364 days old)
        dob = "2008-01-02"
        is_ok, msg, age = validate_voter_eligibility(
            dob, qualifying_date=qualifying_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertEqual(age, 17)
        self.assertIn("at least 18 years old", msg)
        self.assertIn("Representation of the People Act, 1950", msg)

    def test_voter_exactly_18_years_old_accepted(self):
        """Voter: Exactly 18 years old on qualifying date must be ACCEPTED."""
        qualifying_date = date(2026, 1, 1)
        today = date(2026, 11, 3)

        # Born exactly 18 years prior to qualifying date
        dob = "2008-01-01"
        is_ok, msg, age = validate_voter_eligibility(
            dob, qualifying_date=qualifying_date, current_date=today
        )
        self.assertTrue(is_ok)
        self.assertEqual(age, 18)
        self.assertIn("Voter is eligible", msg)

    def test_voter_18_years_and_older_accepted(self):
        """Voter: 18 years and older must be ACCEPTED."""
        qualifying_date = date(2026, 1, 1)
        today = date(2026, 11, 3)

        # Born in 2000 (26 years old)
        dob = "2000-05-15"
        is_ok, msg, age = validate_voter_eligibility(
            dob, qualifying_date=qualifying_date, current_date=today
        )
        self.assertTrue(is_ok)
        self.assertEqual(age, 25)
        self.assertIn("Voter is eligible", msg)

    def test_voter_future_and_invalid_dob_rejected(self):
        """Voter: Future and invalid DOB must be REJECTED."""
        qualifying_date = date(2026, 1, 1)
        today = date(2026, 11, 3)

        # Future DOB
        is_ok, msg, age = validate_voter_eligibility(
            "2027-05-10", qualifying_date=qualifying_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertIn("cannot be in the future", msg)

        # Invalid format
        is_ok, msg, age = validate_voter_eligibility(
            "not-a-date", qualifying_date=qualifying_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertIn("Invalid date of birth format", msg)

        # Missing DOB
        is_ok, msg, age = validate_voter_eligibility(
            "", qualifying_date=qualifying_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertIn("Date of birth is required", msg)

    # =========================================================================
    # 2. CANDIDATE ELIGIBILITY UNIT TESTS
    # =========================================================================

    def test_candidate_24_years_old_rejected(self):
        """Candidate: 24 years old on scrutiny date must be REJECTED."""
        scrutiny_date = date(2026, 8, 1)
        today = date(2026, 11, 3)

        # Born 1 day after the 25-year cutoff (24 years, 364 days old)
        dob = "2001-08-02"
        is_ok, msg, age = validate_candidate_eligibility(
            dob, scrutiny_date=scrutiny_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertEqual(age, 24)
        self.assertIn("at least 25 years of age", msg)
        self.assertIn("Article 84(b)/173(b)", msg)
        self.assertIn("Section 36(2)(a)", msg)

    def test_candidate_exactly_25_years_old_accepted(self):
        """Candidate: Exactly 25 years old on scrutiny date must be ACCEPTED."""
        scrutiny_date = date(2026, 8, 1)
        today = date(2026, 11, 3)

        # Born exactly 25 years before scrutiny date
        dob = "2001-08-01"
        is_ok, msg, age = validate_candidate_eligibility(
            dob, scrutiny_date=scrutiny_date, current_date=today
        )
        self.assertTrue(is_ok)
        self.assertEqual(age, 25)
        self.assertIn("Candidate is eligible", msg)

    def test_candidate_25_years_and_older_accepted(self):
        """Candidate: 25 years and older must be ACCEPTED."""
        scrutiny_date = date(2026, 8, 1)
        today = date(2026, 11, 3)

        dob = "1990-03-12"
        is_ok, msg, age = validate_candidate_eligibility(
            dob, scrutiny_date=scrutiny_date, current_date=today
        )
        self.assertTrue(is_ok)
        self.assertEqual(age, 36)
        self.assertIn("Candidate is eligible", msg)

    def test_candidate_future_and_invalid_dob_rejected(self):
        """Candidate: Future and invalid DOB must be REJECTED."""
        scrutiny_date = date(2026, 8, 1)
        today = date(2026, 11, 3)

        # Future DOB
        is_ok, msg, age = validate_candidate_eligibility(
            "2028-01-01", scrutiny_date=scrutiny_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertIn("cannot be in the future", msg)

        # Invalid format
        is_ok, msg, age = validate_candidate_eligibility(
            "invalid", scrutiny_date=scrutiny_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertIn("Invalid candidate date of birth format", msg)

        # Missing DOB
        is_ok, msg, age = validate_candidate_eligibility(
            None, scrutiny_date=scrutiny_date, current_date=today
        )
        self.assertFalse(is_ok)
        self.assertIn("Candidate date of birth is required", msg)

    # =========================================================================
    # 3. LEAP-YEAR BIRTHDAY HANDLING
    # =========================================================================

    def test_leap_year_birthday_calculations(self):
        """Handle Feb 29 leap-year birthdays accurately across common and leap years."""
        # Born on leap day: 2004-02-29
        dob_leap = date(2004, 2, 29)

        # Non-leap year 2022: on Feb 28, person has completed 17 years (1 day short)
        self.assertEqual(calculate_exact_age(dob_leap, date(2022, 2, 28)), 17)

        # Non-leap year 2022: on March 1, person has attained 18 years
        self.assertEqual(calculate_exact_age(dob_leap, date(2022, 3, 1)), 18)

        # Leap year 2024: on Feb 29 (20th birthday), person has attained 20 years
        self.assertEqual(calculate_exact_age(dob_leap, date(2024, 2, 29)), 20)

        # Candidate born 2004-02-29:
        # Non-leap year 2029: on Feb 28, age is 24 (1 day short) -> REJECT
        is_ok, _, age = validate_candidate_eligibility(
            dob_leap, scrutiny_date=date(2029, 2, 28), current_date=date(2029, 3, 15)
        )
        self.assertFalse(is_ok)
        self.assertEqual(age, 24)

        # Non-leap year 2029: on March 1, age is exactly 25 -> ACCEPT
        is_ok, _, age = validate_candidate_eligibility(
            dob_leap, scrutiny_date=date(2029, 3, 1), current_date=date(2029, 3, 15)
        )
        self.assertTrue(is_ok)
        self.assertEqual(age, 25)

    # =========================================================================
    # 4. FLASK ROUTE INTEGRATION TESTS
    # =========================================================================

    def test_voter_registration_route_rejects_underage_json(self):
        """POST /voter-register with 17yo must return HTTP 400 with statutory error."""
        resp = self.client.post(
            "/voter-register",
            json={
                "voter_number": "TEST_UNDERAGE_01",
                "full_name": "Underage Voter",
                "date_of_birth": "2009-06-15"  # 16 years old
            }
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("must be at least 18 years old", data["message"])
        self.assertIn("Representation of the People Act, 1950", data["message"])

    def test_voter_registration_route_rejects_future_dob(self):
        """POST /voter-register with future DOB must return HTTP 400."""
        resp = self.client.post(
            "/voter-register",
            json={
                "voter_number": "TEST_FUTURE_01",
                "full_name": "Future Voter",
                "date_of_birth": "2029-01-01"
            }
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("cannot be in the future", data["message"])

    def test_admin_candidate_route_rejects_underage_candidate(self):
        """POST /admin/candidates with 24yo candidate must reject with flash message."""
        with self.client.session_transaction() as sess:
            sess["admin_id"] = 1
            sess["role"] = "ADMIN"

        # Find any existing election
        with self.app.app_context():
            election = Election.query.first()
            self.assertIsNotNone(election)
            elec_id = election.election_id

        # Submit candidate born in 2005 (age ~21 on scrutiny date, less than 25)
        resp = self.client.post(
            "/admin/candidates",
            data={
                "election_id": elec_id,
                "candidate_name": "Underage Test Candidate",
                "date_of_birth": "2005-01-01",
                "party_name": "Test Party",
                "symbol": "⭐",
                "description": "Test"
            },
            follow_redirects=True
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"at least 25 years", resp.data)
        self.assertIn(b"Article 84(b)/173(b)", resp.data)


if __name__ == "__main__":
    unittest.main()
