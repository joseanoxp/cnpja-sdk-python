"""Testes dos estabelecimentos da API v2."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pydantic
import pytest
import respx

from cnpja import NotFoundError, PaymentRequiredError, UnauthorizedError
from cnpja.v2 import Client, Response
from cnpja.v2.types import EstablishmentDto, EstablishmentPageDto

TAX_ID = "37335118000180"


def _code(code: str, label: str = "Rótulo") -> dict[str, str]:
    return {"code": code, "label": label}


def _address() -> dict[str, Any]:
    return {
        "street": "Avenida Brigadeiro Faria Lima",
        "number": "2369",
        "details": None,
        "district": "Jardim Paulistano",
        "city": "São Paulo",
        "state": "SP",
        "postalCode": "01452922",
        "municipality": "3550308",
        "country": _code("BR", "Brasil"),
    }


def _establishment(**extra: Any) -> dict[str, Any]:
    return {
        "updatedAt": "2026-01-27T03:00:00.000Z",
        "taxId": TAX_ID,
        "incorporationDate": "2020-06-05",
        "company": {
            "id": "37335118",
            "legalName": "CNPJA TECNOLOGIA LTDA",
            "shareCapital": 1000.0,
            "legalNature": _code("2062", "Sociedade Empresária Limitada"),
            "size": _code("MICRO", "Microempresa"),
            "partners": [
                {
                    "role": _code("49", "Sócio-Administrador"),
                    "admissionDate": "2020-06-05",
                    "person": {
                        "id": "0d4b2f4e-6a4b-4d2c-9c39-0f7a7a1c2b3d",
                        "type": _code("INDIVIDUAL", "Pessoa Física"),
                        "legalName": "FULANO DE TAL",
                        "taxId": "***650245**",
                        "domicileCountry": _code("BR", "Brasil"),
                        "ageGroup": "31-40",
                    },
                }
            ],
        },
        "type": _code("HEAD", "Matriz"),
        "tradeName": "Cnpja",
        "statusDate": "2020-06-05",
        "status": _code("ACTIVE", "Ativa"),
        "address": _address(),
        "phones": [{"number": "+5511971564144", "type": _code("MOBILE", "Celular")}],
        "emails": [{"address": "contato@cnpja.com", "type": _code("CORPORATE", "Corporativo")}],
        "primaryActivity": _code("6311900", "Tratamento de dados"),
        "secondaryActivities": [],
        "aNewFieldFromTheApi": True,
        **extra,
    }


def _state_registry() -> dict[str, Any]:
    return {
        "updatedAt": "2026-12-01T10:00:00.000Z",
        "registrations": [
            {
                "updatedAt": "2026-12-01T10:00:00.000Z",
                "number": "1234567890",
                "state": "SP",
                "type": _code("STATE_TAXPAYER", "IE Normal"),
                "statusDate": "2020-07-01",
                "isEnabled": True,
                "hasRestriction": False,
            }
        ],
        "taxRestrictions": [],
    }


@pytest.fixture
def client() -> Iterator[Client]:
    c = Client(api_key="test-key-0000", retry_limit=0)
    yield c
    c.close()


@pytest.fixture
def public_client() -> Iterator[Client]:
    c = Client(retry_limit=0)
    yield c
    c.close()


@pytest.fixture
def mock_api() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url="https://api.cnpja.com", assert_all_called=False) as router:
        yield router


class TestRead:
    def test_parses_the_establishment_and_the_expanded_resources(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.get(f"/v2/establishments/{TAX_ID}").respond(
            json=_establishment(stateRegistry=_state_registry()),
            headers={"trace-id": "trace-1"},
        )

        response = client.establishments.read(
            TAX_ID,
            {
                "expand": ["stateRegistry"],
                "state_registry_states": ["ALL"],
                "state_registry_max_age": "30d",
            },
        )

        assert isinstance(response, Response)
        assert isinstance(response.data, EstablishmentDto)
        assert response.status_code == 200
        assert not response.partial
        assert response.trace_id == "trace-1"
        data = response.data
        assert data.company.legal_name == "CNPJA TECNOLOGIA LTDA"
        assert data.is_head_office
        assert data.updated_at == dt.datetime(2026, 1, 27, 3, tzinfo=dt.UTC)
        assert data.company.partners[0].person.age_group == "31-40"
        assert data.state_registry is not None
        registration = data.state_registry.registrations[0]
        assert (registration.state, registration.is_enabled) == ("SP", True)
        assert registration.type.code == "STATE_TAXPAYER"
        assert data.suframa is None
        request = route.calls[0].request
        assert request.headers["authorization"] == "test-key-0000"
        assert request.url.params["expand"] == "stateRegistry"
        assert request.url.params["stateRegistry.states"] == "ALL"
        assert request.url.params["stateRegistry.maxAge"] == "30d"

    def test_joins_list_parameters_with_commas(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.get(f"/v2/establishments/{TAX_ID}").respond(json=_establishment())

        client.establishments.read(TAX_ID, {"expand": ["company.taxRegime", "suframa"]})

        assert route.calls[0].request.url.params["expand"] == "company.taxRegime,suframa"

    def test_reports_partial_success(self, client: Client, mock_api: respx.MockRouter) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}").respond(
            status_code=206,
            json=_establishment(
                stateRegistry={"updatedAt": None, "registrations": [], "taxRestrictions": []}
            ),
        )

        response = client.establishments.read(TAX_ID, {"expand": ["stateRegistry"]})

        assert response.partial
        assert response.data.state_registry is not None
        assert response.data.state_registry.updated_at is None

    def test_public_access_sends_no_key_and_no_query(
        self, public_client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.get(f"/v2/establishments/{TAX_ID}").respond(json=_establishment())

        response = public_client.establishments.read(TAX_ID)

        request = route.calls[0].request
        assert "authorization" not in request.headers
        assert request.url.query == b""
        assert response.data.trade_name == "Cnpja"

    def test_rejects_a_malformed_tax_id_before_any_request(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.get(url__regex=r".*").respond(json={})

        with pytest.raises(ValueError, match="14 caracteres"):
            client.establishments.read("37.335.118/0001-80")

        assert not route.called

    def test_rejects_a_max_age_without_unit(self, client: Client) -> None:
        with pytest.raises(pydantic.ValidationError, match="maxAge"):
            client.establishments.read(TAX_ID, {"max_age": "45"})

    def test_rejects_an_unknown_parameter(self, client: Client) -> None:
        with pytest.raises(pydantic.ValidationError):
            client.establishments.read(TAX_ID, {"strategy": "CACHE_IF_FRESH"})

    def test_raises_not_found_with_the_v2_error_code(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}").respond(
            status_code=404,
            json={
                "status": 404,
                "code": "ESTABLISHMENT_NOT_FOUND",
                "message": "Estabelecimento não encontrado",
                "traceId": "trace-404",
            },
        )

        with pytest.raises(NotFoundError) as info:
            client.establishments.read(TAX_ID)

        assert info.value.error_code == "ESTABLISHMENT_NOT_FOUND"
        assert info.value.trace_id == "trace-404"

    def test_raises_payment_required_when_the_quota_is_used_up(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}").respond(
            status_code=402,
            json={"status": 402, "code": "LIVE_QUERY_QUOTA_EXCEEDED", "message": "Cota"},
        )

        with pytest.raises(PaymentRequiredError) as info:
            client.establishments.read(TAX_ID)

        assert info.value.error_code == "LIVE_QUERY_QUOTA_EXCEEDED"

    @pytest.mark.asyncio
    async def test_async(self, client: Client, mock_api: respx.MockRouter) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}").respond(json=_establishment())

        async with client.aio as aio:
            response = await aio.establishments.read(TAX_ID)

        assert response.data.tax_id == TAX_ID


class TestSearch:
    def test_reads_one_page_with_free_text_and_filters(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        record = _establishment()
        record["company"]["taxRegime"] = {
            "updatedAt": "2026-12-01T10:00:00.000Z",
            "type": _code("SIMPLES_NACIONAL", "Simples Nacional"),
            "simplesNacionalStartDate": "2020-06-05",
        }
        route = mock_api.get("/v2/establishments").respond(
            json={"total": 1, "limit": 10, "nextCursor": None, "records": [record]}
        )

        response = client.establishments.search(
            {
                "search": "cnpja tecnologia",
                "limit": 10,
                "status.code.in": ["ACTIVE"],
                "type.code.in": ["HEAD"],
            }
        )

        assert isinstance(response.data, EstablishmentPageDto)
        assert response.data.total == 1
        assert response.data.next_cursor is None
        found = response.data.records[0]
        assert found.company.tax_regime is not None
        assert found.company.tax_regime.type.code == "SIMPLES_NACIONAL"
        params = route.calls[0].request.url.params
        assert params["search"] == "cnpja tecnologia"
        assert params["limit"] == "10"
        assert params["status.code.in"] == "ACTIVE"
        assert params["type.code.in"] == "HEAD"

    def test_rejects_a_limit_above_one_thousand(self, client: Client) -> None:
        with pytest.raises(pydantic.ValidationError):
            client.establishments.search({"limit": 1001})

    @pytest.mark.asyncio
    async def test_async(self, client: Client, mock_api: respx.MockRouter) -> None:
        mock_api.get("/v2/establishments").respond(
            json={"total": 0, "limit": 10, "nextCursor": None, "records": []}
        )

        async with client.aio as aio:
            response = await aio.establishments.search()

        assert response.data.records == []


class TestDossier:
    def test_returns_the_pdf_with_the_requested_certificates(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.get(f"/v2/establishments/{TAX_ID}/dossier").respond(
            content=b"%PDF-1.7\n", headers={"content-type": "application/pdf"}
        )

        response = client.establishments.dossier(
            TAX_ID,
            {"certificates": ["RFB_REGISTRATION", "RFB_PARTNERS"], "max_age": "1d"},
        )

        assert response.data.startswith(b"%PDF")
        assert response.status_code == 200
        params = route.calls[0].request.url.params
        assert params["certificates"] == "RFB_REGISTRATION,RFB_PARTNERS"
        assert params["maxAge"] == "1d"

    def test_requires_at_least_one_certificate(self, client: Client) -> None:
        with pytest.raises(pydantic.ValidationError):
            client.establishments.dossier(TAX_ID, {"certificates": []})

    def test_raises_not_found_when_the_dossier_is_empty(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}/dossier").respond(
            status_code=404,
            json={"status": 404, "code": "ESTABLISHMENT_DOSSIER_EMPTY", "message": "Vazio"},
        )

        with pytest.raises(NotFoundError) as info:
            client.establishments.dossier(TAX_ID, {"certificates": ["SUFRAMA_REGISTRATION"]})

        assert info.value.error_code == "ESTABLISHMENT_DOSSIER_EMPTY"

    def test_raises_unauthorized_for_a_key_with_a_bearer_prefix(
        self, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}/dossier").respond(
            status_code=401,
            json={"status": 401, "code": "API_KEY_INVALID", "message": "Chave inválida"},
        )

        with Client(api_key="Bearer x", retry_limit=0) as bearer:
            with pytest.raises(UnauthorizedError) as info:
                bearer.establishments.dossier(TAX_ID, {"certificates": ["RFB_REGISTRATION"]})

        assert info.value.error_code == "API_KEY_INVALID"

    @pytest.mark.asyncio
    async def test_async_reports_partial_success(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get(f"/v2/establishments/{TAX_ID}/dossier").respond(
            status_code=206,
            content=b"%PDF-1.7\n",
            headers={"content-type": "application/pdf"},
        )

        async with client.aio as aio:
            response = await aio.establishments.dossier(
                TAX_ID, {"certificates": ["SIMPLES_NACIONAL_OPTION"]}
            )

        assert response.partial
