"""
Agente RAG+Graph: Conversa com o Neo4j usando linguagem natural.
Usa create_react_agent + init_chat_model + GraphCypherQAChain como toolkit.

Uso: uv run python agent.py
"""

import os
import sys
from dotenv import load_dotenv
from langchain_neo4j import Neo4jGraph, GraphCypherQAChain
from langchain.chat_models import init_chat_model
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

load_dotenv()

# =====================================================================
# Validação de ambiente
# =====================================================================
for var in ["GEMINI_API_KEY", "NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"]:
    if not os.getenv(var):
        print(f"❌ Erro: {var} não encontrada no .env")
        sys.exit(1)

# =====================================================================
# 1. Modelo via init_chat_model
# =====================================================================
llm = init_chat_model(
    "google_genai:gemini-2.5-flash",
    api_key=os.getenv("GEMINI_API_KEY"),
    temperature=0.4,
)

# =====================================================================
# 2. Conexão com o Neo4j via Neo4jGraph
# =====================================================================
graph = Neo4jGraph(
    url=os.getenv("NEO4J_URI"),
    username=os.getenv("NEO4J_USER"),
    password=os.getenv("NEO4J_PASSWORD"),
)

# =====================================================================
# 3. Toolkit: GraphCypherQAChain como ferramenta do agente
# =====================================================================
cypher_chain = GraphCypherQAChain.from_llm(
    graph=graph,
    llm=llm,
    verbose=True,
    allow_dangerous_requests=True,
    return_intermediate_steps=True,
)

@tool
def consultar_grafo(pergunta: str) -> str:
    """Consulta o banco de dados Neo4j de processos judiciais (cíveis e criminais).
    Use esta ferramenta para responder QUALQUER pergunta sobre processos, pessoas,
    crimes, juízes, decisões, contratos, créditos, artigos de lei, sentenças, etc.
    A pergunta deve ser em linguagem natural — a ferramenta gera o Cypher automaticamente.
    """
    result = cypher_chain.invoke({"query": pergunta})
    
    # Monta resposta com os passos intermediários para transparência
    output = result.get("result", "Sem resultado.")
    steps = result.get("intermediate_steps", [])
    
    if steps:
        cypher_query = steps[0].get("query", "") if isinstance(steps[0], dict) else str(steps[0])
        output = f"[Cypher gerado: {cypher_query}]\n\n{output}"
    
    return output

# =====================================================================
# 4. Criação do Agente com create_react_agent
# =====================================================================
SYSTEM_PROMPT = """Você é um assistente jurídico inteligente especializado em consultar um banco de dados Neo4j
que armazena processos judiciais (cíveis e criminais) em formato de grafo.

## Regras
- Responda SEMPRE em português brasileiro
- SEMPRE use a ferramenta `consultar_grafo` para buscar dados no banco
- Após receber os resultados, explique-os de forma clara e amigável ao usuário
- Se o banco estiver vazio, informe e sugira usar os scripts de ingestão (ingestao_processos.py ou ingestao_criminal.py)
- NUNCA invente dados — só reporte o que vier do banco
"""

agent = create_react_agent(
    model=llm,
    tools=[consultar_grafo],
    prompt=SYSTEM_PROMPT,
)

# Exporta como "graph" para o LangGraph Studio descobrir automaticamente
graph = agent
