#!/usr/bin/env python3
"""把 stable-diffusion.cpp 格式的 FastWan2.2-TI2V-5B GGUF 轉成 ComfyUI-GGUF 讀得懂的格式。

為什麼要轉：huggingface.co/PatiPix/FastWan2.2-TI2V-5B-GGUF 是給 stable-diffusion.cpp 用的，
沒有寫 general.architecture，部分 1D 層被壓成 Q6_K/BF16，modulation 與 patch_embedding 的形狀也少一維，
ComfyUI 直接載入會出現 size mismatch。

做法：大矩陣（Q6_K、BF16）原封不動複製；形狀表（setup/fastwan_comfy_shapes.json）裡列出的 519 個小層
解壓後轉成 F16／F32 並改成 ComfyUI 的形狀。權重數值不變，只是換存法。

用法：
  ~/ai-studio/comfyui/.venv/bin/python -I fix_sdcpp_gguf.py 來源.gguf 輸出.gguf [--shapes 形狀表.json]
  （舊用法也可：第三個參數給一個能正常載入的 Wan2.2-TI2V-5B GGUF 當參考）
"""
import json, os, sys
import numpy as np
import gguf
from gguf.quants import dequantize

args = sys.argv[1:]
shapes_path = None
if "--shapes" in args:
    k = args.index("--shapes"); shapes_path = args[k + 1]; args = args[:k] + args[k + 2:]
src, out = args[0], args[1]
ref = args[2] if len(args) > 2 else None
if not shapes_path and not ref:
    shapes_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "setup", "fastwan_comfy_shapes.json")

B = gguf.GGUFReader(src)
if shapes_path:
    target = json.load(open(shapes_path))  # name -> {"shape": GGUF 順序, "dtype": "F16"|"F32"}
else:
    A = gguf.GGUFReader(ref)
    target = {}
    tb = {t.name: t for t in B.tensors}
    for t in A.tensors:
        b = tb[t.name]
        if len(t.shape) == 1 or tuple(t.shape) != tuple(b.shape):
            target[t.name] = {"shape": [int(x) for x in t.shape], "dtype": "F32" if t.tensor_type == gguf.GGMLQuantizationType.F32 else "F16"}

w = gguf.GGUFWriter(out, arch="wan")
w.add_quantization_version(gguf.GGML_QUANT_VERSION)
fixed = 0
for t in B.tensors:
    if t.name in target:
        spec = target[t.name]
        arr = dequantize(t.data, t.tensor_type).astype(np.float32).reshape(tuple(reversed(spec["shape"])))
        w.add_tensor(t.name, arr.astype(np.float32 if spec["dtype"] == "F32" else np.float16))
        fixed += 1
    else:
        w.add_tensor(t.name, t.data, raw_dtype=t.tensor_type)
w.write_header_to_file()
w.write_kv_data_to_file()
w.write_tensors_to_file()
w.close()
print("ok", out, "tensors", len(B.tensors), "converted", fixed)
