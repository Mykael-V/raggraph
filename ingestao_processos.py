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
# 1. Definição Estrita do Esquema Pydantic (O Jeito de Produção Sem Erros)
# =====================================================================

class ProcessoSchema(BaseModel):
    numero: str = Field(description="Número do processo judicial (ex: 1002345-67.2026.8.26.0100)")
    tipo_acao: str = Field(description="Tipo de ação (ex: Cobrança, Execução, Monitória)")
    assunto: str = Field(description="Assunto principal (ex: Inadimplemento Contratual)")
    valor_causa: float = Field(description="Valor monetário atribuído à causa")
    comarca: str = Field(description="Comarca ou cidade de julgamento (ex: Recife, Camaragibe)")
    vara: str = Field(description="Vara judicial de julgamento (ex: 2ª Vara Cível)")
    tribunal: str = Field(description="Tribunal de julgamento (ex: TJPE, TJSP)")
    data_ajuizamento: str = Field(description="Data de início/ajuizamento do processo (AAAA-MM-DD)")

class PessoaSchema(BaseModel):
    nome: str = Field(description="Nome completo da pessoa física, jurídica ou advogado (ex: João da Silva, Banco Alfa S/A)")
    tipo: str = Field(description="Tipo exato da pessoa. Deve ser um destes: FISICA, JURIDICA, ADVOGADO, OUTRO")
    documento: str = Field(description="CPF, CNPJ ou registro da OAB que identifica unicamente a pessoa")
    oab: Optional[str] = Field(None, description="Número de registro da OAB se for advogado (ex: 123456)")
    endereco: Optional[str] = Field(None, description="Endereço residencial ou comercial da pessoa")
    cidade: Optional[str] = Field(None, description="Cidade onde a pessoa reside ou atua")
    uf: Optional[str] = Field(None, description="Estado (ex: PE, SP)")

class ContratoSchema(BaseModel):
    id: str = Field(description="Identificador único ou número do contrato/relação de fundo (ex: CONTR-2025-099)")
    tipo: str = Field(description="Tipo de contrato (ex: Prestação de Serviços, Locação)")
    valor_total: float = Field(description="Valor total pactuado no contrato")
    parcelas: int = Field(description="Quantidade total de parcelas pactuadas")
    juros_mora: float = Field(description="Taxa de juros de mora pactuada (em %)")
    indice_correcao: str = Field(description="Índice de correção monetária pactuado (ex: IPCA, IGPM)")
    data_inicio: str = Field(description="Data de início do contrato (AAAA-MM-DD)")
    data_fim: str = Field(description="Data de término do contrato (AAAA-MM-DD)")

class ServicoSchema(BaseModel):
    id: str = Field(description="ID único do serviço ou produto objeto do contrato (ex: SERV-TI-01)")
    descricao: str = Field(description="Descrição detalhada do serviço prestado")
    area: str = Field(description="Área de atuação (ex: Tecnologia da Informação)")
    setor_cliente: str = Field(description="Setor do cliente (ex: Serviços Bancários)")

class PeticaoSchema(BaseModel):
    id: str = Field(description="ID único da petição ou peça processual (ex: PET-INI-01)")
    tipo: str = Field(description="Tipo exato de petição. Deve ser um destes: INICIAL, CONTESTACAO, REPLICA, RECURSO, OUTRA")
    data: str = Field(description="Data de protocolo da peça (AAAA-MM-DD)")
    resumo: str = Field(description="Breve resumo do conteúdo ou pedidos da petição")
    fonte: str = Field(description="Fonte da petição (ex: E-Saj, PJe)")

class ArtigoDeLeiSchema(BaseModel):
    codigo: str = Field(description="Nome do código ou lei citada (ex: Código Civil, CPC)")
    artigo: str = Field(description="Número do artigo citado (ex: Art. 389, Art. 475-J)")
    paragrafo: Optional[str] = Field(None, description="Parágrafo citado, se houver")
    inciso: Optional[str] = Field(None, description="Inciso citado, se houver")
    descricao: str = Field(description="Texto ou resumo explicativo do artigo citado")

class DecisaoSchema(BaseModel):
    id: str = Field(description="ID único da decisão ou despacho judicial (ex: DEC-DESP-01)")
    tipo: str = Field(description="Tipo de decisão. Deve ser um destes: SENTENCA, DESPACHO, INTERLOCUTORIA, ACORDAO, OUTRA")
    data: str = Field(description="Data da decisão (AAAA-MM-DD)")
    resultado: str = Field(description="Resultado da decisão (ex: Julgado Procedente, Citação Deferida)")
    resumo: str = Field(description="Resumo do comando ou fundamentação da decisão")

