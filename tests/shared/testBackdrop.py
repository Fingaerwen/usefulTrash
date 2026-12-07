"""The backdrop (IP2.6): the tall image fills a screen taller than wide, the wide one a wider screen, to every
edge, with the content on top. Black without its file."""

import io
from pathlib import Path

import flet as ft
import pytest
from screenTestKit import draw, redraw, walk

from usefulShared.look import Backdrop, packBackdrop, readBackdrop

repoRoot = Path(__file__).resolve().parents[2]
appFiles = (repoRoot / "apps/gym/src/gym/screens/look.dat", repoRoot / "apps/diet/src/ambrosia/screens/look.dat")


class Resized:
    """What on_size_change hands over: the size after layout."""

    def __init__(self, width: float, height: float):
        self.width, self.height = width, height


def images(root) -> list[ft.Image]:
    return [control for control in walk(root) if isinstance(control, ft.Image)]


def resize(root, width: float, height: float) -> None:
    """The backdrop laid out at a new size, then drawn again."""
    measured = next(control for control in walk(root) if getattr(control, "on_size_change", None))
    measured.on_size_change(Resized(width, height))
    redraw(root)


def testAFileGivesBackItsTwoImages(tmp_path):
    tall, wide = b"RIFF tall one" * 50, b"RIFF the wide one" * 40
    packed = packBackdrop(tall, wide)
    assert tall[:20] not in packed and wide[:20] not in packed and not packed.startswith(b"RIFF")
    path = tmp_path / "look.dat"
    path.write_bytes(packed)
    assert readBackdrop(path) == (tall, wide)
    assert readBackdrop(tmp_path / "missing.dat") is None


def testTheWideImageOnlyWhileTheScreenIsWiderThanTall():
    """Guessed from the mode first (phone: tall, PC view: wide), then measured."""
    phone = draw(Backdrop, ft.Text("Today"), (b"tall", b"wide"), False)
    assert [image.src for image in images(phone)] == [b"tall"]
    assert images(phone)[0].fit == ft.BoxFit.COVER
    resize(phone, 1920, 1000)  # turned on its side, or a wide window
    assert [image.src for image in images(phone)] == [b"wide"]
    resize(phone, 412, 915)
    assert [image.src for image in images(phone)] == [b"tall"]
    pcView = draw(Backdrop, ft.Text("Today"), (b"tall", b"wide"), True)
    assert [image.src for image in images(pcView)] == [b"wide"]
    resize(pcView, 800, 1100)  # a window taller than wide
    assert [image.src for image in images(pcView)] == [b"tall"]


def testWithoutImagesTheBackdropIsBlack():
    root = draw(Backdrop, ft.Text("Today"), None, False)
    assert images(root) == []
    assert any(isinstance(control, ft.Text) and control.value == "Today" for control in walk(root))


@pytest.mark.parametrize("path", appFiles, ids=["talon", "ambrosia"])
def testEachAppHasItsTwoImages(path):
    from PIL import Image

    tall, wide = readBackdrop(path)
    shapes = []
    for data in (tall, wide):
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"
        shapes.append(Image.open(io.BytesIO(data)).size)
    (tallWidth, tallHeight), (wideWidth, wideHeight) = shapes
    assert tallHeight > tallWidth and wideWidth > wideHeight
