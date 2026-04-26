# target-kort

`target-kort` is a Singer target that writes `customers` records to Payfirma KORT
Customer API (`/customer`) using Hotglue Singer SDK patterns.

## Scope

- Writes only the `customers` stream.
- Uses OAuth client credentials to authenticate against Payfirma.
- Uses sandbox host rewriting when `isSandbox=true`.
- Performs idempotent upsert-by-email:
  - lookup existing customer by `email_address`
  - `PUT /customer/{lookup_id}` if found
  - `POST /customer` if not found

## Configuration

Required:

- `client_id`
- `client_secret`

Optional:

- `isSandbox` (default: `false`)
- `api_base_url` (default: `https://apigateway.payfirma.com/customer-service`)
- `auth_endpoint` (default: `https://auth.payfirma.com/oauth/token`)
- `page_size` (default: `200`)
- `access_token`
- `expires_in`
- `user_agent`

Example:

```json
{
  "client_id": "YOUR_CLIENT_ID",
  "client_secret": "YOUR_CLIENT_SECRET",
  "isSandbox": true,
  "api_base_url": "https://apigateway.payfirma.com/customer-service",
  "auth_endpoint": "https://auth.payfirma.com/oauth/token",
  "page_size": 200
}
```

## Input mapping (`customers`)

Input requires `email`.

Supported fields:

- `email` -> `email_address`
- `first_name`
- `last_name`
- `company`
- `bcc_emails`
- `telephone`
- `address1`
- `address2`
- `city`
- `province`
- `country`
- `postal_code`
- `custom_id`

Unknown fields are dropped.

## Run locally

```bash
poetry install
poetry run pytest
poetry run target-kort --about
```

