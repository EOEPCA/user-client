"""STAC transaction writes and HTTP error mapping."""

from __future__ import annotations

from typing import Any

import httpx
from eoapi_client import TransactionError, Transactions

from eoepca_client.config import PlatformConfig
from eoepca_client.models import StacItemRef


class EoepcaError(Exception):
    exit_code: int = 1

    def __init__(self, message: str) -> None:
        super().__init__(message)


class AuthError(EoepcaError):
    exit_code = 2


class ForbiddenError(EoepcaError):
    exit_code = 3


class NotFoundError(EoepcaError):
    exit_code = 4


class ServerError(EoepcaError):
    exit_code = 5


def http_error(status: int, message: str) -> EoepcaError:
    if status == 401:
        return AuthError(message)
    if status == 403:
        return ForbiddenError(message)
    if status == 404:
        return NotFoundError(message)
    if status >= 500:
        return ServerError(message)
    return EoepcaError(message)


def get_json(url: str, *, headers: dict[str, str], timeout: float = 30.0) -> Any:
    response = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
    if not response.is_success:
        raise http_error(response.status_code, response.text or f"GET {url} failed")
    return response.json()


class StacTx:
    """STAC item writes, delegating to eoapi_client.Transactions."""

    def __init__(self, profile: PlatformConfig, *, bearer: str | None = None) -> None:
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
        self._tx = Transactions(profile.stac_url, headers=headers)

    def add_item(self, collection: str, path_or_url: str) -> StacItemRef:
        try:
            created = self._tx.add_item(collection, path_or_url)
        except TransactionError as exc:
            raise http_error(exc.status_code or 500, str(exc)) from exc
        return StacItemRef.from_stac_dict(created)

    def delete_item(self, collection: str, item_id: str) -> None:
        try:
            self._tx.delete_item(collection, item_id)
        except TransactionError as exc:
            raise http_error(exc.status_code or 500, str(exc)) from exc
