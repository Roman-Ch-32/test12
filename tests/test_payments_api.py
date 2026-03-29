import os
import time
from collections import Counter
from math import comb
from uuid import uuid4

import httpx
import pytest


BASE_URL = os.getenv('PAYMENTS_API_BASE_URL', 'http://localhost:8000')
API_KEY = os.getenv('PAYMENTS_API_KEY', 'super-secret-key')
REQUEST_TIMEOUT = float(os.getenv('PAYMENTS_API_TIMEOUT', '5'))
WEBHOOK_URL = os.getenv('PAYMENTS_WEBHOOK_URL', 'http://webhook-mock:8080/webhook')
STAT_SAMPLE_SIZE = int(os.getenv('PAYMENTS_STAT_SAMPLE_SIZE', '100'))
STAT_EXPECTED_FAIL_RATE = float(os.getenv('PAYMENTS_STAT_EXPECTED_FAIL_RATE', '0.10'))
STAT_SIGNIFICANCE_LEVEL = float(os.getenv('PAYMENTS_STAT_SIGNIFICANCE_LEVEL', '0.05'))
STAT_TIMEOUT = float(os.getenv('PAYMENTS_STAT_TIMEOUT', '300'))


def _headers(idempotency_key: str | None = None) -> dict[str, str]:
    headers = {'X-API-Key': API_KEY}
    if idempotency_key is not None:
        headers['Idempotency-Key'] = idempotency_key
    return headers


def _payment_payload(webhook_url: str = WEBHOOK_URL) -> dict[str, object]:
    suffix = uuid4().hex[:8]
    return {
        'amount': '1500.00',
        'currency': 'RUB',
        'description': f'Оплата заказа #{suffix}',
        'metadata': {
            'order_id': suffix,
            'source': 'api-test',
        },
        'webhook_url': webhook_url,
    }


def _wait_for_api() -> None:
    deadline = time.monotonic() + 30
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        try:
            response = httpx.get(
                f'{BASE_URL}/health',
                timeout=REQUEST_TIMEOUT,
            )
            if response.status_code == 200:
                return
        except Exception as exc:  # pragma: no cover - diagnostic branch
            last_error = exc
        time.sleep(1)

    message = f'API is not available at {BASE_URL}'
    if last_error is not None:
        message = f'{message}: {last_error}'
    pytest.fail(message)


def _get_payment(payment_id: str) -> httpx.Response:
    return httpx.get(
        f'{BASE_URL}/api/v1/payments/{payment_id}',
        headers=_headers(),
        timeout=REQUEST_TIMEOUT,
    )


def _create_payment(
    idempotency_key: str,
    payload: dict[str, object] | None = None,
) -> httpx.Response:
    return httpx.post(
        f'{BASE_URL}/api/v1/payments',
        headers=_headers(idempotency_key),
        json=payload or _payment_payload(),
        timeout=REQUEST_TIMEOUT,
    )


def _wait_for_payment_completion(
    payment_id: str,
    timeout_seconds: float = 20,
) -> dict[str, object]:
    deadline = time.monotonic() + timeout_seconds
    last_body: dict[str, object] | None = None

    while time.monotonic() < deadline:
        response = _get_payment(payment_id)
        assert response.status_code == 200, response.text

        last_body = response.json()
        if last_body['status'] != 'pending' and last_body['processed_at'] is not None:
            return last_body
        time.sleep(1)

    pytest.fail(f'Payment {payment_id} was not processed within {timeout_seconds} seconds')


def _run_processing_batch(
    sample_size: int,
    timeout_seconds: float,
) -> tuple[list[dict[str, object]], Counter[str]]:
    payment_ids: list[str] = []

    for _ in range(sample_size):
        response = _create_payment(f'batch-{uuid4()}')
        assert response.status_code == 202, response.text
        payment_ids.append(response.json()['payment_id'])

    deadline = time.monotonic() + timeout_seconds
    pending_payment_ids = set(payment_ids)
    completed_payments: dict[str, dict[str, object]] = {}

    while pending_payment_ids and time.monotonic() < deadline:
        for payment_id in list(pending_payment_ids):
            response = _get_payment(payment_id)
            assert response.status_code == 200, response.text

            payment = response.json()
            if payment['status'] == 'pending' or payment['processed_at'] is None:
                continue

            completed_payments[payment_id] = payment
            pending_payment_ids.remove(payment_id)
        if pending_payment_ids:
            time.sleep(1)

    if pending_payment_ids:
        pytest.fail(
            f'Batch did not finish in time. Pending payments: {len(pending_payment_ids)} '
            f'of {sample_size}',
        )

    completed_list = [completed_payments[payment_id] for payment_id in payment_ids]
    status_counts: Counter[str] = Counter(payment['status'] for payment in completed_list)
    return completed_list, status_counts


