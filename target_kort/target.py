"""Target class for Payfirma KORT customers."""

from __future__ import annotations

from hotglue_singer_sdk import typing as th
from hotglue_singer_sdk.target_sdk.target import TargetHotglue

from target_kort.sinks import KortCustomersSink


class TargetKort(TargetHotglue):
    """Singer target that writes customer records to Payfirma KORT."""

    name = "target-kort"
    SINK_TYPES = [KortCustomersSink]
    MAX_PARALLELISM = 1

    config_jsonschema = th.PropertiesList(
        th.Property("client_id", th.StringType, required=True),
        th.Property("client_secret", th.StringType, required=True),
        th.Property("isSandbox", th.BooleanType, required=False, default=False),
        th.Property(
            "api_base_url",
            th.StringType,
            required=False,
            default="https://apigateway.payfirma.com/customer-service",
        ),
        th.Property(
            "auth_endpoint",
            th.StringType,
            required=False,
            default="https://auth.payfirma.com/oauth/token",
        ),
        th.Property("page_size", th.IntegerType, required=False, default=200),
        th.Property("access_token", th.StringType, required=False),
        th.Property("expires_in", th.IntegerType, required=False),
        th.Property("user_agent", th.StringType, required=False),
    ).to_dict()


if __name__ == "__main__":
    TargetKort.cli()