class MovimentoProcessualSchema(BaseModel):
    id: str = Field(description="ID único do movimento processual (ex: MOV-01)")
    data: str = Field(description="Data do andamento (AAAA-MM-DD)")
    descricao: str = Field(description="Descrição detalhada do andamento")
    codigo_sistema: str = Field(description="Código de controle do movimento no sistema do tribunal")

class CreditoSchema(BaseModel):
    id: str = Field(description="ID único do crédito ou parcela cobrada (ex: CRED-PARC-09)")
    valor_principal: float = Field(description="Valor principal cobrado da dívida")
    juros_mora: float = Field(description="Valor correspondente a juros calculados")
    correcao: float = Field(description="Valor correspondente à correção monetária")
    data_vencimento: str = Field(description="Data de vencimento original da obrigação (AAAA-MM-DD)")
    status: str = Field(description="Status exato da obrigação. Deve ser um destes: PAGO, NAO_PAGO, PARCIAL")

class TemaSchema(BaseModel):
    nome: str = Field(description="Nome do tema principal jurídico discutido (ex: Direito das Obrigações)")
    descricao: str = Field(description="Explicação ou enquadramento jurídico do tema")

# Definições específicas de Relacionamentos para ligar chaves corretas
class AutorRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo que origina a ação")
    pessoa_documento: str = Field(description="Documento (CPF/CNPJ) da Pessoa que é AUTOR do processo")

class ReuRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo que origina a ação")
    pessoa_documento: str = Field(description="Documento (CPF/CNPJ) da Pessoa que é RÉU do processo")

class RepresentadoRel(BaseModel):
    cliente_documento: str = Field(description="Documento (CPF/CNPJ) do Cliente")
    advogado_documento: str = Field(description="Documento/OAB do Advogado que o representa")

class DecorreDeRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo")
    contrato_id: str = Field(description="ID do Contrato do qual o processo decorre")

class TemObjetoRel(BaseModel):
    contrato_id: str = Field(description="ID do Contrato")
    servico_id: str = Field(description="ID do Serviço contratado")

class TemPeticaoRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo")
    peticao_id: str = Field(description="ID da Petição ligada ao processo")

class MencionaArtigoRel(BaseModel):
    peticao_id: str = Field(description="ID da Petição")
    artigo_codigo: str = Field(description="Nome do código/lei (ex: Código Civil)")
    artigo_artigo: str = Field(description="Número do artigo (ex: Art. 389)")

class TrataDeRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo")
    tema_nome: str = Field(description="Nome do Tema jurídico principal")

class TemDecisaoRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo")
    decisao_id: str = Field(description="ID da Decisão proferida no processo")

class TemMovimentoRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo")
    movimento_id: str = Field(description="ID do Movimento processual")

class CobraRel(BaseModel):
    processo_numero: str = Field(description="Número do Processo")
    credito_id: str = Field(description="ID do Crédito cobrado na ação")

class GeraRel(BaseModel):
    contrato_id: str = Field(description="ID do Contrato")
    credito_id: str = Field(description="ID do Crédito gerado pelo contrato")

# Agrupador do Grafo Completo
class ExtrairGrafoProcesso(BaseModel):
    processo: ProcessoSchema = Field(description="Informações do Processo judicial principal")
    pessoas: List[PessoaSchema] = Field(description="Pessoas envolvidas na ação")
    contratos: List[ContratoSchema] = Field(description="Contratos ou relações de fundo envolvidos")
    servicos: List[ServicoSchema] = Field(description="Serviços ou objetos dos contratos")
    peticoes: List[PeticaoSchema] = Field(description="Petições e peças processuais")
    artigos: List[ArtigoDeLeiSchema] = Field(description="Dispositivos legais de lei citados")
    decisoes: List[DecisaoSchema] = Field(description="Decisões judiciais tomadas")
    movimentos: List[MovimentoProcessualSchema] = Field(description="Movimentações do processo")
    creditos: List[CreditoSchema] = Field(description="Créditos e valores financeiros sendo cobrados")
    temas: List[TemaSchema] = Field(description="Temas e assuntos jurídicos")
    
    # Relações estritas baseadas no mapa.json
    autores: List[AutorRel] = Field(description="Relações indicando o AUTOR do processo")
    reus: List[ReuRel] = Field(description="Relações indicando o REU do processo")
    representados: List[RepresentadoRel] = Field(description="Relações indicando quem é REPRESENTADO_POR advogado")
    decorre_de_contratos: List[DecorreDeRel] = Field(description="Relações indicando que o processo DECORRE_DE contrato")
    contrato_tem_objeto: List[TemObjetoRel] = Field(description="Relações indicando que o contrato TEM_OBJETO serviço")
    processo_tem_peticao: List[TemPeticaoRel] = Field(description="Relações indicando que o processo TEM_PETICAO")
    peticao_menciona_artigo: List[MencionaArtigoRel] = Field(description="Relações indicando que a petição MENCIONA_ARTIGO lei")
    processo_trata_de_tema: List[TrataDeRel] = Field(description="Relações de que o processo TRATA_DE tema")
    processo_tem_decisao: List[TemDecisaoRel] = Field(description="Relações de que o processo TEM_DECISAO")
    processo_tem_movimento: List[TemMovimentoRel] = Field(description="Relações de que o processo TEM_MOVIMENTO")
    processo_cobra_credito: List[CobraRel] = Field(description="Relações de que o processo COBRA credito")
    contrato_gera_credito: List[GeraRel] = Field(description="Relações de que o contrato GERA credito")


