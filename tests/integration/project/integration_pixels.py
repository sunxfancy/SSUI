from pathlib import Path
import time

from PIL import ImageOps
from ssui import Image


def transform(image):
    pixels = image._image
    if pixels.width < 2:
        raise ValueError("Image must be at least two pixels wide")
    # Hold the only executor for the queue test until the client releases it.
    gate = Path(__file__).with_name("hold")
    deadline = time.monotonic() + 30
    while gate.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("Queue test did not release the executor")
        time.sleep(0.05)
    return Image(ImageOps.invert(pixels.crop((0, 0, 2, 1))))
