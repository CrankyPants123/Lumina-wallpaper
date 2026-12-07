"""用本地套接字限制实例数量；Windows 额外使用命名互斥体原子抢占。"""

from __future__ import annotations

import ctypes
import logging
import sys
from time import monotonic, sleep

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

LOGGER = logging.getLogger(__name__)

if sys.platform == "win32":
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateMutexExW.argtypes = [
        ctypes.c_void_p, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD
    ]
    _kernel32.CreateMutexExW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL

_SYNCHRONIZE = 0x00100000
_ERROR_ALREADY_EXISTS = 183


class SingleInstance(QObject):
    activated = Signal()

    def __init__(self, name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.name = name
        self._mutex: int | None = None
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._accept_connections)

    def acquire(self) -> bool:
        if self.server.isListening():
            return True

        if sys.platform == "win32" and not self._claim_mutex():
            # 首个进程可能还在启动，等它把唤醒通道建好。
            deadline = monotonic() + 1.5
            while monotonic() < deadline:
                if self._notify_running():
                    break
                sleep(0.05)
            return False

        # 兼容升级前只使用本地套接字的运行中实例。
        if self._notify_running():
            self.close()
            return False

        if sys.platform != "win32":
            QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            error = self.server.errorString()
            self.close()
            raise OSError(error)
        return True

    def _claim_mutex(self) -> bool:
        # Windows 允许多个 QLocalServer 监听同名管道，互斥体负责原子抢占。
        ctypes.set_last_error(0)
        handle = _kernel32.CreateMutexExW(None, f"Local\\{self.name}", 0, _SYNCHRONIZE)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        if error == _ERROR_ALREADY_EXISTS:
            _kernel32.CloseHandle(handle)
            return False
        self._mutex = handle
        return True

    def close(self) -> None:
        # 先关闭唤醒通道，再释放进程间互斥体。
        self.server.close()
        if self._mutex is not None:
            _kernel32.CloseHandle(self._mutex)
            self._mutex = None

    def _notify_running(self) -> bool:
        probe = QLocalSocket()
        probe.connectToServer(self.name)
        if not probe.waitForConnected(100):
            return False

        probe.write(b"show")
        probe.flush()
        if probe.bytesToWrite() and not probe.waitForBytesWritten(100):
            LOGGER.debug("无法向已运行的实例发送唤醒请求")
        probe.disconnectFromServer()
        return True

    def _accept_connections(self) -> None:
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if socket is None:
                continue
            socket.readyRead.connect(lambda sock=socket: self._read_message(sock))
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                self._read_message(socket)

    def _read_message(self, socket: QLocalSocket) -> None:
        data = bytes(socket.readAll()).strip()
        if data == b"show":
            self.activated.emit()
