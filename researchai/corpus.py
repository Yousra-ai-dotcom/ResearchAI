"""Small bilingual, hand-written demo corpus. No network or LLM required."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Entry:
    title: str
    url: str
    kind: str
    topics: tuple[str, ...]
    fr: str
    en: str

CORPUS = [
    Entry("Building effective agents", "https://www.anthropic.com/research/building-effective-agents", "article", ("agents","agent","agentic","workflow","multi-agents","multi-agent"), 
          "Un workflow suit des chemins définis, tandis qu'un agent peut décider de ses actions et de ses outils. Une approche simple est recommandée avant de complexifier l'architecture, notamment pour limiter le coût et la latence.",
          "Workflows execute predefined paths, whereas agents can choose actions and tools dynamically. Starting with a simple design helps manage cost and latency."),
    Entry("LangGraph overview", "https://docs.langchain.com/oss/python/langgraph/overview", "documentation", ("agents","agent","langgraph","workflow","orchestration","state","état","multi-agents"), 
          "LangGraph permet d'orchestrer des étapes déterministes et pilotées par modèle au moyen d'un graphe à état partagé. Il propose des mécanismes pour la persistance, le streaming et les interventions humaines.",
          "LangGraph orchestrates deterministic and model-driven steps using shared graph state. It offers persistence, streaming and human-in-the-loop capabilities."),
    Entry("ReAct: Synergizing Reasoning and Acting in Language Models", "https://arxiv.org/abs/2210.03629", "paper", ("agent","agents","react","tools","outils","reasoning","raisonnement","agentic"),
          "ReAct associe les actions vers des environnements ou sources externes aux étapes de raisonnement d'un modèle. L'article évalue notamment cette approche sur des tâches de questions-réponses et de vérification.",
          "ReAct combines reasoning with actions toward external environments or information sources. The paper evaluates the method on tasks including question answering and fact verification."),
    Entry("Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks", "https://arxiv.org/abs/2005.11401", "paper", ("rag","retrieval","generation","génération","knowledge","connaissances","hallucinations","llm"),
          "Le RAG combine une mémoire paramétrique et une mémoire documentaire externe. Les passages récupérés apportent du contexte au modèle génératif; l'étude utilise notamment un index dense de Wikipédia.",
          "RAG combines a parametric model with external document memory. Retrieved passages provide context to generation; the paper uses a dense Wikipedia index."),
    Entry("RAGAS: Automated Evaluation of Retrieval Augmented Generation", "https://arxiv.org/abs/2309.15217", "paper", ("rag","ragas","evaluation","évaluation","faithfulness","fidélité","hallucinations","metrics","métriques"),
          "RAGAS distingue des dimensions d'évaluation comme la pertinence du contexte récupéré et la fidélité de la génération à ce contexte. Les auteurs proposent des métriques n'exigeant pas de référence annotée pour chaque réponse.",
          "RAGAS separates evaluation dimensions such as retrieval relevance and faithfulness of generated text to context. The authors propose metrics that do not require a human reference answer for every question."),
    Entry("Attention Is All You Need", "https://arxiv.org/abs/1706.03762", "paper", ("transformer","transformers","attention","llm","language"),
          "Le Transformer présenté par Vaswani et ses coauteurs s'appuie sur l'attention plutôt que sur des architectures récurrentes ou convolutives. L'article évalue cette architecture pour la transformation de séquences.",
          "The Transformer introduced by Vaswani and colleagues relies on attention rather than recurrent or convolutional sequence models. The paper evaluates it on sequence transduction."),
    Entry("LoRA: Low-Rank Adaptation of Large Language Models", "https://arxiv.org/abs/2106.09685", "paper", ("lora","fine-tuning","finetuning","adaptation","llm","transformer","paramètres","parameters"),
          "LoRA conserve les poids pré-entraînés et apprend des matrices de faible rang ajoutées à certaines transformations. Cette méthode réduit le nombre de paramètres à entraîner comparativement au réglage complet.",
          "LoRA freezes pretrained weights and learns low-rank updates to selected transformations. This reduces the number of trainable parameters relative to full fine-tuning."),
]