# =====================================================================
# 2. Leitura do PDF
# =====================================================================
def extrair_texto_pdf(caminho_pdf: str) -> str:
    print(f"📖 Lendo PDF: {os.path.basename(caminho_pdf)}...")
    reader = PdfReader("/processos/acordo_de_pensao")
    return "\n".join([page.extract_text() or "" for page in reader.pages])


# =====================================================================
# 3. Chamada ao Gemini (Com Pydantic Estrito de Produção)
# =====================================================================
def extrair_dados_com_gemini(texto: str) -> dict:
    print("🤖 Gemini extraindo dados com Pydantic estrito (gemini-2.5-flash)...")
    
    prompt = f"""
    Você é um assistente jurídico especialista em análise de petições e processos.
    Sua tarefa é ler o texto do processo abaixo e preencher RIGOROSAMENTE todas as propriedades
    das entidades jurídicas e seus relacionamentos específicos.
    
    ATENÇÃO: Extraia apenas o que estiver fundamentado no texto. Garanta que:
    1. Os nomes de Pessoas sejam seus nomes reais (ex: 'João da Silva' e não cidades ou OABs).
    2. Os documentos de Pessoas sejam seus CPFs/CNPJs ou números de OAB reais encontrados.
    3. As chaves de ID dos contratos, petições, decisões e créditos sejam identificadores únicos.
    
    Texto do Processo:
    {texto}
    """
    
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ExtrairGrafoProcesso,
            temperature=0.1
        )
    )
    return json.loads(response.text)


