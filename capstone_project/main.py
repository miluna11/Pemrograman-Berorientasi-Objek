"""Titik masuk utama (Entry Point) Smart Transportation & Fleet Rental System.

Menyediakan antarmuka CLI interaktif untuk pengelolaan armada, transaksi
penyewaan, analisis efisiensi energi EV vs BBM, persistensi JSON/CSV, serta
Laboratorium Demonstrasi 7 Pilar PBO & Simulasi Eksepsi.

Jalankan:
    python main.py         -> Mode menu interaktif
    python main.py --demo  -> Menjalankan demonstrasi otomatis seluruh pilar PBO
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from exceptions.custom_exceptions import (
    DataCorruptionError,
    FleetManagementError,
    InsufficientDepositError,
    InvalidLicensePlateError,
    InvalidOdometerRollbackError,
    NegativeValueError,
    VehicleUnavailableError,
)
from models.base import Vehicle
from models.domain import (
    FUEL_PRICES_PER_LITER,
    Customer,
    Driver,
    ElectricVehicle,
    FuelVehicle,
    RentalBooking,
)
from models.services import FleetRentalService
from storage.persistence import JsonFleetStorage

BASE_DIR: Path = Path(__file__).resolve().parent
DATA_FILE: Path = BASE_DIR / "data" / "app_data.json"
CSV_REPORT_FILE: Path = BASE_DIR / "data" / "bookings_report.csv"


def format_rupiah(amount: float) -> str:
    """Memformat angka menjadi format mata uang Rupiah Indonesia."""
    return f"Rp {amount:,.0f}".replace(",", ".")


def print_header(title: str) -> None:
    """Menampilkan judul bagian yang rapi di terminal."""
    line = "=" * 78
    print(f"\n{line}")
    print(f"  {title}")
    print(line)


def prompt_int(prompt: str, default: int | None = None) -> int:
    """Membaca masukan bilangan bulat dengan penanganan ValueError."""
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            return int(raw)
        except ValueError:
            print("  [!] Masukan harus berupa bilangan bulat yang valid.")


def prompt_float(prompt: str, default: float | None = None) -> float:
    """Membaca masukan angka desimal dengan penanganan ValueError."""
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            return float(raw)
        except ValueError:
            print("  [!] Masukan harus berupa angka yang valid.")


# ---------------------------------------------------------------------------
# Tampilan & Aksi Menu Interaktif
# ---------------------------------------------------------------------------


def show_dashboard(service: FleetRentalService) -> None:
    """Menampilkan ringkasan operasional armada dan 5 catatan audit terakhir."""
    summary = service.get_fleet_summary()
    print_header("DASHBOARD SMART TRANSPORTATION & FLEET RENTAL SYSTEM")
    print(
        f"  Total Armada       : {summary['total_vehicles']} unit "
        f"(EV: {summary['electric_vehicles']} | BBM: {summary['fuel_vehicles']})"
    )
    print(
        f"  Status Armada      : Tersedia {summary['available_vehicles']} unit "
        f"| Sedang Disewa {summary['rented_vehicles']} unit"
    )
    print(
        f"  Pelanggan/Pengemudi: {summary['total_customers']} pelanggan "
        f"| {summary['total_drivers']} pengemudi"
    )
    print(
        f"  Transaksi Sewa     : Total {summary['total_bookings']} "
        f"(Aktif: {summary['active_bookings']} | Selesai: {summary['completed_bookings']})"
    )
    print(f"  Total Pendapatan   : {format_rupiah(summary['total_revenue'])}")
    print(f"  Estimasi Hemat CO2 : {summary['estimated_co2_saved_kg']:.2f} kg CO2 (dari armada EV)")
    print(f"  Berkas Persistensi : {service.storage.file_path}")

    recent_logs = service.audit_logs[-5:]
    if recent_logs:
        print("\n  Catatan Audit Terakhir:")
        for log_entry in recent_logs:
            print(f"   - {log_entry}")


def show_vehicles(service: FleetRentalService) -> None:
    """Menampilkan daftar seluruh kendaraan beserta komponen Composition-nya."""
    print_header("DAFTAR ARMADA KENDARAAN & SPESIFIKASI POWERTRAIN (COMPOSITION)")
    vehicles = service.list_vehicles()
    if not vehicles:
        print("  Belum ada kendaraan yang terdaftar.")
        return

    for vehicle in vehicles:
        status = "TERSEDIA" if vehicle.is_available else "DISEWA"
        powertrain = vehicle.get_powertrain()
        print(
            f"  [{vehicle.vehicle_id}] {vehicle.display_name} | "
            f"Plat: {vehicle.license_plate} | {vehicle.get_vehicle_type().upper()} "
            f"| Tier: {vehicle.tier} | Status: {status}"
        )
        print(
            f"       Tarif/Hari: {format_rupiah(vehicle.daily_rate)} | "
            f"Odometer: {vehicle.mileage:,.1f} km | "
            f"Efisiensi: {vehicle.calculate_energy_efficiency():.2f} {vehicle.get_energy_unit()} | "
            f"Deposit Ditahan: {format_rupiah(vehicle.deposit_balance)}"
        )
        print(f"       Komponen ({powertrain.get_component_type()}): {powertrain.get_spec_summary()}")


def handle_add_vehicle(service: FleetRentalService) -> None:
    """Submenu penambahan kendaraan baru (EV, BBM, atau Luxury via @classmethod)."""
    print_header("TAMBAH ARMADA KENDARAAN BARU")
    print("  1. Tambah ElectricVehicle (Komposisi BatteryPack)")
    print("  2. Tambah FuelVehicle (Komposisi EngineSpec)")
    print("  3. Instansiasi Cepat Armada Premium (@classmethod create_luxury_fleet)")
    choice = input("  Pilih jenis [1-3]: ").strip()

    try:
        vehicle_id = input("  ID Kendaraan (mis. EV-002 / FV-003): ").strip()
        license_plate = input("  Nomor Plat TNKB (mis. DB 7788 EV): ").strip()
        brand = input("  Merek (mis. BYD / Toyota / BMW): ").strip()
        model = input("  Model (mis. Seal / Camry / i7): ").strip()
        year = prompt_int("  Tahun Produksi [2025]: ", default=2025)

        if choice == "1":
            daily_rate = prompt_float("  Tarif Sewa Harian (Rp): ")
            capacity = prompt_float("  Kapasitas Baterai (kWh): ")
            range_km = prompt_float("  Jarak Tempuh Penuh (km): ")
            fast_kw = prompt_float("  Daya Fast Charging DC (kW) [150]: ", default=150.0)
            mileage = prompt_float("  Jarak Tempuh Awal / Odometer (km) [0]: ", default=0.0)
            vehicle: Vehicle = ElectricVehicle(
                vehicle_id=vehicle_id,
                license_plate=license_plate,
                brand=brand,
                model=model,
                year=year,
                daily_rate=daily_rate,
                battery_capacity_kwh=capacity,
                range_km=range_km,
                fast_charge_kw=fast_kw,
                mileage=mileage,
            )
            created = service.register_vehicle(vehicle)
        elif choice == "2":
            daily_rate = prompt_float("  Tarif Sewa Harian (Rp): ")
            cc = prompt_int("  Kapasitas Mesin (cc, mis. 2000): ")
            print(f"  Pilihan BBM: {', '.join(FUEL_PRICES_PER_LITER.keys())}")
            fuel_type = input("  Tipe BBM [Pertamax]: ").strip() or "Pertamax"
            tank_liters = prompt_float("  Kapasitas Tangki (Liter): ")
            km_per_liter = prompt_float("  Efisiensi Konsumsi (km/L): ")
            mileage = prompt_float("  Jarak Tempuh Awal / Odometer (km) [0]: ", default=0.0)
            vehicle = FuelVehicle(
                vehicle_id=vehicle_id,
                license_plate=license_plate,
                brand=brand,
                model=model,
                year=year,
                daily_rate=daily_rate,
                displacement_cc=cc,
                fuel_type=fuel_type,
                tank_capacity_liters=tank_liters,
                km_per_liter=km_per_liter,
                mileage=mileage,
            )
            created = service.register_vehicle(vehicle)
        elif choice == "3":
            kind = input("  Jenis Luxury ('electric' atau 'fuel'): ").strip().lower()
            created = service.create_and_register_luxury_vehicle(
                vehicle_type=kind,
                vehicle_id=vehicle_id,
                license_plate=license_plate,
                brand=brand,
                model=model,
                year=year,
            )
        else:
            print("  [!] Pilihan tidak valid.")
            return
    except FleetManagementError as exc:
        print(f"\n  [GAGAL] {exc}")
    else:
        print(
            f"\n  [SUKSES] Armada {created.vehicle_id} ({created.display_name} - "
            f"{created.license_plate}) berhasil didaftarkan & disimpan."
        )
    finally:
        print("  -> Proses pendaftaran armada selesai dievaluasi.")


def handle_people_menu(service: FleetRentalService) -> None:
    """Submenu pengelolaan pelanggan & pengemudi."""
    print_header("KELOLA PELANGGAN & PENGEMUDI")
    print("  1. Lihat Semua Pelanggan & Pengemudi")
    print("  2. Daftarkan Pelanggan Baru")
    print("  3. Top-Up Saldo Deposit Pelanggan")
    print("  4. Daftarkan Pengemudi Baru")
    choice = input("  Pilih aksi [1-4]: ").strip()

    if choice == "1":
        print("\n  --- Daftar Pelanggan ---")
        for cust in service.list_customers():
            print(
                f"  [{cust.customer_id}] {cust.full_name} | Telp: {cust.phone} "
                f"| SIM: {cust.driver_license_no} | Deposit: {format_rupiah(cust.deposit_balance)}"
            )
        print("\n  --- Daftar Pengemudi ---")
        for drv in service.list_drivers():
            status = "TERSEDIA" if drv.is_available else "BERTUGAS"
            print(
                f"  [{drv.driver_id}] {drv.full_name} | {drv.license_class} "
                f"| Pengalaman: {drv.experience_years} thn "
                f"| Tarif: {format_rupiah(drv.daily_driver_fee)}/hari | {status}"
            )
        return

    try:
        if choice == "2":
            cid = input("  ID Pelanggan (mis. CUST-004): ").strip()
            name = input("  Nama Lengkap: ").strip()
            phone = input("  Nomor Telepon: ").strip()
            sim = input("  Nomor SIM: ").strip()
            deposit = prompt_float("  Saldo Deposit Awal (Rp) [0]: ", default=0.0)
            cust = service.register_customer(
                Customer(
                    customer_id=cid,
                    full_name=name,
                    phone=phone,
                    driver_license_no=sim,
                    deposit_balance=deposit,
                )
            )
            msg = f"Pelanggan {cust.customer_id} ({cust.full_name}) berhasil didaftarkan."
        elif choice == "3":
            cid = input("  ID Pelanggan: ").strip()
            amount = prompt_float("  Nominal Top-Up (Rp): ")
            balance = service.top_up_customer_deposit(cid, amount)
            msg = f"Saldo deposit {cid.upper()} kini menjadi {format_rupiah(balance)}."
        elif choice == "4":
            did = input("  ID Pengemudi (mis. DRV-003): ").strip()
            name = input("  Nama Lengkap: ").strip()
            phone = input("  Nomor Telepon: ").strip()
            sim_cls = input("  Golongan SIM (SIM A/SIM A Umum/SIM B1/SIM B2) [SIM A Umum]: ").strip()
            sim_cls = sim_cls or "SIM A Umum"
            fee = prompt_float("  Tarif Harian Pengemudi (Rp) [250000]: ", default=250_000.0)
            exp = prompt_int("  Pengalaman (tahun) [3]: ", default=3)
            drv = service.register_driver(
                Driver(
                    driver_id=did,
                    full_name=name,
                    phone=phone,
                    license_class=sim_cls,
                    daily_driver_fee=fee,
                    experience_years=exp,
                )
            )
            msg = f"Pengemudi {drv.driver_id} ({drv.full_name}) berhasil didaftarkan."
        else:
            print("  [!] Pilihan tidak valid.")
            return
    except FleetManagementError as exc:
        print(f"\n  [GAGAL] {exc}")
    else:
        print(f"\n  [SUKSES] {msg}")
    finally:
        print("  -> Operasi entitas pelanggan/pengemudi selesai.")


def handle_booking_menu(service: FleetRentalService) -> None:
    """Submenu pengelolaan transaksi RentalBooking (Aggregation)."""
    print_header("TRANSAKSI PENYEWAAN (RENTAL BOOKING - AGGREGATION)")
    print("  1. Lihat Semua Pemesanan")
    print("  2. Buat Pemesanan Sewa Baru")
    print("  3. Selesaikan Pemesanan (Catat Odometer & Refund Deposit)")
    print("  4. Batalkan Pemesanan Aktif")
    choice = input("  Pilih aksi [1-4]: ").strip()

    if choice == "1":
        bookings = service.list_bookings()
        if not bookings:
            print("  Belum ada transaksi pemesanan.")
            return
        for bk in bookings:
            drv_label = bk.driver.full_name if bk.driver is not None else "Lepas Kunci"
            print(
                f"  [{bk.booking_id}] Status: {bk.status} | {bk.customer.full_name} "
                f"-> {bk.vehicle.display_name} ({bk.vehicle.license_plate}) | Supir: {drv_label}"
            )
            print(
                f"       Durasi: {bk.days} hari | Total Sewa: {format_rupiah(bk.total_rental_fee)} | "
                f"Deposit Aktif: {format_rupiah(bk.deposit_balance)} | "
                f"Jarak: {bk.distance_traveled_km:.1f} km | Refund: {format_rupiah(bk.refunded_deposit)}"
            )
        return

    try:
        if choice == "2":
            show_vehicles(service)
            cid = input("\n  ID Pelanggan (mis. CUST-001): ").strip()
            vid = input("  ID Kendaraan (mis. EV-001 / FV-001): ").strip()
            did_input = input("  ID Pengemudi (kosongkan jika lepas kunci, mis. DRV-001): ").strip()
            days = prompt_int("  Durasi Sewa (hari): ")

            # Tampilkan estimasi deposit minimum agar pengguna terinformasi
            preview_vehicle = service.get_vehicle(vid)
            preview_driver = service.get_driver(did_input) if did_input else None
            preview_total = preview_vehicle.calculate_rental_fee(days) + (
                preview_driver.calculate_driver_fee(days) if preview_driver else 0.0
            )
            min_dep = RentalBooking.calculate_required_deposit(preview_vehicle, preview_total)
            print(
                f"  Estimasi Total Sewa: {format_rupiah(preview_total)} | "
                f"Deposit Minimum: {format_rupiah(min_dep)}"
            )
            deposit = prompt_float(
                f"  Nominal Deposit Sewa (Rp) [{min_dep:.0f}]: ",
                default=min_dep,
            )

            booking = service.create_booking(
                customer_id=cid,
                vehicle_id=vid,
                days=days,
                driver_id=did_input or None,
                deposit_amount=deposit,
            )
            result_msg = (
                f"Booking {booking.booking_id} aktif! "
                f"Total Sewa: {format_rupiah(booking.total_rental_fee)}, "
                f"Deposit Ditahan: {format_rupiah(booking.deposit_balance)}."
            )
        elif choice == "3":
            active = service.list_bookings(status_filter="ACTIVE")
            if not active:
                print("  Tidak ada pemesanan berstatus ACTIVE.")
                return
            for bk in active:
                print(
                    f"  - {bk.booking_id}: {bk.customer.full_name} | "
                    f"{bk.vehicle.vehicle_id} ({bk.vehicle.license_plate})"
                )
            bid = input("  ID Pemesanan yang diselesaikan: ").strip()
            distance = prompt_float("  Jarak Tempuh Perjalanan (km): ")
            penalty = prompt_float("  Biaya Denda/Kerusakan (Rp) [0]: ", default=0.0)
            receipt = service.complete_booking(
                booking_id=bid,
                distance_traveled_km=distance,
                damage_penalty=penalty,
            )
            result_msg = (
                f"Booking {receipt['booking_id']} selesai! Odometer baru: "
                f"{receipt['updated_mileage_km']:,.1f} km | Refund Deposit: "
                f"{format_rupiah(receipt['refunded_deposit'])} | Est. Biaya Energi: "
                f"{format_rupiah(receipt['estimated_energy_cost'])} | "
                f"Emisi: {receipt['estimated_carbon_kg']:.2f} kg CO2."
            )
        elif choice == "4":
            bid = input("  ID Pemesanan yang dibatalkan: ").strip()
            cancelled = service.cancel_booking(bid)
            result_msg = (
                f"Booking {cancelled['booking_id']} dibatalkan. "
                f"Biaya Admin: {format_rupiah(cancelled['admin_fee'])} | "
                f"Refund: {format_rupiah(cancelled['refunded_deposit'])}."
            )
        else:
            print("  [!] Pilihan tidak valid.")
            return
    except FleetManagementError as exc:
        print(f"\n  [TRANSAKSI DITOLAK] {exc}")
    else:
        print(f"\n  [SUKSES] {result_msg}")
    finally:
        print("  -> Sesi transaksi pemesanan telah ditutup dengan aman.")


def show_efficiency_comparison(
    service: FleetRentalService,
    *,
    distance_km: float,
    days: int,
) -> None:
    """Menampilkan tabel komparasi polimorfik biaya & emisi seluruh armada."""
    print_header(
        f"KOMPARASI EFISIENSI POLIMORFIK ({days} HARI, JARAK {distance_km:.0f} KM)"
    )
    rows = service.compare_fleet_efficiency(distance_km=distance_km, days=days)
    header = (
        f"  {'ID':<10} {'Kendaraan':<35} {'Tipe':<9} {'Efisiensi':<13} "
        f"{'Sewa':>14} {'Energi':>12} {'CO2(kg)':>8}"
    )
    print(header)
    print("  " + "-" * 105)
    for row in rows:
        name_display = row["name"]
        if len(name_display) > 35:
            name_display = name_display[:32] + "..."
        print(
            f"  {row['vehicle_id']:<10} {name_display:<35} {row['type']:<9} "
            f"{row['efficiency']:<13} {format_rupiah(row['rental_fee']):>14} "
            f"{format_rupiah(row['energy_cost']):>12} {row['carbon_kg']:>8.2f}"
        )


def handle_plate_validator() -> None:
    """Menguji @staticmethod Vehicle.validate_license_plate secara interaktif."""
    print_header("VALIDATOR FORMAT NOMOR PLAT TNKB (@staticmethod)")
    plate = input("  Masukkan nomor plat (contoh: DB 1234 AB): ").strip()
    is_valid = Vehicle.validate_license_plate(plate)
    status = "VALID (sesuai standar TNKB Indonesia)" if is_valid else "TIDAK VALID"
    print(f"  Hasil validasi '{plate}': {status}")


# ---------------------------------------------------------------------------
# Laboratorium Demonstrasi 7 Pilar PBO & Simulasi Eksepsi (Live Demo Ready)
# ---------------------------------------------------------------------------


def run_oop_demonstration_lab() -> None:
    """Mendemonstrasikan secara langsung seluruh 7 pilar PBO & edge cases.

    Berjalan pada direktori sementara (sandbox) sehingga tidak merusak data
    produksi milik pengguna di data/app_data.json.
    """
    print_header("LABORATORIUM DEMONSTRASI 7 PILAR PBO & SIMULASI EKSEPSI")

    with tempfile.TemporaryDirectory() as tmp_dir:
        demo_json = Path(tmp_dir) / "demo_data.json"
        demo_service = FleetRentalService(JsonFleetStorage(demo_json), auto_save=True)

        # 1. Abstraksi (ABC)
        print("\n[1] ABSTRAKSI (abc.ABC & @abstractmethod)")
        try:
            Vehicle(  # type: ignore[abstract]
                "V-0", "DB 1000 AA", "Test", "Abstract", 2025, 500_000.0
            )
        except TypeError as exc:
            print(f"    OK -> Instansiasi langsung kelas abstrak Vehicle ditolak: {exc}")
        else:
            print("    ERROR -> Vehicle seharusnya tidak dapat diinstansiasi.")
        finally:
            print("    -> Verifikasi kontrak ABC selesai.")

        # 2. Pewarisan, Class Method, & Static Method
        print("\n[2] PEWARISAN, POLIMORFISME, @classmethod, & @staticmethod")
        for sample_plate in ("DB 1805 EV", "B 1 A", "DB 0123 AB", "1234 AB"):
            verdict = "VALID" if Vehicle.validate_license_plate(sample_plate) else "INVALID"
            print(f"    @staticmethod validate_license_plate({sample_plate!r}) -> {verdict}")

        ev_lux = ElectricVehicle.create_luxury_fleet(
            vehicle_id="DEMO-EV",
            license_plate="DB 9001 EV",
            brand="Porsche",
            model="Taycan Turbo",
            year=2025,
        )
        fv_std = FuelVehicle(
            vehicle_id="DEMO-FV",
            license_plate="DB 9002 AB",
            brand="Toyota",
            model="Fortuner GR",
            year=2024,
            daily_rate=1_100_000.0,
            displacement_cc=2755,
            fuel_type="Pertamina Dex",
            tank_capacity_liters=80.0,
            km_per_liter=11.0,
            mileage=15_000.0,
        )
        for v in (ev_lux, fv_std):
            print(
                f"    Polimorfisme {v.__class__.__name__}: Sewa 5 hari = "
                f"{format_rupiah(v.calculate_rental_fee(5))} | "
                f"Efisiensi = {v.calculate_energy_efficiency():.2f} {v.get_energy_unit()} | "
                f"Emisi 200 km = {v.estimate_carbon_footprint(200):.2f} kg CO2"
            )

        # 3. Composition (Internal Lifecycle)
        print("\n[3] RELASI COMPOSITION (BatteryPack & EngineSpec dibuat internal)")
        print(f"    EV memiliki internal -> {ev_lux.battery_pack.get_spec_summary()}")
        print(f"    FV memiliki internal -> {fv_std.engine_spec.get_spec_summary()}")

        # 4. Enkapsulasi & Name Mangling (__mileage, __deposit_balance)
        print("\n[4] ENKAPSULASI & NAME MANGLING (__mileage & __deposit_balance)")
        try:
            _ = getattr(fv_std, "__mileage")
        except AttributeError:
            print("    OK -> Akses langsung fv_std.__mileage diblokir (AttributeError).")
            print(
                "    Bukti Name Mangling: '_Vehicle__mileage' ada di __dict__ = "
                f"{'_Vehicle__mileage' in fv_std.__dict__}"
            )

        try:
            fv_std.mileage = -250.0
        except NegativeValueError as exc:
            print(f"    OK -> Setter menolak mileage negatif: {exc}")

        try:
            fv_std.mileage = 10_000.0
        except InvalidOdometerRollbackError as exc:
            print(f"    OK -> Setter menolak rollback odometer: {exc}")

        # 5. Aggregation & Alur Transaksi + Custom Exceptions
        print("\n[5] RELASI AGGREGATION & PENANGANAN CUSTOM EXCEPTION (try-except-else-finally)")
        demo_service.register_vehicle(ev_lux)
        demo_service.register_vehicle(fv_std)
        customer = demo_service.register_customer(
            Customer("DEMO-C1", "Fajar Tumewu", "081234567890", "SIMA-9901", 8_000_000.0)
        )
        driver = demo_service.register_driver(
            Driver("DEMO-D1", "Hendra Lontoh", "081398765432", "SIM A Umum", 250_000.0, 6)
        )

        # Uji plat nomor tidak valid
        try:
            FuelVehicle("BAD-1", "DB 0000 XX", "Test", "Bad", 2024, 500_000, 1500, "Pertamax", 45, 14)
        except InvalidLicensePlateError as exc:
            print(f"    OK -> InvalidLicensePlateError tertangkap: {exc}")

        # Uji deposit tidak mencukupi
        try:
            demo_service.create_booking(
                customer_id=customer.customer_id,
                vehicle_id=ev_lux.vehicle_id,
                days=3,
                driver_id=driver.driver_id,
                deposit_amount=100_000.0,
            )
        except InsufficientDepositError as exc:
            print(f"    OK -> InsufficientDepositError tertangkap: {exc}")

        # Buat transaksi valid
        booking = demo_service.create_booking(
            customer_id=customer.customer_id,
            vehicle_id=ev_lux.vehicle_id,
            days=3,
            driver_id=driver.driver_id,
            deposit_amount=4_000_000.0,
        )
        print(
            "    Bukti Aggregation identitas objek memori: "
            f"customer_same={booking.customer is customer}, "
            f"driver_same={booking.driver is driver}, "
            f"vehicle_same={booking.vehicle is ev_lux}"
        )

        # Uji double booking pada kendaraan yang sedang disewa
        try:
            demo_service.create_booking(
                customer_id=customer.customer_id,
                vehicle_id=ev_lux.vehicle_id,
                days=2,
                deposit_amount=4_000_000.0,
            )
        except VehicleUnavailableError as exc:
            print(f"    OK -> VehicleUnavailableError tertangkap: {exc}")

        # Uji Setter __deposit_balance menolak angka negatif
        try:
            booking.deposit_balance = -50_000.0
        except NegativeValueError as exc:
            print(f"    OK -> Setter booking.deposit_balance menolak negatif: {exc}")

        # 6. Persistensi JSON (pathlib.Path + json) & Verifikasi Reload
        print("\n[6] PERSISTENSI DATA JSON (pathlib.Path + json) & RECOVERY KORUPSI")
        reloaded = FleetRentalService(JsonFleetStorage(demo_json), auto_save=False)
        reloaded.load_data()
        reloaded_bk = reloaded.get_booking(booking.booking_id)
        reloaded_ev = reloaded.get_vehicle(ev_lux.vehicle_id)
        print(
            f"    Reload JSON sukses -> Booking {reloaded_bk.booking_id} | "
            f"Referensi Aggregation terjaga: {reloaded_bk.vehicle is reloaded_ev} | "
            f"Tipe terjaga: {type(reloaded_ev).__name__}"
        )

        # Uji berkas JSON rusak
        corrupt_path = Path(tmp_dir) / "corrupt.json"
        corrupt_path.write_text("{invalid json content", encoding="utf-8")
        try:
            JsonFleetStorage(corrupt_path).load_all()
        except DataCorruptionError as exc:
            print(f"    OK -> DataCorruptionError tertangkap saat JSON rusak: {exc}")

        # Selesaikan booking & buktikan objek agregasi tetap hidup
        receipt = demo_service.complete_booking(
            booking_id=booking.booking_id,
            distance_traveled_km=240.0,
            damage_penalty=0.0,
        )
        print(
            f"    Booking selesai -> Odometer EV naik ke {receipt['updated_mileage_km']:.1f} km, "
            f"Refund {format_rupiah(receipt['refunded_deposit'])}, "
            f"Kendaraan tersedia kembali: {ev_lux.is_available}"
        )

    print("\n  [SELESAI] Seluruh 7 persyaratan teknis PBO terverifikasi berjalan stabil.")


# ---------------------------------------------------------------------------
# Entry Point Utama
# ---------------------------------------------------------------------------


def initialize_service() -> FleetRentalService:
    """Memuat status dari data/app_data.json atau melakukan seeding awal."""
    storage = JsonFleetStorage(DATA_FILE)
    service = FleetRentalService(storage=storage, auto_save=True)
    try:
        loaded = service.load_data()
    except FleetManagementError as exc:
        print(f"[PERINGATAN] Gagal memuat berkas data: {exc}")
        print("[INFO] Menginisialisasi data armada awal baru...")
        service.seed_initial_data()
    else:
        if not loaded:
            service.seed_initial_data()
    return service


def run_interactive_cli(service: FleetRentalService) -> None:
    """Menjalankan loop menu interaktif utama aplikasi."""
    while True:
        print_header("MENU UTAMA — SMART TRANSPORTATION & FLEET RENTAL SYSTEM")
        print("  [1] Dashboard Ringkasan Armada & Audit Log")
        print("  [2] Lihat Daftar Armada & Komponen Powertrain (Composition)")
        print("  [3] Tambah Kendaraan Baru (EV / BBM / Luxury @classmethod)")
        print("  [4] Kelola Pelanggan & Pengemudi (Top-Up Deposit)")
        print("  [5] Transaksi Penyewaan (RentalBooking — Aggregation)")
        print("  [6] Analisis Komparasi Efisiensi & Biaya Perjalanan (EV vs BBM)")
        print("  [7] Uji Validasi Nomor Plat TNKB (@staticmethod)")
        print("  [8] Laboratorium Demonstrasi 7 Pilar PBO & Simulasi Eksepsi")
        print("  [9] Simpan JSON, Muat Ulang, & Ekspor Laporan CSV")
        print("  [0] Keluar Aplikasi")

        choice = input("\n  Pilih menu [0-9]: ").strip()

        if choice == "1":
            show_dashboard(service)
        elif choice == "2":
            show_vehicles(service)
        elif choice == "3":
            handle_add_vehicle(service)
        elif choice == "4":
            handle_people_menu(service)
        elif choice == "5":
            handle_booking_menu(service)
        elif choice == "6":
            days = prompt_int("  Simulasi durasi sewa (hari) [3]: ", default=3)
            distance = prompt_float("  Simulasi jarak tempuh (km) [250]: ", default=250.0)
            try:
                show_efficiency_comparison(service, distance_km=distance, days=days)
            except FleetManagementError as exc:
                print(f"\n  [GAGAL] {exc}")
        elif choice == "7":
            handle_plate_validator()
        elif choice == "8":
            run_oop_demonstration_lab()
        elif choice == "9":
            try:
                saved = service.save_data()
                csv_path = service.export_report_csv(CSV_REPORT_FILE)
                service.load_data()
            except FleetManagementError as exc:
                print(f"\n  [GAGAL] {exc}")
            else:
                print(f"\n  [SUKSES] JSON tersimpan & dimuat ulang: {saved}")
                print(f"  [SUKSES] Laporan CSV diekspor ke: {csv_path}")
            finally:
                print("  -> Operasi persistensi selesai.")
        elif choice == "0":
            try:
                service.save_data()
            except FleetManagementError as exc:
                print(f"  [PERINGATAN] Gagal menyimpan sebelum keluar: {exc}")
            else:
                print(f"\n  Data tersimpan ke {DATA_FILE}. Sampai jumpa!")
            break
        else:
            print("  [!] Pilihan menu tidak dikenali. Silakan masukkan angka 0–9.")


def main() -> None:
    """Parses CLI arguments and runs either demo mode or interactive mode."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Smart Transportation & Fleet Rental Management System (PBO Python 3.12)"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Menjalankan ringkasan armada, komparasi efisiensi, & lab 7 pilar PBO secara otomatis.",
    )
    args = parser.parse_args()

    service = initialize_service()
    if args.demo:
        show_dashboard(service)
        show_vehicles(service)
        show_efficiency_comparison(service, distance_km=250.0, days=5)
        run_oop_demonstration_lab()
        service.export_report_csv(CSV_REPORT_FILE)
        return

    run_interactive_cli(service)


if __name__ == "__main__":
    main()
