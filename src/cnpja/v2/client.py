"""Clientes da API CNPJá v2."""

from __future__ import annotations

from functools import cached_property
from typing import Any, Callable

from .._http_client import DEFAULT_RETRY_LIMIT, HttpClient
from .resources import AsyncEstablishmentsResource, EstablishmentsResource

DEFAULT_TIMEOUT = 65.0
"""A v2 encerra cada requisição em 60 segundos (``504``). Um timeout acima disso
recebe o ``504`` com o ``traceId`` em vez de fechar a conexão antes."""


class AsyncClient:
    """Cliente assíncrono da v2. Acesse via :attr:`Client.aio`."""

    def __init__(self, http_client: HttpClient) -> None:
        self._http = http_client

    @cached_property
    def establishments(self) -> AsyncEstablishmentsResource:
        """Lookup CNPJ, Search CNPJ e Issue CNPJ dossier."""
        return AsyncEstablishmentsResource(self._http)

    async def aclose(self) -> None:
        """Fecha o cliente assíncrono."""
        await self._http.aclose()

    async def __aenter__(self) -> AsyncClient:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()


class Client:
    """Cliente da API CNPJá v2 (``https://api.cnpja.com/v2``).

    A chave é a mesma da v1 e vai inteira no cabeçalho ``Authorization``, sem
    ``Bearer``. Sem chave, só a Lookup CNPJ sem parâmetros funciona: é o acesso
    público, gratuito, que substitui o ``open.cnpja.com``.

    Example:
        ```python
        from cnpja.v2 import Client

        with Client(api_key="sua-chave") as client:
            response = client.establishments.read(
                "37335118000180", {"expand": ["company.taxRegime"]}
            )
            print(response.data.company.tax_regime.type.code)
        ```
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = "https://api.cnpja.com",
        headers: dict[str, str] | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        retry_limit: int = DEFAULT_RETRY_LIMIT,
        retry_delay: Callable[[int], float] | None = None,
    ) -> None:
        self._http = HttpClient(
            api_key=api_key,
            base_url=base_url,
            headers=headers,
            timeout=timeout,
            retry_limit=retry_limit,
            retry_delay=retry_delay,
        )

    @cached_property
    def aio(self) -> AsyncClient:
        """Acesso ao cliente assíncrono, compartilhando a mesma configuração."""
        return AsyncClient(self._http)

    @cached_property
    def establishments(self) -> EstablishmentsResource:
        """Lookup CNPJ, Search CNPJ e Issue CNPJ dossier."""
        return EstablishmentsResource(self._http)

    def close(self) -> None:
        """Fecha o cliente e libera recursos."""
        self._http.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
