# PsicoVagas BR

Web App responsivo (**mobile-first**) com estética editorial de mural de editais que reúne **Vagas Abertas**, **Radar (Previstos / Possíveis)** e **Mestrado & Doutorado** em **Psicologia** em todo o Brasil, atualizado automaticamente todos os dias.

## Recursos

- **Estética editorial limpa com tema claro/escuro** (papel off-white `#F6F4EF`, grafite `#1A1A1A`, azul royal sólido `#1E40AF`, tipografia `Newsreader` + `DM Sans` + `JetBrains Mono`, sem degradês e sem sombras difusas).
- **Aba Vagas Abertas (`data/vagas.json`):**
  - Filtros combináveis por **Estado (UF)**, **Cidade** (select dinâmico conforme UF), **Tipo** (`Concurso`, `Processo Seletivo`, `CLT/PJ`, `Residência/Estágio`), **palavra-chave**, **Novas (48h)** e **Salvas** (`localStorage`).
  - Tag `NOVA` para vagas publicadas ou adicionadas nas últimas 48h e carimbo discreto `ENCERRADA` para editais encerrados.
- **Aba Radar — Previstos / Possíveis (`data/futuras.json`):**
  - Reúne notícias e sinais pré-edital dos últimos 120 dias que podem abrir nos próximos meses (sem prometer datas exatas).
  - Filtros por **UF**, **Estágio** (`Banca definida`, `Comissão formada`, `Autorizado`, `Previsto`, `Rumor / Em estudo`) e **palavra-chave**.
- **Aba Mestrado & Doutorado (`data/pos.json`):**
  - Reúne editais, seleções e notícias de programas stricto sensu em Psicologia (e áreas afins) dos últimos 120 dias.
  - Filtros combináveis por **UF**, **Nível** (`Mestrado`, `Doutorado`, `Mestrado e Doutorado`, `Mestrado Profissional`), **Bolsa** (`Com bolsa`, `Sem bolsa`, `Não informado`) e **palavra-chave**.
  - Exibe tags sóbrias de **nível** e **bolsa**, instituição, UF/cidade, prazo de inscrição (quando identificado) e acesso direto **"Acessar edital / notícia →"**.
- **Coletores Python sem dependências externas** (apenas biblioteca padrão do Python) lendo feeds RSS do Google News.
- **Atualização automática diária via GitHub Actions** pronta para hospedagem gratuita no **GitHub Pages**.

## Estrutura do Projeto

```text
.
├── index.html                      # Interface editorial com as três abas
├── styles.css                      # Paleta papel/grafite/azul royal, carimbos e tags
├── app.js                          # Filtros combináveis, abas, tema e favoritos
├── data/
│   ├── vagas.json                  # Base de vagas abertas (retenção de 45 dias)
│   ├── futuras.json                # Base do Radar pré-edital (retenção de 120 dias)
│   └── pos.json                    # Base de Mestrado & Doutorado (retenção de 120 dias)
├── scraper/
│   ├── atualizar_vagas.py          # Coletor diário de vagas abertas (Google News RSS)
│   ├── atualizar_futuras.py        # Coletor diário do Radar pré-edital (Google News RSS)
│   └── atualizar_pos.py            # Coletor diário de Mestrado & Doutorado (Google News RSS)
└── .github/
    └── workflows/
        └── atualizar.yml           # Rotina diária no GitHub Actions
```

## Como rodar localmente

1. **Atualize os dados manualmente (opcional — os arquivos em `data/` já vêm populados):**

   ```bash
   python scraper/atualizar_vagas.py
   python scraper/atualizar_futuras.py
   python scraper/atualizar_pos.py
   ```

2. **Inicie um servidor HTTP local** (necessário para o navegador carregar os JSONs via `fetch`):

   ```bash
   python -m http.server 8000
   ```

3. Abra `http://localhost:8000` no navegador (ou `?aba=radar` / `?aba=pos` para abrir direto uma seção).

## Como publicar no GitHub Pages com atualização automática

1. Suba este repositório para o GitHub.
2. Em **Settings → Pages**, selecione **Deploy from a branch**, escolha a branch `main` e a pasta `/ (root)`, e salve.
3. Em **Settings → Actions → General → Workflow permissions**, habilite **Read and write permissions** para que o workflow `.github/workflows/atualizar.yml` atualize `data/vagas.json`, `data/futuras.json` e `data/pos.json` todos os dias às 07h (BRT).
4. Também é possível disparar a coleta manualmente em **Actions → Atualizar Vagas, Radar e Pós-Graduação Diariamente → Run workflow**.
