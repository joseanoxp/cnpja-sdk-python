"""Resources da API CNPJá v2: o estabelecimento e o seu dossiê."""

from __future__ import annotations

import re
from typing import Any, TypeVar

import httpx

from .._common import BaseModel, BaseParams
from ..resources._base import AsyncBaseResource, BaseResource
from .types import (
    EstablishmentDossierParams,
    EstablishmentDto,
    EstablishmentPageDto,
    EstablishmentReadParams,
    EstablishmentSearchParams,
    Response,
)

M = TypeVar("M", bound=BaseModel)

_ESTABLISHMENTS = "/v2/establishments"
_TAX_ID = re.compile(r"[A-Z0-9]{12}[0-9]{2}")


def _path_tax_id(tax_id: str) -> str:
    """O CNPJ vai no caminho: 14 caracteres, sem pontuação, letras maiúsculas."""
    if not _TAX_ID.fullmatch(tax_id):
        msg = "O CNPJ precisa de 14 caracteres sem pontuação, com letras maiúsculas"
        raise ValueError(msg)
    return tax_id


def _query(params: BaseParams | None) -> dict[str, Any] | None:
    """Serializa os parâmetros com as listas separadas por vírgula, como a v2 aceita."""
    if params is None:
        return None
    raw = params.model_dump(by_alias=True, exclude_none=True)
    query = {
        key: ",".join(str(item) for item in value) if isinstance(value, list) else value
        for key, value in raw.items()
    }
    # Sem parâmetros, a Lookup CNPJ sem chave é acesso público: qualquer
    # parâmetro, mesmo vazio, a transforma em 401 API_KEY_MISSING.
    return query or None


def _json(response: httpx.Response, model: type[M]) -> Response[M]:
    return Response(
        data=model.model_validate(response.json()),
        status_code=response.status_code,
        trace_id=response.headers.get("trace-id"),
    )


def _binary(response: httpx.Response) -> Response[bytes]:
    return Response(
        data=response.content,
        status_code=response.status_code,
        trace_id=response.headers.get("trace-id"),
    )


def _read_params(
    params: EstablishmentReadParams | dict[str, Any] | None,
) -> EstablishmentReadParams | None:
    if isinstance(params, dict):
        return EstablishmentReadParams.model_validate(params)
    return params


def _search_params(
    params: EstablishmentSearchParams | dict[str, Any] | None,
) -> EstablishmentSearchParams:
    if params is None:
        return EstablishmentSearchParams()
    if isinstance(params, dict):
        return EstablishmentSearchParams.model_validate(params)
    return params


def _dossier_params(
    params: EstablishmentDossierParams | dict[str, Any],
) -> EstablishmentDossierParams:
    if isinstance(params, dict):
        return EstablishmentDossierParams.model_validate(params)
    return params


class EstablishmentsResource(BaseResource):
    """Operações de estabelecimentos (CNPJ) da v2, síncronas."""

    def read(
        self,
        tax_id: str,
        params: EstablishmentReadParams | dict[str, Any] | None = None,
    ) -> Response[EstablishmentDto]:
        """Lookup CNPJ: o cadastro do CNPJ e os recursos pedidos em ``expand``.

        Example:
            ```python
            response = client.establishments.read(
                "37335118000180",
                {"expand": ["stateRegistry"], "state_registry_states": ["ALL"]},
            )
            for item in response.data.state_registry.registrations:
                print(item.state, item.number)
            ```
        """
        response = self._http.get_response(
            f"{_ESTABLISHMENTS}/{_path_tax_id(tax_id)}",
            params=_query(_read_params(params)),
        )
        return _json(response, EstablishmentDto)

    def search(
        self,
        params: EstablishmentSearchParams | dict[str, Any] | None = None,
    ) -> Response[EstablishmentPageDto]:
        """Search CNPJ: uma página de estabelecimentos; siga ``next_cursor``."""
        response = self._http.get_response(
            _ESTABLISHMENTS,
            params=_query(_search_params(params)),
        )
        return _json(response, EstablishmentPageDto)

    def dossier(
        self,
        tax_id: str,
        params: EstablishmentDossierParams | dict[str, Any],
    ) -> Response[bytes]:
        """Issue CNPJ dossier: um PDF com os comprovantes pedidos.

        Cada comprovante conta uma consulta. Quando nenhum está disponível, a
        API responde ``404`` ``ESTABLISHMENT_DOSSIER_EMPTY``, que também é cobrado.
        """
        response = self._http.get_response(
            f"{_ESTABLISHMENTS}/{_path_tax_id(tax_id)}/dossier",
            params=_query(_dossier_params(params)),
        )
        return _binary(response)


class AsyncEstablishmentsResource(AsyncBaseResource):
    """Operações de estabelecimentos (CNPJ) da v2, assíncronas."""

    async def read(
        self,
        tax_id: str,
        params: EstablishmentReadParams | dict[str, Any] | None = None,
    ) -> Response[EstablishmentDto]:
        """Lookup CNPJ: o cadastro do CNPJ e os recursos pedidos em ``expand``."""
        response = await self._http.aget_response(
            f"{_ESTABLISHMENTS}/{_path_tax_id(tax_id)}",
            params=_query(_read_params(params)),
        )
        return _json(response, EstablishmentDto)

    async def search(
        self,
        params: EstablishmentSearchParams | dict[str, Any] | None = None,
    ) -> Response[EstablishmentPageDto]:
        """Search CNPJ: uma página de estabelecimentos; siga ``next_cursor``."""
        response = await self._http.aget_response(
            _ESTABLISHMENTS,
            params=_query(_search_params(params)),
        )
        return _json(response, EstablishmentPageDto)

    async def dossier(
        self,
        tax_id: str,
        params: EstablishmentDossierParams | dict[str, Any],
    ) -> Response[bytes]:
        """Issue CNPJ dossier: um PDF com os comprovantes pedidos."""
        response = await self._http.aget_response(
            f"{_ESTABLISHMENTS}/{_path_tax_id(tax_id)}/dossier",
            params=_query(_dossier_params(params)),
        )
        return _binary(response)
