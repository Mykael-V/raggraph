import os
import json
import sys
from typing import List, Optional
from pydantic import BaseModel, Field
from pypdf import PdfReader
from neo4j import GraphDatabase
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

if not os.getenv("GEMINI_API_KEY"):
    print("❌ Erro: GEMINI_API_KEY não encontrada no seu arquivo .env")
    sys.exit(1)

client = genai.Client()

# =====================================================================
# 1. Definição Estrita do Esquema Pydantic para o Domínio Criminal (mapa2.json)
# =====================================================================

class JuizSchema(BaseModel):
    id: int = Field(description="ID numérico único que identifica o Juiz (inventar número se não houver)")
    nome: str = Field(description="Nome completo do juiz que atua no caso")
    vari: Optional[str] = Field(None, description="Vara judicial de atuação do juiz (ex: 1ª Vara Criminal)")
    forum: Optional[str] = Field(None, description="Fórum de atuação (ex: Fórum do Recife)")
    email: Optional[str] = Field(None, description="E-mail funcional do juiz")
    odata_inicio_mandato: Optional[str] = Field(None, description="Data de início do mandato do juiz (AAAA-MM-DD)")

class DecisaoSchema(BaseModel):
    id: int = Field(description="ID numérico único da Decisão (inventar número se não houver)")
    tipo: str = Field(description="Tipo exato da decisão (ex: Recebimento de Denúncia, Decisão Interlocutória)")
    texto: Optional[str] = Field(None, description="Teor descritivo ou resumo do texto da decisão")
    data: Optional[str] = Field(None, description="Data em que a decisão foi proferida (AAAA-MM-DD)")
    numero_processo: Optional[str] = Field(None, description="Número do processo criminal relacionado")
    fundamentacao: Optional[str] = Field(None, description="Fundamentação jurídica do magistrado")

class DenunciaSchema(BaseModel):
    id: int = Field(description="ID numérico único da Denúncia (inventar número se não houver)")
    numero_processo: str = Field(description="Número exato do processo criminal relacionado")
    data_apresentacao: Optional[str] = Field(None, description="Data em que o Ministério Público ofereceu a denúncia (AAAA-MM-DD)")
    promotor: Optional[str] = Field(None, description="Nome do promotor de justiça responsável pela denúncia")
    acusado_nome: Optional[str] = Field(None, description="Nome completo do acusado/réu denunciado")
    texto: Optional[str] = Field(None, description="Texto resumido da peça de denúncia e imputação de fatos")
    status: Optional[str] = Field(None, description="Status atual da denúncia (ex: Oferecida, Recebida, Julgada)")

class SentencaSchema(BaseModel):
    id: int = Field(description="ID numérico único da Sentença (inventar número se não houver)")
    numero_processo: str = Field(description="Número exato do processo criminal relacionado")
    data: Optional[str] = Field(None, description="Data em que a sentença foi publicada/proferida (AAAA-MM-DD)")
    tipo: Optional[str] = Field(None, description="Tipo de sentença (ex: Condenatória, Absolutória)")
    texto: Optional[str] = Field(None, description="Teor resumido do dispositivo final da sentença")
    condenacao: bool = Field(description="Booleano indicando se houve condenação (True) ou se houve absolvição (False)")
    pena: Optional[str] = Field(None, description="Pena final estipulada pelo juiz se houver condenação (ex: '6 anos de reclusão')")
    fundamentacao: Optional[str] = Field(None, description="Fundamentação sucinta adotada pelo juiz")

class CrimeSchema(BaseModel):
    id: int = Field(description="ID numérico único do Crime (inventar número se não houver)")
    nome: str = Field(description="Nome do crime imputado (ex: Roubo Majorado, Homicídio Qualificado)")
    codigo_penal: Optional[str] = Field(None, description="Artigo do Código Penal infringido (ex: Art. 157, § 2º)")
    Descricao: Optional[str] = Field(None, description="Breve descrição dos elementos típicos do crime imputado")
    pena_minima: Optional[str] = Field(None, description="Pena mínima abstrata abstrata prevista na lei (ex: '4 anos')")
    pena_maxima: Optional[str] = Field(None, description="Pena máxima abstrata abstrata prevista na lei (ex: '10 anos')")
    tipo: Optional[str] = Field(None, description="Classificação do crime (ex: Crime contra o Patrimônio)")

