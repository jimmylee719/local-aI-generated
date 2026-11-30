"""Draw OpenPose-style skeletons (COCO-18, standard OpenPose colors) for back-view sprites.
Back views: nose and eyes are left out and left/right are mirrored, which is how OpenPose marks a person seen from behind.
Run with ComfyUI's Python (has PIL):  ~/ai-studio/comfyui/.venv/bin/python -I poses.py [out_dir]  -> <out_dir>/<pose>_<dir>.png
Add a new pose by adding its 18 front-facing keypoints to FRONT (1024x1024 canvas, person's right side on image left).
"""
import math, os
from PIL import Image, ImageDraw

S = 1024
# Front-facing keypoints (person's right side on image left). Order: nose, neck, Rsho, Relb, Rwri, Lsho, Lelb, Lwri,
# Rhip, Rkne, Rank, Lhip, Lkne, Lank, Reye, Leye, Rear, Lear
FRONT = {
    "idle": [(512, 300), (512, 370), (447, 385), (430, 485), (425, 575), (577, 385), (594, 485), (599, 575),
             (477, 575), (470, 705), (466, 835), (547, 575), (554, 705), (558, 835), (498, 285), (526, 285), (482, 297), (542, 297)],
    "walk": [(512, 300), (512, 370), (447, 385), (425, 480), (415, 560), (577, 385), (600, 485), (612, 580),
             (477, 575), (474, 690), (480, 800), (547, 575), (552, 715), (548, 845), (498, 285), (526, 285), (482, 297), (542, 297)],
    "sneak": [(512, 430), (512, 495), (442, 510), (420, 600), (440, 680), (582, 510), (604, 600), (584, 680),
              (472, 655), (430, 735), (455, 835), (552, 655), (594, 735), (569, 835), (498, 415), (526, 415), (482, 427), (542, 427)],
    "listen": [(530, 305), (512, 370), (447, 385), (432, 485), (428, 575), (577, 385), (592, 485), (596, 575),
               (477, 575), (470, 705), (466, 835), (547, 575), (554, 705), (558, 835), (518, 288), (545, 292), (500, 297), (560, 310)],
}
LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
         (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
COLORS = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
          (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
          (255, 0, 255), (255, 0, 170), (255, 0, 85)]
HIDDEN_FROM_BEHIND = {0, 14, 15}  # nose and eyes


def back(points, squeeze=1.0, shift=0):
    """Mirror to a back view; squeeze < 1 narrows the body for a three-quarter back view."""
    return [(512 + (512 - x) * squeeze + shift, y) for x, y in points]


def draw(points, hidden, path):
    im = Image.new("RGB", (S, S), "black")
    ov = Image.new("RGB", (S, S), "black")
    d = ImageDraw.Draw(ov)
    for i, (a, b) in enumerate(LIMBS):
        if a in hidden or b in hidden:
            continue
        (x1, y1), (x2, y2) = points[a], points[b]
        mx, my, L = (x1 + x2) / 2, (y1 + y2) / 2, math.hypot(x2 - x1, y2 - y1)
        ang = math.atan2(y2 - y1, x2 - x1)
        poly = [(mx + math.cos(t) * L / 2 * math.cos(ang) - math.sin(t) * 9 * math.sin(ang),
                 my + math.cos(t) * L / 2 * math.sin(ang) + math.sin(t) * 9 * math.cos(ang))
                for t in [k * math.pi / 18 for k in range(36)]]
        d.polygon(poly, fill=COLORS[i])
    im = Image.blend(im, ov, 0.6)
    d = ImageDraw.Draw(im)
    for i, (x, y) in enumerate(points):
        if i not in hidden:
            d.ellipse((x - 8, y - 8, x + 8, y + 8), fill=COLORS[i])
    im.save(path)


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "poses"  # output folder, e.g. <project>/poses
    os.makedirs(out, exist_ok=True)
    for name, pts in FRONT.items():
        draw(back(pts), HIDDEN_FROM_BEHIND, f"{out}/{name}_up.png")
        draw(back(pts, 0.6, 25), HIDDEN_FROM_BEHIND | {16}, f"{out}/{name}_upright.png")  # far ear hidden too
    print(sorted(os.listdir(out)))
