#!/usr/bin/env python3
"""
Extract empirical utility priors & independent external benchmark summaries from
the acquired external datasets (DS-01, DS-02, DS-07, DS-11, DS-12, DS-18).
Saves compact derived statistics to data/external/external_priors.json.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "external" / "raw"
PRIORS_PATH = ROOT / "data" / "external" / "external_priors.json"


def fetch_nyc_water_only():
    dest = RAW_DIR / "DS-12" / "nyc_water_system_only.csv"
    if not dest.exists():
        url = (
            "https://data.cityofnewyork.us/resource/erm2-nwe9.csv"
            "?complaint_type=Water%20System&$limit=800"
            "&$select=unique_key,created_date,complaint_type,descriptor,borough,status"
        )
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "HydroCommand/1.0"})
            if r.status_code == 200 and len(r.content) > 500:
                dest.write_bytes(r.content)
        except Exception:
            pass
    return dest if dest.exists() else None


def main():
    priors = {}

    # 1. DS-11: German Hourly Water Demand -> weekday/weekend ratio, night-to-daily ratio, temperature elasticity
    ds11_path = RAW_DIR / "DS-11" / "waterconsumption_noNaN.csv"
    if ds11_path.exists():
        df = pd.read_csv(ds11_path)
        df["Date_dt"] = pd.to_datetime(df["Date"], format="mixed", dayfirst=False)
        df["hour"] = df["Time"].astype(str).str.strip().str.slice(0, 2).astype(int)
        daily = df.groupby("Date_dt").agg(
            daily_consumption=("Consumption", "sum"),
            night_min=("Consumption", lambda s: s[df.loc[s.index, "hour"].isin([1, 2, 3, 4])].min()),
            mean_temp=("Temperature", "mean"),
        ).dropna()
        daily["dow"] = daily.index.dayofweek
        daily["is_weekend"] = daily["dow"] >= 5
        wknd_ratio = float(
            daily.loc[daily["is_weekend"], "daily_consumption"].mean()
            / daily.loc[~daily["is_weekend"], "daily_consumption"].mean()
        )
        cv = float(daily["daily_consumption"].std() / daily["daily_consumption"].mean())
        hot_days = daily[daily["mean_temp"] >= daily["mean_temp"].quantile(0.90)]
        mild_days = daily[daily["mean_temp"].between(daily["mean_temp"].quantile(0.40), daily["mean_temp"].quantile(0.60))]
        heat_uplift = float(hot_days["daily_consumption"].mean() / mild_days["daily_consumption"].mean() - 1.0)
        night_ratio = float((daily["night_min"] / (daily["daily_consumption"] / 24.0)).median())
        priors["DS-11_german_demand"] = {
            "records": int(len(df)),
            "days": int(len(daily)),
            "weekend_to_weekday_ratio": round(wknd_ratio, 4),
            "daily_cv": round(cv, 4),
            "p90_heat_demand_uplift": round(heat_uplift, 4),
            "median_night_to_avg_hourly_ratio": round(night_ratio, 4),
        }

    # 2. DS-01: KIOS Real-World Leakage Repairs -> repeated report rate & severity distribution
    ds01_rep = RAW_DIR / "DS-01" / "data__processed_reports_data__leak_reports.csv"
    if ds01_rep.exists():
        df1 = pd.read_csv(ds01_rep)
        sev_dist = df1["severity"].value_counts(normalize=True).round(4).to_dict() if "severity" in df1 else {}
        rep_rate = float(df1["repeated"].mean()) if "repeated" in df1 else 0.0
        priors["DS-01_kios_repairs"] = {
            "records": int(len(df1)),
            "repeated_report_rate": round(rep_rate, 4),
            "severity_distribution": sev_dist,
        }

    # 3. DS-02: BattLeDIM 2018 Leakages -> real leak onset durations & magnitude stats
    ds02_path = RAW_DIR / "DS-02" / "2018_Leakages.csv"
    if ds02_path.exists():
        df2 = pd.read_csv(ds02_path, sep=";", decimal=",")
        pipe_cols = [c for c in df2.columns if c != "Timestamp"]
        active_durations_days = []
        peak_flows = []
        for col in pipe_cols:
            s = pd.to_numeric(df2[col], errors="coerce").fillna(0.0)
            nz = s[s > 0]
            if len(nz) > 0:
                active_durations_days.append(len(nz) * 5 / (60 * 24))
                peak_flows.append(float(nz.max()))
        priors["DS-02_battledim_2018"] = {
            "timesteps_5min": int(len(df2)),
            "leak_pipes": len(active_durations_days),
            "median_leak_duration_days": round(float(np.median(active_durations_days)), 2),
            "median_peak_leak_flow": round(float(np.median(peak_flows)), 2),
        }

    # 4. DS-07: Slovak Multisource Water Network Dataset -> independent external fault benchmark stats
    ds07_path = RAW_DIR / "DS-07" / "input_model_potenc_predXfault7_A.csv"
    if ds07_path.exists():
        df7 = pd.read_csv(ds07_path)
        fault_rate = float(df7["fault_d7"].mean()) if "fault_d7" in df7 else 0.0
        priors["DS-07_slovak_wdn"] = {
            "hourly_records": int(len(df7)),
            "features": int(df7.shape[1] - 2),
            "positive_fault_hours": int(df7["fault_d7"].sum()) if "fault_d7" in df7 else 0,
            "fault_prevalence": round(fault_rate, 4),
        }

    # 5. DS-12: NYC Water System Complaints
    nyc_water = fetch_nyc_water_only()
    if nyc_water and nyc_water.exists():
        df12 = pd.read_csv(nyc_water)
        top_desc = df12["descriptor"].value_counts().head(8).to_dict() if "descriptor" in df12 else {}
        priors["DS-12_nyc_water_complaints"] = {
            "records": int(len(df12)),
            "top_descriptors": top_desc,
        }

    # 6. DS-18: Burst Detection Flows
    ds18_path = RAW_DIR / "DS-18" / "WDts1__WDts1_only_flows.csv"
    if ds18_path.exists():
        df18 = pd.read_csv(ds18_path, sep=";")
        priors["DS-18_burst_flows"] = {
            "hourly_records": int(len(df18)),
            "flow_meters": int(df18.shape[1] - 1),
            "meter1_mean": round(float(df18["flow_meter1"].mean()), 3),
            "meter1_std": round(float(df18["flow_meter1"].std()), 3),
        }

    PRIORS_PATH.write_text(json.dumps(priors, indent=2), encoding="utf-8")
    print("Extracted external priors:")
    print(json.dumps(priors, indent=2))


if __name__ == "__main__":
    main()
