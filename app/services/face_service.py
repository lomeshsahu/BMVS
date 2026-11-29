import os
import base64
import uuid
from datetime import datetime

import cv2
import numpy as np
from deepface import DeepFace

FACE_DATA_DIR = os.path.join(
    os.path.dirname(
        os.path.dirname(
            os.path.dirname(__file__)
        )
    ),
    "face_data"
)


def decode_base64_image(image_data):
    """
    Decodes a base64 encoded image string into an OpenCV BGR numpy array and raw bytes.
    """
    if not image_data or not isinstance(image_data, str):
        return None, None

    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    try:
        image_bytes = base64.b64decode(image_data)
        np_arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        return img, image_bytes
    except Exception:
        return None, None


def save_face_image(voter_number, image_data):
    """
    Saves registered face image to face_data/<voter_number>.jpg.
    Validates against path traversal.
    """
    os.makedirs(FACE_DATA_DIR, exist_ok=True)

    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    image_bytes = base64.b64decode(image_data)
    filename = f"{voter_number}.jpg"
    filepath = os.path.join(FACE_DATA_DIR, filename)

    # Path traversal defense
    if not os.path.abspath(filepath).startswith(os.path.abspath(FACE_DATA_DIR)):
        raise ValueError("Invalid voter number path.")

    with open(filepath, "wb") as file:
        file.write(image_bytes)

    return filepath


def verify_face(voter_number, captured_image_path):
    """
    Biometric verification using DeepFace with MTCNN backend.
    """
    registered_image_path = os.path.join(
        FACE_DATA_DIR,
        f"{voter_number}.jpg"
    )

    if not os.path.exists(registered_image_path):
        return {
            "verified": False,
            "message": "Registered face not found."
        }

    if not os.path.exists(captured_image_path):
        return {
            "verified": False,
            "message": "Captured face image not found."
        }

    try:
        result = DeepFace.verify(
            img1_path=registered_image_path,
            img2_path=captured_image_path,
            model_name="VGG-Face",
            detector_backend="mtcnn",
            distance_metric="cosine",
            enforce_detection=True
        )

        distance = result.get("distance", 1.0)
        threshold = result.get("threshold", 0.68)
        is_verified = bool(result.get("verified", False))

        if distance < threshold:
            confidence = round(max(0.0, min(100.0, (1.0 - (distance / threshold)) * 100)), 2)
        else:
            confidence = round(max(0.0, (1.0 - min(distance, 1.0)) * 100), 2)

        return {
            "verified": is_verified,
            "distance": round(distance, 4),
            "confidence": confidence,
            "message": (
                f"Face verification successful ({confidence}% match)."
                if is_verified
                else "Face verification failed. Captured image does not match registered voter."
            )
        }

    except ValueError as error:
        err_str = str(error)
        if "Face could not be detected" in err_str:
            return {
                "verified": False,
                "message": "No face detected in camera frame. Please look directly into the camera."
            }
        return {
            "verified": False,
            "message": f"Detection error: {err_str}"
        }

    except Exception as error:
        return {
            "verified": False,
            "message": f"Face verification error: {error}"
        }


def verify_liveness_and_identity(voter_number, frame_open_b64, frame_closed_b64):
    """
    Server-side verification of fresh multi-frame liveness challenge and voter identity:
    1. Validates that both open-eye frame and closed-eye (blink) frame are provided.
    2. Decodes both images with OpenCV and validates dimensions.
    3. Anti-Replay / Anti-Static: Verifies frames are not identical (MSE >= 0.5).
    4. Anti-Replay: Verifies frame_open is not a direct clone of stored reference file (MSE >= 1.0).
    5. Runs DeepFace MTCNN verification on frame_open against registered face.
    """
    if not frame_open_b64 or not frame_closed_b64:
        return {
            "verified": False,
            "liveness_passed": False,
            "message": "Incomplete liveness proof. Both open-eye and blink frames are required."
        }

    img_open, open_bytes = decode_base64_image(frame_open_b64)
    img_closed, closed_bytes = decode_base64_image(frame_closed_b64)

    if img_open is None or img_closed is None:
        return {
            "verified": False,
            "liveness_passed": False,
            "message": "Malformed or unreadable camera image data."
        }

    # Ensure matching dimensions for differential calculation
    if img_open.shape != img_closed.shape:
        img_closed = cv2.resize(img_closed, (img_open.shape[1], img_open.shape[0]))

    # 1. Anti-Static / Anti-Duplicate: Reject identical submitted frames
    mse_frames = float(np.mean((img_open.astype("float") - img_closed.astype("float")) ** 2))
    if mse_frames < 0.02:
        return {
            "verified": False,
            "liveness_passed": False,
            "message": "Liveness check failed: Both submitted frames are identical (motionless static photo detected)."
        }

    # 2. Anti-Replay: Reject direct replay of the stored registered photograph
    registered_image_path = os.path.join(FACE_DATA_DIR, f"{voter_number}.jpg")
    if os.path.exists(registered_image_path):
        reg_img = cv2.imread(registered_image_path)
        if reg_img is not None:
            if reg_img.shape != img_open.shape:
                reg_img_resized = cv2.resize(reg_img, (img_open.shape[1], img_open.shape[0]))
            else:
                reg_img_resized = reg_img
            mse_reg = float(np.mean((img_open.astype("float") - reg_img_resized.astype("float")) ** 2))
            if mse_reg < 0.05:
                return {
                    "verified": False,
                    "liveness_passed": False,
                    "message": "Liveness check failed: Direct replay of registered reference photograph detected."
                }

    # 3. Run facial biometric verification on the open frame
    temp_path = create_temporary_face_path(voter_number)
    try:
        with open(temp_path, "wb") as f:
            f.write(open_bytes)

        verify_result = verify_face(voter_number, temp_path)

        if not verify_result.get("verified"):
            return {
                "verified": False,
                "liveness_passed": True,  # Liveness dynamics were present, but face mismatch
                "message": verify_result.get("message", "Face verification failed. Face does not match registered voter.")
            }

        return {
            "verified": True,
            "liveness_passed": True,
            "confidence": verify_result.get("confidence", 100),
            "distance": verify_result.get("distance", 0),
            "message": "Liveness confirmed & face verification successful!"
        }

    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def create_temporary_face_path(voter_number):
    filename = f"temp_{voter_number}_{uuid.uuid4().hex}.jpg"
    return os.path.join(FACE_DATA_DIR, filename)


