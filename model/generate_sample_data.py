"""
Membuat DATA CONTOH (ILUSTRATIF, BUKAN DATA PERUSAHAAN) untuk prototipe SMART-HAUL.
Ganti file CSV di folder data/ dengan ekspor data nyata dari FMS/dispatch, fuel log, dan laporan produksi.

Struktur kolom sama dengan yang dibaca oleh smart_haul_model.py.
"""
import numpy as np
import pandas as pd
from pathlib import Path

rng = np.random.default_rng(42)
OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)

N_TRUCK = 40            # dump truck kelas ~90-100 t (ilustratif)
DAYS = 30
SHIFTS = ["DS", "NS"]
ROUTES = ["PIT-A>DISP-1", "PIT-A>DISP-2", "PIT-B>DISP-2", "PIT-B>ROM"]
ROUTE_KM = {"PIT-A>DISP-1": 2.8, "PIT-A>DISP-2": 3.6, "PIT-B>DISP-2": 4.1, "PIT-B>ROM": 5.2}
NOMINAL_PAYLOAD_T = 91.0
BCM_DENSITY = 2.2       # t/bcm material OB lepas (asumsi)

rows = []
for d in range(DAYS):
    date = pd.Timestamp("2026-10-01") + pd.Timedelta(days=d)
    for s in SHIFTS:
        rr = rng.normal(4.0 if s == "NS" else 3.5, 0.6)      # rolling resistance %, lebih buruk saat NS/hujan
        rr = float(np.clip(rr, 2.0, 6.5))
        for t in range(N_TRUCK):
            route = ROUTES[t % len(ROUTES)]
            km = ROUTE_KM[route]
            op_h = float(np.clip(rng.normal(9.2, 0.8), 6, 11))           # jam operasi efektif / shift (12 jam)
            idle_h = float(np.clip(rng.normal(1.9, 0.5), 0.5, 3.5))     # jam idle/antre mesin hidup
            cycle_min = 14 + km * 4.2 + rr * 1.1 + rng.normal(0, 1.5)
            loads = int(op_h * 60 / cycle_min)
            payload = float(np.clip(rng.normal(86.0, 7.5), 60, 110))    # sebaran payload aktual (t)
            overload_pct = float(np.mean(rng.normal(86.0, 7.5, 200) > NOMINAL_PAYLOAD_T * 1.1) * 100)
            # konsumsi BBM: idle ~ 16 L/jam, operasi bergantung grade/RR/payload
            fuel_idle = idle_h * rng.normal(16, 1.5)
            fuel_run = op_h * (52 + 6.0 * (rr - 2.0) + 0.12 * (payload - 80)) * rng.normal(1, 0.04)
            rows.append(dict(
                date=date.date(), shift=s, truck_id=f"DT{t+1:03d}", route=route,
                haul_km_oneway=km, rolling_resistance_pct=round(rr, 2),
                operating_h=round(op_h, 2), idle_h=round(idle_h, 2),
                loads=loads, avg_payload_t=round(payload, 1), overload_share_pct=round(overload_pct, 1),
                fuel_l=round(fuel_idle + fuel_run, 1),
                tonnes=round(loads * payload, 1), bcm=round(loads * payload / BCM_DENSITY, 1),
            ))

df = pd.DataFrame(rows)
df.to_csv(OUT / "fms_fuel_shift_sample.csv", index=False)

# Armada loader / excavator (ilustratif) untuk optimasi dispatch
loaders = pd.DataFrame([
    dict(loader_id="EX01", pit="PIT-A", dig_rate_bcm_h=1050, routes="PIT-A>DISP-1;PIT-A>DISP-2"),
    dict(loader_id="EX02", pit="PIT-A", dig_rate_bcm_h=950,  routes="PIT-A>DISP-1;PIT-A>DISP-2"),
    dict(loader_id="EX03", pit="PIT-B", dig_rate_bcm_h=1000, routes="PIT-B>DISP-2;PIT-B>ROM"),
    dict(loader_id="EX04", pit="PIT-B", dig_rate_bcm_h=800,  routes="PIT-B>DISP-2;PIT-B>ROM"),
])
loaders.to_csv(OUT / "loaders_sample.csv", index=False)
pd.DataFrame([dict(route=r, haul_km_oneway=k) for r, k in ROUTE_KM.items()]).to_csv(OUT / "routes_sample.csv", index=False)
print(f"Data contoh dibuat: {len(df)} baris shift-truk -> {OUT}")
