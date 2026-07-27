import base64

import httpx
import fitz  
import cv2
import numpy as np


MIN_FIGURE_WIDTH = 200
MIN_FIGURE_HEIGHT = 150
MAX_FIGURES = 12


_FACE_CASCADE = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)
MAX_FACE_AREA_RATIO = 0.15  


def _looks_like_a_person_photo(image_bytes: bytes) -> bool:
    try:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return False  

        faces = _FACE_CASCADE.detectMultiScale(
            img, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
        )
        if len(faces) == 0:
            return False

        image_area = img.shape[0] * img.shape[1]
        return any((w * h) / image_area >= MAX_FACE_AREA_RATIO for (x, y, w, h) in faces)
    except Exception:
        return False  


def extract_figures_from_pdf(pdf_url: str) -> list[dict]:
    """
    Downloads the given PDF and extracts embedded images that look like
    real figures (filtered by size). Returns each as a base64 data URL —
    fine for a handful of images per request; revisit with disk/CDN
    storage + caching if this endpoint gets heavy traffic.
    """
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        response = client.get(pdf_url)
        response.raise_for_status()
        pdf_bytes = response.content

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    figures = []

    for page_index in range(len(doc)):
        page = doc[page_index]
        for img in page.get_images(full=True):
            xref = img[0]
            base_image = doc.extract_image(xref)
            width = base_image.get("width", 0)
            height = base_image.get("height", 0)

            if width < MIN_FIGURE_WIDTH or height < MIN_FIGURE_HEIGHT:
                continue

            image_bytes = base_image["image"]

            if _looks_like_a_person_photo(image_bytes):
                continue

            ext = base_image.get("ext", "png")
            encoded = base64.b64encode(image_bytes).decode("ascii")

            figures.append({
                "page": page_index + 1,
                "width": width,
                "height": height,
                "data_url": f"data:image/{ext};base64,{encoded}",
            })

            if len(figures) >= MAX_FIGURES:
                doc.close()
                return figures

    doc.close()
    return figures