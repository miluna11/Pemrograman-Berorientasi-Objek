# Smart Transportation & Fleet Rental Management System

Capstone Project Mata Kuliah **Pemrograman Berorientasi Objek (CSP2171)** — Program Studi Teknik Informatika, Fakultas Teknik, Universitas Sam Ratulangi (UNSRAT).

Aplikasi berbasis **Python 3.12+** ini mengimplementasikan **Opsi D: Smart Transportation & Fleet Rental Management System** secara modular dengan mematuhi seluruh 7 persyaratan teknis PBO, *Separation of Concerns*, *type hints* lengkap, dan standar PEP 8.

---

## 1. Struktur Direktori Proyek

```text
capstone_project/
├── models/
│   ├── __init__.py          # Ekspor publik paket models
│   ├── base.py              # Kelas induk abstrak (Vehicle, PowertrainComponent, Person)
│   ├── domain.py            # Subkelas konkret, Composition, Aggregation, & Enkapsulasi
│   └── services.py          # Service Layer (FleetRentalService), alur bisnis & analitik
├── exceptions/
│   ├── __init__.py          # Ekspor publik paket exceptions
│   └── custom_exceptions.py # Hirarki Custom Exception bertingkat
├── storage/
│   ├── __init__.py          # Ekspor publik paket storage
│   └── persistence.py       # Persistensi atomik JSON & ekspor laporan CSV (pathlib.Path)
├── data/
│   └── app_data.json        # Penyimpanan status permanen antarsesi
├── main.py                  # Entry point CLI interaktif & Laboratorium Demo PBO
└── README.md                # Dokumentasi arsitektur & Class Diagram
```

---

## 2. Pemetaan 7 Pilar Teknis PBO

| Pilar Teknis | Implementasi pada Proyek | Lokasi Modul |
| :--- | :--- | :--- |
| **1. Abstraksi (Contract)** | `Vehicle(ABC)`, `PowertrainComponent(ABC)`, dan `Person(ABC)` menggunakan `abc.ABC` dan `@abstractmethod` (`calculate_rental_fee`, `calculate_energy_efficiency`, `create_luxury_fleet`, dll.). | `models/base.py` |
| **2. Pewarisan & Delegasi** | `ElectricVehicle(Vehicle)`, `FuelVehicle(Vehicle)`, `Customer(Person)`, `Driver(Person)`, `BatteryPack(PowertrainComponent)`, `EngineSpec(PowertrainComponent)` seluruhnya memanggil `super().__init__()`. | `models/domain.py` |
| **3. Relasi Composition** | `ElectricVehicle.__init__()` secara internal mengalokasikan `BatteryPack`; `FuelVehicle.__init__()` secara internal mengalokasikan `EngineSpec`. Siklus hidup komponen terikat penuh pada kendaraan induknya. | `models/domain.py` |
| **4. Relasi Aggregation** | `RentalBooking` menerima referensi objek `Customer`, `Driver`, dan `Vehicle` melalui parameter konstruktor. Saat pemesanan selesai/batal, ketiga objek tetap eksis secara independen (terjaga pula setelah reload JSON). | `models/domain.py`, `storage/persistence.py` |
| **5. Enkapsulasi Data** | Atribut private `__mileage`, `__daily_rate`, dan `__deposit_balance` (mekanisme *Name Mangling*) dilindungi `@property` Getter & Setter ter-validasi yang menolak nilai negatif serta mencegah *odometer rollback*. | `models/base.py`, `models/domain.py` |
| **6. Spektrum Metode** | Instance Method (`calculate_rental_fee`, `record_trip`, `complete`), Class Method (`@classmethod create_luxury_fleet()`, `from_dict()`), dan Static Method (`@staticmethod validate_license_plate()`, `calculate_required_deposit()`). | `models/base.py`, `models/domain.py` |
| **7. Eksepsi & Persistensi** | Hirarki *Custom Exception* bertingkat di bawah `FleetManagementError(Exception)`, blok `try-except-else-finally` dengan *rollback* atomik, serta penyimpanan permanen JSON (`pathlib.Path` + `json`) & ekspor CSV. | `exceptions/custom_exceptions.py`, `models/services.py`, `storage/persistence.py` |

---

## 3. Class Diagram (Mermaid)

