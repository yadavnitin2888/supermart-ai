"""Build vectors/routes.npz from semantic_routes.json. Run after editing the examples: make build-vectors"""

import json
from pathlib import Path

from app.ai.embeddings import build_index
from app.ai.router.intent import INTENTS, routes


def main() -> None:
    examples = json.loads(Path(__file__).with_name("semantic_routes.json").read_text(encoding="utf-8"))
    if set(examples) != set(INTENTS):
        raise SystemExit(f"semantic_routes.json must have exactly these intents: {INTENTS}")
    pairs = [(text, intent) for intent, texts in examples.items() for text in texts]
    build_index(routes.path, [text for text, _ in pairs], [intent for _, intent in pairs])


if __name__ == "__main__":
    main()
