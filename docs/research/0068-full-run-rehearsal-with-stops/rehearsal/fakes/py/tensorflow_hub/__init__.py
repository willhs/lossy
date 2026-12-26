"""Fake YAMNet: one class, one score per 0.48 s."""
import os
from types import SimpleNamespace

import numpy as np


def load(_url):
    path = os.path.join(os.environ["REHEARSE_DIR"], "yamnet_classes.csv")
    with open(path, "w") as f:
        f.write("index,mid,display_name\n" + "".join(f"{i},/m/{i},{'Hum' if i == 400 else f'Class {i}'}\n" for i in range(521)))

    class Model:
        def class_map_path(self):
            return SimpleNamespace(numpy=lambda: path)

        def __call__(self, wave):
            scores = np.zeros((len(wave) // 7680, 521), np.float32)
            scores[:, 400] = 0.9
            return SimpleNamespace(numpy=lambda: scores), None, None
    return Model()