```mermaid
classDiagram
    direction TB

    class PowertrainComponent {
        <<abstract>>
        +get_component_type()* str
        +get_spec_summary()* str
        +to_dict()* dict
    }

    class BatteryPack {
        -float _capacity_kwh
        -float _range_km
        -float _fast_charge_kw
        -float _battery_health_pct
        +effective_range_km() float
        +estimate_fast_charge_minutes(target_pct) float
        +get_component_type() str
        +get_spec_summary() str
        +to_dict() dict
    }

    class EngineSpec {
        -int _displacement_cc
        -str _fuel_type
        -float _tank_capacity_liters
        -float _km_per_liter
        -str _transmission
        +is_diesel() bool
        +estimated_full_tank_range_km() float
        +get_component_type() str
        +get_spec_summary() str
        +to_dict() dict
    }

    class Vehicle {
        <<abstract>>
        #str _vehicle_id
        #str _license_plate
        #str _brand
        #str _model
        #int _year
        #str _tier
        #bool _is_available
        -float __daily_rate
        -float __mileage
        -float __deposit_balance
        +mileage() float
        +deposit_balance() float
        +record_trip(distance_km) float
        +hold_deposit(amount) float
        +release_deposit(amount) float
        +validate_license_plate(plate)$ bool
        +create_luxury_fleet(vehicle_id, license_plate, brand, model, year)* Vehicle
        +calculate_rental_fee(days)* float
        +calculate_energy_efficiency()* float
        +estimate_trip_energy_cost(distance_km)* float
        +estimate_carbon_footprint(distance_km)* float
        +get_powertrain()* PowertrainComponent
        +to_dict()* dict
    }

    class ElectricVehicle {
        -BatteryPack __battery_pack
        +battery_pack() BatteryPack
        +calculate_rental_fee(days) float
        +calculate_energy_efficiency() float
        +estimate_trip_energy_cost(distance_km) float
        +estimate_carbon_footprint(distance_km) float
        +create_luxury_fleet(vehicle_id, license_plate, brand, model, year)$ ElectricVehicle
        +from_dict(data)$ ElectricVehicle
    }

    class FuelVehicle {
        -EngineSpec __engine_spec
        +engine_spec() EngineSpec
        +calculate_rental_fee(days) float
        +calculate_energy_efficiency() float
        +estimate_trip_energy_cost(distance_km) float
        +estimate_carbon_footprint(distance_km) float
        +create_luxury_fleet(vehicle_id, license_plate, brand, model, year)$ FuelVehicle
        +from_dict(data)$ FuelVehicle
    }

    class Person {
        <<abstract>>
        #str _person_id
        #str _full_name
        #str _phone
        +get_role_label()* str
        +to_dict()* dict
    }

    class Customer {
        -str _driver_license_no
        -float __deposit_balance
        +top_up_deposit(amount) float
        +deduct_deposit(amount) float
        +refund_deposit(amount) float
        +from_dict(data)$ Customer
    }

    class Driver {
        -str _license_class
        -float _daily_driver_fee
        -int _experience_years
        -bool _is_available
        +calculate_driver_fee(days) float
        +from_dict(data)$ Driver
    }

    class RentalBooking {
        -str _booking_id
        -Customer _customer
        -Driver _driver
        -Vehicle _vehicle
        -int _days
        -str _status
        -float _total_rental_fee
        -float __deposit_balance
        +calculate_required_deposit(vehicle, total_fee)$ float
        +complete(distance_km, damage_penalty) float
        +cancel(cancellation_fee_rate) tuple
        +from_dict(data, customer, driver, vehicle)$ RentalBooking
        +to_dict() dict
    }

    class FleetRentalService {
        -JsonFleetStorage _storage
        -dict _vehicles
        -dict _customers
        -dict _drivers
        -dict _bookings
        +register_vehicle(vehicle) Vehicle
        +create_and_register_luxury_vehicle(...) Vehicle
        +create_booking(...) RentalBooking
        +complete_booking(...) dict
        +cancel_booking(booking_id) dict
        +compare_fleet_efficiency(distance_km, days) list
        +get_fleet_summary() dict
    }

    class JsonFleetStorage {
        -Path _file_path
        +save_all(vehicles, customers, drivers, bookings) Path
        +load_all() tuple
        +export_bookings_csv(bookings, csv_path) Path
    }

    PowertrainComponent <|-- BatteryPack
    PowertrainComponent <|-- EngineSpec
    Vehicle <|-- ElectricVehicle
    Vehicle <|-- FuelVehicle
    Person <|-- Customer
    Person <|-- Driver

    ElectricVehicle *-- BatteryPack : Composition
    FuelVehicle *-- EngineSpec : Composition

    RentalBooking o-- Customer : Aggregation
    RentalBooking o-- Driver : Aggregation
    RentalBooking o-- Vehicle : Aggregation

    FleetRentalService o-- JsonFleetStorage : Persistence
    FleetRentalService o-- Vehicle : manages
    FleetRentalService o-- Customer : manages
    FleetRentalService o-- Driver : manages
    FleetRentalService o-- RentalBooking : manages
```

