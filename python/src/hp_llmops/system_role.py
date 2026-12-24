"""Whether a chat template supports the system role (CT-3 derived rule 6.8).

The template is rendered with a system message. It supports the role when the render succeeds
and contains the system text. This is the test llama.cpp itself applies to report
``supports_system_role``. A template that rejects the system role (Gemma-style) raises an error
during the render, which counts as not supported.
"""

from datetime import UTC, datetime
from typing import Any, NoReturn

from jinja2 import TemplateError, nodes
from jinja2.ext import Extension
from jinja2.parser import Parser
from jinja2.sandbox import ImmutableSandboxedEnvironment

_SYSTEM = "HP_SYSTEM_MARKER_7c1f"
_USER = "HP_USER_MARKER_2b9e"


class ChatTemplateError(ValueError):
    """The template cannot be rendered even without a system message."""


class _GenerationTag(Extension):
    """``{% generation %}...{% endgeneration %}`` from Hugging Face templates (SmolLM3 uses it).

    ``transformers`` uses the tag to mark assistant text for training masks. Rendering output is
    unchanged, so the body is rendered as it is.
    """

    tags = {"generation"}  # noqa: RUF012 - jinja2 declares this attribute as a set

    def parse(self, parser: Parser) -> list[nodes.Node]:
        next(parser.stream)
        return parser.parse_statements(("name:endgeneration",), drop_needle=True)


def _raise_exception(message: str) -> NoReturn:
    raise TemplateError(message)


def _render(template: str, messages: list[dict[str, str]]) -> str:
    environment = ImmutableSandboxedEnvironment(
        trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols", _GenerationTag]
    )
    environment.globals["raise_exception"] = _raise_exception
    environment.globals["strftime_now"] = lambda fmt: datetime.now(UTC).strftime(fmt)
    context: dict[str, Any] = {
        "messages": messages,
        "add_generation_prompt": True,
        "bos_token": "",
        "eos_token": "",
        "tools": None,
    }
    return environment.from_string(template).render(**context)


def supports_system_role(chat_template: str) -> bool:
    user = {"role": "user", "content": _USER}
    try:
        if _USER not in _render(chat_template, [user]):
            raise ChatTemplateError("the template does not render the user message")
    except TemplateError as exc:
        raise ChatTemplateError(f"the template cannot be rendered: {exc}") from exc
    try:
        rendered = _render(chat_template, [{"role": "system", "content": _SYSTEM}, user])
    except TemplateError:
        return False
    return _SYSTEM in rendered
