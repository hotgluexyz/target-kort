"""Sink definitions for target-kort."""

from __future__ import annotations

from typing import Any

from hotglue_etl_exceptions import InvalidPayloadError

from target_kort.client import KortSink


class KortCustomersSink(KortSink):
    """Write `customers` stream records to Payfirma `/customer`."""

    name = "customers"
    endpoint = "/customer"

    _FIELD_MAPPING = {
        "first_name": "first_name",
        "last_name": "last_name",
        "company": "company",
        "bcc_emails": "bcc_emails",
        "telephone": "telephone",
        "address1": "address1",
        "address2": "address2",
        "city": "city",
        "province": "province",
        "country": "country",
        "postal_code": "postal_code",
        "custom_id": "custom_id",
    }

    def preprocess_record(self, record: dict[str, Any], context: dict | None) -> dict[str, Any]:
        """Validate and shape customer payload before write."""
        email = record.get("email")
        if not email:
            raise InvalidPayloadError(
                "Invalid payload: customers record must include non-empty `email`."
            )

        payload: dict[str, Any] = {"email": str(email).strip()}
        for source_key, target_key in self._FIELD_MAPPING.items():
            value = record.get(source_key)
            if value not in (None, ""):
                if source_key == "bcc_emails":
                    value = self._normalize_bcc_emails(value)
                payload[target_key] = value
        return payload

    @staticmethod
    def _normalize_bcc_emails(value: Any) -> str:
        """Normalize bcc_emails to API-expected comma-separated string."""
        if isinstance(value, list):
            return ",".join(str(email).strip() for email in value if str(email).strip())
        return str(value).strip()

    def upsert_record(
        self,
        record: dict[str, Any],
        context: dict | None,
    ) -> tuple[str, bool, dict[str, Any]]:
        """Upsert a customer by email (PUT when found, otherwise POST)."""
        lookup_email = record.get("email") or record.get("email_address")
        lookup_id = self.find_existing_lookup_id(str(lookup_email))
        if lookup_id:
            response = self.request_api(
                "PUT",
                endpoint=f"{self.endpoint}/{lookup_id}",
                request_data=record,
            )
            is_updated = True
        else:
            try:
                response = self.request_api("POST", endpoint=self.endpoint, request_data=record)
                is_updated = False
            except InvalidPayloadError as exc:
                # Handle race/stale lookup where customer exists by email but lookup missed it.
                if "already exists with the email address" not in str(exc):
                    raise
                lookup_id = self.find_existing_lookup_id(str(lookup_email))
                if not lookup_id:
                    raise
                response = self.request_api(
                    "PUT",
                    endpoint=f"{self.endpoint}/{lookup_id}",
                    request_data=record,
                )
                is_updated = True

        body = response.json() if response.text else {}
        returned_lookup_id = body.get("lookup_id") or body.get("id") or lookup_id
        state_updates: dict[str, Any] = {
            "success": True,
            "is_updated": is_updated,
        }
        if returned_lookup_id is not None:
            state_updates["lookup_id"] = str(returned_lookup_id)
            state_updates["id"] = str(returned_lookup_id)
        return str(returned_lookup_id or ""), True, state_updates