### Hirarki Custom Exception

```mermaid
classDiagram
    direction LR
    Exception <|-- FleetManagementError
    FleetManagementError <|-- ValidationError
    FleetManagementError <|-- EntityNotFoundError
    FleetManagementError <|-- DuplicateEntityError
    FleetManagementError <|-- BookingError
    FleetManagementError <|-- PersistenceError

    ValidationError <|-- InvalidLicensePlateError
    ValidationError <|-- NegativeValueError
    ValidationError <|-- InvalidOdometerRollbackError

    EntityNotFoundError <|-- VehicleNotFoundError
    EntityNotFoundError <|-- CustomerNotFoundError
    EntityNotFoundError <|-- DriverNotFoundError
    EntityNotFoundError <|-- BookingNotFoundError

    BookingError <|-- VehicleUnavailableError
    BookingError <|-- DriverUnavailableError
    BookingError <|-- InsufficientDepositError
    BookingError <|-- InvalidBookingStateError

    PersistenceError <|-- DataCorruptionError
    PersistenceError <|-- StorageIOError
```

---

## 4. Aturan Bisnis & Fitur Unggulan

1. **Kalkulasi Sewa Polimorfik (`calculate_rental_fee`):**
   - **`ElectricVehicle`**: Mendapat *eco-discount* 10% (sewa >= 3 hari) atau 15% (sewa >= 7 hari), paket *fast-charging* SPKLU Rp 35.000/hari (gratis untuk tier `Luxury`), dan asuransi premium +12% khusus tier `Luxury`.
   - **`FuelVehicle`**: Mengenakan biaya perawatan kapasitas mesin +8% (>= 2500 cc) atau +3% (< 2500 cc), diskon 5% untuk sewa >= 5 hari, dan asuransi premium +12% untuk tier `Luxury`.
2. **Analisis Komparasi Efisiensi & Emisi Karbon:**
   - Membandingkan seluruh armada secara polimorfik dari sisi tarif sewa, efisiensi (`km/kWh` vs `km/L`), estimasi biaya energi (tarif SPKLU PLN vs harga BBM), serta emisi karbon (`kg CO2`).
3. **Validasi TNKB Indonesia (`@staticmethod validate_license_plate`):**
   - Memvalidasi format resmi plat nomor Indonesia seperti `DB 1805 EV` dan `B 1 A`, serta menolak masukan cacat seperti `DB 0123 AB` atau `1234 AB`.
4. **Transaksi Atomik & *Rollback* Aman:**
   - Pada `FleetRentalService.create_booking()`, apabila terjadi eksepsi setelah pemotongan deposit, blok `except` secara otomatis mengembalikan dana deposit ke pelanggan dan kendaraan sebelum melempar eksepsi.
5. **Persistensi Atomik JSON & Ekspor CSV:**
   - Penulisan berkas `data/app_data.json` menggunakan berkas sementara (`.json.tmp`) diikuti `Path.replace()` dalam blok `try-except-else-finally` agar berkas tidak pernah rusak di tengah proses tulis.

---

## 5. Cara Menjalankan Aplikasi

Pastikan Python **3.12 atau lebih baru** sudah terpasang (tanpa dependensi eksternal / 100% *standard library*).

```powershell
cd capstone_project

# Menjalankan aplikasi CLI interaktif
python main.py

# Menjalankan demonstrasi otomatis 7 pilar PBO, komparasi efisiensi, & uji eksepsi
python main.py --demo
```

Saat pertama kali dijalankan, sistem otomatis membuat berkas persistensi `data/app_data.json` dengan data armada awal (Hyundai Ioniq 5, Porsche Taycan 4S Luxury, Toyota Innova Zenix, Mitsubishi Pajero Sport, Mercedes-Benz S 450 Luxury, pelanggan, pengemudi, dan contoh riwayat transaksi).