# Esquemas de Relacionamentos com propriedades tipadas
class ProferiuDecisaoRel(BaseModel):
    juiz_id: int = Field(description="ID do Juiz")
    decisao_id: int = Field(description="ID da Decisão")
    data: Optional[str] = Field(None, description="Data em que a decisão foi proferida (AAAA-MM-DD)")

class ProferiuSentencaRel(BaseModel):
    juiz_id: int = Field(description="ID do Juiz")
    sentenca_id: int = Field(description="ID da Sentença")
    data: Optional[str] = Field(None, description="Data em que a sentença foi proferida (AAAA-MM-DD)")

class DadoPorRel(BaseModel):
    decisao_id: int = Field(description="ID da Decisão")
    denuncia_id: int = Field(description="ID da Denúncia")
    data: Optional[str] = Field(None, description="Data do ato (AAAA-MM-DD)")
    resultado: Optional[str] = Field(None, description="Resultado da decisão sobre a denúncia (ex: 'Recebimento')")

class ResultadoEmRel(BaseModel):
    denuncia_id: int = Field(description="ID da Denúncia")
    sentenca_id: int = Field(description="ID da Sentença")
    tempo_processo_dias: Optional[int] = Field(None, description="Duração total do processo criminal em dias desde a denúncia")

class ConfiguraRel(BaseModel):
    denuncia_id: int = Field(description="ID da Denúncia")
    crime_id: int = Field(description="ID do Crime")
    qualificacao: Optional[str] = Field(None, description="Qualificação jurídica atribuída pelo promotor (ex: Qualificado)")
    circunstancias: Optional[str] = Field(None, description="Circunstâncias do fato imputado (ex: Repouso Noturno)")

class EstabeleceuRel(BaseModel):
    sentenca_id: int = Field(description="ID da Sentença")
    crime_id: int = Field(description="ID do Crime")
    enquadramento: Optional[str] = Field(None, description="Artigo definitivo adotado na sentença")
    agravantes: Optional[str] = Field(None, description="Agravantes identificadas")
    atenuantes: Optional[str] = Field(None, description="Atenuantes identificadas")

class CompreendidoEmRel(BaseModel):
    decisao_id: int = Field(description="ID da Decisão")
    crime_id: int = Field(description="ID do Crime")
    motivo: Optional[str] = Field(None, description="Motivo de enquadramento ou desclassificação na decisão")

# Agrupador Final do Grafo Criminal
class ExtrairGrafoCriminal(BaseModel):
    juizes: List[JuizSchema] = Field(default=[], description="Juízes extraídos do documento")
    decisoes: List[DecisaoSchema] = Field(default=[], description="Decisões judiciais extraídas")
    denuncias: List[DenunciaSchema] = Field(default=[], description="Petições de denúncias oferecidas")
    sentencas: List[SentencaSchema] = Field(default=[], description="Sentenças criminais extraídas")
    crimes: List[CrimeSchema] = Field(default=[], description="Crimes que fazem parte do caso")
    
    # Lista de Relacionamentos do mapa2.json
    proferiu_decisoes: List[ProferiuDecisaoRel] = Field(default=[], description="Associação Juiz -> PROFERIU -> Decisao")
    proferiu_sentencas: List[ProferiuSentencaRel] = Field(default=[], description="Associação Juiz -> PROFERIU -> Sentenca")
    dados_por: List[DadoPorRel] = Field(default=[], description="Associação Decisao -> DADO_POR -> Denuncia")
    resultados_em: List[ResultadoEmRel] = Field(default=[], description="Associação Denuncia -> RESULTADO_EM -> Sentenca")
    configuracoes: List[ConfiguraRel] = Field(default=[], description="Associação Denuncia -> CONFIGURA -> Crime")
    estabelecimentos: List[EstabeleceuRel] = Field(default=[], description="Associação Sentenca -> ESTALECEU -> Crime")
    compreendidos_em: List[CompreendidoEmRel] = Field(default=[], description="Associação Decisao -> COMPREENDIDO_EM -> Crime")


