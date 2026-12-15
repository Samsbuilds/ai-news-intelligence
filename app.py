"""Interface Streamlit.  Lancement : streamlit run app.py"""
import pandas as pd
import streamlit as st

import config
from src import pipeline, rag, llm, evaluation

st.set_page_config(page_title="AI News Intelligence", page_icon="📰", layout="wide")
st.title("📰 AI News Intelligence")
st.caption("Collecte d'actualités, classification, regroupement, résumé multi-documents, "
           "divergences, sentiment, évaluation et chat RAG.")

with st.sidebar:
    st.header("Paramètres")
    topic = st.text_input("Sujet", "intelligence artificielle")
    offline = st.checkbox("Mode hors-ligne (articles d'exemple)", value=False)
    max_clusters = st.slider("Nombre d'événements dans le rapport", 3, 15, 8)
    st.divider()
    st.write(f"**LLM :** {config.LLM_PROVIDER}")
    st.write("✅ disponible" if llm.is_available() else "⚠️ indisponible : mode sans LLM")
    run = st.button("Générer le rapport", type="primary", width="stretch")

if run:
    with st.status("Analyse en cours...", expanded=True) as status:
        try:
            st.session_state.result = pipeline.run(topic, offline, max_clusters, log=st.write)
            st.session_state.chat = []
            status.update(label="Terminé", state="complete")
        except Exception as e:
            status.update(label="Erreur", state="error")
            st.error(str(e))

result = st.session_state.get("result")
if not result:
    st.info("Choisis un sujet puis clique sur **Générer le rapport**.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Articles", len(result["articles"]))
c2.metric("Sources", len({a["source"] for a in result["articles"]}))
c3.metric("Événements", len(result["events"]))
c4.metric("Fidélité moyenne", result["avg_faithfulness"])

tab_report, tab_events, tab_sent, tab_chat, tab_data = st.tabs(
    ["📄 Rapport", "🧩 Événements", "🙂 Sentiment", "💬 Chat (RAG)", "📋 Articles"])

with tab_report:
    st.markdown(result["report"])
    st.download_button("Télécharger le rapport (.md)", result["report"],
                       file_name=result["report_path"].split("/")[-1])

with tab_events:
    for ev in result["events"]:
        with st.expander(f"{ev['title']}  ({len(ev['articles'])} articles)"):
            st.write(ev["summary"])
            st.write("**Évaluation :**", ev["evaluation"])
            if ev["divergences"]:
                st.warning("**Divergences :**\n\n" + "\n".join(f"- {d}" for d in ev["divergences"]))
            for i, a in enumerate(ev["articles"], 1):
                st.markdown(f"{i}. [{a['title']}]({a['link']}) · *{a['source']}* · {a['sentiment']}")

with tab_sent:
    df = pd.DataFrame(result["sentiment_by_source"])
    st.dataframe(df, width="stretch", hide_index=True)
    st.bar_chart(df.set_index("source")["score_moyen"])

with tab_chat:
    st.write("Pose une question sur les actualités collectées. Les réponses citent les sources.")
    for msg in st.session_state.get("chat", []):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    question = st.chat_input("Ex. : Que dit la presse sur la régulation ?")
    if question:
        st.session_state.chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        res = rag.answer(question, result["articles"], use_llm=llm.is_available())
        sources = "\n".join(f"[{i}] [{d['title']}]({d['link']}) ({d['source']})"
                            for i, d in enumerate(res["sources"], 1))
        score = evaluation.answer_relevancy(question, res["answer"])
        content = f"{res['answer']}\n\n**Sources :**\n{sources}\n\n*Pertinence de la réponse : {score}*"
        st.session_state.chat.append({"role": "assistant", "content": content})
        with st.chat_message("assistant"):
            st.markdown(content)

with tab_data:
    cols = ["title", "source", "category", "sentiment", "sentiment_score", "cluster", "link"]
    st.dataframe(pd.DataFrame(result["articles"])[cols], width="stretch", hide_index=True)