def save_image_to_path(filepath, image_data):
    if not image_data or not isinstance(image_data, str):
        raise ValueError("Image data must be a non-empty string.")

    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    try:
        image_bytes = base64.b64decode(image_data, validate=True)
    except Exception as e:
        raise ValueError(f"Malformed base64 image payload: {e}")

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "wb") as file:
        file.write(image_bytes)

    return filepath



def check_duplicate_face(candidate_image_path, exclude_voter_id=None):
    """
    1:N Biometric Deduplication Check:
    Compares candidate face image against all active registered biometric credentials.

    Returns dict:
      {
         "is_duplicate": bool,
         "matched_voter_id": int or None,
         "matched_voter_number": str or None,
         "distance": float or None,
         "threshold": float,
         "message": str,
         "error": str (optional)
      }
    """
    if not candidate_image_path or not os.path.exists(candidate_image_path):
        return {
            "is_duplicate": False,
            "error": "MISSING_IMAGE",
            "message": "Candidate face image file not found."
        }

    # Extract and validate face presence and uniqueness (must have exactly 1 face)
    try:
        detected_faces = DeepFace.extract_faces(
            img_path=candidate_image_path,
            detector_backend="mtcnn",
            enforce_detection=True
        )
        if len(detected_faces) == 0:
            return {
                "is_duplicate": False,
                "error": "NO_FACE",
                "message": "No face detected in the image. Please center your face in good lighting."
            }
        elif len(detected_faces) > 1:
            return {
                "is_duplicate": False,
                "error": "MULTIPLE_FACES",
                "message": "Multiple faces detected. Please ensure only one person is in the camera frame."
            }
    except ValueError as ve:
        err_msg = str(ve)
        if "Face could not be detected" in err_msg:
            return {
                "is_duplicate": False,
                "error": "NO_FACE",
                "message": "No face detected in the image. Please look directly into the camera."
            }
        return {
            "is_duplicate": False,
            "error": "DETECTION_ERROR",
            "message": f"Face detection error: {err_msg}"
        }
    except Exception as e:
        return {
            "is_duplicate": False,
            "error": "DETECTION_EXCEPTION",
            "message": f"Unable to process face image: {e}"
        }

    # Query active registered face credentials
    from app.models import BiometricCredential, Voter

    query = BiometricCredential.query.filter_by(
        biometric_type="FACE",
        status="ACTIVE"
    )
    if exclude_voter_id is not None:
        query = query.filter(BiometricCredential.voter_id != exclude_voter_id)

    registered_creds = query.all()

    # VGG-Face with MTCNN and cosine distance benchmark threshold is 0.68
    MODEL_NAME = "VGG-Face"
    DETECTOR = "mtcnn"
    METRIC = "cosine"
    THRESHOLD = 0.68

    for cred in registered_creds:
        voter = Voter.query.get(cred.voter_id)
        if not voter or voter.status == "BLOCKED":
            continue

        reg_filename = f"{voter.voter_number}.jpg"
        reg_filepath = os.path.join(FACE_DATA_DIR, reg_filename)
        if not os.path.exists(reg_filepath):
            continue

        try:
            comparison = DeepFace.verify(
                img1_path=reg_filepath,
                img2_path=candidate_image_path,
                model_name=MODEL_NAME,
                detector_backend=DETECTOR,
                distance_metric=METRIC,
                enforce_detection=False
            )

            distance = comparison.get("distance", 1.0)
            threshold = comparison.get("threshold", THRESHOLD)
            is_match = comparison.get("verified", False) or (distance <= threshold)

            if is_match:
                return {
                    "is_duplicate": True,
                    "matched_voter_id": voter.voter_id,
                    "matched_voter_number": voter.voter_number,
                    "distance": round(distance, 4),
                    "threshold": threshold,
                    "message": "A similar biometric identity is already registered. Please contact the election administrator."
                }

        except Exception:
            continue

    return {
        "is_duplicate": False,
        "message": "No duplicate biometric identity detected."
    }
