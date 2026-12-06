"""Provider adapters. Credentials are read from the environment, never returned."""
import os


class Provider:
    def __init__(self):
        self.name = os.environ.get("DECISION_PROVIDER", "cloudflare")
        if self.name == "cloudflare":
            self.model = os.environ.get("CLOUDFLARE_MODEL", "clef-flash")
            self.key = os.environ.get("CLOUDFLARE_AUTH_TOKEN", "")
            account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
            self.configured = bool(account and self.key)
            self.url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/cloudflare/{self.model}"
        elif self.name == "jev":
            self.model = os.environ.get("TYPESAFE_MODEL", "jev-latest")
            self.key = os.environ.get("TYPESAFE_API_KEY", "")
            self.configured = bool(self.key)
            self.url = "https://api.typesafe.ai/v1/systemone"
        else:
            raise ValueError("DECISION_PROVIDER must be cloudflare or jev")

    def request(self, state, instructions, options):
        if not self.configured:
            raise ValueError("Model provider credentials are not configured")
        return {"model": self.model, "state": state,
                "questions": {"decision": {"type": "choice", "instructions": instructions, "criteria": options}}}

    def unwrap(self, raw):
        if self.name == "cloudflare":
            if raw.get("success") is not True:
                raise ValueError("Cloudflare did not return a successful result")
            raw = raw["result"]
        answer = raw["answers"]["decision"]
        if answer.get("type") != "choice":
            raise ValueError("Expected a choice response")
        return answer, {"provider": self.name, "model": raw.get("model", self.model), "usage": raw.get("usage", {})}
