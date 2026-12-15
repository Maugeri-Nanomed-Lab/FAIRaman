# FAIRaman minimum recommended metadata

For newly acquired clinical Raman data, we recommend 13 descriptors. Together they link each acquisition to its project, specimen and donor and allow a reader to reconstruct the main acquisition conditions typically reported in the *Materials and Methods* section of a paper. Older datasets can still be converted when information is missing. Leave unverified values empty.

## The 13 descriptors

The input keys can be used as spreadsheet column headings or in a metadata text file. The HDF5 paths show where the values are stored. All example values are illustrative.

| Descriptor | Input key | HDF5 path | Example |
|---|---|---|---|
| 1. Project identifier | `project_id` | `/PROJECT/project_id` | `DEMO-01` |
| 2. Sample identifier | `sample_id` | `/SAMPLE/sample_id` | `S001` |
| 3. Sample type | `sample_type` | `/SAMPLE/SAMPLE_INFO/sample_type` | `Tissue` |
| 4. Donor identifier | `donor_id` | `/SAMPLE/SAMPLE_DONOR/donor_id` | `D001` |
| 5. Diagnosis code | `diagnosis_code` | `/SAMPLE/SAMPLE_DONOR/diagnosis_code` | `C50.9` |
| 6. Raman experiment type | `raman_experiment_type` | `/ENTRY/raman_experiment_type` | `Raman spectroscopy` |
| 7. Instrument | `instrument_name` | `/ENTRY/instrument/name` | `Renishaw inVia` |
| 8. Excitation wavelength | `laser_wavelength` | `/ENTRY/instrument/laser/wavelength` | `785` |
| 9. Objective lens | `lens` | `/ENTRY/instrument/optical_system/lens` | `50x` |
| 10. Substrate | `substrate` | `/ENTRY/measurement/substrate` | `CaF2` |
| 11. Laser power or filter setting | `laser_power` or `laser_filter` | `/ENTRY/instrument/laser/power` or `/ENTRY/instrument/laser/filter` | `10` or `50%` |
| 12. Exposure time | `exposure_time` | `/ENTRY/measurement/exposure_time` | `5` |
| 13. Number of accumulations | `accumulation_count` | `/ENTRY/measurement/accumulation_count` | `3` |

Record the diagnosis coding system in `diagnosis_ontology` and the relevant units in `wavelength_units`, `power_units` and `exposure_time_units`. These qualify the 13 descriptors. Prefer laser power measured at the sample. If only the filter setting is known, enter it in `laser_filter`. The two example values are alternatives and imply no conversion between mW and percent.

## Single-file example

For one acquisition, the following UTF-8 text file supplies all 13 descriptors and their qualifiers. For batch conversion, keep shared settings in the text file and place file-specific values in the spreadsheet, with the input filename in the first column.

```txt
project_id: DEMO-01
sample_id: S001
sample_type: Tissue
donor_id: D001
diagnosis_code: C50.9
diagnosis_ontology: ICD-10
raman_experiment_type: Raman spectroscopy
instrument_name: Renishaw inVia
laser_wavelength: 785
wavelength_units: nm
lens: 50x
substrate: CaF2
laser_power: 10
power_units: mW
exposure_time: 5
exposure_time_units: s
accumulation_count: 3
```

These settings support the following acquisition description.

> Raman spectra were acquired from tissue on a CaF₂ slide using a Renishaw inVia microscope with a 50× objective and 785 nm excitation. The laser power at the sample was 10 mW. Each spectrum comprised three accumulations of 5 s each.

## Applying the recommendations

- **Repeated acquisitions.** Reuse the same `sample_id` for the same specimen. Distinct specimens from one donor have different sample identifiers and share a pseudonymised `donor_id`. Keep the re-identification key outside FAIRaman.
- **Breast tissue maps.** Record the anatomical site, preservation method, embedding and section thickness to distinguish preparations that may affect the spectra.
- **Plasma-derived EV spectra.** Use `sample_type` for plasma and `detailed_sample_type` for extracellular vesicles. Record plasma preparation and EV isolation separately so that the fraction measured is identifiable.

See [Section 4.4 of the metadata specification](metadata_spec.md#44-sample_event--sample-processing-event) for examples of preparations spanning several days.

## Checking completeness

Select **Validation mode (check core fields)** before export to identify files with missing entries. Either laser power or the filter setting satisfies the laser setting check. For WDF input, the check skips the wavelength because FAIRaman attempts to read it from the source file. Verify that the value is available after conversion.

The check reports missing values and allows export to continue. It does not verify scientific accuracy. For clinical validation or multicentre studies, agree in advance on mandatory fields, units and coding systems. The default checks are defined in `CORE_FIELDS` and `CORE_ALTERNATIVES` in [metadata_management.py](fairaman/metadata_management.py).

Before a donor-level train/test split, set aside records whose donor linkage cannot be verified. For supervised classification, a missing diagnosis must never be treated as a healthy control label.

[Full metadata specification](metadata_spec.md)
