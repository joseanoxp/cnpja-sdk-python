"""API CNPJá v2 (``https://api.cnpja.com/v2``).

A v2 vive ao lado da v1 neste pacote: ``cnpja.Client`` continua falando com a
v1, e ``cnpja.v2.Client`` com a v2. A chave é a mesma, mas a v2 só aceita chaves
de contas já migradas para a nova plataforma da CNPJá.

Example:
    ```python
    from cnpja.v2 import Client

    with Client(api_key="sua-chave") as client:
        response = client.establishments.dossier(
            "37335118000180", {"certificates": ["SIMPLES_NACIONAL_OPTION"], "max_age": "1d"}
        )
        pdf = response.data
    ```
"""

from . import types
from .client import AsyncClient, Client
from .types import Response

__all__ = ["AsyncClient", "Client", "Response", "types"]
