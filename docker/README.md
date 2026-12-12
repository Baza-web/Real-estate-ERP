# Local dev environment (frappe_docker)

Brings up MariaDB, Redis, ERPNext v16, HRMS and `prime_estate` together, per the
build spec's "Infra: `frappe_docker` for local and production."

## 1. Build an image with our app baked in

From the repo root:

```bash
git clone https://github.com/frappe/frappe_docker /tmp/frappe_docker
cd /tmp/frappe_docker

export APPS_JSON_BASE64=$(base64 -w0 /path/to/Real-estate-ERP/docker/apps.json)

docker build \
  --build-arg=FRAPPE_PATH=https://github.com/frappe/frappe \
  --build-arg=FRAPPE_BRANCH=version-16 \
  --build-arg=APPS_JSON_BASE64=$APPS_JSON_BASE64 \
  --tag=prime-estate:latest \
  --file=images/layered/Containerfile .
```

This clones `frappe`, `erpnext` and `hrms` at `version-16` into the image via
`apps.json`. `prime_estate` itself is **not** in `apps.json` — it's our own private
app, so it's mounted from the repo at runtime instead (see step 2), the same way you'd
develop any custom app against `frappe_docker`.

## 2. Bring up the stack

Use `frappe_docker`'s `pwd.yml` (MariaDB + Redis + backend + frontend + queues +
scheduler) as a base, override the image to `prime-estate:latest`, and bind-mount
`apps/prime_estate` from this repo into the container's `apps/prime_estate` so edits
here are picked up without rebuilding the image:

```bash
docker compose \
  -f /tmp/frappe_docker/pwd.yml \
  -f Real-estate-ERP/docker/docker-compose.override.yml \
  up -d
```

(`docker-compose.override.yml` is not committed yet — add the bind mount and
`PRIME_ESTATE_SITE_NAME`/admin password envs there for your machine; the plan's
Phase 0 scope is the app code, not a finished production Compose file.)

## 3. Create the site and install apps

```bash
docker compose exec backend bench new-site prime-estate.localhost \
  --mariadb-root-password <root-pw> --admin-password admin --no-mariadb-socket

docker compose exec backend bench --site prime-estate.localhost install-app erpnext
docker compose exec backend bench --site prime-estate.localhost install-app hrms
docker compose exec backend bench get-app prime_estate /home/frappe/frappe-bench/apps/prime_estate
docker compose exec backend bench --site prime-estate.localhost install-app prime_estate
```

## 4. Load Phase 0 demo data and run tests

```bash
docker compose exec backend bench --site prime-estate.localhost execute prime_estate.demo.setup
docker compose exec backend bench --site prime-estate.localhost run-tests --app prime_estate
```

Open `http://prime-estate.localhost:8080/app` (Desk) or `http://prime-estate.localhost:8080/projects`
(public project listing) once the site is up — add `127.0.0.1 prime-estate.localhost`
to `/etc/hosts` first if it doesn't resolve.

## CI

`.github/workflows/ci.yml` runs the same `bench run-tests --app prime_estate` inside a
disposable `frappe_docker` stack on every push, so Phase 0 (and later phases) stay green.
