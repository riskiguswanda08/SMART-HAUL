# SMART-HAUL: prototipe inovasi PROPER Emas (tambang batubara terbuka)

Model untuk menghitung dampak 4 modul inovasi angkut: jalan angkut (rolling resistance), payload, pengurangan idle, dan optimasi dispatch (linear programming).
Keluaran: liter solar, GJ, ton CO2e, Rupiah, dan BCM, baseline vs sesudah.

**Data di `data/` adalah CONTOH ILUSTRATIF dari simulasi, bukan data perusahaan.**

## Menjalankan
```
pip install pandas numpy pulp highspy
python generate_sample_data.py   # hanya jika belum punya data nyata
python smart_haul_model.py       # menulis results.json
```
Catatan: PuLP 4.x memakai `prob.add_variable(...)` dan solver `pulp.HiGHS` (butuh `highspy`).

## Mengganti dengan data nyata
- `data/fms_fuel_shift_sample.csv`: per unit per shift: date, shift, truck_id, route, haul_km_oneway, rolling_resistance_pct, operating_h, idle_h, loads, avg_payload_t, fuel_l, tonnes, bcm
- `data/loaders_sample.csv`: loader_id, pit, dig_rate_bcm_h, routes (dipisah `;`)
- Ubah faktor dan asumsi di kelas `Params` (`smart_haul_model.py`): harga solar, densitas, konsumsi idle, target.

## Sumber faktor
- ESDM, Faktor Emisi BBM dan Batubara (Minyak Solar CN48: NCV 43,27 MJ/kg; 73,28 kg CO2/GJ)
- Mandatori B40 sejak 1 Januari 2025; porsi FAME dihitung CO2 biogenik (tidak dijumlahkan)
- PROPER: Permen LH/Kepala BPLH No. 7 Tahun 2025
