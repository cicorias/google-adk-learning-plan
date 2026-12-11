# @file 2
"""Fictitious dealer-management-system (DMS) data. No real vehicles, VINs or programs."""
from __future__ import annotations

VEHICLES: dict[str, dict] = {
    "SAMPLE00000000001": {"vin": "SAMPLE00000000001", "model": "Sedan X", "year": 2024,
                          "in_service": "2024-04-02", "mileage": 42000, "dealer_id": "D-1001"},
    "SAMPLE00000000002": {"vin": "SAMPLE00000000002", "model": "Crossover Y", "year": 2021,
                          "in_service": "2021-01-15", "mileage": 71500, "dealer_id": "D-1001"},
    "SAMPLE00000000003": {"vin": "SAMPLE00000000003", "model": "Pickup Z", "year": 2025,
                          "in_service": "2025-06-30", "mileage": 9800, "dealer_id": "D-2002"},
}

SERVICE_HISTORY: dict[str, list[dict]] = {
    "SAMPLE00000000001": [
        {"ro": "RO-1009", "date": "2026-10-01", "complaint": "harsh 2-3 shift", "dtc": ["P0730"],
         "note": "Customer reports slipping when warm."},
    ],
    "SAMPLE00000000002": [
        {"ro": "RO-2210", "date": "2026-09-12", "complaint": "check engine light", "dtc": ["P0420"],
         "note": "Catalyst efficiency below threshold."},
    ],
    "SAMPLE00000000003": [
        {"ro": "RO-3301", "date": "2026-11-20", "complaint": "infotainment reboot loop", "dtc": [],
         "note": "Software update pending."},
    ],
}

# Coverage plans: (component family, years, miles). Values are illustrative only.
PLANS = {
    "powertrain": {"components": {"engine", "transmission", "drive axle"}, "years": 5, "miles": 60000},
    "basic": {"components": {"infotainment", "electrical", "hvac", "suspension"}, "years": 3, "miles": 36000},
    "emissions": {"components": {"catalytic converter", "oxygen sensor"}, "years": 8, "miles": 80000},
}


def get_vehicle(vin: str) -> dict:
    vin = vin.strip().upper()
    return VEHICLES.get(vin, {"error": f"VIN {vin} not found"})


def get_service_history(vin: str) -> list[dict]:
    return SERVICE_HISTORY.get(vin.strip().upper(), [])


def check_coverage(vin: str, component: str, mileage: int) -> dict:
    vehicle = VEHICLES.get(vin.strip().upper())
    if not vehicle:
        return {"covered": False, "reason": "unknown VIN"}
    age_years = 2026 - int(vehicle["in_service"][:4])
    component = component.strip().lower()
    for name, plan in PLANS.items():
        if component in plan["components"]:
            covered = age_years <= plan["years"] and mileage <= plan["miles"]
            return {"covered": covered, "plan": f"{name}-{plan['years']}y-{plan['miles'] // 1000}k",
                    "reason": "within limits" if covered else "outside time/mileage limits"}
    return {"covered": False, "reason": f"component '{component}' is not a covered component"}
