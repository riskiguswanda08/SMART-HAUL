"""
SMART-HAUL: Sistem Optimasi Angkut Terintegrasi untuk efisiensi energi, penurunan emisi,
efisiensi biaya dan peningkatan produksi di tambang batubara terbuka.

Empat tuas (lever) inovasi:
  L1  Manajemen kualitas jalan angkut (target rolling resistance)  -> efek dihitung dari regresi data FMS
  L2  Manajemen payload (kurangi underload/overload)               -> asumsi target payload rata-rata
  L3  Pengurangan idle (auto-shutdown + antrean berkurang)         -> asumsi % idle berkurang
  L4  Optimasi dispatch (Linear Programming, PuLP)                 -> alokasi truk ke rute/loader

Keluaran: baseline vs sesudah dalam liter BBM, GJ energi, ton CO2e, Rupiah, dan BCM produksi.
Semua angka bergantung pada data input. Data di folder data/ adalah CONTOH ILUSTRATIF.

Pemakaian:
    python generate_sample_data.py          # hanya jika belum punya data nyata
    python smart_haul_model.py              # menulis results.json
"""
import json
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd
import pulp

HERE = Path(__file__).parent
DATA = HERE / "data"


@dataclass
class Params:
    # --- Konversi energi & emisi (sumber: ESDM "Faktor Emisi BBM dan Batubara", Minyak Solar CN48) ---
    solar_ncv_mj_per_kg: float = 43.27
    solar_density_kg_per_l: float = 0.84          # asumsi umum solar; ganti dengan COA pemasok
    solar_ef_kgco2_per_gj: float = 73.28          # ton CO2/TJ = kg CO2/GJ
    biodiesel_share: float = 0.40                 # B40 (mandatori 2025); porsi FAME dihitung CO2 biogenik = 0
    fame_lhv_mj_per_l: float = 33.0               # asumsi nilai kalor FAME
    ch4_n2o_uplift: float = 0.01                  # tambahan ~1% CO2e untuk CH4 + N2O (asumsi, IPCC mobile)
    # --- Biaya ---
    fuel_price_rp_per_l: float = 13_500           # ASUMSI harga solar industri; ganti dengan harga kontrak
    # --- Target inovasi (asumsi yang harus divalidasi dengan uji coba) ---
    rr_target_pct: float = 3.0                    # L1 target rolling resistance
    payload_target_t: float = 88.0                # L2 target rata-rata payload (nominal 91 t)
    idle_reduction_frac: float = 0.30             # L3 idle berkurang 30%
    idle_rate_l_per_h: float = 16.0               # konsumsi idle (cek spesifikasi OEM / data FMS)
    payload_fuel_l_per_t_h: float = 0.12          # tambahan L/jam per ton payload (dari regresi bila tersedia)
    annualize_days: float = 365.0


def fuel_to_energy_emission(liters: float, p: Params):
    """Mengubah liter B40 menjadi GJ energi dan ton CO2e (hanya porsi fosil)."""
    solar_mj_per_l = p.solar_ncv_mj_per_kg * p.solar_density_kg_per_l
    fossil_l = liters * (1 - p.biodiesel_share)
    fame_l = liters * p.biodiesel_share
    gj = (fossil_l * solar_mj_per_l + fame_l * p.fame_lhv_mj_per_l) / 1000
    tco2e = fossil_l * solar_mj_per_l / 1000 * p.solar_ef_kgco2_per_gj / 1000 * (1 + p.ch4_n2o_uplift)
    return gj, tco2e


def fit_rr_effects(df: pd.DataFrame):
    """Regresi linear dari data: konsumsi BBM saat jalan (L/jam) dan waktu siklus (menit) terhadap RR."""
    run_fuel_rate = (df.fuel_l - df.idle_h * Params().idle_rate_l_per_h) / df.operating_h
    cycle_min = df.operating_h * 60 / df.loads.clip(lower=1)
    X = np.column_stack([np.ones(len(df)), df.rolling_resistance_pct, df.haul_km_oneway])
    b_fuel, *_ = np.linalg.lstsq(X, run_fuel_rate, rcond=None)
    b_cycle, *_ = np.linalg.lstsq(X, cycle_min, rcond=None)
    return dict(fuel_l_per_h_per_rr=float(b_fuel[1]), cycle_min_per_rr=float(b_cycle[1]))


