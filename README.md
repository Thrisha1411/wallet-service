# Wallet Service API

A small wallet service built using **FastAPI and SQLite**. It supports account creation, deposits, balance checks, and transfers between accounts.

All monetary amounts are stored as integer paise to avoid floating-point precision issues. For example, `1500` represents ₹15.00.

## Technology Stack

- Python
- FastAPI
- SQLite
- Pytest

## Running the Application

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Start the API:

```bash
python -m uvicorn app:app --reload
```

SQLite creates `wallet.db` in the current directory when the application starts.

Open the interactive API documentation:

`http://127.0.0.1:8000/docs`

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/accounts` | Create an account |
| POST | `/accounts/{account_id}/deposit` | Deposit paise |
| POST | `/transfers` | Transfer paise between accounts |
| GET | `/accounts/{account_id}/balance` | Read an account balance |

### Example Requests

Deposit:

```json
{
  "amount": 1500
}
```

Transfer:

```json
{
  "sender_id": 1,
  "recipient_id": 2,
  "amount": 500
}
```

Amounts must be positive integers. Transfers involving missing accounts, insufficient funds, or the same sender and recipient are rejected.

Transfers use SQLite's `BEGIN IMMEDIATE` transaction to serialize competing writes before checking balances. Both balance changes are committed together, or neither is applied.

## Running Tests

Run the automated test suite:

```bash
python -m pytest -v
```

Tests cover successful transfers, insufficient funds, invalid amounts, same-account transfers, and missing accounts.

## Future Improvements

- Implement idempotency keys to prevent duplicate transactions.
- Add concurrency tests for simultaneous transfers.
- Introduce authentication and transaction history.
