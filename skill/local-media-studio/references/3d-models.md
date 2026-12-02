# 3D 模型（.glb）：TripoSR 圖轉 3D

`tools/3d/img2glb.py`：一張白底單一物件圖 → 遊戲用 .glb，在 16GB Apple Silicon 上約 **8 秒／件**（重建 7 秒、減面與烘焙貼圖 1 秒）。
模型 TripoSR（MIT，1.68GB），環境 `3d-env`，程式碼 `vendor/TripoSR`（固定 commit）。

```bash
# 先讓 ComfyUI 釋放記憶體
curl -s -X POST http://127.0.0.1:8188/free -H 'Content-Type: application/json' -d '{"unload_models":true,"free_memory":true}'
~/ai-studio/3d-env/bin/python -I ~/ai-studio/tools/3d/img2glb.py 來源.png 輸出_0.1x0.1x0.12.glb \
  --size 0.1x0.1x0.12 --faces 3000 --tex 512 --fit stretch [--yaw 45] --preview 預覽.png
```

- `--size 寬x深x高`（公尺）、`--faces` 面數上限（小物 3000、家具 8000、大型 15000）、`--tex` 貼圖邊長。
- `--fit stretch`（預設）直接拉成指定的寬深高；`height` 只依高度等比縮放。
- 輸出：Y 朝上、正面朝 -Z（Godot 前方）、原點在底部中心、貼圖包在 .glb 裡，另存 `_input.png`（實際送進模型的去背圖）。
- 去背是從四邊把接近白色的像素填透明（`--white` 門檻，預設 235）；物件有深色描邊時很準。不需要 rembg。

## 能做到的品質（2026-12 實測 33 件）

- **正面像、背面是猜的**：看不到的那面常變成描邊的深色。玩具風小物件、會被撥落的東西夠用；主角或近看的家具不夠。
- **厚實、圓的東西最好**：鬧鐘、杯子、碗、盆栽、罐子、毛線球、水桶。
- **扁平或零碎的會失敗**：遙控器平放、報紙攤開、飛盤平放、魚乾、肥皂、水果攤在盤上 → 一片薄板或一團深色。
  **改法**：描述改成厚實造型再生一次（肥皂放在皂盤上、報紙捲起來綁橡皮筋、飛盤立起來、水果堆在深碗裡），7/7 變成可用。
- 26 件第一輪 19 件可用，7 件重做後全部可用（遙控器偏薄最弱）。

## 來源圖怎麼寫（最重要）

用 Z-Image-Turbo 生，白底、單一物件、置中，再接這段：

```
cute chibi cartoon style, low-poly toy-like 3D render, chunky rounded thick shapes, soft pastel candy colors, thick clean dark outline,
simple flat shading, even lighting, mobile game asset,
three-quarter front view from the front-left at eye level, camera slightly above the object,
object floating with no ground shadow, plain clean white background, single object centered
```

- **視角**：「接近平視的左前方 3/4」最好。俯視 45° 等角（isometric）→ 物件被重建成歪斜的；正前方 → 物件變成扁扁的板子。
- **不要地面陰影**：寫了 `soft shadow` 時，陰影會被當成一塊灰色底板做進模型。
- Z-Image 常常不照「3/4」畫，還是畫成正面。所以**每件轉兩次**（`--yaw 0` 和 `--yaw 45`），看預覽挑正面朝 -Z 的那個。
- `playful and funny` 會讓很多物件長出臉（杯子、毛線球、紙杯…）。不想要臉就拿掉。
- 會出現品牌的東西換掉特徵（汽水罐不要「紅底白波浪」，改粉綠色＋星星）。

## 驗收

- 看 `--preview` 的 4 個角度（等比例）：正面要朝向「正面 (-Z)」那格、形狀要立體、背面不能整片黑。
- 用 trimesh 檢查：面數 ≤ 上限、`bounds[0][1] == 0`（底部在地面）、XZ 中心在原點。
- 還沒在 Godot 裡實測過的，回報時要說。

## 不能做的

- **會動的角色（貓）**：生成的模型沒有骨架。要分件（頭、身體、腳、尾巴）各生一個，原點放關節，由遊戲程式擺姿勢；或只給概念圖。
- 大型場景物件（樹屋、車）細節會糊，建議當參考圖，讓遊戲端用程式或 Blender 做。
- 更好的模型：TRELLIS.2（MIT）需要 24GB 以上（建議 32GB）且節點不在官方 Registry；Hunyuan3D（騰訊授權）、Stable Fast 3D（Stability 授權）不符合授權規則。見 `model-watch.md`。
