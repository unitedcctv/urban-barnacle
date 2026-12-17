# FastAPI Project - Development

## Docker Compose

* Start the local stack with Docker Compose:

```bash
docker compose watch
```

* Now you can open your browser and interact with these URLs:

Frontend, built with Docker, with routes handled based on the path: http://localhost:5173

Backend, JSON based web API based on OpenAPI: http://localhost:8000

Automatic interactive documentation with Swagger UI (from the OpenAPI backend): http://localhost:8000/docs

Adminer, database web administration: http://localhost:8080

Traefik UI, to see how the routes are being handled by the proxy: http://localhost:8090

**Note**: The first time you start your stack, it might take a minute for it to be ready. While the backend waits for the database to be ready and configures everything. You can check the logs to monitor it.

To check the logs, run (in another terminal):

```bash
docker compose logs
```

To check the logs of a specific service, add the name of the service, e.g.:

```bash
docker compose logs backend
```

## Local Development

The Docker Compose files are configured so that each of the services is available in a different port in `localhost`.

For the backend and frontend, they use the same port that would be used by their local development server, so, the backend is at `http://localhost:8000` and the frontend at `http://localhost:5173`.

This way, you could turn off a Docker Compose service and start its local development service, and everything would keep working, because it all uses the same ports.

For example, you can stop that `frontend` service in the Docker Compose, in another terminal, run:

```bash
docker compose stop frontend
```

And then start the local frontend development server:

```bash
cd frontend
npm run dev
```

Or you could stop the `backend` Docker Compose service:

```bash
docker compose stop backend
```

And then you can run the local development server for the backend:

```bash
cd backend
fastapi dev app/main.py
```

## Docker Compose in `localhost.tiangolo.com`

When you start the Docker Compose stack, it uses `localhost` by default, with different ports for each service (backend, frontend, adminer, etc).

When you deploy it to production (or staging), it will deploy each service in a different subdomain, like `api.example.com` for the backend and `dashboard.example.com` for the frontend.

In the guide about [deployment](deployment.md) you can read about Traefik, the configured proxy. That's the component in charge of transmitting traffic to each service based on the subdomain.

If you want to test that it's all working locally, you can edit the local `.env` file, and change:

```dotenv
DOMAIN=localhost.tiangolo.com
```

That will be used by the Docker Compose files to configure the base domain for the services.

Traefik will use this to transmit traffic at `api.localhost.tiangolo.com` to the backend, and traffic at `dashboard.localhost.tiangolo.com` to the frontend.

The domain `localhost.tiangolo.com` is a special domain that is configured (with all its subdomains) to point to `127.0.0.1`. This way you can use that for your local development.

After you update it, run again:

```bash
docker compose watch
```

When deploying, for example in production, the main Traefik is configured outside of the Docker Compose files. For local development, there's an included Traefik in `docker-compose.override.yml`, just to let you test that the domains work as expected, for example with `api.localhost.tiangolo.com` and `dashboard.localhost.tiangolo.com`.

## Docker Compose files and env vars

There is a main `docker-compose.yml` file with all the configurations that apply to the whole stack, it is used automatically by `docker compose`.

And there's also a `docker-compose.override.yml` with overrides for development, for example to mount the source code as a volume. It is used automatically by `docker compose` to apply overrides on top of `docker-compose.yml`.

These Docker Compose files use the `.env` file containing configurations to be injected as environment variables in the containers.

They also use some additional configurations taken from environment variables set in the scripts before calling the `docker compose` command.

After changing variables, make sure you restart the stack:

```bash
docker compose watch
```

## Database migrations (Alembic) in Docker

You can run Alembic inside the containers so migrations use the same environment as the app.

• **Start database:**
```bash
docker compose up -d db
```

• **Apply latest migrations:**
```bash
docker compose run --rm backend alembic upgrade head
```

• **Create a new revision (autogenerate):**
```bash
docker compose run --rm backend \
  alembic revision --autogenerate -m "your message"
```

• **Downgrade one step (or to a specific revision):**
```bash
docker compose run --rm backend alembic downgrade -1
# or
docker compose run --rm backend alembic downgrade <revision_id>
```

• **One-shot init (migrations + initial data):**
```bash
docker compose run --rm prestart
```

• **Verify schema with psql:**
```bash
docker compose exec db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\d+ item'
```

Notes:
- If you run the backend outside Docker, ensure its `POSTGRES_*` envs point to the same DB to avoid schema mismatches.

## The .env file

The `.env` file is the one that contains all your configurations, generated keys and passwords, etc.

Depending on your workflow, you could want to exclude it from Git, for example if your project is public. In that case, you would have to make sure to set up a way for your CI tools to obtain it while building or deploying your project.

One way to do it could be to add each environment variable to your CI/CD system, and updating the `docker-compose.yml` file to read that specific env var instead of reading the `.env` file.

