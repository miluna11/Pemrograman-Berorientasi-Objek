"""Deklarasi kelas induk abstrak (ABC) dan kontrak antarmuka sistem armada.

Modul ini hanya berisi kelas abstrak dan metode abstrak sesuai prinsip
Separation of Concerns:
- PowertrainComponent(ABC): kontrak komponen penggerak internal (Composition).
- Person(ABC): kontrak entitas individu (Customer & Driver).
- Vehicle(ABC): kelas induk abstrak armada kendaraan dengan enkapsulasi
  __mileage, validasi nomor plat (@staticmethod), dan kontrak kalkulasi sewa
  serta efisiensi energi.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any

from exceptions.custom_exceptions import (
    InvalidLicensePlateError,
    InvalidOdometerRollbackError,
    NegativeValueError,
    ValidationError,
)

# Pola TNKB Indonesia: 1-2 huruf kode wilayah, spasi, 1-4 angka (tanpa 0 di depan),
# spasi, 1-3 huruf seri belakang. Contoh: "DB 1234 AB", "B 8899 EV".
_INDONESIAN_PLATE_PATTERN = re.compile(r"^[A-Z]{1,2} [1-9][0-9]{0,3} [A-Z]{1,3}$")


def _validate_numeric(
    field_name: str,
    value: float | int,
    *,
    allow_zero: bool = True,
) -> float:
    """Memvalidasi nilai numerik agar bertipe angka dan memenuhi batas bawah."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(
            f"Atribut '{field_name}' harus berupa angka yang valid.",
            field_name=field_name,
        )
    numeric_value = float(value)
    if allow_zero and numeric_value < 0:
        raise NegativeValueError(field_name, numeric_value, allow_zero=True)
    if not allow_zero and numeric_value <= 0:
        raise NegativeValueError(field_name, numeric_value, allow_zero=False)
    return numeric_value


class PowertrainComponent(ABC):
    """Kontrak abstrak untuk komponen sistem penggerak internal kendaraan.

    Objek turunan (BatteryPack / EngineSpec) hanya diciptakan secara internal
    di dalam konstruktor kendaraan untuk menegakkan relasi Composition.
    """

    @abstractmethod
    def get_component_type(self) -> str:
        """Mengembalikan nama jenis komponen penggerak."""

    @abstractmethod
    def get_spec_summary(self) -> str:
        """Mengembalikan ringkasan spesifikasi teknis komponen."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Mengonversi status komponen menjadi dictionary siap-JSON."""


class Person(ABC):
    """Kelas induk abstrak untuk entitas manusia dalam sistem rental."""

    def __init__(self, person_id: str, full_name: str, phone: str) -> None:
        cleaned_id = person_id.strip().upper()
        cleaned_name = full_name.strip()
        cleaned_phone = phone.strip()

        if not cleaned_id:
            raise ValidationError("ID tidak boleh kosong.", field_name="person_id")
        if not cleaned_name:
            raise ValidationError("Nama lengkap tidak boleh kosong.", field_name="full_name")
        if not cleaned_phone or len(cleaned_phone) < 8:
            raise ValidationError(
                "Nomor telepon minimal terdiri dari 8 karakter.",
                field_name="phone",
            )

        self._person_id: str = cleaned_id
        self._full_name: str = cleaned_name
        self._phone: str = cleaned_phone

    @property
    def person_id(self) -> str:
        """Mengembalikan pengenal unik entitas."""
        return self._person_id

    @property
    def full_name(self) -> str:
        """Mengembalikan nama lengkap entitas."""
        return self._full_name

    @property
    def phone(self) -> str:
        """Mengembalikan nomor telepon entitas."""
        return self._phone

    @abstractmethod
    def get_role_label(self) -> str:
        """Mengembalikan label peran entitas di dalam sistem."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Mengonversi objek menjadi dictionary siap-JSON."""


