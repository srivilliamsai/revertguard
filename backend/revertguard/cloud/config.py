import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TargetSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    account_id: str = Field(pattern=r"^\d{12}$")
    region: Literal["us-east-1"] = "us-east-1"
    function_name: str = Field(pattern=r"^revertguard-checkout-dev(?:-[a-z0-9]+)?$")
    alias: Literal["dev"] = "dev"
    healthy_version: str = Field(pattern=r"^[1-9]\d*$")
    runbook_bucket: str = Field(min_length=3)
    runbook_key: str = "lambda-rollback-1.0.txt"

    @property
    def function_arn(self) -> str:
        return f"arn:aws:lambda:{self.region}:{self.account_id}:function:{self.function_name}"

    @classmethod
    def from_env(cls):
        fields = {
            name: os.environ[f"REVERTGUARD_{name.upper()}"]
            for name, field in cls.model_fields.items()
            if field.is_required()
        }
        if "run_limit" in cls.model_fields and "REVERTGUARD_RUN_LIMIT" in os.environ:
            fields["run_limit"] = os.environ["REVERTGUARD_RUN_LIMIT"]
        return cls.model_validate(fields)


class CloudSettings(TargetSettings):
    table_name: str = Field(min_length=3)
    guardrail_id: str = Field(min_length=1)
    guardrail_version: str = Field(pattern=r"^[1-9]\d*$")
    request_guardrail_id: str = Field(min_length=1)
    request_guardrail_version: str = Field(pattern=r"^[1-9]\d*$")
    harness_arn: str
    user_pool_id: str = Field(min_length=1)
    client_id: str = Field(min_length=1)
    run_limit: int = Field(default=250, ge=1, le=250)

    @model_validator(mode="after")
    def validate_harness(self):
        prefix = f"arn:aws:bedrock-agentcore:{self.region}:{self.account_id}:harness/"
        if not self.harness_arn.startswith(prefix) or "*" in self.harness_arn:
            raise ValueError("The harness must belong to this account and region.")
        return self

    @property
    def issuer(self) -> str:
        return f"https://cognito-idp.{self.region}.amazonaws.com/{self.user_pool_id}"
