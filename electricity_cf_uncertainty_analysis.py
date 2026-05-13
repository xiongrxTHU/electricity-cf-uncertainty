import argparse
from pathlib import Path

import numpy as np
import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent

DEFAULT_GENERATION_FILE = BASE_DIR / "0_power_generation_2023.xlsx"
DEFAULT_CARBON_FILE = BASE_DIR / "0_provincial_carbon_footprint_technology_ specific.xlsx"
DEFAULT_ITERATIONS = 5000
DEFAULT_SEED = 42
DEFAULT_OUTPUT_FILE = SCRIPT_DIR / "electricity_cf_uncertainty_results.xlsx"

LOGNORMAL_PERCENTILE_SPAN = 4.652
MC_CI_LOWER = 0.025
MC_CI_UPPER = 0.975

TECHNOLOGY_BOUNDS_KG_PER_KWH = {
    "circulating fluidized bed": (0.740, 0.910),
    "subcritical": (0.740, 0.910),
    "supercritical": (0.740, 0.910),
    "ultra-supercritical": (0.740, 0.910),
    "Oil": (0.510, 1.170),
    "Gas": (0.410, 0.650),
    "Offshore wind": (0.008, 0.035),
    "Onshore wind": (0.007, 0.056),
    "Mono solar": (0.018, 0.180),
    "Multi solar": (0.018, 0.180),
    "Pumped storage": (0.001, 0.040),
    "Reservoir-based hydropower": (0.001, 0.040),
    "Run-of-river hydropower": (0.001, 0.040),
    "Nuclear": (0.0037, 0.110),
}

TECHNOLOGY_ORDER = list(TECHNOLOGY_BOUNDS_KG_PER_KWH)

CARBON_SHEET_SPECS = (
    (
        "Coal",
        {
            "circulating fluidized bed": "circulating fluidized bed",
            "subcritical": "subcritical",
            "supercritical": "supercritical",
            "ultra-supercritical": "ultra-supercritical",
        },
    ),
    ("Oil", "Oil"),
    ("Gas", "Gas"),
    (
        "Wind",
        {
            "Offshore": "Offshore wind",
            "Onshore": "Onshore wind",
        },
    ),
    (
        "Solar",
        {
            "Mono": "Mono solar",
            "Multi": "Multi solar",
        },
    ),
    (
        "Hydro",
        {
            "pumped storage": "Pumped storage",
            "reservoir-based hydropower": "Reservoir-based hydropower",
            "run-of-river": "Run-of-river hydropower",
        },
    ),
    ("Nuclear", "Nuclear"),
)


def sigma_from_bounds(lower_bound: float, upper_bound: float) -> float:
    return float((np.log(upper_bound) - np.log(lower_bound)) / LOGNORMAL_PERCENTILE_SPAN)


SIGMA_BY_TECHNOLOGY = {
    technology: sigma_from_bounds(*bounds)
    for technology, bounds in TECHNOLOGY_BOUNDS_KG_PER_KWH.items()
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Monte Carlo uncertainty analysis for provincial and national electricity carbon footprints.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--generation-file",
        type=Path,
        default=DEFAULT_GENERATION_FILE,
        help="Path to 0_power_generation_2023.xlsx.",
    )
    parser.add_argument(
        "--carbon-file",
        type=Path,
        default=DEFAULT_CARBON_FILE,
        help="Path to 0_provincial_carbon_footprint_technology_ specific.xlsx.",
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        default=DEFAULT_OUTPUT_FILE,
        help="Path of the output Excel workbook.",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=DEFAULT_ITERATIONS,
        help="Number of Monte Carlo iterations to run; adjust this anytime with --iterations.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="Random seed for reproducibility.",
    )
    return parser


