"""Lancement en ligne de commande.

Exemples :
    python main.py "intelligence artificielle"
    python main.py "intelligence artificielle" --offline      (articles d'exemple, sans Internet)
    python main.py "intelligence artificielle" --ask "Que dit la presse sur la régulation ?"
"""
import argparse
from src import pipeline, rag, llm, evaluation


def main():
    p = argparse.ArgumentParser(description="AI News Intelligence")
    p.add_argument("topic", help="Sujet à surveiller")
    p.add_argument("--offline", action="store_true", help="Utiliser les articles d'exemple")
    p.add_argument("--ask", help="Poser une question aux actualités (RAG)")
    args = p.parse_args()

    result = pipeline.run(args.topic, offline=args.offline)
    print("\n" + result["report"])

    if args.ask:
        res = rag.answer(args.ask, result["articles"], use_llm=llm.is_available())
        print(f"\n## Question : {args.ask}\n\n{res['answer']}")
        print(f"\nPertinence de la réponse : {evaluation.answer_relevancy(args.ask, res['answer'])}")


if __name__ == "__main__":
    main()
