"""Hierarquia de exceções do SDK CNPJá."""

from __future__ import annotations

from typing import Any

import httpx


class CnpjaError(Exception):
    """Erro base do SDK CNPJá."""


class APIError(CnpjaError):
    """Erro retornado pela API CNPJá.

    Attributes:
        code: Código de status HTTP.
        message: Mensagem de erro.
        trace_id: ID de rastreamento da requisição.
        constraints: Lista de erros de validação.
        response: Resposta HTTP original.
        error_code: Identificador estável do erro na API v2, como
            ``ESTABLISHMENT_NOT_FOUND`` ou ``LIVE_QUERY_QUOTA_EXCEEDED``.
            ``None`` quando a resposta não o traz, como na v1.
    """

    def __init__(
        self,
        code: int,
        message: str,
        *,
        trace_id: str | None = None,
        constraints: list[str] | None = None,
        response: httpx.Response | None = None,
        error_code: str | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.trace_id = trace_id
        self.constraints = constraints or []
        self.response = response
        self.error_code = error_code
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        """Formata a mensagem de erro."""
        status = f"{self.code} {self.error_code}" if self.error_code else str(self.code)
        parts = [f"[{status}] {self.message}"]
        if self.constraints:
            parts.append(f"Constraints: {', '.join(self.constraints)}")
        if self.trace_id:
            parts.append(f"Trace ID: {self.trace_id}")
        return " | ".join(parts)

    @classmethod
    def from_response(cls, response: httpx.Response) -> APIError:
        """Cria uma exceção a partir de uma resposta HTTP.

        Args:
            response: Resposta HTTP com erro.

        Returns:
            Instância apropriada de APIError ou subclasse.
        """
        code = response.status_code
        trace_id: str | None = response.headers.get("trace-id") or response.headers.get(
            "x-trace-id"
        )
        error_code: str | None = None

        try:
            data = response.json()
            message = data.get("message", response.reason_phrase or "Unknown error")
            constraints = data.get("constraints", [])
            # A v2 traz ``code``, ``traceId`` e ``errors`` no corpo de todo erro.
            if isinstance(data.get("code"), str):
                error_code = data["code"]
            if isinstance(data.get("traceId"), str) and data["traceId"]:
                trace_id = data["traceId"]
            if isinstance(data.get("errors"), list):
                constraints = [_validation_message(item) for item in data["errors"]]
        except Exception:
            message = response.text or response.reason_phrase or "Unknown error"
            constraints = []

        error_class = cls._get_error_class(code)
        return error_class(
            code=code,
            message=message,
            trace_id=trace_id,
            constraints=constraints,
            response=response,
            error_code=error_code,
        )

    @classmethod
    def _get_error_class(cls, code: int) -> type[APIError]:
        """Retorna a classe de erro apropriada para o código HTTP."""
        if code == 400:
            return BadRequestError
        elif code == 401:
            return UnauthorizedError
        elif code == 402:
            return PaymentRequiredError
        elif code == 404:
            return NotFoundError
        elif code == 429:
            return TooManyRequestsError
        elif 400 <= code < 500:
            return ClientError
        elif code >= 500:
            return ServerError
        return APIError

    @classmethod
    def raise_for_response(cls, response: httpx.Response) -> None:
        """Levanta exceção se a resposta contém erro.

        Args:
            response: Resposta HTTP para verificar.

        Raises:
            APIError: Se a resposta contém código de erro (>= 400).
        """
        if response.status_code >= 400:
            raise cls.from_response(response)

    def to_dict(self) -> dict[str, Any]:
        """Converte o erro para dicionário."""
        return {
            "code": self.code,
            "message": self.message,
            "trace_id": self.trace_id,
            "constraints": self.constraints,
            "error_code": self.error_code,
        }


def _validation_message(item: Any) -> str:
    """Resume um item de ``errors`` da v2 como ``campo: mensagem``."""
    if not isinstance(item, dict):
        return str(item)
    field = item.get("field") or ""
    message = item.get("message") or item.get("code") or ""
    return f"{field}: {message}" if field else str(message)


class ClientError(APIError):
    """Erro do cliente (4xx)."""


class ServerError(APIError):
    """Erro do servidor (5xx)."""


class BadRequestError(ClientError):
    """Erro 400 - Requisição inválida ou validação falhou."""


class UnauthorizedError(ClientError):
    """Erro 401 - Autenticação inválida ou ausente."""


class PaymentRequiredError(ClientError):
    """Erro 402 - Cota ou orçamento de excedente esgotado (API v2).

    O ``error_code`` diz qual: ``LIVE_QUERY_QUOTA_EXCEEDED``,
    ``CACHED_QUERY_QUOTA_EXCEEDED`` ou ``OVERAGE_BUDGET_EXCEEDED``. Não é
    cobrado e não se resolve repetindo a requisição.
    """


class NotFoundError(ClientError):
    """Erro 404 - Recurso não encontrado."""


class TooManyRequestsError(ClientError):
    """Erro 429 - Créditos insuficientes ou rate limit excedido.

    Attributes:
        required: Quantidade de créditos necessários.
        remaining: Quantidade de créditos restantes.
    """

    def __init__(
        self,
        code: int,
        message: str,
        *,
        trace_id: str | None = None,
        constraints: list[str] | None = None,
        response: httpx.Response | None = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            trace_id=trace_id,
            constraints=constraints,
            response=response,
            error_code=error_code,
        )
        self.required: int | None = None
        self.remaining: int | None = None

        if response is not None:
            self._parse_credit_headers(response)

    def _parse_credit_headers(self, response: httpx.Response) -> None:
        """Extrai informações de crédito dos headers."""
        try:
            required = response.headers.get("x-credit-required")
            remaining = response.headers.get("x-credit-remaining")
            if required:
                self.required = int(required)
            if remaining:
                self.remaining = int(remaining)
        except (ValueError, TypeError):
            pass
