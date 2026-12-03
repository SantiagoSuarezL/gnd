"""Puerto ConnectivityProbe — sonda de conectividad independiente del ping.

Fase A+B (fix `SIN CONECTIVIDAD` falso en Live Match Monitor):

Antes, ``LiveMatchMonitor`` infería ``disconnected`` desde ``stats is None``
del ping ICMP al ``serverIp`` del game server. Pero un game server de LoL
**no responde ICMP ni escucha TCP-443** (verificado), así que esas muestras
fallaban siempre aunque hubiera internet; y ``stats is None`` incluye
``FILTERED`` (host vivo, probe bloqueado — Protocolo 2).

Separación:
- **Latencia** (ping a ``serverIp``): opcional, excluible. ``stats is None``
  ⇒ no hay muestra, NO es desconexión.
- **Conectividad** (este puerto): ¿hay ruta hacia afuera / señal real de
  conexión? Se evalúa contra un target conocido, no contra el game server.

Contrato EP §1.2: ``is_connected`` NUNCA lanza; una implementación que no
puede verificar debe devolver ``True`` (no afirmar una desconexión que no
se puede comprobar) o dejar que el caller trate el caso. Aquí se define
``True`` = conectado/no-fallo-comprobable.
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class ConnectivityProbe(Protocol):
    """Sonda de conectividad independiente de la medición de latencia."""

    def is_connected(self) -> bool:
        """``True`` si hay conectividad comprobable; ``False`` si se verificó
        que no la hay. NUNCA lanza excepciones (EP §1.2). Si no se puede
        verificar, devolver ``True`` (no inventar desconexión)."""
        ...