# =====================================================================
# 2. Leitura do PDF
# =====================================================================
def extrair_texto_pdf(caminho_pdf: str) -> str:
    print(f"📖 Lendo PDF: {os.path.basename(caminho_pdf)}...")
    reader = PdfReader(caminho_pdf)
    return "\n".join([page.extract_text() or "" for page in reader.pages])


# =====================================================================
# 3. Chamada ao Gemini (Com Pydantic Estrito para mapa2.json)
# =====================================================================
def extrair_dados_com_gemini(texto: str) -> dict:
    print("🤖 Gemini extraindo dados criminais com Pydantic estrito (gemini-2.5-flash)...")
    
    prompt = f"""
    Você é um assistente especialista em direito penal brasileiro.
    Analise o texto do processo criminal abaixo e extraia TODAS as informações preenchendo as entidades
    e conexões de forma exata e estruturada de acordo com o esquema fornecido.
    
    ATENÇÃO:
    - O nome do Juiz deve ser o nome real do juiz (nunca misture com fórum ou e-mail).
    - Mapeie corretamente os crimes citados no texto (como Roubo, Furto, Tráfico de Drogas).
    - Crie IDs numéricos únicos inteiros fictícios para as entidades que você identificar.
    
    Texto do Processo Criminal:
    {texto}
    """
    
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ExtrairGrafoCriminal,
            temperature=0.1
        )
    )
    return json.loads(response.text)


