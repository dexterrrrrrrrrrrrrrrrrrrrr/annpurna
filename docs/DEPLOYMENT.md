# Deployment with a free hosted vision API

The app calls NVIDIA's actual hosted vision API with JPEG image bytes, without a local GPU. It pins `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` at `https://integrate.api.nvidia.com/v1/chat/completions`. The official [build page](https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning/build) lists a free prototype endpoint, and the [API reference](https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning/apireference) documents base64 image inputs. Checked December 9, 2026. Constrained structured output is unsupported; the server validates requested JSON and fails closed for malformed/incomplete responses.

## Keep it free

1. Sign into [NVIDIA Build](https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning/build), enable free developer API access and generate an API key. Do not enable a paid endpoint/subscription for this setup. Account eligibility, limits and terms are controlled by NVIDIA.
2. Copy `.env.example` to `.env`; place the key in `NVIDIA_API_KEY` only on the server. Never put it in browser code, Git or chat. Set `VISION_PROVIDER=nvidia` and `NVIDIA_FREE_TIER_ONLY=1` after confirming free developer access. The flag records an operator acknowledgement; the app cannot inspect account entitlements.
3. Keep `CLOUD_VISION_DAILY_LIMIT=20` or reduce it. The persistent UTC-day cap includes failures and retries. Provider quota can be lower. Quota errors stop analysis; the app does not purchase access or switch models.
4. Review NVIDIA's [API trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) and [privacy policy](https://www.nvidia.com/en-us/about-nvidia/privacy-policy/). Free prototype access does not establish unlimited free production rights. A future public/commercial deployment must verify the applicable terms and availability. No paid deployment is purchased here.
5. Images are normalized and stripped of EXIF/GPS before sending. Only submit permitted food photos without people or private information. API processing is subject to NVIDIA's policies. Existing local photo jobs retain their original local provider and consent.

OpenStreetMap maps, Nominatim search and OSRM routing require no API key. Public servers have limited capacity and no SLA. Read [MAPS.md](MAPS.md) before deploying: explicit queries, caching, global rate limits, attribution and configurable/self-hosted endpoints are included.

## Run a durable container

Requires Docker Engine and Compose on an existing machine. No paid hosting service is provisioned by this configuration.

```sh
cp .env.example .env
# Edit .env with your free-tier key and confirmation above.
docker compose up --build -d
docker compose exec annapurna python -m flask --app run create-admin
```

Open http://127.0.0.1:5055. Register donors/NGOs/drivers and verify organizations through the admin workspace. The container does **not** seed demo users. For isolated demo data only, run `docker compose exec annapurna python -m flask --app run seed`.

The Docker image uses Python 3.11, a non-root user and Gunicorn (one process, four threads), not Flask's development server. Image records, SQLite and the generated session signing key live on the named `/data` volume. `docker compose down` retains that volume; do not use `down -v` unless deliberately deleting all data. Back up the entire data volume consistently. API keys remain environment secrets, not files in the image.

The default Compose port binds only to loopback. For a future public site, put the container behind an HTTPS reverse proxy, configure the actual domain in `TRUSTED_HOSTS`, set `COOKIE_SECURE=1`, keep one application replica, and use persistent local storage. Do not deploy this SQLite/photo queue onto an ephemeral/serverless filesystem: listings, images and signing keys would disappear on restart. An optional `SECRET_KEY` environment secret can override the generated signing key. `INSTANCE_PATH` must be an absolute persistent directory.

There is no promise of unlimited free cloud compute, storage, traffic or a custom domain. This setup uses free software and an eligible free API quota; it does not purchase infrastructure. Use existing equipment or an independently verified free host with durable storage. A public production launch still requires secure hosting, backups, abuse controls and a reviewed food-handling procedure.

## Run without Docker

Use Python 3.11+ for the deployment dependency set:

```sh
python3.11 -m venv .venv
. .venv/bin/activate
pip install -r requirements-deploy.txt
# The project .env is loaded automatically; process-manager environment values take precedence.
export VISION_PROVIDER=nvidia
export NVIDIA_FREE_TIER_ONLY=1
# Put NVIDIA_API_KEY in .env or your process manager/secret settings.
gunicorn -c gunicorn.conf.py run:app
```

## What is verified

The provider adapter is tested for image payload/schema construction, response parsing, refusal/incomplete responses, authentication failures, quota errors, key secrecy, consent/provider binding and a persistent cloud-attempt cap. These are automated contract tests with mocked provider responses. A live hosted Nemotron photo inference was verified with an operator-supplied developer key; see VERIFICATION.md for the observed result and limitations. Each deployment still needs its own eligible key and available quota. `/api/vision/status` distinguishes configured service from live access verification. Local Ollama live inference was separately verified in the previous implementation.

Docker Compose syntax, a real non-root image build, the four-role HTTP workflow inside the running container and restart persistence have been checked. Consult VERIFICATION.md for evidence and live-inference details.
