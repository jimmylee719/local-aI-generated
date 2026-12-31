"""寫實版的工作檔：refs＝六張參考圖；clips [段落…]＝影片。同一套材質描述，讓各段像同一天拍的。"""
import json, os, sys
H = os.path.dirname(os.path.abspath(__file__)); O = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
LOOK = "morning haze over a deep conifer forest valley and layered distant mountains, natural sunlight, neutral realistic colors"
POV = "First-person view from a mountain biker's chest camera: the rider's own arms in blue jersey sleeves and dark grey gloves gripping a black handlebar with curved brake cables"
T = dict(
 A="two mountain bikers riding single file on a narrow stony dirt trail along a grassy mountain ridge, seen from behind by a follow drone, the near rider in a blue jersey with a white chest band, white helmet, black riding pants and gloves, elbows bent, the far rider in a red jersey and red helmet, natural fabric wrinkles, wild grass",
 B=POV + ", riding fast down a narrow stony dirt trail along a grassy ridge, a single rider in a red jersey and red helmet ahead, the trail beyond is empty, wild grass and ferns beside the trail",
 C=POV + ", climbing a narrow stony dirt trail on a grassy ridge toward the crest, a single rider in a red jersey and red helmet ahead, the trail beyond is empty, bright low sun, only wild grass and ferns beside the trail",
 D=POV + ", at the crest of a grassy ridge, one mountain biker ahead seen directly from behind, only the back of the red jersey and the back of the red helmet visible, both hands on the handlebar, riding away and flying through the air off a jump, backlit by the bright low sun, blue sky, a small flock of birds far away",
 E=POV + ", in mid air above a grassy ridge, one rider in a red jersey and red helmet on a mountain bike flying through the air ahead, tilted sideways, the trail continuing to a rocky peak",
 F=POV + ", riding fast down a steep narrow stony dirt trail on a grassy ridge, one rider in a red jersey and red helmet ahead, forest far below, wild grass and ferns",
 G=POV + ", riding fast up a narrow stony dirt trail on a grassy ridge toward a rocky summit under a clear pale sky, a single rider in a red jersey and red helmet ahead seen from behind, long wild grass and ferns on both sides, low morning sun ahead")
if sys.argv[1] == "refs":
    J = dict(style="", jobs=[dict(name=f"ref_{g}", folder="ridge_chase", image=f"{H}/film/in_{g}.png", denoise=float(sys.argv[2]) if len(sys.argv) > 2 else .38, seed=11, text=f"Real photograph, {T[g]}, {LOOK}, sharp detail, documentary sports photography") for g in T])
else:
    from segs import SEG
    J = dict(timeout_min=60, jobs=[dict(name=f"{g}", folder="ridge_chase", control=f"{H}/film/{g}e.mp4", init=f"{H}/film/{g}v.mp4", ref=f"{H}/film/ref_{g}.png", denoise=.6 if g in "FG" else .88, w=960, h=544, frames=len(SEG[g]), seed=5, text=f"Real footage, {T[g]}, {LOOK}, fabric flutters in the wind, gravel and grass rush past, documentary sports footage shot on a real camera") for g in sys.argv[2:]])
json.dump(J, open(f"{H}/film/{sys.argv[1]}.json", "w"), ensure_ascii=False)
