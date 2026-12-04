from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app import MAX_SUPPORTED_VALUE, create_app


def make_client(tmp_path):
    return TestClient(create_app(tmp_path / "test_wallet.db"))


def create_account(client):
    response = client.post("/accounts")
    assert response.status_code == 201
    return response.json()["account_id"]


def balance(client, account_id):
    response = client.get(f"/accounts/{account_id}/balance")
    assert response.status_code == 200
    return response.json()["balance"]


def test_successful_transfer_updates_both_balances(tmp_path):
    client = make_client(tmp_path)
    sender_id = create_account(client)
    recipient_id = create_account(client)

    assert client.post(
        f"/accounts/{sender_id}/deposit", json={"amount": 5000}
    ).status_code == 200
    response = client.post(
        "/transfers",
        json={"sender_id": sender_id, "recipient_id": recipient_id, "amount": 1750},
    )

    assert response.status_code == 200
    assert balance(client, sender_id) == 3250
    assert balance(client, recipient_id) == 1750


def test_insufficient_funds_rejects_transfer_without_changing_balances(tmp_path):
    client = make_client(tmp_path)
    sender_id = create_account(client)
    recipient_id = create_account(client)
    client.post(f"/accounts/{sender_id}/deposit", json={"amount": 1000})

    response = client.post(
        "/transfers",
        json={"sender_id": sender_id, "recipient_id": recipient_id, "amount": 1001},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Insufficient funds"
    assert balance(client, sender_id) == 1000
    assert balance(client, recipient_id) == 0


def test_deposit_and_transfer_require_positive_amounts(tmp_path):
    client = make_client(tmp_path)
    first_id = create_account(client)
    second_id = create_account(client)

    for amount in (0, -1):
        assert client.post(
            f"/accounts/{first_id}/deposit", json={"amount": amount}
        ).status_code == 422
        assert client.post(
            "/transfers",
            json={"sender_id": first_id, "recipient_id": second_id, "amount": amount},
        ).status_code == 422

    assert balance(client, first_id) == 0
    assert balance(client, second_id) == 0


def test_transfer_rejects_same_account_and_missing_accounts_without_changes(tmp_path):
    client = make_client(tmp_path)
    account_id = create_account(client)
    other_id = create_account(client)
    client.post(f"/accounts/{account_id}/deposit", json={"amount": 500})

    same_account = client.post(
        "/transfers",
        json={"sender_id": account_id, "recipient_id": account_id, "amount": 100},
    )
    missing_sender = client.post(
        "/transfers",
        json={"sender_id": 9999, "recipient_id": other_id, "amount": 100},
    )
    missing_recipient = client.post(
        "/transfers",
        json={"sender_id": account_id, "recipient_id": 9999, "amount": 100},
    )

    assert same_account.status_code == 400
    assert missing_sender.status_code == 404
    assert missing_recipient.status_code == 404
    assert balance(client, account_id) == 500
    assert balance(client, other_id) == 0


def test_oversized_deposit_and_balance_overflow_are_rejected(tmp_path):
    client = make_client(tmp_path)
    account_id = create_account(client)

    oversized = client.post(
        f"/accounts/{account_id}/deposit",
        json={"amount": MAX_SUPPORTED_VALUE + 1},
    )
    assert oversized.status_code == 422
    assert client.post(
        f"/accounts/{account_id}/deposit",
        json={"amount": MAX_SUPPORTED_VALUE},
    ).status_code == 200

    overflow = client.post(
        f"/accounts/{account_id}/deposit", json={"amount": 1}
    )
    assert overflow.status_code == 400
    assert overflow.json()["detail"] == "Balance limit exceeded"
    assert balance(client, account_id) == MAX_SUPPORTED_VALUE


def test_transfer_overflow_leaves_both_balances_unchanged(tmp_path):
    client = make_client(tmp_path)
    sender_id = create_account(client)
    recipient_id = create_account(client)
    assert client.post(
        f"/accounts/{sender_id}/deposit", json={"amount": 100}
    ).status_code == 200
    assert client.post(
        f"/accounts/{recipient_id}/deposit",
        json={"amount": MAX_SUPPORTED_VALUE},
    ).status_code == 200

    response = client.post(
        "/transfers",
        json={"sender_id": sender_id, "recipient_id": recipient_id, "amount": 1},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Balance limit exceeded"
    assert balance(client, sender_id) == 100
    assert balance(client, recipient_id) == MAX_SUPPORTED_VALUE


def test_transfer_rejects_non_integer_and_oversized_account_ids(tmp_path):
    client = make_client(tmp_path)
    first_id = create_account(client)
    second_id = create_account(client)

    for field in ("sender_id", "recipient_id"):
        for invalid_id in (True, 1.0, str(first_id), MAX_SUPPORTED_VALUE + 1):
            payload = {
                "sender_id": first_id,
                "recipient_id": second_id,
                "amount": 1,
            }
            payload[field] = invalid_id
            response = client.post("/transfers", json=payload)
            assert response.status_code == 422

    oversized_amount = client.post(
        "/transfers",
        json={
            "sender_id": first_id,
            "recipient_id": second_id,
            "amount": MAX_SUPPORTED_VALUE + 1,
        },
    )
    assert oversized_amount.status_code == 422

    invalid_path_id = client.get(f"/accounts/{MAX_SUPPORTED_VALUE + 1}/balance")
    assert invalid_path_id.status_code == 422
    invalid_deposit_path_id = client.post(
        f"/accounts/{MAX_SUPPORTED_VALUE + 1}/deposit", json={"amount": 1}
    )
    assert invalid_deposit_path_id.status_code == 422
    assert balance(client, first_id) == 0
    assert balance(client, second_id) == 0


def test_concurrent_transfers_cannot_overdraw_sender(tmp_path):
    database_path = tmp_path / "concurrent_wallet.db"
    setup_client = TestClient(create_app(database_path))
    sender_id = create_account(setup_client)
    recipient_ids = [create_account(setup_client), create_account(setup_client)]
    assert setup_client.post(
        f"/accounts/{sender_id}/deposit", json={"amount": 1000}
    ).status_code == 200

    clients = [TestClient(create_app(database_path)) for _ in recipient_ids]

    def send_transfer(index):
        return clients[index].post(
            "/transfers",
            json={
                "sender_id": sender_id,
                "recipient_id": recipient_ids[index],
                "amount": 700,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(send_transfer, range(2)))

    assert sorted(response.status_code for response in responses) == [200, 400]
    recipient_total = sum(
        balance(setup_client, account_id) for account_id in recipient_ids
    )
    assert balance(setup_client, sender_id) == 300
    assert recipient_total == 700
