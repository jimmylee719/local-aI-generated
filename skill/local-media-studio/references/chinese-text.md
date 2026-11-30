# 圖片上的中文字

## 結論

Z-Image-Turbo 能寫中文，但**常把繁體寫成簡體**（愛→爱、順→顺）、把罕用字換掉（唷→喔／哩），字多時還會漏字、重複字（「有有美好」）、拼錯（「幸福快康」）。英文短字（Good Morning）幾乎都正確。

## 做法（實測有效）

1. 提示詞照樣寫出要的字（`huge glossy red bubble Traditional Chinese characters "早安" with thick white outline`），讓模型把版面、字的造型、底框畫出來。大標題通常正確。
2. 同一組提示詞換 2–3 個 seed，挑錯字最少的一張。寫 "Traditional Chinese" 有幫助但不能保證。
3. 錯的地方用 `tools/images/text_overlay.py` 修：
   ```bash
   ~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/tools/images/text_overlay.py in.png out.png x0 y0 x1 y1 "愛你唷"
   ```
   - 它會把範圍內的深色字擦掉（用周圍顏色補平），再用蘋方繁體 Semibold、原本字的顏色寫上正確文字，自動縮放到範圍大小。
   - 量範圍：先把那一區裁出來、每 20px 畫一條格線、放大兩倍看，讀出字的左上與右下座標（原圖像素）。
   - 適用：淺色底（木牌、色塊標籤）上的深色字。複雜底圖上的字，改成整段文字用程式重畫一個底框。
4. 修完放大檢查：字有沒有殘影、大小是否和旁邊一致。字體跟模型畫的會有點不同，要告訴使用者。

## 影片

影片模型（FastWan／Wan）會把畫面中的字重畫成亂碼。**做會動的圖文時，先用沒有字的圖做影片，再把字用程式疊上去**（旁白影片工具或 `tools/subtitles/burn_subs.py` 的做法）。