class Vehicle(ABC):
    """Kelas induk abstrak seluruh kendaraan pada armada rental.

    Menerapkan:
    - Abstraksi melalui ABC & @abstractmethod.
    - Enkapsulasi ketat pada atribut private __mileage dan __deposit_balance
      (Name Mangling) dengan Getter & Setter ter-validasi.
    - Static Method validate_license_plate() untuk validasi format TNKB.
    - Class Method create_luxury_fleet() sebagai kontrak factory armada premium.
    """

    VALID_TIERS: tuple[str, ...] = ("Standard", "Executive", "Luxury")

    def __init__(
        self,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int,
        daily_rate: float,
        mileage: float = 0.0,
        deposit_balance: float = 0.0,
        is_available: bool = True,
        tier: str = "Standard",
    ) -> None:
        cleaned_id = vehicle_id.strip().upper()
        normalized_plate = " ".join(license_plate.strip().upper().split())

        if not cleaned_id:
            raise ValidationError(
                "ID kendaraan tidak boleh kosong.",
                field_name="vehicle_id",
            )
        if not self.validate_license_plate(normalized_plate):
            raise InvalidLicensePlateError(license_plate)
        if not brand.strip() or not model.strip():
            raise ValidationError(
                "Merek dan model kendaraan tidak boleh kosong.",
                field_name="brand_model",
            )
        if isinstance(year, bool) or not isinstance(year, int) or not (1990 <= year <= 2030):
            raise ValidationError(
                "Tahun produksi kendaraan harus berada pada rentang 1990–2030.",
                field_name="year",
            )
        if tier not in self.VALID_TIERS:
            raise ValidationError(
                f"Tier kendaraan '{tier}' tidak valid. Pilih dari: {self.VALID_TIERS}.",
                field_name="tier",
            )

        self._vehicle_id: str = cleaned_id
        self._license_plate: str = normalized_plate
        self._brand: str = brand.strip()
        self._model: str = model.strip()
        self._year: int = year
        self._tier: str = tier
        self._is_available: bool = bool(is_available)

        # Atribut private terenkapsulasi (Name Mangling: _Vehicle__*)
        self.__daily_rate: float = 0.0
        self.__mileage: float = 0.0
        self.__deposit_balance: float = 0.0

        # Inisialisasi melalui Setter agar seluruh aturan validasi ditegakkan
        self.daily_rate = daily_rate
        self.mileage = mileage
        self.deposit_balance = deposit_balance

    # ------------------------------------------------------------------
    # Properties & Encapsulated Getters / Setters
    # ------------------------------------------------------------------

    @property
    def vehicle_id(self) -> str:
        """Mengembalikan ID unik kendaraan."""
        return self._vehicle_id

    @property
    def license_plate(self) -> str:
        """Mengembalikan nomor plat TNKB kendaraan."""
        return self._license_plate

    @property
    def brand(self) -> str:
        """Mengembalikan merek kendaraan."""
        return self._brand

    @property
    def model(self) -> str:
        """Mengembalikan nama model kendaraan."""
        return self._model

    @property
    def display_name(self) -> str:
        """Mengembalikan label ringkas kendaraan."""
        return f"{self._brand} {self._model} ({self._year})"

    @property
    def year(self) -> int:
        """Mengembalikan tahun pembuatan kendaraan."""
        return self._year

    @property
    def tier(self) -> str:
        """Mengembalikan kelas/tier kendaraan (Standard/Executive/Luxury)."""
        return self._tier

    @property
    def is_available(self) -> bool:
        """Mengembalikan status ketersediaan kendaraan."""
        return self._is_available

    def set_availability(self, available: bool) -> None:
        """Memperbarui status ketersediaan kendaraan secara terkontrol."""
        self._is_available = bool(available)

    @property
    def daily_rate(self) -> float:
        """Getter tarif sewa dasar harian (Rupiah)."""
        return self.__daily_rate

    @daily_rate.setter
    def daily_rate(self, value: float) -> None:
        """Setter tarif harian ter-validasi (wajib > 0)."""
        self.__daily_rate = _validate_numeric("daily_rate", value, allow_zero=False)

    @property
    def mileage(self) -> float:
        """Getter jarak tempuh kendaraan terenkapsulasi (__mileage) dalam km."""
        return self.__mileage

    @mileage.setter
    def mileage(self, value: float) -> None:
        """Setter jarak tempuh ter-validasi: menolak angka negatif dan rollback."""
        validated = _validate_numeric("mileage", value, allow_zero=True)
        if validated < self.__mileage:
            raise InvalidOdometerRollbackError(self.__mileage, validated)
        self.__mileage = round(validated, 2)

    @property
    def deposit_balance(self) -> float:
        """Getter saldo jaminan/deposit sewa yang ditahan pada kendaraan (__deposit_balance)."""
        return self.__deposit_balance

    @deposit_balance.setter
    def deposit_balance(self, value: float) -> None:
        """Setter deposit sewa ter-validasi: menolak nilai negatif."""
        validated = _validate_numeric("deposit_balance", value, allow_zero=True)
        self.__deposit_balance = round(validated, 2)

    # ------------------------------------------------------------------
    # Concrete Instance Methods (Shared Behavior)
    # ------------------------------------------------------------------

    def record_trip(self, distance_km: float) -> float:
        """Menambahkan jarak perjalanan selesai ke odometer melalui Setter."""
        trip_distance = _validate_numeric("distance_km", distance_km, allow_zero=True)
        self.mileage = self.mileage + trip_distance
        return self.mileage

    def hold_deposit(self, amount: float) -> float:
        """Menahan dana deposit sewa pada kendaraan saat transaksi dimulai."""
        validated = _validate_numeric("deposit_amount", amount, allow_zero=False)
        self.deposit_balance = self.deposit_balance + validated
        return self.deposit_balance

    def release_deposit(self, amount: float) -> float:
        """Melepaskan dana deposit sewa saat transaksi selesai atau dibatalkan."""
        validated = _validate_numeric("release_amount", amount, allow_zero=True)
        if validated > self.deposit_balance:
            raise NegativeValueError(
                "deposit_balance",
                self.deposit_balance - validated,
                allow_zero=True,
            )
        self.deposit_balance = self.deposit_balance - validated
        return self.deposit_balance

    def _base_dict(self) -> dict[str, Any]:
        """Menghasilkan field serialisasi dasar untuk menghindari duplikasi di subclass."""
        return {
            "vehicle_id": self._vehicle_id,
            "license_plate": self._license_plate,
            "brand": self._brand,
            "model": self._model,
            "year": self._year,
            "daily_rate": self.__daily_rate,
            "mileage": self.__mileage,
            "deposit_balance": self.__deposit_balance,
            "is_available": self._is_available,
            "tier": self._tier,
        }

    # ------------------------------------------------------------------
    # Static Method & Abstract Class Method (Method Spectrum)
    # ------------------------------------------------------------------

    @staticmethod
    def validate_license_plate(plate: str) -> bool:
        """Memvalidasi format nomor plat kendaraan Indonesia (TNKB).

        Contoh valid  : 'DB 1234 AB', 'B 8899 EV', 'DD 9 A'
        Contoh invalid: '1234 AB', 'DB 0123 AB', 'DB1234AB', ''
        """
        if not isinstance(plate, str):
            return False
        normalized = " ".join(plate.strip().upper().split())
        return bool(_INDONESIAN_PLATE_PATTERN.fullmatch(normalized))

    @classmethod
    @abstractmethod
    def create_luxury_fleet(
        cls,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int = 2025,
    ) -> Vehicle:
        """Alternative constructor untuk instansiasi cepat kendaraan armada premium."""

    # ------------------------------------------------------------------
    # Abstract Contract Methods (Must be Overridden by Concrete Subclasses)
    # ------------------------------------------------------------------

    @abstractmethod
    def calculate_rental_fee(self, days: int) -> float:
        """Menghitung total biaya sewa kendaraan berdasarkan durasi hari."""

    @abstractmethod
    def calculate_energy_efficiency(self) -> float:
        """Menghitung metrik efisiensi energi (km/kWh atau km/L)."""

    @abstractmethod
    def get_energy_unit(self) -> str:
        """Mengembalikan satuan efisiensi energi kendaraan."""

    @abstractmethod
    def estimate_trip_energy_cost(self, distance_km: float) -> float:
        """Mengestimasi biaya energi (listrik/BBM) untuk jarak tertentu (km)."""

    @abstractmethod
    def estimate_carbon_footprint(self, distance_km: float) -> float:
        """Mengestimasi emisi karbon (kg CO2) untuk jarak perjalanan tertentu."""

    @abstractmethod
    def get_powertrain(self) -> PowertrainComponent:
        """Mengembalikan komponen penggerak internal (Composition)."""

    @abstractmethod
    def get_vehicle_type(self) -> str:
        """Mengembalikan jenis armada kendaraan ('electric' atau 'fuel')."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Menyerialisasi seluruh status kendaraan beserta komponennya ke dict."""

    def __repr__(self) -> str:
        status = "Tersedia" if self._is_available else "Disewa"
        return (
            f"{self.__class__.__name__}(id={self._vehicle_id!r}, "
            f"plate={self._license_plate!r}, name={self.display_name!r}, "
            f"mileage={self.__mileage:.1f}km, status={status})"
        )
