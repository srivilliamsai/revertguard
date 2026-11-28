import json
import re
import uuid

from ..models import Recommendation

TOOL_NAMES = ("get_deployment", "get_recent_errors", "get_runbook")
GATEWAY_TOOL_NAMES = tuple(f"reads___{name}" for name in TOOL_NAMES)
ALLOWED_TOOLS = tuple(f"@revertguard_tools/{name}" for name in GATEWAY_TOOL_NAMES)


def parse_recommendation_text(text):
    body = text.strip()
    if body.startswith("```"):
        fenced = re.fullmatch(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", body, re.DOTALL)
        if not fenced:
            raise ValueError("Expected a single complete JSON code block")
        body = fenced.group(1)
    return Recommendation.model_validate_json(body)


class HarnessInvestigator:
    def __init__(self, client, harness_arn):
        self.client = client
        self.harness_arn = harness_arn
        self.usage = {}

    def recommend(self, description, deployment, evidence):
        self.usage = {}  # A failed call must not inherit the previous session's usage.
        payload = {
            "incident": description,
            "snapshot": deployment.model_dump(),
            "evidence": [e.model_dump() for e in evidence],
            "response_schema": Recommendation.model_json_schema(),
        }
        response = self.client.invoke_harness(
            harnessArn=self.harness_arn,
            runtimeSessionId=str(uuid.uuid4()),
            messages=[{"role": "user", "content": [{"text": json.dumps(payload)}]}],
        )
        text = ""
        terminal = None
        stream = response["stream"]
        try:
            for event in stream:
                if any(key.endswith(("Exception", "Error")) for key in event):
                    raise ValueError("Harness stream failed")
                if "messageStart" in event:
                    text = ""  # Only the final assistant message is a recommendation.
                hook = event.get("hookEvent", {})
                if hook.get("decision") == "deny":
                    raise ValueError("A safety hook denied the invocation")
                text += event.get("contentBlockDelta", {}).get("delta", {}).get("text", "")
                if len(text) > 12000:
                    raise ValueError("Harness response exceeded the output limit")
                if "messageStop" in event:
                    terminal = event["messageStop"]["stopReason"]
                reported = event.get("metadata", {}).get("usage", {})
                for key in ("inputTokens", "outputTokens"):
                    count = reported.get(key)
                    if type(count) is int and count >= 0:
                        self.usage[key] = self.usage.get(key, 0) + count
        finally:
            close = getattr(stream, "close", None)
            if close:
                close()
        if terminal != "end_turn":
            raise ValueError("Harness did not finish a complete recommendation")
        return parse_recommendation_text(text)
