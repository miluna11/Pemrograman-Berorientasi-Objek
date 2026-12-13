"""Hirarki Custom Exception bertingkat untuk Smart Transportation & Fleet Rental.

Seluruh eksepsi mewarisi FleetManagementError (turunan Exception) agar
penanganan kesalahan dapat dilakukan secara spesifik maupun umum pada
lapisan service dan antarmuka pengguna.
"""

from __future__ import annotations


class FleetManagementError(Exception):
    """Eksepsi dasar (root) untuk seluruh kesalahan domain manajemen armada."""

    def __init__(self, message: str, error_code: str = "FLEET_ERR") -> None:
        self.error_code = error_code
        self.message = message
        super().__init__(f"[{error_code}] {message}")


# ---------------------------------------------------------------------------
# 1. Hirarki Eksepsi Validasi Data
# ---------------------------------------------------------------------------


class ValidationError(FleetManagementError):
    """Eksepsi dasar untuk pelanggaran aturan validasi masukan data."""

    def __init__(
        self,
        message: str,
        field_name: str = "",
        error_code: str = "VAL_ERR",
    ) -> None:
        self.field_name = field_name
        super().__init__(message, error_code=error_code)


class InvalidLicensePlateError(ValidationError):
    """Dipicu ketika format nomor plat kendaraan Indonesia tidak valid."""

    def __init__(self, plate: str) -> None:
        self.plate = plate
        super().__init__(
            message=(
                f"Format nomor plat '{plate}' tidak valid. "
                "Gunakan format TNKB Indonesia, contoh: 'DB 1234 AB' atau 'B 8899 EV'."
            ),
            field_name="license_plate",
            error_code="VAL_INVALID_PLATE",
        )


class NegativeValueError(ValidationError):
    """Dipicu ketika nilai atribut numerik terenkapsulasi bernilai negatif."""

    def __init__(
        self,
        field_name: str,
        value: float | int,
        allow_zero: bool = True,
    ) -> None:
        self.value = value
        self.allow_zero = allow_zero
        rule = "tidak boleh negatif (>= 0)" if allow_zero else "harus lebih dari 0 (> 0)"
        super().__init__(
            message=(
                f"Nilai '{field_name}' sebesar {value} ditolak karena {rule}."
            ),
            field_name=field_name,
            error_code="VAL_NEGATIVE_VALUE",
        )


class InvalidOdometerRollbackError(ValidationError):
    """Dipicu ketika jarak tempuh baru lebih kecil dari odometer sebelumnya."""

    def __init__(self, current_mileage: float, attempted_mileage: float) -> None:
        self.current_mileage = current_mileage
        self.attempted_mileage = attempted_mileage
        super().__init__(
            message=(
                f"Manipulasi odometer ditolak: jarak tempuh baru "
                f"({attempted_mileage:,.1f} km) tidak boleh lebih rendah "
                f"dari posisi saat ini ({current_mileage:,.1f} km)."
            ),
            field_name="mileage",
            error_code="VAL_ODOMETER_ROLLBACK",
        )


# ---------------------------------------------------------------------------
# 2. Hirarki Eksepsi Pencarian & Duplikasi Entitas
# ---------------------------------------------------------------------------


class EntityNotFoundError(FleetManagementError):
    """Eksepsi dasar ketika entitas tidak ditemukan dalam registri."""

    def __init__(
        self,
        entity_type: str,
        entity_id: str,
        error_code: str = "NOT_FOUND",
    ) -> None:
        self.entity_type = entity_type
        self.entity_id = entity_id
        super().__init__(
            message=f"{entity_type} dengan ID '{entity_id}' tidak ditemukan.",
            error_code=error_code,
        )


class VehicleNotFoundError(EntityNotFoundError):
    """Dipicu ketika kendaraan yang dicari tidak terdaftar."""

    def __init__(self, vehicle_id: str) -> None:
        super().__init__("Kendaraan", vehicle_id, error_code="VEHICLE_NOT_FOUND")


class CustomerNotFoundError(EntityNotFoundError):
    """Dipicu ketika pelanggan yang dicari tidak terdaftar."""

    def __init__(self, customer_id: str) -> None:
        super().__init__("Pelanggan", customer_id, error_code="CUSTOMER_NOT_FOUND")


class DriverNotFoundError(EntityNotFoundError):
    """Dipicu ketika pengemudi yang dicari tidak terdaftar."""

    def __init__(self, driver_id: str) -> None:
        super().__init__("Pengemudi", driver_id, error_code="DRIVER_NOT_FOUND")


