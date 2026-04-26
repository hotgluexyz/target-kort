"""OAuth authentication for Payfirma KORT APIs."""

from __future__ import annotations

import json
from typing import Any

import requests
from hotglue_etl_exceptions import InvalidCredentialsError
from hotglue_singer_sdk.exceptions import RetriableAPIError

from target_kort.urls import resolve_env_url


class PayfirmaAuthenticator:
    """Small OAuth helper for client-credentials token refresh."""

    def __init__(self, sink) -> None:
        self._sink = sink

    @property
    def config(self) -> dict[str, Any]:
        return self._sink.config

    @property
    def auth_endpoint(self) -> str:
        base_auth_endpoint = self.config.get(
            "auth_endpoint",
            "https://auth.payfirma.com/oauth/token",
        )
        return resolve_env_url(
            base_auth_endpoint,
            bool(self.config.get("isSandbox", False)),
        )

    def ensure_access_token(self) -> str:
        """Return a fresh token, refreshing only when needed."""
        token = self.config.get("access_token")
        expires_in = self.config.get("expires_in")
        if token and expires_in:
            try:
                if int(expires_in) > self._sink.current_time_seconds() + 30:
                    return token
            except (TypeError, ValueError):
                pass

        self.refresh_access_token()
        return str(self.config["access_token"])

    def refresh_access_token(self) -> None:
        """Refresh OAuth token and persist it to config if possible."""
        request_time = self._sink.current_time_seconds()
        token_response = requests.post(
            self.auth_endpoint,
            params={
                "grant_type": "client_credentials",
                "client_id": self.config["client_id"],
                "client_secret": self.config["client_secret"],
            },
            data={},
            auth=(self.config["client_id"], self.config["client_secret"]),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )

        if 400 <= token_response.status_code < 500:
            raise InvalidCredentialsError(
                f"Invalid credentials for Payfirma auth [{token_response.status_code}]: "
                f"{token_response.text}"
            )
        if token_response.status_code >= 500:
            raise RetriableAPIError(
                f"Payfirma auth temporary failure [{token_response.status_code}]: "
                f"{token_response.text}"
            )

        try:
            token_response.raise_for_status()
            token_json = token_response.json()
        except requests.JSONDecodeError as exc:
            raise RetriableAPIError("Payfirma auth returned non-JSON response.") from exc
        except requests.HTTPError as exc:
            raise RetriableAPIError(
                f"Payfirma auth request failed: {token_response.text}"
            ) from exc

        expires_in = token_json.get("expires_in")
        expires_at = (
            None if expires_in is None else int(expires_in) + int(request_time)
        )
        self.config["access_token"] = token_json["access_token"]
        self.config["expires_in"] = expires_at
        self._persist_target_config()

    def _persist_target_config(self) -> None:
        target = getattr(self._sink, "_target", None)
        target_config = getattr(target, "_config", None)
        if isinstance(target_config, dict):
            target_config["access_token"] = self.config.get("access_token")
            target_config["expires_in"] = self.config.get("expires_in")
        config_file = getattr(target, "config_file", None)
        if config_file is None:
            return
        config_to_write = target_config if isinstance(target_config, dict) else self.config
        with open(config_file, "w", encoding="utf-8") as outfile:
            json.dump(config_to_write, outfile, indent=4)

