"""App público: alarme de não-conformidade com os indicadores do próprio usuário."""
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import anthropic
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import alarme

# Limites de uso: o app é público e cada execução gasta créditos da chave do autor.
MAX_INDICADORES = 15
MAX_CAMPO = 400
MAX_NUMERO = 1e12
MAX_POR_SESSAO = 5
MAX_POR_DIA = 100  # somando todos os visitantes; zera se o app reiniciar

TEXTOS = ["id", "area", "nome", "unidade", "destinatario", "contexto"]
COLUNAS = ["id", "area", "nome", "valor", "regra", "limite", "unidade", "destinatario",
           "contexto"]
REGRAS = {"máximo": "max", "mínimo": "min"}


def ler_chave():
    """st.secrets primeiro; localmente, cai para o .env."""
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except (KeyError, FileNotFoundError):
        load_dotenv(alarme.PASTA / ".env")
        return os.environ.get("ANTHROPIC_API_KEY", "")


@st.cache_resource
def contador():
    return {"dia": None, "usos": 0, "trava": threading.Lock()}


def reservar_execucao():
    """Conta a execução nos limites. Devolve o motivo da recusa, ou None."""
    if st.session_state.get("usos", 0) >= MAX_POR_SESSAO:
        return f"Limite de {MAX_POR_SESSAO} análises por sessão atingido."
    c = contador()
    with c["trava"]:
        if c["dia"] != date.today():
            c["dia"], c["usos"] = date.today(), 0
        if c["usos"] >= MAX_POR_DIA:
            return "Limite diário do app atingido. Tente de novo amanhã."
        c["usos"] += 1
    st.session_state["usos"] = st.session_state.get("usos", 0) + 1
    return None


def ler_indicadores(tabela):
    """Tabela editada -> (indicadores, erro). Ignora linhas totalmente vazias."""
    indicadores = []
    for n, linha in enumerate(tabela.to_dict("records"), 1):
        i = {c: "" if pd.isna(linha[c]) else str(linha[c]).strip() for c in TEXTOS}
        numeros = [linha["valor"], linha["limite"]]
        if not any(i.values()) and all(pd.isna(v) for v in numeros):
            continue
        if not i["nome"]:
            return [], f"Linha {n}: informe o nome do indicador."
        if any(pd.isna(v) for v in numeros) or linha["regra"] not in REGRAS:
            return [], f"Linha {n} ({i['nome'][:60]}): preencha valor, regra e limite."
        if any(abs(v) > MAX_NUMERO for v in numeros):
            return [], f"Linha {n}: número grande demais; use uma unidade maior (mil, milhões)."
        if any(len(v) > MAX_CAMPO for v in i.values()):
            return [], f"Linha {n}: cada campo de texto aceita até {MAX_CAMPO} caracteres."
        indicadores.append({
            **i, "id": i["id"] or f"IND-{n:02d}", "area": i["area"] or "Geral",
            "destinatario": i["destinatario"] or "Responsável pelo indicador",
            "contexto": i["contexto"] or "Não informado.",
            "valor": float(linha["valor"]), "limite": float(linha["limite"]),
            "regra": REGRAS[linha["regra"]]})
    if not indicadores:
        return [], "Preencha pelo menos um indicador ou clique em Carregar exemplo."
    if len(indicadores) > MAX_INDICADORES:
        return [], f"São {len(indicadores)} indicadores; o limite é {MAX_INDICADORES}."
    return indicadores, None


def compor_alertas(violacoes, criterios):
    """Roda alarme.compor_alerta para cada violação, em paralelo."""
    cliente = anthropic.Anthropic(api_key=ler_chave())
    with ThreadPoolExecutor(max_workers=4) as fila:
        return alarme.ordenar(fila.map(
            lambda i: alarme.compor_alerta(cliente, i, criterios), violacoes))


def tabela_vazia():
    vazia = pd.DataFrame([dict.fromkeys(COLUNAS)] * 3, columns=COLUNAS).astype("object")
    return vazia.astype({"valor": "float64", "limite": "float64"})


def tabela_exemplo():
    nomes = {v: k for k, v in REGRAS.items()}
    return pd.DataFrame([{**i, "regra": nomes[i["regra"]], "valor": float(i["valor"]),
                          "limite": float(i["limite"])} for i in alarme.INDICADORES],
                        columns=COLUNAS)


def carregar_exemplo():
    st.session_state["empresa"] = alarme.EMPRESA
    st.session_state["tabela"] = tabela_exemplo()
    st.session_state["versao"] = st.session_state.get("versao", 0) + 1  # refaz o editor
    for nome, texto in alarme.CRITERIOS.items():
        st.session_state[f"criterio_{nome}"] = texto
    st.session_state.pop("resultado", None)


# ---------- Página ----------

st.set_page_config(page_title="Alarme de não-conformidade", page_icon="🚨", layout="wide")
st.title("Alarme de não-conformidade")
st.write("Informe seus indicadores e limites. O **código** verifica quais violaram o limite; "
         "a **IA** qualifica a severidade e redige o alerta de cada um.")

