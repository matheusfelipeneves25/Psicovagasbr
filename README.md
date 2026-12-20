# PsicoVagas BR

Web App responsivo (**mobile-first**) que reúne vagas de emprego, processos seletivos, residências/estágios e concursos públicos de **Psicologia** em todo o Brasil, atualizado automaticamente todos os dias.

## Recursos

- **Mobile-first com tema claro/escuro** (persiste preferência do usuário e respeita o tema do sistema).
- **Filtros combináveis em tempo real**:
  - **Estado (UF)**: todos os 27 estados + Nacional + Todos.
  - **Cidade**: select dinâmico populado automaticamente conforme o estado selecionado.
  - **Tipo**: `Concurso`, `Processo Seletivo`, `CLT/PJ` e `Residência/Estágio`.
  - **Busca por palavra-chave**: busca simultânea em título, órgão, fonte, cidade, estado e descrição (ex: `"prefeitura"`, `"bombeiro"`, `"hospital"`, `"esporte"`, `"Cruz das Almas"`).
  - **Filtro rápido "Novas (48h)"** e **Vagas salvas** (armazenadas localmente no navegador via `localStorage`).
- **Tag "Nova"** destacando vagas publicadas ou adicionadas nas últimas 48 horas.
- **Coletor Python sem dependências externas**: utiliza apenas a biblioteca padrão do Python (`urllib`, `xml.etree.ElementTree`, `json`, `re`, `datetime`) para ler feeds RSS do Google News, identificar automaticamente UF, cidade, órgão e tipo, deduplicar com o histórico e salvar em `data/vagas.json`.
- **Atualização automática diária via GitHub Actions** pronta para hospedagem gratuita no **GitHub Pages**.

## Estrutura do Projeto

```text
.
├── index.html                           # Interface mobile-first (HTML + Tailwind CDN)
├── styles.css                           # Estilos complementares, badges e animações
├── app.js                               # Lógica de carregamento, filtros, tema e favoritos
├── data/
│   └── vagas.json                       # Base JSON gerada pelo coletor
├── scraper/
│   └── atualizar_vagas.py               # Coletor automático via Google News RSS (stdlib Python)
└── .github/
    └── workflows/
        └── atualizar-vagas.yml          # Rotina diária automática no GitHub Actions
```

## Como rodar localmente

1. **Atualize as vagas (opcional — `data/vagas.json` já vem populado):**

   ```bash
   python scraper/atualizar_vagas.py
   ```

2. **Inicie um servidor HTTP local** (necessário para o navegador carregar `data/vagas.json` via `fetch`):

   ```bash
   python -m http.server 8000
   ```

3. Abra `http://localhost:8000` no navegador (ou teste no modo responsivo pelo DevTools).

## Como publicar no GitHub Pages com atualização automática

1. Suba este repositório para o GitHub.
2. Em **Settings → Pages**, selecione **Deploy from a branch**, escolha a branch `main` e a pasta `/ (root)`, e salve.
3. Em **Settings → Actions → General → Workflow permissions**, habilite **Read and write permissions** para que o workflow `.github/workflows/atualizar-vagas.yml` possa atualizar `data/vagas.json` todos os dias às 07h (BRT).
4. Você também pode disparar a atualização manualmente a qualquer momento na aba **Actions → Atualizar Vagas Diariamente → Run workflow**.