# =====================================================================
# 4. Ingestão no Neo4j (Fidelidade Absoluta a mapa2.json)
# =====================================================================
def salvar_no_neo4j(d: dict):
    print("⚡ Conectando ao Neo4j para gravação do Sistema Criminal...")
    driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI"),
        auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
    )
    
    def realizar_transacao(tx):
        # 1. Ingestão de Nós
        # Juiz
        for juiz in d.get("juizes", []):
            tx.run("""
                MERGE (n:Juiz {id: toInteger($j.id)})
                ON CREATE SET 
                    n.nome = $j.nome, n.vari = $j.vari, n.forum = $j.forum,
                    n.email = $j.email, n.odata_inicio_mandato = date($j.odata_inicio_mandato)
            """, j=juiz)

        # Decisão
        for dec in d.get("decisoes", []):
            tx.run("""
                MERGE (n:Decisao {id: toInteger($d.id)})
                ON CREATE SET 
                    n.tipo = $d.tipo, n.texto = $d.texto, n.data = date($d.data),
                    n.numero_processo = $d.numero_processo, n.fundamentacao = $d.fundamentacao
            """, d=dec)

        # Denúncia
        for den in d.get("denuncias", []):
            tx.run("""
                MERGE (n:Denuncia {id: toInteger($d.id)})
                ON CREATE SET 
                    n.numero_processo = $d.numero_processo, n.data_apresentacao = date($d.data_apresentacao),
                    n.promotor = $d.promotor, n.acusado_nome = $d.acusado_nome,
                    n.texto = $d.texto, n.status = $d.status
            """, d=den)

        # Sentença
        for sen in d.get("sentencas", []):
            tx.run("""
                MERGE (n:Sentenca {id: toInteger($s.id)})
                ON CREATE SET 
                    n.numero_processo = $s.numero_processo, n.data = date($s.data),
                    n.tipo = $s.tipo, n.texto = $s.texto, n.condenacao = $s.condenacao,
                    n.pena = $s.pena, n.fundamentacao = $s.fundamentacao
            """, s=sen)

        # Crime
        for crime in d.get("crimes", []):
            tx.run("""
                MERGE (n:Crime {id: toInteger($c.id)})
                ON CREATE SET 
                    n.nome = $c.nome, n.codigo_penal = $c.codigo_penal,
                    n.Descricao = $c.Descricao, n.pena_minima = $c.pena_minima,
                    n.pena_maxima = $c.pena_maxima, n.tipo = $c.tipo
            """, c=crime)

        # 2. Ingestão de Relacionamentos
        # Juiz -> PROFERIU -> Decisao
        for r in d.get("proferiu_decisoes", []):
            tx.run("""
                MATCH (a:Juiz {id: toInteger($r.juiz_id)})
                MATCH (b:Decisao {id: toInteger($r.decisao_id)})
                MERGE (a)-[rel:PROFERIU]->(b)
                ON CREATE SET rel.data = date($r.data)
            """, r=r)

        # Juiz -> PROFERIU -> Sentenca
        for r in d.get("proferiu_sentencas", []):
            tx.run("""
                MATCH (a:Juiz {id: toInteger($r.juiz_id)})
                MATCH (b:Sentenca {id: toInteger($r.sentenca_id)})
                MERGE (a)-[rel:PROFERIU]->(b)
                ON CREATE SET rel.data = date($r.data)
            """, r=r)

        # Decisao -> DADO_POR -> Denuncia
        for r in d.get("dados_por", []):
            tx.run("""
                MATCH (a:Decisao {id: toInteger($r.decisao_id)})
                MATCH (b:Denuncia {id: toInteger($r.denuncia_id)})
                MERGE (a)-[rel:DADO_POR]->(b)
                ON CREATE SET rel.data = date($r.data), rel.resultado = $r.resultado
            """, r=r)

        # Denuncia -> RESULTADO_EM -> Sentenca
        for r in d.get("resultados_em", []):
            tx.run("""
                MATCH (a:Denuncia {id: toInteger($r.denuncia_id)})
                MATCH (b:Sentenca {id: toInteger($r.sentenca_id)})
                MERGE (a)-[rel:RESULTADO_EM]->(b)
                ON CREATE SET rel.tempo_processo_dias = toInteger($r.tempo_processo_dias)
            """, r=r)

        # Denuncia -> CONFIGURA -> Crime
        for r in d.get("configuracoes", []):
            tx.run("""
                MATCH (a:Denuncia {id: toInteger($r.denuncia_id)})
                MATCH (b:Crime {id: toInteger($r.crime_id)})
                MERGE (a)-[rel:CONFIGURA]->(b)
                ON CREATE SET rel.qualificacao = $r.qualificacao, rel.circunstancias = $r.circunstancias
            """, r=r)

        # Sentenca -> ESTALECEU -> Crime
        for r in d.get("estabelecimentos", []):
            tx.run("""
                MATCH (a:Sentenca {id: toInteger($r.sentenca_id)})
                MATCH (b:Crime {id: toInteger($r.crime_id)})
                MERGE (a)-[rel:ESTALECEU]->(b)
                ON CREATE SET rel.enquadramento = $r.enquadramento, rel.agravantes = $r.agravantes, rel.atenuantes = $r.atenuantes
            """, r=r)

        # Decisao -> COMPREENDIDO_EM -> Crime
        for r in d.get("compreendidos_em", []):
            tx.run("""
                MATCH (a:Decisao {id: toInteger($r.decisao_id)})
                MATCH (b:Crime {id: toInteger($r.crime_id)})
                MERGE (a)-[rel:COMPREENDIDO_EM]->(b)
                ON CREATE SET rel.motivo = $r.motivo
            """, r=r)

    with driver.session() as session:
        session.execute_write(realizar_transacao)
    
    driver.close()
    print("✅ Ingestão Criminal no Neo4j concluída!")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("💡 Uso: uv run python ingestao_criminal.py <caminho_do_pdf>")
        sys.exit(1)
        
    caminho_pdf = sys.argv[1]
    try:
        texto = extrair_texto_pdf(caminho_pdf)
        dados_grafo = extrair_dados_com_gemini(texto)
        salvar_no_neo4j(dados_grafo)
        print("\n🎉 Processo Criminal carregado com perfeição!")
    except Exception as e:
        print(f"\n❌ Erro: {str(e)}")
        sys.exit(1)
