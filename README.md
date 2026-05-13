# Electricity Carbon Footprint Uncertainty Analysis

Monte Carlo uncertainty analysis for provincial and national electricity carbon footprints.

The script reads technology shares and technology-specific carbon footprint center values, samples technology-level uncertainty with lognormal distributions, and writes Excel results in `kgCO2e/kWh`.

## Requirements

- Python 3.10+
- `numpy`
- `pandas`
- `openpyxl`

```bash
pip install numpy pandas openpyxl
```


## Usage

Run with default settings:

```bash
python uncertainty/electricity_cf_uncertainty_analysis.py
```

Default settings:

- iterations: `5000`
- seed: `42`
- output file: `uncertainty/electricity_cf_uncertainty_results.xlsx`
- output unit: `kgCO2e/kWh`

Optional arguments:

```bash
python uncertainty/electricity_cf_uncertainty_analysis.py --iterations 5000
python uncertainty/electricity_cf_uncertainty_analysis.py --seed 1
python uncertainty/electricity_cf_uncertainty_analysis.py --output-file uncertainty/results.xlsx
python uncertainty/electricity_cf_uncertainty_analysis.py --generation-file path/to/generation.xlsx
python uncertainty/electricity_cf_uncertainty_analysis.py --carbon-file path/to/carbon.xlsx
```

If a custom output path uses a new folder, create that folder first.

## Inputs

### Generation Shares

Default file:

```text
0_power_generation_2023.xlsx
```

Required sheet:

```text
Prov_Tech_Share
```

The script finds the row whose first column is `Province` and uses it as the header. Required columns are:

- `Province`
- `circulating fluidized bed share`
- `subcritical share`
- `supercritical share`
- `ultra-supercritical share`
- `Oil share`
- `Gas share`
- `Offshore wind share`
- `Onshore wind share`
- `Mono solar share`
- `Multi solar share`
- `Pumped storage share`
- `Reservoir-based hydropower share`
- `Run-of-river hydropower share`
- `Nuclear share`

Technology shares must sum to `1.0` for each region.

### Carbon Footprints

Default file:

```text
0_provincial_carbon_footprint_technology_ specific.xlsx
```

Required sheets:

- `Coal`
- `Oil`
- `Gas`
- `Wind`
- `Solar`
- `Hydro`
- `Nuclear`

Center values are read in `kg/kWh`.

Sheet mapping:

- `Coal`: `circulating fluidized bed`, `subcritical`, `supercritical`, `ultra-supercritical`
- `Wind`: `Offshore`, `Onshore`
- `Solar`: `Mono`, `Multi`
- `Hydro`: `pumped storage`, `reservoir-based hydropower`, `run-of-river`
- `Oil`, `Gas`, `Nuclear`: second column is the carbon footprint value

Region names must match the generation-share workbook. If a technology share is positive, its center value must be positive.

## Method

For each technology, uncertainty bounds are stored in `kg/kWh`.

```text
sigma = (ln(upper_bound) - ln(lower_bound)) / 4.652
mu = ln(center_value)
sample = exp(Normal(mu, sigma))
regional_sample = sum(technology_share * sample)
```

The deterministic result is:

```text
sum(technology_share * center_value)
```

The script reports mean, median, standard deviation, 95% interval, coefficient of variation, MCSE, relative MCSE, and the difference between Monte Carlo mean and deterministic result.

## Output

The output workbook has two sheets.

### `summary`

Columns:

- `region`
- `deterministic_cf_kg_per_kWh`
- `mc_mean_kg_per_kWh`
- `mc_median_kg_per_kWh`
- `mc_std_kg_per_kWh`
- `mc_ci_2_5_kg_per_kWh`
- `mc_ci_97_5_kg_per_kWh`
- `mc_cv`
- `mcse_kg_per_kWh`
- `relative_mcse`
- `mean_minus_deterministic_kg_per_kWh`

### `mc_samples`

Columns:

- `iteration`
- one column per region

Each row is one Monte Carlo draw.


