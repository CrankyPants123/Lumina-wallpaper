"""检测当前 Windows 进程的完整性级别。

通过聊天窗口 / 沙箱的文件卡片直接打开 exe 时，进程可能是 Low Integrity；
这种进程无法写入 %LOCALAPPDATA%，Windows 也会拒绝更换桌面壁纸。
检测在这里只用于给出清晰提示，不做任何权限提升。
"""

from __future__ import annotations

import ctypes
import sys

if sys.platform == "win32":
    from ctypes import wintypes

TOKEN_QUERY = 0x0008
TOKEN_INTEGRITY_LEVEL = 25
INTEGRITY_LABELS = {
    0x0000: "Untrusted",
    0x1000: "Low",
    0x2000: "Medium",
    0x3000: "High",
    0x4000: "System",
    0x5000: "Protected",
}


def _integrity_rid() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        advapi32.OpenProcessToken.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.HANDLE),
        ]
        advapi32.OpenProcessToken.restype = wintypes.BOOL
        advapi32.GetTokenInformation.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        advapi32.GetTokenInformation.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        token = wintypes.HANDLE()
        process = kernel32.GetCurrentProcess()
        if not advapi32.OpenProcessToken(
            process, TOKEN_QUERY, ctypes.byref(token)
        ):
            return None
        try:
            needed = wintypes.DWORD(0)
            advapi32.GetTokenInformation(
                token, TOKEN_INTEGRITY_LEVEL, None, 0, ctypes.byref(needed)
            )
            if needed.value < 8:
                return None
            buffer = ctypes.create_string_buffer(needed.value)
            if not advapi32.GetTokenInformation(
                token,
                TOKEN_INTEGRITY_LEVEL,
                buffer,
                needed.value,
                ctypes.byref(needed),
            ):
                return None
            # TOKEN_MANDATORY_LABEL 的第一个字段是指向 SID 的指针。
            sid_pointer = ctypes.cast(
                buffer, ctypes.POINTER(ctypes.c_void_p)
            )[0]
            if not sid_pointer:
                return None
            base = ctypes.cast(sid_pointer, ctypes.c_void_p).value
            if not base:
                return None
            sub_authority_count = ctypes.c_ubyte.from_address(base + 1).value
            if sub_authority_count < 1:
                return None
            # SID：1 字节 Revision + 1 字节 Count + 6 字节 IdentifierAuthority，
            # 随后是 DWORD SubAuthority[]；完整性级别在最后一个 SubAuthority。
            rid_offset = base + 8 + (sub_authority_count - 1) * 4
            return int(ctypes.c_uint32.from_address(rid_offset).value)
        finally:
            kernel32.CloseHandle(token)
    except Exception:
        return None


def integrity_rid() -> int | None:
    return _integrity_rid()


def integrity_label() -> str:
    rid = _integrity_rid()
    if rid is None:
        return "Unknown"
    for value in sorted(INTEGRITY_LABELS, reverse=True):
        if rid >= value:
            return INTEGRITY_LABELS[value]
    return f"0x{rid:04X}"


def is_low_integrity() -> bool:
    rid = _integrity_rid()
    return rid is not None and rid < 0x2000
