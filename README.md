# Wallet Service API

A small FastAPI wallet service backed by SQLite. All money amounts are integer
paise (for example, `1500` represents ₹15.00).

## Run

Install dependencies and start the API:

```bash
python -m pip install -r requirements.txt
uvicorn app:app --reload
```

SQLite creates `wallet.db` in the current directory when the app starts.

## Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/accounts` | Create an account |
| `POST` | `/accounts/{account_id}/deposit` | Deposit paise |
| `POST` | `/transfers` | Transfer paise between accounts |
| `GET` | `/accounts/{account_id}/balance` | Read an account balance |

Deposit body: `{"amount": 1500}`

Transfer body: `{"sender_id": 1, "recipient_id": 2, "amount": 500}`

Amounts must be positive integers. Transfers to the same account, transfers
from or to missing accounts, and transfers with insufficient funds are rejected.
Transfers use `BEGIN IMMEDIATE` so SQLite serializes competing writes before
balances are checked. Both balance changes commit together, or neither does.

## Tests

Run `pytest`. Tests cover a successful transfer, insufficient funds, invalid
amounts, same-account transfers, and missing accounts.