def optimize_dispatch(df: pd.DataFrame, loaders: pd.DataFrame):
    """LP: alokasi truk ke rute untuk memaksimalkan BCM/jam, dibatasi kapasitas gali loader dan jumlah truk."""
    g = df.groupby("route").agg(loads=("loads", "sum"), op_h=("operating_h", "sum"),
                                payload=("avg_payload_t", "mean"), trucks=("truck_id", "nunique"))
    density = (df.tonnes.sum() / df.bcm.sum())
    g["bcm_per_truck_h"] = g.loads / g.op_h * g.payload / density
    n_trucks = int(df.truck_id.nunique())
    base_bcm_h = float((g.bcm_per_truck_h * g.trucks).sum())

    prob = pulp.LpProblem("dispatch", pulp.LpMaximize)
    # PuLP >= 4 membuat variabel lewat problem.add_variable
    x = {r: prob.add_variable(f"x_{i}", lowBound=0, cat="Integer") for i, r in enumerate(g.index)}
    prob += pulp.lpSum(x[r] * g.loc[r, "bcm_per_truck_h"] for r in g.index)
    prob += pulp.lpSum(x.values()) <= n_trucks
    # Batasan rencana tambang: tiap rute minimal 50% dari alokasi saat ini (kapasitas disposal/ROM, sekuens)
    for r in g.index:
        prob += x[r] >= int(np.floor(g.loc[r, "trucks"] * 0.5))
    for _, L in loaders.groupby("pit"):
        routes = sorted({r for rs in L.routes for r in rs.split(";")} & set(g.index))
        prob += pulp.lpSum(x[r] * g.loc[r, "bcm_per_truck_h"] for r in routes) <= L.dig_rate_bcm_h.sum() * 0.85
    solve_status = prob.solve(pulp.HiGHS(msg=False))  # pip install highspy
    alloc = {r: int(x[r].value()) for r in g.index}
    opt_bcm_h = float(sum(alloc[r] * g.loc[r, "bcm_per_truck_h"] for r in g.index))
    return dict(status="Optimal" if "Optimal" in str(solve_status) else str(solve_status).splitlines()[0], base_alloc=g.trucks.astype(int).to_dict(),
                opt_alloc=alloc, base_bcm_h=base_bcm_h, opt_bcm_h=opt_bcm_h,
                gain_frac=opt_bcm_h / base_bcm_h - 1)


