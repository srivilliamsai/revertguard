import json

from .harness import GATEWAY_TOOL_NAMES


def truncated(value):
    if isinstance(value, dict):
        return value.get("truncated") is True or any(truncated(v) for v in value.values())
    return isinstance(value, list) and any(truncated(v) for v in value)


def evaluate_hook(event, guardrails, target_id="checkout-dev"):
    try:
        context = event["context"]
        if truncated(context):
            return {"decision": "deny", "reason": "Complete context is required."}
        kind = event["event"]
        if kind == "before_tool_call":
            allowed = (
                context.get("toolType") == "agentcore_gateway"
                and context.get("toolName") in GATEWAY_TOOL_NAMES
                and context.get("toolInput") == {"target_id": target_id}
            )
            return {
                "decision": "allow" if allowed else "deny",
                "reason": "Fixed read-tool allowlist.",
            }
        if kind == "after_tool_call":
            if context.get("toolName") not in GATEWAY_TOOL_NAMES or context.get("error"):
                return {"decision": "deny", "reason": "Tool result could not be validated."}
            guardrails.check(json.dumps(context["toolResult"]))
        elif kind == "before_invocation":
            guardrails.check(json.dumps(context["messages"]))
        else:
            return {"decision": "deny", "reason": "Unknown lifecycle event."}
        return {"decision": "allow"}
    except Exception:
        return {"decision": "deny", "reason": "Safety screening did not complete."}
