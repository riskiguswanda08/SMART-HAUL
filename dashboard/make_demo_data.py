"""Data DEMO (ilustratif) untuk dashboard: Okt 2026 baseline semua pit, Nov 2026 pilot SMART-HAUL di PIT-A, PIT-B kontrol."""
import numpy as np, pandas as pd, sys
rng = np.random.default_rng(7)
ROUTE_KM = {"PIT-A>DISP-1": 2.8, "PIT-A>DISP-2": 3.6, "PIT-B>DISP-2": 4.1, "PIT-B>ROM": 5.2}
ROUTES = list(ROUTE_KM)
rows = []
for d in range(61):
    date = pd.Timestamp("2026-10-01") + pd.Timedelta(days=d)
    rain = rng.random() < 0.3
    for s in ["DS", "NS"]:
        base_rr = rng.normal(4.0 if s == "NS" else 3.5, 0.5) + (0.5 if rain else 0)
        for t in range(40):
            route = ROUTES[t % 4]; km = ROUTE_KM[route]; pit = route[:5]
            pilot = pit == "PIT-A" and date >= pd.Timestamp("2026-11-01")
            rr = float(np.clip(base_rr - (0.8 if pilot else 0) + rng.normal(0, 0.2), 2.0, 6.5))
            op_h = float(np.clip(rng.normal(9.2, 0.8), 6, 11))
            idle_h = float(np.clip(rng.normal(1.3 if pilot else 1.9, 0.45), 0.3, 3.5))
            payload = float(np.clip(rng.normal(88.5 if pilot else 86.0, 5.5 if pilot else 7.5), 60, 110))
            cycle = 14 + km * 4.2 + rr * 1.1 - (0.8 if pilot else 0) + rng.normal(0, 1.5)
            loads = int(op_h * 60 / cycle)
            fuel = idle_h * rng.normal(16, 1.5) + op_h * (52 + 6 * (rr - 2) + 0.12 * (payload - 80)) * rng.normal(1, 0.04)
            rows.append(dict(date=date.date(), shift=s, pit=pit, truck_id=f"DT{t+1:03d}", route=route,
                             haul_km_oneway=km, rolling_resistance_pct=round(rr, 2), operating_h=round(op_h, 2),
                             idle_h=round(idle_h, 2), loads=loads, avg_payload_t=round(payload, 1),
                             fuel_l=round(fuel, 1), bcm=round(loads * payload / 2.2, 1)))
pd.DataFrame(rows).to_csv(sys.argv[1], index=False)
print(len(rows))
