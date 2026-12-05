"""DTOs e parâmetros da API CNPJá v2.

Os nomes seguem a referência OpenAPI da v2 (``/v2/establishments``). Códigos de
valores classificados (``code``) são texto, nunca números, e ficam como ``str``
para que um código novo da CNPJá não quebre a leitura: use ``code`` na lógica e
``label`` só para exibição.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

from pydantic import ConfigDict, Field, field_validator

from .._common import BaseModel, BaseParams

T = TypeVar("T")

MAX_AGE_PATTERN = r"^\d{1,3}[ywdhm]$"
"""Duração aceita em ``maxAge``: até 3 dígitos e uma unidade (y, w, d, h, m)."""

EstablishmentExpand = Literal[
    "address.coordinates",
    "company.taxRegime",
    "stateRegistry",
    "suframa",
]
"""Recursos opcionais da Lookup CNPJ, pedidos em ``expand``."""

ResourceView = Literal["SUMMARY", "DETAILED"]
"""Nível de detalhe de ``company.taxRegime`` e ``stateRegistry``."""

StateRegistryState = Literal[
    "ORIGIN",
    "ALL",
    "AC",
    "AL",
    "AM",
    "AP",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MG",
    "MS",
    "MT",
    "PA",
    "PB",
    "PE",
    "PI",
    "PR",
    "RJ",
    "RN",
    "RO",
    "RR",
    "RS",
    "SC",
    "SE",
    "SP",
    "TO",
]
"""UFs de ``stateRegistry.states``; os valores somam (``ORIGIN,SP``)."""

DossierCertificate = Literal[
    "RFB_REGISTRATION",
    "RFB_PARTNERS",
    "SIMPLES_NACIONAL_OPTION",
    "CCC_REGISTRATIONS",
    "SUFRAMA_REGISTRATION",
]
"""Comprovantes do dossiê, na ordem das páginas do PDF."""


@dataclass(frozen=True, slots=True)
class Response(Generic[T]):
    """Resposta da v2 com o status HTTP ao lado do corpo.

    Um ``206`` é sucesso parcial: a consulta em tempo real de algum recurso
    falhou e ele veio do cache, ou vazio se nunca foi obtido. Compare o
    ``updated_at`` de cada recurso com a idade que você aceita.
    """

    data: T
    status_code: int
    trace_id: str | None = None

    @property
    def partial(self) -> bool:
        """Indica sucesso parcial (``206``)."""
        return self.status_code == 206


# ============================================================================
# DTOs de resposta
# ============================================================================


class CodeLabelDto(BaseModel):
    """Valor classificado: ``code`` estável e ``label`` para exibição."""

    code: str
    label: str


class CountryDto(BaseModel):
    """País, com o código alpha-2 em ``code``."""

    code: str
    label: str


class AddressDto(BaseModel):
    """Endereço, com o código IBGE do município em ``municipality``."""

    street: str | None = None
    number: str | None = None
    details: str | None = None
    district: str | None = None
    city: str | None = None
    state: str | None = None
    """Sigla da UF; vazia ou nula para endereços no exterior."""
    postal_code: str | None = None
    municipality: str | None = None
    country: CountryDto | None = None


class CoordinatesDto(BaseModel):
    """Coordenadas do endereço, com ``expand=address.coordinates``."""

    latitude: float | None = None
    longitude: float | None = None
    precision: str | None = None
    """``ADDRESS``, ``DISTRICT`` ou ``MUNICIPALITY``."""


class EstablishmentAddressDto(AddressDto):
    """Endereço do estabelecimento."""

    coordinates: CoordinatesDto | None = None


class PhoneDto(BaseModel):
    """Telefone em E.164, como ``+5511971564144``."""

    number: str
    type: CodeLabelDto


class EmailDto(BaseModel):
    """E-mail e o seu tipo (``CORPORATE``, ``ACCOUNTING``...)."""

    address: str
    type: CodeLabelDto


class TaxRegimeTimelineDto(BaseModel):
    """Período ou evento do regime tributário."""

    type: CodeLabelDto
    start_date: dt.date
    end_date: dt.date | None = None
    details: str | None = None


class TaxRegimeDto(BaseModel):
    """Regime tributário, com ``expand=company.taxRegime``.

    ``type.code`` é ``SIMPLES_NACIONAL``, ``SIMPLES_NACIONAL_HYBRID``,
    ``SIMPLES_NACIONAL_SIMEI``, ``ACTUAL_PROFIT``, ``PRESUMED_PROFIT``,
    ``ARBITRATED_PROFIT`` ou ``NOT_APPLICABLE``.
    """

    updated_at: dt.datetime
    type: CodeLabelDto
    simples_nacional_start_date: dt.date | None = None
    simei_start_date: dt.date | None = None
    regular_ibs_start_date: dt.date | None = None
    regular_cbs_start_date: dt.date | None = None
    timeline: list[TaxRegimeTimelineDto] = Field(default_factory=list)


class PartnerPersonDto(BaseModel):
    """Pessoa do quadro societário."""

    id: str
    type: CodeLabelDto
    """``INDIVIDUAL``, ``ESTABLISHMENT``, ``FOREIGNER`` ou ``UNKNOWN``."""
    legal_name: str
    tax_id: str | None = None
    """CPF mascarado ou CNPJ; nulo para ``FOREIGNER`` e ``UNKNOWN``."""
    domicile_country: CountryDto | None = None
    age_group: str | None = None


class LegalRepresentativeDto(BaseModel):
    """Representante legal de um sócio."""

    person: PartnerPersonDto
    role: CodeLabelDto


class PartnerDto(BaseModel):
    """Sócio ou administrador."""

    role: CodeLabelDto
    admission_date: dt.date | None = None
    legal_representative: LegalRepresentativeDto | None = None
    person: PartnerPersonDto


class CompanyDto(BaseModel):
    """Dados da empresa, comuns a todos os estabelecimentos do CNPJ raiz."""

    id: str
    legal_name: str
    share_capital: float
    legal_nature: CodeLabelDto
    size: CodeLabelDto
    """``MICRO``, ``SMALL`` ou ``OTHER``."""
    federative_entity: CodeLabelDto | None = None
    tax_regime: TaxRegimeDto | None = None
    partners: list[PartnerDto] = Field(default_factory=list)


class TaxRestrictionDto(BaseModel):
    """Bloqueio interestadual de emissão de documentos fiscais."""

    issuer: str
    recipient: str


class StateRegistrationDto(BaseModel):
    """Inscrição estadual, com ``expand=stateRegistry``.

    ``type.code`` é ``STATE_TAXPAYER``, ``TAX_SUBSTITUTION``, ``NON_TAXPAYER``,
    ``INTERSTATE_TAXPAYER`` ou ``RURAL_PRODUCER``. Os campos de atividade,
    endereço e documentos só vêm com ``stateRegistry.view=DETAILED``.
    """

    updated_at: dt.datetime
    number: str
    state: str
    type: CodeLabelDto
    status_date: dt.date
    is_enabled: bool
    has_restriction: bool
    """Bloqueada como destinatária na UF (o ``status.id`` 2 da v1)."""
    activity_start_date: dt.date | None = None
    activity_end_date: dt.date | None = None
    has_exceeded_sublimit: bool | None = None
    address: AddressDto | None = None
    primary_activity: CodeLabelDto | None = None
    authorized_tax_documents: list[CodeLabelDto] = Field(default_factory=list)


class StateRegistryDto(BaseModel):
    """Inscrições estaduais do CCC, limitadas às UFs pedidas."""

    updated_at: dt.datetime | None = None
    """Última atualização pelo CCC; nula quando o CNPJ nunca foi consultado."""
    registrations: list[StateRegistrationDto] = Field(default_factory=list)
    tax_restrictions: list[TaxRestrictionDto] = Field(default_factory=list)


class SuframaRegistrationDto(BaseModel):
    """Inscrição SUFRAMA, com ``expand=suframa``."""

    updated_at: dt.datetime
    number: str
    registration_date: dt.date
    status: CodeLabelDto
    """``ACTIVE``, ``INACTIVE``, ``BLOCKED`` ou ``CANCELLED``."""
    has_approved_project: bool
    approval_date: dt.date | None = None
    address: AddressDto | None = None
    phones: list[PhoneDto] = Field(default_factory=list)
    emails: list[EmailDto] = Field(default_factory=list)
    primary_activity: CodeLabelDto | None = None
    secondary_activities: list[CodeLabelDto] = Field(default_factory=list)


class SuframaDto(BaseModel):
    """Inscrições SUFRAMA do estabelecimento."""

    updated_at: dt.datetime | None = None
    """Última atualização pela SUFRAMA; nula quando o CNPJ nunca foi consultado."""
    registrations: list[SuframaRegistrationDto] = Field(default_factory=list)


class EstablishmentSummaryDto(BaseModel):
    """Campos de estabelecimento comuns à Lookup CNPJ e à Search CNPJ."""

    updated_at: dt.datetime
    """Última atualização pela Receita Federal."""
    tax_id: str
    incorporation_date: dt.date
    company: CompanyDto
    type: CodeLabelDto
    """``HEAD`` (matriz) ou ``BRANCH`` (filial)."""
    trade_name: str | None = None
    status_date: dt.date
    status: CodeLabelDto
    """``ACTIVE``, ``SUSPENDED``, ``NONCOMPLIANT``, ``CLOSED`` ou ``VOID``."""
    status_reason: CodeLabelDto | None = None
    special_status_date: dt.date | None = None
    special_status: CodeLabelDto | None = None
    address: EstablishmentAddressDto
    phones: list[PhoneDto] = Field(default_factory=list)
    emails: list[EmailDto] = Field(default_factory=list)
    primary_activity: CodeLabelDto
    secondary_activities: list[CodeLabelDto] = Field(default_factory=list)

    @property
    def is_head_office(self) -> bool:
        """Indica a matriz (``type.code == "HEAD"``)."""
        return self.type.code == "HEAD"


class EstablishmentDto(EstablishmentSummaryDto):
    """Estabelecimento da Lookup CNPJ, com os recursos pedidos em ``expand``.

    Um recurso pedido vem sempre, mesmo vazio; um recurso não pedido fica
    ``None``.
    """

    state_registry: StateRegistryDto | None = None
    suframa: SuframaDto | None = None


class EstablishmentPageDto(BaseModel):
    """Página da Search CNPJ."""

    total: int
    limit: int
    next_cursor: str | None = None
    records: list[EstablishmentSummaryDto] = Field(default_factory=list)


# ============================================================================
# Parâmetros de requisição
# ============================================================================


class _StrictParams(BaseParams):
    """Parâmetros fechados: a v2 recusa com ``400`` um nome desconhecido."""

    model_config = ConfigDict(extra="forbid")


def _validate_max_age(value: str | None) -> str | None:
    if value is None:
        return value
    if not re.fullmatch(MAX_AGE_PATTERN, value):
        msg = "maxAge precisa de até 3 dígitos e uma unidade (y, w, d, h ou m), como 45d"
        raise ValueError(msg)
    return value


class EstablishmentReadParams(_StrictParams):
    """Parâmetros da Lookup CNPJ (``GET /v2/establishments/{taxId}``).

    Sem nenhum parâmetro e sem chave, a requisição é pública e gratuita.
    """

    expand: list[EstablishmentExpand] | None = None
    max_age: str | None = Field(None, alias="maxAge")
    """Idade máxima do cache, como ``45d`` (padrão da API) ou ``1d``."""
    tax_regime_view: ResourceView | None = Field(None, alias="company.taxRegime.view")
    tax_regime_max_age: str | None = Field(None, alias="company.taxRegime.maxAge")
    state_registry_states: list[StateRegistryState] | None = Field(
        None, alias="stateRegistry.states"
    )
    state_registry_view: ResourceView | None = Field(None, alias="stateRegistry.view")
    """Use ``SUMMARY``: no ``DETAILED`` cada UF sem inscrição custa uma consulta em
    tempo real por requisição, e ``ALL`` sem inscrição nenhuma custa 27."""
    state_registry_max_age: str | None = Field(None, alias="stateRegistry.maxAge")
    suframa_max_age: str | None = Field(None, alias="suframa.maxAge")

    @field_validator(
        "max_age",
        "tax_regime_max_age",
        "state_registry_max_age",
        "suframa_max_age",
    )
    @classmethod
    def validate_max_age(cls, value: str | None) -> str | None:
        return _validate_max_age(value)


class EstablishmentDossierParams(_StrictParams):
    """Parâmetros da Issue CNPJ dossier (``GET /v2/establishments/{taxId}/dossier``)."""

    certificates: list[DossierCertificate] = Field(min_length=1)
    """``CCC_REGISTRATIONS`` só sai para a UF do próprio estabelecimento."""
    max_age: str | None = Field(None, alias="maxAge")
    """Padrão da API: ``45d``. Os comprovantes da v1 usavam até 1 dia: ``1d``."""

    @field_validator("max_age")
    @classmethod
    def validate_max_age(cls, value: str | None) -> str | None:
        return _validate_max_age(value)


class EstablishmentSearchParams(BaseParams):
    """Parâmetros da Search CNPJ (``GET /v2/establishments``).

    Os filtros seguem os nomes da API, como chaves extras:
    ``{"status.code.in": ["ACTIVE"], "address.state.in": ["PI"]}``.
    """

    cursor: str | None = None
    """``nextCursor`` da página anterior; vai sozinho, sem outros parâmetros."""
    limit: int | None = Field(None, ge=1, le=1000)
    search: str | None = None
    """Texto livre: exige todas as palavras, em qualquer ordem."""
    sort: str | None = None
    order: Literal["ASC", "DESC"] | None = None
