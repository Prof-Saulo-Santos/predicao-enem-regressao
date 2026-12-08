# Cliente Web Streamlit — ENEM Equidade (`TARGET_M4` / Modelo C5)

Aplicação cliente **independente do projeto de Machine Learning**. Consome via HTTP/HTTPS a API REST FastAPI (rodando localmente via Docker/Uvicorn ou publicada na **AWS ECS Express Mode**) e disponibiliza acesso desacoplado ao **Agente RAG/LLM no Hugging Face Spaces** (`hf_rag_space/`) utilizando **seu próprio ambiente virtual** (`frontend/.venv/`).

## Ambiente Virtual Próprio (Separado da Raiz)

Execute os comandos dentro desta pasta (`frontend/`):

```bash
cd frontend
uv venv .venv --python 3.13
source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

Depois de criado `frontend/.venv`, nas execuções seguintes basta rodar:

```bash
cd frontend
source .venv/bin/activate
streamlit run app.py
```

Acesse `http://localhost:8501` no navegador, informe na barra lateral a URL local (`http://localhost:8000`) ou o endpoint HTTPS da AWS (`ecs_service_url`) e utilize a aba **Dossiê do TCC & Acesso ao RAG** (ou o botão na barra lateral) para abrir o Space no Hugging Face (`HF_RAG_SPACE_URL`).