def load_generation_shares(generation_file: Path) -> pd.DataFrame:
    raw = pd.read_excel(generation_file, sheet_name="Prov_Tech_Share", header=None)
    first_column = raw.iloc[:, 0].astype(str).str.strip()
    header_matches = raw.index[first_column.eq("Province")]
    if header_matches.empty:
        raise ValueError(
            "Could not find the 'Province' header row in sheet 'Prov_Tech_Share'."
        )

    header_row = int(header_matches[0])
    columns = raw.iloc[header_row].tolist()
    shares = raw.iloc[header_row + 1 :].copy()
    shares.columns = columns
    shares = shares.rename(columns={"Province": "region"})
    shares = shares.dropna(subset=["region"]).reset_index(drop=True)
    shares["region"] = shares["region"].astype(str).str.strip()
    shares = shares.rename(
        columns={
            column: column.replace(" share", "")
            for column in shares.columns
            if column != "region"
        }
    )

    missing_columns = [tech for tech in TECHNOLOGY_ORDER if tech not in shares.columns]
    if missing_columns:
        raise ValueError(
            "The following technologies are missing from the share table: "
            + ", ".join(missing_columns)
        )

    shares = shares[["region", *TECHNOLOGY_ORDER]].copy()
    for technology in TECHNOLOGY_ORDER:
        shares[technology] = pd.to_numeric(shares[technology])

    row_sums = shares[TECHNOLOGY_ORDER].sum(axis=1, skipna=False)
    invalid_rows = ~np.isclose(row_sums, 1.0, atol=1e-6)
    if invalid_rows.any():
        bad_regions = shares.loc[invalid_rows, "region"].tolist()
        raise ValueError(
            "Technology shares do not sum to 1.0 for the following regions: "
            + ", ".join(bad_regions)
        )

    return shares.set_index("region")


def load_cf_sheet(
    carbon_file: Path,
    sheet_name: str,
    column_mapping: dict[str, str] | str,
) -> pd.DataFrame:
    if isinstance(column_mapping, str):
        data = pd.read_excel(carbon_file, sheet_name=sheet_name)
        return pd.DataFrame(
            {
                "region": data.iloc[:, 0].astype(str).str.strip(),
                column_mapping: pd.to_numeric(data.iloc[:, 1]),
            }
        )

    data = pd.read_excel(carbon_file, sheet_name=sheet_name, header=[0, 1])
    result = pd.DataFrame({"region": data.iloc[:, 0].astype(str).str.strip()})
    for input_column, output_column in column_mapping.items():
        result[output_column] = pd.to_numeric(
            data[("Carbon footprint (kg/kWh)", input_column)]
        )
    return result


def load_center_values(carbon_file: Path) -> pd.DataFrame:
    tables = [
        load_cf_sheet(carbon_file, sheet_name, column_mapping)
        for sheet_name, column_mapping in CARBON_SHEET_SPECS
    ]

    centers = tables[0]
    for table in tables[1:]:
        centers = centers.merge(table, on="region", how="outer")

    centers = centers.set_index("region")
    centers = centers.reindex(columns=TECHNOLOGY_ORDER)
    return centers


def validate_center_values(shares: pd.DataFrame, centers: pd.DataFrame) -> pd.DataFrame:
    missing_regions = shares.index.difference(centers.index)
    if not missing_regions.empty:
        raise ValueError(
            "Center values are missing for the following regions: "
            + ", ".join(missing_regions.tolist())
        )

    aligned_centers = centers.reindex(shares.index).copy()
    for technology in TECHNOLOGY_ORDER:
        active_mask = shares[technology] > 0
        invalid_mask = active_mask & (
            aligned_centers[technology].isna() | (aligned_centers[technology] <= 0)
        )
        if invalid_mask.any():
            bad_regions = aligned_centers.index[invalid_mask].tolist()
            raise ValueError(
                f"Technology '{technology}' has missing or non-positive center values for active regions: "
                + ", ".join(bad_regions)
            )

    return aligned_centers


