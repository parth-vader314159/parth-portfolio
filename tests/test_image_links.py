"""The plain `src` must name a derivative that was actually made."""

import pytest

from app.services import images


@pytest.mark.parametrize(
    ("image_width", "expected"),
    [(200, 320), (717, 640), (995, 640), (1024, 1024), (4000, 1024)],
)
def test_src_names_a_size_that_exists(image_width, expected):
    src = images.src_for("abc", image_width)
    assert src.endswith(f"abc-{expected}.webp")
    if image_width >= images.DERIVATIVE_WIDTHS[0]:
        assert src in images.srcset_for("abc", image_width)
