import time, os
from pathlib import Path
import h5py

wdf = Path("examples/wdf example/FAIRaman_Test_map_01.wdf")
h5_full = Path("FAIRaman_Test_map_01.h5")   # FAIRaman output with all metadata
mb = lambda p: os.path.getsize(p) / 1e6

# find the intensity dataset (the largest one)
found = []
with h5py.File(h5_full, "r") as f:
    f.visititems(lambda n, o: found.append((o.size, n)) if isinstance(o, h5py.Dataset) else None)
inten = max(found)[1]
print("Intensity dataset:", inten)

def copy_all(src, dst, compress):
    dst.attrs.update(src.attrs)
    for k, obj in src.items():
        if isinstance(obj, h5py.Group):
            copy_all(obj, dst.create_group(k), compress)
        else:
            kw = {}
            if compress and obj.compression:
                kw = {"compression": obj.compression,
                      "compression_opts": obj.compression_opts,
                      "chunks": obj.chunks}
            d = dst.create_dataset(k, data=obj[()], **kw)
            d.attrs.update(obj.attrs)

print(f"WDF: {mb(wdf):.1f} MB")

for name, compress in [("no compression", False), ("gzip + chunks (FAIRaman)", True)]:
    out = Path(f"bench_full_{name.split()[0]}.h5")
    with h5py.File(h5_full, "r") as src:
        t = time.perf_counter()
        with h5py.File(out, "w") as dst:
            copy_all(src, dst, compress)
        t_w = time.perf_counter() - t
    with h5py.File(out, "r") as f:
        ds = f[inten]
        t = time.perf_counter(); _ = ds[40, 50, :]; t_one = (time.perf_counter() - t) * 1000
        t = time.perf_counter(); _ = ds[:]; t_all = time.perf_counter() - t
    print(f"{name}: {mb(out):.1f} MB, write {t_w:.2f} s, "
          f"one spectrum {t_one:.1f} ms, full map {t_all:.2f} s")
