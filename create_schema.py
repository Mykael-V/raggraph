import json
import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
)

with open("mapa.json", "r", encoding="utf-8") as f:
    modelo = json.load(f)

def criar_constraints(tx, node):
    label = node["label"]
    keys = node["key"]
    nome = f"constraint_{label.lower()}_unique"

    if len(keys) == 1:
        prop = keys[0]
        cypher = f"""
        CREATE CONSTRAINT {nome} IF NOT EXISTS
        FOR (n:{label})
        REQUIRE n.{prop} IS UNIQUE
        """
    else:
        # No Neo4j Community local, constraints compostas não são suportadas.
        # Usamos um índice composto para garantir performance nas buscas.
        props = ", ".join([f"n.{k}" for k in keys])
        cypher = f"""
        CREATE INDEX index_{label.lower()}_composite IF NOT EXISTS
        FOR (n:{label})
        ON ({props})
        """
        nome = f"index_{label.lower()}_composite"

    tx.run(cypher)
    print(f"✅ Criado: {nome}")

with driver.session() as session:
    for node in modelo["nodes"]:
        session.execute_write(criar_constraints, node)

driver.close()
print("\n✅ Schema criado com sucesso!")