# Setting up model access

The offline tests (`mise run test`, `mise run ci`) need no credentials. You need model access for `mise run web`, `mise run chat`, `mise run api` and `mise run eval`.

`mise run setup` copies [.env.example](.env.example) to `.env`. The scripts load `.env`, and real environment variables override it. Choose **one** of the options below.

## Option A: Gemini on Gemini Enterprise Agent Platform (Vertex) with ADC

### 1. Google Cloud console

Go to [console.cloud.google.com](https://console.cloud.google.com).

1. **Project:** create a project or pick one in the project picker. Copy its **Project ID** (not the name) from the dashboard.
2. **Billing:** under *Billing*, link the project to a billing account.
3. **Vertex AI API:** under *APIs & Services → Library*, search for **Vertex AI API** and click **Enable**.
4. **Permissions:** under *IAM & Admin → IAM*, give your account **Vertex AI User** (`roles/aiplatform.user`). Owner or Editor also works.

### 2. gcloud

`mise install` provides `gcloud`. One task runs every step below and also fills in `.env` (step 3):

```bash
mise run setup:gcloud                          # prompts for the project ID
mise run setup:gcloud -- --project YOUR_PROJECT_ID
```

It picks the project from `--project`, then `GOOGLE_CLOUD_PROJECT` (environment or `.env`), then gcloud's configured project, and asks you to confirm it when run in a terminal. It skips logins that are still valid; `--force-login` redoes them, and `--no-env` leaves `.env` alone.

To run the steps yourself instead, replace `YOUR_PROJECT_ID`:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID

# Same as console steps 2–3, from the CLI
gcloud billing projects describe YOUR_PROJECT_ID --format="value(billingEnabled)"   # expect True
gcloud services enable aiplatform.googleapis.com

# Application Default Credentials, which ADK and google-genai use
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

### 3. `.env`

```bash
GOOGLE_GENAI_USE_ENTERPRISE=true      # replaces the deprecated GOOGLE_GENAI_USE_VERTEXAI
GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
GOOGLE_CLOUD_LOCATION=us-central1     # try `global` if a model isn't found in your region
WARRANTY_MODEL=gemini-3.5-flash
```

Leave `GOOGLE_API_KEY` unset. If it is set, it is used instead of Vertex.

## Option B: Gemini API key (AI Studio)

1. Create a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
2. In `.env`, set `GOOGLE_API_KEY=...` and comment out the `GOOGLE_GENAI_USE_ENTERPRISE` / `GOOGLE_CLOUD_*` lines.

## Optional: Claude for lesson 10 (model classes)

- **Claude on Vertex (native, no key):** in the console, go to *Vertex AI → Model Garden*, search for **Claude Sonnet**, click **Enable** and accept the terms. If calls fail with quota errors, request quota under *IAM & Admin → Quotas*. Then in `.env`, set `MODEL_REASONING=claude-sonnet-4-6`. It uses the same ADC credentials and `GOOGLE_CLOUD_*` settings as Option A.
- **Claude through LiteLLM:** create a key at [console.anthropic.com](https://console.anthropic.com), then set `MODEL_REASONING=litellm:anthropic/claude-sonnet-4-6` and `ANTHROPIC_API_KEY=...`.
- `MODEL_FALLBACK=gemini-3.5-flash` sets a fallback model.

## Check it

```bash
mise run doctor        # tools + credentials; no model call
mise run chat -- 1     # one real model call; confirms the model name and region
```

If `doctor` says `run: gcloud auth application-default login`, your ADC credentials are missing or expired.

Never commit `.env`.
