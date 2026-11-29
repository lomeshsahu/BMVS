"""
Indian General Election Age Eligibility Service
================================================
Implements statutory age eligibility rules based on Indian Election Law:
1. Voter Eligibility:
   - Minimum Age: 18 years.
   - Reference Date: Statutory Electoral Roll Qualifying Date under Section 14(b)
     of the Representation of the People Act, 1950 (as amended by Act 32 of 2021).
   - Statutory Qualifying Dates: 1st January, 1st April, 1st July, 1st October.
2. Candidate Eligibility:
   - Minimum Age: 25 years (Lok Sabha and State Legislative Assembly).
   - Reference Date: Date fixed for the Scrutiny of Nominations under Article 84(b) / 173(b)
     of the Constitution of India read with Section 36(2)(a) of the Representation
     of the People Act, 1951.
"""

from datetime import date, datetime
from typing import Optional, Tuple, Union, Any


# =============================================================================
# STATUTORY AGE CONSTANTS
# =============================================================================
VOTER_MIN_AGE_YEARS = 18
CANDIDATE_MIN_AGE_YEARS = 25


def calculate_exact_age(dob: date, reference_date: date) -> int:
    """
    Calculates exact completed years between date_of_birth and reference_date.
    Properly handles leap-year birthdays (Feb 29).

    In common law and Section 4 of the Indian Majority Act, 1875:
    A person completes a year of age at the beginning of the anniversary of their birth.
    For Feb 29 births in non-leap years, the 18th/25th solar year is completed on March 1st.

    Returns:
        Exact completed years as an integer.
        Returns -1 if dob is in the future relative to reference_date.
    """
    if not isinstance(dob, date) or not isinstance(reference_date, date):
        raise TypeError("Both dob and reference_date must be datetime.date instances")

    if dob > reference_date:
        return -1

    # Check whether anniversary has occurred in the reference year
    has_had_birthday = (reference_date.month, reference_date.day) >= (dob.month, dob.day)
    age = reference_date.year - dob.year
    if not has_had_birthday:
        age -= 1

    return age


def parse_date(date_val: Union[str, date, datetime, None]) -> Optional[date]:
    """
    Safely converts a string (YYYY-MM-DD), date, or datetime into a datetime.date object.
    Returns None if empty or invalid.
    """
    if date_val is None:
        return None
    if isinstance(date_val, datetime):
        return date_val.date()
    if isinstance(date_val, date):
        return date_val
    if isinstance(date_val, str):
        date_str = date_val.strip()
        if not date_str:
            return None
        # Try ISO format (YYYY-MM-DD)
        for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y"):
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
    return None


# =============================================================================
# VOTER QUALIFYING DATE & VALIDATION
# =============================================================================

def get_voter_qualifying_date(election: Any = None, current_date: Optional[date] = None) -> date:
    """
    Determines the applicable statutory qualifying date for voter registration.
    Under Section 14(b) of the Representation of the People Act, 1950 (amended in 2021),
    the statutory qualifying dates are 1st January, 1st April, 1st July, and 1st October.

    Priority:
    1. Explicit `voter_qualifying_date` on the election object/dict (if set).
    2. January 1st of the election's scheduled year (`start_date.year`).
    3. January 1st of the current calendar year for general electoral registration.
    """
    if current_date is None:
        current_date = date.today()

    # 1. Check if election object has explicit voter_qualifying_date
    if election is not None:
        explicit_date = getattr(election, "voter_qualifying_date", None)
        if explicit_date is None and isinstance(election, dict):
            explicit_date = election.get("voter_qualifying_date")
        parsed_explicit = parse_date(explicit_date)
        if parsed_explicit:
            return parsed_explicit

        # 2. Check election start_date
        start_date = getattr(election, "start_date", None)
        if start_date is None and isinstance(election, dict):
            start_date = election.get("start_date")
        parsed_start = parse_date(start_date)
        if parsed_start:
            # Under standard electoral roll practice, qualifying date is Jan 1 of election year
            return date(parsed_start.year, 1, 1)

    # 3. Default to January 1st of the current calendar year
    return date(current_date.year, 1, 1)


