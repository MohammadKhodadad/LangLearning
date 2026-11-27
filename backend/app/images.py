import base64
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from pydantic import TypeAdapter

from .schemas import LessonImage

IMAGE_ROOT = Path(__file__).resolve().parents[2] / "resources" / "images"


@lru_cache
def load_images() -> dict[str, LessonImage]:
    manifest = json.loads((IMAGE_ROOT / "sources.json").read_text(encoding="utf-8"))
    images = TypeAdapter(list[LessonImage]).validate_python(manifest["images"])
    catalog = {image.id: image for image in images}
    if len(catalog) != len(images):
        raise ValueError("Duplicate task image ID")
    for image in images:
        image_bytes(image)
    return catalog


def image_bytes(image: LessonImage) -> bytes:
    data = (IMAGE_ROOT / image.filename).read_bytes()
    if not data.startswith(b"\xff\xd8\xff") or hashlib.sha256(data).hexdigest() != image.sha256:
        raise ValueError(f"Task photo failed integrity verification: {image.id}")
    return data


def image_data_url(image: LessonImage) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(image_bytes(image)).decode("ascii")
