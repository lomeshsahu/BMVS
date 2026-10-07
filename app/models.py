from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


# =============================================================================
# VERSION 2 MODELS
# =============================================================================

class Admin(db.Model):
    """
    Version 2 Administrator Account model.
    Replaces admin authentication previously residing in the legacy 'users' table.
    """
    __tablename__ = "admins"

    admin_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=True)
    email = db.Column(db.String(100), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.Enum("ACTIVE", "INACTIVE"), default="ACTIVE")

    def __repr__(self):
        return f"<Admin {self.username} (ID: {self.admin_id})>"


class BiometricCredential(db.Model):
    """
    Version 2 Biometric Credential model.
    Stores biometric reference data (FACE file paths or future FINGERPRINT templates)
    associated with a registered voter.
    """
    __tablename__ = "biometric_credentials"

    biometric_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    voter_id = db.Column(
        db.Integer,
        db.ForeignKey("voters.voter_id"),
        nullable=False
    )
    biometric_type = db.Column(
        db.Enum("FACE", "FINGERPRINT"),
        nullable=False
    )
    # Storage reference path (e.g. face_data/<voter_number>.jpg)
    biometric_data = db.Column(db.Text, nullable=False)
    registered_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.Enum("ACTIVE", "INACTIVE"), default="ACTIVE")

    voter = db.relationship(
        "Voter",
        back_populates="biometric_credentials"
    )

    def __repr__(self):
        return f"<BiometricCredential {self.biometric_type} for Voter {self.voter_id}>"


class VotingStatus(db.Model):
    """
    Version 2 Voter Participation model.
    Tracks whether a voter has cast a vote in a specific election.
    Decoupled from candidates to guarantee absolute ballot secrecy.
    """
    __tablename__ = "voting_status"
    __table_args__ = (
        db.UniqueConstraint("voter_id", "election_id", name="uq_voter_election"),
    )

    status_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    voter_id = db.Column(
        db.Integer,
        db.ForeignKey("voters.voter_id"),
        nullable=False
    )
    election_id = db.Column(
        db.Integer,
        db.ForeignKey("elections.election_id"),
        nullable=False
    )
    has_voted = db.Column(db.Boolean, default=False, nullable=False)
    voted_at = db.Column(db.DateTime, nullable=True)

    voter = db.relationship(
        "Voter",
        back_populates="voting_statuses"
    )
    election = db.relationship(
        "Election",
        back_populates="voting_statuses"
    )

    def __repr__(self):
        return f"<VotingStatus Voter: {self.voter_id}, Election: {self.election_id}, Voted: {self.has_voted}>"


class Ballot(db.Model):
    """
    Version 2 Anonymous Ballot model.
    Records a vote for a candidate in an election.
    CONTAINS NO VOTER ID to ensure constitutional ballot secrecy.
    """
    __tablename__ = "ballots"

    ballot_id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    election_id = db.Column(
        db.Integer,
        db.ForeignKey("elections.election_id"),
        nullable=False
    )
    candidate_id = db.Column(
        db.Integer,
        db.ForeignKey("candidates.candidate_id"),
        nullable=False
    )
    ballot_token = db.Column(db.String(128), unique=True, nullable=False)
    cast_at = db.Column(db.DateTime, default=datetime.utcnow)

    election = db.relationship(
        "Election",
        back_populates="ballots"
    )
    candidate = db.relationship(
        "Candidate",
        back_populates="ballots"
    )

    def __repr__(self):
        return f"<Ballot ID: {self.ballot_id}, Election: {self.election_id}, Candidate: {self.candidate_id}>"


class Voter(db.Model):
    """
    Voter entity model.
    Updated with Version 2 relationships (biometric_credentials, voting_statuses)
    while preserving Version 1 columns and legacy relationships.
    """
    __tablename__ = "voters"

    voter_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    voter_number = db.Column(db.String(50), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    date_of_birth = db.Column(db.Date)
    gender = db.Column(db.String(20))
    mobile = db.Column(db.String(15))
    address = db.Column(db.String(255))

    status = db.Column(
        db.Enum("PENDING", "VERIFIED", "BLOCKED"),
        default="PENDING"
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Version 2 Relationships
    biometric_credentials = db.relationship(
        "BiometricCredential",
        back_populates="voter",
        cascade="all, delete-orphan"
    )

    voting_statuses = db.relationship(
        "VotingStatus",
        back_populates="voter",
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Voter {self.voter_number} ({self.full_name})>"


class Election(db.Model):
    """
    Election entity model.
    """
    __tablename__ = "elections"

    election_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    election_name = db.Column(
        db.String(150),
        nullable=False
    )

    description = db.Column(db.Text)

    start_date = db.Column(
        db.DateTime,
        nullable=False
    )

    end_date = db.Column(
        db.DateTime,
        nullable=False
    )

    status = db.Column(
        db.Enum("UPCOMING", "ACTIVE", "COMPLETED"),
        default="UPCOMING"
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    candidates = db.relationship(
        "Candidate",
        back_populates="election",
        cascade="all, delete-orphan"
    )

    # Version 2 Relationships
    voting_statuses = db.relationship(
        "VotingStatus",
        back_populates="election",
        cascade="all, delete-orphan"
    )

    ballots = db.relationship(
        "Ballot",
        back_populates="election",
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Election {self.election_name} ({self.status})>"


class Candidate(db.Model):
    """
    Candidate entity model.
    """
    __tablename__ = "candidates"

    candidate_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    election_id = db.Column(
        db.Integer,
        db.ForeignKey("elections.election_id"),
        nullable=False
    )

    candidate_name = db.Column(
        db.String(100),
        nullable=False
    )

    party_name = db.Column(
        db.String(100)
    )

    symbol = db.Column(
        db.String(255)
    )

    description = db.Column(
        db.Text
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    election = db.relationship(
        "Election",
        back_populates="candidates"
    )

    # Version 2 Relationship
    ballots = db.relationship(
        "Ballot",
        back_populates="candidate",
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Candidate {self.candidate_name} ({self.party_name})>"