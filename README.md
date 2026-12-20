# PsicoVagas BR

Web App responsivo (**mobile-first**) com estética editorial de mural de editais que reúne **Vagas Abertas** e um **Radar (Previstos / Possíveis)** de concursos públicos, processos seletivos, residências/estágios e oportunidades de **Psicologia** em todo o Brasil, atualizado automaticamente todos os dias.

## Recursos

- **Estética editorial limpa com tema claro/escuro** (papel off-white `#F6F4EF`, grafite `#1A1A1A`, azul royal sólido `#1E40AF`, tipografia `Newsreader` + `DM Sans` + `JetBrains Mono`, sem degradês e sem sombras difusas).
- **Aba Vagas Abertas (`data/vagas.json`):**
  - Filtros combináveis por **Estado (UF)**, **Cidade** (select dinâmico conforme UF), **Tipo** (`Concurso`, `Processo Seletivo`, `CLT/PJ`, `Residência/Estágio`), **palavra-chave**, **Novas (48h)** e **Salvas** (`localStorage`).
  - Tag `NOVA` para vagas publicadas ou adicionadas nas últimas 48h e carimbo discreto `ENCERRADA` para editais encerrados.
- **Aba Radar — Previstos / Possíveis (`data/futuras.json`):**
  - Reúne notícias e sinais pré-edital dos últimos 120 dias que podem abrir nos próximos meses (sem prometer datas exatas).
  - Filtros por **UF**, **Estágio** (`Banca definida`, `Comissão formada`, `Autorizado`, `Previsto`, `Rumor / Em estudo`) e **palavra-chave**.
  - Exibe estágio, órgão/fonte, janela estimada, data da notícia e link direto **"Ler na fonte →"**.
- **Coletores Python sem dependências externas** (apenas biblioteca padrão do Python) lendo feeds RSS do Google News.
- **Atualização automática diária via GitHub Actions** pronta para hospedagem gratuita no **GitHub Pages**.

## Estrutura do Projeto

```text
.
├── index.html                      # Interface editorial com abas Vagas Abertas e Radar
├── styles.css                      # Paleta papel/grafite/azul royal, carimbos e tags
├── app.js                          # Filtros combináveis, abas, tema e favoritos
├── data/
│   ├── vagas.json                  # Base de vagas abertas (retenção de 45 dias)
│   └── futuras.json                # Base do Radar pré-edital (retenção de 120 dias)
├── scraper/
│   ├── atualizar_vagas.py          # Coletor diário de vagas abertas (Google News RSS)
│   └── atualizar_futuras.py        # Coletor diário do Radar pré-edital (Google News RSS)
└── .github/
    └── workflows/
        └── atualizar.yml           # Rotina diária no GitHub Actions
```

## Como rodar localmente

1. **Atualize os dados manualmente (opcional — os arquivos em `data/` já vêm populados):**

   ```bash
   python scraper/atualizar_vagas.py
   python scraper/atualizar_futuras.py
   ```

2. **Inicie um servidor HTTP local** (necessário para o navegador carregar os JSONs via `fetch`):

   ```bash
   python -m http.server 8000
   ```

3. Abra `http://localhost:8000` no navegador (ou `http://localhost:8000/?aba=radar` para ir direto ao Radar).

## Como publicar no GitHub Pages com atualização automática

1. Suba este repositório para o GitHub.
2. Em **Settings → Pages**, selecione **Deploy from a branch**, escolha a branch `main` e a pasta `/ (root)`, e salve.
3. Em **Settings → Actions → General → Workflow permissions**, habilite **Read and write permissions** para que o workflow `.github/workflows/atualizar.yml` atualize `data/vagas.json` e `data/futuras.json` todos os dias às 07h (BRT).
4. Também é possível disparar a coleta manualmente em **Actions → Atualizar Vagas e Radar Diariamente → Run workflow**.
