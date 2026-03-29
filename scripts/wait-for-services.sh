#!/usr/bin/env bash
set -euo pipefail

until nc -z "${APP_POSTGRES_HOST}" "${APP_POSTGRES_PORT}"; do
  echo 'Жду PostgreSQL...'
  sleep 1
done

until nc -z "${APP_RABBITMQ_HOST}" "${APP_RABBITMQ_PORT}"; do
  echo 'Жду RabbitMQ...'
  sleep 1
done
