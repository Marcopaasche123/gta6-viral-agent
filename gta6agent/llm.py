"""Cliente mínimo de Claude que devuelve JSON."""
import base64
import json
import logging
import re

log = logging.getLogger(__name__)


def image_block(data: bytes) -> dict:
    media = "image/png" if data[:4] == b"\x89PNG" else "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"
    return {"type": "image", "source": {"type": "base64", "media_type": media,
                                        "data": base64.b64encode(data).decode()}}


def parse_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start:end + 1])


class Claude:
    def __init__(self, api_key: str, model: str):
        import anthropic
        if not api_key:
            raise RuntimeError("Falta ANTHROPIC_API_KEY en .env")
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def json(self, system: str, content: list | str, max_tokens: int = 2500):
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        last_err = None
        for attempt in range(2):
            msg = self.client.messages.create(
                # Los modelos actuales piensan por defecto y ese pensamiento cuenta
                # dentro de max_tokens: effort bajo = más barato, y margen extra
                # para que el JSON no se corte.
                model=self.model, max_tokens=max_tokens + 4000, system=system,
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": content}],
            )
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            try:
                return parse_json(text)
            except Exception as e:
                last_err = e
                log.warning("JSON inválido de Claude (intento %d): %s", attempt + 1, e)
                content = content + [{"type": "text", "text": "Responde SOLO con JSON válido, sin texto extra."}]
        raise RuntimeError(f"Claude no devolvió JSON válido: {last_err}")
