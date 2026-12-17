"""Ask the MMM agent questions from the command line.

Run:  python -m mmm_rag.agent.chat                      (interactive; type 'reset' or 'exit')
      python -m mmm_rag.agent.chat -q "Should we cut Print?" --trace
"""

from __future__ import annotations

import argparse
import json

from dotenv import load_dotenv

from mmm_rag.agent.gemini import GeminiLLM
from mmm_rag.agent.graph import AgentAnswer, MMMAgent
from mmm_rag.brand import get_brand
from mmm_rag.tools.registry import default_registry


def show(answer: AgentAnswer, trace: bool) -> None:
    if trace:
        for t in answer.tool_calls:
            status = "ok" if t["ok"] else "error"
            print(f"  → [{t['source']}] {t['tool']}({json.dumps(t['args'])}) {status}")
        print()
    print(answer.render())
    print()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-q", "--question")
    parser.add_argument("--trace", action="store_true", help="show tool calls")
    parser.add_argument("--brand", help="brand folder name under brands/")
    args = parser.parse_args()

    load_dotenv()
    brand = get_brand(args.brand)
    llm = GeminiLLM()
    agent = MMMAgent(llm, default_registry(brand), brand.config)
    print(f"{brand.config['brand']} MMM assistant ({llm.name}).")

    if args.question:
        show(agent.ask(args.question), args.trace)
        return
    print("Ask a question, 'reset' to clear the conversation, 'exit' to quit.\n")
    while True:
        try:
            q = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit"}:
            break
        if q.lower() == "reset":
            agent.reset()
            print("Conversation cleared.\n")
            continue
        if q:
            show(agent.ask(q), args.trace)


if __name__ == "__main__":
    main()
