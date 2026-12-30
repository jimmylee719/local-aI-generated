import numpy as np
def gauss1(a, sig):
    """一維高斯平滑，兩端用邊界值延伸（Blender 內建 Python 沒有 scipy）"""
    n = int(sig * 3.5) + 1
    k = np.exp(-.5 * (np.arange(-n, n + 1) / sig) ** 2); k /= k.sum()
    a = np.asarray(a, float)
    lo, hi = 2 * a[0] - a[n:0:-1], 2 * a[-1] - a[-2:-n - 2:-1]
    return np.convolve(np.concatenate([lo, a, hi]), k, "valid")
