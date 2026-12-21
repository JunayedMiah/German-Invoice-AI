import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from make_invoices import generate


@pytest.fixture(scope="session")
def invoices_dir(tmp_path_factory) -> Path:
    """Six fake invoices (two per layout ) plys labels.json, made once per test run."""
    out = tmp_path_factory.mktemp("invoices")
    generate(n=6, out=out)
    return out

@pytest.fixture(scope="session")
def labels(invoices_dir) -> dict:
    return json.loads((invoices_dir / "labels.json").read_text(encoding = "utf-8"))


class FakeLLMClient:
    """Pretends to be the Openai client. Returns the answwers we give it, in order, and remembers
    what it was asked, No network, no cost, always the same result."""
    
    def __init__(self, answers: list[str]):
        self.answers = list(answers)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
    
    def _create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.answers.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50),
        )


@pytest.fixture
def fake_client_for(labels):
    """Build a fake LLM that answers with the correct labels of one invoice."""
    def build(file_name: str, extra_answers: list[str]  | None = None) -> FakeLLMClient:
        return FakeLLMClient((extra_answers or []) + [json.dumps(labels[file_name])])
    return build