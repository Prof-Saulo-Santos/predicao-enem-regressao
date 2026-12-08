---
title: Agente TCC ENEM Equidade - C5
emoji: 🎓
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 5.49.1
python_version: "3.13"
app_file: app.py
short_description: Agente RAG do TCC ENEM Equidade (C5 - TARGET_M4)
license: mit
pinned: false
---

# Agente Especialista do TCC — Equidade Educacional & Predição no ENEM (`TARGET_M4` — Modelo `C5`)

Este Hugging Face Space hospeda o **Agente RAG (*Retrieval-Augmented Generation*) com memória conversacional** do projeto **`predicao-enem-regressao`** (evolução pós-banca do TCC de MBA), permitindo consultar em linguagem natural toda a metodologia científica, a desambiguação de `TP_ENSINO_COD`, o benchmark dos 6 cenários (`C1`–`C6`), a explicabilidade `TreeSHAP`, as 3 auditorias da Seção 9 e a arquitetura MLOps em nuvem.

## Arquitetura do Agente

- **Interface Web:** Gradio (`sdk: gradio`, compatível com execução em CPU ou `ZeroGPU Free` no Hugging Face Spaces).
- **Base de Conhecimento:** `knowledge_base/tcc_enem_equidade_c5_completo.md` segmentada semanticamente por cabeçalhos Markdown.
- **Embeddings:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (em CPU, alinhado ao Notebook 04 do projeto).
- **Busca Híbrida (`FAISS` + Léxica + `RRF`):** índice vetorial `FAISS` invalidado por `SHA-256` da base, combinado com ranqueamento léxico em Português via *Reciprocal Rank Fusion* (`TOP_K_FINAL = 8`).
- **LLM + Memória Conversacional:** `gemini-2.5-flash` via `langchain-google-genai` (`temperature = 0.0`), com `create_history_aware_retriever`, `create_retrieval_chain` e exibição transparente dos trechos fonte.

## Configuração no Hugging Face Spaces

1. Crie o Space **`Prof-Saulo-Santos/agente-tcc-enem-equidade-c5`** (SDK **Gradio**) e envie os arquivos de `hf_rag_space/` para a raiz do Space.
2. Acesse **Settings → Variables and secrets** e clique em **New secret**:
   - **Name:** `GOOGLE_API_KEY`
   - **Value:** sua chave do Google AI Studio (Gemini).
3. O Space lê automaticamente a variável de ambiente `GOOGLE_API_KEY` (sem armazenar segredos no repositório).

## Execução Local (Opcional)

```bash
cd hf_rag_space
uv venv .venv --python 3.13
source .venv/bin/activate
uv pip install gradio==5.49.1 -r requirements.txt
cp .env.example .env  # preencha GOOGLE_API_KEY=...
python app.py
```