def _binomial_probability(successes: int, trials: int, success_rate: float) -> float:
    return (
        comb(trials, successes)
        * (success_rate**successes)
        * ((1 - success_rate) ** (trials - successes))
    )


def _binomial_test_two_sided(successes: int, trials: int, success_rate: float) -> float:
    observed_probability = _binomial_probability(successes, trials, success_rate)
    p_value = 0.0

    for current_successes in range(trials + 1):
        current_probability = _binomial_probability(current_successes, trials, success_rate)
        if current_probability <= observed_probability + 1e-15:
            p_value += current_probability

    return min(p_value, 1.0)


@pytest.fixture(scope='session', autouse=True)
def ensure_api_ready() -> None:
    _wait_for_api()


def test_create_payment_returns_accepted_contract() -> None:
    response = _create_payment(f'create-contract-{uuid4()}')

    assert response.status_code == 202, response.text
    body = response.json()

    assert set(body) == {'payment_id', 'status', 'created_at'}
    assert body['status'] == 'pending'
    assert body['payment_id']
    assert body['created_at']


def test_create_payment_is_idempotent() -> None:
    idempotency_key = f'idempotency-{uuid4()}'
    payload = _payment_payload()

    first_response = _create_payment(idempotency_key, payload=payload)
    second_response = _create_payment(idempotency_key, payload=payload)

    assert first_response.status_code == 202, first_response.text
    assert second_response.status_code == 202, second_response.text
    assert first_response.json() == second_response.json()


def test_get_payment_returns_payment_details() -> None:
    create_response = _create_payment(f'get-payment-{uuid4()}')

    assert create_response.status_code == 202, create_response.text
    payment_id = create_response.json()['payment_id']

    response = _get_payment(payment_id)

    assert response.status_code == 200, response.text
    body = response.json()

    assert body['id'] == payment_id
    assert body['amount'] == '1500.00'
    assert body['currency'] == 'RUB'
    assert body['description'].startswith('Оплата заказа #')
    assert body['metadata']['source'] == 'api-test'
    assert body['status'] in {'pending', 'succeeded', 'failed'}
    assert body['created_at']
    assert 'processed_at' in body
    assert 'webhook_delivered_at' in body


def test_payment_is_processed_asynchronously() -> None:
    create_response = _create_payment(f'async-processing-{uuid4()}')

    assert create_response.status_code == 202, create_response.text
    payment_id = create_response.json()['payment_id']

    last_body = _wait_for_payment_completion(payment_id, timeout_seconds=20)
    assert last_body['status'] in {'succeeded', 'failed'}
    assert last_body['processed_at'] is not None


@pytest.mark.statistical
def test_payment_failure_rate_matches_gateway_distribution() -> None:
    _, status_counts = _run_processing_batch(
        sample_size=STAT_SAMPLE_SIZE,
        timeout_seconds=STAT_TIMEOUT,
    )

    failed_count = status_counts['failed']
    failure_rate = failed_count / STAT_SAMPLE_SIZE
    p_value = _binomial_test_two_sided(
        successes=failed_count,
        trials=STAT_SAMPLE_SIZE,
        success_rate=STAT_EXPECTED_FAIL_RATE,
    )
    print(
        'batch_stats:',
        {
            'sample_size': STAT_SAMPLE_SIZE,
            'failed': failed_count,
            'succeeded': status_counts['succeeded'],
            'failure_rate': round(failure_rate, 4),
            'expected_failure_rate': STAT_EXPECTED_FAIL_RATE,
            'p_value': round(p_value, 6),
        },
    )

    assert p_value >= STAT_SIGNIFICANCE_LEVEL, (
        f'Observed failure rate {failure_rate:.2%} is statistically inconsistent '
        f'with the expected {STAT_EXPECTED_FAIL_RATE:.2%} '
        f'(p-value={p_value:.6f}, alpha={STAT_SIGNIFICANCE_LEVEL:.2f}). '
        f'Counts: {dict(status_counts)}, sample size: {STAT_SAMPLE_SIZE}'
    )


def test_create_payment_requires_idempotency_key() -> None:
    response = httpx.post(
        f'{BASE_URL}/api/v1/payments',
        headers=_headers(),
        json=_payment_payload(),
        timeout=REQUEST_TIMEOUT,
    )

    assert response.status_code == 422, response.text


def test_api_key_is_required() -> None:
    response = httpx.get(
        f'{BASE_URL}/api/v1/payments/{uuid4()}',
        timeout=REQUEST_TIMEOUT,
    )

    assert response.status_code == 401, response.text
    assert response.json() == {'detail': 'Неверный API ключ'}
