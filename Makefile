.PHONY: up down logs ps shell-api shell-db migrate makemigrations restart rebuild

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

ps:
	docker compose ps

shell-api:
	docker compose exec api bash

shell-db:
	docker compose exec db psql -U $${POSTGRES_USER:-ntss} -d $${POSTGRES_DB:-ntss}

migrate:
	docker compose exec api python manage.py migrate

makemigrations:
	docker compose exec api python manage.py makemigrations

restart:
	docker compose restart api web

rebuild:
	docker compose build --no-cache api
	docker compose up -d