def validate_voter_eligibility(
    dob_input: Union[str, date, None],
    qualifying_date: Optional[date] = None,
    election: Any = None,
    current_date: Optional[date] = None
) -> Tuple[bool, str, int]:
    """
    Validates voter age eligibility under Indian Election Law (Representation of the People Act, 1950).

    Returns:
        (is_eligible: bool, message: str, calculated_age: int)
    """
    if current_date is None:
        current_date = date.today()

    if not dob_input:
        return False, "Date of birth is required to verify voter eligibility.", 0

    dob = parse_date(dob_input)
    if dob is None:
        return False, "Invalid date of birth format. Please enter date as YYYY-MM-DD.", 0

    # Prevent future date of birth relative to current date
    if dob > current_date:
        return False, f"Date of birth cannot be in the future (today is {current_date.strftime('%d-%m-%Y')}).", -1

    # Determine applicable voter qualifying date
    if qualifying_date is None:
        qualifying_date = get_voter_qualifying_date(election=election, current_date=current_date)

    age = calculate_exact_age(dob, qualifying_date)

    if age < VOTER_MIN_AGE_YEARS:
        return (
            False,
            f"Voter registration rejected: You must be at least {VOTER_MIN_AGE_YEARS} years old on the "
            f"qualifying date ({qualifying_date.strftime('%d-%m-%Y')}) under Section 14(b) of the "
            f"Representation of the People Act, 1950. Calculated age: {age} year(s).",
            age
        )

    return (
        True,
        f"Voter is eligible: Age {age} years on electoral roll qualifying date ({qualifying_date.strftime('%d-%m-%Y')}).",
        age
    )


# =============================================================================
# CANDIDATE SCRUTINY DATE & VALIDATION
# =============================================================================

def get_candidate_scrutiny_date(election: Any = None, current_date: Optional[date] = None) -> date:
    """
    Determines the applicable date for scrutiny of nomination papers.
    Under Article 84(b) / Article 173(b) of the Constitution of India and
    Section 36(2)(a) of the Representation of the People Act, 1951,
    candidate age qualification (minimum 25 years) is determined strictly on the
    date fixed for the scrutiny of nominations.

    Priority:
    1. Explicit `scrutiny_date` on the election object/dict (if set).
    2. Scheduled polling commencement (`start_date`) as the statutory upper bound.
    3. Current date if election is not available.
    """
    if current_date is None:
        current_date = date.today()

    if election is not None:
        explicit_date = getattr(election, "scrutiny_date", None)
        if explicit_date is None and isinstance(election, dict):
            explicit_date = election.get("scrutiny_date")
        parsed_explicit = parse_date(explicit_date)
        if parsed_explicit:
            return parsed_explicit

        start_date = getattr(election, "start_date", None)
        if start_date is None and isinstance(election, dict):
            start_date = election.get("start_date")
        parsed_start = parse_date(start_date)
        if parsed_start:
            return parsed_start

    return current_date


def validate_candidate_eligibility(
    dob_input: Union[str, date, None],
    scrutiny_date: Optional[date] = None,
    election: Any = None,
    current_date: Optional[date] = None
) -> Tuple[bool, str, int]:
    """
    Validates candidate age eligibility under Article 84(b)/173(b) of the Constitution
    of India and Section 36(2)(a) of the Representation of the People Act, 1951.

    Returns:
        (is_eligible: bool, message: str, calculated_age: int)
    """
    if current_date is None:
        current_date = date.today()

    if not dob_input:
        return False, "Candidate date of birth is required to verify statutory age eligibility.", 0

    dob = parse_date(dob_input)
    if dob is None:
        return False, "Invalid candidate date of birth format. Please enter date as YYYY-MM-DD.", 0

    # Prevent future date of birth relative to current date
    if dob > current_date:
        return False, f"Candidate date of birth cannot be in the future (today is {current_date.strftime('%d-%m-%Y')}).", -1

    # Determine applicable nomination scrutiny date
    if scrutiny_date is None:
        scrutiny_date = get_candidate_scrutiny_date(election=election, current_date=current_date)

    age = calculate_exact_age(dob, scrutiny_date)

    if age < CANDIDATE_MIN_AGE_YEARS:
        return (
            False,
            f"Candidate nomination rejected: Candidate must have attained at least {CANDIDATE_MIN_AGE_YEARS} years "
            f"of age on the date of scrutiny of nomination papers ({scrutiny_date.strftime('%d-%m-%Y')}) under "
            f"Article 84(b)/173(b) of the Constitution of India and Section 36(2)(a) of the Representation of "
            f"the People Act, 1951. Calculated age: {age} year(s).",
            age
        )

    return (
        True,
        f"Candidate is eligible: Age {age} years on nomination scrutiny date ({scrutiny_date.strftime('%d-%m-%Y')}).",
        age
    )
