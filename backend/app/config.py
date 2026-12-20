"""Settings read from environment variables.

Local development needs nothing set: it runs with a JSON file store, local file
uploads, a demo login and mock AI. On AWS the SAM template sets every value.
"""
import os


def _env(name, default=""):
    value = os.environ.get(name, "")
    return value.strip() if value and value.strip() else default


class Settings:
    def __init__(self):
        self.region = _env("APP_REGION", _env("AWS_REGION", "us-east-1"))
        # "aws" uses Bedrock, Transcribe, Polly and Location. "mock" needs no AWS.
        self.ai_mode = _env("AI_MODE", "mock")
        # "cognito" checks real Cognito tokens. "local" accepts demo tokens.
        self.auth_mode = _env("AUTH_MODE", "local")
        # "dynamo" uses DynamoDB + S3. "local" uses a JSON file + a folder.
        self.store_mode = _env("STORE_MODE", "local")
        self.table = _env("TABLE_NAME", "")
        self.bucket = _env("BUCKET_NAME", "")
        self.model_id = _env("MODEL_ID", "us.amazon.nova-2-lite-v1:0")
        self.user_pool_id = _env("USER_POOL_ID", "")
        # Speech to text: Voxtral on Bedrock. Empty = try Small, then Mini.
        self.voice_model_id = _env("VOICE_MODEL_ID", "")
        # Amazon Transcribe is blocked on AWS free-plan accounts; enable only if your account allows it.
        self.allow_transcribe = _env("ALLOW_TRANSCRIBE", "0") == "1"
        self.local_data_dir = _env("LOCAL_DATA_DIR", os.path.join(os.path.dirname(__file__), "..", ".localdata"))
        self.local_base_url = _env("LOCAL_BASE_URL", "http://localhost:8787")
        # Local dev server adds CORS headers itself; on AWS the function URL does it.
        self.add_cors = _env("ADD_CORS", "0") == "1"

    @property
    def is_aws_ai(self):
        return self.ai_mode == "aws"


settings = Settings()


def reload():
    """Re-read the environment (used by tests)."""
    global settings
    settings = Settings()
    return settings
