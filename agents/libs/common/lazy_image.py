from io import BytesIO
from PIL import Image

class LazyImage:
    def __init__(self, blob):
        self.blob = blob
        self._image = None

    def __getattr__(self, name):
        if self._image is None:
            self._image = Image.open(BytesIO(self.blob[0] if isinstance(self.blob, list) else self.blob))
        return getattr(self._image, name)

def ensure_pil_image(img):
    if isinstance(img, LazyImage):
        return img.__getattr__('copy')()
    if isinstance(img, Image.Image):
        return img
    if isinstance(img, (bytes, bytearray)):
        return Image.open(BytesIO(img))
    return img

def is_image_like(obj):
    return isinstance(obj, (Image.Image, LazyImage, bytes, bytearray))

def open_image_for_processing(img):
    return ensure_pil_image(img)
