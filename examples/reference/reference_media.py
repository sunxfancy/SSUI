"""CPU operations shared by the three reference workflows."""

from math import cos, tau

from PIL import Image as Pixels, ImageOps
from ssui import Image, Mesh, Video


def negative(image):
    return Image(ImageOps.invert(image._image.convert("RGB")))


def moving_card(image):
    artwork = ImageOps.fit(image._image.convert("RGB"), (96, 96))
    card = ImageOps.expand(artwork, border=4, fill="#fff8e8")
    frames = []
    for index in range(24):
        frame = Pixels.new("RGB", (256, 144), "#18314b")
        x = round(76 - 60 * cos(tau * index / 24))
        frame.paste(card, (x, 20))
        frames.append(frame)
    return Video(frames=frames, fps=12)


def color_cube(image):
    import trimesh

    color = image._image.convert("RGB").resize((1, 1), Pixels.Resampling.BOX).getpixel((0, 0))
    cube = trimesh.creation.box()
    cube.visual.face_colors = [*color, 255]
    return Mesh(cube)
