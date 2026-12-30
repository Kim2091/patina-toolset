"""The file that ``patina shape --new`` writes."""

STARTER = '''"""A small wall lamp. Metres, z up, its front looks to -y. The list of tools: patina shape; the method: patina guide shape."""

from patina.shape import *


def build():
    detail(0.00015)                                                     # a small thing: round corners may stray 0.15 mm from the true curve
    m = Model()
    m.stuff("paint", colour="#2f4a45", rough=0.4, coat=0.6)

    # a housing, pressed and opened on its front
    body = box(0.16, 0.07, 0.24, round=0.012)
    front = ground(body, look=(0, -1, 0))                               # a drawing board on its front: x to the right, y up, (0, 0) in the middle
    body = press(body, front.line(rect(0.13, 0.21, 0.012), closed=True), groove(0.004, 0.0015))
    window = rect(0.09, 0.10, 0.02, at=(0, 0.03))
    body, _ = punch(body, front, window)
    m.add("housing", body, "paint")
    m.add("window_room", dark_room(front, window, deep=0.04))
    m.add("window_glass", plate(grown(window, 0.002), 0.003).over(front).move(y=0.004), "glass")
    m.add("bulb", ball(0.014).move(0, -0.009, 0.15), "lit")

    # what holds it: four screws on the front, a cable out of the bottom
    m.add("screws", [bolt(0.007, "cross", turn=40 * x + 300 * y).on(front.place(x, y)) for x in (-0.054, 0.054) for y in (-0.094, 0.094)])
    m.add("cable", tube(curve([(0, 0, 0), (0, 0, -0.05), (0.02, 0.02, -0.12)]), 0.004), "rubber")
    return m
'''

__all__ = ["STARTER"]
