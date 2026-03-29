import os
import time
from urllib.parse import quote
from uuid import uuid4

import httpx
import pytest


API_BASE_URL = os.getenv('PAYMENTS_API_BASE_URL', 'http://localhost:8000')
API_KEY = os.getenv('PAYMENTS_API_KEY', 'super-secret-key')
REQUEST_TIMEOUT = float(os.getenv('PAYMENTS_API_TIMEOUT', '5'))

WEBHOOK_MOCK_BASE_URL = os.getenv('PAYMENTS_WEBHOOK_MOCK_BASE_URL', 'http://localhost:8010')
WEBHOOK_INTERNAL_URL = os.getenv(
    'PAYMENTS_WEBHOOK_INTERNAL_URL',
    'http://webhook-mock:8080/webhook',
)

RABBITMQ_MANAGEMENT_URL = os.getenv(
    'PAYMENTS_RABBITMQ_MANAGEMENT_URL',
    'http://localhost:15672',
)
RABBITMQ_MANAGEMENT_USER = os.getenv('PAYMENTS_RABBITMQ_MANAGEMENT_USER', 'guest')
RABBITMQ_MANAGEMENT_PASSWORD = os.getenv('PAYMENTS_RABBITMQ_MANAGEMENT_PASSWORD', 'guest')
RABBITMQ_VHOST = os.getenv('PAYMENTS_RABBITMQ_VHOST', '/')


def _wait_for_url(url: str, service_name: str) -> None:
    deadline = time.monotonic() + 30
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        try:
            response = httpx.get(url, timeout=REQUEST_TIMEOUT)
            if response.status_code == 200:
                return
        except Exception as exc:  # pragma: no cover - diagnostic branch
            last_error = exc
        time.sleep(1)

    message = f'{service_name} is not available at {url}'
    if last_error is not None:
        message = f'{message}: {last_error}'
    pytest.fail(message)


def _headers(idempotency_key: str) -> dict[str, str]:
    return {
        'X-API-Key': API_KEY,
        'Idempotency-Key': idempotency_key,
    }


