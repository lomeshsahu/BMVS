import os
import base64
import uuid

from datetime import datetime

from deepface import DeepFace



FACE_DATA_DIR = os.path.join(
    os.path.dirname(
        os.path.dirname(
            os.path.dirname(__file__)
        )
    ),
    "face_data"
)


def save_face_image(voter_number, image_data):

    # Create face_data directory if it doesn't exist
    os.makedirs(FACE_DATA_DIR, exist_ok=True)

    # Remove base64 header
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    # Decode image
    image_bytes = base64.b64decode(image_data)

    # File name
    filename = f"{voter_number}.jpg"

    filepath = os.path.join(
        FACE_DATA_DIR,
        filename
    )

    # Save image
    with open(filepath, "wb") as file:
        file.write(image_bytes)

    return filepath


def verify_face(voter_number, captured_image_path):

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
            detector_backend="opencv",
            distance_metric="cosine",
            enforce_detection=True
        )

        return {
            "verified": result["verified"],
            "distance": result["distance"],
            "confidence": result.get("confidence", 0),
            "message": (
                "Face verification successful."
                if result["verified"]
                else "Face verification failed."
            )
        }

    except Exception as error:

        return {
            "verified": False,
            "message": f"Face verification error: {error}"
        }


def create_temporary_face_path(voter_number):

    filename = f"temp_{voter_number}_{uuid.uuid4().hex}.jpg"

    return os.path.join(
        FACE_DATA_DIR,
        filename
    )

def save_image_to_path(filepath, image_data):

    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    image_bytes = base64.b64decode(image_data)

    os.makedirs(
        os.path.dirname(filepath),
        exist_ok=True
    )

    with open(filepath, "wb") as file:
        file.write(image_bytes)

    return filepath