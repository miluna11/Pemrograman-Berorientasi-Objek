"""Lapisan layanan bisnis utama (Service Layer) untuk manajemen armada rental.

Mengkoordinasikan interaksi antarobjek domain (Vehicle, Customer, Driver,
RentalBooking), menegakkan aturan bisnis dengan transaksi aman menggunakan
blok try-except-else-finally, serta menyinkronkan status ke berkas JSON.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from exceptions.custom_exceptions import (
    BookingNotFoundError,
    CustomerNotFoundError,
    DriverNotFoundError,
    DriverUnavailableError,
    DuplicateEntityError,
    FleetManagementError,
    InsufficientDepositError,
    NegativeValueError,
    ValidationError,
    VehicleNotFoundError,
    VehicleUnavailableError,
)
from models.base import Vehicle
from models.domain import (
    Customer,
    Driver,
    ElectricVehicle,
    FuelVehicle,
    RentalBooking,
)
from storage.persistence import JsonFleetStorage


class FleetRentalService:
    """Service utama yang mengelola armada, transaksi sewa, analitik, & persistensi."""

    def __init__(self, storage: JsonFleetStorage, auto_save: bool = True) -> None:
        self._storage: JsonFleetStorage = storage
        self._auto_save: bool = auto_save
        self._vehicles: dict[str, Vehicle] = {}
        self._customers: dict[str, Customer] = {}
        self._drivers: dict[str, Driver] = {}
        self._bookings: dict[str, RentalBooking] = {}
        self._audit_logs: list[str] = []

    @property
    def storage(self) -> JsonFleetStorage:
        return self._storage

    @property
    def audit_logs(self) -> list[str]:
        """Mengembalikan salinan catatan audit transaksi."""
        return list(self._audit_logs)

    def _log_event(self, event: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._audit_logs.append(f"[{timestamp}] {event}")

    # ------------------------------------------------------------------
    # Persistensi & Inisialisasi Data
    # ------------------------------------------------------------------

    def load_data(self) -> bool:
        """Memuat seluruh data dari berkas JSON; mengembalikan True jika data ditemukan."""
        if not self._storage.exists():
            self._log_event("Berkas data belum ditemukan; inisialisasi registri kosong.")
            return False

        self._vehicles, self._customers, self._drivers, self._bookings = (
            self._storage.load_all()
        )
        self._log_event(f"Data berhasil dimuat ({self._storage.last_operation_log}).")
        return True

    def save_data(self) -> Path:
        """Menyimpan seluruh status armada ke berkas JSON."""
        saved_path = self._storage.save_all(
            vehicles=self._vehicles,
            customers=self._customers,
            drivers=self._drivers,
            bookings=self._bookings,
        )
        self._log_event(f"Data tersimpan ({self._storage.last_operation_log}).")
        return saved_path

    def export_report_csv(self, csv_path: Path | str | None = None) -> Path:
        """Mengekspor laporan pemesanan ke berkas CSV."""
        exported = self._storage.export_bookings_csv(self._bookings, csv_path=csv_path)
        self._log_event(f"Ekspor CSV berhasil ke {exported.name}.")
        return exported

    def seed_initial_data(self) -> None:
        """Mengisi data awal realistis (armada Manado/UNSRAT) bila data belum ada."""
        if self._vehicles or self._customers or self._drivers:
            return

        previous_auto_save = self._auto_save
        self._auto_save = False
        try:
            # 1. Armada ElectricVehicle & FuelVehicle (Standard + Luxury via @classmethod)
            ev_standard = ElectricVehicle(
                vehicle_id="EV-001",
                license_plate="DB 1805 EV",
                brand="Hyundai",
                model="Ioniq 5 Long Range",
                year=2024,
                daily_rate=950_000.0,
                battery_capacity_kwh=72.6,
                range_km=451.0,
                fast_charge_kw=220.0,
                battery_health_pct=98.0,
                mileage=12_450.0,
                tier="Executive",
            )
            ev_luxury = ElectricVehicle.create_luxury_fleet(
                vehicle_id="EV-LUX-01",
                license_plate="DB 1001 EV",
                brand="Porsche",
                model="Taycan 4S",
                year=2025,
            )
            fuel_standard = FuelVehicle(
                vehicle_id="FV-001",
                license_plate="DB 2410 AB",
                brand="Toyota",
                model="Kijang Innova Zenix",
                year=2024,
                daily_rate=650_000.0,
                displacement_cc=1987,
                fuel_type="Pertamax",
                tank_capacity_liters=52.0,
                km_per_liter=15.0,
                transmission="CVT",
                mileage=24_800.0,
                tier="Standard",
            )
            fuel_diesel = FuelVehicle(
                vehicle_id="FV-002",
                license_plate="DB 3120 CD",
                brand="Mitsubishi",
                model="Pajero Sport Dakar",
                year=2023,
                daily_rate=850_000.0,
                displacement_cc=2442,
                fuel_type="Pertamina Dex",
                tank_capacity_liters=68.0,
                km_per_liter=12.5,
                transmission="Automatic",
                mileage=38_200.0,
                tier="Executive",
            )
            fuel_luxury = FuelVehicle.create_luxury_fleet(
                vehicle_id="FV-LUX-01",
                license_plate="DB 2001 LX",
                brand="Mercedes-Benz",
                model="S 450 AMG Line",
                year=2025,
            )

            for vehicle in (
                ev_standard,
                ev_luxury,
                fuel_standard,
                fuel_diesel,
                fuel_luxury,
            ):
                self.register_vehicle(vehicle)

            # 2. Pelanggan
            customers = (
                Customer(
                    customer_id="CUST-001",
                    full_name="Andi Pratama Waworuntu",
                    phone="081244556677",
                    driver_license_no="SIMA-7171001",
                    deposit_balance=10_000_000.0,
                ),
                Customer(
                    customer_id="CUST-002",
                    full_name="Siti Rahmawati Mokodompit",
                    phone="082199887766",
                    driver_license_no="SIMA-7171002",
                    deposit_balance=4_500_000.0,
                ),
                Customer(
                    customer_id="CUST-003",
                    full_name="Kevin Mandagi",
                    phone="085233441122",
                    driver_license_no="SIMA-7171003",
                    deposit_balance=1_500_000.0,
                ),
            )
            for customer in customers:
                self.register_customer(customer)

            # 3. Pengemudi Profesional
            drivers = (
                Driver(
                    driver_id="DRV-001",
                    full_name="Budi Santoso Lumintang",
                    phone="081355667788",
                    license_class="SIM A Umum",
                    daily_driver_fee=250_000.0,
                    experience_years=7,
                ),
                Driver(
                    driver_id="DRV-002",
                    full_name="Rendra Kaligis",
                    phone="081288990011",
                    license_class="SIM B1",
                    daily_driver_fee=300_000.0,
                    experience_years=10,
                ),
            )
            for driver in drivers:
                self.register_driver(driver)

            # 4. Satu contoh transaksi selesai (riwayat awal)
            sample_booking = self.create_booking(
                customer_id="CUST-001",
                vehicle_id="EV-001",
                days=3,
                driver_id="DRV-001",
                deposit_amount=1_200_000.0,
            )
            self.complete_booking(
                booking_id=sample_booking.booking_id,
                distance_traveled_km=185.0,
                damage_penalty=0.0,
            )
        finally:
            self._auto_save = previous_auto_save

        if self._auto_save:
            self.save_data()
        self._log_event("Data awal (seed) armada berhasil dibuat dan disimpan.")

    # ------------------------------------------------------------------
    # Manajemen Armada Kendaraan
    # ------------------------------------------------------------------

    def register_vehicle(self, vehicle: Vehicle) -> Vehicle:
        """Mendaftarkan kendaraan baru dengan pemeriksaan duplikasi ID & plat."""
        if vehicle.vehicle_id in self._vehicles:
            raise DuplicateEntityError("Kendaraan", vehicle.vehicle_id)
        for existing in self._vehicles.values():
            if existing.license_plate == vehicle.license_plate:
                raise DuplicateEntityError("Nomor Plat", vehicle.license_plate)

        self._vehicles[vehicle.vehicle_id] = vehicle
        self._log_event(
            f"Armada baru terdaftar: {vehicle.vehicle_id} ({vehicle.license_plate})."
        )
        if self._auto_save:
            self.save_data()
        return vehicle

    def create_and_register_luxury_vehicle(
        self,
        *,
        vehicle_type: str,
        vehicle_id: str,
        license_plate: str,
        brand: str,
        model: str,
        year: int = 2025,
    ) -> Vehicle:
        """Membuat armada Luxury menggunakan @classmethod create_luxury_fleet()."""
        kind = vehicle_type.strip().lower()
        if kind == "electric":
            vehicle: Vehicle = ElectricVehicle.create_luxury_fleet(
                vehicle_id=vehicle_id,
                license_plate=license_plate,
                brand=brand,
                model=model,
                year=year,
            )
        elif kind == "fuel":
            vehicle = FuelVehicle.create_luxury_fleet(
                vehicle_id=vehicle_id,
                license_plate=license_plate,
                brand=brand,
                model=model,
                year=year,
            )
        else:
            raise ValidationError(
                "Tipe armada Luxury harus 'electric' atau 'fuel'.",
                field_name="vehicle_type",
            )
        return self.register_vehicle(vehicle)

    def get_vehicle(self, vehicle_id: str) -> Vehicle:
        key = vehicle_id.strip().upper()
        if key not in self._vehicles:
            raise VehicleNotFoundError(vehicle_id)
        return self._vehicles[key]

    def list_vehicles(self, *, only_available: bool = False) -> list[Vehicle]:
        vehicles = list(self._vehicles.values())
        if only_available:
            return [v for v in vehicles if v.is_available]
        return vehicles

    # ------------------------------------------------------------------
    # Manajemen Pelanggan & Pengemudi
    # ------------------------------------------------------------------

    def register_customer(self, customer: Customer) -> Customer:
        if customer.customer_id in self._customers:
            raise DuplicateEntityError("Pelanggan", customer.customer_id)
        self._customers[customer.customer_id] = customer
        self._log_event(f"Pelanggan baru terdaftar: {customer.customer_id} ({customer.full_name}).")
        if self._auto_save:
            self.save_data()
        return customer

    def get_customer(self, customer_id: str) -> Customer:
        key = customer_id.strip().upper()
        if key not in self._customers:
            raise CustomerNotFoundError(customer_id)
        return self._customers[key]

    def list_customers(self) -> list[Customer]:
        return list(self._customers.values())

    def top_up_customer_deposit(self, customer_id: str, amount: float) -> float:
        customer = self.get_customer(customer_id)
        new_balance = customer.top_up_deposit(amount)
        self._log_event(
            f"Top-up deposit {customer.customer_id}: +Rp {amount:,.0f} (Saldo: Rp {new_balance:,.0f})."
        )
        if self._auto_save:
            self.save_data()
        return new_balance

    def register_driver(self, driver: Driver) -> Driver:
        if driver.driver_id in self._drivers:
            raise DuplicateEntityError("Pengemudi", driver.driver_id)
        self._drivers[driver.driver_id] = driver
        self._log_event(f"Pengemudi baru terdaftar: {driver.driver_id} ({driver.full_name}).")
        if self._auto_save:
            self.save_data()
        return driver

    def get_driver(self, driver_id: str) -> Driver:
        key = driver_id.strip().upper()
        if key not in self._drivers:
            raise DriverNotFoundError(driver_id)
        return self._drivers[key]

    def list_drivers(self, *, only_available: bool = False) -> list[Driver]:
        drivers = list(self._drivers.values())
        if only_available:
            return [d for d in drivers if d.is_available]
        return drivers

    # ------------------------------------------------------------------
    # Alur Transaksi Kritis dengan try-except-else-finally & Rollback
    # ------------------------------------------------------------------

    def _generate_booking_id(self) -> str:
        sequence = len(self._bookings) + 1
        while f"BK-{sequence:04d}" in self._bookings:
            sequence += 1
        return f"BK-{sequence:04d}"

    def create_booking(
        self,
        *,
        customer_id: str,
        vehicle_id: str,
        days: int,
        driver_id: str | None = None,
        deposit_amount: float | None = None,
    ) -> RentalBooking:
        """Membuat pemesanan sewa baru dengan validasi penuh & rollback atomik."""
        customer: Customer | None = None
        vehicle: Vehicle | None = None
        driver: Driver | None = None
        deducted_from_customer = 0.0
        held_on_vehicle = 0.0
        tx_outcome = "PENDING"

        try:
            customer = self.get_customer(customer_id)
            vehicle = self.get_vehicle(vehicle_id)
            if not vehicle.is_available:
                raise VehicleUnavailableError(vehicle.vehicle_id, vehicle.license_plate)

            if driver_id is not None and driver_id.strip():
                driver = self.get_driver(driver_id)
                if not driver.is_available:
                    raise DriverUnavailableError(driver.driver_id, driver.full_name)

            vehicle_fee = vehicle.calculate_rental_fee(days)
            driver_fee = driver.calculate_driver_fee(days) if driver is not None else 0.0
            total_fee = round(vehicle_fee + driver_fee, 2)
            required_deposit = RentalBooking.calculate_required_deposit(vehicle, total_fee)

            chosen_deposit = required_deposit if deposit_amount is None else float(deposit_amount)
            if chosen_deposit < 0:
                raise NegativeValueError("deposit_amount", chosen_deposit, allow_zero=True)
            if chosen_deposit < required_deposit:
                raise InsufficientDepositError(
                    required=required_deposit,
                    provided=chosen_deposit,
                    reason="Nominal deposit berada di bawah batas minimum transaksi",
                )

            # Mutasi terkoordinasi antarobjek (dengan dukungan rollback pada except)
            customer.deduct_deposit(chosen_deposit)
            deducted_from_customer = chosen_deposit

            vehicle.hold_deposit(chosen_deposit)
            held_on_vehicle = chosen_deposit

            booking_id = self._generate_booking_id()
            booking = RentalBooking(
                booking_id=booking_id,
                customer=customer,
                driver=driver,
                vehicle=vehicle,
                days=days,
                deposit_balance=chosen_deposit,
            )

            vehicle.set_availability(False)
            if driver is not None:
                driver.set_availability(False)
            self._bookings[booking.booking_id] = booking

        except FleetManagementError as exc:
            # Rollback aman bila terjadi kesalahan di tengah transaksi
            if held_on_vehicle > 0 and vehicle is not None:
                vehicle.release_deposit(held_on_vehicle)
            if deducted_from_customer > 0 and customer is not None:
                customer.refund_deposit(deducted_from_customer)
            tx_outcome = f"ABORTED ({exc.error_code})"
            raise
        else:
            tx_outcome = f"COMMITTED ({booking.booking_id})"
            if self._auto_save:
                self.save_data()
            return booking
        finally:
            self._log_event(
                f"TX create_booking [cust={customer_id}, veh={vehicle_id}, days={days}] -> {tx_outcome}"
            )

    def complete_booking(
        self,
        *,
        booking_id: str,
        distance_traveled_km: float,
        damage_penalty: float = 0.0,
    ) -> dict[str, Any]:
        """Menyelesaikan pemesanan, memperbarui odometer, & mengembalikan sisa deposit."""
        tx_outcome = "PENDING"
        try:
            booking = self.get_booking(booking_id)
            held_deposit = booking.deposit_balance

            # Validasi & selesaikan status pemesanan terlebih dahulu sebelum mutasi odometer
            refund_amount = booking.complete(
                distance_km=distance_traveled_km,
                damage_penalty=damage_penalty,
            )
            new_mileage = booking.vehicle.record_trip(distance_traveled_km)

            # Lepaskan deposit yang ditahan di kendaraan & kembalikan refund ke pelanggan
            if held_deposit > 0:
                booking.vehicle.release_deposit(held_deposit)
            if refund_amount > 0:
                booking.customer.refund_deposit(refund_amount)

            booking.vehicle.set_availability(True)
            if booking.driver is not None:
                booking.driver.set_availability(True)

            energy_cost = booking.vehicle.estimate_trip_energy_cost(distance_traveled_km)
            carbon_kg = booking.vehicle.estimate_carbon_footprint(distance_traveled_km)

            receipt: dict[str, Any] = {
                "booking_id": booking.booking_id,
                "vehicle_id": booking.vehicle.vehicle_id,
                "license_plate": booking.vehicle.license_plate,
                "distance_traveled_km": distance_traveled_km,
                "updated_mileage_km": new_mileage,
                "total_rental_fee": booking.total_rental_fee,
                "damage_penalty": booking.damage_penalty,
                "refunded_deposit": refund_amount,
                "estimated_energy_cost": energy_cost,
                "estimated_carbon_kg": carbon_kg,
            }
        except FleetManagementError as exc:
            tx_outcome = f"FAILED ({exc.error_code})"
            raise
        else:
            tx_outcome = f"COMPLETED ({booking.booking_id}, +{distance_traveled_km:.1f} km)"
            if self._auto_save:
                self.save_data()
            return receipt
        finally:
            self._log_event(f"TX complete_booking [id={booking_id}] -> {tx_outcome}")

    def cancel_booking(self, booking_id: str) -> dict[str, Any]:
        """Membatalkan pemesanan aktif, mengenakan biaya admin 10%, & merilis armada."""
        tx_outcome = "PENDING"
        try:
            booking = self.get_booking(booking_id)
            held_deposit = booking.deposit_balance
            admin_fee, refund_amount = booking.cancel(cancellation_fee_rate=0.10)

            if held_deposit > 0:
                booking.vehicle.release_deposit(held_deposit)
            if refund_amount > 0:
                booking.customer.refund_deposit(refund_amount)

            booking.vehicle.set_availability(True)
            if booking.driver is not None:
                booking.driver.set_availability(True)

            summary = {
                "booking_id": booking.booking_id,
                "admin_fee": admin_fee,
                "refunded_deposit": refund_amount,
                "status": booking.status,
            }
        except FleetManagementError as exc:
            tx_outcome = f"FAILED ({exc.error_code})"
            raise
        else:
            tx_outcome = f"CANCELLED ({booking.booking_id})"
            if self._auto_save:
                self.save_data()
            return summary
        finally:
            self._log_event(f"TX cancel_booking [id={booking_id}] -> {tx_outcome}")

    def get_booking(self, booking_id: str) -> RentalBooking:
        key = booking_id.strip().upper()
        if key not in self._bookings:
            raise BookingNotFoundError(booking_id)
        return self._bookings[key]

    def list_bookings(self, *, status_filter: str | None = None) -> list[RentalBooking]:
        bookings = list(self._bookings.values())
        if status_filter is not None:
            target = status_filter.strip().upper()
            return [b for b in bookings if b.status == target]
        return bookings

    # ------------------------------------------------------------------
    # Analitik Polimorfik & Ringkasan Dashboard
    # ------------------------------------------------------------------

    def compare_fleet_efficiency(
        self,
        *,
        distance_km: float,
        days: int,
    ) -> list[dict[str, Any]]:
        """Membandingkan tarif sewa, efisiensi, biaya energi, & CO2 secara polimorfik."""
        if distance_km < 0:
            raise ValidationError("Jarak simulasi tidak boleh negatif.", field_name="distance_km")
        if days <= 0:
            raise ValidationError("Durasi sewa minimal 1 hari.", field_name="days")

        rows: list[dict[str, Any]] = []
        for vehicle in self._vehicles.values():
            rental_fee = vehicle.calculate_rental_fee(days)
            energy_cost = vehicle.estimate_trip_energy_cost(distance_km)
            carbon_kg = vehicle.estimate_carbon_footprint(distance_km)
            rows.append(
                {
                    "vehicle_id": vehicle.vehicle_id,
                    "name": vehicle.display_name,
                    "type": vehicle.get_vehicle_type().upper(),
                    "tier": vehicle.tier,
                    "efficiency": f"{vehicle.calculate_energy_efficiency():.2f} {vehicle.get_energy_unit()}",
                    "rental_fee": rental_fee,
                    "energy_cost": energy_cost,
                    "total_trip_cost": round(rental_fee + energy_cost, 2),
                    "carbon_kg": carbon_kg,
                }
            )
        rows.sort(key=lambda item: item["total_trip_cost"])
        return rows

    def get_fleet_summary(self) -> dict[str, Any]:
        """Menghasilkan ringkasan operasional seluruh armada & pendapatan."""
        total_vehicles = len(self._vehicles)
        ev_count = sum(
            1 for v in self._vehicles.values() if isinstance(v, ElectricVehicle)
        )
        fuel_count = sum(
            1 for v in self._vehicles.values() if isinstance(v, FuelVehicle)
        )
        available_vehicles = sum(1 for v in self._vehicles.values() if v.is_available)
        active_bookings = sum(1 for b in self._bookings.values() if b.status == "ACTIVE")
        completed_bookings = sum(
            1 for b in self._bookings.values() if b.status == "COMPLETED"
        )
        total_revenue = sum(
            b.total_rental_fee + b.damage_penalty
            for b in self._bookings.values()
            if b.status in ("ACTIVE", "COMPLETED")
        )
        # Estimasi CO2 dihemat dari perjalanan EV dibanding rata-rata mobil bensin 12 km/L
        ev_distance_km = sum(
            b.distance_traveled_km
            for b in self._bookings.values()
            if b.status == "COMPLETED" and isinstance(b.vehicle, ElectricVehicle)
        )
        estimated_co2_saved_kg = round((ev_distance_km / 12.0) * 2.31, 2)

        return {
            "total_vehicles": total_vehicles,
            "electric_vehicles": ev_count,
            "fuel_vehicles": fuel_count,
            "available_vehicles": available_vehicles,
            "rented_vehicles": total_vehicles - available_vehicles,
            "total_customers": len(self._customers),
            "total_drivers": len(self._drivers),
            "total_bookings": len(self._bookings),
            "active_bookings": active_bookings,
            "completed_bookings": completed_bookings,
            "total_revenue": round(total_revenue, 2),
            "estimated_co2_saved_kg": estimated_co2_saved_kg,
        }
