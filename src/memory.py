# ============================================================
# RVGL TELEMETRY - WINDOWS PROCESS MEMORY READER
# ============================================================

from __future__ import annotations

import ctypes
from ctypes import wintypes


PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400


class MemoryReadError(RuntimeError):
    """Raised when ReadProcessMemory fails."""
    pass


class ProcessMemory:
    def __init__(self, pid: int):
        self.pid = pid

        self.kernel32 = ctypes.WinDLL(
            "kernel32",
            use_last_error=True
        )

        # OpenProcess
        self.kernel32.OpenProcess.argtypes = [
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        ]

        self.kernel32.OpenProcess.restype = wintypes.HANDLE

        # ReadProcessMemory
        self.kernel32.ReadProcessMemory.argtypes = [
            wintypes.HANDLE,
            wintypes.LPCVOID,
            wintypes.LPVOID,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
        ]

        self.kernel32.ReadProcessMemory.restype = wintypes.BOOL

        # CloseHandle
        self.kernel32.CloseHandle.argtypes = [
            wintypes.HANDLE
        ]

        self.kernel32.CloseHandle.restype = wintypes.BOOL

        # Open process
        self.handle = self.kernel32.OpenProcess(
            PROCESS_VM_READ | PROCESS_QUERY_INFORMATION,
            False,
            pid,
        )

        if not self.handle:
            error = ctypes.get_last_error()

            raise OSError(
                error,
                f"OpenProcess({pid}) failed"
            )

    # --------------------------------------------------------
    # Cleanup
    # --------------------------------------------------------

    def close(self) -> None:
        if self.handle:
            self.kernel32.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    # --------------------------------------------------------
    # Raw reading
    # --------------------------------------------------------

    def read_bytes(
        self,
        address: int,
        size: int
    ) -> bytes:

        buffer = ctypes.create_string_buffer(size)

        bytes_read = ctypes.c_size_t(0)

        result = self.kernel32.ReadProcessMemory(
            self.handle,
            ctypes.c_void_p(address),
            buffer,
            size,
            ctypes.byref(bytes_read),
        )

        if not result or bytes_read.value != size:

            error = ctypes.get_last_error()

            raise MemoryReadError(
                f"ReadProcessMemory failed "
                f"address=0x{address:X} "
                f"size={size} "
                f"error={error}"
            )

        return buffer.raw

    # --------------------------------------------------------
    # Integer readers
    # --------------------------------------------------------

    def read_u8(self, address: int) -> int:
        data = self.read_bytes(address, 1)

        return int.from_bytes(
            data,
            "little",
            signed=False
        )

    def read_i8(self, address: int) -> int:
        data = self.read_bytes(address, 1)

        return int.from_bytes(
            data,
            "little",
            signed=True
        )

    def read_u16(self, address: int) -> int:
        data = self.read_bytes(address, 2)

        return int.from_bytes(
            data,
            "little",
            signed=False
        )

    def read_i16(self, address: int) -> int:
        data = self.read_bytes(address, 2)

        return int.from_bytes(
            data,
            "little",
            signed=True
        )

    def read_u32(self, address: int) -> int:
        data = self.read_bytes(address, 4)

        return int.from_bytes(
            data,
            "little",
            signed=False
        )

    def read_i32(self, address: int) -> int:
        data = self.read_bytes(address, 4)

        return int.from_bytes(
            data,
            "little",
            signed=True
        )

    def read_u64(self, address: int) -> int:
        data = self.read_bytes(address, 8)

        return int.from_bytes(
            data,
            "little",
            signed=False
        )

    def read_i64(self, address: int) -> int:
        data = self.read_bytes(address, 8)

        return int.from_bytes(
            data,
            "little",
            signed=True
        )

    # --------------------------------------------------------
    # Float
    # --------------------------------------------------------

    def read_f32(self, address: int) -> float:
        data = self.read_bytes(address, 4)

        return ctypes.c_float.from_buffer_copy(
            data
        ).value

    # --------------------------------------------------------
    # Pointer
    # --------------------------------------------------------

    def read_ptr(self, address: int) -> int:
        """
        RVGL in this test appears to be a 64-bit process.
        """

        return self.read_u64(address)

    # --------------------------------------------------------
    # String
    # --------------------------------------------------------

    def read_c_string(
        self,
        address: int,
        max_length: int = 64
    ) -> str:

        data = self.read_bytes(
            address,
            max_length
        )

        data = data.split(
            b"\x00",
            1
        )[0]

        return data.decode(
            "utf-8",
            errors="replace"
        )