# =====================================================================
# 4. Ingestão Estrita no Neo4j
# =====================================================================
def salvar_no_neo4j(d: dict):
    print("⚡ Conectando ao Neo4j para gravação estrita...")
    driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI"),
        auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
    )
    
    def realizar_transacao(tx):
        # 1. Inserção de Nós
        # Processo
        tx.run("""
            MERGE (n:Processo {numero: $p.numero})
            ON CREATE SET 
                n.tipo_acao = $p.tipo_acao, n.assunto = $p.assunto,
                n.valor_causa = toFloat($p.valor_causa), n.comarca = $p.comarca,
                n.vara = $p.vara, n.tribunal = $p.tribunal, n.data_ajuizamento = date($p.data_ajuizamento)
        """, p=d["processo"])

        # Pessoas
        for p in d.get("pessoas", []):
            tx.run("""
                MERGE (n:Pessoa {documento: $p.documento})
                ON CREATE SET 
                    n.nome = $p.nome, n.tipo = $p.tipo, n.oab = $p.oab,
                    n.endereco = $p.endereco, n.cidade = $p.cidade, n.uf = $p.uf
            """, p=p)

        # Contratos
        for c in d.get("contratos", []):
            tx.run("""
                MERGE (n:Contrato {id: $c.id})
                ON CREATE SET 
                    n.tipo = $c.tipo, n.valor_total = toFloat($c.valor_total),
                    n.parcelas = toInteger($c.parcelas), n.juros_mora = toFloat($c.juros_mora),
                    n.indice_correcao = $c.indice_correcao, n.data_inicio = date($c.data_inicio),
                    n.data_fim = date($c.data_fim)
            """, c=c)

        # Serviços
        for s in d.get("servicos", []):
            tx.run("""
                MERGE (n:Servico {id: $s.id})
                ON CREATE SET n.descricao = $s.descricao, n.area = $s.area, n.setor_cliente = $s.setor_cliente
            """, s=s)

        # Petições
        for pet in d.get("peticoes", []):
            tx.run("""
                MERGE (n:Peticao {id: $pet.id})
                ON CREATE SET n.tipo = $pet.tipo, n.data = date($pet.data), n.resumo = $pet.resumo, n.fonte = $pet.fonte
            """, pet=pet)

        # Artigos de Lei
        for art in d.get("artigos", []):
            tx.run("""
                MERGE (n:ArtigoDeLei {codigo: $art.codigo, artigo: $art.artigo})
                ON CREATE SET n.paragrafo = $art.paragrafo, n.inciso = $art.inciso, n.descricao = $art.descricao
            """, art=art)

        # Decisões
        for dec in d.get("decisoes", []):
            tx.run("""
                MERGE (n:Decisao {id: $dec.id})
                ON CREATE SET n.tipo = $dec.tipo, n.data = date($dec.data), n.resultado = $dec.resultado, n.resumo = $dec.resumo
            """, dec=dec)

        # Movimentos Processuais
        for mov in d.get("movimentos", []):
            tx.run("""
                MERGE (n:MovimentoProcessual {id: $mov.id})
                ON CREATE SET n.data = date($mov.data), n.descricao = $mov.descricao, n.codigo_sistema = $mov.codigo_sistema
            """, mov=mov)

        # Créditos
        for cred in d.get("creditos", []):
            tx.run("""
                MERGE (n:Credito {id: $cred.id})
                ON CREATE SET 
                    n.valor_principal = toFloat($cred.valor_principal), n.juros_mora = toFloat($cred.juros_mora),
                    n.correcao = toFloat($cred.correcao), n.data_vencimento = date($cred.data_vencimento), n.status = $cred.status
            """, cred=cred)

        # Temas
        for tema in d.get("temas", []):
            tx.run("""
                MERGE (n:Tema {nome: $t.nome})
                ON CREATE SET n.descricao = $t.descricao
            """, t=tema)

        # 2. Inserção de Relacionamentos
        # AUTOR
        for r in d.get("autores", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Pessoa {documento: $r.pessoa_documento})
                MERGE (a)-[:AUTOR]->(b)
            """, r=r)

        # REU
        for r in d.get("reus", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Pessoa {documento: $r.pessoa_documento})
                MERGE (a)-[:REU]->(b)
            """, r=r)

        # REPRESENTADO_POR
        for r in d.get("representados", []):
            tx.run("""
                MATCH (a:Pessoa {documento: $r.cliente_documento})
                MATCH (b:Pessoa {documento: $r.advogado_documento})
                MERGE (a)-[:REPRESENTADO_POR]->(b)
            """, r=r)

        # DECORRE_DE
        for r in d.get("decorre_de_contratos", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Contrato {id: $r.contrato_id})
                MERGE (a)-[:DECORRE_DE]->(b)
            """, r=r)

        # TEM_OBJETO
        for r in d.get("contrato_tem_objeto", []):
            tx.run("""
                MATCH (a:Contrato {id: $r.contrato_id})
                MATCH (b:Servico {id: $r.servico_id})
                MERGE (a)-[:TEM_OBJETO]->(b)
            """, r=r)

        # TEM_PETICAO
        for r in d.get("processo_tem_peticao", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Peticao {id: $r.peticao_id})
                MERGE (a)-[:TEM_PETICAO]->(b)
            """, r=r)

        # MENCIONA_ARTIGO
        for r in d.get("peticao_menciona_artigo", []):
            tx.run("""
                MATCH (a:Peticao {id: $r.peticao_id})
                MATCH (b:ArtigoDeLei {codigo: $r.artigo_codigo, artigo: $r.artigo_artigo})
                MERGE (a)-[:MENCIONA_ARTIGO]->(b)
            """, r=r)

        # TRATA_DE
        for r in d.get("processo_trata_de_tema", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Tema {nome: $r.tema_nome})
                MERGE (a)-[:TRATA_DE]->(b)
            """, r=r)

        # TEM_DECISAO
        for r in d.get("processo_tem_decisao", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Decisao {id: $r.decisao_id})
                MERGE (a)-[:TEM_DECISAO]->(b)
            """, r=r)

        # TEM_MOVIMENTO
        for r in d.get("processo_tem_movimento", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:MovimentoProcessual {id: $r.movimento_id})
                MERGE (a)-[:TEM_MOVIMENTO]->(b)
            """, r=r)

        # COBRA
        for r in d.get("processo_cobra_credito", []):
            tx.run("""
                MATCH (a:Processo {numero: $r.processo_numero})
                MATCH (b:Credito {id: $r.credito_id})
                MERGE (a)-[:COBRA]->(b)
            """, r=r)

        # GERA
        for r in d.get("contrato_gera_credito", []):
            tx.run("""
                MATCH (a:Contrato {id: $r.contrato_id})
                MATCH (b:Credito {id: $r.credito_id})
                MERGE (a)-[:GERA]->(b)
            """, r=r)

    with driver.session() as session:
        session.execute_write(realizar_transacao)
    
    driver.close()
    print("✅ Ingestão estrita no Neo4j concluída com sucesso!")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("💡 Uso: uv run python ingestao_processos.py <caminho_do_pdf>")
        sys.exit(1)
        
    caminho_pdf = sys.argv[1]
    try:
        texto = extrair_texto_pdf(caminho_pdf)
        dados_grafo = extrair_dados_com_gemini(texto)
        salvar_no_neo4j(dados_grafo)
        print("\n🎉 Tudo pronto!")
    except Exception as e:
        print(f"\n❌ Erro: {str(e)}")
        sys.exit(1)
