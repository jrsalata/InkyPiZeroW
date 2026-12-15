import os
import logging
import hashlib
from io import BytesIO

import requests
from PIL import Image, ImageEnhance, ImageOps, ImageFilter

logger = logging.getLogger(__name__)

DEFAULT_RENDERER_URL = "http://127.0.0.1:8000"


def _get_renderer_url(path):
    base_url = os.getenv("INKYPI_RENDERER_URL", DEFAULT_RENDERER_URL).rstrip("/")
    return f"{base_url}{path}"


def _open_response_image(response):
    image = Image.open(BytesIO(response.content))
    image.load()
    return image

def get_image(image_url):
    response = requests.get(image_url, timeout=30)
    img = None
    if 200 <= response.status_code < 300 or response.status_code == 304:
        img = Image.open(BytesIO(response.content))
    else:
        logger.error(f"Received non-200 response from {image_url}: status_code: {response.status_code}")
    return img

def change_orientation(image, orientation, inverted=False):
    if orientation == 'horizontal':
        angle = 0
    elif orientation == 'vertical':
        angle = 90

    if inverted:
        angle = (angle + 180) % 360

    return image.rotate(angle, expand=1)

def resize_image(image, desired_size, image_settings=[]):
    img_width, img_height = image.size
    desired_width, desired_height = desired_size
    desired_width, desired_height = int(desired_width), int(desired_height)

    img_ratio = img_width / img_height
    desired_ratio = desired_width / desired_height

    keep_width = "keep-width" in image_settings

    x_offset, y_offset = 0,0
    new_width, new_height = img_width,img_height
    # Step 1: Determine crop dimensions
    desired_ratio = desired_width / desired_height
    if img_ratio > desired_ratio:
        # Image is wider than desired aspect ratio
        new_width = int(img_height * desired_ratio)
        if not keep_width:
            x_offset = (img_width - new_width) // 2
    else:
        # Image is taller than desired aspect ratio
        new_height = int(img_width / desired_ratio)
        if not keep_width:
            y_offset = (img_height - new_height) // 2

    # Step 2: Crop the image
    image = image.crop((x_offset, y_offset, x_offset + new_width, y_offset + new_height))

    # Step 3: Resize to the exact desired dimensions (if necessary)
    return image.resize((desired_width, desired_height), Image.LANCZOS)

def apply_image_enhancement(img, image_settings={}):
    # Convert image to RGB mode if necessary for enhancement operations
    # ImageEnhance requires RGB mode for operations like blend
    if img.mode not in ('RGB', 'L'):
        img = img.convert('RGB')

    # Each enhance() call blends over the full image, so skip factors of 1.0
    # (the no-op default) to avoid wasted full-frame passes on low-resource devices.
    enhancements = [
        (ImageEnhance.Brightness, image_settings.get("brightness", 1.0)),
        (ImageEnhance.Contrast, image_settings.get("contrast", 1.0)),
        (ImageEnhance.Color, image_settings.get("saturation", 1.0)),
        (ImageEnhance.Sharpness, image_settings.get("sharpness", 1.0)),
    ]
    for enhancer, factor in enhancements:
        if factor != 1.0:
            img = enhancer(img).enhance(factor)

    return img

def compute_image_hash(image):
    """Compute SHA-256 hash of an image."""
    image = image.convert("RGB")
    img_bytes = image.tobytes()
    return hashlib.sha256(img_bytes).hexdigest()


def take_screenshot_html(html_str, dimensions, timeout_ms=None):
    try:
        width, height = dimensions
        upload_url = _get_renderer_url(f"/upload/{width}/{height}")
        timeout_seconds = (timeout_ms or 30000) / 1000

        files = {
            "file": ("render.html", html_str.encode("utf-8"), "text/html")
        }
        response = requests.post(upload_url, files=files, timeout=timeout_seconds)

        if response.status_code != 200:
            logger.error(f"HTML render upload failed: status_code={response.status_code}")
            return None

        return _open_response_image(response)

    except Exception as e:
        logger.error(f"Failed to render HTML screenshot: {str(e)}")

    return None


def take_screenshot_url(url, dimensions, timeout_ms=None):
    try:
        width, height = dimensions
        screenshot_url = _get_renderer_url(f"/screenshot/{width}/{height}")
        timeout_seconds = (timeout_ms or 30000) / 1000

        response = requests.post(
            screenshot_url,
            json={"url": url},
            timeout=timeout_seconds
        )

        if response.status_code != 200:
            logger.error(f"URL screenshot failed: status_code={response.status_code}")
            return None

        return _open_response_image(response)

    except Exception as e:
        logger.error(f"Failed to take URL screenshot: {str(e)}")

    return None


def take_screenshot_file(target, dimensions, timeout_ms=None):
    try:
        width, height = dimensions
        upload_url = _get_renderer_url(f"/upload/{width}/{height}")
        timeout_seconds = (timeout_ms or 30000) / 1000

        with open(target, "rb") as f:
            files = {"file": (os.path.basename(target), f, "text/html")}
            response = requests.post(upload_url, files=files, timeout=timeout_seconds)

        if response.status_code != 200:
            logger.error(f"File screenshot upload failed: status_code={response.status_code}")
            return None

        return _open_response_image(response)

    except Exception as e:
        logger.error(f"Failed to render file screenshot: {str(e)}")

    return None


def take_screenshot(target, dimensions, timeout_ms=None):
    if os.path.isfile(target):
        return take_screenshot_file(target, dimensions, timeout_ms)
    return take_screenshot_url(target, dimensions, timeout_ms)

def pad_image_blur(img: Image, dimensions: tuple[int, int]) -> Image:
    bkg = ImageOps.fit(img, dimensions)
    bkg = bkg.filter(ImageFilter.BoxBlur(8))
    img = ImageOps.contain(img, dimensions)

    img_size = img.size
    bkg.paste(img, ((dimensions[0] - img_size[0]) // 2, (dimensions[1] - img_size[1]) // 2))
    return bkg
