"""Modul persistensi data permanen berbasis pathlib.Path, json, dan csv.

Menangani serialisasi dan deserialisasi seluruh status armada, pelanggan,
pengemudi, dan pemesanan sewa secara atomik dengan blok try-except-else-finally
serta mempertahankan referensi Aggregation antarobjek saat data dimuat ulang.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from exceptions.custom_exceptions import (
    DataCorruptionError,
    FleetManagementError,
    StorageIOError,
)
from models.base import Vehicle
from models.domain import (
    Customer,
    Driver,
    ElectricVehicle,
    FuelVehicle,
    RentalBooking,
)


class JsonFleetStorage:
    """Pengelola penyimpanan status objek armada ke berkas JSON (dan ekspor CSV)."""

    SCHEMA_VERSION: str = "1.0"

    def __init__(self, file_path: Path | str) -> None:
        self._file_path: Path = Path(file_path)
        self._last_operation_log: str = ""

    @property
    def file_path(self) -> Path:
        """Mengembalikan objek pathlib.Path dari berkas JSON aktif."""
        return self._file_path

    @property
    def last_operation_log(self) -> str:
        """Mengembalikan catatan log operasi I/O terakhir."""
        return self._last_operation_log

    def exists(self) -> bool:
        """Memeriksa apakah berkas penyimpanan JSON sudah ada."""
        return self._file_path.exists() and self._file_path.is_file()

    def save_all(
        self,
        *,
        vehicles: dict[str, Vehicle],
        customers: dict[str, Customer],
        drivers: dict[str, Driver],
        bookings: dict[str, RentalBooking],
    ) -> Path:
        """Menyimpan seluruh status objek ke berkas JSON secara atomik."""
        temp_path = self._file_path.with_suffix(".json.tmp")
        payload: dict[str, Any] = {
            "schema_version": self.SCHEMA_VERSION,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "vehicles": [vehicle.to_dict() for vehicle in vehicles.values()],
            "customers": [customer.to_dict() for customer in customers.values()],
            "drivers": [driver.to_dict() for driver in drivers.values()],
            "bookings": [booking.to_dict() for booking in bookings.values()],
        }

        success = False
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(payload, indent=2, ensure_ascii=False)
            temp_path.write_text(serialized, encoding="utf-8")
            temp_path.replace(self._file_path)
        except OSError as exc:
            raise StorageIOError(str(self._file_path), str(exc)) from exc
        else:
            success = True
            self._last_operation_log = (
                f"SAVE_OK ({len(vehicles)} kendaraan, {len(customers)} pelanggan, "
                f"{len(drivers)} pengemudi, {len(bookings)} pemesanan) -> {self._file_path.name}"
            )
            return self._file_path
        finally:
            if not success and temp_path.exists():
                temp_path.unlink(missing_ok=True)

    def load_all(
        self,
    ) -> tuple[
        dict[str, Vehicle],
        dict[str, Customer],
        dict[str, Driver],
        dict[str, RentalBooking],
    ]:
        """Memuat ulang objek dari berkas JSON dan merangkai relasi Aggregation.

        Apabila berkas belum ada, mengembalikan empat dictionary kosong.
        """
        if not self.exists():
            self._last_operation_log = f"LOAD_EMPTY ({self._file_path.name} belum tersedia)"
            return {}, {}, {}, {}

        vehicles: dict[str, Vehicle] = {}
        customers: dict[str, Customer] = {}
        drivers: dict[str, Driver] = {}
        bookings: dict[str, RentalBooking] = {}

        loaded_status = "FAILED"
        try:
            raw_text = self._file_path.read_text(encoding="utf-8")
            raw_data = json.loads(raw_text)
            if not isinstance(raw_data, dict):
                raise DataCorruptionError(
                    str(self._file_path),
                    "Root JSON harus berupa objek/dictionary.",
                )

            for item in raw_data.get("vehicles", []):
                vehicle = self._deserialize_vehicle(item)
                vehicles[vehicle.vehicle_id] = vehicle

            for item in raw_data.get("customers", []):
                customer = Customer.from_dict(item)
                customers[customer.customer_id] = customer

            for item in raw_data.get("drivers", []):
                driver = Driver.from_dict(item)
                drivers[driver.driver_id] = driver

            # Rekonstruksi Aggregation: menghubungkan referensi objek aktual di memori
            for item in raw_data.get("bookings", []):
                customer_id = str(item["customer_id"])
                vehicle_id = str(item["vehicle_id"])
                driver_id = item.get("driver_id")

                if customer_id not in customers:
                    raise DataCorruptionError(
                        str(self._file_path),
                        f"Referensi customer_id '{customer_id}' pada booking tidak ditemukan.",
                    )
                if vehicle_id not in vehicles:
                    raise DataCorruptionError(
                        str(self._file_path),
                        f"Referensi vehicle_id '{vehicle_id}' pada booking tidak ditemukan.",
                    )
                driver_obj: Driver | None = None
                if driver_id is not None:
                    if str(driver_id) not in drivers:
                        raise DataCorruptionError(
                            str(self._file_path),
                            f"Referensi driver_id '{driver_id}' pada booking tidak ditemukan.",
                        )
                    driver_obj = drivers[str(driver_id)]

                booking = RentalBooking.from_dict(
                    item,
                    customer=customers[customer_id],
                    driver=driver_obj,
                    vehicle=vehicles[vehicle_id],
                )
                bookings[booking.booking_id] = booking

        except json.JSONDecodeError as exc:
            raise DataCorruptionError(
                str(self._file_path),
                f"Sintaks JSON tidak valid di baris {exc.lineno}: {exc.msg}",
            ) from exc
        except (KeyError, TypeError, ValueError, FleetManagementError) as exc:
            if isinstance(exc, DataCorruptionError):
                raise
            raise DataCorruptionError(str(self._file_path), str(exc)) from exc
        except OSError as exc:
            raise StorageIOError(str(self._file_path), str(exc)) from exc
        else:
            loaded_status = (
                f"LOAD_OK ({len(vehicles)} kendaraan, {len(bookings)} pemesanan)"
            )
            return vehicles, customers, drivers, bookings
        finally:
            self._last_operation_log = f"{loaded_status} <- {self._file_path.name}"

    def export_bookings_csv(
        self,
        bookings: dict[str, RentalBooking],
        csv_path: Path | str | None = None,
    ) -> Path:
        """Mengekspor riwayat transaksi pemesanan ke berkas CSV siap audit."""
        target = (
            Path(csv_path)
            if csv_path is not None
            else self._file_path.parent / "bookings_report.csv"
        )
        headers = [
            "booking_id",
            "status",
            "customer_name",
            "driver_name",
            "vehicle_id",
            "license_plate",
            "vehicle_type",
            "days",
            "total_rental_fee",
            "deposit_balance",
            "distance_traveled_km",
            "damage_penalty",
            "refunded_deposit",
            "created_at",
        ]

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("w", newline="", encoding="utf-8") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=headers)
                writer.writeheader()
                for booking in bookings.values():
                    writer.writerow(
                        {
                            "booking_id": booking.booking_id,
                            "status": booking.status,
                            "customer_name": booking.customer.full_name,
                            "driver_name": (
                                booking.driver.full_name
                                if booking.driver is not None
                                else "Lepas Kunci"
                            ),
                            "vehicle_id": booking.vehicle.vehicle_id,
                            "license_plate": booking.vehicle.license_plate,
                            "vehicle_type": booking.vehicle.get_vehicle_type(),
                            "days": booking.days,
                            "total_rental_fee": booking.total_rental_fee,
                            "deposit_balance": booking.deposit_balance,
                            "distance_traveled_km": booking.distance_traveled_km,
                            "damage_penalty": booking.damage_penalty,
                            "refunded_deposit": booking.refunded_deposit,
                            "created_at": booking.created_at,
                        }
                    )
        except OSError as exc:
            raise StorageIOError(str(target), str(exc)) from exc
        else:
            self._last_operation_log = f"CSV_EXPORT_OK ({len(bookings)} baris) -> {target.name}"
            return target
        finally:
            if not self._last_operation_log:
                self._last_operation_log = f"CSV_EXPORT_END -> {target.name}"

    @staticmethod
    def _deserialize_vehicle(item: dict[str, Any]) -> Vehicle:
        """Factory internal untuk merekonstruksi subkelas konkret Vehicle."""
        vehicle_type = str(item.get("vehicle_type", "")).lower()
        if vehicle_type == "electric":
            return ElectricVehicle.from_dict(item)
        if vehicle_type == "fuel":
            return FuelVehicle.from_dict(item)
        raise ValueError(f"Jenis kendaraan tidak dikenal pada JSON: '{vehicle_type}'.")
