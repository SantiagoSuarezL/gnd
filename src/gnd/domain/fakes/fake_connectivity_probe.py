"""Fake in-memory ConnectivityProbe para tests sin red real."""


class FakeConnectivityProbe:
    """ConnectivityProbe con resultado programable.

    Uso típico en tests:
        probe = FakeConnectivityProbe(connected=True)
        ...
        probe.set_connected(False)
    """

    def __init__(self, *, connected: bool = True) -> None:
        self._connected = connected
        self.calls: int = 0

    def set_connected(self, connected: bool) -> None:
        self._connected = connected

    def is_connected(self) -> bool:
        self.calls += 1
        return self._connected
