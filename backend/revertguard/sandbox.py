"""Executable checkout fixture used to verify local recoveries."""

from .models import Deployment


def invoke_checkout(
    version: str,
    quantity: int = 1,
    *,
    dependency_available: bool = True,
    healthy_version: str = "12",
) -> dict:
    if not dependency_available:
        raise TimeoutError("The simulated payment dependency is unavailable.")
    if version != healthy_version:
        raise ValueError("The simulated deployment is missing pricing configuration.")
    return {
        "status": 200,
        "body": {
            "currency": "USD",
            "total_cents": 1200 * quantity,
            "quantity": quantity,
            "version": version,
        },
    }


def verify(deployment: Deployment) -> list[dict]:
    checks = []
    for name, quantity in [
        ("Checkout response", 1),
        ("Pricing calculation", 2),
        ("Response contract", 1),
    ]:
        try:
            result = invoke_checkout(
                deployment.current_version,
                quantity,
                dependency_available=deployment.health != "dependency_failure",
                healthy_version=deployment.healthy_version,
            )
            if name == "Checkout response":
                passed = result["status"] == 200
            elif name == "Pricing calculation":
                passed = result["body"]["total_cents"] == 2400
            else:
                passed = (
                    result["body"]["currency"] == "USD"
                    and result["body"]["version"] == deployment.healthy_version
                )
            checks.append({"name": name, "passed": passed})
        except ValueError, TimeoutError:
            checks.append({"name": name, "passed": False})
    return checks
