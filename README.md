# Alarme de não-conformidade

Monitoramento de indicadores por exceção. Você informa indicadores e limites; o **código**
identifica quais violaram o limite e a **IA** (Claude Haiku) qualifica a severidade e redige um
alerta com resumo, impacto provável e ação recomendada.

A IA não decide se houve violação. Essa regra é objetiva e fica no código.

## Como testar

1. Abra o app e clique em **Carregar exemplo** para ver 12 indicadores fictícios, ou preencha a
   tabela com os seus.
2. Para cada indicador, informe nome, valor atual, se o limite é máximo ou mínimo, e o limite. O
   campo **Contexto** é opcional, mas é o que mais ajuda a IA a julgar a gravidade.
3. Se quiser, ajuste os critérios de severidade.
4. Clique em **Verificar indicadores**. O resultado sai em painel, em tabela e em HTML para baixar.

## Rodar localmente

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Copie `.env.example` para `.env` e preencha `ANTHROPIC_API_KEY`. No Streamlit Cloud, cadastre a
mesma variável em **Settings > Secrets**. A chave nunca deve entrar no repositório.

A versão de terminal, `alarme.py`, gera o painel em HTML e PNG. Ela pede dependências extras:
`pip install -r requirements-local.txt` e `playwright install chromium`.

## Limites

- A severidade e o texto são julgamento da IA: podem errar e variar entre execuções. Valide com o
  responsável antes de agir.
- Nenhum e-mail é enviado; o painel mostra o que seria enviado.
- Até 15 indicadores por análise, 5 análises por sessão e 100 por dia no app.
- Não informe dados pessoais ou confidenciais: os indicadores fora do limite são processados pela
  API da Anthropic. O app não grava o que você digita.

## Dados

A empresa, os indicadores e os destinatários do exemplo são fictícios.
