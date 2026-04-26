"""REST client helpers for Payfirma customer-service."""

from __future__ import annotations

import time
from typing import Any

import requests
from hotglue_etl_exceptions import InvalidCredentialsError, InvalidPayloadError
from hotglue_singer_sdk.exceptions import FatalAPIError, RetriableAPIError
from hotglue_singer_sdk.target_sdk.client import HotglueSink

from target_kort.auth import PayfirmaAuthenticator
from target_kort.urls import resolve_env_url

DEFAULT_API_BASE_URL = "https://apigateway.payfirma.com/customer-service"


class KortSink(HotglueSink):
    """Base sink for Payfirma customer-service writes."""

    endpoint = ""

    @property
    def authenticator(self) -> PayfirmaAuthenticator:
        if getattr(self, "_authenticator", None) is None:
            self._authenticator = PayfirmaAuthenticator(self)
        return self._authenticator

    @property
    def url_base(self) -> str:
        base_url = self.config.get("api_base_url", DEFAULT_API_BASE_URL)
        return resolve_env_url(base_url, bool(self.config.get("isSandbox", False)))

    @property
    def http_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.authenticator.ensure_access_token()}",
        }
        if "user_agent" in self.config:
            headers["User-Agent"] = self.config["user_agent"]
        return headers

    def current_time_seconds(self) -> int:
        return int(time.time())

    def url(self, endpoint: str | None = None) -> str:
        path = self.endpoint if endpoint is None else endpoint
        return f"{self.url_base.rstrip('/')}/{path.lstrip('/')}"

    def request_api(
        self,
        http_method: str,
        endpoint: str | None = None,
        params: dict[str, Any] | None = None,
        request_data: dict[str, Any] | None = None,
        headers: dict[str, Any] | None = None,
    ) -> requests.Response:
        request_headers = self.http_headers
        if headers:
            request_headers.update(headers)
        response = requests.request(
            method=http_method,
            url=self.url(endpoint),
            params=params,
            headers=request_headers,
            json=request_data,
            timeout=30,
        )
        self.validate_response(response)
        return response

    def validate_response(self, response: requests.Response) -> None:
        """Map responses to customer-friendly error classes."""
        if response.status_code in getattr(self, "extra_retry_statuses", ()) or 500 <= response.status_code < 600:
            raise RetriableAPIError(self.response_error_message(response))
        if response.status_code in (401, 403):
            raise InvalidCredentialsError(
                f"Invalid credentials for Payfirma customer-service: {response.text}"
            )
        if response.status_code in (400, 404, 409, 422):
            raise InvalidPayloadError(
                f"Invalid payload for Payfirma customer-service: {response.text}"
            )
        if 400 <= response.status_code < 500:
            raise FatalAPIError(self.response_error_message(response))

    def response_error_message(self, response: requests.Response) -> str:
        """Build a consistent HTTP error message."""
        error_type = "Client" if 400 <= response.status_code < 500 else "Server"
        return (
            f"{response.status_code} {error_type} Error for path '{self.endpoint}'. "
            f"Response: {response.text}"
        )

    @staticmethod
    def parse_entities(body: Any) -> list[dict[str, Any]]:
        """Handle both documented and fallback list/object response shapes."""
        if isinstance(body, list):
            return [item for item in body if isinstance(item, dict)]
        if not isinstance(body, dict):
            return []
        entities = body.get("entities")
        if isinstance(entities, list):
            return [item for item in entities if isinstance(item, dict)]
        for key in ("result", "data", "customers"):
            value = body.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        if any(key in body for key in ("lookup_id", "email_address", "id")):
            return [body]
        return []

    @staticmethod
    def next_cursor(body: Any) -> str | None:
        """Extract cursor from `paging.cursors.after` or fallback `after`."""
        if not isinstance(body, dict):
            return None
        paging = body.get("paging")
        if isinstance(paging, dict):
            cursors = paging.get("cursors")
            if isinstance(cursors, dict) and cursors.get("after"):
                return str(cursors["after"])
            cursor = paging.get("cursor")
            if isinstance(cursor, dict) and cursor.get("after"):
                return str(cursor["after"])
        after = body.get("after")
        return str(after) if after else None

    def find_existing_lookup_id(self, email_address: str) -> str | None:
        """Find first customer lookup_id by email with cursor pagination."""
        after: str | None = None
        page_size = int(self.config.get("page_size", 200))
        target_email = email_address.strip().lower()
        while True:
            params: dict[str, Any] = {"email_address": target_email, "limit": page_size}
            if after:
                params["after"] = after

            response = self.request_api("GET", endpoint="/customer", params=params)
            body = response.json()
            entities = self.parse_entities(body)
            if len(entities) > 1:
                self.logger.warning(
                    "Multiple customers found for email %s; using first deterministic match.",
                    email_address,
                )
            for entity in entities:
                entity_email = str(
                    entity.get("email") or entity.get("email_address") or ""
                ).strip().lower()
                if entity_email != target_email:
                    continue
                lookup_id = entity.get("lookup_id") or entity.get("id")
                if lookup_id is not None:
                    return str(lookup_id)

            after = self.next_cursor(body)
            if not after:
                return None

