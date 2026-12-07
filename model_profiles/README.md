# Optional local interviewer profiles

Production uses `core/.env`. The optional manual demo can also select between
private profiles at `model_profiles/glm-flashx.env` and `model_profiles/qwen-flash.env`.
These files are ignored by Git and must not be delivered with working API keys.
Existing local files are preserved; do not overwrite them during an update.

For a fresh setup, create only the profiles you will configure:

```bash
cp core/.env.example model_profiles/glm-flashx.env
cp core/.env.example model_profiles/qwen-flash.env
```

Set the correct `LLM_PROVIDER`, `LLM_API_MODE`, `LLM_MODEL`, `OPENAI_BASE_URL` and
`OPENAI_API_KEY` (or the applicable provider's fields) in each created file.
The shared blank template replaces duplicate per-model templates; it does not
automatically choose the model or URL. Unneeded profiles should not be created
with empty keys because the demo preloads configured profile files.

```bash
python -m demo.run --engine model --interview-profile glm-flashx
python -m demo.run --engine model --interview-profile qwen-flash
```

Without profiles, `python -m demo.run --engine model` uses the shared `core/.env`.
The production API does not depend on this directory.
