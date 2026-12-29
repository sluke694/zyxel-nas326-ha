"""SSH-Zugriff auf die NAS."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable

import asyncssh

from .parser import NasData, ParseError, build_command, parse

# Alte Dropbear/OpenSSH-Versionen bieten nur ssh-rsa an.
HOST_KEY_ALGS = [
    "ssh-ed25519",
    "ecdsa-sha2-nistp256",
    "rsa-sha2-512",
    "rsa-sha2-256",
    "ssh-rsa",
]
CONNECT_TIMEOUT = 20
COMMAND_TIMEOUT = 60


class NasError(Exception):
    """NAS nicht erreichbar oder Antwort unbrauchbar."""


class NasAuthError(NasError):
    """Anmeldung abgelehnt."""


class NasHostKeyError(NasError):
    """Host-Schluessel hat sich geaendert."""


async def async_get_host_key(host: str, port: int) -> str:
    """Host-Schluessel holen, ohne ein Passwort zu senden."""
    try:
        async with asyncio.timeout(CONNECT_TIMEOUT):
            key = await asyncssh.get_server_host_key(
                host, port, server_host_key_algs=HOST_KEY_ALGS, config=None
            )
    except (OSError, asyncssh.Error, TimeoutError) as err:
        raise NasError(f"NAS nicht erreichbar: {err}") from err
    if key is None:
        raise NasError("Kein Host-Schluessel erhalten")
    return key.export_public_key().decode().strip()


async def async_fetch(
    host: str,
    port: int,
    username: str,
    password: str,
    host_key: str,
    wake: Iterable[str] = (),
) -> NasData:
    """Anmelden, Werte lesen, abmelden."""
    trusted = asyncssh.import_public_key(host_key)
    try:
        async with asyncio.timeout(CONNECT_TIMEOUT + COMMAND_TIMEOUT):
            async with asyncssh.connect(
                host,
                port,
                username=username,
                password=password,
                known_hosts=([trusted], [], []),
                server_host_key_algs=HOST_KEY_ALGS,
                client_keys=None,
                agent_path=None,
                config=None,
                connect_timeout=CONNECT_TIMEOUT,
            ) as conn:
                result = await conn.run(build_command(wake), check=False)
    except asyncssh.HostKeyNotVerifiable as err:
        raise NasHostKeyError("Host-Schluessel der NAS hat sich geaendert") from err
    except asyncssh.PermissionDenied as err:
        raise NasAuthError("Anmeldung abgelehnt") from err
    except (OSError, asyncssh.Error, TimeoutError) as err:
        raise NasError(f"SSH-Fehler: {err or type(err).__name__}") from err
    try:
        return parse(str(result.stdout or ""))
    except (ParseError, ValueError) as err:
        raise NasError(str(err)) from err
