"""A number painted on a picture as 14 bright or dark blocks, so any later frame says which shot it is."""
import numpy as np

W, H, BITS, SHEET = 320, 176, 14, 8192
X0, STEP, Y0, Y1 = 20, 20, 60, 116


def paint(code):
    """A grey frame (H, W) holding ``code``. A sheet's code is SHEET + the character's mark."""
    img = np.full((H, W), 128, np.uint8)
    for b in range(BITS):
        img[Y0:Y1, X0 + b * STEP:X0 + (b + 1) * STEP] = 225 if code >> b & 1 else 45
    return img


def read_code(img):
    """The number on a frame of any size (grey or BGR)."""
    g = img if img.ndim == 2 else img.mean(axis=2)
    sy, sx = g.shape[0] / H, g.shape[1] / W
    row = g[int((Y0 + 15) * sy):int((Y1 - 15) * sy)]
    return sum(int(row[:, int((X0 + b * STEP + 5) * sx):int((X0 + b * STEP + 15) * sx)].mean() > 135) << b
               for b in range(BITS))