def _create_payment() -> str:
    payload = {
        'amount': '1500.00',
        'currency': 'RUB',
        'description': f'Webhook check #{uuid4().hex[:8]}',
        'metadata': {
            'source': 'webhook-e2e',
            'case_id': uuid4().hex[:12],
        },
        'webhook_url': WEBHOOK_INTERNAL_URL,
    }
    response = httpx.post(
        f'{API_BASE_URL}/api/v1/payments',
        headers=_headers(f'webhook-{uuid4()}'),
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    assert response.status_code == 202, response.text
    return response.json()['payment_id']


def _get_payment(payment_id: str) -> dict[str, object]:
    response = httpx.get(
        f'{API_BASE_URL}/api/v1/payments/{payment_id}',
        headers={'X-API-Key': API_KEY},
        timeout=REQUEST_TIMEOUT,
    )
    assert response.status_code == 200, response.text
    return response.json()


def _reset_webhook_mock() -> None:
    response = httpx.delete(
        f'{WEBHOOK_MOCK_BASE_URL}/events',
        timeout=REQUEST_TIMEOUT,
    )
    assert response.status_code == 200, response.text


def _configure_webhook_mock(
    *,
    failures_remaining: int,
    status_code: int = 500,
    delay_seconds: float = 0,
) -> None:
    response = httpx.post(
        f'{WEBHOOK_MOCK_BASE_URL}/control',
        json={
            'failures_remaining': failures_remaining,
            'status_code': status_code,
            'delay_seconds': delay_seconds,
        },
        timeout=REQUEST_TIMEOUT,
    )
    assert response.status_code == 200, response.text


def _get_webhook_events(payment_id: str) -> list[dict[str, object]]:
    response = httpx.get(
        f'{WEBHOOK_MOCK_BASE_URL}/events',
        params={'payment_id': payment_id},
        timeout=REQUEST_TIMEOUT,
    )
    assert response.status_code == 200, response.text
    return response.json()['events']


def _wait_for_webhook_delivery(payment_id: str, timeout_seconds: float = 40) -> dict[str, object]:
    deadline = time.monotonic() + timeout_seconds
    last_payment: dict[str, object] | None = None

    while time.monotonic() < deadline:
        last_payment = _get_payment(payment_id)
        if last_payment['processed_at'] is not None and last_payment['webhook_delivered_at'] is not None:
            return last_payment
        time.sleep(1)

    pytest.fail(f'Webhook for payment {payment_id} was not delivered within {timeout_seconds}s')


def _wait_for_attempts(payment_id: str, attempts: int, timeout_seconds: float = 40) -> list[dict[str, object]]:
    deadline = time.monotonic() + timeout_seconds
    last_events: list[dict[str, object]] = []

    while time.monotonic() < deadline:
        last_events = _get_webhook_events(payment_id)
        if len(last_events) >= attempts:
            return last_events
        time.sleep(1)

    pytest.fail(
        f'Webhook mock received only {len(last_events)} attempts for payment {payment_id}, '
        f'expected at least {attempts}',
    )


def _get_dlq_count() -> int:
    vhost = quote(RABBITMQ_VHOST, safe='')
    response = httpx.get(
        f'{RABBITMQ_MANAGEMENT_URL}/api/queues/{vhost}/payments.dlq',
        auth=(RABBITMQ_MANAGEMENT_USER, RABBITMQ_MANAGEMENT_PASSWORD),
        timeout=REQUEST_TIMEOUT,
    )
    assert response.status_code == 200, response.text
    return int(response.json()['messages'])


def _wait_for_dlq_count(expected_count: int, timeout_seconds: float = 40) -> int:
    deadline = time.monotonic() + timeout_seconds
    last_count = -1

    while time.monotonic() < deadline:
        last_count = _get_dlq_count()
        if last_count >= expected_count:
            return last_count
        time.sleep(1)

    pytest.fail(f'DLQ count did not reach {expected_count}, last observed count was {last_count}')


@pytest.fixture(scope='session', autouse=True)
def ensure_services_ready() -> None:
    _wait_for_url(f'{API_BASE_URL}/health', 'API')
    _wait_for_url(f'{WEBHOOK_MOCK_BASE_URL}/health', 'Webhook mock')


@pytest.mark.webhook
def test_webhook_is_delivered_to_mock_service() -> None:
    _reset_webhook_mock()
    _configure_webhook_mock(failures_remaining=0)

    payment_id = _create_payment()
    payment = _wait_for_webhook_delivery(payment_id, timeout_seconds=25)
    events = _get_webhook_events(payment_id)

    assert len(events) == 1
    assert events[0]['attempt'] == 1
    assert events[0]['response_status'] == 200
    assert events[0]['payload']['id'] == payment_id
    assert events[0]['payload']['status'] == payment['status']
    assert payment['webhook_delivered_at'] is not None
    print(
        'webhook_success:',
        {
            'payment_id': payment_id,
            'payment_status': payment['status'],
            'attempts': len(events),
            'webhook_delivered_at': payment['webhook_delivered_at'],
        },
    )


@pytest.mark.webhook
def test_webhook_is_retried_before_success() -> None:
    _reset_webhook_mock()
    _configure_webhook_mock(failures_remaining=2, status_code=500)

    payment_id = _create_payment()
    payment = _wait_for_webhook_delivery(payment_id, timeout_seconds=35)
    events = _wait_for_attempts(payment_id, attempts=3, timeout_seconds=35)

    assert [event['response_status'] for event in events] == [500, 500, 200]
    assert [event['attempt'] for event in events] == [1, 2, 3]
    assert payment['webhook_delivered_at'] is not None
    print(
        'webhook_retry_success:',
        {
            'payment_id': payment_id,
            'payment_status': payment['status'],
            'attempt_statuses': [event['response_status'] for event in events],
            'attempts': len(events),
            'webhook_delivered_at': payment['webhook_delivered_at'],
        },
    )


@pytest.mark.webhook
def test_webhook_goes_to_dlq_after_retries_are_exhausted() -> None:
    _reset_webhook_mock()
    _configure_webhook_mock(failures_remaining=10, status_code=500)

    dlq_before = _get_dlq_count()
    payment_id = _create_payment()
    events = _wait_for_attempts(payment_id, attempts=4, timeout_seconds=45)
    dlq_after = _wait_for_dlq_count(dlq_before + 1, timeout_seconds=45)
    payment = _get_payment(payment_id)

    assert [event['response_status'] for event in events] == [500, 500, 500, 500]
    assert [event['attempt'] for event in events] == [1, 2, 3, 4]
    assert payment['processed_at'] is not None
    assert payment['webhook_delivered_at'] is None
    assert dlq_after >= dlq_before + 1
    print(
        'webhook_dlq:',
        {
            'payment_id': payment_id,
            'payment_status': payment['status'],
            'attempt_statuses': [event['response_status'] for event in events],
            'attempts': len(events),
            'dlq_before': dlq_before,
            'dlq_after': dlq_after,
        },
    )