## Pre-commits and code linting

we are using a tool called [pre-commit](https://pre-commit.com/) for code linting and formatting.

When you install it, it runs right before making a commit in git. This way it ensures that the code is consistent and formatted even before it is committed.

You can find a file `.pre-commit-config.yaml` with configurations at the root of the project.

#### Install pre-commit to run automatically

`pre-commit` is already part of the dependencies of the project, but you could also install it globally if you prefer to, following [the official pre-commit docs](https://pre-commit.com/).

After having the `pre-commit` tool installed and available, you need to "install" it in the local repository, so that it runs automatically before each commit.

Using `uv`, you could do it with:

```bash
❯ uv run pre-commit install
pre-commit installed at .git/hooks/pre-commit
```

Now whenever you try to commit, e.g. with:

```bash
git commit
```

...pre-commit will run and check and format the code you are about to commit, and will ask you to add that code (stage it) with git again before committing.

Then you can `git add` the modified/fixed files again and now you can commit.

#### Running pre-commit hooks manually

you can also run `pre-commit` manually on all the files, you can do it using `uv` with:

```bash
❯ uv run pre-commit run --all-files
check for added large files..............................................Passed
check toml...............................................................Passed
check yaml...............................................................Passed
ruff.....................................................................Passed
ruff-format..............................................................Passed
eslint...................................................................Passed
prettier.................................................................Passed
```

## URLs

The production or staging URLs would use these same paths, but with your own domain.

### Development URLs

Development URLs, for local development.

Frontend: http://localhost:5173

Backend: http://localhost:8000

Automatic Interactive Docs (Swagger UI): http://localhost:8000/docs

Automatic Alternative Docs (ReDoc): http://localhost:8000/redoc

Adminer: http://localhost:8080

Traefik UI: http://localhost:8090

MailCatcher: http://localhost:1080

### Development URLs with `localhost.tiangolo.com` Configured

Development URLs, for local development.

Frontend: http://dashboard.localhost.tiangolo.com

Backend: http://api.localhost.tiangolo.com

Automatic Interactive Docs (Swagger UI): http://api.localhost.tiangolo.com/docs

Automatic Alternative Docs (ReDoc): http://api.localhost.tiangolo.com/redoc

Adminer: http://localhost.tiangolo.com:8080

Traefik UI: http://localhost.tiangolo.com:8090

MailCatcher: http://localhost.tiangolo.com:1080

## Stool colour preview

Visit `http://localhost:5173/stool-preview` during frontend development to try the
photo treatment with labelled sample colours. This proof page needs no backend
and returns a not-found page in production.

To enable the real picker on a product:

1. Run `cd backend && uv sync && uv run alembic upgrade head` (Pillow and NumPy
   are included). No products are configured automatically.
2. In the filament editor, set a valid hex colour and select **Available for
   stools** for each suitable material. This flag is curated independently of
   local spool quantities and survives supplier refreshes.
3. As the owner or a superuser, open **Edit Item → Add colour picker**. Upload
   a single-frame PNG, JPEG or WebP (20 MB / 20 MP maximum), or select a managed
   gallery image. A separate copy is saved, cropped around transparent content
   and scaled to at most 2048 pixels per side. Outline opaque photos first.
4. Place the rim at the left, centre and right. Top fills the area above the
   rim by default. Select Body and Pattern in turn and tap their pigments.
   Adjust tolerance, sample the emblem within its bounds and protect small
   details. Add regions for separate parts (up to eight). Generate, inspect
   each mask and fixed details, paint corrections and regenerate as needed.
5. Choose allowed colours and defaults per region. Check high contrast and
   equal colours, then confirm the logo and publish. Generation saves a draft;
   only publication replaces the customer preview. Unpublish keeps the draft.
   No product ID build setting or rebuild is required.

Picker media uses existing public local/CDN storage. Draft recipes are restricted
to editors; storage URLs are not private. Failed asset deletions are queued in
Postgres. Retry a batch from `backend` with
`uv run python scripts/cleanup-colour-picker-assets.py`.

The public `/api/v1/filaments/palette` endpoint returns only approved colours
with hex values and their public references. Custom selections prefill the
existing contact form; the customer must submit it to send an enquiry.
Purchasing the original piece is a separate action.

The original `frontend/public/assets/stools/splash/` treatment is a reference
only. From the repository root run `uv run --project backend python
scripts/prove-colour-picker.py` to compare all six guided recipes in
`/tmp/colour-picker-proof/`. Reflective surfaces and fine edges need visual review.
Browser checks: `cd frontend && npx playwright test tests/stool-colours.spec.ts
--project=chromium --no-deps`. Use only an isolated disposable Postgres database
for pytest: its fixtures clear tables.
