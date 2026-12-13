"""Implementasi kelas domain konkret, relasi Composition, dan relasi Aggregation.

Modul ini memodelkan:
1. Composition (Part-of):
   - BatteryPack dibuat secara internal oleh ElectricVehicle.__init__().
   - EngineSpec dibuat secara internal oleh FuelVehicle.__init__().
2. Inheritance & Polymorphism:
   - ElectricVehicle dan FuelVehicle mewarisi Vehicle(ABC), memanggil
     super().__init__(), dan meng-override kalkulasi sewa & efisiensi energi.
   - Customer dan Driver mewarisi Person(ABC).
3. Aggregation (Has-A independen):
   - RentalBooking menerima referensi objek Customer, Driver, dan Vehicle
     yang telah dibuat secara terpisah di luar konstruktor booking.
4. Enkapsulasi:
   - Atribut private (__mileage, __deposit_balance, __battery_pack, __engine_spec)
     dilindungi melalui Getter/Setter ter-validasi.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from exceptions.custom_exceptions import (
    InsufficientDepositError,
    InvalidBookingStateError,
    NegativeValueError,
    ValidationError,
)
from models.base import Person, PowertrainComponent, Vehicle, _validate_numeric

# Konstanta domain energi & emisi (referensi tarif Indonesia)
SPKLU_TARIFF_PER_KWH: float = 2_466.0
EV_FAST_CHARGE_PASS_PER_DAY: float = 35_000.0
LUXURY_INSURANCE_RATE: float = 0.12

FUEL_PRICES_PER_LITER: dict[str, float] = {
    "Pertalite": 10_000.0,
    "Pertamax": 12_950.0,
    "Pertamax Turbo": 14_400.0,
    "Dexlite": 13_900.0,
    "Pertamina Dex": 14_500.0,
}

CO2_KG_PER_LITER_GASOLINE: float = 2.31
CO2_KG_PER_LITER_DIESEL: float = 2.68


# ---------------------------------------------------------------------------
# 1. Komponen Internal (Composition Parts)
# ---------------------------------------------------------------------------


class BatteryPack(PowertrainComponent):
    """Komponen paket baterai internal milik ElectricVehicle (Composition)."""

    def __init__(
        self,
        capacity_kwh: float,
        range_km: float,
        fast_charge_kw: float = 100.0,
        battery_health_pct: float = 100.0,
    ) -> None:
        self._capacity_kwh: float = _validate_numeric(
            "battery_capacity_kwh", capacity_kwh, allow_zero=False
        )
        self._range_km: float = _validate_numeric(
            "range_km", range_km, allow_zero=False
        )
        self._fast_charge_kw: float = _validate_numeric(
            "fast_charge_kw", fast_charge_kw, allow_zero=False
        )
        health = _validate_numeric(
            "battery_health_pct", battery_health_pct, allow_zero=False
        )
        if health > 100.0:
            raise ValidationError(
                "Kesehatan baterai (battery_health_pct) tidak boleh melebihi 100%.",
                field_name="battery_health_pct",
            )
        self._battery_health_pct: float = round(health, 2)

    @property
    def capacity_kwh(self) -> float:
        """Kapasitas nominal baterai dalam kWh."""
        return self._capacity_kwh

    @property
    def range_km(self) -> float:
        """Jarak tempuh nominal satu kali pengisian penuh (km)."""
        return self._range_km

    @property
    def fast_charge_kw(self) -> float:
        """Daya pengisian cepat DC maksimum (kW)."""
        return self._fast_charge_kw

    @property
    def battery_health_pct(self) -> float:
        """State of Health (SoH) baterai dalam persen."""
        return self._battery_health_pct

    def effective_range_km(self) -> float:
        """Menghitung jarak tempuh efektif berdasarkan State of Health baterai."""
        return round(self._range_km * (self._battery_health_pct / 100.0), 2)

    def estimate_fast_charge_minutes(self, target_pct: float = 80.0) -> float:
        """Mengestimasi durasi pengisian cepat dari 10% hingga target_pct."""
        if not (10.0 < target_pct <= 100.0):
            raise ValidationError(
                "Target pengisian harus berada di antara 10% dan 100%.",
                field_name="target_pct",
            )
        energy_needed = self._capacity_kwh * ((target_pct - 10.0) / 100.0)
        # Faktor efisiensi pengisian DC ~85%
        hours = energy_needed / (self._fast_charge_kw * 0.85)
        return round(hours * 60.0, 1)

    def get_component_type(self) -> str:
        return "BatteryPack"

    def get_spec_summary(self) -> str:
        return (
            f"Baterai {self._capacity_kwh:.1f} kWh | Jarak {self.effective_range_km():.0f} km "
            f"| DC Fast Charge {self._fast_charge_kw:.0f} kW (SoH {self._battery_health_pct:.0f}%)"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_type": self.get_component_type(),
            "capacity_kwh": self._capacity_kwh,
            "range_km": self._range_km,
            "fast_charge_kw": self._fast_charge_kw,
            "battery_health_pct": self._battery_health_pct,
        }


class EngineSpec(PowertrainComponent):
    """Komponen spesifikasi mesin pembakaran internal milik FuelVehicle (Composition)."""

    VALID_TRANSMISSIONS: tuple[str, ...] = ("Automatic", "Manual", "CVT")

    def __init__(
        self,
        displacement_cc: int,
        fuel_type: str,
        tank_capacity_liters: float,
        km_per_liter: float,
        transmission: str = "Automatic",
    ) -> None:
        if isinstance(displacement_cc, bool) or not isinstance(displacement_cc, int):
            raise ValidationError(
                "Kapasitas mesin (displacement_cc) harus berupa bilangan bulat.",
                field_name="displacement_cc",
            )
        if displacement_cc <= 0:
            raise NegativeValueError(
                "displacement_cc", displacement_cc, allow_zero=False
            )

        cleaned_fuel = fuel_type.strip()
        if cleaned_fuel not in FUEL_PRICES_PER_LITER:
            allowed = ", ".join(FUEL_PRICES_PER_LITER.keys())
            raise ValidationError(
                f"Tipe BBM '{fuel_type}' tidak dikenali. Pilihan valid: {allowed}.",
                field_name="fuel_type",
            )

        if transmission not in self.VALID_TRANSMISSIONS:
            raise ValidationError(
                f"Transmisi '{transmission}' tidak valid. Pilihan: {self.VALID_TRANSMISSIONS}.",
                field_name="transmission",
            )

        self._displacement_cc: int = displacement_cc
        self._fuel_type: str = cleaned_fuel
        self._tank_capacity_liters: float = _validate_numeric(
            "tank_capacity_liters", tank_capacity_liters, allow_zero=False
        )
        self._km_per_liter: float = _validate_numeric(
            "km_per_liter", km_per_liter, allow_zero=False
        )
        self._transmission: str = transmission

    @property
    def displacement_cc(self) -> int:
        """Kapasitas silinder mesin dalam cc."""
        return self._displacement_cc

    @property
    def fuel_type(self) -> str:
        """Jenis bahan bakar yang digunakan mesin."""
        return self._fuel_type

    @property
    def tank_capacity_liters(self) -> float:
        """Kapasitas tangki BBM dalam liter."""
        return self._tank_capacity_liters

    @property
    def km_per_liter(self) -> float:
        """Efisiensi konsumsi bahan bakar (km per liter)."""
        return self._km_per_liter

    @property
    def transmission(self) -> str:
        """Jenis transmisi kendaraan."""
        return self._transmission

    def is_diesel(self) -> bool:
        """Menentukan apakah mesin menggunakan bahan bakar solar/diesel."""
        return self._fuel_type in ("Dexlite", "Pertamina Dex")

    def estimated_full_tank_range_km(self) -> float:
        """Mengestimasi jarak tempuh tangki penuh dalam kilometer."""
        return round(self._tank_capacity_liters * self._km_per_liter, 2)

    def get_component_type(self) -> str:
        return "EngineSpec"

    def get_spec_summary(self) -> str:
        return (
            f"Mesin {self._displacement_cc} cc ({self._transmission}) | "
            f"BBM {self._fuel_type} | Tangki {self._tank_capacity_liters:.0f} L "
            f"({self._km_per_liter:.1f} km/L)"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_type": self.get_component_type(),
            "displacement_cc": self._displacement_cc,
            "fuel_type": self._fuel_type,
            "tank_capacity_liters": self._tank_capacity_liters,
            "km_per_liter": self._km_per_liter,
            "transmission": self._transmission,
        }


# ---------------------------------------------------------------------------
# 2. Subkelas Konkret Kendaraan (Inheritance + Composition + Polymorphism)
# ---------------------------------------------------------------------------


class ElectricVehicle(Vehicle):
    """Kendaraan listrik berbasis baterai yang mewarisi Vehicle(ABC).

    Relasi Composition: objek BatteryPack diciptakan secara internal di dalam
    konstruktor __init__() sehingga siklus hidupnya terikat penuh pada objek ini.
    """

    def __init__(
        self,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int,
        daily_rate: float,
        battery_capacity_kwh: float,
        range_km: float,
        fast_charge_kw: float = 100.0,
        battery_health_pct: float = 100.0,
        mileage: float = 0.0,
        deposit_balance: float = 0.0,
        is_available: bool = True,
        tier: str = "Standard",
    ) -> None:
        super().__init__(
            vehicle_id=vehicle_id,
            license_plate=license_plate,
            brand=brand,
            model=model,
            year=year,
            daily_rate=daily_rate,
            mileage=mileage,
            deposit_balance=deposit_balance,
            is_available=is_available,
            tier=tier,
        )
        # Composition: objek BatteryPack dialokasikan secara internal di konstruktor
        self.__battery_pack: BatteryPack = BatteryPack(
            capacity_kwh=battery_capacity_kwh,
            range_km=range_km,
            fast_charge_kw=fast_charge_kw,
            battery_health_pct=battery_health_pct,
        )

    @property
    def battery_pack(self) -> BatteryPack:
        """Mengembalikan komponen internal BatteryPack (read-only)."""
        return self.__battery_pack

    def get_powertrain(self) -> BatteryPack:
        return self.__battery_pack

    def get_vehicle_type(self) -> str:
        return "electric"

    def calculate_rental_fee(self, days: int) -> float:
        """Menghitung tarif sewa EV dengan insentif eco-discount & paket SPKLU.

        Aturan kalkulasi:
        - Durasi >= 7 hari: diskon ramah lingkungan 15%.
        - Durasi >= 3 hari: diskon ramah lingkungan 10%.
        - Paket SPKLU Rp 35.000/hari (gratis untuk tier Luxury).
        - Asuransi premium +12% untuk tier Luxury.
        """
        if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
            raise NegativeValueError("days", days if isinstance(days, int) else 0, allow_zero=False)

        subtotal = self.daily_rate * days
        if days >= 7:
            subtotal *= 0.85
        elif days >= 3:
            subtotal *= 0.90

        charging_pass = 0.0 if self.tier == "Luxury" else EV_FAST_CHARGE_PASS_PER_DAY * days
        total = subtotal + charging_pass

        if self.tier == "Luxury":
            total *= 1.0 + LUXURY_INSURANCE_RATE

        return round(total, 2)

    def calculate_energy_efficiency(self) -> float:
        """Menghitung efisiensi energi listrik dalam km/kWh."""
        return round(
            self.__battery_pack.effective_range_km() / self.__battery_pack.capacity_kwh,
            2,
        )

    def get_energy_unit(self) -> str:
        return "km/kWh"

    def estimate_trip_energy_cost(self, distance_km: float) -> float:
        """Mengestimasi biaya listrik SPKLU PLN untuk jarak tempuh tertentu."""
        valid_distance = _validate_numeric("distance_km", distance_km, allow_zero=True)
        kwh_used = valid_distance / self.calculate_energy_efficiency()
        return round(kwh_used * SPKLU_TARIFF_PER_KWH, 2)

    def estimate_carbon_footprint(self, distance_km: float) -> float:
        """Kendaraan listrik menghasilkan 0.0 kg emisi karbon knalpot (zero tailpipe)."""
        _validate_numeric("distance_km", distance_km, allow_zero=True)
        return 0.0

    @classmethod
    def create_luxury_fleet(
        cls,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int = 2025,
    ) -> ElectricVehicle:
        """Alternative constructor untuk instansiasi cepat armada listrik premium."""
        return cls(
            vehicle_id=vehicle_id,
            license_plate=license_plate,
            brand=brand,
            model=model,
            year=year,
            daily_rate=2_500_000.0,
            battery_capacity_kwh=105.0,
            range_km=580.0,
            fast_charge_kw=270.0,
            battery_health_pct=100.0,
            mileage=0.0,
            deposit_balance=0.0,
            is_available=True,
            tier="Luxury",
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ElectricVehicle:
        """Merekonstruksi objek ElectricVehicle beserta BatteryPack dari dictionary."""
        battery = data["powertrain"]
        return cls(
            vehicle_id=str(data["vehicle_id"]),
            license_plate=str(data["license_plate"]),
            brand=str(data["brand"]),
            model=str(data["model"]),
            year=int(data["year"]),
            daily_rate=float(data["daily_rate"]),
            battery_capacity_kwh=float(battery["capacity_kwh"]),
            range_km=float(battery["range_km"]),
            fast_charge_kw=float(battery.get("fast_charge_kw", 100.0)),
            battery_health_pct=float(battery.get("battery_health_pct", 100.0)),
            mileage=float(data.get("mileage", 0.0)),
            deposit_balance=float(data.get("deposit_balance", 0.0)),
            is_available=bool(data.get("is_available", True)),
            tier=str(data.get("tier", "Standard")),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = self._base_dict()
        payload["vehicle_type"] = self.get_vehicle_type()
        payload["powertrain"] = self.__battery_pack.to_dict()
        return payload


class FuelVehicle(Vehicle):
    """Kendaraan berbahan bakar minyak yang mewarisi Vehicle(ABC).

    Relasi Composition: objek EngineSpec diciptakan secara internal di dalam
    konstruktor __init__() sehingga siklus hidupnya terikat penuh pada objek ini.
    """

    def __init__(
        self,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int,
        daily_rate: float,
        displacement_cc: int,
        fuel_type: str,
        tank_capacity_liters: float,
        km_per_liter: float,
        transmission: str = "Automatic",
        mileage: float = 0.0,
        deposit_balance: float = 0.0,
        is_available: bool = True,
        tier: str = "Standard",
    ) -> None:
        super().__init__(
            vehicle_id=vehicle_id,
            license_plate=license_plate,
            brand=brand,
            model=model,
            year=year,
            daily_rate=daily_rate,
            mileage=mileage,
            deposit_balance=deposit_balance,
            is_available=is_available,
            tier=tier,
        )
        # Composition: objek EngineSpec dialokasikan secara internal di konstruktor
        self.__engine_spec: EngineSpec = EngineSpec(
            displacement_cc=displacement_cc,
            fuel_type=fuel_type,
            tank_capacity_liters=tank_capacity_liters,
            km_per_liter=km_per_liter,
            transmission=transmission,
        )

    @property
    def engine_spec(self) -> EngineSpec:
        """Mengembalikan komponen internal EngineSpec (read-only)."""
        return self.__engine_spec

    def get_powertrain(self) -> EngineSpec:
        return self.__engine_spec

    def get_vehicle_type(self) -> str:
        return "fuel"

    def calculate_rental_fee(self, days: int) -> float:
        """Menghitung tarif sewa kendaraan BBM dengan biaya perawatan kapasitas mesin.

        Aturan kalkulasi:
        - Biaya perawatan mesin: +8% untuk mesin >= 2500 cc, +3% untuk < 2500 cc.
        - Diskon durasi >= 5 hari: potongan 5%.
        - Asuransi premium +12% untuk tier Luxury.
        """
        if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
            raise NegativeValueError("days", days if isinstance(days, int) else 0, allow_zero=False)

        subtotal = self.daily_rate * days
        maintenance_rate = 0.08 if self.__engine_spec.displacement_cc >= 2500 else 0.03
        subtotal *= 1.0 + maintenance_rate

        if days >= 5:
            subtotal *= 0.95

        if self.tier == "Luxury":
            subtotal *= 1.0 + LUXURY_INSURANCE_RATE

        return round(subtotal, 2)

    def calculate_energy_efficiency(self) -> float:
        """Mengembalikan efisiensi bahan bakar dalam km/L."""
        return round(self.__engine_spec.km_per_liter, 2)

    def get_energy_unit(self) -> str:
        return "km/L"

    def estimate_trip_energy_cost(self, distance_km: float) -> float:
        """Mengestimasi biaya BBM berdasarkan tipe bahan bakar dan konsumsi km/L."""
        valid_distance = _validate_numeric("distance_km", distance_km, allow_zero=True)
        liters_used = valid_distance / self.__engine_spec.km_per_liter
        price_per_liter = FUEL_PRICES_PER_LITER[self.__engine_spec.fuel_type]
        return round(liters_used * price_per_liter, 2)

    def estimate_carbon_footprint(self, distance_km: float) -> float:
        """Mengestimasi emisi CO2 (kg) berdasarkan liter BBM terbakar."""
        valid_distance = _validate_numeric("distance_km", distance_km, allow_zero=True)
        liters_used = valid_distance / self.__engine_spec.km_per_liter
        factor = (
            CO2_KG_PER_LITER_DIESEL
            if self.__engine_spec.is_diesel()
            else CO2_KG_PER_LITER_GASOLINE
        )
        return round(liters_used * factor, 2)

    @classmethod
    def create_luxury_fleet(
        cls,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int = 2025,
    ) -> FuelVehicle:
        """Alternative constructor untuk instansiasi cepat armada BBM premium."""
        return cls(
            vehicle_id=vehicle_id,
            license_plate=license_plate,
            brand=brand,
            model=model,
            year=year,
            daily_rate=2_200_000.0,
            displacement_cc=3000,
            fuel_type="Pertamax Turbo",
            tank_capacity_liters=75.0,
            km_per_liter=11.5,
            transmission="Automatic",
            mileage=0.0,
            deposit_balance=0.0,
            is_available=True,
            tier="Luxury",
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FuelVehicle:
        """Merekonstruksi objek FuelVehicle beserta EngineSpec dari dictionary."""
        engine = data["powertrain"]
        return cls(
            vehicle_id=str(data["vehicle_id"]),
            license_plate=str(data["license_plate"]),
            brand=str(data["brand"]),
            model=str(data["model"]),
            year=int(data["year"]),
            daily_rate=float(data["daily_rate"]),
            displacement_cc=int(engine["displacement_cc"]),
            fuel_type=str(engine["fuel_type"]),
            tank_capacity_liters=float(engine["tank_capacity_liters"]),
            km_per_liter=float(engine["km_per_liter"]),
            transmission=str(engine.get("transmission", "Automatic")),
            mileage=float(data.get("mileage", 0.0)),
            deposit_balance=float(data.get("deposit_balance", 0.0)),
            is_available=bool(data.get("is_available", True)),
            tier=str(data.get("tier", "Standard")),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = self._base_dict()
        payload["vehicle_type"] = self.get_vehicle_type()
        payload["powertrain"] = self.__engine_spec.to_dict()
        return payload


# ---------------------------------------------------------------------------
# 3. Entitas Pelanggan & Pengemudi (Inheritance dari Person)
# ---------------------------------------------------------------------------


class Customer(Person):
    """Entitas pelanggan penyewa kendaraan dengan saldo deposit terenkapsulasi."""

    def __init__(
        self,
        customer_id: str,
        full_name: str,
        phone: str,
        driver_license_no: str,
        deposit_balance: float = 0.0,
    ) -> None:
        super().__init__(person_id=customer_id, full_name=full_name, phone=phone)
        cleaned_sim = driver_license_no.strip().upper()
        if not cleaned_sim or len(cleaned_sim) < 6:
            raise ValidationError(
                "Nomor SIM/identitas pelanggan minimal 6 karakter.",
                field_name="driver_license_no",
            )
        self._driver_license_no: str = cleaned_sim
        self.__deposit_balance: float = 0.0
        self.deposit_balance = deposit_balance

    @property
    def customer_id(self) -> str:
        return self._person_id

    @property
    def driver_license_no(self) -> str:
        return self._driver_license_no

    @property
    def deposit_balance(self) -> float:
        """Getter saldo deposit pelanggan terenkapsulasi (__deposit_balance)."""
        return self.__deposit_balance

    @deposit_balance.setter
    def deposit_balance(self, value: float) -> None:
        """Setter saldo deposit pelanggan: menolak angka negatif."""
        self.__deposit_balance = round(
            _validate_numeric("deposit_balance", value, allow_zero=True),
            2,
        )

    def top_up_deposit(self, amount: float) -> float:
        """Menambahkan saldo deposit pelanggan secara ter-validasi."""
        valid_amount = _validate_numeric("top_up_amount", amount, allow_zero=False)
        self.deposit_balance = self.deposit_balance + valid_amount
        return self.deposit_balance

    def deduct_deposit(self, amount: float) -> float:
        """Memotong saldo deposit pelanggan untuk jaminan transaksi."""
        valid_amount = _validate_numeric("deduct_amount", amount, allow_zero=False)
        if valid_amount > self.deposit_balance:
            raise InsufficientDepositError(
                required=valid_amount,
                provided=self.deposit_balance,
                reason=f"Saldo deposit pelanggan {self.full_name} tidak mencukupi",
            )
        self.deposit_balance = self.deposit_balance - valid_amount
        return self.deposit_balance

    def refund_deposit(self, amount: float) -> float:
        """Mengembalikan sisa deposit sewa ke saldo pelanggan."""
        valid_amount = _validate_numeric("refund_amount", amount, allow_zero=True)
        self.deposit_balance = self.deposit_balance + valid_amount
        return self.deposit_balance

    def get_role_label(self) -> str:
        return "Pelanggan"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Customer:
        return cls(
            customer_id=str(data["customer_id"]),
            full_name=str(data["full_name"]),
            phone=str(data["phone"]),
            driver_license_no=str(data["driver_license_no"]),
            deposit_balance=float(data.get("deposit_balance", 0.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "customer_id": self._person_id,
            "full_name": self._full_name,
            "phone": self._phone,
            "driver_license_no": self._driver_license_no,
            "deposit_balance": self.__deposit_balance,
        }


class Driver(Person):
    """Entitas pengemudi profesional yang dapat diagregasikan ke pemesanan."""

    VALID_LICENSE_CLASSES: tuple[str, ...] = ("SIM A", "SIM A Umum", "SIM B1", "SIM B2")

    def __init__(
        self,
        driver_id: str,
        full_name: str,
        phone: str,
        license_class: str = "SIM A Umum",
        daily_driver_fee: float = 250_000.0,
        experience_years: int = 3,
        is_available: bool = True,
    ) -> None:
        super().__init__(person_id=driver_id, full_name=full_name, phone=phone)
        if license_class not in self.VALID_LICENSE_CLASSES:
            raise ValidationError(
                f"Golongan SIM '{license_class}' tidak valid. Pilih: {self.VALID_LICENSE_CLASSES}.",
                field_name="license_class",
            )
        if (
            isinstance(experience_years, bool)
            or not isinstance(experience_years, int)
            or experience_years < 0
        ):
            raise NegativeValueError(
                "experience_years",
                experience_years if isinstance(experience_years, int) else -1,
                allow_zero=True,
            )

        self._license_class: str = license_class
        self._daily_driver_fee: float = _validate_numeric(
            "daily_driver_fee", daily_driver_fee, allow_zero=False
        )
        self._experience_years: int = experience_years
        self._is_available: bool = bool(is_available)

    @property
    def driver_id(self) -> str:
        return self._person_id

    @property
    def license_class(self) -> str:
        return self._license_class

    @property
    def daily_driver_fee(self) -> float:
        return self._daily_driver_fee

    @property
    def experience_years(self) -> int:
        return self._experience_years

    @property
    def is_available(self) -> bool:
        return self._is_available

    def set_availability(self, available: bool) -> None:
        self._is_available = bool(available)

    def calculate_driver_fee(self, days: int) -> float:
        if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
            raise NegativeValueError("days", days if isinstance(days, int) else 0, allow_zero=False)
        return round(self._daily_driver_fee * days, 2)

    def get_role_label(self) -> str:
        return "Pengemudi"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Driver:
        return cls(
            driver_id=str(data["driver_id"]),
            full_name=str(data["full_name"]),
            phone=str(data["phone"]),
            license_class=str(data.get("license_class", "SIM A Umum")),
            daily_driver_fee=float(data.get("daily_driver_fee", 250_000.0)),
            experience_years=int(data.get("experience_years", 1)),
            is_available=bool(data.get("is_available", True)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "driver_id": self._person_id,
            "full_name": self._full_name,
            "phone": self._phone,
            "license_class": self._license_class,
            "daily_driver_fee": self._daily_driver_fee,
            "experience_years": self._experience_years,
            "is_available": self._is_available,
        }


# ---------------------------------------------------------------------------
# 4. Entitas Pemesanan Sewa (Aggregation: Customer, Driver, Vehicle)
# ---------------------------------------------------------------------------


class RentalBooking:
    """Transaksi penyewaan yang mengagregasikan Customer, Driver, dan Vehicle.

    Relasi Aggregation:
    Objek customer, driver, dan vehicle dibuat di luar kelas ini dan dilewatkan
    sebagai argumen konstruktor. Apabila RentalBooking selesai atau dihapus,
    objek Customer, Driver, dan Vehicle tetap hidup secara independen.
    """

    VALID_STATUSES: tuple[str, ...] = ("ACTIVE", "COMPLETED", "CANCELLED")

    def __init__(
        self,
        booking_id: str,
        customer: Customer,
        driver: Driver | None,
        vehicle: Vehicle,
        days: int,
        deposit_balance: float,
        status: str = "ACTIVE",
        created_at: str | None = None,
        completed_at: str | None = None,
        distance_traveled_km: float = 0.0,
        damage_penalty: float = 0.0,
        refunded_deposit: float = 0.0,
    ) -> None:
        cleaned_id = booking_id.strip().upper()
        if not cleaned_id:
            raise ValidationError("ID pemesanan tidak boleh kosong.", field_name="booking_id")
        if not isinstance(customer, Customer):
            raise ValidationError(
                "Argumen customer harus berupa instance dari kelas Customer.",
                field_name="customer",
            )
        if driver is not None and not isinstance(driver, Driver):
            raise ValidationError(
                "Argumen driver harus berupa instance dari kelas Driver atau None.",
                field_name="driver",
            )
        if not isinstance(vehicle, Vehicle):
            raise ValidationError(
                "Argumen vehicle harus berupa instance dari subkelas Vehicle.",
                field_name="vehicle",
            )
        if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
            raise NegativeValueError("days", days if isinstance(days, int) else 0, allow_zero=False)
        if status not in self.VALID_STATUSES:
            raise ValidationError(
                f"Status pemesanan '{status}' tidak valid.",
                field_name="status",
            )

        self._booking_id: str = cleaned_id
        # Aggregation: memegang referensi objek eksternal
        self._customer: Customer = customer
        self._driver: Driver | None = driver
        self._vehicle: Vehicle = vehicle

        self._days: int = days
        self._status: str = status
        self._created_at: str = created_at or datetime.now().isoformat(timespec="seconds")
        self._completed_at: str | None = completed_at

        # Kalkulasi polimorfik biaya sewa kendaraan + jasa pengemudi
        self._vehicle_rental_fee: float = self._vehicle.calculate_rental_fee(days)
        self._driver_fee: float = (
            self._driver.calculate_driver_fee(days) if self._driver is not None else 0.0
        )
        self._total_rental_fee: float = round(
            self._vehicle_rental_fee + self._driver_fee, 2
        )

        # Enkapsulasi saldo deposit sewa (__deposit_balance) dengan Setter ter-validasi
        self.__deposit_balance: float = 0.0
        self.deposit_balance = deposit_balance

        self._distance_traveled_km: float = _validate_numeric(
            "distance_traveled_km", distance_traveled_km, allow_zero=True
        )
        self._damage_penalty: float = _validate_numeric(
            "damage_penalty", damage_penalty, allow_zero=True
        )
        self._refunded_deposit: float = _validate_numeric(
            "refunded_deposit", refunded_deposit, allow_zero=True
        )

    @property
    def booking_id(self) -> str:
        return self._booking_id

    @property
    def customer(self) -> Customer:
        return self._customer

    @property
    def driver(self) -> Driver | None:
        return self._driver

    @property
    def vehicle(self) -> Vehicle:
        return self._vehicle

    @property
    def days(self) -> int:
        return self._days

    @property
    def status(self) -> str:
        return self._status

    @property
    def vehicle_rental_fee(self) -> float:
        return self._vehicle_rental_fee

    @property
    def driver_fee(self) -> float:
        return self._driver_fee

    @property
    def total_rental_fee(self) -> float:
        return self._total_rental_fee

    @property
    def deposit_balance(self) -> float:
        """Getter saldo deposit sewa aktif pada transaksi (__deposit_balance)."""
        return self.__deposit_balance

    @deposit_balance.setter
    def deposit_balance(self, value: float) -> None:
        """Setter deposit sewa ter-validasi: menolak angka negatif."""
        self.__deposit_balance = round(
            _validate_numeric("deposit_balance", value, allow_zero=True),
            2,
        )

    @property
    def created_at(self) -> str:
        return self._created_at

    @property
    def completed_at(self) -> str | None:
        return self._completed_at

    @property
    def distance_traveled_km(self) -> float:
        return self._distance_traveled_km

    @property
    def damage_penalty(self) -> float:
        return self._damage_penalty

    @property
    def refunded_deposit(self) -> float:
        return self._refunded_deposit

    @staticmethod
    def calculate_required_deposit(vehicle: Vehicle, total_fee: float) -> float:
        """Menghitung batas minimum deposit sewa berdasarkan tier kendaraan."""
        ratio = 0.40 if vehicle.tier == "Luxury" else 0.30
        minimum_floor = 1_000_000.0 if vehicle.tier == "Luxury" else 500_000.0
        return round(max(total_fee * ratio, minimum_floor), 2)

    def complete(self, distance_km: float, damage_penalty: float = 0.0) -> float:
        """Menyelesaikan pemesanan, memotong penalti (jika ada), dan mengembalikan refund."""
        if self._status != "ACTIVE":
            raise InvalidBookingStateError(
                self._booking_id, self._status, "complete"
            )
        valid_distance = _validate_numeric("distance_km", distance_km, allow_zero=True)
        valid_penalty = _validate_numeric("damage_penalty", damage_penalty, allow_zero=True)

        deducted_from_deposit = min(valid_penalty, self.deposit_balance)
        refund = round(self.deposit_balance - deducted_from_deposit, 2)

        self.deposit_balance = 0.0
        self._distance_traveled_km = round(valid_distance, 2)
        self._damage_penalty = round(valid_penalty, 2)
        self._refunded_deposit = refund
        self._status = "COMPLETED"
        self._completed_at = datetime.now().isoformat(timespec="seconds")
        return refund

    def cancel(self, cancellation_fee_rate: float = 0.10) -> tuple[float, float]:
        """Membatalkan pemesanan aktif; mengembalikan (admin_fee, refunded_amount)."""
        if self._status != "ACTIVE":
            raise InvalidBookingStateError(
                self._booking_id, self._status, "cancel"
            )
        admin_fee = round(self.deposit_balance * cancellation_fee_rate, 2)
        refund = round(self.deposit_balance - admin_fee, 2)
        self.deposit_balance = 0.0
        self._damage_penalty = admin_fee
        self._refunded_deposit = refund
        self._status = "CANCELLED"
        self._completed_at = datetime.now().isoformat(timespec="seconds")
        return admin_fee, refund

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        customer: Customer,
        driver: Driver | None,
        vehicle: Vehicle,
    ) -> RentalBooking:
        """Merekonstruksi RentalBooking sambil mempertahankan referensi Aggregation."""
        return cls(
            booking_id=str(data["booking_id"]),
            customer=customer,
            driver=driver,
            vehicle=vehicle,
            days=int(data["days"]),
            deposit_balance=float(data.get("deposit_balance", 0.0)),
            status=str(data.get("status", "ACTIVE")),
            created_at=data.get("created_at"),
            completed_at=data.get("completed_at"),
            distance_traveled_km=float(data.get("distance_traveled_km", 0.0)),
            damage_penalty=float(data.get("damage_penalty", 0.0)),
            refunded_deposit=float(data.get("refunded_deposit", 0.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "booking_id": self._booking_id,
            "customer_id": self._customer.customer_id,
            "driver_id": self._driver.driver_id if self._driver is not None else None,
            "vehicle_id": self._vehicle.vehicle_id,
            "days": self._days,
            "status": self._status,
            "vehicle_rental_fee": self._vehicle_rental_fee,
            "driver_fee": self._driver_fee,
            "total_rental_fee": self._total_rental_fee,
            "deposit_balance": self.__deposit_balance,
            "created_at": self._created_at,
            "completed_at": self._completed_at,
            "distance_traveled_km": self._distance_traveled_km,
            "damage_penalty": self._damage_penalty,
            "refunded_deposit": self._refunded_deposit,
        }
