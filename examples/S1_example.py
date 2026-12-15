import h5py

#file_name = "examples/FAIRaman_Test_map_01.h5"      # Just copy the name of HDF5 file here
file_name = r"examples\one_point_long.h5"

def read_value(f, path):                    # read a single stored value
    value = f[path][()]
    if isinstance(value, bytes):
        value = value.decode()              # convert stored text to readable text
    return value

with h5py.File(file_name, "r") as f:

    # Part 1: list the content of the file
    def print_item(name, item):
        if isinstance(item, h5py.Dataset):
            if item.size == 1:              # a single value (text or number)
                value = item[...].flatten()[0]
                if isinstance(value, bytes):
                    value = value.decode()
                print(name, ":", value)
            else:                           # an array, such as spectra
                print(name, ": array with shape", item.shape)
    f.visititems(print_item)

    # Part 2: read selected metadata, attributes and one spectrum
    print("\nSample ID:", read_value(f, "SAMPLE/sample_id"))
    print("Sample type:", read_value(f, "SAMPLE/SAMPLE_INFO/sample_type"))
    print("Laser wavelength:", read_value(f, "ENTRY/instrument/laser/wavelength"))
    print("Exposure time:", read_value(f, "ENTRY/measurement/exposure_time"))

    data = f["ENTRY/data"]
    print("Source format:", f.attrs["source_format"])
    print("Axes of intensity:", list(data.attrs["axes"]))

    raman_shift = data["raman_shift"][:]
    intensity = data["intensity"]
    if intensity.ndim == 3:                 # map: intensity[iy, ix, :]
        spectrum = intensity[0, 0, :]
    else:                                   # points: intensity[ipoint, :]
        spectrum = intensity[0, :]
    print("First spectrum:", len(spectrum), "values from",
          raman_shift[0], "to", raman_shift[-1], "cm-1")