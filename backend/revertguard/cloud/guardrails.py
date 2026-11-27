from ..models import DomainError


class Guardrails:
    def __init__(self, client, identifier, version):
        self.client = client
        self.identifier = identifier
        self.version = version

    def check(self, text: str, source="INPUT") -> str:
        if not text or len(text) > 32000:
            raise DomainError(422, "screening_limit", "Content exceeded the screening limit.")
        block = {"text": text}
        if source == "INPUT":
            block["qualifiers"] = ["guard_content"]
        try:
            result = self.client.apply_guardrail(
                guardrailIdentifier=self.identifier,
                guardrailVersion=self.version,
                source=source,
                content=[{"text": block}],
            )
        except Exception as error:
            raise DomainError(
                503, "screening_unavailable", "Safety screening is unavailable."
            ) from error
        if result.get("action") != "NONE":
            raise DomainError(422, "content_blocked", "Safety screening blocked this content.")
        return text
