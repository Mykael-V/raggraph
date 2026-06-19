import json
import os
import sys
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

if not os.getenv("NEO4J_URI"):
    print("❌ Erro: Credenciais do Neo4j não encontradas no seu arquivo .env")
    sys.exit(1)

# Conecta ao Neo4j usando as credenciais do .env
driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
)

# Carrega o mapa2.json
with open("mapa2.json", "r", encoding="utf-8") as f:
    schema = json.load(f)

def criar_schema(tx, schema_data):
    # 1. Cria as Constraints (Restrições de Unicidade)
    print("⏳ Criando constraints de unicidade...")
    for constraint in schema_data.get("constraints", []):
        label = constraint["label"]
        prop = constraint["property"]
        tipo = constraint["type"]
        
        if tipo == "unique":
            nome_constraint = f"constraint_{label.lower()}_{prop}_unique"
            cypher = f"""
            CREATE CONSTRAINT {nome_constraint} IF NOT EXISTS
            FOR (n:{label})
            REQUIRE n.{prop} IS UNIQUE
            """
            tx.run(cypher)
            print(f"✅ Constraint criada: {nome_constraint}")

    # 2. Cria os Índices
    print("\n⏳ Criando índices de busca...")
    for idx in schema_data.get("indexes", []):
        label = idx["label"]
        prop = idx["property"]
        
        nome_indice = f"index_{label.lower()}_{prop}"
        cypher = f"""
        CREATE INDEX {nome_indice} IF NOT EXISTS
        FOR (n:{label})
        ON (n.{prop})
        """
        tx.run(cypher)
        print(f"✅ Índice criado: {nome_indice}")

# Executa as operações
try:
    with driver.session() as session:
        session.execute_write(criar_schema, schema)
    print("\n🎉 Schema do mapa2.json criado com sucesso no Neo4j!")
except Exception as e:
    print(f"\n❌ Erro ao criar schema: {str(e)}")
finally:
    driver.close()