with st.expander("Como funciona"):
    st.markdown(f"""
**Método.** É um monitoramento por exceção: só o que sai do limite gera alerta.
1. O código compara valor e limite. Máximo: viola se o valor for maior. Mínimo: viola se for
   menor. Exatamente no limite conta como conforme.
2. Para cada violação, o Claude Haiku (`{alarme.MODELO}`), sem busca na web, define a severidade
   pelos critérios informados e redige resumo, impacto provável e ação recomendada.
3. O código confere se o resumo cita o valor e o limite certos e avisa quando não cita. Se a IA
   falhar, o alerta aparece como "não classificada", no topo.

**Limites.** A severidade e o texto são julgamento da IA: podem errar e variar entre execuções,
então valide com o responsável. Quanto melhor o contexto, melhor o julgamento. São até
{MAX_INDICADORES} indicadores por análise e {MAX_POR_SESSAO} análises por sessão. Nenhum e-mail é
enviado: o painel mostra o que seria enviado.

**Dados.** O exemplo é fictício. O app não grava o que você digita, mas os dados dos indicadores
fora do limite são processados pela API da Anthropic.
""")

st.info("Não informe dados pessoais nem confidenciais.", icon="🔒")
st.button("Carregar exemplo", on_click=carregar_exemplo,
          help="Preenche 12 indicadores fictícios de uma grande corporação.")

empresa = st.text_input("Empresa ou unidade", key="empresa", max_chars=120,
                        placeholder="Opcional")

st.markdown("**Indicadores** (edite, apague ou acrescente linhas)")
if "tabela" not in st.session_state:
    st.session_state["tabela"] = tabela_vazia()
tabela = st.data_editor(
    st.session_state["tabela"], num_rows="dynamic", hide_index=True, width="stretch",
    key=f"editor_{st.session_state.get('versao', 0)}",
    column_config={
        "id": st.column_config.TextColumn("ID", width="small"),
        "area": st.column_config.TextColumn("Área", width=110),
        "nome": st.column_config.TextColumn("Indicador *", width="medium"),
        "valor": st.column_config.NumberColumn("Valor atual *", width=115),
        "regra": st.column_config.SelectboxColumn("Limite é *", options=list(REGRAS),
                                                  width=100),
        "limite": st.column_config.NumberColumn("Limite *", width=95),
        "unidade": st.column_config.TextColumn("Unidade", width=125),
        "destinatario": st.column_config.TextColumn("Destinatário"),
        "contexto": st.column_config.TextColumn(
            "Contexto", width="large", help="Fatos que ajudam a IA a julgar a gravidade.")})

with st.expander("Critérios de severidade (opcional)"):
    for nome, texto in alarme.CRITERIOS.items():
        st.session_state.setdefault(f"criterio_{nome}", texto)
        st.text_area(nome.capitalize(), key=f"criterio_{nome}", max_chars=MAX_CAMPO, height=80)

if st.button("Verificar indicadores", type="primary"):
    st.session_state.pop("resultado", None)
    indicadores, erro = ler_indicadores(tabela)
    violacoes = [i for i in indicadores if alarme.violou(i)]
    if violacoes:  # sem violação não há chamada à IA nem consumo do limite
        if not ler_chave():
            erro = "App sem chave configurada: defina ANTHROPIC_API_KEY nos secrets."
        erro = erro or reservar_execucao()
    if erro:
        st.error(erro)
    else:
        criterios = {n: st.session_state[f"criterio_{n}"].strip() or t
                     for n, t in alarme.CRITERIOS.items()}
        try:
            with st.spinner(f"{len(violacoes)} fora do limite. Redigindo os alertas..."):
                alertas = compor_alertas(violacoes, criterios) if violacoes else []
            st.session_state["resultado"] = {
                "alertas": alertas, "empresa": empresa.strip() or "Empresa não informada",
                "conformes": [i for i in indicadores if not alarme.violou(i)]}
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            st.error("A chave do app foi recusada pela API.")

if resultado := st.session_state.get("resultado"):
    alertas, conformes = resultado["alertas"], resultado["conformes"]
    dados = (alertas, conformes, resultado["empresa"])
    if any(a["severidade"] == alarme.SEM_CLASSE for a in alertas):
        st.warning("A IA não respondeu para parte dos alertas. A violação continua válida; "
                   "tente de novo em um minuto para obter a severidade.")
    aba_painel, aba_tabela = st.tabs(["Painel de alertas", "Tabela"])
    with aba_painel:
        st.html(alarme.gerar_corpo(*dados))
    with aba_tabela:
        st.dataframe(pd.DataFrame([{
            "ID": i["id"], "Indicador": i["nome"],
            "Situação": "Fora do limite" if "severidade" in i else "Conforme",
            "Severidade": i.get("severidade", ""),
            "Valor": alarme.medida(i["valor"], i["unidade"]), "Limite": alarme.texto_limite(i),
            "Desvio": alarme.texto_desvio(i) if "severidade" in i else "",
            "Destinatário": i["destinatario"], "Resumo": i.get("resumo", ""),
            "Impacto provável": i.get("impacto", ""), "Ação": i.get("acao", ""),
            "Critério": i.get("criterio", ""), "Aviso": " ".join(i.get("avisos", [])),
        } for i in alertas + conformes]), hide_index=True, width="stretch")
    st.download_button("Baixar painel (HTML)", alarme.gerar_html(*dados),
                       "painel-de-alertas.html", "text/html")
