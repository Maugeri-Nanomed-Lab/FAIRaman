import time, os
import h5py, numpy as np, pandas as pd

H5 = "FAIRaman_Test_map_01.h5"
CSV = "FAIRaman_Test_map_01.csv"

with h5py.File(H5, "r") as f:
    d = f["ENTRY/data"]
    inten = d["intensity"][()].reshape(-1, d["raman_shift"].shape[0])
    shift = d["raman_shift"][()]
    x = d["x"][()].ravel()
    y = d["y"][()].ravel()

df = pd.DataFrame(inten, columns=[f"{s:.3f}" for s in shift])
if x.size == len(df):
    df.insert(0, "y", y); df.insert(0, "x", x)

t = time.perf_counter(); df.to_csv(CSV, index=False); tw = time.perf_counter() - t
size = os.path.getsize(CSV) / 1e6

t = time.perf_counter(); pd.read_csv(CSV); tf = time.perf_counter() - t
t = time.perf_counter(); pd.read_csv(CSV, skiprows=range(1, 5001), nrows=1); t1 = (time.perf_counter() - t) * 1000

print(f"CSV size {size:.1f} MB | write {tw:.2f} s | read 1 spectrum {t1:.1f} ms | read full map {tf:.2f} s")