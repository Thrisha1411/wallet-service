"""A small SQLite-backed wallet API."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as APIPath
from pydantic import BaseModel, Field


MAX_SUPPORTED_VALUE = 9_223_372_036_854_775_807

PositiveAmount = Annotated[int, Field(strict=True, gt=0, le=MAX_SUPPORTED_VALUE)]
AccountId = Annotated[int, Field(strict=True, gt=0, le=MAX_SUPPORTED_VALUE)]


class AmountRequest(BaseModel):
    amount: PositiveAmount


class TransferRequest(AmountRequest):
    sender_id: AccountId
    recipient_id: AccountId


def create_app(database_path: str | Path = "wallet.db") -> FastAPI:
    """Create the API and initialize its database."""
    database_path = str(database_path)

    def connect() -> sqlite3.Connection:
        connection = sqlite3.connect(database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    with closing(connect()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT
                    CHECK (id BETWEEN 1 AND 9223372036854775807),
                balance INTEGER NOT NULL DEFAULT 0
                    CHECK (
                        typeof(balance) = 'integer'
                        AND balance BETWEEN 0 AND 9223372036854775807
                    )
            )
            """
        )
        connection.commit()

    app = FastAPI(title="Wallet Service")

    @app.post("/accounts", status_code=201)
    def create_account() -> dict[str, int]:
        with closing(connect()) as connection:
            cursor = connection.execute("INSERT INTO accounts DEFAULT VALUES")
            connection.commit()
            return {"account_id": cursor.lastrowid}

    @app.post("/accounts/{account_id}/deposit")
    def deposit(
        account_id: Annotated[int, APIPath(ge=1, le=MAX_SUPPORTED_VALUE)],
        request: AmountRequest,
    ) -> dict[str, int]:
        with closing(connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute(
                "SELECT id FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            if account is None:
                connection.rollback()
                raise HTTPException(status_code=404, detail="Account not found")

            current_balance = connection.execute(
                "SELECT balance FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()["balance"]
            if request.amount > MAX_SUPPORTED_VALUE - current_balance:
                connection.rollback()
                raise HTTPException(status_code=400, detail="Balance limit exceeded")

            connection.execute(
                "UPDATE accounts SET balance = balance + ? WHERE id = ?",
                (request.amount, account_id),
            )
            connection.commit()
            balance = connection.execute(
                "SELECT balance FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()["balance"]
            return {"account_id": account_id, "balance": balance}

    @app.post("/transfers")
    def transfer(request: TransferRequest) -> dict[str, int | str]:
        if request.sender_id == request.recipient_id:
            raise HTTPException(
                status_code=400, detail="Sender and recipient must be different"
            )

        with closing(connect()) as connection:
            # Acquire SQLite's write lock before reading balances. This makes the
            # balance check and both updates one serialized transaction.
            connection.execute("BEGIN IMMEDIATE")
            sender = connection.execute(
                "SELECT balance FROM accounts WHERE id = ?", (request.sender_id,)
            ).fetchone()
            recipient = connection.execute(
                "SELECT balance FROM accounts WHERE id = ?", (request.recipient_id,)
            ).fetchone()

            if sender is None or recipient is None:
                connection.rollback()
                missing = "Sender" if sender is None else "Recipient"
                raise HTTPException(status_code=404, detail=f"{missing} account not found")
            if sender["balance"] < request.amount:
                connection.rollback()
                raise HTTPException(status_code=400, detail="Insufficient funds")
            if request.amount > MAX_SUPPORTED_VALUE - recipient["balance"]:
                connection.rollback()
                raise HTTPException(status_code=400, detail="Balance limit exceeded")

            connection.execute(
                "UPDATE accounts SET balance = balance - ? WHERE id = ?",
                (request.amount, request.sender_id),
            )
            connection.execute(
                "UPDATE accounts SET balance = balance + ? WHERE id = ?",
                (request.amount, request.recipient_id),
            )
            connection.commit()
            return {"status": "transferred", "amount": request.amount}

    @app.get("/accounts/{account_id}/balance")
    def get_balance(
        account_id: Annotated[int, APIPath(ge=1, le=MAX_SUPPORTED_VALUE)],
    ) -> dict[str, int]:
        with closing(connect()) as connection:
            account = connection.execute(
                "SELECT balance FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            if account is None:
                raise HTTPException(status_code=404, detail="Account not found")
            return {"account_id": account_id, "balance": account["balance"]}

    return app


app = create_app()
