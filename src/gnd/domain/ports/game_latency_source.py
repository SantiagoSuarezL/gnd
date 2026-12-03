"""Puerto GameLatencySource — RTT real medido por el cliente del juego.

Contrato EP §1.2: ``latest`` NUNCA lanza. Si no hay logs, no hay partida,
el archivo es de otro servidor o el dato está viejo, devuelve ``None``
(no se inventa una latencia). El caller decide el fallback.
"""

from typing import Protocol, runtime_checkable

from gnd.models.game_latency import GameLatencySample


@runtime_checkable
class GameLatencySource(Protocol):
    """Fuente de RTT real del juego (no ICMP, no estimación de transporte)."""

    def latest(self, server_ip: str | None = None) -> GameLatencySample | None:
        """Última muestra fresca para ``server_ip``, o ``None``.

        ``server_ip`` permite descartar logs de otra partida/servidor.
        Nunca lanza excepciones (EP §1.2).
        """
        ...