class BookingNotFoundError(EntityNotFoundError):
    """Dipicu ketika transaksi pemesanan tidak ditemukan."""

    def __init__(self, booking_id: str) -> None:
        super().__init__("Pemesanan", booking_id, error_code="BOOKING_NOT_FOUND")


class DuplicateEntityError(FleetManagementError):
    """Dipicu ketika ID atau atribut unik entitas sudah terdaftar."""

    def __init__(self, entity_type: str, identifier: str) -> None:
        self.entity_type = entity_type
        self.identifier = identifier
        super().__init__(
            message=(
                f"{entity_type} dengan pengenal '{identifier}' sudah terdaftar "
                "di dalam sistem."
            ),
            error_code="DUPLICATE_ENTITY",
        )


# ---------------------------------------------------------------------------
# 3. Hirarki Eksepsi Alur Transaksi Pemesanan (Booking)
# ---------------------------------------------------------------------------


class BookingError(FleetManagementError):
    """Eksepsi dasar untuk kegagalan aturan bisnis pemesanan sewa."""

    def __init__(self, message: str, error_code: str = "BOOKING_ERR") -> None:
        super().__init__(message, error_code=error_code)


class VehicleUnavailableError(BookingError):
    """Dipicu ketika kendaraan yang dipilih sedang disewa atau tidak tersedia."""

    def __init__(self, vehicle_id: str, license_plate: str) -> None:
        self.vehicle_id = vehicle_id
        self.license_plate = license_plate
        super().__init__(
            message=(
                f"Kendaraan {vehicle_id} ({license_plate}) sedang tidak tersedia "
                "untuk disewa saat ini."
            ),
            error_code="VEHICLE_UNAVAILABLE",
        )


class DriverUnavailableError(BookingError):
    """Dipicu ketika pengemudi yang dipilih sedang bertugas pada pemesanan lain."""

    def __init__(self, driver_id: str, driver_name: str) -> None:
        self.driver_id = driver_id
        self.driver_name = driver_name
        super().__init__(
            message=(
                f"Pengemudi {driver_name} ({driver_id}) sedang bertugas "
                "dan belum tersedia untuk pemesanan baru."
            ),
            error_code="DRIVER_UNAVAILABLE",
        )


class InsufficientDepositError(BookingError):
    """Dipicu ketika deposit sewa tidak memenuhi batas minimum atau saldo kurang."""

    def __init__(
        self,
        required: float,
        provided: float,
        reason: str = "Deposit sewa tidak mencukupi",
    ) -> None:
        self.required = required
        self.provided = provided
        super().__init__(
            message=(
                f"{reason}: dibutuhkan minimal Rp {required:,.0f}, "
                f"namun hanya tersedia/diberikan Rp {provided:,.0f}."
            ),
            error_code="INSUFFICIENT_DEPOSIT",
        )


class InvalidBookingStateError(BookingError):
    """Dipicu ketika aksi tidak diizinkan pada status pemesanan saat ini."""

    def __init__(self, booking_id: str, current_status: str, action: str) -> None:
        self.booking_id = booking_id
        self.current_status = current_status
        self.action = action
        super().__init__(
            message=(
                f"Aksi '{action}' tidak dapat dilakukan pada pemesanan "
                f"'{booking_id}' karena berstatus '{current_status}'."
            ),
            error_code="INVALID_BOOKING_STATE",
        )


# ---------------------------------------------------------------------------
# 4. Hirarki Eksepsi Persistensi Data
# ---------------------------------------------------------------------------


class PersistenceError(FleetManagementError):
    """Eksepsi dasar untuk kegagalan membaca atau menulis berkas persistensi."""

    def __init__(self, message: str, error_code: str = "PERSIST_ERR") -> None:
        super().__init__(message, error_code=error_code)


class DataCorruptionError(PersistenceError):
    """Dipicu ketika struktur atau sintaks berkas JSON rusak/tidak valid."""

    def __init__(self, file_path: str, detail: str) -> None:
        self.file_path = file_path
        self.detail = detail
        super().__init__(
            message=(
                f"Berkas data '{file_path}' rusak atau tidak sesuai skema: {detail}"
            ),
            error_code="DATA_CORRUPTED",
        )


class StorageIOError(PersistenceError):
    """Dipicu ketika operasi baca/tulis sistem berkas gagal."""

    def __init__(self, file_path: str, detail: str) -> None:
        self.file_path = file_path
        self.detail = detail
        super().__init__(
            message=f"Gagal mengakses berkas penyimpanan '{file_path}': {detail}",
            error_code="STORAGE_IO_ERR",
        )