def run(p: Params = Params()):
    df = pd.read_csv(DATA / "fms_fuel_shift_sample.csv")
    loaders = pd.read_csv(DATA / "loaders_sample.csv")
    days = df.date.nunique()
    k = p.annualize_days / days

    base_fuel = df.fuel_l.sum() * k
    base_bcm = df.bcm.sum() * k
    eff = fit_rr_effects(df)

    # L1 jalan angkut
    rr_gap = (df.rolling_resistance_pct - p.rr_target_pct).clip(lower=0)
    l1_fuel = float((rr_gap * eff["fuel_l_per_h_per_rr"] * df.operating_h).sum() * k)
    cycle = df.operating_h * 60 / df.loads.clip(lower=1)
    l1_prod_frac = float((cycle / (cycle - rr_gap * eff["cycle_min_per_rr"])).mean() - 1)

    # L2 payload: muatan lebih penuh -> ton per ritase naik; BBM/jam sedikit naik karena muatan lebih berat
    cur_payload = df.avg_payload_t.mean()
    l2_prod_frac = max(p.payload_target_t / cur_payload - 1, 0)
    l2_fuel = -float(max(p.payload_target_t - cur_payload, 0) * p.payload_fuel_l_per_t_h * df.operating_h.sum() * k)

    # L3 idle
    l3_fuel = float(df.idle_h.sum() * k * p.idle_reduction_frac * p.idle_rate_l_per_h)

    # L4 dispatch (produksi naik pada jam armada yang sama)
    disp = optimize_dispatch(df, loaders)
    l4_prod_frac = max(disp["gain_frac"], 0)

    # Kerangka hitung: jam operasi armada TETAP. fuel_l = BBM yang dihemat (negatif = bertambah).
    levers = {
        "L1_jalan_angkut": dict(fuel_l=l1_fuel, prod_frac=l1_prod_frac),
        "L2_payload": dict(fuel_l=l2_fuel, prod_frac=l2_prod_frac),
        "L3_idle": dict(fuel_l=l3_fuel, prod_frac=0.0),
        "L4_dispatch": dict(fuel_l=0.0, prod_frac=l4_prod_frac),
    }
    for v in levers.values():
        v["gj"], v["tco2e"] = fuel_to_energy_emission(v["fuel_l"], p)
        v["rp"] = v["fuel_l"] * p.fuel_price_rp_per_l
        v["bcm"] = base_bcm * v["prod_frac"]

    prod_mult = float(np.prod([1 + v["prod_frac"] for v in levers.values()]))
    # Skenario B: jam armada tetap -> produksi naik
    b_fuel = base_fuel - sum(v["fuel_l"] for v in levers.values())
    b_bcm = base_bcm * prod_mult
    # Skenario A: produksi tetap (rencana tambang sama) -> BBM turun sesuai intensitas baru
    a_fuel = b_fuel / b_bcm * base_bcm

    def block(fuel, bcm):
        gj, t = fuel_to_energy_emission(fuel, p)
        return dict(fuel_l=fuel, gj=gj, tco2e=t, rp=fuel * p.fuel_price_rp_per_l, bcm=bcm,
                    l_per_bcm=fuel / bcm, mj_per_bcm=gj * 1000 / bcm, kgco2e_per_bcm=t * 1000 / bcm)

    res = dict(
        catatan="Hasil dari DATA CONTOH ILUSTRATIF. Ganti data/ dengan data perusahaan sebelum dipakai di dokumen PROPER.",
        params=asdict(p), regresi=eff, dispatch=disp, days_in_data=int(days),
        baseline=block(base_fuel, base_bcm),
        skenario_A_produksi_tetap=block(a_fuel, base_bcm),
        skenario_B_jam_armada_tetap=block(b_fuel, b_bcm),
        levers=levers,
    )
    (HERE / "results.json").write_text(json.dumps(res, indent=2, default=float))
    return res


if __name__ == "__main__":
    r = run()
    print(f"Regresi: +1% RR -> +{r['regresi']['fuel_l_per_h_per_rr']:.2f} L/jam, +{r['regresi']['cycle_min_per_rr']:.2f} menit/siklus")
    print(f"Dispatch LP: {r['dispatch']['status']}, produksi +{r['dispatch']['gain_frac']*100:.1f}%  {r['dispatch']['opt_alloc']}")
    for k_, v in r["levers"].items():
        print(f"{k_:18s} hemat BBM {v['fuel_l']/1e3:8.0f} kL  {v['gj']:8.0f} GJ  {v['tco2e']:7.0f} tCO2e  Rp {v['rp']/1e9:6.2f} M  prod +{v['prod_frac']*100:4.1f}%")
    for name in ["baseline", "skenario_A_produksi_tetap", "skenario_B_jam_armada_tetap"]:
        x = r[name]
        print(f"{name:28s} {x['fuel_l']/1e3:8,.0f} kL | {x['gj']:9,.0f} GJ | {x['tco2e']:7,.0f} tCO2e | Rp {x['rp']/1e9:6.1f} M | {x['bcm']/1e6:5.2f} Mbcm | {x['l_per_bcm']:.3f} L/bcm")
