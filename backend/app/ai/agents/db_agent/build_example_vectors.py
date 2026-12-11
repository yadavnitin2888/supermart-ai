"""Build vectors/sql_examples.npz from sql_examples.json. Run after editing the examples: make build-vectors"""

from app.ai.agents.db_agent.sql_generator import examples_index, load_examples
from app.ai.embeddings import build_index


def main() -> None:
    questions = list(load_examples())
    build_index(examples_index.path, questions, ["sql"] * len(questions))


if __name__ == "__main__":
    main()