def run_monte_carlo(
    shares: pd.DataFrame,
    centers_per_kwh: pd.DataFrame,
    iterations: int,
    seed: int,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    total_samples = np.zeros((len(shares.index), iterations), dtype=float)

    for technology in TECHNOLOGY_ORDER:
        share_values = shares[technology].to_numpy(dtype=float)
        active_indices = np.flatnonzero(share_values > 0)
        active_centers = centers_per_kwh.iloc[active_indices][technology].to_numpy(dtype=float)
        mu = np.log(active_centers)[:, None]
        sigma = SIGMA_BY_TECHNOLOGY[technology]
        ef_draws = np.exp(rng.normal(loc=mu, scale=sigma, size=(active_indices.size, iterations)))
        total_samples[active_indices, :] += share_values[active_indices, None] * ef_draws

    return total_samples


def build_samples_table(regions: pd.Index, total_samples: np.ndarray) -> pd.DataFrame:
    samples = pd.DataFrame(total_samples.T, columns=regions)
    samples.insert(0, "iteration", np.arange(1, len(samples) + 1))
    return samples


def build_summary_table(
    shares: pd.DataFrame,
    centers_per_kwh: pd.DataFrame,
    total_samples: np.ndarray,
) -> pd.DataFrame:
    sample_count = total_samples.shape[1]
    deterministic = (shares * centers_per_kwh).sum(axis=1).to_numpy(dtype=float)
    mean = total_samples.mean(axis=1)
    median = np.median(total_samples, axis=1)
    std = total_samples.std(axis=1, ddof=1)
    mcse = std / np.sqrt(sample_count)
    ci_lower = np.quantile(total_samples, MC_CI_LOWER, axis=1)
    ci_upper = np.quantile(total_samples, MC_CI_UPPER, axis=1)

    cv = std / mean
    relative_mcse = mcse / np.abs(mean)

    unit_suffix = "kg_per_kWh"
    return pd.DataFrame(
        {
            "region": shares.index,
            f"deterministic_cf_{unit_suffix}": deterministic,
            f"mc_mean_{unit_suffix}": mean,
            f"mc_median_{unit_suffix}": median,
            f"mc_std_{unit_suffix}": std,
            f"mc_ci_2_5_{unit_suffix}": ci_lower,
            f"mc_ci_97_5_{unit_suffix}": ci_upper,
            "mc_cv": cv,
            f"mcse_{unit_suffix}": mcse,
            "relative_mcse": relative_mcse,
            f"mean_minus_deterministic_{unit_suffix}": mean - deterministic,
        }
    )


def write_output_workbook(
    output_file: Path,
    summary: pd.DataFrame,
    samples: pd.DataFrame,
) -> None:
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="summary", index=False)
        samples.to_excel(writer, sheet_name="mc_samples", index=False)


def format_region_result(summary: pd.DataFrame, region: str) -> str:
    record = summary.loc[summary["region"] == region].iloc[0]
    unit_suffix = "kg_per_kWh"
    return (
        f"{region} result (kgCO2e/kWh): "
        f"mean={record[f'mc_mean_{unit_suffix}']:.6f}, "
        f"median={record[f'mc_median_{unit_suffix}']:.6f}, "
        f"std={record[f'mc_std_{unit_suffix}']:.6f}, "
        f"MCSE={record[f'mcse_{unit_suffix}']:.6f}, "
        f"relative MCSE={record['relative_mcse']:.4%}, "
        f"95% CI=[{record[f'mc_ci_2_5_{unit_suffix}']:.6f}, "
        f"{record[f'mc_ci_97_5_{unit_suffix}']:.6f}]"
    )


def main() -> None:
    args = build_parser().parse_args()
    if args.iterations < 2:
        raise ValueError("--iterations must be at least 2.")

    shares = load_generation_shares(args.generation_file)
    centers = load_center_values(args.carbon_file)
    centers = validate_center_values(shares, centers)
    total_samples = run_monte_carlo(
        shares=shares,
        centers_per_kwh=centers,
        iterations=args.iterations,
        seed=args.seed,
    )

    summary = build_summary_table(
        shares=shares,
        centers_per_kwh=centers,
        total_samples=total_samples,
    )
    samples = build_samples_table(shares.index, total_samples)
    write_output_workbook(
        output_file=args.output_file,
        summary=summary,
        samples=samples,
    )

    print(f"Monte Carlo runs: {args.iterations}")
    print(f"Regions processed: {len(summary)}")
    print(format_region_result(summary, "National"))
    print(f"Output written to: {args.output_file}")


if __name__ == "__main__":
    main()
